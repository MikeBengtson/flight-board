"""Loads every .py file in plugins/. See plugins/README.md for what a plugin can do."""
import importlib.util
import logging
from pathlib import Path

log = logging.getLogger("board.plugins")


def load(folder):
    out = []
    for path in sorted(Path(folder).glob("*.py")):
        try:
            spec = importlib.util.spec_from_file_location(f"board_plugin_{path.stem}", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            out.append(mod)
            log.info("plugin %s loaded", path.stem)
        except Exception:
            log.exception("plugin %s was skipped", path.stem)
    return out


def run(plugins, hook, *args):
    for mod in plugins:
        fn = getattr(mod, hook, None)
        if fn:
            try:
                fn(*args)
            except Exception:
                log.exception("plugin %s failed in %s", mod.__name__, hook)
