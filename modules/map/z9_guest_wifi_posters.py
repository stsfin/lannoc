"""The posters and pictures of the guest Wi-Fi: web page, SVG, PNG, PDF, PostScript and the page for a screen in the lobby, in all languages."""
from __future__ import annotations

import base64
import html as html_lib
import struct
import urllib.parse
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from z9_guest_wifi_settings import _day, get_guest_wifi_config
from z9_page_text import html_lang
from z9_qr_code import encode_qr_matrix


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
    "ro": ("Wi-Fi pentru oaspeți", "Scanați cu camera telefonului sau introduceți parola:", "Actualizat", "Tipărește afișul"),
    "hr": ("Wi-Fi za goste", "Skenirajte kamerom telefona ili unesite lozinku:", "Ažurirano", "Ispiši plakat"),
    "tr": ("Misafir Wi-Fi", "Telefon kamerasıyla tarayın veya parolayı girin:", "Güncellendi", "Posteri yazdır"),
    "pt-br": ("Wi-Fi para visitantes", "Escaneie com a câmera do celular ou digite a senha:", "Atualizado", "Imprimir cartaz"),
    "id": ("Wi-Fi Tamu", "Pindai dengan kamera ponsel atau masukkan kata sandi:", "Diperbarui", "Cetak poster"),
    "fil": ("Wi-Fi para sa Bisita", "I-scan gamit ang camera ng telepono o ilagay ang password:", "Na-update", "I-print ang poster"),
    "zh-cn": ("访客 Wi-Fi", "用手机相机扫描或输入密码:", "更新于", "打印海报"),
    "zh-tw": ("訪客 Wi-Fi", "用手機相機掃描或輸入密碼:", "更新於", "列印海報"),
    "ar": ("Wi-Fi للضيوف", "امسح الرمز بكاميرا الهاتف أو أدخل كلمة المرور:", "آخر تحديث", "طباعة الملصق"),
    "ur": ("مہمان Wi-Fi", "فون کے کیمرے سے اسکین کریں یا پاس ورڈ درج کریں:", "تازہ کاری", "پوسٹر پرنٹ کریں"),
}


def _poster_texts(use_lang: str, latin_only: bool = False) -> tuple[str, str, str, str]:
    """latin_only: the PDF and PostScript sheets use the fonts of the printer, which cannot write Greek or Japanese. English is better than question marks."""
    texts = _POSTER_I18N.get(use_lang, _POSTER_I18N["en"])
    if latin_only:
        try:
            "".join(texts[:3]).encode("latin-1")
        except UnicodeEncodeError:
            return _POSTER_I18N["en"]
    return texts


def build_guest_wifi_poster_html(data_dir: Path, lang: str = "", saved: Dict[str, Any] | None = None) -> str:
    cfg = get_guest_wifi_config(data_dir)["config"]
    use_lang = (lang or cfg.get("posterLang") or "en").strip().lower()
    hdr, scan_txt, upd_txt, print_btn = _poster_texts(use_lang)
    ssid = html_lib.escape(cfg.get("ssid") or "Guest-WiFi")
    pw = html_lib.escape(cfg.get("password") or "")
    qr_text = urllib.parse.quote(cfg.get("qrPayload") or "")
    rot = _day(cfg.get("lastRotated"))
    return f"""<!doctype html>
<html {html_lang(use_lang)}><head><meta charset="utf-8"><title>{html_lib.escape(hdr)} — {ssid}</title>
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
        from z9_branding import get_branding_config, read_branding_logo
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
    hdr, scan_txt, upd_txt, _ = _poster_texts(use_lang)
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

    cfg = get_guest_wifi_config(data_dir)["config"]
    use_lang = (lang or cfg.get("posterLang") or "en").strip().lower()
    hdr, scan_txt, upd_txt, _ = _poster_texts(use_lang, latin_only=True)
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

    cfg = get_guest_wifi_config(data_dir)["config"]
    use_lang = (lang or cfg.get("posterLang") or "en").strip().lower()
    hdr, scan_txt, upd_txt, _ = _poster_texts(use_lang, latin_only=True)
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

    cfg = get_guest_wifi_config(data_dir)["config"]
    use_lang = (lang or cfg.get("posterLang") or "en").strip().lower()
    hdr, scan_txt, upd_txt, _ = _poster_texts(use_lang)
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
<html {html_lang(use_lang)}>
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
