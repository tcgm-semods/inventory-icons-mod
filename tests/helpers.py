"""Load the mod's ``source/`` directory as the ``inventory_icons`` package, the
way the Mod Manager installs it, so tests import it by its real name."""
import os
import sys
import types
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "source"


def load_package():
    package = sys.modules.get("inventory_icons")
    if package is None:
        package = types.ModuleType("inventory_icons")
        package.__path__ = [str(SOURCE)]
        sys.modules["inventory_icons"] = package
    return package
