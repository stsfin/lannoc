"""Z9 Control Center Guest Wi-Fi: daily rotating guest login, QR/label print studio, QR encoder, posters, auto-printing, signage push and the daily scheduler.
"""
from __future__ import annotations

import base64
import datetime
import ftplib
import html as html_lib
import io
import json
import os
import platform
import re
import secrets
import shutil
import socket
import string
import struct
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zlib

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import lannoc_flow_scheduler
from lannoc_common import KeyedError, SECRET_MASK, number_between, secret_for, load_json, write_json as _write_json
from lannoc_guest_password import BRANDS, change_password, check_password
from ssh_password import upload


# ============================================================================
# LAN NOC v4.7 — Phase 'Later': Tools Workspace, Unified QR/Label Print Studio & Daily Guest Wi-Fi Rotator
#   Pure Python stdlib (zero extra dependencies):
#   1. Daily Guest-Network Login & Auto-Rotating QR Code Generator (the password is changed on the
#      router by lannoc_guest_password.py, or only here in Local/Manual mode)
#      with optional Webhook/Home Assistant/Telegram/Discord delivery.
#   2. Unified QR Code & Cable Tag Print Studio printable sheet generator
#      (Guest Wi-Fi cards, Device Asset QR stickers, Patch-Cord wrap labels, Wall-Jack/Rack labels).
# ============================================================================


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


def _said(ok: bool, key: str, english: str, **params: Any) -> Dict[str, Any]:
    """An answer about a delivery, with the key the page translates it by."""
    kind = "message" if ok else "error"
    return {"ok": ok, kind: re.sub(r"\{(\w+)\}", lambda m: str(params.get(m[1], m[0])), english), f"{kind}_key": key, f"{kind}_params": params}


def _not_delivered(exc: Exception, key: str, english: str, **params: Any) -> Dict[str, Any]:
    return exc.refusal() if isinstance(exc, KeyedError) else _said(False, key, english, **params, detail=str(exc)[:200])


def _shown(result: Dict[str, Any]) -> Dict[str, Any]:
    kind = "message" if result.get("ok") else "error"
    return {"ok": bool(result.get("ok")), "text": str(result.get(kind) or "")[:300], "key": result.get(f"{kind}_key") or "", "params": result.get(f"{kind}_params") or {}}


