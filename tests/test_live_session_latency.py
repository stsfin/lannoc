import _paths  # noqa: F401

import http.server
import json
import socketserver
import tempfile
import threading
import time
import unittest
from pathlib import Path

import z9_rmm_web_terminal as wt
import z9_session_log as slog
import z9_win_pty as win_pty


class _KeepAliveHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    connections = set()
    requests_seen = 0
    drop_next = False

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        cls = type(self)
        cls.connections.add(self.client_address)
        cls.requests_seen += 1
        n = int(self.headers.get("Content-Length") or "0")
        body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        if cls.drop_next:
            cls.drop_next = False
            self.close_connection = True
            self.connection.close()
            return
        resp = json.dumps({"ok": True, "echo": body.get("n"), "conn": self.client_address[1]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resp)))
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        self.wfile.write(resp)


class _ReusableServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class LiveSessionLatencyTests(unittest.TestCase):
    def test_pty_relay_post_reuses_keepalive_connection_and_recovers(self):
        """_PTY_RELAY_PY's post() keeps a persistent TCP connection per thread and reconnects once on drop."""
        # Extract the connection/post helper block from _PTY_RELAY_PY up to `m,s=pty.openpty()`.
        src = wt._PTY_RELAY_PY.replace("__SID__", "pty_ka_test")
        head = src.split("m,s=pty.openpty()")[0]
        # Replace config-loading lines with our local test server URL.
        _KeepAliveHandler.connections = set()
        _KeepAliveHandler.requests_seen = 0
        _KeepAliveHandler.drop_next = False
        srv = _ReusableServer(("127.0.0.1", 0), _KeepAliveHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            ns = {}
            # Inject minimal setup + helper functions from _PTY_RELAY_PY (skip config file discovery).
            helper_part = head[head.index("def _pin_ok"):]
            preamble = (
                "import hashlib,http.client,json,re,ssl,threading,urllib.parse\n"
                f"cfg={{'server':'http://127.0.0.1:{port}','agent_token':'tok123'}}\n"
                "u=urllib.parse.urlparse(cfg['server']+'/api/v56/rmm-agent/pty/agent-sync')\n"
                "tok=cfg['agent_token']\n"
                "sid='pty_ka_test'\n"
            )
            exec(preamble + helper_part, ns)
            post = ns["post"]
            drop = ns["_drop"]
            try:
                r1 = post({"n": 1}, 5)
                r2 = post({"n": 2}, 5)
                r3 = post({"n": 3}, 5)
                self.assertEqual([r1["echo"], r2["echo"], r3["echo"]], [1, 2, 3])
                # All 3 calls reused the exact same client TCP port (1 connection, not 3).
                self.assertEqual(len(_KeepAliveHandler.connections), 1)
                self.assertEqual(r1["conn"], r2["conn"])
                self.assertEqual(r2["conn"], r3["conn"])

                # Simulate server abruptly dropping the keep-alive socket: post() must reconnect and succeed.
                _KeepAliveHandler.drop_next = True
                r4 = post({"n": 4}, 5)
                self.assertEqual(r4["echo"], 4)
                self.assertEqual(len(_KeepAliveHandler.connections), 2)
            finally:
                drop()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_pty_recording_writes_outside_lock_and_persists(self):
        """pty_operator_input and pty_agent_sync must record typed lines and output without holding _PTY_LOCK."""
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            sid = "pty_rec_lock_test"
            aid = "ag_rec_1"
            now = time.time()
            with wt._PTY_LOCK:
                wt._PTY_SESSIONS[sid] = {
                    "session_id": sid,
                    "agent_id": aid,
                    "status": "active",
                    "stop": False,
                    "started_ts": now,
                    "last_activity_ts": now,
                    "idle_timeout_sec": 600,
                    "agent_seen_ts": now,
                    "browser_seen_ts": now,
                    "next_seq": 1,
                    "chunks": [],
                    "input_queue": [],
                    "transcript": [],
                    "line_buf": "",
                    "pw_prompt": False,
                    "data_dir": str(d),
                }
            try:
                lock_held_during_rec = []
                orig_rec = slog.rec_append

                def spy_rec(*args, **kwargs):
                    # Verify we are NOT holding _PTY_LOCK from another thread's perspective.
                    other_can_acquire = []

                    def probe():
                        got = wt._PTY_LOCK.acquire(blocking=False)
                        other_can_acquire.append(got)
                        if got:
                            wt._PTY_LOCK.release()

                    th = threading.Thread(target=probe)
                    th.start()
                    th.join(timeout=2)
                    lock_held_during_rec.append(not other_can_acquire[0])
                    return orig_rec(*args, **kwargs)

                slog.rec_append = spy_rec
                try:
                    r_in = wt.pty_operator_input(sid, "whoami\r")
                    self.assertTrue(r_in["ok"])
                    r_out = wt.pty_agent_sync(d, aid, {"session_id": sid, "output": "root\r\n"})
                    self.assertTrue(r_out["ok"])
                finally:
                    slog.rec_append = orig_rec

                self.assertEqual(lock_held_during_rec, [False, False])
                rec_path = slog._rec_path(d, sid)
                self.assertIsNotNone(rec_path)
                raw = rec_path.read_text(encoding="utf-8")
                self.assertIn("whoami", raw)
                self.assertIn("root", raw)
            finally:
                with wt._PTY_LOCK:
                    wt._PTY_SESSIONS.pop(sid, None)

    def test_output_sent_again_is_shown_and_recorded_once(self):
        with tempfile.TemporaryDirectory() as td:
            d, sid, aid, now = Path(td), "pty_again_test", "ag_again", time.time()
            with wt._PTY_LOCK:
                wt._PTY_SESSIONS[sid] = {
                    "session_id": sid, "agent_id": aid, "status": "active", "stop": False, "started_ts": now,
                    "last_activity_ts": now, "idle_timeout_sec": 600, "agent_seen_ts": now, "browser_seen_ts": now,
                    "next_seq": 1, "chunks": [], "input_queue": [], "transcript": [], "line_buf": "",
                    "pw_prompt": False, "data_dir": str(d),
                }
            try:
                def send(text, **more):
                    self.assertTrue(wt.pty_agent_sync(d, aid, {"session_id": sid, "output": text, **more})["ok"])
                send("one\r\n", out_n=1)
                send("one\r\n", out_n=1)
                send("two\r\n", out_n=2)
                send("two\r\n", out_n=3)  # the same text again on purpose
                send("old\r\n")  # a relay from before the numbers
                send("old\r\n")
                got = [c["data"].strip() for c in wt._PTY_SESSIONS[sid]["chunks"]]
                self.assertEqual(got, ["one", "two", "two", "old", "old"])
                raw = slog._rec_path(d, sid).read_text(encoding="utf-8")
                self.assertEqual(raw.count("one"), 1)
                self.assertEqual(raw.count("two"), 2)
            finally:
                with wt._PTY_LOCK:
                    wt._PTY_SESSIONS.pop(sid, None)

    def test_relays_number_their_output(self):
        self.assertIn("'out_n':out_n", wt._PTY_RELAY_PY)
        self.assertIn('b["out_n"] = ++outN;', win_pty.WIN_PTY_CS)

    def test_win_pty_uses_keepalive_and_event_wakeup(self):
        cs = win_pty.WIN_PTY_CS
        self.assertIn("rq.KeepAlive = true;", cs)
        self.assertNotIn("rq.KeepAlive = false;", cs)
        self.assertIn("ServicePointManager.DefaultConnectionLimit = 4;", cs)
        self.assertIn("ServicePointManager.Expect100Continue = false;", cs)
        self.assertIn("AutoResetEvent outReady", cs)
        self.assertIn("outReady.Set();", cs)
        self.assertIn("outReady.WaitOne(25);", cs)


if __name__ == "__main__":
    unittest.main()
