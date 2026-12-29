"""Step-Up policy and passkey routes (/api/v60/stepup/*), with a software authenticator."""
from __future__ import annotations

import json
import unittest

from live_server import LiveServerCase

V = "/api/v60/stepup/"


class PasskeyPolicyTests(LiveServerCase):
    def setUp(self) -> None:
        import z9_rmm_agent as rmm
        (self.d / "security_stepup_v60.json").unlink(missing_ok=True)
        (self.d / "rmm_audit.jsonl").unlink(missing_ok=True)
        self.step = {"X-Z9-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}

    def go(self, path: str, body: dict, step: bool = True) -> tuple[int, dict]:
        st, raw, _ = self.raw("POST", V + path, body, headers={"Host": "localhost", **(self.step if step else {})})
        return st, json.loads(raw)

    def test_the_policy_is_stored(self) -> None:
        st, res = self.go("policy", {"allow_passkey": False})
        self.assertEqual((st, res["policy"]["allow_passkey"]), (200, False))
        self.assertFalse(self.call("GET", V + "policy")[1]["policy"]["allow_passkey"])
        st, res = self.go("policy", {"allow_passkey": "false"})
        self.assertFalse(res.get("policy", {}).get("allow_passkey"), "text is not a yes")

    def test_no_switch_that_does_nothing(self) -> None:
        # Unknown keys like sso_provider / require_stepup_for are still ignored; only enforced fields are stored.
        self.go("policy", {"allow_pin": True, "require_stepup_for": [], "sso_provider": "okta"})
        self.assertEqual(
            set(self.call("GET", V + "policy")[1]["policy"]) - {"updated_at"},
            {"actions", "allow_passkey", "allow_pin", "allow_sso", "passkeys"},
        )

    def test_a_signed_in_session_alone_cannot_change_who_confirms(self) -> None:
        # With an open session but no PIN, adding a key here would make every later Step-Up worthless.
        for path, body in (("policy", {"allow_passkey": True}), ("passkeys/register", {"label": "x"}), ("passkeys/delete", {"id": "pk_x"})):
            with self.subTest(path):
                st, res = self.go(path, body, step=False)
                self.assertEqual((st, res.get("step_up_required"), res.get("error_key")), (403, True, "commonStepUpNeeded"), res)

    def test_register_and_delete(self) -> None:
        from test_webauthn_step_up import SoftKey
        ch = self.call("GET", V + "challenge")[1]
        self.assertEqual((ch["ok"], ch["expires_in_sec"]), (True, 120))
        r = SoftKey().create(ch["challenge"], origin="https://localhost", rp="localhost")
        body = {"label": "Synthetic key", **r}
        st, res = self.go("passkeys/register", body)
        self.assertEqual((st, res.get("passkey", {}).get("rp_id")), (200, "localhost"), res)
        self.assertEqual(self.go("passkeys/register", body)[0], 400, "a challenge works once")
        pid = res["passkey"]["id"]
        self.assertEqual(self.go("passkeys/delete", {"id": pid})[1]["deleted"], True)
        self.assertEqual(self.call("GET", V + "policy")[1]["policy"]["passkeys"], [])
        rows = [json.loads(x) for x in (self.d / "rmm_audit.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(x["action"], x["actor"]) for x in rows if x["action"].startswith("passkey_")],
                         [("passkey_registered", "admin"), ("passkey_deleted", "admin")])

    def test_the_key_of_another_account_confirms_nothing(self) -> None:
        import business_mode as bm
        from unittest import mock
        import z9_stepup_policy as sp
        bm.upsert_user({}, {"username": "syn-other", "password": "Synthetic-pass-1", "groupIds": [g["id"] for g in bm.list_users_and_groups({})["groups"] if g["name"] == "Administrators"]})
        for owner, status in (("syn-other", 403), ("admin", 200), ("gone", 200)):  # a key of an account that is gone or of the old Admin PIN has no owner
            with self.subTest(owner), mock.patch.object(sp, "verify_webauthn_stepup_assertion", lambda *_a, **_k: {"ok": True, "passkey_id": "pk", "label": "L", "user": owner}):
                self.assertEqual(self.call("POST", "/api/v56/rmm-agent/step-up/passkey-verify", {"id": "x"})[0], status)


if __name__ == "__main__":
    unittest.main()
