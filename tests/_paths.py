"""Shared sys.path bootstrap for all test modules (both unittest discover and direct execution)."""
from pathlib import Path
import atexit
import os
import shutil
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
MODULE_DIRS = ("modules/core", "modules/map", "modules/iot", "modules/integrations", "modules/automation", "modules/security", "modules/rmm")

for _sub in ("", *MODULE_DIRS):
    _p = str(ROOT / _sub if _sub else ROOT)
    if _p not in sys.path:
        sys.path.insert(0, _p)

# serve_map takes its data folder when it is first imported, and without DATA_DIR that is the project itself:
# a test that imports it before LiveServerCase sets a folder made the server write its files here.
if not os.environ.get("DATA_DIR"):
    os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="z9_tests_")
    atexit.register(shutil.rmtree, os.environ["DATA_DIR"], ignore_errors=True)


def _end_background_checks() -> None:
    """A test that starts the server leaves its checks running. One that prints while Python shuts down ends the run with a crash."""
    server = sys.modules.get("serve_map")
    if not hasattr(server, "_stop_event"):
        return
    server._stop_event.set()
    end = time.monotonic() + 5
    for thread in threading.enumerate():
        if thread.daemon and thread is not threading.current_thread():
            thread.join(max(0.0, end - time.monotonic()))


atexit.register(_end_background_checks)
