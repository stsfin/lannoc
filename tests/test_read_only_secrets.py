"""What a signed-in user without administrator rights may read: no saved passwords, webhooks or device configurations."""
import _paths  # noqa: F401
import json
import unittest
from unittest import mock

import lannoc_config_backup as store
from lannoc_common import SECRET_MASK as MASK
from live_server import LiveServerCase

SECRETS = {"routerPass": "syn-router-pw", "ftpPass": "syn-ftp-pw", "notifyWebhook": "https://hooks.syn.test/abc-secret"}


class ReadOnlyUserTests(LiveServerCase):
    def viewer(self, method: str, path: str, body: object = None) -> tuple[int, dict]:
        usr = {"username": "viewer", "permissions": ["map:read"], "groups": ["Viewers"]}
        with mock.patch.object(self.sm, "bm_get_session_user", lambda saved, tok: usr if tok == "viewer" else None):
            self.sm._update_settings_under_lock(lambda cur: cur.update({"businessMode": {"enabled": True}}))
            try:
                return self.call(method, path, body, headers={"X-LanMap-Token": "viewer"})
            finally:
                self.sm._update_settings_under_lock(lambda cur: cur.pop("businessMode", None))

    def saved_guest(self) -> dict:
        return json.loads((self.d / "v47_guest_wifi.json").read_text(encoding="utf-8"))

    def save_guest(self, **more: object) -> dict:
        st, res = self.call("POST", "/api/v47/guest-wifi", {"ssid": "Syn-Guest", "password": "guest-pw-1", "routerType": "manual", **more})
        self.assertEqual(st, 200, res)
        return res

    def test_guest_wifi_shows_a_viewer_only_the_guest_login(self) -> None:
        self.save_guest(**SECRETS)
        self.assertEqual(self.call("POST", "/api/v47/guest-wifi", {"notifyWebhook": ""})[0], 200)  # nothing is sent anywhere here
        self.assertEqual(self.call("POST", "/api/v47/guest-wifi/rotate", {"password": "guest-pw-2"})[0], 200)
        self.assertEqual(self.call("POST", "/api/v47/guest-wifi/rotate", {"password": "guest-pw-3"})[0], 200)
        self.save_guest(password="guest-pw-3", **SECRETS)
        st, res = self.viewer("GET", "/api/v47/guest-wifi")
        text = json.dumps(res)
        self.assertEqual((st, res["limited"], res["config"]["ssid"], res["config"]["password"]), (200, True, "Syn-Guest", "guest-pw-3"))
        for secret in (*SECRETS.values(), "guest-pw-2"):
            self.assertNotIn(secret, text)

    def test_an_administrator_never_gets_the_passwords_back_either(self) -> None:
        res = self.save_guest(**SECRETS)
        for answer in (res, self.call("GET", "/api/v47/guest-wifi")[1], self.call("POST", "/api/v47/guest-wifi", {"rotation": "weekly"})[1]):
            self.assertNotIn("limited", answer)
            self.assertEqual((answer["config"]["routerPass"], answer["config"]["ftpPass"], answer["config"]["notifyWebhook"]),
                             (MASK, MASK, SECRETS["notifyWebhook"]))

    def test_the_mask_keeps_a_password_and_an_empty_field_clears_it(self) -> None:
        self.save_guest(**SECRETS)
        self.save_guest(routerPass=MASK, ftpPass=MASK + "new-pw")  # typed behind the dots
        self.assertEqual((self.saved_guest()["routerPass"], self.saved_guest()["ftpPass"]), (SECRETS["routerPass"], "new-pw"))
        res = self.save_guest(routerPass="", ftpPass="other")
        self.assertEqual((self.saved_guest()["routerPass"], self.saved_guest()["ftpPass"]), ("", "other"))
        self.assertEqual((res["config"]["routerPass"], res["config"]["ftpPass"]), ("", MASK))

    def test_a_kept_password_is_not_sent_to_another_address(self) -> None:
        self.save_guest(**SECRETS, routerUrl="https://router.syn.test", ftpHost="ftp.syn.test")
        for change in ({"routerUrl": "https://other.syn.test", "routerPass": MASK}, {"ftpHost": "other.syn.test"}):
            st, res = self.call("POST", "/api/v47/guest-wifi", change)
            self.assertEqual((st, res["error_key"]), (400, "errSecretNewAddress"), change)
        self.assertEqual((self.saved_guest()["routerUrl"], self.saved_guest()["ftpHost"]), ("https://router.syn.test", "ftp.syn.test"))
        self.save_guest(routerUrl="https://other.syn.test", routerPass="typed-again")
        self.assertEqual(self.saved_guest()["routerPass"], "typed-again")

    def test_the_snmp_community_is_only_for_administrators(self) -> None:
        self.call("POST", "/api/v32/fiber/config", {"enabled": True, "host": "127.0.0.1", "snmpCommunity": "syn-snmp"})
        for path in ("/api/v32/fiber/config", "/api/network-devices"):
            self.assertIn("syn-snmp", json.dumps(self.call("GET", path)[1]), path)
            st, res = self.viewer("GET", path)
            self.assertEqual(st, 200, path)
            self.assertNotIn("syn-snmp", json.dumps(res), path)
        self.call("POST", "/api/v32/fiber/config", {"snmpCommunity": MASK})  # the form was opened before signing in
        self.assertEqual(self.call("GET", "/api/v32/fiber/config")[1]["config"]["snmpCommunity"], "syn-snmp")

    def test_only_an_administrator_reads_device_configurations(self) -> None:
        store.save_snapshot(self.d, "syn-sw", "hostname one\nsnmp-server community syn-community\n")
        store.save_snapshot(self.d, "syn-sw", "hostname two\nsnmp-server community syn-community\n")
        st, res = self.viewer("GET", "/api/noc/config-schedules")
        self.assertEqual((st, res["error_key"]), (403, "errNoPermission"))
        for path in ("/api/v39/config-diff?device=syn-sw", "/api/v57/config-backup/diff?device_id=syn-sw"):
            st, res = self.call("GET", path)
            self.assertEqual(st, 200, path)
            self.assertIn("syn-community", json.dumps(res))
            st, res = self.viewer("GET", path)
            self.assertEqual((st, res["error_key"]), (403, "errNoPermission"), path)
            self.assertNotIn("syn-community", json.dumps(res))


if __name__ == "__main__":
    unittest.main()
