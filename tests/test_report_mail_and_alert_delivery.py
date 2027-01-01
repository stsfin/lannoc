"""Alerts and report e-mails against made-up services: a webhook that fails and comes back, a mail server, Google and
Microsoft. Also what a report looks like with difficult names, and which alerts repeat."""
from __future__ import annotations

import _paths  # noqa: F401
import datetime
import json
import os
import smtplib
import socketserver
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import z9_alerts as al
import z9_mail_account as ma  # noqa: E402
import z9_report_mail_routes as rr
import z9_mail_sender as mail
import z9_report_files as rf
from http_recorder import Recorder
from z9_history import HistoryStore


def wait_for(what, seconds: float = 5.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.01)
    return False


class AlertDeliveryTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="z9_alerts_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.status = 200
        self.hook = Recorder(lambda m, p, b: (self.status, {}))
        self.addCleanup(self.hook.close)
        self.cfg = {"enabled": True, "provider": "generic", "webhookUrl": self.hook.url + "/in", "authToken": "syn-token", "cooldownMinutes": 15,
                    "onNewMac": True, "onWanDown": True, "onBaselineDrift": True, "onServiceDown": True, "onCriticalOffline": True}
        self.hist = HistoryStore(Path(tmp.name) / "h.json")
        self.a = al.AlertDispatcher(lambda: self.cfg, self.hist)
        p = mock.patch.object(al, "RETRY_AFTER_SEC", (0.05, 60))
        p.start()
        self.addCleanup(p.stop)

    def alerts(self) -> list:
        return self.hist.get_alerts()

    def test_an_alert_is_tried_again_until_it_arrives(self) -> None:
        self.status = 503
        self.assertTrue(self.a.notify("wan_down", "wan", "WAN Uplink", "gone", "2026-01-01T00:00:00Z"))
        self.assertTrue(wait_for(lambda: len(self.hook.calls) == 2))  # the second try came by itself; the next is in a minute
        self.assertTrue(wait_for(lambda: self.a._waiting))
        self.assertEqual([(x["ok"], x["infoKey"]) for x in self.alerts()], [(False, "errServiceAnswer")])
        self.status = 200
        self.a.retry_now()  # the internet is back
        self.assertTrue(wait_for(lambda: self.alerts()[0]["ok"]))
        self.assertEqual(len(self.alerts()), 1, "one alert is one line in the history")
        last = self.hook.calls[-1][2]
        self.assertEqual((last["ts"], last["source"]), ("2026-01-01T00:00:00Z", "lanmap"))
        self.assertIn("2026-01-01T00:00:00Z", last["message"])

    def test_an_alert_on_its_way_when_the_internet_returns_is_not_forgotten(self) -> None:
        def answer(m: str, p: str, b: object) -> tuple:
            if len(self.hook.calls) == 2:  # retry_now() comes while the second try waits for its answer
                self.a.retry_now()
            return (503 if len(self.hook.calls) <= 2 else 200, {})
        self.hook.close()
        self.hook = Recorder(answer)
        self.addCleanup(self.hook.close)
        self.cfg["webhookUrl"] = self.hook.url + "/in"
        self.a.notify("wan_down", "wan", "WAN Uplink", "gone")
        self.assertTrue(wait_for(lambda: self.alerts() and self.alerts()[0]["ok"]))

    def test_a_refusal_for_good_is_not_repeated(self) -> None:
        self.status = 404
        self.a.notify("critical_offline", "nas", "NAS", "down")
        self.assertTrue(wait_for(self.alerts))
        time.sleep(0.2)
        self.assertEqual((len(self.hook.calls), self.a._waiting), (1, []))

    def test_what_stands_is_told_once_a_day(self) -> None:
        clock = [1000.0]
        with mock.patch.object(al.time, "monotonic", lambda: clock[0]), mock.patch.object(self.a, "_send"):
            def go(kind: str, text: str, node: str = "n1") -> bool:
                return self.a.notify(kind, node, "Device", text)
            self.assertTrue(go("new_mac", "x"))
            self.assertTrue(go("baseline_drift", "1 added"))
            self.assertTrue(go("tls_expiring", "https expires in 9 days"))
            self.assertTrue(go("service_down", "https"))
            self.assertTrue(go("service_down", "ssh"), "another service of the same device")
            clock[0] += 3600
            self.assertFalse(go("new_mac", "x"))
            self.assertFalse(go("baseline_drift", "1 added"))
            self.assertFalse(go("tls_expiring", "https expires in 8 days"))
            self.assertTrue(go("baseline_drift", "2 added"), "the drift changed")
            self.assertTrue(go("service_down", "https"))
            clock[0] += 86400
            self.assertTrue(go("new_mac", "x"))
            self.assertTrue(go("tls_expiring", "https expires in 8 days"))

    def test_the_wan_switch_covers_down_and_restored(self) -> None:
        self.cfg["onWanDown"] = False
        self.assertFalse(self.a.notify("wan_restored", "wan", "WAN", "back"))
        self.cfg["onWanDown"] = True
        self.assertTrue(self.a.notify("wan_restored", "wan", "WAN", "back"))

    def test_a_redirect_is_not_followed_with_the_token(self) -> None:
        import http.server
        other = Recorder()
        self.addCleanup(other.close)

        class Moved(http.server.BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(302)
                self.send_header("Location", other.url + "/elsewhere")
                self.end_headers()

            def log_message(self, *a) -> None:
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), Moved)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        res = self.a.send_test_alert({"webhookUrl": f"http://127.0.0.1:{srv.server_address[1]}/", "authToken": "t"})
        self.assertEqual((res["ok"], res["error_key"], other.calls), (False, "errRedirected", []))

    def test_the_saved_token_stays_with_its_server(self) -> None:
        self.assertTrue(self.a.send_test_alert({})["ok"])
        self.assertEqual(self.hook.calls[-1][3]["Authorization"], "Bearer syn-token")
        other = Recorder()
        self.addCleanup(other.close)
        self.assertTrue(self.a.send_test_alert({"webhookUrl": other.url + "/x"})["ok"])
        self.assertNotIn("Authorization", other.calls[-1][3])
        old = {"provider": "telegram", "authToken": "1:a"}
        self.assertEqual(al.token_for({"provider": "telegram"}, "", old), "1:a")
        self.assertEqual(al.token_for({"provider": "pushover"}, "", old), "")
        self.assertEqual(al.token_for({"provider": "pushover"}, "new", old), "new")

    def test_each_service_gets_what_it_accepts(self) -> None:
        def build(message: str = "m", **cfg):
            return self.a._build_request({"webhookUrl": "https://discord.com/api/webhooks/1/x", **cfg}, "k", "n", "l", "T", message, "ts")
        url, _, body = build(provider="telegram", authToken="1:abc", telegramChatId="5")
        self.assertEqual(url, "https://api.telegram.org/bot1:abc/sendMessage", "an address left from Discord was used")
        self.assertEqual(len(build("x" * 9000, provider="telegram", authToken="1:abc", telegramChatId="5")[2]["text"]), 4096)
        _, _, body = build("@everyone " + "x" * 9000, provider="discord")
        self.assertEqual((len(body["content"]), body["allowed_mentions"]), (2000, {"parse": []}))
        self.assertIn("&lt;!channel&gt;", build("<!channel>", provider="slack")[2]["text"])
        for cfg, key in (({"provider": "telegram", "webhookUrl": ""}, "alErrTelegram"), ({"provider": "telegram", "authToken": "1:a"}, "alErrChat"),
                         ({"provider": "pushover"}, "alErrPushover"), ({"provider": "discord", "webhookUrl": "discord"}, "alErrUrl")):
            with self.assertRaises(al.KeyedError) as cm:
                build(**cfg)
            self.assertEqual(cm.exception.key, key)

    def test_secrets_are_masked_and_words_are_not(self) -> None:
        self.assertEqual(al.sanitize_alert_error("both bottom servers"), "both bottom servers")
        self.assertNotIn("AbC", al.sanitize_alert_error("https://api.telegram.org/bot12:AbC-x/sendMessage"))


