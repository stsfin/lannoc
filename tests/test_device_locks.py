"""War room device locks stop a restart, the remote edge ring shows only what is known, and plugins keep their edits."""
from __future__ import annotations

import unittest
from unittest import mock

from live_server import LiveServerCase

import z9_remote_edge
import z9_warroom
import z9_power_actions as power
import z9_rmm_agent as rmm
import z9_rmm_dispatch_routes as dispatch

MAP = {"meta": {"version": 3}, "links": [], "nodes": [
    {"id": "sw", "label": "Core Switch", "category": "switch", "ips": ["192.0.2.2"], "online": True},
    {"id": "wg", "label": "Road laptop", "category": "pc", "ips": ["10.8.0.7"], "online": False}]}


class Base(LiveServerCase):
    def setUp(self) -> None:
        self.save_map(MAP)
        self.use_emergency_session()  # it can be anybody, so the typed names count
        for f in ("v53_war_room.json", "v53_remote_edge.json"):
            (self.d / f).unlink(missing_ok=True)


class LockTests(Base):
    def lock(self, node: str = "sw", owner: str = "Alice", label: str = "Core Switch") -> None:
        self.assertEqual(self.call("POST", "/api/v53/warroom/lock", {"nodeId": node, "nodeLabel": label, "owner": owner})[0], 200)

    def test_a_locked_device_is_not_power_cycled(self) -> None:
        done = []
        with mock.patch.object(power, "power_cycle_plug", lambda saved, body: done.append(body["target"]) or {"ok": True}), \
                mock.patch.object(power, "remote_power_action", lambda *a, **k: done.append(a[1]) or {"ok": True}):
            cycle = lambda **b: self.call("POST", "/api/v33/power-cycle", {"kind": "shelly", "target": "192.0.2.2", **b})
            self.assertEqual(cycle()[0], 200)
            self.lock()
            st, res = cycle(engineer="Bob")
            self.assertEqual((st, res["error_key"], res["error_params"]), (409, "wrLocked", {"device": "Core Switch", "owner": "Alice", "min": 5}))
            self.assertEqual(self.call("POST", "/api/power-action", {"kind": "windows", "host": "192.0.2.2", "action": "reboot"})[0], 409)
            self.assertEqual(len(done), 1)
            self.assertEqual(cycle(engineer="Alice")[0], 200)  # the one who locked it
            self.assertEqual(cycle(target="192.0.2.99")[0], 200)  # another device
            self.assertEqual(cycle(engineer="Bob", override_lock=True)[0], 200)
        self.assertIn("device_lock_overridden", "".join(f.read_text(encoding="utf-8") for f in self.d.glob("*audit*")))

    def test_a_locked_endpoint_is_not_restarted(self) -> None:
        self.lock("sw")
        agents = {"agents": {"a1": {"agent_id": "a1", "hostname": "core switch"}, "a2": {"agent_id": "a2", "hostname": "other"}}}
        tok = rmm.issue_step_up_token(self.d)["step_up_token"]
        sent = []
        with mock.patch.object(dispatch, "_load_agents", lambda d: agents), \
                mock.patch.object(rmm, "queue_agent_reboot", lambda d, aid, **k: sent.append(aid) or {"ok": True}), \
                mock.patch.object(rmm, "run_bulk_rmm_action", lambda d, b, **k: sent.append(b["action"]) or {"ok": True}):
            go = lambda path, body: self.raw("POST", "/api/v56/rmm-agent/" + path, body, headers={"X-Z9-StepUp-Token": tok})[0]
            self.assertEqual((go("reboot", {"agent_id": "a1"}), go("reboot", {"agent_id": "a2"})), (409, 200))
            self.assertEqual(go("bulk-action", {"action": "reboot", "agent_ids": ["a2", "a1"]}), 409)
            self.assertEqual(go("bulk-action", {"action": "updates", "agent_ids": ["a1"]}), 200)
        self.assertEqual(sent, ["a2", "updates"])

    def test_only_the_owner_unlocks_without_a_confirmation(self) -> None:
        self.lock()
        un = lambda **b: self.call("POST", "/api/v53/warroom/unlock", {"nodeId": "sw", **b})
        self.assertEqual((un(owner="Bob")[0], un()[0], un(owner="Bob", force=True)[0]), (409, 409, 200))
        self.lock()
        self.assertEqual(un(owner="Alice")[1]["locks"], [])

    def test_a_signed_in_user_cannot_use_another_name(self) -> None:
        self.sm._update_settings_under_lock(lambda cur: cur.update({"businessMode": {"enabled": True}}))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.pop("businessMode", None))
        user = {"username": "bob", "permissions": ["map:read", "map:write", "settings:write"]}
        with mock.patch.object(self.sm, "bm_get_session_user", lambda saved, tok: user if tok == "bob" else None):
            st, raw, _ = self.raw("POST", "/api/v53/warroom/note", {"text": "Synthetic", "author": "Alice"}, token=False, headers={"X-Z9-Token": "bob"})
        self.assertEqual((st, z9_warroom.get_warroom_state(self.d)["notes"][0]["author"]), (200, "bob"), raw)


