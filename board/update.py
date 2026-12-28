"""Keeps the board up to date:  python3 -m board.update [--now]

Run as administrator by flight-board-update.service, every 15 minutes.

A new version is downloaded beside the running one, checked against its published fingerprint, and has to
pass its own tests on this Pi. Only then does it take over. If the board does not come back properly within
a few minutes, the old version returns and the bad one is not tried again. Settings, paired phones, the
logbook, custom.css and added plugins are never touched.
"""
import fcntl
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOST = 80 * 1024 * 1024       # no real version is near this size
NEEDED = ("VERSION", "board/__main__.py", "board/update.py", "web/index.html", "tests/test_board.py", "card/services.sh", "card/undo.sh")
AGAIN_S = 6 * 3600     # a download that went wrong is not repeated at every check
log = logging.getLogger("board.update")


class Problem(Exception):
    """Something to tell the owner, in plain words."""


def number(version):
    """2026.12.26.2 -> (2026, 12, 26, 2), so later versions compare as larger."""
    try:
        return tuple(int(n) for n in str(version).strip().split("."))
    except ValueError:
        raise Problem("The update has no readable version number.") from None


def version(root=ROOT):
    try:
        return (Path(root) / "VERSION").read_text().strip()
    except OSError:
        return "0"


def report(root=ROOT):
    """What the last check found, for the admin page."""
    try:
        return json.loads((Path(root) / "update.json").read_text())
    except (OSError, ValueError):
        return {}


def system(*command, **more):
    return subprocess.run(command, check=True, **more)


