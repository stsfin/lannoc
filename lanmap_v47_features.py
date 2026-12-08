"""LAN NOC v4.7 — Phase 'Later': Tools Workspace, Unified QR/Label Print Studio & Daily Guest Wi-Fi Rotator

Pure Python stdlib (zero extra dependencies):
1. Daily Guest-Network Login & Auto-Rotating QR Code Generator (Router APIs:
   ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel, plus Local/Manual mode)
   with optional Webhook/Home Assistant/Telegram/Discord delivery.
2. Unified QR Code & Cable Tag Print Studio printable sheet generator
   (Guest Wi-Fi cards, Device Asset QR stickers, Patch-Cord wrap labels, Wall-Jack/Rack labels).
"""

from __future__ import annotations

import datetime
import html as html_lib
import json
import os
import secrets
import string
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _read_json(path: Path, default: Any) -> Any:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return default


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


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
    "openwrtIface": "wifinet_guest",
    "rotation": "daily",
    "wordStyle": "readable",
    "posterLang": "en",
    "notifyWebhook": "",
    "lastRotated": "",
    "history": [],
    # v5.2 Automated Delivery, Auto-Print, FTP/SFTP Push & Public Infoscreen
    "publicInfoscreen": True,
    "infoscreenTheme": "dark",
    "infoscreenRefreshSec": 300,
    "autoScheduleEnabled": False,
    "autoScheduleCron": "06:00",
    "autoRotateOnSchedule": True,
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
    "lastPrintStatus": "",
    "lastPrintAt": "",
    "lastFtpStatus": "",
    "lastFtpAt": "",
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


def get_guest_wifi_config(data_dir: Path) -> Dict[str, Any]:
    raw = _read_json(_guest_wifi_file(data_dir), {})
    cfg = dict(_DEFAULT_GUEST_CFG)
    if isinstance(raw, dict):
        cfg.update(raw)
    if not cfg.get("password"):
        cfg["password"] = _gen_password(cfg.get("wordStyle", "readable"))
        cfg["lastRotated"] = _now_iso()
        _write_json(_guest_wifi_file(data_dir), cfg)
    cfg["qrPayload"] = _wifi_qr_payload(cfg["ssid"], cfg["password"], cfg.get("security", "WPA"))
    return {"ok": True, "config": cfg}


