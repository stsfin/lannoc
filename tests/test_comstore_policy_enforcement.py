"""Synthetic tests for ComStore software policy enforcement by Policy Folder (install, upgrade, inheritance, OS skip)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import _paths  # noqa: F401
import lannoc_comstore_scale as cs
import lannoc_policies as pol


class TestComstorePolicyEnforcement(unittest.TestCase):
    def test_enforces_install_and_upgrade_only_for_matching_folder_and_children(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            p_base = pol.save_policy_folder(dd, {"name": "Workstations"})["folder"]["id"]
            p_child = pol.save_policy_folder(dd, {"name": "Finance Laptops", "parent_id": p_base})["folder"]["id"]
            p_other = pol.save_policy_folder(dd, {"name": "Servers"})["folder"]["id"]

            pol.assign_agent_policy(dd, "agt_fin1", p_child)   # inherits p_base
            pol.assign_agent_policy(dd, "agt_srv1", p_other)   # different folder

            # Save policy targeting p_base requiring Git (win/mac/linux) and Tailscale (win/mac)
            saved_pol = cs.upsert_comstore_policy(dd, {
                "name": "Standard Apps",
                "policy_folder_id": p_base,
                "app_ids": ["app-git", "app-tailscale"],
                "auto_install": True,
                "auto_update": True,
            })

            agents = [
                {
                    "agent_id": "agt_fin1",
                    "os": "windows",
                    "online": True,
                    "capabilities": {"remote_exec": True},
                    "inventory": {"installed_apps": [{"name": "Git 2.45"}]},  # Git already installed -> upgrade; Tailscale missing -> install
                },
                {
                    "agent_id": "agt_srv1",
                    "os": "windows",
                    "online": True,
                    "capabilities": {"remote_exec": True},
                    "inventory": {"installed_apps": []},
                },
            ]
            sent = []
            res = cs.enforce_comstore_policies(
                dd,
                actor="test",
                dispatch_fn=lambda aid, sh, scr, lbl: (sent.append((aid, sh, scr, lbl)) or {"ok": True}),
                agents_lookup_fn=lambda: agents,
                policy_id=saved_pol["id"],
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["evaluated_policies"], 1)
            # Only agt_fin1 targeted (never agt_srv1)
            self.assertEqual({d["agent_id"] for d in res["dispatched"]}, {"agt_fin1"})
            by_item = {d["item_id"]: d["action"] for d in res["dispatched"]}
            self.assertEqual(by_item, {"app-git": "upgrade", "app-tailscale": "install"})
            # Upgrade command uses winget upgrade; install command uses winget install
            git_cmd = next(s[2] for s in sent if "Git" in s[3])
            ts_cmd = next(s[2] for s in sent if "Tailscale" in s[3])
            self.assertIn("upgrade --id 'Git.Git'", git_cmd)
            self.assertIn("install --id 'tailscale.tailscale'", ts_cmd)

    def test_skips_unsupported_os_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            dd = Path(td)
            pf = pol.save_policy_folder(dd, {"name": "Linux Fleet"})["folder"]["id"]
            pol.assign_agent_policy(dd, "agt_lin1", pf)
            cs.upsert_comstore_policy(dd, {"name": "Tailscale", "policy_folder_id": pf, "app_ids": ["app-tailscale"]})
            agents = [{"agent_id": "agt_lin1", "os": "linux", "online": True, "capabilities": {"remote_exec": True}}]
            res = cs.enforce_comstore_policies(dd, dispatch_fn=lambda *a: {"ok": True}, agents_lookup_fn=lambda: agents)
            self.assertEqual(res["dispatched"], [])
            self.assertEqual(len(res["skipped"]), 1)
            self.assertIn("not available for linux", res["skipped"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