class ReportTests(unittest.TestCase):
    V6 = "2001:db8:1234:5678:9abc:def0:1234:5678"
    TOPO = {"nodes": [{"id": "a", "label": "Käyttäjän kone \x01 with a very long name", "ips": [V6], "online": True}], "links": []}

    def test_difficult_names_and_missing_values(self) -> None:
        pdf = rf.build_pdf_report(self.TOPO, "full", {"events": [{"ts": None, "kind": None}]})
        self.assertIn("Käyttäjän kone".encode("cp1252"), pdf)
        self.assertIn(self.V6.encode(), pdf)
        self.assertIn(b"very long name", pdf)
        root = ET.fromstring(rf.build_xml_report(self.TOPO, "full"))
        self.assertTrue(root.find("devices/device").get("name").startswith("Käyttäjän"))

    def test_long_lines_wrap_and_nothing_is_lost(self) -> None:
        words = [f"word{i}" for i in range(80)]
        pdf = rf.build_pdf_report({"nodes": []}, "changes", {"events": [{"ts": "t", "kind": "k", "detail": " ".join(words)}]})
        for w in words:
            self.assertIn(w.encode(), pdf)

    def test_what_each_kind_says(self) -> None:
        ev = {"events": [{"ts": "2026-01-01T00:00:00", "kind": "online", "label": "Cam"}]}
        self.assertIn("RECENT NETWORK EVENTS", rf.build_report_lines(self.TOPO, "full", ev)[1])
        self.assertTrue(any("No golden baseline" in x for x in rf.build_report_lines(self.TOPO, "changes")[1]))
        self.assertIn("EXECUTIVE", rf.build_report_lines(self.TOPO, "nonsense")[1][2])
        self.assertFalse(any("None" in x for x in rf.build_report_lines(self.TOPO, "full", None, None, None, {"internetMs": 5, "gwMs": None})[1]))

    def test_days_left_count_from_today(self) -> None:
        end = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=5, hours=1)
        cert = {"type": "ssl", "target": "z9.example.com", "daysLeft": 40, "expiresAt": end.isoformat()}  # checked 35 days ago
        self.assertEqual(rf.days_left(cert), 5)
        self.assertTrue(any("5d left" in x for x in rf.build_report_lines(self.TOPO, "executive", tracked_certs=[cert])[1]))
        self.assertEqual(rf.days_left({"daysLeft": 3}), 3)


