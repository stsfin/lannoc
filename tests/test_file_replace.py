"""Saving a file while others read it: on Windows a file that is open cannot be replaced, so the save waits a moment instead of
failing, and a reader never sees the settings as empty."""
import _paths  # noqa: F401
import json
import tempfile
import threading
import unittest
from pathlib import Path

import lannoc_common


class ReplaceWhileReadTests(unittest.TestCase):
    def test_saves_and_reads_at_the_same_time(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "settings.json"
            data = {"rows": ["x" * 100] * 300}
            lannoc_common.write_json(p, data)
            stop, wrong = threading.Event(), []

            def reader():
                while not stop.is_set():
                    if lannoc_common.read_json(p, None) != data:
                        wrong.append("read")
            threads = [threading.Thread(target=reader) for _ in range(3)]
            for t in threads:
                t.start()
            try:
                for _ in range(150):
                    lannoc_common.write_json(p, data)
            finally:
                stop.set()
                for t in threads:
                    t.join()
            self.assertEqual(wrong, [])
            self.assertEqual(json.loads(p.read_text(encoding="utf-8")), data)
            self.assertEqual([x.name for x in Path(td).iterdir()], ["settings.json"])

    def test_a_missing_folder_still_fails_at_once(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(FileNotFoundError):
                lannoc_common.replace_file(Path(td) / "none", Path(td) / "x")


if __name__ == "__main__":
    unittest.main()
