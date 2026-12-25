"""When the guest Wi-Fi password changes by itself, what is told about printing and uploading, and that nothing is lost or left behind."""
from __future__ import annotations

import _paths  # noqa: F401
import contextlib
import datetime
import ftplib
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import lannoc_flow_scheduler
import lannoc_guest_wifi as guest
import lannoc_guest_wifi_delivery as delivery
import lannoc_guest_wifi_posters as posters
import lannoc_guest_wifi_settings as settings
import ssh_password
from lannoc_common import KeyedError

FRI = datetime.datetime(2026, 12, 25)  # a Friday


def at(day: int, clock: str) -> datetime.datetime:
    h, m = clock.split(":")
    return FRI.replace(day=day, hour=int(h), minute=int(m), second=10)


def iso(when: datetime.datetime) -> str:
    return when.astimezone(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


@contextlib.contextmanager
def clock_says(now: Any) -> Any:
    """Every module of the guest Wi-Fi sees this time."""
    with mock.patch.object(guest, "_now_iso", now), mock.patch.object(settings, "_now_iso", now), mock.patch.object(delivery, "_now_iso", now):
        yield


class GuestCase(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def cfg(self) -> dict[str, Any]:
        return settings.get_guest_wifi_config(self.d)["config"]

    def write(self, **values: Any) -> None:
        (self.d / "v47_guest_wifi.json").write_text(json.dumps({"ssid": "Syn-Guest", "password": "Old-Pass-111", **values}), encoding="utf-8")


class ScheduleTests(GuestCase):
    def changes(self, moments: list[datetime.datetime], start: datetime.datetime, **values: Any) -> list[str]:
        """The moments of the walk at which the password became another one."""
        self.write(**{"rotationAt": "06:00", "lastRotated": iso(start), "rotationSince": iso(start), **values})
        out, before, clock = [], start, start
        with clock_says(lambda: iso(clock)):
            for clock in moments:
                old = self.cfg()["password"]
                guest.run_due(self.d, dict, before, clock)
                if self.cfg()["password"] != old:
                    out.append(clock.strftime("%d %H:%M"))
                before = clock
        return out

    WALK = [at(d, c) for d in range(24, 32) for c in ("05:59", "06:00", "06:01", "12:00")]

    def test_daily_weekly_and_manual(self) -> None:
        start = at(23, "12:00")
        self.assertEqual(self.changes(self.WALK, start, rotation="daily"), [f"{d} 06:00" for d in range(24, 32)])
        self.assertEqual(self.changes(self.WALK, start, rotation="weekly", rotationDay=1), ["28 06:00"])
        self.assertEqual(self.changes(self.WALK, start, rotation="weekly", rotationDay=5), ["25 06:00"])
        self.assertEqual(self.changes(self.WALK, start, rotation="manual"), [])

    def test_a_time_missed_while_the_server_was_off_is_made_up_for_once(self) -> None:
        self.assertEqual(self.changes([at(25, "09:30"), at(25, "09:31"), at(26, "05:00")], at(24, "12:00"), rotation="daily"), ["25 09:30"])
        self.assertEqual(self.changes([at(30, "09:30"), at(31, "09:30")], at(24, "12:00"), rotation="weekly"), ["30 09:30"])

    def test_choosing_it_changes_nothing_for_a_time_that_has_passed(self) -> None:
        self.write(lastRotated="2026-01-01T00:00:00Z")
        with clock_says(lambda: iso(at(25, "10:00"))):
            settings.save_guest_wifi_config(self.d, {"rotation": "daily"})
            guest.run_due(self.d, dict, at(25, "10:00"), at(25, "10:01"))
        self.assertEqual(self.cfg()["password"], "Old-Pass-111")
        guest.run_due(self.d, dict, at(26, "05:59"), at(26, "06:00"))
        self.assertNotEqual(self.cfg()["password"], "Old-Pass-111")

    def test_by_the_schedule(self) -> None:
        self.assertEqual(self.changes(self.WALK, at(23, "12:00"), rotation="schedule", autoScheduleEnabled=True, autoScheduleCron="0 6 * * MON-WED/2"), ["28 06:00", "30 06:00"])
        self.assertEqual(self.changes([at(25, "06:03")], at(25, "05:58"), rotation="schedule", autoScheduleEnabled=True, autoScheduleCron="06:01"), ["25 06:03"])

    def test_the_schedule_alone_prints_and_does_not_change(self) -> None:
        with mock.patch.object(guest, "print_guest_wifi_poster", return_value=delivery._said(True, "guestPrintedDefault", "Sent")) as pr:
            for how, prints in (("manual", 1), ("daily", 1)):  # daily at the same time: printed with the change, not twice
                pr.reset_mock()
                self.changes([at(24, "06:00"), at(24, "06:01")], at(24, "05:59"), rotation=how, autoScheduleEnabled=True, autoScheduleCron="06:00", autoPrintOnRotate=True)
                self.assertEqual(pr.call_count, prints, how)

    def test_a_router_that_refuses_is_asked_once(self) -> None:
        with mock.patch.object(guest, "change_password", side_effect=KeyedError("vndErrLogin", "no")) as router:
            self.write(rotation="daily", rotationAt="06:00", rotationSince=iso(at(24, "12:00")), routerType="openwrt")
            with clock_says(lambda: iso(at(25, "06:00"))), self.assertRaises(KeyedError):
                guest.run_due(self.d, dict, at(25, "05:59"), at(25, "06:00"))
            guest.run_due(self.d, dict, at(25, "06:00"), at(25, "06:01"))
        self.assertEqual((router.call_count, self.cfg()["password"], self.cfg()["lastFailure"]["error_key"]), (1, "Old-Pass-111", "vndErrLogin"))

    def test_settings_from_before_keep_what_really_happened(self) -> None:
        for old, now in (({"rotation": "daily"}, "manual"), ({"rotation": "daily", "autoScheduleEnabled": True}, "schedule"),
                         ({"rotation": "daily", "autoScheduleEnabled": True, "autoRotateOnSchedule": False}, "manual")):
            self.write(**old)
            self.assertEqual(self.cfg()["rotation"], now, old)
            settings.save_guest_wifi_config(self.d, {"ssid": "x"})
            self.assertEqual(self.cfg()["rotation"], now, old)

    def test_a_time_that_cannot_be_understood_is_refused(self) -> None:
        self.write()
        for bad in ("25:00", "six", "0 6 * *", "99 6 * * *", "0 6 * * XYZ"):
            with self.assertRaises(KeyedError) as c:
                settings.save_guest_wifi_config(self.d, {"autoScheduleEnabled": True, "autoScheduleCron": bad})
            self.assertEqual((c.exception.key, c.exception.params), ("guestBadTime", {"time": bad}))
        with self.assertRaises(KeyedError):
            settings.save_guest_wifi_config(self.d, {"rotation": "daily", "rotationAt": "24:10"})
        for good in ("6:00", "0 6 * * 1-5", "*/15 7-9 1 JAN SUN", "0 6 * * 7"):
            self.assertEqual(settings.save_guest_wifi_config(self.d, {"autoScheduleEnabled": True, "autoScheduleCron": good})["config"]["autoScheduleCron"], good)
        self.assertFalse(lannoc_flow_scheduler.cron_is_valid(""))


class KeepingTests(GuestCase):
    def test_two_saves_at_once_lose_nothing(self) -> None:
        self.write()
        real = settings._write_json

        def slow(p: Path, v: Any) -> None:
            time.sleep(0.02)
            real(p, v)
        with mock.patch.object(settings, "_write_json", slow), mock.patch.object(delivery, "_write_json", slow):
            jobs = [threading.Thread(target=settings.save_guest_wifi_config, args=(self.d, {k: v})) for k, v in
                    (("ssid", "A"), ("printTarget", "B"), ("ftpHost", "C"), ("ftpFilename", "D"))]
            jobs.append(threading.Thread(target=delivery.record_guest_wifi_delivery, args=(self.d, "ftp", delivery._said(True, "guestUploaded", "x"))))
            for j in jobs:
                j.start()
            for j in jobs:
                j.join()
        c = self.cfg()
        self.assertEqual((c["ssid"], c["printTarget"], c["ftpHost"], c["ftpFilename"], c["lastFtp"]["ok"]), ("A", "B", "C", "D", True))

    def test_the_posters_show_the_date_of_the_place(self) -> None:
        late = datetime.datetime(2026, 12, 25, 0, 5)
        self.write(lastRotated=iso(late))
        self.assertIn("2026-12-25", posters.build_guest_wifi_poster_html(self.d))
        self.assertIn(b"2026-12-25", posters.build_guest_wifi_qr_svg(self.d))
        self.assertEqual((settings._day(""), settings._day("rubbish")), ("", ""))

    def test_a_printed_file_does_not_stay(self) -> None:
        self.write(printMode="windows", printTarget="Lobby")
        with mock.patch.object(delivery.tempfile, "gettempdir", lambda: str(self.d)), mock.patch.object(delivery.platform, "system", lambda: "Windows"), \
                mock.patch.object(delivery.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")):
            res = delivery.print_guest_wifi_poster(self.d)
            self.assertEqual((res["message_key"], res["message_params"]), ("guestPrinted", {"printer": "Lobby"}))
            other = self.d / "lannoc_wifi_notes.txt"
            other.write_text("x")
            files = list(self.d.glob("lannoc_wifi_*.pdf"))
            self.assertEqual(len(files), 1)
            delivery._remove_printed(time.time() + 60)
            self.assertTrue(files[0].exists())  # the program that prints may still need it
            delivery._remove_printed(time.time() + 400)
            self.assertEqual((files[0].exists(), other.exists()), (False, True))


class ToldTests(GuestCase):
    def test_each_answer_has_a_key(self) -> None:
        self.write()
        self.assertEqual(delivery.print_guest_wifi_poster(self.d)["error_key"], "guestNoPrinter")
        self.assertEqual(delivery.push_guest_wifi_ftp(self.d)["error_key"], "guestNoServer")
        self.write(printMode="raw9100", printTarget="127.0.0.1:1", notifyWebhook="http://127.0.0.1:1/x", autoPrintOnRotate=True)
        with mock.patch.object(delivery.socket, "create_connection", side_effect=OSError("refused")):
            res = guest.rotate_guest_wifi(self.d, {})
        self.assertEqual([(d["ok"], d["key"]) for d in res["delivery"]], [(False, "guestNotifyFailed"), (False, "guestPrintFailed")])
        self.assertEqual((self.cfg()["lastPrint"]["key"], self.cfg()["lastPrint"]["params"]), ("guestPrintFailed", {"detail": "refused"}))

    def test_ftp(self) -> None:
        self.write(ftpHost="signs.example", ftpProtocol="ftp", ftpFormat="both")
        with mock.patch.object(delivery.ftplib, "FTP") as ftp:
            res = delivery.push_guest_wifi_ftp(self.d)
            self.assertEqual((res["message_key"], res["message_params"]), ("guestUploaded", {"files": "guest-wifi.png, guest-wifi.svg", "host": "signs.example"}))
            box = ftp.return_value.__enter__.return_value
            for said, key in (("530 no", "vndErrLogin"), ("550 full", "uploadFailed")):
                box.login.side_effect = ftplib.error_perm(said)
                self.assertEqual(delivery.push_guest_wifi_ftp(self.d)["error_key"], key)

    def test_sftp_uses_the_typed_password(self) -> None:
        self.write(ftpHost="signs.example", ftpProtocol="sftp", ftpPort=2222, ftpUser="sign", ftpPass="pw-1", ftpRemoteDir="/screens/")
        with mock.patch.object(delivery, "upload") as up:
            self.assertTrue(delivery.push_guest_wifi_ftp(self.d)["ok"])
            self.assertEqual(up.call_args[0][:5], ("signs.example", 2222, "sign", "pw-1", "/screens/"))
            up.side_effect = KeyedError("sshKeyChanged", "x", {"host": "signs.example"})
            res = delivery.push_guest_wifi_ftp(self.d)
        self.assertEqual((res["ok"], res["error_key"], res["error_params"]), (False, "sshKeyChanged", {"host": "signs.example"}))


class UploadTests(unittest.TestCase):
    def run_it(self, code: int = 0, err: str = "", password: str = "s3cret", folder: str = '/a "b"/') -> dict[str, Any]:
        seen: dict[str, Any] = {}

        def run(args: list[str], **k: Any) -> Any:
            seen.update(args=args, files={n: Path(k["cwd"], n).read_bytes() for n in os.listdir(k["cwd"])}, **k)
            return subprocess.CompletedProcess(args, code, "", err)
        with mock.patch.object(ssh_password.shutil, "which", lambda n: n if n == "sftp" else None), mock.patch.object(ssh_password.subprocess, "run", run):
            try:
                ssh_password.upload("192.0.2.9", 2222, "sign", password, folder, [("x.png", b"P"), ("x.svg", b"S")])
            except KeyedError as exc:
                seen["key"] = exc.key
        return seen

    def test_what_sftp_gets(self) -> None:
        seen = self.run_it()
        self.assertEqual(seen["files"], {"0": b"P", "1": b"S"})
        self.assertEqual(seen["input"], 'put 0 "/a \\"b\\"/x.png"\nput 1 "/a \\"b\\"/x.svg"\n')
        self.assertLess(seen["args"].index("BatchMode=no"), seen["args"].index("-b"))
        self.assertIn("StrictHostKeyChecking=accept-new", seen["args"])
        self.assertNotIn("s3cret", " ".join(seen["args"]) + seen["input"])
        self.assertEqual(self.run_it(folder="/")["input"], 'put 0 "x.png"\nput 1 "x.svg"\n')
        self.assertIn("BatchMode=yes", self.run_it(password="")["args"])

    def test_what_went_wrong(self) -> None:
        for code, said, password, key in (
                (255, "sign@192.0.2.9: Permission denied (publickey,password).", "s3cret", "vndErrLogin"), (255, "sign@192.0.2.9: Permission denied (publickey).", "", "cfgErrKey"),
                (255, "@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @\nHost key verification failed.", "s3cret", "sshKeyChanged"),
                (1, 'Connected to 192.0.2.9.\ndest open "/a/x.png": Permission denied', "s3cret", "uploadFailed"), (255, "Connection timed out", "s3cret", "v60WrFailed")):
            self.assertEqual(self.run_it(code, said, password)["key"], key, said)


if __name__ == "__main__":
    unittest.main()