class Updater:
    def __init__(self, root, source, port=8090, owner=None, patience=240):
        self.root, self.source, self.port, self.owner, self.patience = Path(root), source.rstrip("/"), port, owner, patience
        self.new, self.old = self.root / ".new", self.root / ".previous"
        self.swapping, self.trial = self.root / ".updating", self.root / ".trial"

    # ---- finding and fetching
    def fetch(self, name, most):
        url = f"{self.source}/{name}"
        if not url.startswith(("https://", "http://127.0.0.1:")):
            raise Problem("The update address must start with https://")
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "flight-board"}), timeout=60) as r:
                body = r.read(most + 1)
        except urllib.error.HTTPError as e:
            raise Problem("No published version was found at the update address." if e.code == 404 else f"The update address answered with error {e.code}.") from None
        except OSError:
            raise Problem("The update address could not be reached.") from None
        if len(body) > most:
            raise Problem("The update is larger than it should be.")
        return body

    def latest(self):
        try:
            found = json.loads(self.fetch("latest.json", 20000))
            return {"version": ".".join(map(str, number(found["version"]))), "sha256": str(found["sha256"]), "notes": str(found.get("notes", ""))[:500]}
        except (ValueError, KeyError, TypeError):
            raise Problem("The list of versions could not be read.") from None

    def prepare(self, found):
        """Downloads and tries out the new version, next to the one that is running."""
        if shutil.disk_usage(self.root).free < 3 * MOST:
            raise Problem("There is not enough free space on the card.")
        body = self.fetch(f"flight-board-{found['version']}.tar.gz", MOST)
        if hashlib.sha256(body).hexdigest() != found["sha256"]:
            raise Problem("The download was damaged. Nothing was changed.")
        shutil.rmtree(self.new, ignore_errors=True)
        self.new.mkdir()
        pack = self.root / ".new.tar.gz"
        try:
            pack.write_bytes(body)
            with tarfile.open(pack) as t:
                t.extractall(self.new, filter="data")   # refuses files that would land anywhere else
        except (tarfile.TarError, OSError) as e:
            raise Problem(f"The download could not be unpacked: {e}") from None
        finally:
            pack.unlink(missing_ok=True)
        if not all((self.new / n).is_file() for n in NEEDED) or version(self.new) != found["version"]:
            raise Problem("The download is not a complete flight board.")
        self.keep_own_files()
        if self.owner:
            system("chown", "-R", f"{self.owner}:", str(self.new))
        self.test()

    def keep_own_files(self):
        """custom.css, plugins and logos belong to whoever owns this board."""
        if (self.root / "logos").is_dir():
            shutil.copytree(self.root / "logos", self.new / "logos", dirs_exist_ok=True)
        if (self.root / "web/custom.css").exists():
            shutil.copy2(self.root / "web/custom.css", self.new / "web/custom.css")
        for f in (self.root / "plugins").glob("*"):
            if f.is_file() and not (self.new / "plugins" / f.name).exists():
                (self.new / "plugins").mkdir(exist_ok=True)
                shutil.copy2(f, self.new / "plugins" / f.name)

    def test(self):
        command = [sys.executable, "-W", "ignore", "-m", "unittest"]
        if self.owner:
            command = ["runuser", "-u", self.owner, "--", "nice", "-n", "19", *command]
        try:
            done = subprocess.run(command, cwd=self.new, capture_output=True, text=True, timeout=1800, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        except subprocess.TimeoutExpired:
            raise Problem("The new version took too long to test. Nothing was changed.") from None
        if done.returncode:
            log.warning("%s", done.stderr[-3000:])
            raise Problem("The new version did not pass its tests on this Pi. Nothing was changed.")

    # ---- changing over
    def swap(self):
        """Moves each part over. If the power goes in the middle, undo.sh puts the old version back at the next start."""
        shutil.rmtree(self.old, ignore_errors=True)
        self.old.mkdir()
        shutil.copy2(self.root / "card/undo.sh", self.root / ".undo.sh")
        os.sync()
        self.swapping.touch()
        for part in sorted(self.new.iterdir()):
            here = self.root / part.name
            if here.exists():
                here.rename(self.old / part.name)
            part.rename(here)
        self.trial.write_text(version(self.root))
        os.sync()
        self.swapping.unlink()
        shutil.rmtree(self.new, ignore_errors=True)

    def undo(self):
        system("sh", str(self.root / ".undo.sh"), str(self.root))
        self.restart()

    def restart(self):
        """Renews the system services as well, because a new version may need them changed."""
        system("bash", str(self.root / "card/services.sh"))
        system("systemctl", "restart", "flight-board")

    def look(self):
        """What the running board says about itself, or None."""
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/board", timeout=10) as r:
                return json.load(r)
        except (OSError, ValueError):
            return None

    def healthy(self, want, screen):
        """True once the new version runs, reads its data, and draws on the screen if the old one did."""
        good, until = 0, time.time() + self.patience
        while time.time() < until:
            s = self.look()
            fine = s and s.get("version") == want and s.get("status") != "starting" and (s.get("screen") or not screen)
            good = good + 1 if fine else 0
            if good == 3:
                return True
            time.sleep(min(5, self.patience / 10))
        return False

    # ---- the whole job
    def finish_trial(self):
        """Judges a version that was still being tried when the Pi lost power."""
        if not self.trial.exists():
            return None
        want = self.trial.read_text().strip()
        if self.healthy(want, False):
            self.settle()
            return self.tell("installed", f"Version {want} was installed.")
        self.undo()
        return self.tell("failed", f"Version {want} did not work, so the board went back to {version(self.root)}.", skip=want)

    def settle(self):
        self.trial.unlink(missing_ok=True)
        shutil.rmtree(self.old, ignore_errors=True)

    def run(self, auto=True, now=False):
        """auto=False only looks. now=True installs even then, and gives a version that failed before another chance."""
        done = self.finish_trial()
        if done and done["state"] == "failed":
            return done
        found, mine = {}, version(self.root)
        try:
            found = self.latest()
            ready = found["version"]
            if number(ready) <= number(mine):
                return self.tell("current", "This is the newest version.", latest=ready)
            if report(self.root).get("skip") == ready and not now:
                return self.tell("failed", f"Version {ready} did not work here. A later one will be tried.", latest=ready)
            if not (auto or now):
                return self.tell("ready", f"Version {ready} is ready to install.", latest=ready, notes=found["notes"])
            last = report(self.root)
            if not now and last.get("state") == "failed" and last.get("latest") == ready and time.time() - last.get("checked", 0) < AGAIN_S:
                return last
            self.tell("working", f"Trying out version {ready}.", latest=ready)
            screen = (self.look() or {}).get("screen")
            try:
                self.prepare(found)
            except Problem as e:
                return self.tell("failed", str(e), latest=ready, **({"skip": ready} if "tests" in str(e) else {}))
            self.swap()
            try:
                self.restart()
                worked = self.healthy(ready, screen)
            except (OSError, subprocess.SubprocessError) as e:
                log.warning("changing over failed: %s", e)
                worked = False
            if not worked:
                self.undo()
                return self.tell("failed", f"Version {ready} did not start properly, so the board went back to {mine}.", latest=ready, skip=ready)
            self.settle()
            return self.tell("installed", f"Version {ready} was installed.", latest=ready, notes=found["notes"])
        except Problem as e:
            return self.tell("unknown", str(e))
        finally:
            shutil.rmtree(self.new, ignore_errors=True)

    def tell(self, state, message, **more):
        before = report(self.root)
        says = {"skip": before.get("skip"), "installed": before.get("installed"), "latest": before.get("latest"), **more,
                "state": state, "message": message, "checked": time.time(), "version": version(self.root)}
        if state == "installed":
            says.update(installed=time.time(), skip=None)
        temp = self.root / "update.json.new"
        temp.write_text(json.dumps(says))
        temp.chmod(0o644)
        temp.replace(self.root / "update.json")
        log.info("%s", message)
        return says


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from .__main__ import load_config
    if ROOT != Path("/opt/flight-board") or os.geteuid():
        sys.exit("Updates work on a Pi set up from the card or with install.sh, run as administrator.")
    lock = open("/run/flight-board-update.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("An update is already running.")
    cfg = load_config(ROOT / "config.toml")
    Updater(ROOT, cfg["updates"]["from"], cfg["server"]["port"], "flightboard").run(cfg["updates"]["auto"], "--now" in sys.argv)


if __name__ == "__main__":
    main()
