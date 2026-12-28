#!/usr/bin/env bash
# Packs a version that boards can download:  tools/release.sh [OUTPUT_FOLDER]
# Makes flight-board-VERSION.tar.gz, latest.json and install.sh. It uploads nothing.
# Raise the number in VERSION first; boards install only a higher one.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:-dist}; V=$(cat VERSION)
[[ "$V" =~ ^[0-9]+(\.[0-9]+)*$ ]] || { echo "VERSION must be numbers and dots, such as 2026.12.26.1"; exit 1; }
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
card/make-kit.sh "$WORK/kit" >/dev/null
bash tools/check-private.sh "$WORK/kit"
mkdir -p "$OUT"; rm -f "$OUT"/flight-board-*.tar.gz
python3 - "$WORK/kit/flight-board" "$OUT" "$V" "${NOTES:-}" <<'PY'
import hashlib, json, sys, tarfile
from pathlib import Path
kit, out, v, notes = Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:]


def plain(item):
    """Without this, the archive would carry the account name of whoever packed it."""
    item.uid = item.gid = 0
    item.uname = item.gname = "root"
    item.mode = 0o755 if item.isdir() or item.name.endswith(".sh") else 0o644
    item.pax_headers = {}
    return None if item.name.endswith(".DS_Store") else item


name = out / f"flight-board-{v}.tar.gz"
with tarfile.open(name, "w:gz") as t:
    for part in sorted(kit.iterdir()):
        t.add(part, part.name, filter=plain)
pack = name.read_bytes()
(out / "latest.json").write_text(json.dumps({"version": v, "sha256": hashlib.sha256(pack).hexdigest(), "notes": notes}) + "\n")
PY
cp install.sh "$OUT/"
echo "Packed version $V in $OUT"
