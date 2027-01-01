"""Hardware warranties (/api/v60/warranties): made-up endpoints and serial numbers, vendor answers are faked."""
from __future__ import annotations

import io
import json
import re
import time
import unittest
import urllib.request
from unittest import mock

from live_server import LiveServerCase

import z9_rmm_warranty_digest

V = "/api/v60/warranties"
TECH_A = "ugrp_syn_warranty_a"


class WarrantyTests(LiveServerCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        import z9_rmm_agent
        # The server looks up warranties by itself once an hour. In the middle of a test, that would be one look-up too many.
        own = mock.patch.object(z9_rmm_agent, "tick_weekly_warranty_refresh", lambda data_dir: 0)
        own.start()
        cls.addClassCleanup(own.stop)

    def setUp(self) -> None:
        import z9_rmm_agent as rmm
        self.rmm = rmm
        for f in ("hardware_warranties.json", "warranty_api_config.json"):
            (self.d / f).unlink(missing_ok=True)
        with rmm._STATE_LOCK:
            st = rmm._load_state(self.d)
            st.pop("warranty_weekly_refresh_ts", None)
            st["agents"] = {
                "syn-a1": {"agent_id": "syn-a1", "hostname": "SYN-A1", "customer_id": "syn-a", "manufacturer": "Dell Inc.", "serial_number": "SYN0001", "capabilities": {}},
                "syn-b1": {"agent_id": "syn-b1", "hostname": "SYN-B1", "customer_id": "syn-b", "manufacturer": "Dell Inc.", "serial_number": "SYN0002"},
            }
            rmm._save_state(self.d, st)
        rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "rmm_agent_admin": True}})
        # No vendor is asked unless a test says what it answers.
        self.net = mock.patch.object(urllib.request, "urlopen", side_effect=OSError("synthetic: offline"))
        self.net.start()
        self.addCleanup(self.net.stop)
        ask = mock.patch("z9_hardware_warranty.open_url", lambda req, timeout: urllib.request.urlopen(req, timeout=timeout), create=True)
        ask.start()
        self.addCleanup(ask.stop)

    def as_tech(self, method: str, path: str, body: object = None) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, path, body, headers={"X-Z9-Rmm-Group": TECH_A})
        return st, json.loads(raw)

    def test_a_manual_entry_and_its_status(self) -> None:
        for end, status in (("2099-01-01", "active"), ("2001-01-01", "expired"), ("", "unknown")):
            st, res = self.call("POST", V + "/save", {"hostname": "SYN-X", "vendor": "other", "serial": "synx1", "warranty_end": end})
            self.assertEqual((st, res["item"]["status"], res["item"]["serial"]), (200, status, "SYNX1"))
        self.assertEqual(self.call("GET", V)[1]["count"], 1)
        st, res = self.call("POST", V + "/save", {"hostname": "SYN-X"})
        self.assertEqual((st, bool(res.get("error_key"))), (400, True))

    def test_an_entry_for_an_endpoint_reaches_its_page(self) -> None:
        self.call("POST", V + "/save", {"device_id": "syn-a1", "serial": "SYN0001", "warranty_end": "2099-01-01"})
        self.assertEqual(self.rmm._load_state(self.d)["agents"]["syn-a1"]["warranty"]["warranty_end"], "2099-01-01")

    def test_the_credentials(self) -> None:
        st, res = self.call("POST", V + "/config", {"dell_client_id": "syn-id", "dell_client_secret": "syn-secret", "hp_api_key": "syn-hp"})
        self.assertEqual((st, res["config"]["dell_has_secret"]), (200, True))
        self.call("POST", V + "/config", {"dell_client_secret": "__KEEP__", "hp_api_key": ""})
        res = self.call("GET", V + "/config")[1]
        self.assertEqual((res["config"]["dell_has_secret"], res["config"]["hp_has_api_key"], res["config"]["dell_client_id"]), (True, False, "syn-id"))
        self.assertNotIn("syn-secret", json.dumps([res, self.call("GET", V)[1]]))

    def test_the_credentials_need_the_administrator(self) -> None:
        with mock.patch.dict(self.sm._security_settings, {"requireLogin": False}):
            self.assertEqual(self.call("POST", V + "/config", {"dell_client_id": "intruder"}, token=False)[0], 401)

    def test_a_vendor_answer(self) -> None:
        self.call("POST", V + "/config", {"dell_client_id": "syn-id", "dell_client_secret": "syn-secret"})

        def dell(req: urllib.request.Request, timeout: float = 0) -> io.BytesIO:
            if "token" in req.full_url:
                return io.BytesIO(b'{"access_token": "syn-token"}')
            return io.BytesIO(json.dumps([{"entitlements": [{"endDate": "2030-05-01T00:00:00Z", "serviceLevelDescription": "Pro"},
                                                            {"endDate": "2028-05-01T00:00:00Z", "serviceLevelDescription": "Basic"}]}]).encode())
        with mock.patch.object(urllib.request, "urlopen", dell):
            st, res = self.call("POST", V + "/lookup", {"device_id": "syn-a1", "vendor": "auto", "manufacturer": "Dell Inc.", "serial": "SYN0001"})
        self.assertEqual((st, res["item"]["warranty_end"], res["item"]["support_tier"]), (200, "2030-05-01", "Pro"))

    def test_a_lookup_without_an_answer_keeps_what_was_entered(self) -> None:
        self.call("POST", V + "/save", {"device_id": "syn-a1", "serial": "SYN0001", "vendor": "Dell", "warranty_end": "2099-01-01", "purchase_date": "2020-01-01", "support_tier": "Own note"})
        st, res = self.call("POST", V + "/lookup", {"device_id": "syn-a1", "vendor": "dell", "serial": "SYN0001"})
        item = self.call("GET", V)[1]["items"][0]
        self.assertEqual((item["warranty_end"], item["purchase_date"], item["support_tier"], item["status"]), ("2099-01-01", "2020-01-01", "Own note", "active"))
        self.assertEqual((st, res["found"], res["note_key"]), (200, False, "warrantyWrNeedKey"))

    def test_lookup_refusals_can_be_translated(self) -> None:
        for body in ({"vendor": "dell", "serial": ""}, {"vendor": "auto", "manufacturer": "Synthetic PCs", "serial": "S1"}):
            st, res = self.call("POST", V + "/lookup", body)
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)

    def test_the_weekly_refresh_looks_up_the_right_machine(self) -> None:
        self.assertEqual(z9_rmm_warranty_digest.tick_weekly_warranty_refresh(self.d), 2)
        items = {i["device_id"]: i for i in self.call("GET", V)[1]["items"]}
        self.assertEqual({k: (v["vendor"], v["serial"]) for k, v in items.items()}, {"syn-a1": ("Dell", "SYN0001"), "syn-b1": ("Dell", "SYN0002")})
        self.assertEqual(z9_rmm_warranty_digest.tick_weekly_warranty_refresh(self.d), 0, "once a week")

    def test_turned_off_no_serial_number_leaves_the_server(self) -> None:
        self.addCleanup(self.call, "POST", "/api/external-lookups", {"lookups": {"warranty": True}})
        self.assertTrue(self.call("GET", "/api/external-lookups")[1]["lookups"]["warranty"])
        self.assertEqual(self.call("POST", "/api/external-lookups", {"lookups": {"warranty": False}})[1]["lookups"]["warranty"], False)
        self.call("POST", V + "/config", {"dell_client_id": "syn-id", "dell_client_secret": "syn-secret"})
        for vendor in ("dell", "hp", "lenovo", "asus"):
            st, res = self.call("POST", V + "/lookup", {"device_id": "syn-a1", "vendor": vendor, "serial": "SYN0001"})
            self.assertEqual((st, res.get("error_key")), (400, "extLkDisabled"), vendor)
        self.assertEqual(z9_rmm_warranty_digest.tick_weekly_warranty_refresh(self.d), 0)
        asked: list[tuple] = []
        report = {"hostname": "SYN-A1", "os": "windows", "manufacturer": "LENOVO", "serial_number": "SYN0009"}
        with mock.patch("z9_rmm_checkin._look_up_warranty", lambda *a: asked.append(a)):
            self.rmm.ingest_agent_telemetry(self.d, "syn-a1", report)
            time.sleep(0.1)
            # A background thread of an earlier test may ask something of its own meanwhile.
            sent = [f"{getattr(c.args[0], 'full_url', c.args[0])} {getattr(c.args[0], 'data', None)}" for c in urllib.request.urlopen.call_args_list]
            self.assertEqual((asked, [x for x in sent if re.search(r"SYN000|dell\.com|hp\.com|lenovo\.com|asus\.com", x)]), ([], []))
            self.assertEqual(self.call("POST", V + "/save", {"device_id": "syn-a1", "serial": "SYN0009", "warranty_end": "2099-01-01"})[0], 200, "by hand still works")
            self.call("POST", "/api/external-lookups", {"lookups": {"warranty": True}})
            self.rmm.ingest_agent_telemetry(self.d, "syn-a1", report)
            for _ in range(50):
                if asked:
                    break
                time.sleep(0.02)
        self.assertEqual([a[2:4] for a in asked], [("lenovo", "SYN0009")], "and is asked for once it is allowed again")

    def test_a_role_stays_inside_its_customers(self) -> None:
        for a in ("syn-a1", "syn-b1"):
            self.call("POST", V + "/save", {"device_id": a, "serial": a, "warranty_end": "2099-01-01"})
        self.assertEqual([i["device_id"] for i in self.as_tech("GET", V)[1]["items"]], ["syn-a1"])
        self.assertEqual(self.as_tech("POST", V + "/save", {"device_id": "syn-b1", "warranty_end": "2001-01-01"})[0], 403)
        self.assertEqual(self.as_tech("POST", V + "/lookup", {"device_id": "syn-b1", "vendor": "dell", "serial": "SYN0002"})[0], 403)

    def test_the_last_day_still_counts(self) -> None:
        import z9_hardware_warranty as hw
        from datetime import datetime, timedelta, timezone
        today = datetime.now(timezone.utc).date()
        self.assertEqual([hw._compute_warranty_status((today + timedelta(days=n)).isoformat()) for n in (-1, 0, 90, 91)],
                         ["expired", "expiring_soon", "expiring_soon", "active"])

    def test_a_status_does_not_go_stale(self) -> None:
        self.call("POST", V + "/save", {"device_id": "syn-a1", "serial": "SYN0001", "warranty_end": "2099-01-01"})
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["syn-a1"]["warranty"]["warranty_end"] = "2001-01-01"  # time passes; the stored status says active
            self.rmm._save_state(self.d, st)
        a = next(x for x in self.rmm.list_rmm_agents(self.d)["agents"] if x["agent_id"] == "syn-a1")
        self.assertEqual(a["warranty"]["status"], "expired")

    def test_a_date_is_a_date(self) -> None:
        for bad in ("2099-13-40", "soon", "01.02.2030"):
            st, res = self.call("POST", V + "/save", {"serial": "S1", "warranty_end": bad})
            self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)
        self.assertEqual(self.call("GET", V)[1]["count"], 0)

    def test_a_serial_number_finds_its_endpoint(self) -> None:
        self.call("POST", V + "/save", {"serial": "syn0001", "vendor": "dell", "warranty_end": "2099-01-01"})
        item = self.call("GET", V)[1]["items"][0]
        self.assertEqual((item["device_id"], item["hostname"]), ("syn-a1", "SYN-A1"))
        self.assertEqual(self.rmm._load_state(self.d)["agents"]["syn-a1"]["warranty"]["warranty_end"], "2099-01-01")

    def test_only_a_known_kind_of_serial_goes_to_a_maker(self) -> None:
        asked = []  # with the serial number in the address or in the text: the server asks others for other things meanwhile

        def answer(req, **k):
            sent = f"{getattr(req, 'full_url', req)} {getattr(req, 'data', None)}"
            if "ABC1234" in sent or "R5N0CV00K123456" in sent:
                asked.append(sent)
            return io.BytesIO(b"{}")

        with mock.patch.object(urllib.request, "urlopen", side_effect=answer):
            for body in ({"vendor": "other", "serial": "ABC1234"}, {"vendor": "auto", "serial": "R5N0CV00K123456"}):
                st, res = self.call("POST", V + "/lookup", body)
                self.assertEqual((st, bool(res.get("error_key"))), (400, True), res)
        self.assertEqual((asked, self.call("GET", V)[1]["count"]), ([], 0))

    def test_a_lookup_keeps_the_name(self) -> None:
        self.call("POST", V + "/save", {"serial": "ABC1234", "hostname": "Reception PC", "vendor": "dell", "model": "Synthetic 1", "warranty_end": "2099-01-01"})
        self.call("POST", V + "/lookup", {"serial": "ABC1234", "vendor": "dell"})
        item = self.call("GET", V)[1]["items"][0]
        self.assertEqual((item["hostname"], item["model"], item["warranty_end"]), ("Reception PC", "Synthetic 1", "2099-01-01"))

    def test_an_entry_can_be_deleted(self) -> None:
        self.call("POST", V + "/save", {"device_id": "syn-a1", "serial": "SYN0001", "warranty_end": "2099-01-01"})
        st, res = self.call("POST", V + "/delete", {"id": "syn-a1"})
        self.assertEqual((st, self.call("GET", V)[1]["count"]), (200, 0), res)
        self.assertFalse(self.rmm._load_state(self.d)["agents"]["syn-a1"].get("warranty"))
        self.assertEqual(self.call("POST", V + "/delete", {"id": "syn-a1"})[0], 400, "it is gone")

    def test_a_view_only_role_changes_nothing(self) -> None:
        self.rmm.save_user_group(self.d, {"id": TECH_A, "name": "Synthetic A", "customer_ids": ["syn-a"], "permissions": {"rmm_view": True, "rmm_agent_admin": False}})
        self.assertEqual(self.as_tech("POST", V + "/save", {"device_id": "syn-a1", "warranty_end": "2001-01-01"})[0], 403)

    def test_a_role_does_not_reach_another_customer_by_serial(self) -> None:
        self.call("POST", V + "/save", {"device_id": "syn-b1", "serial": "SYN0002", "warranty_end": "2099-01-01"})
        self.assertEqual(self.as_tech("POST", V + "/save", {"serial": "SYN0002", "warranty_end": "2001-01-01"})[0], 403)
        self.assertEqual(self.as_tech("POST", V + "/save", {"serial": "NOBODYS", "warranty_end": "2001-01-01"})[0], 403, "it could not see the entry")
        self.assertEqual(self.as_tech("POST", V + "/delete", {"id": "syn-b1"})[0], 403)

    def test_a_mac_does_not_overwrite_a_manual_entry_or_write_at_every_check_in(self) -> None:
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["syn-a1"]["capabilities"] = {}
            self.rmm._save_state(self.d, st)
        body = {"hostname": "SYN-A1", "os": "macOS", "serial_number": "SYNMAC", "manufacturer": "Apple", "warranty_end": "2030-01-01"}
        with mock.patch("z9_hardware_warranty.save_hardware_warranty", wraps=__import__("z9_hardware_warranty").save_hardware_warranty) as saved:
            for _ in range(3):
                self.assertTrue(self.rmm.ingest_agent_telemetry(self.d, "syn-a1", body)["ok"])
            self.assertEqual(saved.call_count, 1)
        self.call("POST", V + "/save", {"device_id": "syn-a1", "serial": "SYNMAC", "warranty_end": "2031-01-01"})
        self.rmm.ingest_agent_telemetry(self.d, "syn-a1", body)
        self.assertEqual(self.call("GET", V)[1]["items"][0]["warranty_end"], "2031-01-01")

    def test_cleanup_prunes_mislabeled_lenovo_and_duplicate_orphans(self) -> None:
        import json
        import z9_hardware_warranty as hw

        # Seed legacy bogus Lenovo records (Pi 16-char hex + Mac 12-char) + duplicate orphan + valid records
        db = {
            "ag-pi-old": {
                "id": "ag-pi-old", "device_id": "ag-pi-old", "hostname": "pi4-master",
                "vendor": "Lenovo", "serial": "10000000A4F2F774", "warranty_end": "",
                "source": "api_key_required", "needs_api_key": True, "updated_at": "2026-01-01T00:00:00Z",
            },
            "ag-mac-dup": {
                "id": "ag-mac-dup", "device_id": "ag-mac-dup", "hostname": "MacBook-Old",
                "vendor": "Lenovo", "serial": "C02ND1AHG083", "warranty_end": "",
                "source": "api_key_required", "needs_api_key": True, "updated_at": "2026-01-01T00:00:00Z",
            },
            "ag-orphan-dell": {
                "id": "ag-orphan-dell", "device_id": "ag-orphan-dell", "hostname": "SYN-A1",
                "vendor": "Dell", "serial": "SYN0001", "warranty_end": "2029-05-01",
                "source": "dell_api", "updated_at": "2026-01-01T00:00:00Z",
            },
            "syn-a1": {
                "id": "syn-a1", "device_id": "syn-a1", "hostname": "SYN-A1",
                "vendor": "Dell", "serial": "SYN0001", "warranty_end": "",
                "source": "portal_assisted", "updated_at": "2026-02-01T00:00:00Z",
            },
            "manual-keep": {
                "id": "manual-keep", "device_id": "", "hostname": "Manual-Box",
                "vendor": "Lenovo", "serial": "CUSTOM123456", "warranty_end": "",
                "source": "manual", "updated_at": "2026-02-01T00:00:00Z",
            },
            "real-lenovo": {
                "id": "real-lenovo", "device_id": "", "hostname": "ThinkPad-01",
                "vendor": "Lenovo", "serial": "PF3ABC12", "warranty_end": "",
                "source": "api_key_required", "needs_api_key": True, "updated_at": "2026-02-01T00:00:00Z",
            },
        }
        (self.d / "hardware_warranties.json").write_text(json.dumps(db), encoding="utf-8")
        # Also put a bogus embedded warranty on active agent syn-a1 with non-Lenovo manufacturer
        with self.rmm._STATE_LOCK:
            st = self.rmm._load_state(self.d)
            st["agents"]["syn-b1"]["manufacturer"] = "Raspberry Pi Foundation"
            st["agents"]["syn-b1"]["warranty"] = {
                "vendor": "Lenovo", "serial": "00000000E066563E", "warranty_end": "", "source": "api_key_required",
            }
            self.rmm._save_state(self.d, st)

        st_code, listed = self.call("GET", V)
        self.assertEqual(st_code, 200)
        ids = {i["id"] for i in listed["items"]}
        self.assertNotIn("ag-pi-old", ids)
        self.assertNotIn("ag-mac-dup", ids)
        self.assertNotIn("ag-orphan-dell", ids)
        self.assertIn("syn-a1", ids)
        self.assertIn("manual-keep", ids)
        self.assertIn("real-lenovo", ids)
        # Active syn-a1 inherited warranty_end from the dropped duplicate orphan
        syn_a1_item = next(i for i in listed["items"] if i["id"] == "syn-a1")
        self.assertEqual(syn_a1_item["warranty_end"], "2029-05-01")
        # Embedded bogus Lenovo warranty on Raspberry Pi agent was cleared
        self.assertNotIn("warranty", self.rmm._load_state(self.d)["agents"]["syn-b1"])
        # Deleting an endpoint removes its empty auto-lookup warranty record
        hw.save_hardware_warranty(self.d, {"device_id": "syn-b1", "serial": "HP12345678", "vendor": "hp", "source": "portal_assisted"})
        hw.forget_agent_warranty(self.d, "syn-b1")
        ids_after = {i["id"] for i in self.call("GET", V)[1]["items"]}
        self.assertNotIn("syn-b1", ids_after)

    def test_two_computers_with_the_same_made_up_serial_keep_their_entries(self) -> None:
        import z9_hardware_warranty as w
        for dev, end in (("syn-a1", "2099-01-01"), ("syn-b1", "2098-01-01"), ("", "2097-01-01")):
            w.save_hardware_warranty(self.d, {"device_id": dev, "hostname": dev or "Spare PC", "serial": "Default string", "warranty_end": end})
        w.cleanup_hardware_warranties(self.d)
        kept = json.loads((self.d / "hardware_warranties.json").read_text("utf-8"))
        self.assertEqual(sorted(r["warranty_end"] for r in kept.values()), ["2097-01-01", "2098-01-01", "2099-01-01"])


if __name__ == "__main__":
    unittest.main()
