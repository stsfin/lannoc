"""Phase 31.1 synthetic verification tests: WebRTC signaling relay, ICE fallback, 30/60 FPS & VP8/H.264."""

from __future__ import annotations

import _paths  # noqa: F401
import tempfile
import unittest
from pathlib import Path

import z9_rmm_agent as rmm


class Phase31WebRtcRdTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        tok = rmm.create_enrollment_token(self.data_dir, label="rtc-test", allow_remote_exec=True, allow_unattended_rd=True)["token"]
        reg = rmm.register_rmm_agent(self.data_dir, {"enroll_token": tok, "hostname": "rd-win1", "os": "windows", "arch": "x86_64", "agent_version": "5.22.0", "allow_remote_exec": True})
        self.agent_id = reg["agent_id"]
        rmm.ingest_agent_telemetry(self.data_dir, self.agent_id, {"cpu_pct": 5})
        st = rmm.start_rd_session(self.data_dir, self.agent_id, operator="tech")
        self.assertTrue(st["ok"])
        self.sid = st.get("session_id") or (st.get("session") or {}).get("session_id")

    def tearDown(self) -> None:
        rmm.stop_rd_session(self.data_dir, self.sid)
        self._tmp.cleanup()

    def test_webrtc_offer_answer_ice_and_ws_fallback(self) -> None:
        # WebRTC is off by default (it makes the browser contact STUN servers): turn it on first.
        rmm.set_rd_webrtc_config(self.data_dir, {"enabled": True})
        # Operator sends SDP offer
        r_off = rmm.rd_rtc_signal(self.data_dir, self.sid, "operator", {"kind": "offer", "sdp": "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n"})
        self.assertTrue(r_off["ok"])
        self.assertEqual(r_off["rtc_state"], "offering")
        self.assertTrue(r_off["ice_servers"])

        # Agent polls & receives offer
        ag_poll = rmm.rd_rtc_poll(self.data_dir, self.sid, "agent", since_ice=0, agent_id=self.agent_id)
        self.assertTrue(ag_poll["ok"])
        self.assertIn("m=video", ag_poll["offer"]["sdp"])

        # Wrong agent_id must be rejected
        wrong = rmm.rd_rtc_poll(self.data_dir, self.sid, "agent", since_ice=0, agent_id="other-agent")
        self.assertFalse(wrong["ok"])

        # Operator & agent exchange ICE candidates + answer
        rmm.rd_rtc_signal(self.data_dir, self.sid, "operator", {"kind": "ice", "candidate": {"candidate": "candidate:1 1 UDP 1 192.168.50.10 50000 typ host"}})
        rmm.rd_rtc_signal(self.data_dir, self.sid, "agent", {"kind": "answer", "sdp": "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n"}, agent_id=self.agent_id)
        rmm.rd_rtc_signal(self.data_dir, self.sid, "agent", {"kind": "ice", "candidate": {"candidate": "candidate:2 1 UDP 1 192.168.50.20 50001 typ host"}}, agent_id=self.agent_id)

        op_poll = rmm.rd_rtc_poll(self.data_dir, self.sid, "operator", since_ice=0)
        self.assertTrue(op_poll["ok"])
        self.assertIn("m=video", op_poll["answer"]["sdp"])
        self.assertEqual(len(op_poll["ice_candidates"]), 1)

        # Connected -> transport_mode=webrtc; fallback_ws -> transport_mode=ws
        rmm.rd_rtc_signal(self.data_dir, self.sid, "operator", {"kind": "state", "state": "connected"})
        self.assertEqual(rmm.rd_operator_poll(self.sid)["transport_mode"], "webrtc")
        rmm.rd_rtc_signal(self.data_dir, self.sid, "operator", {"kind": "state", "state": "fallback_ws"})
        self.assertEqual(rmm.rd_operator_poll(self.sid)["transport_mode"], "ws")

    def test_fps_vp8_and_hw_encoder_telemetry(self) -> None:
        self.assertTrue(rmm.rd_operator_input(self.sid, {"type": "codec", "codec": "vp8"})["ok"])
        self.assertTrue(rmm.rd_operator_input(self.sid, {"type": "fps", "fps": 30})["ok"])
        self.assertTrue(rmm.rd_operator_input(self.sid, {"type": "fps", "fps": 999})["ok"])  # clamped to 60
        self.assertEqual(rmm.rd_operator_poll(self.sid)["target_fps"], 60)

        sync = rmm.rd_agent_sync(self.data_dir, self.agent_id, {
            "session_id": self.sid,
            "status": "active",
            "actual_fps": 29.8,
            "hw_encoder": "h264_nvenc",
            "no_inputs": True,
        })
        self.assertTrue(sync["ok"])
        poll = rmm.rd_operator_poll(self.sid)
        self.assertEqual(poll["actual_fps"], 29.8)
        self.assertEqual(poll["hw_encoder"], "h264_nvenc")

    def _video(self, *frames: tuple[str, bool], codec: str = "h264") -> None:
        import base64
        chunks = [{"b64": base64.b64encode(x.encode("latin-1")).decode(), "key": k} for x, k in frames]
        one = {"video_chunk_b64": chunks[0]["b64"], "video_keyframe": chunks[0]["key"]}  # agents up to 5.39
        rmm.rd_agent_sync(self.data_dir, self.agent_id, {
            "session_id": self.sid, "status": "active", "no_inputs": True, "video_codec": codec, **(one if len(chunks) == 1 else {"video_chunks": chunks})})

    def _seen(self, since: int = -1) -> tuple[list[tuple[str, bool]], int]:
        import base64
        p = rmm.rd_operator_poll(self.sid, since)
        return [(base64.b64decode(c["b64"]).decode("latin-1"), c["key"]) for c in p["video_chunks"]], p["frame_seq"]

    def test_a_slow_page_gets_every_video_frame(self) -> None:
        self._video(("early", False))
        self.assertEqual(self._seen()[0], [], "there is no key frame that it builds on")
        self._video(("K1", True))
        _, seq = self._seen()
        self._video(("d2", False), ("d3", False))
        self._video(("d4", False))
        self.assertEqual(self._seen(seq)[0], [("d2", False), ("d3", False), ("d4", False)])
        self.assertEqual(self._seen()[0][0], ("K1", True), "a page that joins starts from the key frame")
        self._video(("K5", True))
        self.assertEqual(self._seen(seq)[0], [("K5", True)], "nothing before it is needed any more")

    def test_vp9_key_frames_are_read_from_the_frame(self) -> None:
        self._video(("\x82key", True), ("\x86delta", False), codec="vp9")
        self._video(("\x82key again", False), codec="vp9")
        self.assertEqual([k for _, k in self._seen()[0]], [True])


if __name__ == "__main__":
    unittest.main()
