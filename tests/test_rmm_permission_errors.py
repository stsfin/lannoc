"""RMM permission refusals carry an error_key (and error_params) that every language pack translates, and no RMM error
the screens show still says "LAN NOC"."""
import _paths  # noqa: F401
import re
import tempfile
import unittest
from pathlib import Path

import lannoc_rmm_agent as rmm

ROOT = Path(__file__).resolve().parent.parent
EXTRA_KEYS = ("rmmErrMacRdAgentOutdated", "rmmErrAppNotRemovable", "rmmErrIdentifyLinuxOnly")


class RmmPermissionErrorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="z9_rmmperm_")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def test_each_refusal_gets_its_key_and_params(self):
        rmm.save_user_group(self.d, {"id": "ugrp_view", "name": "Synthetic viewers", "permissions": {}, "customer_ids": ["cust-a"]})
        cases = [
            (rmm.RMM_UNAUTHENTICATED, "rmm_view", "", "rmmErrSignInRequired", None),
            (rmm.RMM_NO_ROLE, "rmm_view", "", "rmmErrNoRole", None),
            ("ugrp_missing", "rmm_view", "", "rmmErrUnknownGroup", {"group": "ugrp_missing"}),
            ("ugrp_view", "rmm_scripting", "", "rmmErrNoPermission", {"group": "Synthetic viewers", "perm": "rmm_scripting"}),
            ("ugrp_view", "rmm_view", "cust-b", "rmmErrNotCustomer", {"group": "Synthetic viewers"}),
        ]
        for gid, perm, cust, key, params in cases:
            ok, err = rmm.check_rmm_permission(self.d, gid, perm, customer_id=cust)
            self.assertFalse(ok, key)
            res = rmm.rmm_permission_error(err)
            self.assertEqual((res["ok"], res["error"], res["error_key"]), (False, err, key))
            self.assertEqual(res.get("error_params"), params, key)
            # the English pack text, filled with the params, reads like the server's own message
            self.assertNotIn("LAN NOC", err)
        self.assertEqual(rmm.check_rmm_permission(self.d, "ugrp_admins", "rmm_scripting"), (True, ""))
        self.assertEqual(rmm.check_rmm_permission(self.d, "ugrp_view", "rmm_view", customer_id="cust-a"), (True, ""))

    def test_other_text_passes_through_without_a_key(self):
        self.assertEqual(rmm.rmm_permission_error("Not permitted for this RMM role."), {"ok": False, "error": "Not permitted for this RMM role."})
        # a group name that itself contains quotes still parses
        res = rmm.rmm_permission_error(rmm.RMM_PERMISSION_ERRORS["rmmErrNoPermission"].format(group="Ops 'night'", perm="rmm_view"))
        self.assertEqual(res["error_params"], {"group": "Ops 'night'", "perm": "rmm_view"})

    def test_every_language_pack_has_the_keys_with_their_placeholders(self):
        keys = list(rmm.RMM_PERMISSION_ERRORS) + list(EXTRA_KEYS)
        packs = sorted((ROOT / "lang").glob("lannoc-i18n-*.js"))
        self.assertEqual(len(packs), 31)
        for f in packs:
            t = f.read_text(encoding="utf-8")
            for k in keys:
                m = re.search(r'"%s":\s*"((?:[^"\\]|\\.)*)"' % k, t)
                self.assertIsNotNone(m, (f.name, k))
                val = m.group(1)
                tpl = rmm.RMM_PERMISSION_ERRORS.get(k, "")
                for ph in re.findall(r"\{\w+\}", tpl):
                    self.assertIn(ph, val, (f.name, k))
                self.assertNotIn("LAN NOC", val, (f.name, k))

    def test_identify_refusals_have_keys(self):
        st = rmm._load_state(self.d)
        st["agents"] = {
            "win": {"agent_id": "win", "os": "windows", "capabilities": {"remote_exec": True}},
            "lnx": {"agent_id": "lnx", "os": "linux", "capabilities": {"remote_exec": False}},
        }
        rmm._save_state(self.d, st)
        for aid, key in (("nope", "v84ErrAgentNotFound"), ("win", "rmmErrIdentifyLinuxOnly"), ("lnx", "v84ErrRemoteExecDisabled")):
            res = rmm.identify_rmm_host(self.d, aid, 10)
            self.assertEqual((res["ok"], res.get("error_key")), (False, key), aid)

    def test_mac_rd_and_app_uninstall_errors_use_the_z9_name(self):
        src = "".join((ROOT / f"modules/rmm/{m}.py").read_text(encoding="utf-8") for m in ("lannoc_rmm_agent", "lannoc_rmm_remote_desktop"))
        for k in EXTRA_KEYS:
            self.assertEqual(src.count(f'"error_key": "{k}"'), 1, k)
        for bad in ("Unlock LAN NOC", "native LAN NOC agent", "removed from LAN NOC"):
            self.assertNotIn(bad, src)


if __name__ == "__main__":
    unittest.main()
