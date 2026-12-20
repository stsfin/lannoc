"""Test package bootstrap: put repo root and module folders on sys.path."""
from pathlib import Path
import sys

_ROOT = Path(__file__).resolve().parent.parent
for _sub in ("", "core", "map", "iot", "integrations", "automation", "security", "rmm"):
    _p = str(_ROOT / _sub if _sub else _ROOT)
    if _p not in sys.path:
        sys.path.insert(0, _p)
