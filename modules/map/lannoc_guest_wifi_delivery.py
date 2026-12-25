"""Printing the guest Wi-Fi poster, and sending its pictures to a signage server. How each went is kept for the card."""
from __future__ import annotations

import ftplib
import io
import os
import platform
import re
import shutil
import socket
import struct
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from lannoc_common import KeyedError, write_json as _write_json
from lannoc_guest_wifi_posters import build_guest_wifi_poster_pdf, build_guest_wifi_poster_ps, build_guest_wifi_qr_png, build_guest_wifi_qr_svg
from lannoc_guest_wifi_settings import _config_lock, _guest_wifi_file, _now_iso, get_guest_wifi_config
from ssh_password import upload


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
