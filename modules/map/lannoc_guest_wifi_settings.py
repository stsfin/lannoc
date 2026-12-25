"""The settings of the guest Wi-Fi: reading, checking and saving them, what each role gets to see, and new passwords."""
from __future__ import annotations

import datetime
import re
import secrets
import string
import threading
from pathlib import Path
from typing import Any, Dict, Tuple

import lannoc_flow_scheduler
from lannoc_common import KeyedError, load_json, number_between, secret_for, SECRET_MASK, write_json as _write_json
from lannoc_guest_password import BRANDS


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _local(iso: Any) -> datetime.datetime | None:
    """A saved time as the clock on the server's wall shows it."""
    try:
        return datetime.datetime.fromisoformat(str(iso or "").replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
    except ValueError:
        return None


def _day(iso: Any) -> str:
    when = _local(iso)
    return when.strftime("%Y-%m-%d") if when else ""


def _guest_wifi_file(data_dir: Path) -> Path:
    return data_dir / "v47_guest_wifi.json"


_DEFAULT_GUEST_CFG = {
    "enabled": False,
    "ssid": "Guest-WiFi",
    "security": "WPA",
    "password": "",
    "routerType": "manual",
    "routerUrl": "",
    "routerUser": "",
    "routerPass": "",
    "rotation": "manual",  # daily, weekly, schedule (the one below) or manual
    "rotationAt": "06:00",
    "rotationDay": 1,  # for weekly: 1 Monday to 7 Sunday
    "rotationSince": "",  # changes that were due before this are done or were never wanted
    "wordStyle": "readable",
    "posterLang": "en",
    "notifyWebhook": "",
    "lastRotated": "",
    "lastFailure": None,  # why the router did not take the last password
    "history": [],
    # v5.2 Automated Delivery, Auto-Print, FTP/SFTP Push & Public Infoscreen
    "publicInfoscreen": True,
    "infoscreenTheme": "dark",
    "infoscreenRefreshSec": 300,
    "autoScheduleEnabled": False,
    "autoScheduleCron": "06:00",
    "autoPrintOnRotate": False,
    "autoFtpOnRotate": False,
    "printMode": "ipp",
    "printTarget": "",
    "printFormat": "pdf",
    "ftpProtocol": "ftp",
    "ftpHost": "",
    "ftpPort": 21,
    "ftpUser": "",
    "ftpPass": "",
    "ftpRemoteDir": "/",
    "ftpFilename": "guest-wifi",
    "ftpFormat": "png",
    "lastPrint": None,  # {at, ok, text, key, params}
    "lastFtp": None,
}

_WORDS = [
    "amber", "cedar", "cloud", "coral", "delta", "ember", "fjord", "frost",
    "grove", "harbor", "ivory", "maple", "metro", "nova", "olive", "orbit",
    "pearl", "pine", "prism", "quartz", "river", "solar", "spark", "storm",
    "summit", "timber", "velvet", "zephyr",
]


def _gen_password(style: str = "readable") -> str:
    if style == "strong":
        alphabet = string.ascii_letters + string.digits
        return "".join(secrets.choice(alphabet) for _ in range(14))
    w1 = secrets.choice(_WORDS).capitalize()
    w2 = secrets.choice(_WORDS).capitalize()
    num = secrets.randbelow(900) + 100
    return f"{w1}-{w2}-{num}"


def _wifi_qr_payload(ssid: str, password: str, security: str = "WPA") -> str:
    def _esc_qr(s: str) -> str:
        return str(s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace(":", "\\:")
    sec = security if security in ("WPA", "WEP", "nopass") else "WPA"
    return f"WIFI:T:{sec};S:{_esc_qr(ssid)};P:{_esc_qr(password)};;"


_PASSWORD_FIELDS = {"routerPass": "routerUrl", "ftpPass": "ftpHost"}  # the page gets a mask for these, never the password
# What anybody who is signed in may see: the login that hangs on the wall, and how the card looks.
_SHOWN_TO_ALL = ("enabled", "ssid", "security", "password", "qrPayload", "lastRotated", "rotation", "rotationAt", "rotationDay", "wordStyle", "routerType",
                 "posterLang", "publicInfoscreen", "infoscreenTheme", "infoscreenRefreshSec")


def shown_guest_wifi(res: Dict[str, Any], admin: bool) -> Dict[str, Any]:
    """The answer for the page. Without administrator rights only the guest login, with limited: true."""
    cfg = res["config"]
    if not admin:
        return {"ok": True, "limited": True, "config": {k: cfg[k] for k in _SHOWN_TO_ALL if k in cfg}}
    return {**res, "brands": [{"id": k, "name": v[0], "tested": v[2]} for k, v in BRANDS.items()], "config": {**cfg, **{k: SECRET_MASK if cfg.get(k) else "" for k in _PASSWORD_FIELDS}}}


_config_lock = threading.RLock()  # around reading, changing and writing the settings, so that two saves do not lose one


def get_guest_wifi_config(data_dir: Path) -> Dict[str, Any]:
    with _config_lock:
        raw = load_json(_guest_wifi_file(data_dir), {}, dict)  # refuses rather than making a new password
        cfg = dict(_DEFAULT_GUEST_CFG)
        cfg.update(raw)
        rotated = cfg.pop("autoRotateOnSchedule", True)
        if "rotationAt" not in raw:  # saved when the choice did nothing: what really happened stays
            cfg["rotation"] = "schedule" if raw.get("autoScheduleEnabled") and rotated else "manual"
        if not cfg.get("password"):
            cfg["password"] = _gen_password(cfg.get("wordStyle", "readable"))
            cfg["lastRotated"] = _now_iso()
            _write_json(_guest_wifi_file(data_dir), cfg)
    cfg["qrPayload"] = _wifi_qr_payload(cfg["ssid"], cfg["password"], cfg.get("security", "WPA"))
    return {"ok": True, "config": cfg}


def _clock(text: Any) -> Tuple[int, int] | None:
    """(hour, minute) of a time such as 06:00, or None."""
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(text or "").strip())
    return (int(m[1]), int(m[2])) if m else None


def _bad_time(text: str) -> KeyedError:
    return KeyedError("guestBadTime", f"The time {text} cannot be understood. Write a time such as 06:00, or a schedule such as 0 6 * * 1-5.", {"time": text})


def save_guest_wifi_config(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    with _config_lock:
        cur = get_guest_wifi_config(data_dir)["config"]
        cur.pop("qrPayload", None)
        was = dict(cur)
        for k in (
            "enabled", "ssid", "security", "password", "routerType", "routerUrl", "routerUser", "routerPass",
            "rotation", "rotationAt", "rotationDay", "wordStyle", "posterLang", "notifyWebhook",
            "publicInfoscreen", "infoscreenTheme", "infoscreenRefreshSec",
            "autoScheduleEnabled", "autoScheduleCron", "autoPrintOnRotate", "autoFtpOnRotate",
            "printMode", "printTarget", "printFormat",
            "ftpProtocol", "ftpHost", "ftpPort", "ftpUser", "ftpPass", "ftpRemoteDir", "ftpFilename", "ftpFormat",
        ):
            if k in payload and not (k in _PASSWORD_FIELDS and payload[k] == SECRET_MASK):  # the mask: not changed
                cur[k] = payload[k]
        for k, address in _PASSWORD_FIELDS.items():
            cur[k] = str(cur.get(k) or "").removeprefix(SECRET_MASK)  # typed behind the mask
            if payload.get(k) in (None, SECRET_MASK) and was.get(address):  # kept: only for the server it was saved for
                secret_for("", cur[k], cur.get(address), was[address])
        cur["enabled"] = bool(cur.get("enabled", False))
        cur["ssid"] = str(cur.get("ssid") or "Guest-WiFi").strip()[:64]
        cur["security"] = str(cur.get("security") or "WPA").strip()
        cur["routerType"] = str(cur.get("routerType") or "manual").strip().lower()
        if cur["routerType"] not in BRANDS:
            cur["routerType"] = "manual"
        cur["routerUrl"] = str(cur.get("routerUrl") or "").strip()[:240]
        cur["rotation"] = str(cur.get("rotation") or "").strip().lower()
        if cur["rotation"] not in ("daily", "weekly", "schedule"):
            cur["rotation"] = "manual"
        cur["rotationAt"] = str(cur.get("rotationAt") or "06:00").strip()[:48]
        if not _clock(cur["rotationAt"]):
            raise _bad_time(cur["rotationAt"])
        cur["rotationDay"] = int(number_between("rotationDay", cur.get("rotationDay") or 1, 1, 7))
        if any(cur[k] != was.get(k) for k in ("rotation", "rotationAt", "rotationDay")):
            cur["rotationSince"] = _now_iso()  # a time that has passed today is not made up for
        cur["wordStyle"] = str(cur.get("wordStyle") or "readable").strip().lower()
        cur["notifyWebhook"] = str(cur.get("notifyWebhook") or "").strip()[:300]
        cur["publicInfoscreen"] = bool(cur.get("publicInfoscreen", True))
        cur["infoscreenTheme"] = "light" if str(cur.get("infoscreenTheme") or "").lower() == "light" else "dark"
        try:
            cur["infoscreenRefreshSec"] = max(30, min(3600, int(cur.get("infoscreenRefreshSec") or 300)))
        except Exception:
            cur["infoscreenRefreshSec"] = 300
        cur["autoScheduleEnabled"] = bool(cur.get("autoScheduleEnabled", False)) or cur["rotation"] == "schedule"
        cur["autoScheduleCron"] = str(cur.get("autoScheduleCron") or "06:00").strip()[:48]
        if cur["autoScheduleEnabled"] and not (_clock(cur["autoScheduleCron"]) or lannoc_flow_scheduler.cron_is_valid(cur["autoScheduleCron"])):
            raise _bad_time(cur["autoScheduleCron"])
        cur["autoPrintOnRotate"] = bool(cur.get("autoPrintOnRotate", False))
        cur["autoFtpOnRotate"] = bool(cur.get("autoFtpOnRotate", False))
        cur["printMode"] = str(cur.get("printMode") or "ipp").strip().lower()
        cur["printTarget"] = str(cur.get("printTarget") or "").strip()[:240]
        cur["printFormat"] = str(cur.get("printFormat") or "pdf").strip().lower()
        cur["ftpProtocol"] = str(cur.get("ftpProtocol") or "ftp").strip().lower()
        cur["ftpHost"] = str(cur.get("ftpHost") or "").strip()[:180]
        try:
            cur["ftpPort"] = max(1, min(65535, int(cur.get("ftpPort") or (22 if cur["ftpProtocol"] == "sftp" else 21))))
        except Exception:
            cur["ftpPort"] = 22 if cur["ftpProtocol"] == "sftp" else 21
        cur["ftpUser"] = str(cur.get("ftpUser") or "").strip()[:120]
        cur["ftpRemoteDir"] = str(cur.get("ftpRemoteDir") or "/").strip()[:200]
        cur["ftpFilename"] = str(cur.get("ftpFilename") or "guest-wifi").strip()[:80]
        cur["ftpFormat"] = str(cur.get("ftpFormat") or "png").strip().lower()
        _write_json(_guest_wifi_file(data_dir), cur)
        return get_guest_wifi_config(data_dir)