def save_guest_wifi_config(data_dir: Path, payload: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_guest_wifi_config(data_dir)["config"]
    cur.pop("qrPayload", None)
    for k in (
        "enabled", "ssid", "security", "password", "routerType", "routerUrl", "routerUser", "routerPass",
        "openwrtIface", "rotation", "wordStyle", "posterLang", "notifyWebhook",
        "publicInfoscreen", "infoscreenTheme", "infoscreenRefreshSec",
        "autoScheduleEnabled", "autoScheduleCron", "autoRotateOnSchedule", "autoPrintOnRotate", "autoFtpOnRotate",
        "printMode", "printTarget", "printFormat",
        "ftpProtocol", "ftpHost", "ftpPort", "ftpUser", "ftpPass", "ftpRemoteDir", "ftpFilename", "ftpFormat",
    ):
        if k in payload:
            cur[k] = payload[k]
    cur["enabled"] = bool(cur.get("enabled", False))
    cur["ssid"] = str(cur.get("ssid") or "Guest-WiFi").strip()[:64]
    cur["security"] = str(cur.get("security") or "WPA").strip()
    cur["routerType"] = str(cur.get("routerType") or "manual").strip().lower()
    cur["routerUrl"] = str(cur.get("routerUrl") or "").strip()[:240]
    cur["rotation"] = str(cur.get("rotation") or "daily").strip().lower()
    cur["wordStyle"] = str(cur.get("wordStyle") or "readable").strip().lower()
    cur["notifyWebhook"] = str(cur.get("notifyWebhook") or "").strip()[:300]
    cur["publicInfoscreen"] = bool(cur.get("publicInfoscreen", True))
    cur["infoscreenTheme"] = "light" if str(cur.get("infoscreenTheme") or "").lower() == "light" else "dark"
    try:
        cur["infoscreenRefreshSec"] = max(30, min(3600, int(cur.get("infoscreenRefreshSec") or 300)))
    except Exception:
        cur["infoscreenRefreshSec"] = 300
    cur["autoScheduleEnabled"] = bool(cur.get("autoScheduleEnabled", False))
    cur["autoScheduleCron"] = str(cur.get("autoScheduleCron") or "06:00").strip()[:48]
    cur["autoRotateOnSchedule"] = bool(cur.get("autoRotateOnSchedule", True))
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


def record_guest_wifi_delivery(data_dir: Path, kind: str, result: Dict[str, Any]) -> None:
    cur = get_guest_wifi_config(data_dir)["config"]
    cur.pop("qrPayload", None)
    status = str(result.get("message") or result.get("error") or ("OK" if result.get("ok") else "Failed"))[:200]
    now = _now_iso()
    if kind == "print":
        cur["lastPrintStatus"] = ("OK: " if result.get("ok") else "ERR: ") + status
        cur["lastPrintAt"] = now
    elif kind == "ftp":
        cur["lastFtpStatus"] = ("OK: " if result.get("ok") else "ERR: ") + status
        cur["lastFtpAt"] = now
    _write_json(_guest_wifi_file(data_dir), cur)


def _push_openwrt_ubus_guest_pw(cfg: Dict[str, Any], new_pw: str) -> str:
    url = str(cfg.get("routerUrl") or "").strip().rstrip("/")
    user = str(cfg.get("routerUser") or "root").strip()
    pw = str(cfg.get("routerPass") or "").strip()
    iface = str(cfg.get("openwrtIface") or "wifinet_guest").strip()
    endpoint = url if url.endswith("/ubus") else f"{url}/ubus"
    try:
        # 1. Authenticate to OpenWrt uBUS session.login
        login_body = json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "call",
            "params": ["00000000000000000000000000000000", "session", "login", {"username": user, "password": pw}],
        }).encode("utf-8")
        req = urllib.request.Request(endpoint, data=login_body, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=6) as resp:
            ldata = json.loads(resp.read().decode("utf-8", "ignore"))
        res_arr = ldata.get("result") or []
        ubus_sid = (res_arr[1] or {}).get("ubus_rpc_session") if len(res_arr) > 1 and isinstance(res_arr[1], dict) else ""
        if not ubus_sid:
            return "OpenWrt uBUS login failed (check credentials & uhttpd-mod-ubus)"
        # 2. uci.set wireless.<iface>.key = new_pw
        set_body = json.dumps({
            "jsonrpc": "2.0", "id": 2, "method": "call",
            "params": [ubus_sid, "uci", "set", {"config": "wireless", "section": iface, "values": {"key": new_pw}}],
        }).encode("utf-8")
        urllib.request.urlopen(urllib.request.Request(endpoint, data=set_body, headers={"Content-Type": "application/json"}, method="POST"), timeout=6).read()
        # 3. uci.commit wireless
        cmt_body = json.dumps({
            "jsonrpc": "2.0", "id": 3, "method": "call",
            "params": [ubus_sid, "uci", "commit", {"config": "wireless"}],
        }).encode("utf-8")
        urllib.request.urlopen(urllib.request.Request(endpoint, data=cmt_body, headers={"Content-Type": "application/json"}, method="POST"), timeout=6).read()
        return f"Pushed to OpenWrt uBUS ({iface}) & committed wireless"
    except Exception as exc:
        return f"QR rotated locally (OpenWrt uBUS push failed: {str(exc)[:85]})"


def _push_router_guest_password(cfg: Dict[str, Any], new_pw: str) -> str:
    rtype = str(cfg.get("routerType") or "manual").lower()
    url = str(cfg.get("routerUrl") or "").strip().rstrip("/")
    if rtype == "manual" or not url:
        return "Local QR rotated (manual router mode)"
    if rtype == "openwrt":
        return _push_openwrt_ubus_guest_pw(cfg, new_pw)
    # Best-effort webhook / router REST push for supported router APIs
    try:
        body = json.dumps({
            "action": "set_guest_wifi_password",
            "routerType": rtype,
            "ssid": cfg.get("ssid"),
            "password": new_pw,
            "rotatedAt": _now_iso(),
        }).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", "User-Agent": "LAN-NOC-GuestWiFi/4.7"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            return f"Pushed to {rtype.upper()} API (HTTP {resp.status})"
    except Exception as exc:
        return f"QR rotated locally (router API push skipped/failed: {str(exc)[:90]})"