class SmtpServer(socketserver.ThreadingTCPServer):
    """A mail server that takes a message without TLS and refuses the recipients that begin with "no"."""

    allow_reuse_address, daemon_threads = True, True

    def __init__(self) -> None:
        self.got: list[tuple[list[str], str]] = []
        super().__init__(("127.0.0.1", 0), SmtpSession)
        threading.Thread(target=self.serve_forever, daemon=True).start()


class SmtpSession(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        def say(text: str) -> None:
            self.wfile.write(text.encode() + b"\r\n")
        say("220 syn")
        to: list[str] = []
        for raw in self.rfile:
            line = raw.decode().strip()
            verb = line[:4].upper()
            if verb == "RCPT":
                ok = "<no" not in line
                to += [line.split("<")[1].split(">")[0]] if ok else []
                say("250 ok" if ok else "550 unknown user")
            elif verb == "DATA":
                say("354 go")
                body = []
                for part in self.rfile:
                    if part.strip() == b".":
                        break
                    body.append(part.decode())
                self.server.got.append((to, "".join(body)))
                say("250 ok")
            elif verb == "QUIT":
                say("221 bye")
                return
            else:
                say("250 ok")


class MailTests(unittest.TestCase):
    def setUp(self) -> None:
        self.srv = SmtpServer()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.cfg = {"provider": "smtp", "smtpHost": "127.0.0.1", "smtpPort": self.srv.server_address[1], "from": "z9@example.com"}

    def send(self, to: str, **over) -> dict:
        return mail.send_report_email({**self.cfg, "to": to, **over}, "Subject\nX: y", "body", [])

    def test_recipients(self) -> None:
        res = self.send("a@example.com; b@example.com\nc@example.com")
        self.assertEqual((res["ok"], self.srv.got[0][0]), (True, ["a@example.com", "b@example.com", "c@example.com"]))
        res = self.send("a@example.com, no@example.com")
        self.assertEqual((res["ok"], res["recipients"], res["warning"]["error_key"], res["warning"]["error_params"]),
                         (True, ["a@example.com"], "emlErrRefused", {"addresses": "no@example.com"}))
        self.assertEqual(self.send("no@example.com")["error_key"], "emlErrRefused")
        self.assertEqual([self.send(x)["error_key"] for x in ("", "nobody")], ["emlErrTo", "emlErrAddress"])
        self.assertEqual(len(self.srv.got), 2)

    def test_errors_have_a_text_in_every_language(self) -> None:
        self.assertEqual(self.send("a@example.com", smtpHost="")["error_key"], "emlErrHost")
        self.assertEqual(self.send("a@example.com", username="u", password="p")["error_key"], "emlErrNoTls")
        self.assertEqual(self.send("a@example.com", provider="gmail")["error_key"], "emlErrConnect")
        self.assertEqual(self.send("a@example.com", provider="gmail", refreshToken="r", tokenProvider="m365")["error_key"], "emlErrConnect")
        self.srv.shutdown()
        self.srv.server_close()
        self.assertEqual(self.send("a@example.com")["error_key"], "commonWrFailed")
        with mock.patch.object(mail.smtplib, "SMTP", side_effect=smtplib.SMTPAuthenticationError(535, b"bad password")):
            res = self.send("a@example.com")
        self.assertEqual((res["error_key"], res["error_params"]), ("emlErrLogin", {"detail": "bad password"}))

    def test_microsoft_gives_a_new_refresh_token_and_it_is_kept(self) -> None:
        box = Recorder(lambda m, p, b: (400, {"error": "invalid_grant", "error_description": "expired"}) if "old2" in str(b)
                       else (200, {"access_token": "acc", "refresh_token": "new"}) if "token" in p else (202, {}))
        self.addCleanup(box.close)
        real = urllib.request.urlopen

        def local(req, *a, **k):
            path = urllib.parse.urlsplit(req.full_url).path
            return real(urllib.request.Request(box.url + path, data=req.data, headers=dict(req.header_items()), method="POST"), *a, **k)
        saved = {"reports": {"refreshToken": "old", "to": "a@example.com"}}
        cfg = {"provider": "m365", "refreshToken": "old", "clientId": "c", "clientSecret": "s", "to": "a@example.com"}
        with mock.patch.object(urllib.request, "urlopen", local), \
                mock.patch.object(mail, "on_new_refresh_token", lambda old, new: ma.keep_new_refresh_token(lambda f: f(saved), old, new)):
            self.assertTrue(mail.send_report_email(cfg, "s", "b", [])["ok"])
            self.assertEqual(saved, {"mail": {"refreshToken": "new"}, "reports": {"to": "a@example.com"}})
            res = mail.send_report_email({**cfg, "refreshToken": "old2"}, "s", "b", [])
        self.assertEqual((res["error_key"], res["error_params"]["service"], res["error_params"]["detail"]), ("errServiceAnswer", "Microsoft", "expired"))


class ServerTests(unittest.TestCase):
    """The parts of serve_map around them."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory(prefix="z9_rep_srv_", ignore_cleanup_errors=True)
        os.environ.setdefault("DATA_DIR", cls._tmp.name)
        import serve_map
        cls.sm = serve_map

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def setUp(self) -> None:
        d = Path(self._tmp.name)
        for name, val in (("DATA_DIR", d), ("SETTINGS_PATH", d / "settings.json"), ("TOPOLOGY_PATH", d / "topology.json")):
            p = mock.patch.object(self.sm, name, val)
            p.start()
            self.addCleanup(p.stop)

    def test_backup_alerts_can_leave_out_the_time(self) -> None:
        with mock.patch.object(self.sm, "_orig_alerts_notify") as sent, mock.patch.object(self.sm._alert_followup, "start"):
            self.sm._alerts.notify("backup_failed", "offsite-backup", "Offsite backup", "disk full")
        self.assertEqual(sent.call_args[0][:4], ("backup_failed", "offsite-backup", "Offsite backup", "disk full"))

    def test_wan_down_and_restored_once_each(self) -> None:
        said = []
        with mock.patch.object(self.sm._alerts, "notify", lambda *a: said.append((a[0], a[3]))), mock.patch.object(self.sm, "_wan_alert_up", None):
            for up in (False, False, True, True):
                self.sm._wan_changed(up, "x", "2026-01-01T00:00:00Z")
        self.assertEqual(said, [("wan_down", "x"), ("wan_restored", "x (down since 2026-01-01T00:00:00Z)")])

    def settings(self, **body) -> tuple[int, dict]:
        out = []

        class Req:
            method = "POST"
            http = mock.Mock(_report_admin_ok=lambda: True)

            def body(self, **k):
                return body

            def send(self, status, res):
                out.append((status, res))

            update_settings = staticmethod(self.sm._update_settings_under_lock)
        ma._route_settings_save(Req())
        return out[0]

    def stored(self) -> dict:
        saved = self.sm._read_settings_file()
        return {**(saved.get("mail") or {}), **(saved.get("reports") or {})}

    def test_saved_secrets_stay_with_their_server(self) -> None:
        self.settings(provider="smtp", smtpHost="mail.example.com", username="u", password="syn-pw")
        self.settings(smtpHost="mail.example.com", username="u", password="")
        self.assertEqual(self.stored()["password"], "syn-pw")
        with self.assertRaises(mail.KeyedError) as cm:
            self.settings(smtpHost="other.example.com", username="u", password="")
        self.assertEqual((cm.exception.key, self.stored()["smtpHost"]), ("errSecretNewAddress", "mail.example.com"))
        self.settings(provider="gmail", clientId="c1", smtpHost="other.example.com")  # the mail server fields are hidden then
        self.assertEqual(self.stored()["password"], "")
        self.sm._update_settings_under_lock(lambda cur: cur["mail"].update(refreshToken="r", tokenProvider="gmail"))
        self.assertTrue(mail.mail_ready(self.stored()))
        self.settings(provider="m365", clientId="c1")
        self.assertFalse(mail.mail_ready(self.stored()), "a Google sign-in counted as Microsoft")
        self.settings(provider="gmail", clientId="c1")
        self.assertTrue(mail.mail_ready(self.stored()))
        self.settings(provider="gmail", clientId="c2")
        self.assertNotIn("refreshToken", self.stored())

    def test_values_nothing_can_use_are_refused(self) -> None:
        for bad in ({"mode": "x"}, {"format": "docx"}, {"provider": "fax"}):
            with self.assertRaises(ValueError):
                mail.clean_report_numbers(bad)

    def test_the_replay_clip_goes_with_the_report_when_it_is_on(self) -> None:
        import z9_report_mail_routes as rm
        topo = {"nodes": [{"id": "a", "label": "Synth switch", "category": "switch"}], "links": []}
        def names(settings: dict) -> list:
            return [(n, kind) for n, kind, _ in rm.attachments("xml", "network", topo, {"events": []}, settings, {}, Path("no-such-folder/topology.json"))]
        self.assertEqual(len(names({})), 1)
        got = names({"multiWan": {"attachReplayClip": True, "replayClipHours": 12}})
        self.assertEqual(got[1:], [("z9-incident-replay-12h.svg", "image/svg+xml")])

    def test_the_scheduled_report_after_a_wrong_clock_and_a_broken_report(self) -> None:
        def reset(ts: float) -> None:
            self.sm._last_sched_report_ts = ts
        self.sm._sched_report_lock.acquire()  # a server of another test may still have its own minute loop
        self.addCleanup(self.sm._sched_report_lock.release)
        self.addCleanup(reset, self.sm._last_sched_report_ts)
        self.sm._update_settings_under_lock(lambda cur: cur.update(reports={"enabled": True, "scheduleHours": 24}))
        reset(time.time() + 30 * 86400)  # the clock was ahead when the last one went out
        with mock.patch.object(self.sm._z9_report_mail_routes_mod, "attachments", side_effect=ValueError("broken")) as made:
            self.sm._maybe_run_scheduled_report_locked()
            self.sm._maybe_run_scheduled_report_locked()
        self.assertEqual((made.call_count, self.stored()["lastError"]), (1, "broken"))
        self.assertAlmostEqual(self.sm._last_sched_report_ts, time.time() - 23 * 3600, delta=60)


if __name__ == "__main__":
    unittest.main()
