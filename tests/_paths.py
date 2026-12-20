"""Shared sys.path bootstrap for all test modules (both unittest discover and direct execution)."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
MODULE_DIRS = ("core", "map", "iot", "integrations", "automation", "security", "rmm")

for _sub in ("", *MODULE_DIRS):
    _p = str(ROOT / _sub if _sub else ROOT)
    if _p not in sys.path:
        sys.path.insert(0, _p)