def record_guest_wifi_delivery(data_dir: Path, kind: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """Keeps for the card how the last printing or upload went, and gives it back."""
    shown = _shown(result)
    with _config_lock:
        cur = get_guest_wifi_config(data_dir)["config"]
        cur.pop("qrPayload", None)
        cur["lastPrint" if kind == "print" else "lastFtp"] = {"at": _now_iso(), **shown}
        for old in ("lastPrintStatus", "lastPrintAt") if kind == "print" else ("lastFtpStatus", "lastFtpAt"):
            cur.pop(old, None)
        _write_json(_guest_wifi_file(data_dir), cur)
    return shown


def _send_guest_wifi_notification(cfg: Dict[str, Any], new_pw: str) -> Dict[str, Any] | None:
    wh = str(cfg.get("notifyWebhook") or "").strip()
    if not wh:
        return None
    try:
        msg = f"📶 Daily Guest Wi-Fi Updated\nSSID: {cfg.get('ssid')}\nPassword: {new_pw}\nRotated: {datetime.datetime.now():%Y-%m-%d %H:%M}"
        body = json.dumps({"content": msg, "text": msg, "ssid": cfg.get("ssid"), "password": new_pw}).encode("utf-8")
        req = urllib.request.Request(
            wh,
            data=body,
            headers={"Content-Type": "application/json", "User-Agent": "LAN-NOC-GuestWiFi/4.7"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            return _said(True, "guestNotified", "The message was sent.")
    except Exception as exc:
        return _said(False, "guestNotifyFailed", "The message was not sent: {detail}", detail=str(exc)[:160])


def _change(data_dir: Path, **values: Any) -> Dict[str, Any]:
    """Saves these values over the settings as they are now. A new password goes into the history too."""
    with _config_lock:
        cur = get_guest_wifi_config(data_dir)["config"]
        cur.pop("qrPayload", None)
        cur.update(values)
        if "password" in values:
            cur["history"] = [{"ts": cur["lastRotated"], "ssid": cur["ssid"], "password": cur["password"], "routerType": cur.get("routerType", "manual")},
                              *(cur.get("history") or [])][:14]
        _write_json(_guest_wifi_file(data_dir), cur)
    return cur


def _deliver(data_dir: Path, cfg: Dict[str, Any], saved: Dict[str, Any] | None) -> List[Dict[str, Any]]:
    """Prints and uploads what is ticked on the card."""
    told = []
    if cfg.get("autoPrintOnRotate"):
        told.append(record_guest_wifi_delivery(data_dir, "print", print_guest_wifi_poster(data_dir, saved=saved)))
    if cfg.get("autoFtpOnRotate"):
        told.append(record_guest_wifi_delivery(data_dir, "ftp", push_guest_wifi_ftp(data_dir, saved=saved)))
    return told


_rotate_lock = threading.Lock()  # the button and the schedule must not change it at the same time


def rotate_guest_wifi(data_dir: Path, payload: Dict[str, Any], saved: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """A new password, first on the router. When the router does not take it, nothing is saved, sent or printed: the card and the
    posters keep the password that works, and lastFailure says why. Raises the router's KeyedError."""
    with _rotate_lock:
        cur = get_guest_wifi_config(data_dir)["config"]
        cur.pop("qrPayload", None)
        new_pw = str(payload.get("password") or "").strip() or _gen_password(cur.get("wordStyle", "readable"))
        router = None
        try:
            if cur.get("security") != "nopass":
                check_password(new_pw)
            if cur.get("routerType", "manual") != "manual":
                router = change_password(cur, new_pw, saved or {})
        except KeyedError as exc:
            _change(data_dir, lastFailure={"at": _now_iso(), "error": str(exc), "error_key": exc.key, "error_params": exc.params})
            raise
        now = _now_iso()
        cur = _change(data_dir, password=new_pw, lastRotated=now, lastFailure=None)  # the router took a while: what was saved meanwhile stays
    told = [_send_guest_wifi_notification(cur, new_pw)]
    told = [_shown(r) for r in told if r]
    told += _deliver(data_dir, cur, saved)
    res = get_guest_wifi_config(data_dir)
    res["router"] = router  # None: only the card has the new password
    res["delivery"] = told  # how the message, the printing and the upload went
    return res


_POSTER_I18N = {
    "en": ("Guest Wi-Fi Access", "Scan with your phone camera or enter password:", "Updated", "Print Lobby Card"),
    "fi": ("Vieras-Wi-Fi", "Skannaa puhelimen kameralla tai syötä salasana:", "Päivitetty", "Tulosta aulakortti"),
    "sv": ("Gäst-Wi-Fi", "Skanna med mobilkameran eller ange lösenord:", "Uppdaterad", "Skriv ut kort"),
    "de": ("Gäste-WLAN", "Mit der Handykamera scannen oder Passwort eingeben:", "Aktualisiert", "Poster drucken"),
    "fr": ("Wi-Fi Invité", "Scannez avec votre téléphone ou saisissez le mot de passe :", "Mis à jour", "Imprimer l'affiche"),
    "es": ("Wi-Fi para Invitados", "Escanea con tu teléfono o introduce la contraseña:", "Actualizado", "Imprimir cartel"),
    "it": ("Wi-Fi Ospiti", "Scansiona con la fotocamera o inserisci la password:", "Aggiornato", "Stampa cartello"),
    "pt": ("Wi-Fi para Convidados", "Escaneie com a câmera ou digite a senha:", "Atualizado", "Imprimir cartaz"),
    "nl": ("Gast-Wi-Fi", "Scan met je telefooncamera of voer het wachtwoord in:", "Bijgewerkt", "Poster afdrukken"),
    "pl": ("Wi-Fi dla Gości", "Zeskanuj aparatem telefonu lub wpisz hasło:", "Zaktualizowano", "Drukuj plakat"),
    "cs": ("Wi-Fi pro hosty", "Naskenujte telefonem nebo zadejte heslo:", "Aktualizováno", "Tisknout plakát"),
    "da": ("Gæste-Wi-Fi", "Scan med telefonens kamera eller indtast adgangskode:", "Opdateret", "Udskriv plakat"),
    "nb": ("Gjeste-Wi-Fi", "Skann med mobilkameraet eller skriv inn passord:", "Oppdatert", "Skriv ut plakat"),
    "et": ("Külalis-Wi-Fi", "Skanni telefoni kaameraga või sisesta parool:", "Uuendatud", "Prindi plakat"),
    "lv": ("Viesu Wi-Fi", "Skenējiet ar tālruni vai ievadiet paroli:", "Atjaunināts", "Drukāt plakātu"),
    "lt": ("Svečių Wi-Fi", "Nuskaitykite telefonu arba įveskite slaptažodį:", "Atnaujinta", "Spausdinti plakatą"),
    "hu": ("Vendég Wi-Fi", "Olvassa be telefonjával vagy adja meg a jelszót:", "Frissítve", "Poszter nyomtatása"),
    "sk": ("Hosťovská Wi-Fi", "Naskenujte telefónom alebo zadajte heslo:", "Aktualizované", "Tlačiť plagát"),
    "sl": ("Gostovski Wi-Fi", "Skenirajte s telefonom ali vnesite geslo:", "Posodobljeno", "Natisni plakat"),
    "bg": ("Wi-Fi за гости", "Сканирайте с телефона или въведете паролата:", "Обновено", "Печат на плакат"),
    "el": ("Wi-Fi Επισκεπτών", "Σαρώστε με την κάμερα ή εισάγετε τον κωδικό:", "Ενημερώθηκε", "Εκτύπωση αφίσας"),
    "uk": ("Гостьовий Wi-Fi", "Відскануйте камерою або введіть пароль:", "Оновлено", "Друк постера"),
    "sr": ("Gostujući Wi-Fi", "Skenirajte kamerom telefona ili unesite lozinku:", "Ažurirano", "Štampaj poster"),
    "sq": ("Wi-Fi për Mysafirë", "Skanoni me kamerën e telefonit ose vendosni fjalëkalimin:", "Përditësuar", "Printo posterin"),
    "is": ("Gesta-Wi-Fi", "Skannaðu með símanum eða sláðu inn lykilorð:", "Uppfært", "Prenta veggspjald"),
    "ga": ("Wi-Fi Aoi", "Scan le ceamara d'fhón nó cuir isteach an pasfhocal:", "Nuashonraithe", "Priontáil Póstaer"),
    "mt": ("Guest Wi-Fi", "Skennja bil-kamera jew daħħal il-password:", "Aġġornat", "Stampa Poster"),
    "ja": ("ゲスト Wi-Fi", "スマートフォンのカメラでスキャン、またはパスワードを入力:", "更新日", "ポスターを印刷"),
    "ko": ("게스트 Wi-Fi", "스마트폰 카메라로 스캔하거나 비밀번호를 입력하세요:", "업데이트", "포스터 인쇄"),
    "hi": ("गेस्ट Wi-Fi", "फ़ोन कैमरे से स्कैन करें या पासवर्ड दर्ज करें:", "अपडेटेड", "पोस्टर प्रिंट करें"),
    "th": ("Guest Wi-Fi", "สแกนด้วยกล้องมือถือหรือกรอกรหัสผ่าน:", "อัปเดตเมื่อ", "พิมพ์โปสเตอร์"),
}


def build_guest_wifi_poster_html(data_dir: Path, lang: str = "", saved: Dict[str, Any] | None = None) -> str:
    cfg = get_guest_wifi_config(data_dir)["config"]
    use_lang = (lang or cfg.get("posterLang") or "en").strip().lower()
    hdr, scan_txt, upd_txt, print_btn = _POSTER_I18N.get(use_lang, _POSTER_I18N["en"])
    ssid = html_lib.escape(cfg.get("ssid") or "Guest-WiFi")
    pw = html_lib.escape(cfg.get("password") or "")
    qr_text = urllib.parse.quote(cfg.get("qrPayload") or "")
    rot = _day(cfg.get("lastRotated"))
    return f"""<!doctype html>
<html lang="{html_lib.escape(use_lang)}"><head><meta charset="utf-8"><title>{html_lib.escape(hdr)} — {ssid}</title>
<style>
body{{font-family:system-ui,Segoe UI,sans-serif;background:#0f172a;color:#f8fafc;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0}}
.card{{background:#1e293b;border:2px solid #38bdf8;border-radius:20px;padding:34px 40px;text-align:center;max-width:420px;box-shadow:0 24px 60px rgba(0,0,0,.45)}}
.qr{{background:#fff;padding:14px;border-radius:14px;display:inline-block;margin:18px 0}}
.pw{{font-family:ui-monospace,Consolas,monospace;font-size:22px;font-weight:700;letter-spacing:.04em;background:#0f172a;padding:10px 16px;border-radius:10px;border:1px solid #334155;margin-top:8px}}
.meta{{color:#94a3b8;font-size:12px;margin-top:14px}}
@media print{{body{{background:#fff;color:#0f172a}}.card{{background:#fff;border-color:#0f172a;box-shadow:none}}.pw{{background:#f1f5f9;color:#0f172a}}.no-print{{display:none}}}}
</style></head><body>
<div class="card">
  <div style="font-size:13px;letter-spacing:.12em;text-transform:uppercase;color:#38bdf8;font-weight:700">📶 {html_lib.escape(hdr)}</div>
  <h1 style="margin:8px 0 4px;font-size:28px">{ssid}</h1>
  <div class="qr"><img src="/guest-wifi/qr.svg?qr_only=1" alt="Wi-Fi QR" width="220" height="220" /></div>
  <div style="font-size:13px;color:#cbd5e1">{html_lib.escape(scan_txt)}</div>
  <div class="pw">{pw}</div>
  <div class="meta">{html_lib.escape(upd_txt)} {rot} · {html_lib.escape(_load_branding_info(saved or {}, data_dir)['brandName'])}</div>
  <div class="no-print" style="display:flex;gap:8px;justify-content:center;margin-top:16px">
    <button onclick="if(window.opener){{window.close();}}else if(history.length>1){{history.back();}}else{{location.href='/';}}" style="padding:8px 14px;border-radius:8px;border:1px solid #475569;background:#0f172a;color:#e2e8f0;font-weight:600;cursor:pointer">←</button>
    <button onclick="window.print()" style="padding:8px 18px;border-radius:8px;border:none;background:#38bdf8;color:#0f172a;font-weight:700;cursor:pointer">🖨️ {html_lib.escape(print_btn)}</button>
  </div>
</div>
</body></html>"""


# ============================================================================
# LAN NOC v5.2 — Automated Daily Guest Wi-Fi QR Printing, FTP/SFTP Push & Public Infoscreen
#   Pure Python stdlib (zero external dependencies):
#   1. ISO/IEC 18004 QR Code encoder (Byte mode, ECC-L, Versions 1-6, up to 134 UTF-8 bytes)
#      so QR posters, PNGs, SVGs, PDFs, and Infoscreens work 100% offline with zero external APIs.
#   2. White-label branded poster generators:
#      - SVG poster (/guest-wifi/qr.svg, or ?qr_only=1)
#      - PNG poster (/guest-wifi/qr.png, or ?qr_only=1)
#      - Vector A4 PDF 1.4 poster (/api/v47/guest-wifi/poster.pdf) & PostScript
#      - Public Infoscreen Kiosk HTML (/guest-wifi/screen) with zero login required
#   3. Auto-Printing engine:
#      - IPP (:631) / CUPS HTTP Print-Job (pure-Python RFC 8011 binary IPP frame)
#      - RAW TCP JetDirect (:9100) streaming PostScript or PDF
#      - Local CUPS `lp` / `lpr` CLI (Linux/macOS)
#      - Windows printer print helper (Windows standalone)
#   4. Digital Signage Push:
#      - FTP (ftplib.FTP), FTPS (ftplib.FTP_TLS), SFTP (paramiko or system sftp/scp CLI)
#   5. Background Cron / Daily Morning Scheduler for auto-rotate, auto-print, and auto-FTP push.
# ============================================================================


# ══════════════════════════════════════════════════════════════════════════════
# 1. Pure-Python ISO/IEC 18004 QR Code Encoder (Byte Mode, ECC-L, Versions 1-6)
# ══════════════════════════════════════════════════════════════════════════════

# (version, size, data_codewords, ec_codewords_per_block, num_blocks, align_centers)
_QR_VERSIONS: List[Tuple[int, int, int, int, int, List[int]]] = [
    (1, 21, 19, 7, 1, []),
    (2, 25, 34, 10, 1, [6, 18]),
    (3, 29, 55, 15, 1, [6, 22]),
    (4, 33, 80, 20, 1, [6, 26]),
    (5, 37, 108, 26, 1, [6, 30]),
    (6, 41, 136, 18, 2, [6, 34]),
]

# Precomputed GF(256) exp/log tables with primitive polynomial 0x11d
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator(degree: int) -> List[int]:
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        factor = _GF_EXP[i]
        for j, coef in enumerate(poly):
            nxt[j] ^= coef
            nxt[j + 1] ^= _gf_mul(coef, factor)
        poly = nxt
    return poly


def _rs_remainder(data: List[int], ec_len: int) -> List[int]:
    gen = _rs_generator(ec_len)
    rem = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = rem[i]
        if coef != 0:
            for j in range(1, len(gen)):
                rem[i + j] ^= _gf_mul(gen[j], coef)
    return rem[len(data):]


def _format_bits_ecc_l(mask: int) -> int:
    # ECC-L indicator = 01 (binary), mask = 0..7 -> 5-bit data
    data = (0b01 << 3) | (mask & 0x7)
    rem = data << 10
    poly = 0b10100110111
    for i in range(14, 9, -1):
        if rem & (1 << i):
            rem ^= poly << (i - 10)
    return ((data << 10) | rem) ^ 0b101010000010010


def encode_qr_matrix(text: str) -> List[List[bool]]:
    """Return a 2D boolean matrix (True = dark module) for `text` using QR Byte mode ECC-L."""
    raw = text.encode("utf-8")
    # Pick smallest version (1..6) that fits 4-bit mode + 8-bit length + bytes + 4-bit terminator
    chosen = None
    for spec in _QR_VERSIONS:
        ver, size, data_cw, ec_cw, nblocks, aligns = spec
        # Byte mode overhead: 4 bits mode + 8 bits length = 12 bits -> max bytes = data_cw - 2
        if len(raw) <= data_cw - 2:
            chosen = spec
            break
    if chosen is None:
        # Truncate gracefully if an extraordinarily long SSID/password exceeds 134 bytes
        chosen = _QR_VERSIONS[-1]
        raw = raw[: chosen[2] - 2]

    ver, size, data_cw, ec_cw, nblocks, aligns = chosen

    # Build bit stream: Mode 0100 (Byte), 8-bit length, data bytes, terminator, pad bytes
    bits: List[int] = []

    def _push(val: int, width: int) -> None:
        for b in range(width - 1, -1, -1):
            bits.append((val >> b) & 1)

    _push(0b0100, 4)
    _push(len(raw), 8)
    for byte in raw:
        _push(byte, 8)
    # Terminator up to 4 zeros
    cap_bits = data_cw * 8
    term = min(4, cap_bits - len(bits))
    _push(0, term)
    # Pad to byte boundary
    while len(bits) % 8 != 0:
        bits.append(0)
    # Convert to codewords
    codewords = []
    for i in range(0, len(bits), 8):
        v = 0
        for b in range(8):
            v = (v << 1) | bits[i + b]
        codewords.append(v)
    pad_toggle = 0
    while len(codewords) < data_cw:
        codewords.append(0xEC if pad_toggle == 0 else 0x11)
        pad_toggle ^= 1

    # Split into RS blocks and interleave (for versions 1-6 all blocks are equal size)
    blk_size = data_cw // nblocks
    data_blocks = [codewords[i * blk_size : (i + 1) * blk_size] for i in range(nblocks)]
    ec_blocks = [_rs_remainder(b, ec_cw) for b in data_blocks]

    final_cw: List[int] = []
    for i in range(blk_size):
        for b in data_blocks:
            final_cw.append(b[i])
    for i in range(ec_cw):
        for e in ec_blocks:
            final_cw.append(e[i])

    final_bits: List[int] = []
    for cw in final_cw:
        for b in range(7, -1, -1):
            final_bits.append((cw >> b) & 1)

    # Create base matrix + function-module mask
    mat = [[False] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    def _set_func(r: int, c: int, dark: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            mat[r][c] = dark
            is_func[r][c] = True

    # Finder patterns + separators
    def _finder(tr: int, tc: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = tr + dr, tc + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    dark = in_outer and (
                        dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4)
                    )
                    _set_func(r, c, dark)

    _finder(0, 0)
    _finder(0, size - 7)
    _finder(size - 7, 0)

    # Timing patterns
    for i in range(8, size - 8):
        _set_func(6, i, (i % 2) == 0)
        _set_func(i, 6, (i % 2) == 0)

    # Alignment patterns
    for ar in aligns:
        for ac in aligns:
            if (ar == 6 and ac == 6) or (ar == 6 and ac == size - 7) or (ar == size - 7 and ac == 6):
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    dark = max(abs(dr), abs(dc)) != 1
                    _set_func(ar + dr, ac + dc, dark)

    # Dark module + reserve format info areas
    _set_func(4 * ver + 9, 8, True)
    for i in range(9):
        if i != 6:
            is_func[8][i] = True
            is_func[i][8] = True
    for i in range(8):
        is_func[8][size - 1 - i] = True
    for i in range(7):
        is_func[size - 1 - i][8] = True

    # Place data bits in upward/downward 2-column zigzag
    bit_idx = 0
    col = size - 1
    upward = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not is_func[r][c]:
                    mat[r][c] = bool(final_bits[bit_idx]) if bit_idx < len(final_bits) else False
                    bit_idx += 1
        col -= 2
        upward = not upward

    # Evaluate all 8 mask patterns and pick lowest penalty
    def _mask_cond(m: int, r: int, c: int) -> bool:
        if m == 0:
            return (r + c) % 2 == 0
        if m == 1:
            return r % 2 == 0
        if m == 2:
            return c % 3 == 0
        if m == 3:
            return (r + c) % 3 == 0
        if m == 4:
            return ((r // 2) + (c // 3)) % 2 == 0
        if m == 5:
            return ((r * c) % 2) + ((r * c) % 3) == 0
        if m == 6:
            return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
        return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0

    def _apply_format(grid: List[List[bool]], mask: int) -> None:
        fb = _format_bits_ecc_l(mask)
        # Around top-left finder
        coords1 = [
            (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
            (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
        ]
        # Bottom-left and top-right
        coords2 = [
            (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
            (size - 5, 8), (size - 6, 8), (size - 7, 8),
            (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5),
            (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1),
        ]
        for idx in range(15):
            bit = bool((fb >> (14 - idx)) & 1)
            r1, c1 = coords1[idx]
            r2, c2 = coords2[idx]
            grid[r1][c1] = bit
            grid[r2][c2] = bit

    def _penalty(grid: List[List[bool]]) -> int:
        pen = 0
        # Rule 1: runs of >= 5 same color in rows/cols
        for r in range(size):
            run = 1
            for c in range(1, size):
                if grid[r][c] == grid[r][c - 1]:
                    run += 1
                    if run == 5:
                        pen += 3
                    elif run > 5:
                        pen += 1
                else:
                    run = 1
        for c in range(size):
            run = 1
            for r in range(1, size):
                if grid[r][c] == grid[r - 1][c]:
                    run += 1
                    if run == 5:
                        pen += 3
                    elif run > 5:
                        pen += 1
                else:
                    run = 1
        # Rule 2: 2x2 blocks
        for r in range(size - 1):
            for c in range(size - 1):
                v = grid[r][c]
                if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                    pen += 3
        return pen

    best_grid = None
    best_pen = 10**9
    for m in range(8):
        cand = [row[:] for row in mat]
        for r in range(size):
            for c in range(size):
                if not is_func[r][c] and _mask_cond(m, r, c):
                    cand[r][c] = not cand[r][c]
        _apply_format(cand, m)
        p = _penalty(cand)
        if p < best_pen:
            best_pen = p
            best_grid = cand

    return best_grid or mat


# ══════════════════════════════════════════════════════════════════════════════
# 2. Pure-Python PNG Encoder & Crisp 5x7 Pixel Font for Branded PNG Posters
# ══════════════════════════════════════════════════════════════════════════════

_FONT_5X7: Dict[str, List[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11100", "10010", "10001", "10001", "10001", "10010", "11100"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10011", "10101", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "/": ["00001", "00010", "00100", "00100", "01000", "10000", "00000"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    "@": ["01110", "10001", "10111", "10101", "10110", "10000", "01110"],
    "#": ["01010", "11111", "01010", "01010", "11111", "01010", "00000"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    "a": ["00000", "00000", "01110", "00001", "01111", "10001", "01111"],
    "b": ["10000", "10000", "10110", "11001", "10001", "10001", "11110"],
    "c": ["00000", "00000", "01110", "10000", "10000", "10001", "01110"],
    "d": ["00001", "00001", "01101", "10011", "10001", "10001", "01111"],
    "e": ["00000", "00000", "01110", "10001", "11111", "10000", "01110"],
    "f": ["00110", "01001", "01000", "11100", "01000", "01000", "01000"],
    "g": ["00000", "01111", "10001", "10001", "01111", "00001", "01110"],
    "h": ["10000", "10000", "10110", "11001", "10001", "10001", "10001"],
    "i": ["00100", "00000", "01100", "00100", "00100", "00100", "01110"],
    "j": ["00010", "00000", "00110", "00010", "00010", "10010", "01100"],
    "k": ["10000", "10000", "10010", "10100", "11000", "10100", "10010"],
    "l": ["01100", "00100", "00100", "00100", "00100", "00100", "00011"],
    "m": ["00000", "00000", "11010", "10101", "10101", "10001", "10001"],
    "n": ["00000", "00000", "10110", "11001", "10001", "10001", "10001"],
    "o": ["00000", "00000", "01110", "10001", "10001", "10001", "01110"],
    "p": ["00000", "00000", "11110", "10001", "11110", "10000", "10000"],
    "q": ["00000", "00000", "01101", "10011", "01111", "00001", "00001"],
    "r": ["00000", "00000", "10110", "11001", "10000", "10000", "10000"],
    "s": ["00000", "00000", "01110", "10000", "01110", "00001", "11110"],
    "t": ["01000", "01000", "11100", "01000", "01000", "01001", "00110"],
    "u": ["00000", "00000", "10001", "10001", "10001", "10011", "01101"],
    "v": ["00000", "00000", "10001", "10001", "10001", "01010", "00100"],
    "w": ["00000", "00000", "10001", "10001", "10101", "10101", "01010"],
    "x": ["00000", "00000", "10001", "01010", "00100", "01010", "10001"],
    "y": ["00000", "00000", "10001", "10001", "01111", "00001", "01110"],
    "z": ["00000", "00000", "11111", "00010", "00100", "01000", "11111"],
    "\"": ["01010", "01010", "01010", "00000", "00000", "00000", "00000"],
    "$": ["00100", "01111", "10100", "01110", "00101", "11110", "00100"],
    "%": ["11000", "11001", "00010", "00100", "01000", "10011", "00011"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    "'": ["01100", "00100", "01000", "00000", "00000", "00000", "00000"],
    "*": ["00000", "00100", "10101", "01110", "10101", "00100", "00000"],
    ",": ["00000", "00000", "00000", "00000", "01100", "00100", "01000"],
    ";": ["00000", "01100", "01100", "00000", "01100", "00100", "01000"],
    "<": ["00010", "00100", "01000", "10000", "01000", "00100", "00010"],
    "=": ["00000", "00000", "11111", "00000", "11111", "00000", "00000"],
    ">": ["01000", "00100", "00010", "00001", "00010", "00100", "01000"],
    "?": ["01110", "10001", "00001", "00010", "00100", "00000", "00100"],
    "[": ["01110", "01000", "01000", "01000", "01000", "01000", "01110"],
    "\\": ["10000", "01000", "00100", "00100", "00010", "00001", "00000"],
    "]": ["01110", "00010", "00010", "00010", "00010", "00010", "01110"],
    "^": ["00100", "01010", "10001", "00000", "00000", "00000", "00000"],
    "`": ["01000", "00100", "00010", "00000", "00000", "00000", "00000"],
    "{": ["00010", "00100", "00100", "01000", "00100", "00100", "00010"],
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    "}": ["01000", "00100", "00100", "00010", "00100", "00100", "01000"],
    "~": ["00000", "00000", "01000", "10101", "00010", "00000", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _encode_rgb_png(width: int, height: int, rgb_buf: bytearray) -> bytes:
    raw_rows = bytearray()
    stride = width * 3
    for y in range(height):
        raw_rows.append(0)  # Filter type 0 (None)
        start = y * stride
        raw_rows.extend(rgb_buf[start : start + stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 6)
    return b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")


def _fill_rect(buf: bytearray, w: int, h: int, x0: int, y0: int, rw: int, rh: int, rgb: Tuple[int, int, int]) -> None:
    r, g, b = rgb
    x1 = max(0, min(w, x0 + rw))
    y1 = max(0, min(h, y0 + rh))
    x0 = max(0, min(w, x0))
    y0 = max(0, min(h, y0))
    if x1 <= x0 or y1 <= y0:
        return
    row_bytes = bytes([r, g, b]) * (x1 - x0)
    stride = w * 3
    for y in range(y0, y1):
        idx = y * stride + x0 * 3
        buf[idx : idx + len(row_bytes)] = row_bytes


def _draw_text_centered(
    buf: bytearray, w: int, h: int, text: str, y0: int, scale: int, rgb: Tuple[int, int, int], room: int = 0
) -> None:
    clean = "".join(ch if ch in _FONT_5X7 else " " for ch in str(text or ""))
    if not clean:
        return
    scale = max(1, min(scale, ((room or w - 80) + 1) // (6 * len(clean))))  # smaller rather than over the edge
    char_w = 6 * scale
    total_w = len(clean) * char_w - scale
    x = max(8, (w - total_w) // 2)
    for ch in clean:
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    _fill_rect(buf, w, h, x + gx * scale, y0 + gy * scale, scale, scale, rgb)
        x += char_w


def _load_branding_info(saved: Dict[str, Any], data_dir: Path) -> Dict[str, Any]:
    info = {
        "brandName": "Z9 Control Center",
        "brandSubtitle": "",
        "accentColor": "#38bdf8",
        "logoDataUri": "",
        "logoUrl": "",
    }
    try:
        from lannoc_branding import get_branding_config, read_branding_logo
        br = get_branding_config(saved or {}, data_dir)
        if br.get("enabled"):
            info["brandName"] = str(br.get("brandName") or "Z9 Control Center").strip()
            info["brandSubtitle"] = str(br.get("brandSubtitle") or "").strip()
            info["logoUrl"] = str(br.get("reportLogoUrl") or br.get("topbarLogoUrl") or "").strip()
            for slot in ("report", "topbar"):
                raw, ctype = read_branding_logo(saved or {}, data_dir, slot=slot)
                if raw and ctype:
                    b64 = base64.b64encode(raw).decode("ascii")
                    info["logoDataUri"] = f"data:{ctype};base64,{b64}"
                    break
    except Exception:
        pass
    return info


def _qr_svg_rects(matrix: List[List[bool]], x_off: int, y_off: int, scale: int, color: str = "#0f172a") -> str:
    parts = [f'<g fill="{color}">']
    for r, row in enumerate(matrix):
        for c, dark in enumerate(row):
            if dark:
                parts.append(f'<rect x="{x_off + c * scale}" y="{y_off + r * scale}" width="{scale}" height="{scale}"/>')
    parts.append("</g>")
    return "".join(parts)


def build_guest_wifi_qr_svg(
    data_dir: Path,
    saved: Optional[Dict[str, Any]] = None,
    lang: str = "",
    theme: str = "",
    qr_only: bool = False,
) -> bytes:
    """Render either a pure QR SVG (?qr_only=1) or a branded 800x1040 lobby/signage poster SVG."""
    from lannoc_guest_wifi import _POSTER_I18N, get_guest_wifi_config

    cfg = get_guest_wifi_config(data_dir)["config"]
    matrix = encode_qr_matrix(cfg.get("qrPayload") or "")
    n = len(matrix)

    if qr_only:
        scale = 10
        quiet = 4 * scale
        dim = n * scale + 2 * quiet
        rects = _qr_svg_rects(matrix, quiet, quiet, scale, "#000000")
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" width="{dim}" height="{dim}">'
            f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>{rects}</svg>'
        )
        return svg.encode("utf-8")

    use_lang = (lang or cfg.get("posterLang") or "en").strip().lower()
    hdr, scan_txt, upd_txt, _ = _POSTER_I18N.get(use_lang, _POSTER_I18N["en"])
    use_theme = (theme or cfg.get("infoscreenTheme") or "dark").strip().lower()
    is_light = use_theme == "light"

    bg = "#f8fafc" if is_light else "#0f172a"
    card_bg = "#ffffff" if is_light else "#1e293b"
    border = "#0284c7" if is_light else "#38bdf8"
    fg = "#0f172a" if is_light else "#f8fafc"
    muted = "#475569" if is_light else "#94a3b8"
    pw_bg = "#f1f5f9" if is_light else "#0b1120"
    pw_border = "#cbd5e1" if is_light else "#334155"

    brand = _load_branding_info(saved or {}, data_dir)
    brand_name = html_lib.escape(brand["brandName"])
    ssid = html_lib.escape(cfg.get("ssid") or "Guest-WiFi")
    pw = html_lib.escape(cfg.get("password") or "")
    rot = _day(cfg.get("lastRotated"))

    # Fit QR nicely into a 420x420 white box centered at x=400, y=500
    scale = max(6, 360 // n)
    qr_px = n * scale
    box_w = qr_px + 48
    box_x = (800 - box_w) // 2
    box_y = 265
    qr_x = box_x + 24
    qr_y = box_y + 24
    rects = _qr_svg_rects(matrix, qr_x, qr_y, scale, "#000000")

    logo_el = ""
    if brand["logoDataUri"]:
        logo_el = f'<image href="{brand["logoDataUri"]}" x="300" y="64" width="200" height="54" preserveAspectRatio="xMidYMid meet"/>'
        hdr_y = 148
        ssid_y = 212
    else:
        hdr_y = 118
        ssid_y = 192

    after_qr_y = box_y + box_w + 54
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 1040" width="800" height="1040">
  <rect width="800" height="1040" fill="{bg}"/>
  <rect x="44" y="40" width="712" height="960" rx="28" fill="{card_bg}" stroke="{border}" stroke-width="4"/>
  {logo_el}
  <text x="400" y="{hdr_y}" text-anchor="middle" font-family="system-ui,Segoe UI,Arial,sans-serif" font-size="22" font-weight="700" letter-spacing="3" fill="{border}">{html_lib.escape(hdr.upper())}</text>
  <text x="400" y="{ssid_y}" text-anchor="middle" font-family="system-ui,Segoe UI,Arial,sans-serif" font-size="52" font-weight="800" fill="{fg}">{ssid}</text>
  <rect x="{box_x}" y="{box_y}" width="{box_w}" height="{box_w}" rx="20" fill="#ffffff" stroke="{pw_border}" stroke-width="2"/>
  {rects}
  <text x="400" y="{after_qr_y}" text-anchor="middle" font-family="system-ui,Segoe UI,Arial,sans-serif" font-size="22" fill="{muted}">{html_lib.escape(scan_txt)}</text>
  <rect x="120" y="{after_qr_y + 26}" width="560" height="86" rx="16" fill="{pw_bg}" stroke="{pw_border}" stroke-width="2"/>
  <text x="400" y="{after_qr_y + 84}" text-anchor="middle" font-family="ui-monospace,Consolas,monospace" font-size="40" font-weight="800" letter-spacing="2" fill="{fg}">{pw}</text>
  <text x="400" y="962" text-anchor="middle" font-family="system-ui,Segoe UI,Arial,sans-serif" font-size="20" fill="{muted}">{html_lib.escape(upd_txt)} {rot} · {brand_name}</text>
</svg>"""
    return svg.encode("utf-8")


def build_guest_wifi_qr_png(
    data_dir: Path,
    saved: Optional[Dict[str, Any]] = None,
    theme: str = "",
    qr_only: bool = False,
) -> bytes:
    """Render either a pure QR PNG (?qr_only=1) or a crisp 720x960 signage PNG poster (zero PIL)."""
    cfg = get_guest_wifi_config(data_dir)["config"]
    matrix = encode_qr_matrix(cfg.get("qrPayload") or "")
    n = len(matrix)

    if qr_only:
        scale = 10
        quiet = 4 * scale
        dim = n * scale + 2 * quiet
        buf = bytearray([255, 255, 255]) * (dim * dim)
        for r, row in enumerate(matrix):
            for c, dark in enumerate(row):
                if dark:
                    _fill_rect(buf, dim, dim, quiet + c * scale, quiet + r * scale, scale, scale, (0, 0, 0))
        return _encode_rgb_png(dim, dim, buf)

    use_theme = (theme or cfg.get("infoscreenTheme") or "dark").strip().lower()
    is_light = use_theme == "light"
    bg = (248, 250, 252) if is_light else (15, 23, 42)
    card = (255, 255, 255) if is_light else (30, 41, 59)
    accent = (2, 132, 199) if is_light else (56, 189, 248)
    fg = (15, 23, 42) if is_light else (248, 250, 252)
    muted = (100, 116, 139) if is_light else (148, 163, 184)
    pw_bg = (241, 245, 249) if is_light else (11, 17, 32)

    w, h = 720, 960
    buf = bytearray(bytes(bg)) * (w * h)
    # Outer accent border + card body
    _fill_rect(buf, w, h, 32, 32, w - 64, h - 64, accent)
    _fill_rect(buf, w, h, 36, 36, w - 72, h - 72, card)

    brand = _load_branding_info(saved or {}, data_dir)
    ssid = str(cfg.get("ssid") or "Guest-WiFi")
    pw = str(cfg.get("password") or "")
    rot = _day(cfg.get("lastRotated"))

    _draw_text_centered(buf, w, h, "GUEST WI-FI ACCESS", 78, 3, accent)
    ssid_scale = 5 if len(ssid) <= 18 else (4 if len(ssid) <= 24 else 3)
    _draw_text_centered(buf, w, h, ssid, 132, ssid_scale, fg)

    # White QR container + QR modules
    scale = max(6, 340 // n)
    qr_px = n * scale
    box_w = qr_px + 40
    box_x = (w - box_w) // 2
    box_y = 220
    _fill_rect(buf, w, h, box_x, box_y, box_w, box_w, (255, 255, 255))
    qx, qy = box_x + 20, box_y + 20
    for r, row in enumerate(matrix):
        for c, dark in enumerate(row):
            if dark:
                _fill_rect(buf, w, h, qx + c * scale, qy + r * scale, scale, scale, (0, 0, 0))

    after_y = box_y + box_w + 46
    _draw_text_centered(buf, w, h, "SCAN QR OR ENTER PASSWORD", after_y, 2, muted)
    _fill_rect(buf, w, h, 88, after_y + 34, w - 176, 78, accent)
    _fill_rect(buf, w, h, 90, after_y + 36, w - 180, 74, pw_bg)
    pw_scale = 4 if len(pw) <= 20 else 3
    _draw_text_centered(buf, w, h, pw, after_y + 56, pw_scale, fg, room=w - 200)

    footer = f"UPDATED {rot} - {brand['brandName']}"
    _draw_text_centered(buf, w, h, footer[:44], h - 82, 2, muted)
    return _encode_rgb_png(w, h, buf)


# ══════════════════════════════════════════════════════════════════════════════
# 3. Pure-Python Vector A4 PDF 1.4 & PostScript Lobby Sheet Generators
# ══════════════════════════════════════════════════════════════════════════════

def _pdf_escape(s: str) -> str:
    # Keep PDF standard Helvetica safe (WinAnsi / ASCII)
    clean = str(s or "").encode("latin-1", "replace").decode("latin-1")
    return clean.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_guest_wifi_poster_pdf(data_dir: Path, saved: Optional[Dict[str, Any]] = None, lang: str = "") -> bytes:
    """Generate a razor-sharp vector A4 PDF 1.4 lobby QR sheet (pure Python, zero deps)."""
    from lannoc_guest_wifi import _POSTER_I18N, get_guest_wifi_config

    cfg = get_guest_wifi_config(data_dir)["config"]
    use_lang = (lang or cfg.get("posterLang") or "en").strip().lower()
    hdr, scan_txt, upd_txt, _ = _POSTER_I18N.get(use_lang, _POSTER_I18N["en"])
    brand = _load_branding_info(saved or {}, data_dir)
    ssid = str(cfg.get("ssid") or "Guest-WiFi")
    pw = str(cfg.get("password") or "")
    rot = _day(cfg.get("lastRotated"))
    matrix = encode_qr_matrix(cfg.get("qrPayload") or "")
    n = len(matrix)

    # A4 portrait: 595 x 842 pt
    pw_w, pw_h = 595, 842
    ops: List[str] = []
    # Card border
    ops.append("0.01 0.52 0.78 RG 2 w 55 72 485 698 re S")
    # Header
    ops.append("0.01 0.52 0.78 rg")
    ops.append(f"BT /F2 16 Tf 297 720 Td ({_pdf_escape(hdr.upper())}) Tj ET")
    # Centering helper via rough char width for Helvetica
    def _centered_text(font: str, size: int, y: int, txt: str, rgb: str = "0.06 0.09 0.16 rg") -> None:
        approx_w = len(txt) * size * 0.54
        x = max(70, int((pw_w - approx_w) / 2))
        ops.append(rgb)
        ops.append(f"BT /{font} {size} Tf {x} {y} Td ({_pdf_escape(txt)}) Tj ET")

    # Replace header with centered version
    ops.pop()
    ops.pop()
    _centered_text("F2", 15, 720, hdr.upper(), "0.01 0.52 0.78 rg")
    _centered_text("F2", 34, 672, ssid, "0.06 0.09 0.16 rg")

    # Vector QR code centered in 280x280 pt area
    mod_pt = round(260.0 / n, 3)
    qr_size = mod_pt * n
    qr_x0 = (pw_w - qr_size) / 2.0
    qr_y_top = 620.0
    ops.append("0 0 0 rg")
    for r, row in enumerate(matrix):
        for c, dark in enumerate(row):
            if dark:
                x = qr_x0 + c * mod_pt
                y = qr_y_top - (r + 1) * mod_pt
                ops.append(f"{x:.2f} {y:.2f} {mod_pt:.2f} {mod_pt:.2f} re f")

    _centered_text("F1", 13, 320, scan_txt, "0.28 0.34 0.42 rg")
    # Password box
    ops.append("0.94 0.96 0.98 rg 0.80 0.84 0.89 RG 1 w 110 245 375 56 re B")
    _centered_text("F3", 24, 265, pw, "0.06 0.09 0.16 rg")
    _centered_text("F1", 11, 110, f"{upd_txt} {rot}  |  {brand['brandName']}", "0.40 0.46 0.54 rg")

    stream = "\n".join(ops).encode("latin-1", "replace")

    objs: List[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R /F2 5 0 R /F3 6 0 R >> >> /Contents 7 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >> endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >> endobj\n",
        b"6 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >> endobj\n",
        f"7 0 obj << /Length {len(stream)} >> stream\n".encode("ascii") + stream + b"\nendstream endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def build_guest_wifi_poster_ps(data_dir: Path, saved: Optional[Dict[str, Any]] = None, lang: str = "") -> bytes:
    """Generate a clean PostScript Level 2 A4 lobby QR sheet for RAW :9100 network printers."""
    from lannoc_guest_wifi import _POSTER_I18N, get_guest_wifi_config

    cfg = get_guest_wifi_config(data_dir)["config"]
    use_lang = (lang or cfg.get("posterLang") or "en").strip().lower()
    hdr, scan_txt, upd_txt, _ = _POSTER_I18N.get(use_lang, _POSTER_I18N["en"])
    brand = _load_branding_info(saved or {}, data_dir)
    ssid = str(cfg.get("ssid") or "Guest-WiFi")
    pw = str(cfg.get("password") or "")
    rot = _day(cfg.get("lastRotated"))
    matrix = encode_qr_matrix(cfg.get("qrPayload") or "")
    n = len(matrix)
    mod_pt = round(260.0 / n, 3)
    qr_x0 = (595.0 - mod_pt * n) / 2.0
    qr_y_top = 620.0

    lines = [
        "%!PS-Adobe-3.0",
        "%%Page: 1 1",
        "/center { dup stringwidth pop 2 div 297.5 exch sub 3 -1 roll moveto show } def",
        "/latin { findfont dup length dict begin { 1 index /FID ne { def } { pop pop } ifelse } forall"
        " /Encoding ISOLatin1Encoding def currentdict end /Z9Font exch definefont exch scalefont setfont } def",
        "2 setlinewidth 55 72 485 698 rectstroke",
        "16 /Helvetica-Bold latin",
        f"720 ({_pdf_escape(hdr.upper())}) center",
        "34 /Helvetica-Bold latin",
        f"672 ({_pdf_escape(ssid)}) center",
        "0 setgray",
    ]
    for r, row in enumerate(matrix):
        for c, dark in enumerate(row):
            if dark:
                x = qr_x0 + c * mod_pt
                y = qr_y_top - (r + 1) * mod_pt
                lines.append(f"{x:.2f} {y:.2f} {mod_pt:.2f} {mod_pt:.2f} rectfill")
    footer_txt = f"{upd_txt} {rot}  |  {brand['brandName']}"
    lines.extend([
        "13 /Helvetica latin",
        f"320 ({_pdf_escape(scan_txt)}) center",
        "1 setlinewidth 110 245 375 56 rectstroke",
        "24 /Courier-Bold latin",
        f"265 ({_pdf_escape(pw)}) center",
        "11 /Helvetica latin",
        f"110 ({_pdf_escape(footer_txt)}) center",
        "showpage",
        "%%EOF",
    ])
    return ("\n".join(lines) + "\n").encode("latin-1", "replace")


# ══════════════════════════════════════════════════════════════════════════════
# 4. Public White-Label Infoscreen Kiosk HTML (/guest-wifi/screen)
# ══════════════════════════════════════════════════════════════════════════════

def build_guest_wifi_infoscreen_html(
    data_dir: Path,
    saved: Optional[Dict[str, Any]] = None,
    lang: str = "",
    theme: str = "",
) -> str:
    """Zero-login, full-screen responsive lobby TV / Infoscreen page with inline SVG QR."""
    from lannoc_guest_wifi import _POSTER_I18N, get_guest_wifi_config

    cfg = get_guest_wifi_config(data_dir)["config"]
    use_lang = (lang or cfg.get("posterLang") or "en").strip().lower()
    hdr, scan_txt, upd_txt, _ = _POSTER_I18N.get(use_lang, _POSTER_I18N["en"])
    use_theme = (theme or cfg.get("infoscreenTheme") or "dark").strip().lower()
    is_light = use_theme == "light"
    refresh_sec = max(30, min(3600, int(cfg.get("infoscreenRefreshSec") or 300)))

    brand = _load_branding_info(saved or {}, data_dir)
    brand_name = html_lib.escape(brand["brandName"])
    logo_html = (
        f'<img src="{brand["logoDataUri"]}" alt="{brand_name}" class="brand-logo" />'
        if brand["logoDataUri"]
        else ""
    )
    ssid = html_lib.escape(cfg.get("ssid") or "Guest-WiFi")
    pw = html_lib.escape(cfg.get("password") or "")
    rot = _day(cfg.get("lastRotated"))
    qr_svg = build_guest_wifi_qr_svg(data_dir, saved=saved, qr_only=True).decode("utf-8")

    bg = "#f1f5f9" if is_light else "#070d1a"
    card = "#ffffff" if is_light else "#111c33"
    fg = "#0f172a" if is_light else "#f8fafc"
    muted = "#475569" if is_light else "#94a3b8"
    accent = "#0284c7" if is_light else "#38bdf8"
    pw_bg = "#f8fafc" if is_light else "#070d1a"
    border = "#cbd5e1" if is_light else "#1e3a5f"

    return f"""<!doctype html>
<html lang="{html_lib.escape(use_lang)}">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<meta http-equiv="refresh" content="{refresh_sec}" />
<title>{html_lib.escape(hdr)} — {ssid}</title>
<style>
  *{{box-sizing:border-box}}
  html,body{{height:100%;margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:{bg};color:{fg}}}
  body{{display:flex;align-items:center;justify-content:center;padding:3vmin}}
  .screen{{width:min(1120px,94vw);background:{card};border:2px solid {accent};border-radius:28px;padding:4.5vmin 5vmin;
           display:grid;grid-template-columns:1.15fr 0.85fr;gap:4.5vmin;align-items:center;box-shadow:0 30px 90px rgba(0,0,0,.35)}}
  .brand-row{{display:flex;align-items:center;gap:14px;margin-bottom:1.8vmin}}
  .brand-logo{{max-height:54px;max-width:220px;object-fit:contain}}
  .eyebrow{{font-size:clamp(13px,1.5vmin,18px);letter-spacing:.14em;text-transform:uppercase;color:{accent};font-weight:800}}
  h1{{margin:0 0 2.2vmin;font-size:clamp(32px,5.5vmin,64px);line-height:1.08;word-break:break-word}}
  .scan{{font-size:clamp(15px,2vmin,22px);color:{muted};margin-bottom:1.8vmin}}
  .pw-box{{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:clamp(22px,3.6vmin,44px);font-weight:800;
           letter-spacing:.05em;background:{pw_bg};border:2px solid {border};border-radius:16px;padding:1.8vmin 2.4vmin;
           display:inline-block;word-break:break-all}}
  .meta{{margin-top:3vmin;font-size:clamp(12px,1.5vmin,16px);color:{muted};display:flex;gap:16px;flex-wrap:wrap;align-items:center}}
  .qr-wrap{{background:#fff;padding:2.2vmin;border-radius:22px;display:flex;align-items:center;justify-content:center;
            box-shadow:0 12px 40px rgba(0,0,0,.22)}}
  .qr-wrap svg{{width:100%;height:auto;max-width:400px;display:block}}
  @media (max-width:780px){{.screen{{grid-template-columns:1fr;text-align:center}}.brand-row,.meta{{justify-content:center}}}}
</style>
</head>
<body>
  <main class="screen">
    <div>
      <div class="brand-row">
        {logo_html}
        <div class="eyebrow">📶 {html_lib.escape(hdr)}</div>
      </div>
      <h1>{ssid}</h1>
      <div class="scan">{html_lib.escape(scan_txt)}</div>
      <div class="pw-box">{pw}</div>
      <div class="meta">
        <span>{html_lib.escape(upd_txt)} {rot}</span>
        <span>·</span>
        <span>{brand_name}</span>
        <span>·</span>
        <span id="gw-clock"></span>
      </div>
    </div>
    <div class="qr-wrap">{qr_svg}</div>
  </main>
  <script>
    function _tick(){{var el=document.getElementById("gw-clock");if(el)el.textContent=new Date().toLocaleTimeString([],{{hour:"2-digit",minute:"2-digit"}});}}
    _tick();setInterval(_tick,15000);
  </script>
</body>
</html>"""


# ══════════════════════════════════════════════════════════════════════════════
# 5. Auto-Print Engine (IPP :631 / CUPS, RAW :9100, Linux lp, Windows Printer)
# ══════════════════════════════════════════════════════════════════════════════

def _ipp_attr(tag: int, name: str, value: str) -> bytes:
    nb = name.encode("utf-8")
    vb = value.encode("utf-8")
    return struct.pack(">BH", tag, len(nb)) + nb + struct.pack(">H", len(vb)) + vb


def _send_ipp_print_job(printer_url: str, doc_bytes: bytes, mime_type: str, job_name: str = "LAN-NOC-Guest-WiFi") -> str:
    url = printer_url.strip()
    if url.startswith("ipp://"):
        url = "http://" + url[6:]
    elif url.startswith("ipps://"):
        url = "https://" + url[7:]
    if not url.startswith(("http://", "https://")):
        url = f"http://{url}:631/ipp/print"
    ipp_uri = url.replace("http://", "ipp://", 1).replace("https://", "ipps://", 1)

    # RFC 8011 IPP v1.1 Print-Job (op 0x0002)
    header = struct.pack(">BBHI", 1, 1, 0x0002, 1)
    attrs = bytearray([0x01])  # operation-attributes-tag
    attrs.extend(_ipp_attr(0x47, "attributes-charset", "utf-8"))
    attrs.extend(_ipp_attr(0x48, "attributes-natural-language", "en"))
    attrs.extend(_ipp_attr(0x45, "printer-uri", ipp_uri))
    attrs.extend(_ipp_attr(0x42, "requesting-user-name", "lan-noc"))
    attrs.extend(_ipp_attr(0x42, "job-name", job_name))
    attrs.extend(_ipp_attr(0x49, "document-format", mime_type))
    attrs.append(0x03)  # end-of-attributes-tag

    req = urllib.request.Request(
        url,
        data=bytes(header + attrs) + doc_bytes,
        headers={"Content-Type": "application/ipp", "User-Agent": "LAN-NOC-Print/5.2"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        resp_body = resp.read()
        status_code = struct.unpack(">H", resp_body[2:4])[0] if len(resp_body) >= 4 else 0
        if resp.status < 300 and status_code < 0x0400:
            return f"IPP printed to {url} ({mime_type}, IPP status 0x{status_code:04x})"
        raise RuntimeError(f"IPP HTTP {resp.status} / status 0x{status_code:04x}")


def _send_raw_9100(target: str, doc_bytes: bytes) -> str:
    raw = target.strip()
    if ":" in raw and not raw.startswith("["):
        host, port_s = raw.rsplit(":", 1)
        port = int(port_s)
    else:
        host, port = raw, 9100
    with socket.create_connection((host, port), timeout=10) as sock:
        sock.sendall(doc_bytes)
    return f"RAW TCP sent {len(doc_bytes)} bytes to {host}:{port}"


_PRINT_FILE = "lannoc_wifi_"
_PRINT_FILE_SEC = 300


def _remove_printed(now: float) -> None:
    """The password must not stay in the temp folder. Also takes what older versions and a restart left there."""
    for path in Path(tempfile.gettempdir()).glob(_PRINT_FILE + "*"):
        try:
            if path.suffix in (".pdf", ".ps", ".png") and now - path.stat().st_mtime > _PRINT_FILE_SEC:
                path.unlink()
        except OSError:
            pass  # still open: the next round tries again


def print_guest_wifi_poster(data_dir: Path, saved: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Print the current Guest Wi-Fi poster via configured IPP/CUPS, RAW :9100, lp, or Windows printer."""
    cfg = get_guest_wifi_config(data_dir)["config"]
    mode = str(cfg.get("printMode") or "ipp").strip().lower()
    target = str(cfg.get("printTarget") or "").strip()
    fmt = str(cfg.get("printFormat") or "pdf").strip().lower()
    lang = str(cfg.get("posterLang") or "en").strip().lower()

    if not target and mode not in ("cups_lp", "windows"):
        return _said(False, "guestNoPrinter", "Enter the address or the name of the printer first.")

    if fmt == "ps":
        doc_bytes = build_guest_wifi_poster_ps(data_dir, saved=saved, lang=lang)
        mime, ext = "application/postscript", ".ps"
    elif fmt == "png":
        doc_bytes = build_guest_wifi_qr_png(data_dir, saved=saved, theme="light", qr_only=False)
        mime, ext = "image/png", ".png"
    else:
        doc_bytes = build_guest_wifi_poster_pdf(data_dir, saved=saved, lang=lang)
        mime, ext = "application/pdf", ".pdf"

    try:
        if mode == "ipp":
            _send_ipp_print_job(target, doc_bytes, mime)
        elif mode == "raw9100":
            # RAW :9100 laser/MFP printers handle PostScript or PDF directly
            _send_raw_9100(target, doc_bytes)
        elif mode == "cups_lp":
            lp_bin = shutil.which("lp") or shutil.which("lpr")
            if not lp_bin:
                return _said(False, "errNoProgram", "The program {program} is not installed on the server that runs Z9 Control Center.", program="lp")
            with tempfile.NamedTemporaryFile(prefix="lannoc_wifi_", suffix=ext, delete=False) as tf:
                tf.write(doc_bytes)
                tmp_path = tf.name
            try:
                cmd = [lp_bin]
                if target:
                    cmd += ["-d", target] if lp_bin.endswith("lp") else ["-P", target]
                cmd.append(tmp_path)
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
                if proc.returncode != 0:
                    raise RuntimeError((proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()[:180])
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
        elif mode == "windows":
            if platform.system().lower() != "windows":
                return _said(False, "guestPrintWinOnly", "This way of printing works only when Z9 runs on Windows.")
            # The program that prints opens the file a moment later: the schedule deletes it after _PRINT_FILE_SEC
            with tempfile.NamedTemporaryFile(prefix=_PRINT_FILE, suffix=ext, delete=False) as tf:
                tf.write(doc_bytes)
                tmp_path = tf.name
            safe_path = str(tmp_path).replace("'", "''")
            safe_target = str(target).replace("'", "''") if target else ""
            ps_cmd = (
                f"Start-Process -FilePath '{safe_path}' -Verb PrintTo -ArgumentList '{safe_target}' -WindowStyle Hidden"
                if safe_target
                else f"Start-Process -FilePath '{safe_path}' -Verb Print -WindowStyle Hidden"
            )
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True, text=True, timeout=20,
            )
            if proc.returncode != 0:
                raise RuntimeError((proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()[:180])
        else:
            raise ValueError(mode)
        if not target:
            return _said(True, "guestPrintedDefault", "Sent to the default printer.")
        return _said(True, "guestPrinted", "Sent to the printer {printer}.", printer=target)
    except Exception as exc:
        return _not_delivered(exc, "guestPrintFailed", "The printer did not take the page: {detail}")


# ══════════════════════════════════════════════════════════════════════════════
# 6. Digital Signage Push Engine (FTP / FTPS / SFTP)
# ══════════════════════════════════════════════════════════════════════════════

def push_guest_wifi_ftp(data_dir: Path, saved: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Push generated Guest Wi-Fi QR poster (PNG and/or SVG) to FTP, FTPS, or SFTP server."""
    cfg = get_guest_wifi_config(data_dir)["config"]
    proto = str(cfg.get("ftpProtocol") or "ftp").strip().lower()
    host = str(cfg.get("ftpHost") or "").strip()
    port = int(cfg.get("ftpPort") or (22 if proto == "sftp" else 21))
    user = str(cfg.get("ftpUser") or "anonymous").strip()
    password = str(cfg.get("ftpPass") or "")
    remote_dir = str(cfg.get("ftpRemoteDir") or "/").strip()
    base_name = re.sub(r"[^A-Za-z0-9._-]", "_", str(cfg.get("ftpFilename") or "guest-wifi").strip()) or "guest-wifi"
    base_name = re.sub(r"\.(png|svg)$", "", base_name, flags=re.I)
    fmt = str(cfg.get("ftpFormat") or "png").strip().lower()
    lang = str(cfg.get("posterLang") or "en").strip().lower()
    theme = str(cfg.get("infoscreenTheme") or "dark").strip().lower()

    if not host:
        return _said(False, "guestNoServer", "Enter the address of the signage server first.")

    files: List[Tuple[str, bytes]] = []
    if fmt in ("png", "both"):
        files.append((f"{base_name}.png", build_guest_wifi_qr_png(data_dir, saved=saved, theme=theme, qr_only=False)))
    if fmt in ("svg", "both"):
        files.append((f"{base_name}.svg", build_guest_wifi_qr_svg(data_dir, saved=saved, lang=lang, theme=theme, qr_only=False)))
    if not files:
        files.append((f"{base_name}.png", build_guest_wifi_qr_png(data_dir, saved=saved, theme=theme, qr_only=False)))

    try:
        if proto in ("ftp", "ftps"):
            ftp_cls = ftplib.FTP_TLS if proto == "ftps" else ftplib.FTP
            with ftp_cls() as ftp:
                ftp.connect(host, port, timeout=12)
                ftp.login(user, password)
                if proto == "ftps" and hasattr(ftp, "prot_p"):
                    ftp.prot_p()
                ftp.set_pasv(True)
                if remote_dir and remote_dir != "/":
                    ftp.cwd(remote_dir)
                for fname, payload in files:
                    ftp.storbinary(f"STOR {fname}", io.BytesIO(payload))
        elif proto == "sftp":
            upload(host, port, str(cfg.get("ftpUser") or "").strip(), password, remote_dir, files)
        else:
            raise ValueError(proto)
        return _said(True, "guestUploaded", "{files} sent to {host}.", files=", ".join(name for name, _ in files), host=host)
    except ftplib.error_perm as exc:
        if str(exc).startswith("530"):
            return _said(False, "vndErrLogin", "The device refused the sign-in. Check the user name and the password.")
        return _not_delivered(exc, "uploadFailed", "The file did not get to {host}: {detail}", host=host)
    except Exception as exc:
        return _not_delivered(exc, "uploadFailed", "The file did not get to {host}: {detail}", host=host)


# ══════════════════════════════════════════════════════════════════════════════
# 7. Lightweight Background Cron / Daily Morning Scheduler
# ══════════════════════════════════════════════════════════════════════════════

def _schedule_matches(text: str, minute: datetime.datetime) -> bool:
    """A time such as 06:00 for every day, or a cron schedule as in Flows."""
    clock = _clock(text)
    return clock == (minute.hour, minute.minute) if clock else lannoc_flow_scheduler._cron_matches_now(text, minute)


def _rotation_slot(cfg: Dict[str, Any], now: datetime.datetime) -> datetime.datetime | None:
    """The latest time before now that Daily or Weekly has for the change. None for the other choices."""
    clock, weekly = _clock(cfg.get("rotationAt")), cfg.get("rotation") == "weekly"
    if not clock or not (weekly or cfg.get("rotation") == "daily"):
        return None
    slot = now.replace(hour=clock[0], minute=clock[1], second=0, microsecond=0)
    slot -= datetime.timedelta(days=(now.isoweekday() - int(cfg.get("rotationDay") or 1)) % 7 if weekly else 0)
    return slot if slot <= now else slot - datetime.timedelta(days=7 if weekly else 1)


def run_due(data_dir: Path, read_settings_fn: Callable[[], Dict[str, Any]], before: datetime.datetime, now: datetime.datetime) -> None:
    """Does what became due after before and up to now. A daily or weekly change that was missed while the server was off is made up for."""
    cfg = get_guest_wifi_config(data_dir)["config"]
    minute = before.replace(second=0, microsecond=0)
    passed = min(180, int((now - minute).total_seconds() // 60))
    scheduled = bool(cfg.get("autoScheduleEnabled")) and any(
        _schedule_matches(str(cfg.get("autoScheduleCron") or ""), now.replace(second=0, microsecond=0) - datetime.timedelta(minutes=i)) for i in range(passed))
    slot = _rotation_slot(cfg, now)
    done = max(filter(None, (_local(cfg.get("rotationSince")), _local(cfg.get("lastRotated")))), default=now)
    if (slot and slot > done) or (scheduled and cfg.get("rotation") == "schedule"):
        _change(data_dir, rotationSince=_now_iso())  # a router that refuses is not asked again before the next time
        rotate_guest_wifi(data_dir, {}, saved=read_settings_fn() or {})
    elif scheduled:
        _deliver(data_dir, cfg, read_settings_fn() or {})


_scheduler_started = False


def start_guest_wifi_scheduler(data_dir: Path, read_settings_fn: Callable[[], Dict[str, Any]]) -> None:
    """Start the background daemon thread that runs scheduled Guest Wi-Fi rotation/print/FTP."""
    global _scheduler_started
    if _scheduler_started:
        return
    _scheduler_started = True

    def _loop() -> None:
        before = datetime.datetime.now()
        while True:
            time.sleep(25)
            now = datetime.datetime.now()
            try:
                _remove_printed(time.time())
                run_due(data_dir, read_settings_fn, before, now)
            except Exception:
                pass  # why the router refused is on the card (lastFailure)
            before = now

    threading.Thread(target=_loop, name="lannoc-guest-wifi-sched", daemon=True).start()


# ---------------------------------------------------------------------------
# HTTP routes (served through modules/core/lannoc_router.py). Always on: no module switch covers
# guest Wi-Fi yet. Admin PIN gates for the POST routes stay in serve_map.py. The public QR and
# screen pages (/guest-wifi/...) are served by serve_map.py before the login gate.
# ---------------------------------------------------------------------------
def route_config(req: Any) -> None:
    req.send(200, shown_guest_wifi(get_guest_wifi_config(req.data_dir), req.is_admin()))


def route_poster_html(req: Any) -> None:
    lang = req.query("lang").strip()[:8]
    req.send_bytes(200, "text/html; charset=utf-8", build_guest_wifi_poster_html(req.data_dir, lang=lang, saved=req.settings()).encode("utf-8"))


def route_poster_pdf(req: Any) -> None:
    lang = req.query("lang").strip()[:8]
    pdf = build_guest_wifi_poster_pdf(req.data_dir, saved=req.settings(), lang=lang)
    req.send_bytes(200, "application/pdf", pdf, {"Content-Disposition": 'inline; filename="guest-wifi-poster.pdf"'})


def route_save(req: Any) -> None:
    req.send(200, shown_guest_wifi(save_guest_wifi_config(req.data_dir, req.body(allow_empty=True)), req.is_admin()))


def route_rotate(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, shown_guest_wifi(rotate_guest_wifi(req.data_dir, body, saved=req.settings()), req.is_admin()))


def route_print(req: Any) -> None:
    res = print_guest_wifi_poster(req.data_dir, saved=req.settings())
    record_guest_wifi_delivery(req.data_dir, "print", res)
    req.send_result(res)


def route_ftp_push(req: Any) -> None:
    res = push_guest_wifi_ftp(req.data_dir, saved=req.settings())
    record_guest_wifi_delivery(req.data_dir, "ftp", res)
    req.send_result(res)


ROUTES = [
    ("GET", "/api/v47/guest-wifi", route_config, None),
    ("GET", "/api/v47/guest-wifi/poster", route_poster_html, None),
    ("GET", "/api/v47/guest-wifi/poster.pdf", route_poster_pdf, None),
    ("POST", "/api/v47/guest-wifi", route_save, None),
    ("POST", "/api/v47/guest-wifi/rotate", route_rotate, None),
    ("POST", "/api/v47/guest-wifi/print", route_print, None),
    ("POST", "/api/v47/guest-wifi/ftp-push", route_ftp_push, None),
]
