"""Step-Up policy and passkey routes (/api/v60/stepup/*), with a software authenticator."""
from __future__ import annotations

import json
import unittest

from live_server import LiveServerCase

V = "/api/v60/stepup/"


class PasskeyPolicyTests(LiveServerCase):
    def setUp(self) -> None:
        import lannoc_rmm_agent as rmm
        (self.d / "security_stepup_v60.json").unlink(missing_ok=True)
        (self.d / "rmm_audit.jsonl").unlink(missing_ok=True)
        self.step = {"X-LanMap-StepUp-Token": rmm.issue_step_up_token(self.d)["step_up_token"]}

    def go(self, path: str, body: dict, step: bool = True) -> tuple[int, dict]:
        st, raw, _ = self.raw("POST", V + path, body, headers={"Host": "localhost", **(self.step if step else {})})
        return st, json.loads(raw)

    def test_the_policy_is_stored(self) -> None:
        st, res = self.go("policy", {"allow_sso": False, "require_stepup_for": ["script_exec"], "sso_provider": "okta"})
        self.assertEqual((st, res["policy"]["allow_sso"], res["policy"]["allow_pin"]), (200, False, True))
        pol = self.call("GET", V + "policy")[1]["policy"]
        self.assertEqual((pol["require_stepup_for"], pol["sso_provider"]), (["script_exec"], "okta"))
        st, res = self.go("policy", {"allow_pin": False, "allow_passkey": False, "allow_sso": False})
        self.assertEqual((st, bool(res.get("error_key"))), (400, True))

    def test_a_signed_in_session_alone_cannot_change_who_confirms(self) -> None:
        # With an open session but no PIN, adding a key here would make every later Step-Up worthless.
        for path, body in (("policy", {"allow_passkey": True}), ("passkeys/register", {"label": "x"}), ("passkeys/delete", {"id": "pk_x"})):
            with self.subTest(path):
                st, res = self.go(path, body, step=False)
                self.assertEqual((st, res.get("step_up_required"), res.get("error_key")), (403, True, "v87StepUpNeeded"), res)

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
                         [("passkey_registered", "Admin PIN"), ("passkey_deleted", "Admin PIN")])


if __name__ == "__main__":
    unittest.main()
