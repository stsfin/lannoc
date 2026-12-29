"""Flows and self-healing leave a device alone while somebody has locked it in the war room."""
from __future__ import annotations

import json
import time
import unittest
from unittest import mock

from http_recorder import Recorder
from live_server import LiveServerCase

import z9_alert_routing
import z9_ansible as ansible
import z9_ansible_bridge as ansible_bridge
import z9_flow_blocks
import z9_flow_engine
import z9_docker_actions
import z9_proxmox
import z9_rmm_agent as rmm
import z9_self_healing as advisor
import z9_smart_plugs as plugs
import z9_warroom as wr

MAP = {"meta": {"version": 3}, "links": [], "nodes": [
    {"id": "sw", "label": "Core Switch", "category": "switch", "ips": ["192.0.2.2"], "online": False},
    {"id": "pve", "label": "pve1", "category": "server", "ips": ["192.0.2.20"], "online": True}]}
PLUG = "192.0.2.77"
REAL_PLUG_SWITCH = plugs.power_cycle_plug  # setUp puts a stand-in in its place


class AutomationLockTests(LiveServerCase):
    def setUp(self) -> None:
        self.save_map(MAP)
        self.use_emergency_session()  # it can be anybody, so the typed names count
        (self.d / "v53_war_room.json").unlink(missing_ok=True)
        wr._skips_noted.clear()
        self.done: list[str] = []
        self.before = 0
        self.before = self.audits()

        def did(name: str, i: int):
            return lambda *a, **k: self.done.append(f"{name} {a[i]['target'] if isinstance(a[i], dict) else a[i]}") or {"ok": True, "job": {"id": "j1"}}
        for target, name, fake in (
                (plugs, "power_cycle_plug", did("plug", 1)), (z9_proxmox, "run_proxmox_quick_action", did("vm", 3)),
                (z9_docker_actions, "run_docker_quick_action", did("container", 0)), (ansible, "run_playbook_async", did("playbook", 2)),
                (ansible, "wait_for_job", lambda jid: {"status": "success", "exitCode": 0, "output": ""}),
                (ansible_bridge, "trigger_bridge_template", did("template", 1)), (z9_flow_blocks, "run_remote_script", lambda d, **k: did("ssh", 0)(k["host"])),
                (rmm, "dispatch_signed_command", did("script", 1))):
            p = mock.patch.object(target, name, fake)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(rmm, "list_rmm_agents", lambda d: {"agents": [{"agent_id": "a1", "hostname": "core switch", "online": True}]})
        p.start()
        self.addCleanup(p.stop)

    def lock(self, node: str = "sw", label: str = "Core Switch") -> None:
        self.assertTrue(wr.acquire_device_lock(self.d, {"nodeId": node, "nodeLabel": label}, actor="Alice")["ok"])

    def unlock(self) -> None:
        (self.d / "v53_war_room.json").unlink()

    def audits(self) -> int:
        return "".join(f.read_text(encoding="utf-8") for f in self.d.glob("*audit*")).count("device_lock_respected") - self.before

    def block(self, ntype: str, cfg: dict, dry: bool = False, **ctx) -> dict:
        saved = {"v41Flows": [{"id": "f", "name": "Syn flow", "nodes": [{"id": "n", "type": ntype, "cfg": cfg}], "edges": []}]}
        with mock.patch.object(z9_flow_engine, "list_flows", lambda s: saved["v41Flows"]):
            return z9_flow_engine.execute_flow(saved, MAP, self.d, "f", dry_run=dry, initial_ctx=ctx)["trace"][0]

    def test_flow_blocks_skip_a_locked_device(self) -> None:
        by = {"node.ip": "192.0.2.2"}
        cases = [("act_plug", {"target": "192.0.2.2"}, {}), ("act_plug", {"target": PLUG}, by), ("act_docker", {"container": "web", "host": "192.0.2.2"}, {}),
                 ("act_proxmox", {"node": "pve1", "vmid": "105"}, {}), ("act_ansible", {"playbook": "a.yml", "limit": "other,192.0.2.2"}, {}),
                 ("act_ansible", {"playbook": "a.yml"}, by), ("act_semaphore", {"templateId": "4"}, by), ("act_bash_ssh", {"host": "192.0.2.2", "script": "id"}, {}),
                 ("act_rmm_script", {"agentId": "a1", "script": "id"}, {})]
        for ntype, cfg, ctx in cases:
            self.assertEqual(self.block(ntype, cfg, **ctx)["branch"], "ok", ntype)
        self.assertEqual(len(self.done), len(cases))
        self.lock()
        self.lock("pve", "pve1")
        for ntype, cfg, ctx in cases:
            step = self.block(ntype, cfg, **ctx)
            self.assertEqual((step["branch"], step.get("skipped")), ("fail", True), ntype)
            self.assertIn("locked by Alice", step["detail"])
        self.assertTrue(self.block("rmm_restart_service", {"agentId": "a1", "service": "x"}).get("skipped"))
        self.assertEqual(len(self.done), len(cases))
        self.assertEqual(self.audits(), 2)  # one line per lock, not per try

    def test_other_devices_and_harmless_blocks_go_on(self) -> None:
        self.lock()
        self.assertEqual(self.block("act_plug", {"target": PLUG})["branch"], "ok")
        self.assertEqual(self.block("act_docker", {"container": "web"})["branch"], "ok")
        self.assertNotIn("skipped", self.block("act_plug", {"target": "192.0.2.2"}, dry=True))
        with mock.patch.object(z9_flow_blocks, "send_wol_magic_packet", did := mock.Mock()):
            self.assertEqual(self.block("act_wol", {"mac": "02:00:00:00:00:01"}, **{"node.ip": "192.0.2.2"})["branch"], "ok")
        did.assert_called_once()

    def rules(self, action: str = "power_cycle", through: str = PLUG) -> dict:
        return {"v40SelfHeal": [{"id": "r", "enabled": True, "target": "192.0.2.2", "offlineMin": 1, "cooldownMin": 15, "action": action, "actionTarget": through}]}

    def test_self_healing_waits_for_the_lock(self) -> None:
        advisor._SELF_HEAL_OFFLINE_SINCE.clear()
        self.addCleanup(advisor._SELF_HEAL_OFFLINE_SINCE.clear)
        saved = self.rules()
        advisor._SELF_HEAL_OFFLINE_SINCE["r"] = time.time() - 120
        self.lock()
        for first in (True, False):
            self.assertEqual(advisor.due_self_heal_rules(saved, MAP), ["r"])
            res = advisor.execute_self_heal_rule(saved, MAP, self.d, "r")
            self.assertEqual((res["ok"], res["skipped"], res["first"]), (False, True, first))
        self.assertEqual((self.done, self.audits()), ([], 1))
        self.unlock()
        self.assertTrue(advisor.execute_self_heal_rule(saved, MAP, self.d, "r")["ok"])  # the lock is gone, the device still offline
        self.assertEqual(self.done, [f"plug {PLUG}"])
        self.assertEqual(advisor.due_self_heal_rules(saved, MAP), [])  # now the cooldown applies

    def test_every_self_healing_action(self) -> None:
        self.lock()
        for action, through in (("ansible_playbook", "a.yml"), ("ansible_semaphore", "4"), ("docker_restart", "web"), ("proxmox_reboot", "pve1/105")):
            self.assertTrue(advisor.execute_self_heal_rule(self.rules(action, through), MAP, self.d, "r").get("skipped"), action)
        self.unlock()
        self.lock("pve", "pve1")
        self.assertTrue(advisor.execute_self_heal_rule(self.rules("proxmox_reboot", "pve1/105"), MAP, self.d, "r").get("skipped"))
        self.assertTrue(advisor.execute_self_heal_rule(self.rules("docker_restart", "web@192.0.2.20:2375"), MAP, self.d, "r").get("skipped"))
        self.assertEqual(self.done, [])
        self.lock()
        with mock.patch.object(z9_alert_routing, "send_routed_alert", return_value={"ok": True}) as sent:
            self.assertTrue(advisor.execute_self_heal_rule(self.rules("alert", ""), MAP, self.d, "r")["ok"])  # an alert is always sent
        sent.assert_called_once()

    def test_the_run_button_asks(self) -> None:
        self.sm._update_settings_under_lock(lambda cur: cur.update(self.rules()))
        self.addCleanup(self.sm._update_settings_under_lock, lambda cur: cur.pop("v40SelfHeal", None))
        self.lock()
        run = lambda **b: self.call("POST", "/api/v40/self-heal/run", {"id": "r", **b})
        st, res = run(engineer="Bob")
        self.assertEqual((st, res["error_key"], self.done), (409, "wrLocked", []))
        self.assertEqual(run(engineer="Bob", override_lock=True)[0], 200)
        self.assertEqual(run(engineer="Alice")[0], 200)
        self.assertEqual(len(self.done), 2)

    def test_a_home_assistant_plug_is_switched_off_and_on(self) -> None:
        ha = Recorder(lambda m, p, b: (200, []))
        self.addCleanup(ha.close)
        saved = {**self.rules(through="switch.rack"), "homeAssistant": {"url": ha.url, "token": "syn"}}
        with mock.patch.object(plugs, "power_cycle_plug", REAL_PLUG_SWITCH), mock.patch.object(plugs.time, "sleep"):
            self.assertTrue(advisor.execute_self_heal_rule(saved, MAP, self.d, "r")["ok"])
        self.assertEqual([(c[1], c[2]) for c in ha.calls], [(f"/api/services/switch/turn_{way}", {"entity_id": "switch.rack"}) for way in ("off", "on")])


if __name__ == "__main__":
    unittest.main()