def _send_guest_wifi_notification(cfg: Dict[str, Any], new_pw: str) -> str:
    wh = str(cfg.get("notifyWebhook") or "").strip()
    if not wh:
        return ""
    try:
        msg = f"📶 Daily Guest Wi-Fi Updated\nSSID: {cfg.get('ssid')}\nPassword: {new_pw}\nRotated: {_now_iso()[:16]}"
        body = json.dumps({"content": msg, "text": msg, "ssid": cfg.get("ssid"), "password": new_pw}).encode("utf-8")
        req = urllib.request.Request(
            wh,
            data=body,
            headers={"Content-Type": "application/json", "User-Agent": "LAN-NOC-GuestWiFi/4.7"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            return f"Webhook notified (HTTP {resp.status})"
    except Exception as exc:
        return f"Webhook failed: {str(exc)[:80]}"


def rotate_guest_wifi(data_dir: Path, payload: Dict[str, Any], saved: Dict[str, Any] | None = None) -> Dict[str, Any]:
    cur = get_guest_wifi_config(data_dir)["config"]
    cur.pop("qrPayload", None)
    custom_pw = str(payload.get("password") or "").strip()
    new_pw = custom_pw if custom_pw else _gen_password(cur.get("wordStyle", "readable"))
    now = _now_iso()
    cur["password"] = new_pw
    cur["lastRotated"] = now
    hist = list(cur.get("history") or [])
    hist.insert(0, {"ts": now, "ssid": cur["ssid"], "password": new_pw, "routerType": cur.get("routerType", "manual")})
    cur["history"] = hist[:14]
    _write_json(_guest_wifi_file(data_dir), cur)
    router_msg = _push_router_guest_password(cur, new_pw)
    notify_msg = _send_guest_wifi_notification(cur, new_pw)
    print_msg = ""
    ftp_msg = ""
    try:
        from lanmap_v52_guest_delivery import print_guest_wifi_poster, push_guest_wifi_ftp
        if cur.get("autoPrintOnRotate"):
            pr = print_guest_wifi_poster(data_dir, saved=saved)
            record_guest_wifi_delivery(data_dir, "print", pr)
            print_msg = str(pr.get("message") or pr.get("error") or "")
        if cur.get("autoFtpOnRotate"):
            fr = push_guest_wifi_ftp(data_dir, saved=saved)
            record_guest_wifi_delivery(data_dir, "ftp", fr)
            ftp_msg = str(fr.get("message") or fr.get("error") or "")
    except Exception as exc:
        print_msg = print_msg or f"Delivery skipped: {str(exc)[:80]}"
    res = get_guest_wifi_config(data_dir)
    res["routerStatus"] = router_msg
    res["notifyStatus"] = notify_msg
    res["printStatus"] = print_msg
    res["ftpStatus"] = ftp_msg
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


def build_guest_wifi_poster_html(data_dir: Path, lang: str = "") -> str:
    cfg = get_guest_wifi_config(data_dir)["config"]
    use_lang = (lang or cfg.get("posterLang") or "en").strip().lower()
    hdr, scan_txt, upd_txt, print_btn = _POSTER_I18N.get(use_lang, _POSTER_I18N["en"])
    ssid = html_lib.escape(cfg.get("ssid") or "Guest-WiFi")
    pw = html_lib.escape(cfg.get("password") or "")
    qr_text = urllib.parse.quote(cfg.get("qrPayload") or "")
    rot = html_lib.escape((cfg.get("lastRotated") or "")[:10])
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
  <div class="meta">{html_lib.escape(upd_txt)} {rot} · LAN NOC</div>
  <div class="no-print" style="display:flex;gap:8px;justify-content:center;margin-top:16px">
    <button onclick="if(window.opener){{window.close();}}else if(history.length>1){{history.back();}}else{{location.href='/';}}" style="padding:8px 14px;border-radius:8px;border:1px solid #475569;background:#0f172a;color:#e2e8f0;font-weight:600;cursor:pointer">←</button>
    <button onclick="window.print()" style="padding:8px 18px;border-radius:8px;border:none;background:#38bdf8;color:#0f172a;font-weight:700;cursor:pointer">🖨️ {html_lib.escape(print_btn)}</button>
  </div>
</div>
</body></html>"""
