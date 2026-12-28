"""Packet capture on an endpoint (/api/v62/pcap/*). Commands are queued in the test's own data folder and never run."""
from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from live_server import LiveServerCase

AGENTS = {"syn-win": ("windows", "syn-a"), "syn-lin": ("Ubuntu 24.04", "syn-a"), "syn-mac": ("macOS 15", "syn-a"), "syn-b": ("Debian 12", "syn-b")}
TECH_A = "ugrp_syn_pcap_a"


class PacketCaptureTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_rmm_agent as rmm
        self.rmm = rmm
        (self.d / "v62_pcap_captures.json").unlink(missing_ok=True)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st["commands"] = {}
            st["agents"] = {a: {"agent_id": a, "hostname": a.upper(), "os": o, "customer_id": c, "capabilities": {"remote_exec": True}} for a, (o, c) in AGENTS.items()}
            rmm._save_state(self.d, st)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "rmm_scripting": True}})
        self.step = rmm.issue_step_up_token(self.d)["step_up_token"]

    def start(self, aid: str, group: str = "ugrp_admins", step: bool = True, **body: object) -> tuple[int, dict]:
        st, raw, _ = self.raw("POST", "/api/v62/pcap/start", {"agent_id": aid, **body}, headers={"X-LanMap-Rmm-Group": group, **({"X-LanMap-StepUp-Token": self.step} if step else {})})
        return st, json.loads(raw)

    def commands(self) -> list[dict]:
        return list((self.rmm._load_state(self.d).get("commands") or {}).values())

    def listed(self, group: str = "ugrp_admins") -> list[dict]:
        return json.loads(self.raw("GET", "/api/v62/pcap/list", headers={"X-LanMap-Rmm-Group": group})[1])["captures"]

    def test_the_capture_reaches_the_endpoint(self) -> None:
        for aid, shell, tool in (("syn-lin", "bash", "tcpdump"), ("syn-mac", "bash", "tcpdump"), ("syn-win", "powershell", "pktmon")):
            with self.subTest(aid):
                st, res = self.start(aid, bpf_filter="tcp port 443")
                self.assertEqual(st, 200, res)
                cmd = [c for c in self.commands() if c["agent_id"] == aid]
                self.assertEqual([(c["shell"], c["status"]) for c in cmd], [(shell, "queued")])
                self.assertIn(tool, cmd[0]["script"])
                self.assertIn("443", cmd[0]["script"])

    def test_the_list_follows_the_command(self) -> None:
        self.start("syn-lin")
        self.assertEqual(self.listed()[0]["status"], "queued")
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            for c in st["commands"].values():
                c.update(status="completed", exit_code=0, stdout="Z9-CAPTURE 4096\n")
            self.rmm._save_state(self.d, st)
        row = self.listed()[0]
        self.assertEqual((row["status"], row["size_bytes"]), ("done", 4096))
        self.assertTrue(row["path"].startswith("/"))
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            for c in st["commands"].values():
                c.update(status="failed", exit_code=1, stdout="", stderr="tcpdump is not installed")
            self.rmm._save_state(self.d, st)
        row = self.listed()[0]
        self.assertEqual((row["status"], row["error"]), ("failed", "tcpdump is not installed"))

    def answer(self, **fields: object) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            for c in st["commands"].values():
                c.update(fields)
            self.rmm._save_state(self.d, st)

    def test_what_became_of_a_capture_outlives_the_command_history(self) -> None:
        self.start("syn-lin")
        self.answer(status="completed", stdout="Z9-CAPTURE 77\n")
        self.listed()
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["commands"] = {}
            self.rmm._save_state(self.d, st)
        row = self.listed()[0]
        self.assertEqual((row["status"], row["size_bytes"], "result" in row), ("done", 77, False))

    def test_an_endpoint_that_never_answers_is_not_shown_as_running(self) -> None:
        self.start("syn-lin")
        self.answer(status="timed_out")
        self.assertEqual((self.listed()[0]["status"], self.listed()[0]["error_key"]), ("failed", "pcapErrTimeout"))
        self.answer(status="cancelled")
        self.assertEqual(self.listed()[0]["status"], "cancelled")

    def test_windows_records_a_packet_once(self) -> None:
        self.start("syn-win")
        self.assertIn("--comp nics", self.commands()[0]["script"])

    def test_a_filter_cannot_carry_a_command(self) -> None:
        for bad in ("port 443' ; id ; '", "$(id)", "-z /bin/sh", "port 1\nid", "`id`"):
            for aid in ("syn-lin", "syn-win"):
                st, res = self.start(aid, bpf_filter=bad)
                self.assertEqual((st, res.get("error_key")), (400, "pcapErrFilter"), (aid, bad))
        self.assertEqual(self.commands(), [])

    def test_windows_says_which_filters_it_cannot_use(self) -> None:
        st, res = self.start("syn-win", bpf_filter="not arp and vlan 5")
        self.assertEqual((st, res.get("error_key")), (400, "pcapErrWinFilter"))
        self.assertEqual(self.start("syn-lin", bpf_filter="not arp and vlan 5")[0], 200)

    def test_an_unknown_endpoint_is_refused(self) -> None:
        self.assertEqual(self.start("nope")[0], 400)
        self.assertEqual(self.start("")[0], 400)
        self.assertEqual(self.listed(), [])

    def test_role_customers_and_confirmation(self) -> None:
        self.assertEqual(self.start("syn-lin", group="ugrp_viewer")[0], 403)
        self.assertEqual(self.start("syn-b", group=TECH_A)[0], 403)
        self.assertEqual(self.start("syn-lin", step=False)[1].get("step_up_required"), True)
        self.assertEqual(self.commands(), [])
        self.start("syn-b")
        st, res = self.start("syn-lin", group=TECH_A)
        self.assertEqual(st, 200, res)
        self.assertEqual({c["agent_id"] for c in self.listed(TECH_A)}, {"syn-lin"})

    def test_odd_numbers_are_kept_inside_the_limits(self) -> None:
        st, res = self.start("syn-lin", duration_sec=9999, max_mb=9999)
        self.assertEqual((st, res["capture"]["duration_sec"], res["capture"]["max_mb"]), (200, 60, 10))
        self.assertEqual(self.start("syn-lin", duration_sec="abc")[0], 200)

    # --- a capture straight in the inspector ---------------------------------------------------------------------

    def inspect(self, cid: str, sid: str, group: str = "ugrp_admins") -> tuple[int, dict]:
        st, raw, _ = self.raw("POST", "/api/v62/pcap/inspect", {"capture_id": cid, "session_id": sid}, headers={"X-LanMap-Rmm-Group": group})
        return st, json.loads(raw)

    def session(self, aid: str, answer) -> str:
        """A file manager session with a made-up helper on the endpoint; answer(request) -> its result."""
        import z9_file_relay as relay
        sid = relay.start_session(self.d, aid, "syn-tech", "ugrp_admins")["session_id"]
        self.addCleanup(relay._SESS.pop, sid, None)

        def helper() -> None:
            done: list[dict] = []
            while True:
                res = relay.agent_sync(aid, {"session_id": sid, "wait": 5, "results": done})
                if res.get("stop"):
                    return
                done = [{"id": r["id"], **answer(r)} for r in res["requests"]]
        t = threading.Thread(target=helper, daemon=True)
        t.start()
        self.addCleanup(t.join, 10)
        self.addCleanup(relay.stop_session, sid)
        return sid

    def test_the_inspector_reads_the_file_from_the_endpoint(self) -> None:
        import struct
        import z9_file_relay as relay
        frame = bytes(12) + b"\x08\x00" + bytes(46)
        pcap = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1) + (struct.pack("<IIII", 1, 0, len(frame), len(frame)) + frame) * 12000
        self.assertGreater(len(pcap), relay.CHUNK)
        cap, asked = self.start("syn-lin")[1]["capture"], []

        def answer(r: dict) -> dict:
            asked.append((r["op"], r["path"]))
            part = pcap[r["offset"]:r["offset"] + r["length"]]
            return {"ok": True, "data_b64": base64.b64encode(part).decode(), "size": len(pcap), "eof": r["offset"] + len(part) >= len(pcap)}
        sid = self.session("syn-lin", answer)
        st, res = self.inspect(cap["capture_id"], sid)
        self.assertEqual((st, res["ok"], res["total_packets"]), (200, True, 12000), res)
        self.assertEqual(set(asked), {("read", cap["path"])})
        self.assertGreater(len(asked), 1)
        self.assertTrue(relay._SESS[sid]["stop"], "the session stays open")

    def test_the_inspector_says_what_went_wrong(self) -> None:
        cap = self.start("syn-lin")[1]["capture"]["capture_id"]
        sid = self.session("syn-lin", lambda r: {"ok": False, "error": "No such file"})
        self.assertEqual(self.inspect(cap, sid)[1], {"ok": False, "error": "No such file"})
        sid = self.session("syn-lin", lambda r: {"ok": True, "data_b64": "eA==", "size": 99 * 1024 * 1024, "eof": False})
        self.assertEqual(self.inspect(cap, sid)[1].get("error_key"), "pcapErrFile")

    def test_the_inspector_stays_with_the_endpoint_of_the_capture(self) -> None:
        cap_a, cap_b = (self.start(a)[1]["capture"]["capture_id"] for a in ("syn-lin", "syn-b"))
        sid = self.session("syn-lin", lambda r: self.fail("read a file"))
        self.assertEqual(self.inspect(cap_b, sid, group=TECH_A)[0], 403)
        self.assertEqual(self.inspect(cap_a, sid, group="ugrp_viewer")[0], 403)
        for cid in (cap_b, "pcap_unknown"):
            self.assertEqual(self.inspect(cid, sid)[1].get("error_key"), "liveErrNotActive")

    @unittest.skipUnless(shutil.which("sh"), "no sh on this computer")
    def test_the_script_for_linux_runs(self) -> None:
        """With a made-up tcpdump: a capture, one that hits the size limit, and one that fails."""
        import z9_packet_capture as cap
        with tempfile.TemporaryDirectory() as td:
            fake = Path(td) / "tcpdump"
            if sys.platform == "win32":  # "timeout" is another program there
                (Path(td) / "timeout").write_bytes(b'#!/bin/sh\nshift 3\nexec "$@"\n')
            out = (Path(td) / "x.pcap").as_posix()
            env = {**os.environ, "PATH": td + os.pathsep + os.environ["PATH"]}
            for body, limit, want in (("printf 0123456789", 100, (0, 10)), ("printf 0123456789", 4, (0, 4)), ("echo 'no permission' >&2; exit 1", 100, (1, 0))):
                fake.write_bytes(f"#!/bin/sh\n{body}\n".encode())
                fake.chmod(0o755)
                p = subprocess.run(["sh", "-c", cap._unix_script(out, False, "any", "tcp port 443", 10, limit)], capture_output=True, text=True, env=env, timeout=30)
                self.assertEqual(p.returncode, want[0], p.stderr)
                self.assertEqual(os.path.exists(out), not want[0])
                self.assertIn(f"Z9-CAPTURE {want[1]}\n" if not want[0] else "no permission", p.stdout + p.stderr)
                self.assertFalse(os.path.exists(out + ".log"))

    @unittest.skipUnless(sys.platform == "win32", "PowerShell syntax check")
    def test_the_script_for_windows_is_valid(self) -> None:
        import z9_packet_capture as cap
        for flt in ("", "tcp port 443 and host 192.0.2.1"):
            script = cap._windows_script("C:\\ProgramData\\LAN-NOC-Agent\\captures\\x.pcapng", cap._windows_filter(flt) or "", 10, 5)
            check = "$e=$null; [void][Management.Automation.Language.Parser]::ParseInput([Console]::In.ReadToEnd(),[ref]$null,[ref]$e); $e.Count"
            p = subprocess.run(["powershell", "-NoProfile", "-Command", check], input=script, capture_output=True, text=True, timeout=60)
            self.assertEqual(p.stdout.strip(), "0", script)
        self.assertEqual(cap._windows_filter("tcp port 443 and host 192.0.2.1"), "-t TCP -p 443 -i 192.0.2.1")


if __name__ == "__main__":
    unittest.main()