class RemoteEdgeTests(Base):
    def test_nothing_is_invented(self) -> None:
        url = "/api/v53/remote-edge"
        self.assertEqual(self.call("GET", url)[1]["active"], False)
        self.assertEqual(self.call("POST", url, {"provider": "wireguard"})[1]["error_key"], "reErrFields")
        self.call("POST", url, {"name": "Road laptop", "tunnelIp": "10.8.0.7"})
        self.call("POST", url, {"name": "Unknown", "tunnelIp": "10.8.0.9"})
        res = self.call("GET", url)[1]
        self.assertEqual([(p["name"], p["online"], p["latencyMs"], p["handshakeSec"]) for p in res["peers"]],
                         [("Road laptop", False, None, None), ("Unknown", None, None, None)])
        self.assertEqual((res["active"], res["onlineCount"], res["totalCount"]), (True, 0, 2))
        self.call("POST", url, {"enabled": False})
        self.assertEqual(self.call("GET", url)[1]["active"], False)

    def test_two_saved_in_the_same_moment_both_stay(self) -> None:
        with mock.patch.object(z9_warroom.time, "time", return_value=1798121623.0):
            for n in (1, 2):
                z9_remote_edge.save_remote_edge_peer(self.d, {"name": f"Syn {n}", "tunnelIp": f"10.8.0.{n}"})
        self.assertEqual(z9_remote_edge.get_remote_edge_peers(self.d)["totalCount"], 2)

    def test_vpn_mesh_devices(self) -> None:
        import z9_vpn_peers
        calls = []
        mesh = {"peers": [{"id": "1", "kind": "tailscale", "name": "syn-nas", "ip": "100.64.0.2", "online": True}]}
        with mock.patch.object(z9_vpn_peers, "fetch_vpn_mesh_peers", lambda saved: calls.append(1) or mesh):
            saved = {"vpnMesh": {"enabled": True, "provider": "tailscale", "apiToken": "syn"}}
            res = [z9_remote_edge.get_remote_edge_peers(self.d, saved, MAP) for _ in range(3)][-1]
        self.assertEqual((len(calls), res["onlineCount"], res["peers"][0]["name"]), (1, 1, "syn-nas"))


class PluginTests(Base):
    def test_the_sample_is_not_written_over(self) -> None:
        self.assertFalse(self.call("POST", "/api/v53/plugins/scaffold", {})[1]["kept"])
        f = self.d / "plugins" / "sample_ping_health.py"
        f.write_text("PLUGIN_META = {'name': 'Mine'}\n", encoding="utf-8")
        res = self.call("POST", "/api/v53/plugins/scaffold", {})[1]
        self.assertEqual((res["kept"], res["created"], "Mine" in f.read_text(encoding="utf-8")), (True, "sample_ping_health.py", True))


if __name__ == "__main__":
    unittest.main()
