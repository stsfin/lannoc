"""Batch 22: the RMM live session routes (z9_rmm_session_routes) through the router, with a synthetic endpoint
playing the agent's side: Remote Desktop frames and input, support chat both ways, the web terminal's output and input,
and a file manager read that the "agent" answers. Only the agent token check is stubbed."""
import _paths  # noqa: F401
import base64
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import z9_rmm_agent
import z9_rmm_session_routes
import z9_router

A = "/api/v56/rmm-agent/"
AGENTS = {"Bearer syn-win": "win1", "Bearer syn-lnx": "lnx1"}


class FakeHttp:
    def __init__(self, body=None, group="ugrp_admins", headers=None):
        self.sent = []
        self._body = body
        self._group = group
        self.headers = dict(headers or {})

    def _send_json(self, status, payload):
        self.sent.append((int(status), payload))

    def _read_json_body(self, allow_empty=True):
        if self._body is None and not allow_empty:
            raise ValueError("Empty request body")
        return self._body

    def _rmm_actor(self, step_up=None):
        return "synthetic-tech"

    def _rmm_group(self):
        return self._group


class RmmSessionRouteTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_b22_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        st = z9_rmm_agent._load_state(self.d)
        caps = {"read_only_telemetry": False, "remote_exec": True}
        st["agents"] = {
            "win1": {"agent_id": "win1", "hostname": "SYN-WIN-01", "os": "windows", "customer_id": "syn-a", "capabilities": dict(caps),
                     "signing_key": "c3luLWtleS13aW4x", "revoked": False, "features": ["fs-helper"], "agent_version": "5.24.0"},
            "lnx1": {"agent_id": "lnx1", "hostname": "syn-lnx-01", "os": "linux", "customer_id": "syn-a", "capabilities": dict(caps),
                     "signing_key": "c3luLWtleS1sbngx", "revoked": False, "features": ["fs-helper"], "agent_version": "5.24.0"},
        }
        z9_rmm_agent._save_state(self.d, st)
        self.step_up = False
        self.router = z9_router.Router(data_dir=lambda: self.d, module_enabled=lambda d, key: True, services={
            "step_up_available": lambda: self.step_up,
            "verify_step_up": lambda tok, user: {"operator": "syn-sso"} if tok == "syn-fresh" else None,
            "verify_admin_pin": lambda pin: False,
        })
        self.router.add(z9_rmm_session_routes)
        auth = mock.patch.object(z9_rmm_agent, "authenticate_rmm_agent",
                                 side_effect=lambda _d, hdr: {"agent_id": AGENTS[hdr], "hostname": "Synthetic user PC"} if hdr in AGENTS else None)
        auth.start()
        self.addCleanup(auth.stop)

    def call(self, method, path, body=None, qs=None, group="ugrp_admins", headers=None):
        http = FakeHttp(body, group, headers)
        self.assertTrue(self.router.dispatch(http, method, A + path, {k: [str(v)] for k, v in (qs or {}).items()}), path)
        return http.sent[-1]

    def agent(self, method, path, body=None, qs=None, token="Bearer syn-win"):
        return self.call(method, path, body, qs, headers={"Authorization": token})

    def test_route_count(self):
        self.assertEqual(len(z9_rmm_session_routes.ROUTES), 34)
        self.assertEqual(len({(m, p) for m, p, _, _ in z9_rmm_session_routes.ROUTES}), 34)

    def test_remote_desktop_both_ways(self):
        self.step_up = True
        st, res = self.call("POST", "rd/start", {"agent_id": "win1"})
        self.assertEqual((st, res.get("step_up_required")), (403, True))
        st, res = self.call("POST", "rd/start", {"agent_id": "win1", "reason": "Synthetic ticket"}, headers={"X-Z9-StepUp-Token": "syn-fresh"})
        self.assertEqual(st, 200, res)
        sid = res["session"]["session_id"]
        key = res["session"]["viewer"]
        self.addCleanup(z9_rmm_agent.stop_rd_session, self.d, sid)
        self.assertEqual(self.call("POST", "rd/start", {"agent_id": "win1"}, group="ugrp_viewer",
                                   headers={"X-Z9-StepUp-Token": "syn-fresh"})[1].get("error_key"), "rmmErrNoPermission")
        # in: the agent sends a frame, the operator's poll gets it
        frame = base64.b64encode(b"synthetic-jpeg").decode()
        st, res = self.agent("POST", "rd/agent-sync", {"session_id": sid, "status": "active", "frame_b64": frame, "no_inputs": True})
        self.assertEqual(st, 200, res)
        st, res = self.call("GET", "rd/poll", qs={"session_id": sid, "viewer": key, "since_frame": -1})
        self.assertEqual((st, res.get("frame_b64")), (200, frame), res)
        # out: operator input reaches the agent's next sync
        self.assertEqual(self.call("POST", "rd/input", {"session_id": sid, "viewer": key, "type": "text", "text": "syn-typed"})[0], 200)
        self.assertEqual(self.call("POST", "rd/input", {"session_id": sid, "viewer": key, "type": "format-disk"})[0], 400)
        st, res = self.agent("POST", "rd/agent-sync", {"session_id": sid})
        self.assertIn({"type": "text", "text": "syn-typed"}, res["inputs"])
        # chat both ways; another agent's token cannot read it
        self.assertEqual(self.call("POST", "rd/chat", {"session_id": sid, "viewer": key, "text": "Hello from the tech"})[0], 200)
        self.assertEqual(self.agent("POST", "rd/agent-chat", {"session_id": sid, "text": "Hello from the user"})[0], 200)
        st, res = self.agent("GET", "rd/agent-chat", qs={"session_id": sid})
        self.assertEqual([m["text"] for m in res["messages"]], ["Hello from the tech", "Hello from the user"])
        st, res = self.call("GET", "rd/chat", qs={"session_id": sid, "viewer": key})
        self.assertEqual(len(res["messages"]), 2)
        self.assertEqual(self.agent("GET", "rd/agent-chat", qs={"session_id": sid}, token="Bearer syn-lnx")[0], 404)
        self.assertEqual(self.agent("GET", "rd/agent-chat", qs={"session_id": sid}, token="Bearer nope"),
                         (401, {"ok": False, "error": "Invalid or revoked agent token"}))
        self.assertEqual(self.agent("POST", "rd/agent-sync", {"session_id": sid}, token="Bearer nope"),
                         (401, {"ok": False, "error": "Invalid agent Bearer token", "stop": True}))
        # WebRTC signalling: refused while the setting is off; then the offer reaches the agent and its answer comes back
        offer = {"session_id": sid, "viewer": key, "kind": "offer", "sdp": "v=0 syn-offer"}
        st, res = self.call("POST", "rd/rtc/signal", offer)
        self.assertEqual((st, res.get("disabled")), (400, True))
        self.call("POST", "rd/webrtc-config", {"enabled": True})
        self.assertEqual(self.call("POST", "rd/rtc/signal", offer)[0], 200)
        st, res = self.agent("GET", "rd/rtc/agent-signal", qs={"session_id": sid})
        self.assertEqual(st, 200, res)
        self.assertIn("syn-offer", str(res))
        st, res = self.agent("POST", "rd/rtc/agent-signal", {"session_id": sid, "kind": "answer", "sdp": "v=0 syn-answer"})
        self.assertEqual(st, 200, res)
        st, res = self.call("GET", "rd/rtc/signal", qs={"session_id": sid, "viewer": key})
        self.assertIn("syn-answer", str(res))
        # stop: the agent is told to stop
        self.assertEqual(self.call("POST", "rd/stop", {"session_id": sid, "viewer": key})[1]["stopped"], True)
        self.assertTrue(self.agent("POST", "rd/agent-sync", {"session_id": sid})[1].get("stop"))
        self.assertEqual(self.call("GET", "rd/poll", qs={"session_id": "rd_nope"})[0], 404)

    def test_webrtc_setting_round_trip(self):
        self.assertEqual(self.call("GET", "rd/webrtc-config"), (200, {"ok": True, "enabled": False}))
        self.assertEqual(self.call("POST", "rd/webrtc-config", {"enabled": True}), (200, {"ok": True, "enabled": True}))
        self.assertEqual(self.call("GET", "rd/webrtc-config"), (200, {"ok": True, "enabled": True}))

    def test_terminal_both_ways(self):
        st, res = self.call("POST", "pty/start", {"agent_id": "lnx1"}, group="ugrp_support")
        self.assertEqual((st, res.get("error_key")), (403, "rmmErrNoPermission"))
        st, res = self.call("POST", "pty/start", {"agent_id": "lnx1", "shell": "bash"})
        self.assertEqual(st, 200, res)
        sid = res["session_id"]
        key = res["viewer"]
        self.addCleanup(z9_rmm_agent.stop_pty_session, self.d, sid)
        st, res = self.agent("POST", "pty/agent-sync", {"session_id": sid, "output": "syn@host:~$ "}, token="Bearer syn-lnx")
        self.assertEqual(st, 200, res)
        st, res = self.call("GET", "pty/poll", qs={"session_id": sid, "viewer": key, "since_seq": 0})
        self.assertIn("syn@host:~$ ", "".join(c.get("data", "") for c in res["chunks"]))
        self.assertEqual(self.call("POST", "pty/input", {"session_id": sid, "viewer": key, "data": "uptime\n"})[0], 200)
        st, res = self.agent("POST", "pty/agent-sync", {"session_id": sid}, token="Bearer syn-lnx")
        self.assertIn("uptime\n", res["inputs"])
        self.assertEqual(self.agent("POST", "pty/agent-sync", {"session_id": sid}, token="Bearer syn-win")[0], 400)
        self.assertEqual(self.call("POST", "pty/stop", {"session_id": sid, "viewer": key})[0], 200)
        self.assertEqual(self.call("GET", "pty/poll", qs={"session_id": "pty_nope"})[0], 404)

    def test_file_manager_read_answered_by_the_agent(self):
        st, res = self.call("POST", "fs/start", {"agent_id": "lnx1"})
        self.assertEqual(st, 200, res)
        sid = res["session_id"]
        self.addCleanup(lambda: self.call("POST", "fs/stop", {"session_id": sid}))
        data = base64.b64encode(b"synthetic file").decode()

        def endpoint():
            for _ in range(40):
                _, r = self.agent("POST", "fs/agent-sync", {"session_id": sid, "wait": 0.5}, token="Bearer syn-lnx")
                for q in r.get("requests") or []:
                    self.agent("POST", "fs/agent-sync", {"session_id": sid, "results": [
                        {"id": q["id"], "ok": True, "data_b64": data, "eof": True, "size": 14}]}, token="Bearer syn-lnx")
                    return

        t = threading.Thread(target=endpoint, daemon=True)
        t.start()
        st, res = self.call("POST", "fs/request", {"session_id": sid, "op": "read", "path": "/tmp/syn.txt"})
        t.join(5)
        self.assertEqual((st, res.get("ok"), res.get("data_b64")), (200, True, data), res)
        st, res = self.call("GET", "fs/status", qs={"session_id": sid})
        self.assertEqual((st, res.get("status"), res.get("connected")), (200, "active", True), res)
        self.assertEqual(self.agent("POST", "fs/agent-sync", {"session_id": sid}, token="Bearer syn-win")[0], 400)

    def test_websocket_routes_need_an_upgrade(self):
        for path in ("rd/ws", "pty/ws"):
            self.assertEqual(self.call("GET", path, qs={"session_id": "x"}), (426, {"ok": False, "error": "WebSocket upgrade required"}))

    def test_a_page_of_another_address_gets_no_websocket(self):
        import serve_map
        own = {"Upgrade": "websocket", "Sec-WebSocket-Key": "c3ludGhldGljLWtleS0xMg==", "Host": "noc.example:8080", "Cookie": "synthetic"}
        with mock.patch.object(FakeHttp, "_request_origin_allowed", serve_map.Z9Handler._request_origin_allowed, create=True), \
                mock.patch("z9_ws.accept_ws", return_value=None) as accepted, \
                mock.patch.object(z9_rmm_session_routes, "session_allowed", return_value=True), \
                mock.patch.object(z9_rmm_agent, "rd_operator_poll", return_value={"ok": True}), \
                mock.patch.object(z9_rmm_agent, "pty_operator_poll", return_value={"ok": True}):
            for path in ("rd/ws", "pty/ws"):
                for origin in ("https://other.example", "https://wiki.noc.example", "http://noc.example:9000", "null"):
                    self.assertEqual(self.call("GET", path, qs={"session_id": "x"}, headers={**own, "Origin": origin})[0], 403, (path, origin))
                accepted.assert_not_called()
                http = FakeHttp(headers={**own, "Origin": "http://noc.example:8080"})
                self.router.dispatch(http, "GET", A + path, {"session_id": ["x"]})
                self.assertEqual((http.sent, accepted.call_count), ([], 1), path)
                accepted.reset_mock()


if __name__ == "__main__":
    unittest.main()
