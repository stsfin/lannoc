#!/usr/bin/env python3
"""The endpoint's "Choose drives" setting: excluded mounts and picked Windows drive letters."""

from __future__ import annotations

import _paths  # noqa: F401
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import lannoc_rmm_agent as R  # noqa: E402

LIN = [{"mount": "/", "total_gb": 100, "used_pct": 40}, {"mount": "/srv", "total_gb": 900, "used_pct": 7},
       {"mount": "/boot/firmware", "total_gb": 0.5, "used_pct": 10}]
WIN = [{"mount": "C:\\", "total_gb": 476, "used_pct": 52}, {"mount": "D:\\", "total_gb": 931, "used_pct": 12},
       {"mount": "D:\\Data", "total_gb": 100, "used_pct": 3}]


class ApplyDiskConfigTests(unittest.TestCase):
    def test_no_config_keeps_everything(self) -> None:
        self.assertEqual(R._apply_disk_config(LIN, None, False), LIN)
        self.assertEqual(R._apply_disk_config(LIN, {}, False), LIN)

    def test_excludes_mounts_with_or_without_trailing_slash(self) -> None:
        out = R._apply_disk_config(LIN, {"exclude_mounts": ["/boot/firmware/", "/nope"]}, False)
        self.assertEqual([d["mount"] for d in out], ["/", "/srv"])

    def test_windows_keeps_only_picked_letters(self) -> None:
        out = R._apply_disk_config(WIN, {"win_drives": ["C:"]}, True)
        self.assertEqual([d["mount"] for d in out], ["C:\\"])

    def test_folder_mount_is_not_the_drive_letter(self) -> None:
        out = R._apply_disk_config(WIN, {"exclude_mounts": ["D:\\Data"]}, True)
        self.assertEqual([d["mount"] for d in out], ["C:\\", "D:\\"])

    def test_win_drives_ignored_on_linux(self) -> None:
        self.assertEqual(R._apply_disk_config(LIN, {"win_drives": ["C:"]}, False), LIN)

    def test_numbers_stay_numbers_and_text_is_left_out(self) -> None:
        sent = [{"mount": "/", "used_pct": "<img src=x onerror=alert(1)>", "total_gb": "12.5", "used_gb": float("nan"), "fs": "ext4"},
                {"mount": "/a", "used_pct": "81", "total_gb": [1], "free_gb": True}]
        self.assertEqual(R._apply_disk_config(sent, None, False),
                         [{"mount": "/", "total_gb": 12.5, "fs": "ext4"}, {"mount": "/a", "used_pct": 81.0}])

    def test_check_in_with_text_as_disk_use(self) -> None:
        """An endpoint that sends HTML as its disk use: it is not saved, and the lists and reports still work."""
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            tok = R.create_enrollment_token(d, site="HQ")["enroll_token"]
            ag = R.register_rmm_agent(d, {"enroll_token": tok, "hostname": "BAD-PC", "os": "linux"})
            evil = "<img src=x onerror=alert(1)>"
            res = R.ingest_agent_telemetry(d, ag["agent_id"], {"hostname": "BAD-PC", "os": "linux", "disks": [{"mount": "/", "used_pct": evil, "total_gb": 100}, {"mount": "/d", "used_pct": 95, "total_gb": evil}]})
            self.assertTrue(res["ok"])
            tel = R.list_rmm_agents(d)["agents"][0]["telemetry"]
            self.assertEqual(tel["disks"], [{"mount": "/", "total_gb": 100.0}, {"mount": "/d", "used_pct": 95.0}])
            self.assertNotIn("onerror", json.dumps(tel))

    def test_ignores_junk(self) -> None:
        self.assertEqual(R._apply_disk_config("x", {"exclude_mounts": ["/"]}, False), [])
        self.assertEqual(R._apply_disk_config([1, None, {"mount": "/"}], {}, False), [{"mount": "/"}])


class PythonAgentDiskTests(unittest.TestCase):
    """The Python agent itself: exclusions and extra paths from the heartbeat reply."""

    @classmethod
    def setUpClass(cls) -> None:
        spec = importlib.util.spec_from_file_location("lannoc_py_agent", ROOT / "modules" / "rmm" / "lannoc-rmm-agent.py")
        cls.A = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.A)

    def tearDown(self) -> None:
        self.A._DISK_CFG.clear()

    def test_exclude_and_extra(self) -> None:
        A = self.A
        A._auto_disks = lambda: [{"mount": "/", "total_gb": 10.0, "used_pct": 5.0},
                                 {"mount": "/etc/hosts", "total_gb": 10.0, "used_pct": 5.0}]
        A._DISK_CFG.update({"exclude_mounts": ["/etc/hosts"], "extra_mounts": ["/tmp/", "/", "/does/not/exist"]})
        orig_statvfs = getattr(A.os, "statvfs", None)
        if orig_statvfs is None:
            # Windows has no os.statvfs; stub it for the Linux-oriented Python agent unit test.
            class _FakeStat:
                f_frsize = 4096
                f_blocks = 2_621_440  # ~10 GB
                f_bfree = 2_000_000
                f_bavail = 2_000_000

            def _fake_statvfs(path: str):
                if path == "/tmp":
                    return _FakeStat()
                raise FileNotFoundError(path)

            A.os.statvfs = _fake_statvfs
        try:
            self.assertEqual([d["mount"] for d in A._disks()], ["/", "/tmp"])
        finally:
            if orig_statvfs is None and hasattr(A.os, "statvfs"):
                delattr(A.os, "statvfs")


if __name__ == "__main__":
    unittest.main()
