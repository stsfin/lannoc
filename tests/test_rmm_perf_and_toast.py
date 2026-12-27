"""Synthetic tests for RMM state/policy read caching and RD toast/chat UI fixes."""
from __future__ import annotations

import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _paths  # noqa: F401
import lannoc_policies
import lannoc_rmm_agent

ROOT = Path(__file__).resolve().parents[1]


class TestRmmStateCache(unittest.TestCase):
    def test_load_state_ro_hits_cache_and_invalidates_on_save_and_external_write(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            lannoc_rmm_agent._STATE_CACHE.clear()
            st0 = lannoc_rmm_agent._base_state()
            st0["customers"] = [{"id": "c1", "name": "Acme"}]
            lannoc_rmm_agent._save_state(d, st0)

            real_loads = json.loads
            with mock.patch("json.loads", side_effect=real_loads) as m_loads:
                r1 = lannoc_rmm_agent.list_customers(d)
                r2 = lannoc_rmm_agent.list_script_library(d)
                r3 = lannoc_rmm_agent.list_rmm_schedules(d)
                r4 = lannoc_rmm_agent.list_user_groups(d)
                self.assertEqual(m_loads.call_count, 1, "The first read after a save parses the file once, the rest hit the cache")
                r5 = lannoc_rmm_agent.list_rmm_agents(d)  # reads its own copy
                self.assertEqual(len(r1["customers"]), 1)
                self.assertTrue(r2["ok"] and r3["ok"] and r4["ok"] and r5["ok"])

            # External write on disk with different size/mtime must invalidate cache
            p = lannoc_rmm_agent._state_path(d)
            ext = json.loads(p.read_text(encoding="utf-8"))
            ext["customers"].append({"id": "c2", "name": "Globex Corp"})
            p.write_text(json.dumps(ext), encoding="utf-8")
            os.utime(p, (p.stat().st_atime + 2, p.stat().st_mtime + 2))
            r_after = lannoc_rmm_agent.list_customers(d)
            self.assertEqual([c["id"] for c in r_after["customers"]], ["c1", "c2"])

    def test_callers_cannot_change_what_later_reads_see(self):
        r = lannoc_rmm_agent

        def spoil(v):
            """Changes everything a caller got back, at every depth."""
            if isinstance(v, dict):
                for k in list(v):
                    spoil(v[k])
                    if not isinstance(v[k], (dict, list)):
                        v[k] = "spoiled"
                v["spoiled"] = True
            elif isinstance(v, list):
                for i in v:
                    spoil(i)
                v.append("spoiled")

        with tempfile.TemporaryDirectory() as td, mock.patch.object(r, "_maybe_auto_refresh_release"):
            d = Path(td)
            st = r._load_state(d)
            st["agents"]["syn1"] = {"agent_id": "syn1", "hostname": "SYN-1", "customer_id": "c1", "telemetry": {"cpu_pct": 5, "disks": [{"mount": "C:"}]}}
            st["commands"]["x1"] = {"cmd_id": "x1", "agent_id": "syn1", "status": "done", "stdout": "ok"}
            st["customers"] = [{"id": "c1", "name": "Synthetic", "tags": ["a"]}]
            st["custom_scripts"] = [{"id": "s1", "name": "Synthetic script", "params": ["p"]}]
            st["asset_groups"] = [{"id": "g1", "name": "Synthetic group", "agent_ids": ["syn1"]}]
            st["schedules"] = [{"id": "sch1", "name": "Synthetic run", "days": [1]}]
            st["onboarding_rules"] = [{"id": "o1", "steps": ["one"]}]
            st["log_alert_rules"] = [{"id": "l1", "match": {"id": "7"}}]
            st["rolling_runs"] = [{"id": "rr1", "state": "done", "steps": [{"status": "ok"}]}]
            st["user_groups"] = [{"id": "ugrp_syn", "name": "Synthetic techs", "customer_ids": ["c1"], "permissions": {"rmm_scripting": True}}]
            r._save_state(d, st)

            # a caller goes on using its dict after saving it
            st["agents"]["syn1"]["hostname"] = "CHANGED-AFTER-SAVE"
            st["commands"]["x1"]["status"] = "changed"
            seen = r.list_rmm_agents(d)
            self.assertEqual((seen["agents"][0]["hostname"], seen["commands"][0]["status"]), ("SYN-1", "done"))

            on_disk = r._state_path(d).read_text(encoding="utf-8")
            for name, key in (("list_rmm_agents", None), ("get_update_policy", None), ("list_script_library", "scripts"), ("list_asset_groups", None),
                              ("list_rmm_schedules", None), ("list_customers", None), ("list_onboarding_rules", None),
                              ("list_log_alert_rules", None), ("list_rolling_runs", None), ("list_user_groups", None)):
                with self.subTest(name):
                    read = getattr(r, name)
                    first = read(d)
                    want = json.dumps(first, sort_keys=True)
                    # the built-in scripts are module constants, not cached state: only spoil the custom one
                    spoil(first if key is None else first[key][-1])
                    self.assertEqual(json.dumps(read(d), sort_keys=True), want)
            # the role checks read the same cache and fill in defaults: the cached state stays what is on disk
            self.assertEqual(r.rmm_group_customer_scope(d, "ugrp_syn"), ["c1"])
            self.assertTrue(r.check_rmm_permission(d, "ugrp_syn", "rmm_scripting")[0])
            with r._STATE_LOCK:
                self.assertEqual(r._load_state_ro(d), {**r._base_state(), **json.loads(on_disk)})
            self.assertEqual(r._state_path(d).read_text(encoding="utf-8"), on_disk)

    def test_policies_load_uses_cache_and_invalidates_on_save(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            lannoc_policies._POL_CACHE.clear()
            lannoc_policies.save_policy_folder(d, {"name": "Servers", "overrides": {"watched_services": ["sshd"]}})
            with mock.patch("lannoc_policies.load_json", side_effect=lannoc_policies.load_json) as m_loads:
                for i in range(5):
                    lannoc_policies.get_effective_policy_for_agent(d, f"ag-{i}", "")
                self.assertEqual(m_loads.call_count, 0, "Policy reads should hit mtime/size cache")


class TestRmmUiFixes(unittest.TestCase):
    def test_toast_zindex_above_modal_blur_and_fullscreen_chat_has_no_56vh_cap(self):
        ui_js = (ROOT / "modules" / "core" / "lannoc-ui.js").read_text(encoding="utf-8")
        rmm_js = (ROOT / "modules" / "rmm" / "lannoc-rmm-console.js").read_text(encoding="utf-8")

        m_modal = re.search(r"backdrop-filter:\s*blur", ui_js)
        self.assertIsNotNone(m_modal)
        m_modal_z = re.search(r"z-index:\s*(\d+);\s*background:\s*rgba\(0,\s*0,\s*0", ui_js)
        m_toast_z = re.search(r'wrap\.id\s*=\s*"v55-toast-wrap";\s*wrap\.style\.cssText\s*=\s*"[^"]*z-index:(\d+)', rmm_js)
        self.assertIsNotNone(m_modal_z)
        self.assertIsNotNone(m_toast_z)
        self.assertGreater(int(m_toast_z.group(1)), int(m_modal_z.group(1)))
        self.assertIn("document.fullscreenElement || document.body", rmm_js)

        chat_js = (ROOT / "modules" / "rmm" / "lannoc-remote-desktop-chat.js").read_text(encoding="utf-8")
        m_chat = re.search(r'id="v2516-rd-chat-list"[^>]*>', chat_js)
        self.assertIsNotNone(m_chat)
        self.assertNotIn("max-height:56vh", m_chat.group(0))
        self.assertIn("min-height:0", m_chat.group(0))

    def test_every_settings_category_has_an_svg_icon_mapping(self):
        html = (ROOT / "network-map.html").read_text(encoding="utf-8")
        icons_js = (ROOT / "modules" / "core" / "lannoc-icons.js").read_text(encoding="utf-8")
        m_cats = re.search(r"const SETTINGS_CATS = \[(.*?)\];", html, re.S)
        m_map = re.search(r"const CAT_ICON_MAP = \{(.*?)\};", icons_js, re.S)
        self.assertIsNotNone(m_cats)
        self.assertIsNotNone(m_map)
        cat_ids = set(re.findall(r'id:\s*"([^"]+)"', m_cats.group(1)))
        mapped_ids = set(re.findall(r'([a-zA-Z0-9_]+)\s*:\s*"[^"]+"', m_map.group(1)))
        self.assertEqual(cat_ids - mapped_ids, set(), "Settings category missing from CAT_ICON_MAP")

    def test_every_js_ico_call_resolves_to_a_defined_icon(self):
        icons_js = (ROOT / "modules" / "core" / "lannoc-icons.js").read_text(encoding="utf-8")
        m = re.search(r"const ICONS = \{(.*?)\n  \};", icons_js, re.S)
        self.assertIsNotNone(m)
        defined = set(re.findall(r"^\s*([a-zA-Z0-9_]+):", m.group(1), re.M))
        missing: dict[str, list[str]] = {}
        for p in (ROOT / "modules").rglob("*.js"):
            txt = p.read_text(encoding="utf-8", errors="ignore")
            for name in re.findall(r'\b(?:ico|svgIcon|LanMapIcons\.svg)\(\s*"([a-zA-Z0-9_]+)"', txt):
                if name not in defined:
                    missing.setdefault(name, []).append(p.name)
        self.assertEqual(missing, {}, f"Undefined Lucide icon names falling back to info: {missing}")


if __name__ == "__main__":
    unittest.main()
