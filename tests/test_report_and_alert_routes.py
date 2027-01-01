"""The network report and alert routes on a real server, both ways: report settings in and masked out, reports downloaded
and e-mailed through a synthetic mail server, connecting a mailbox against a synthetic Google, the scheduled report, and
alerts sent out through a synthetic webhook, listed and acknowledged."""
from __future__ import annotations

import _paths  # noqa: F401
import io
import json
import os
import smtplib
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import z9_mail_sender  # noqa: E402

REAL_URLOPEN = urllib.request.urlopen


class FakeSmtp:
    """Stands in for smtplib.SMTP: keeps the messages, or fails like a mail server does."""

    sent: list = []
    fail: Exception | None = None

    def __init__(self, host, port, timeout=0):
        self.host, self.port = host, port

    def __enter__(self):
        if FakeSmtp.fail:
            raise FakeSmtp.fail
        return self

    def __exit__(self, *exc):
        return False

    def ehlo(self):
        pass

    def has_extn(self, name):
        return True

    def starttls(self, context=None):
        pass

    def login(self, user, pw):
        self.user = (user, pw)

    def send_message(self, msg):
        FakeSmtp.sent.append((self.host, self.port, self.user, msg))


class ReportAndAlertRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="z9_report_", ignore_cleanup_errors=True)
        cls.d = Path(cls._tmp.name)
        os.environ["DATA_DIR"] = cls._tmp.name
        import serve_map
        from z9_history import HistoryStore
        cls.sm = serve_map
        cls._old = (serve_map.DATA_DIR, serve_map.SETTINGS_PATH, serve_map.TOPOLOGY_PATH, serve_map._history)
        serve_map.DATA_DIR = cls.d
        serve_map.SETTINGS_PATH = cls.d / "settings.json"
        serve_map.TOPOLOGY_PATH = cls.d / "topology.json"
        serve_map._history = HistoryStore(cls.d / "history.json")
        cls.server = serve_map.create_http_server("127.0.0.1", 0)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        setup_tok = (cls.d / "setup-token.txt").read_text(encoding="utf-8").strip()
        req = urllib.request.Request(cls.base + "/api/auth/setup", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"setupToken": setup_tok, "username": "admin", "password": "report-test-pin-1", "pin": "report-test-pin-1"}).encode("utf-8"))
        with REAL_URLOPEN(req, timeout=10) as r:
            cls.token = json.loads(r.read().decode("utf-8"))["token"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.sm.DATA_DIR, cls.sm.SETTINGS_PATH, cls.sm.TOPOLOGY_PATH, cls.sm._history = cls._old
        cls.sm.load_runtime_settings()
        cls._tmp.cleanup()

    def setUp(self) -> None:
        self.sm._sched_report_lock.acquire()  # the server's own minute loop runs too: it must not send the report first
        self.addCleanup(self.sm._sched_report_lock.release)
        with self.sm._scan_lock:  # as the server saves: the MAC lookup at startup may be saving too
            self.sm.save_topology({"meta": {"version": 1}, "links": [], "nodes": [
                {"id": "syn-1", "label": "Synthetic server", "ips": ["192.0.2.5"], "online": True},
                {"id": "syn-2", "label": "Synthetic camera", "ips": ["192.0.2.6"], "online": False, "critical": True}]})
        self.sm._update_settings_under_lock(lambda cur: (cur.pop("reports", None), cur.pop("mail", None)))
        self.sm._last_sched_report_ts = 0.0
        FakeSmtp.sent, FakeSmtp.fail = [], None
        p = mock.patch.object(z9_mail_sender.smtplib, "SMTP", FakeSmtp)
        p.start()
        self.addCleanup(p.stop)

    def raw(self, method: str, path: str, body: object = None, token: bool = True):
        headers = {"Content-Type": "application/json", **({"X-Z9-Token": self.token} if token else {})}
        data = json.dumps(body).encode("utf-8") if body is not None else None
        try:
            with REAL_URLOPEN(urllib.request.Request(self.base + path, data=data, method=method, headers=headers), timeout=30) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def call(self, method: str, path: str, body: object = None, token: bool = True) -> tuple[int, dict]:
        st, raw, _ = self.raw(method, path, body, token)
        return st, json.loads(raw.decode("utf-8") or "{}")

    def save(self, **over) -> None:
        cfg = {"enabled": True, "provider": "smtp", "mode": "full", "format": "both", "scheduleHours": 24, "to": "boss@example.com",
               "from": "z9@example.com", "smtpHost": "mail.example.com", "smtpPort": 587, "username": "z9", "password": "syn-mail-pw", **over}
        ours = ("enabled", "mode", "format", "scheduleHours", "to")
        self.assertEqual(self.call("POST", "/api/reports/settings", {k: v for k, v in cfg.items() if k in ours}), (200, {"ok": True}))
        self.assertEqual(self.call("POST", "/api/mail/settings", {k: v for k, v in cfg.items() if k not in ours}), (200, {"ok": True}))

    def stored(self) -> dict:
        saved = self.sm._read_settings_file()
        return {**(saved.get("mail") or {}), **(saved.get("reports") or {})}

    # --- reports --------------------------------------------------------------------------------------------------
    def test_settings_in_and_masked_out(self) -> None:
        self.save(clientSecret="syn-client-secret")
        rep = self.call("GET", "/api/reports/settings")[1]["reports"]
        self.assertEqual((rep["scheduleHours"], rep["to"], rep["ready"]), (24, "boss@example.com", True))
        st, res = self.call("GET", "/api/mail/settings")
        mail = res["mail"]
        self.assertEqual((mail["smtpHost"], mail["smtpPort"], mail["hasPassword"], mail["hasClientSecret"], mail["connected"]),
                         ("mail.example.com", 587, True, True, False))
        self.assertNotIn("syn-", json.dumps(res))
        self.save(password="")  # an empty password keeps the saved one
        self.assertEqual(self.stored()["password"], "syn-mail-pw")

    def test_an_account_saved_with_the_reports_goes_on_and_moves_with_the_next_save(self) -> None:
        old = {"enabled": True, "to": "boss@example.com", "provider": "smtp", "smtpHost": "mail.example.com", "username": "z9", "password": "syn-mail-pw", "from": "z9@example.com"}
        self.sm._update_settings_under_lock(lambda cur: cur.update(reports=old))
        self.assertTrue(self.call("GET", "/api/mail/settings")[1]["mail"]["hasPassword"])
        self.assertEqual(self.call("POST", "/api/reports/send", {})[0], 200)
        self.assertEqual(self.call("POST", "/api/mail/settings", {"from": "new@example.com"}), (200, {"ok": True}))
        saved = self.sm._read_settings_file()
        self.assertEqual((saved["mail"]["password"], saved["mail"]["from"]), ("syn-mail-pw", "new@example.com"))
        self.assertEqual({k for k in saved["reports"]} - {"lastSentAt", "lastError", "lastErrorKey", "lastErrorParams"}, {"enabled", "to"})
        self.assertEqual(self.call("POST", "/api/reports/settings", {"smtpHost": "x.example.com"})[0], 400)

    def test_a_test_mail(self) -> None:
        self.save()
        self.assertEqual(self.call("POST", "/api/mail/test", {"to": "me@example.com"})[0], 200)
        self.assertEqual(FakeSmtp.sent[0][3]["To"], "me@example.com")
        self.assertEqual(self.call("POST", "/api/mail/test", {})[1]["error_key"], "emlErrTo")
        for path in ("/api/mail/test", "/api/mail/settings", "/api/mail/tickets", "/api/mail/tickets/check", "/api/v57/tickets/reply"):
            self.assertEqual(self.call("POST", path, {}, token=False)[0], 401, path)
        for path in ("/api/mail/settings", "/api/mail/tickets"):
            self.assertIn(self.call("GET", path, token=False)[0], (401, 403), path)

    def test_bad_numbers_are_refused_and_never_break_the_card(self) -> None:
        self.save()
        for bad in ({"scheduleHours": "weekly"}, {"scheduleHours": 5}, {"smtpPort": "abc"}, {"smtpPort": 70000}):
            st, res = self.call("POST", "/api/mail/settings" if "smtpPort" in bad else "/api/reports/settings", bad)
            self.assertEqual((st, res["ok"]), (400, False), bad)
        self.assertEqual((self.stored()["scheduleHours"], self.stored()["smtpPort"]), (24, 587))
        # an install that already saved such a value can still open the card
        self.sm._update_settings_under_lock(lambda cur: (cur["reports"].update({"scheduleHours": "weekly"}), cur["mail"].update({"smtpPort": "abc"})))
        self.assertEqual(self.call("GET", "/api/reports/settings")[1]["reports"]["scheduleHours"], 0)
        self.assertEqual(self.call("GET", "/api/mail/settings")[1]["mail"]["smtpPort"], 587)

    def test_download_pdf_and_xml(self) -> None:
        st, raw, hdr = self.raw("GET", "/api/reports/download?format=pdf&mode=full")
        self.assertEqual((st, hdr["Content-Type"], hdr["Content-Disposition"]), (200, "application/pdf", 'attachment; filename="lannoc-full-report.pdf"'))
        self.assertTrue(raw.startswith(b"%PDF-") and b"Synthetic camera" in raw)
        self.assertEqual(int(hdr["Content-Length"]), len(raw))
        st, raw, hdr = self.raw("GET", '/api/reports/download?format=xml&mode=inventory%22%0d%0aX-Bad:1')
        self.assertEqual((st, hdr["Content-Disposition"], hdr["X-Bad"]), (200, 'attachment; filename="lannoc-executive-report.xml"', None))
        self.assertIn(b"Synthetic server", self.raw("GET", "/api/reports/download?format=xml&mode=inventory")[1])

    def test_send_now(self) -> None:
        self.save()
        st, res = self.call("POST", "/api/reports/send", {"mode": "changes"})
        self.assertEqual((st, res["ok"]), (200, True), res)
        host, port, user, msg = FakeSmtp.sent[0]
        self.assertEqual((host, port, user, msg["To"], msg["Subject"]),
                         ("mail.example.com", 587, ("z9", "syn-mail-pw"), "boss@example.com", "[Z9 Control Center] Changes Network Report"))
        self.assertEqual([a.get_filename() for a in msg.iter_attachments()], ["lannoc-changes-report.pdf", "lannoc-changes-report.xml"])
        self.assertTrue(self.stored()["lastSentAt"])
        # a mail server that refuses: the answer and the card say so
        FakeSmtp.fail = smtplib.SMTPAuthenticationError(535, b"Synthetic bad password")
        st, res = self.call("POST", "/api/reports/send", {})
        self.assertEqual((st, res["ok"]), (400, False), res)
        self.assertIn("Synthetic bad password", self.call("GET", "/api/reports/settings")[1]["reports"]["lastError"])
        for path in ("/api/reports/send", "/api/reports/settings", "/api/alerts/test", "/api/alerts/ack", "/api/alerts/digest"):
            self.assertEqual(self.call("POST", path, {}, token=False)[0], 401, path)

    def test_scheduled_report_retries_after_an_hour_when_the_mail_server_fails(self) -> None:
        self.save()
        FakeSmtp.fail = ConnectionRefusedError("Synthetic mail server down")
        self.sm._maybe_run_scheduled_report()  # another thread is at it: nothing happens
        self.assertNotIn("lastError", self.stored())
        self.sm._maybe_run_scheduled_report_locked()
        self.assertIn("Synthetic mail server down", self.stored().get("lastError", ""))
        FakeSmtp.fail = None
        self.sm._maybe_run_scheduled_report_locked()
        self.assertEqual(FakeSmtp.sent, [])  # not every minute
        with mock.patch.object(self.sm.time, "time", return_value=time.time() + 3700):
            self.sm._maybe_run_scheduled_report_locked()
        self.assertEqual((len(FakeSmtp.sent), self.stored()["lastError"]), (1, ""))
        self.assertIn("Scheduled Full Report", FakeSmtp.sent[0][3]["Subject"])
        with mock.patch.object(self.sm.time, "time", return_value=time.time() + 3 * 3600):
            self.sm._maybe_run_scheduled_report_locked()
        self.assertEqual(len(FakeSmtp.sent), 1)  # sent: the next one is a day later

    def test_connect_a_mailbox(self) -> None:
        self.save(provider="gmail", clientId="syn-client", clientSecret="syn-secret")
        lock_free = []

        def google(req, *a, **k):
            url = req if isinstance(req, str) else req.full_url
            if not (urllib.parse.urlsplit(url).hostname or "").endswith("googleapis.com"):
                return REAL_URLOPEN(req, *a, **k)

            def other_request():
                got = self.sm._settings_lock.acquire(timeout=1)
                lock_free.append(got)
                if got:
                    self.sm._settings_lock.release()
            t = threading.Thread(target=other_request)
            t.start()
            t.join()
            # someone saves the card while Google answers
            self.sm._update_settings_under_lock(lambda cur: cur["reports"].update({"to": "new@example.com"}))
            return io.BytesIO(b'{"access_token": "syn-access", "refresh_token": "syn-refresh"}')

        st, res = self.call("GET", "/api/reports/oauth-url?provider=gmail&origin=https://z9.example.com")
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(res["url"]).query)
        self.assertEqual((q["client_id"], q["redirect_uri"]), (["syn-client"], ["https://z9.example.com/api/reports/oauth-callback"]))
        cb = "/api/reports/oauth-callback?code=syn-code&state=" + q["state"][0]
        with mock.patch.object(urllib.request, "urlopen", google):
            st, page, _ = self.raw("GET", cb, token=False)
        self.assertEqual((st, b"z9-report-oauth-ok" in page), (200, True), page)
        self.assertEqual(lock_free, [True], "the settings lock was held while waiting for Google")
        rep = self.stored()
        self.assertEqual((rep["refreshToken"], rep["provider"], rep["to"]), ("syn-refresh", "gmail", "new@example.com"))
        self.assertEqual(self.raw("GET", cb, token=False)[0], 400)  # once
        self.assertEqual(self.raw("GET", "/api/reports/oauth-callback?code=x&state=report_gmail_forged", token=False)[0], 400)
        self.assertEqual(self.call("GET", "/api/reports/oauth-url?provider=fax")[0], 400)
        # a sign-in started for Google Drive is not a mailbox
        drive = self.sm._new_oauth_state("gdrive", "https://z9.example.com/x")
        self.assertEqual(self.raw("GET", "/api/reports/oauth-callback?code=x&state=" + drive, token=False)[0], 400)
        self.assertIsNotNone(self.sm._take_oauth_state("gdrive", drive))
        # cancelled at Google: the reason is shown escaped
        res = self.call("GET", "/api/reports/oauth-url?provider=gmail")[1]
        state = urllib.parse.parse_qs(urllib.parse.urlsplit(res["url"]).query)["state"][0]
        self.assertIn(b"&lt;b&gt;", self.raw("GET", f"/api/reports/oauth-callback?error=%3Cb%3E&state={state}", token=False)[1])

    # --- alerts ---------------------------------------------------------------------------------------------------
    def test_alert_history_and_acknowledge(self) -> None:
        self.sm._history.record_alert({"id": "syn-alert-1", "kind": "offline", "label": "Synthetic camera"})
        alerts = self.call("GET", "/api/alerts/history")[1]["alerts"]
        self.assertEqual([(a["id"], bool(a.get("acked"))) for a in alerts], [("syn-alert-1", False)])
        self.assertEqual(self.call("POST", "/api/alerts/ack", {"id": "syn-alert-1"}), (200, {"ok": True}))
        self.assertTrue(self.call("GET", "/api/alerts/history")[1]["alerts"][0]["acked"])
        self.assertEqual(self.call("POST", "/api/alerts/ack", {"id": "nope"}), (404, {"ok": False}))
        self.assertEqual(self.call("POST", "/api/alerts/ack", {}), (404, {"ok": False}))

    def test_test_alert_and_digest_go_out(self) -> None:
        out = []

        def deliver(cfg, kind, node_id, label, title, message, ts):
            out.append((cfg.get("provider"), cfg.get("webhookUrl"), kind))
            return {"ok": False, "error": "Synthetic webhook refused", "again": True} if "bad" in str(cfg.get("webhookUrl")) else {"ok": True, "detail": "sent"}
        with mock.patch.object(self.sm._alerts, "_deliver", deliver):
            hook = "https://hooks.example.com/syn"
            self.assertEqual(self.call("POST", "/api/alerts/test", {"provider": "slack", "webhookUrl": hook}), (200, {"ok": True, "detail": "sent"}))
            self.assertEqual(self.call("POST", "/api/alerts/test", {"alerts": {"provider": "slack", "webhookUrl": hook + "/bad"}}),
                             (400, {"ok": False, "error": "Synthetic webhook refused"}))
            self.assertEqual(self.call("POST", "/api/alerts/test", ["x"]), (400, {"ok": False, "error": "Invalid alerts JSON"}))
        self.assertEqual(out, [("slack", hook, "test"), ("slack", hook + "/bad", "test")])
        said = []

        def deliver(cfg, kind, node_id, label, title, message, ts):
            said.append((kind, title, message))
            return {"ok": len(said) < 3, "error": "Synthetic webhook refused", "again": True}
        with mock.patch.object(self.sm._alerts, "_deliver", deliver):
            for want in (200, 200, 400):  # as often as asked for, and never "sent" when it was not
                st, res = self.call("POST", "/api/alerts/digest", {})
                self.assertEqual((st, res["ok"], said[-1]), (want, want == 200, ("digest", "[Z9] Network digest: Z9 Control Center", res["summary"])))
        self.assertEqual((res["digest"]["offline"], res["digest"]["online"], res["digest"]["total"]), (["Synthetic camera"], 1, 2))
        self.assertEqual(self.sm._alerts._history.get_alerts()[0]["ok"], False)


if __name__ == "__main__":
    unittest.main()
