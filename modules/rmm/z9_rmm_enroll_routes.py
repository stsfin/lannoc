"""Z9 Control Center: RMM enrollment and installer API routes (/api/v56/rmm-agent/*).

Enrollment tokens, agent registration, the agent installers (Linux, Linux Python, macOS, Windows), the Python agent
itself, and the Tech Companion installers (Windows, macOS / Linux). The functions behind them live in
z9_rmm_enrollment.py and z9_rmm_installers.py.

Registration and the installers need no sign-in: an agent registers with its enrollment token, and the installers carry
the token the technician pasted. Creating an enrollment token needs a signed-in caller (serve_map checks that before the
router).
"""
from __future__ import annotations

import os
import re
import secrets
import ssl
import threading
import time
from pathlib import Path
from typing import Any

import z9_rmm_agent as _rmm
from z9_api_tokens import is_full_admin
import z9_rmm_installers
from z9_common import read_json as _read_json, write_json as _write_json
from z9_standby_servers import SERVER_URL_RE, failover_urls

_COMPANION_LOCK = threading.Lock()
_COMPANION_INSTALL_TOKENS: dict[str, float] = {}  # token -> expires_ts


def _get_companion_secret(data_dir: Path) -> str:
    """Return (or generate) this Z9 server's persistent Tech Companion shared secret."""
    p = data_dir / "tech_companion_secret.json"
    with _COMPANION_LOCK:
        raw = _read_json(p, {})
        sec = str((raw if isinstance(raw, dict) else {}).get("secret") or "").strip()
        if len(sec) >= 32:
            return sec
        sec = "z9c_" + secrets.token_hex(32)
        _write_json(p, {"secret": sec})
        try:
            os.chmod(p, 0o600)
        except OSError:
            pass
        return sec


def _issue_companion_install_token() -> str:
    now = time.time()
    tok = secrets.token_urlsafe(24)
    with _COMPANION_LOCK:
        for k in [k for k, exp in _COMPANION_INSTALL_TOKENS.items() if exp < now]:
            _COMPANION_INSTALL_TOKENS.pop(k, None)
        _COMPANION_INSTALL_TOKENS[tok] = now + 600.0
    return tok


def _consume_companion_install_token(tok: str) -> bool:
    t = str(tok or "").strip()
    if not t:
        return False
    now = time.time()
    with _COMPANION_LOCK:
        exp = _COMPANION_INSTALL_TOKENS.pop(t, 0.0)
    return exp >= now


_COMPANION_LINK_USED = "This install link was used already or is older than 10 minutes. Open the Tech Companion window in Z9 again and copy a new command."


def _companion_install_secret(req: Any) -> str | None:
    """The secret for the installer. "" for an address without a link code, None for a code that is used or too old: installing
    without the secret then would open the companion to every program on that computer, without a word."""
    tok = str(req.query("t") or "").strip()
    if not tok:
        return ""
    return _get_companion_secret(req.data_dir) if _consume_companion_install_token(tok) else None


def _route_companion_secret(req: Any) -> None:
    tok = getattr(req.http, "_api_token", None)
    if isinstance(tok, dict) and not is_full_admin(tok):  # it opens the technicians' own computers: for the page, not for a script
        req.send(403, {"ok": False, "error_key": "tokErrScope", "error": "API token does not have permission for this area."})
        return
    if not req.is_admin():
        ok, err = _rmm.check_rmm_permission(req.data_dir, req.group(), "rmm_view")
        if not ok:
            req.send(403, _rmm.rmm_permission_error(err))
            return
    req.send(200, {
        "ok": True,
        "secret": _get_companion_secret(req.data_dir),
        "install_token": _issue_companion_install_token(),
    })


def _is_https(req: Any) -> bool:
    return isinstance(req.http.connection, ssl.SSLSocket)


def _companion_origin(req: Any) -> str:
    """This Control Center's browser origin (scheme://host[:port]) for the Tech Companion's --allow-origin.

    Built from the request, so it is the address the technician's browser uses. Returns "" when the host
    is not a plain host name / IP (it is pasted into a PowerShell / bash command line).
    """
    host = str(req.headers.get("X-Forwarded-Host") or req.headers.get("Host") or "").split(",")[0].strip()
    if not re.fullmatch(r"(?:[A-Za-z0-9](?:[A-Za-z0-9.-]{0,252})|\[[0-9A-Fa-f:.]{2,45}\])(?::[0-9]{1,5})?", host):
        return ""
    is_https = _is_https(req) or str(req.headers.get("X-Forwarded-Proto") or "").lower() == "https"
    return f"{'https' if is_https else 'http'}://{host.lower()}"


def _flag(req: Any, name: str, default: str = "") -> bool:
    return str(req.query(name, default)).strip() in ("1", "true", "yes")


def _route_enroll_token(req: Any) -> None:
    body = req.body(allow_empty=True) or {}
    res = _rmm.create_enrollment_token(
        req.data_dir,
        label=str(body.get("label") or ""),
        site=str(body.get("site") or ""),
        allow_remote_exec=bool(body.get("allow_remote_exec", False)),
        ttl_sec=int(body.get("ttl_sec") or 900),
        customer_id=str(body.get("customer_id") or ""),
        device_role=str(body.get("device_role") or "workstation"),
        allow_unattended_rd=bool(body.get("allow_unattended_rd", False)),
        multi_use=bool(body.get("multi_use", False)),
        max_uses=int(body.get("max_uses") or 0),
        group_id=str(body.get("group_id") or ""),
        unlimited=bool(body.get("unlimited", False)),
    )
    if isinstance(res, dict) and res.get("ok", True):
        # Self-signed HTTPS: the browser builds install commands that trust exactly this key.
        res["tls_pin"] = req.service("tls_manager").pin_info()
    req.send(200, res)


def _route_register(req: Any) -> None:
    body = req.body() or {}
    src_ip = str((req.http.client_address or ("", 0))[0])
    res = _rmm.register_rmm_agent(req.data_dir, body, source_ip=src_ip)
    req.send(200 if res.get("ok") else 401, res)


def _route_installer(req: Any) -> None:
    path = req.path
    tok = str(req.query("token")).strip()
    srv_url = str(req.query("server")).strip()
    if not srv_url:
        host_hdr = str(req.headers.get("Host") or f"127.0.0.1:{req.service('port')}").strip()
        srv_url = f"{'https' if _is_https(req) else 'http'}://{host_hdr}"
    pin = str(req.query("pin")).strip()
    if not pin and srv_url.lower().startswith("https://"):
        # Self-signed LAN certificate: enrol the agent with its public-key pin so it can connect.
        pin = req.service("tls_manager").pin_info().get("spki_sha256", "")
    # These land in a script that runs as administrator, and this address is open before sign-in.
    if not (SERVER_URL_RE.fullmatch(srv_url)
            and re.fullmatch(r"[A-Za-z0-9_.-]{0,200}", tok) and re.fullmatch(r"[A-Za-z0-9+/=:_-]{0,200}", pin)):
        req.send(400, {"ok": False, "error": "The server address, token or certificate PIN in this link is not valid."})
        return
    allow_exec = _flag(req, "exec", "0")
    want_vdd = _flag(req, "vdisplay", "0")
    ha_urls = [u for u in failover_urls(req.data_dir) if u != srv_url.rstrip("/")]
    if path.endswith("install-py.sh"):
        txt = _rmm.generate_linux_python_installer_sh(srv_url, tok, cert_sha256=pin, allow_remote_exec=allow_exec)
        ctype = "text/x-shellscript; charset=utf-8"
    elif path.endswith("install-mac.sh"):
        txt = _rmm.generate_macos_installer_sh(srv_url, tok, cert_sha256=pin, allow_remote_exec=allow_exec, failover_urls=ha_urls)
        ctype = "text/x-shellscript; charset=utf-8"
    elif path.endswith(".sh"):
        txt = _rmm.generate_linux_installer_sh(srv_url, tok, cert_sha256=pin, allow_remote_exec=allow_exec, failover_urls=ha_urls)
        ctype = "text/x-shellscript; charset=utf-8"
    else:
        # This script is open before sign-in: the hash of the uninstall PIN goes only to somebody with a valid token.
        pol = _rmm.get_update_policy(req.data_dir)["policy"] if _rmm.enrollment_token_valid(req.data_dir, tok) else {}
        txt = _rmm.generate_windows_installer_ps1(
            srv_url,
            tok,
            cert_sha256=pin,
            allow_remote_exec=allow_exec,
            uninstall_pin_hash=str(pol.get("win_uninstall_pin_hash") or ""),
            virtual_display=want_vdd,
            failover_urls=ha_urls,
        )
        ctype = "text/plain; charset=utf-8"
    if str(req.query("download")).strip().lower() in ("1", "true", "yes"):
        fname = "Install-LanNocAgent.ps1" if path.endswith(".ps1") else ("install-lannoc-agent-mac.sh" if path.endswith("mac.sh") else "install-lannoc-agent.sh")
        raw_b = txt.encode("utf-8")
        http = req.http
        http.send_response(200)
        http.send_header("Content-Type", ctype)
        http.send_header("Content-Disposition", f'attachment; filename="{fname}"')
        http.send_header("Content-Length", str(len(raw_b)))
        http.end_headers()
        http.wfile.write(raw_b)
        return
    req.send_bytes(200, ctype, txt.encode("utf-8"))


def _route_python_agent(req: Any) -> None:
    # Not secret: the same file is in the public repository. Installers and self-updates check its SHA-256.
    try:
        raw = z9_rmm_installers.PY_AGENT_PATH.read_bytes()
    except OSError:
        req.send(404, {"ok": False, "error": "lannoc-rmm-agent.py not found"})
        return
    req.send_bytes(200, "text/x-python; charset=utf-8", raw)


def _route_companion_ps1(req: Any) -> None:
    # The companion runs as the technician (never inside the SYSTEM agent service) and only answers
    # the Control Center that served this script.
    comp_origin = _companion_origin(req)
    comp_secret = _companion_install_secret(req)
    if comp_secret is None:
        req.send_bytes(200, "text/plain; charset=utf-8", f"throw '{_COMPANION_LINK_USED}'\r\n".encode("utf-8"))
        return
    ps_args = f"companion --allow-origin {comp_origin}" if comp_origin else "companion"
    secret_setup = ""
    comp_args_line = f"$CompArgs = '{ps_args}'\r\n"
    if comp_secret:
        secret_setup = (
            "$SecFile = Join-Path $Dir 'secret'\r\n"
            f"[IO.File]::WriteAllText($SecFile, '{comp_secret}')\r\n"
            "icacls $SecFile /inheritance:r /grant:r \"$($env:USERNAME):F\" | Out-Null\r\n"
        )
        comp_args_line = f"$CompArgs = '{ps_args} --secret-file \"' + $SecFile + '\"'\r\n"
    ps_script = (
        "# Z9 Control Center Tech Companion Helper — Windows Per-User Installer (Zero RMM Enrollment)\r\n"
        "$ErrorActionPreference = 'Stop'\r\n"
        "$WinArch = if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') { 'aarch64' } else { 'x86_64' }\r\n"
        "$Dir = Join-Path $env:LOCALAPPDATA 'LAN-NOC-Companion'\r\n"
        "New-Item -ItemType Directory -Force -Path $Dir | Out-Null\r\n"
        "$Exe = Join-Path $Dir 'lannoc-companion.exe'\r\n"
        "$NewExe = Join-Path $Dir 'lannoc-companion-new.exe'\r\n"
        + _rmm._download_agent_ps("$Dir").replace("\n", "\r\n") + "\r\n"
        "Get-Process -Name 'lannoc-companion' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue\r\n"
        # The file of a running program cannot be replaced, and Windows frees it a moment after the end.
        "foreach ($try in 1..10) { Start-Sleep -Milliseconds 400; try { Move-Item -Path $NewExe -Destination $Exe -Force; break } catch { if ($try -eq 10) { throw } } }\r\n"
        + secret_setup +
        "$RunKey = 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Run'\r\n"
        + comp_args_line +
        "Set-ItemProperty -Path $RunKey -Name 'LANNOCCompanion' -Value \"`\"$Exe`\" $CompArgs\" -Type String\r\n"
        "Start-Process -FilePath $Exe -ArgumentList $CompArgs -WindowStyle Hidden\r\n"
        "Write-Host 'Z9 Control Center Tech Companion installed & running on 127.0.0.1:17945 as your own user (not enrolled in RMM).' -ForegroundColor Green\r\n"
    )
    req.send_bytes(200, "text/plain; charset=utf-8", ps_script.encode("utf-8"))


def _route_companion_sh(req: Any) -> None:
    comp_origin = _companion_origin(req)
    comp_secret = _companion_install_secret(req)
    if comp_secret is None:
        req.send_bytes(200, "text/plain; charset=utf-8", f"#!/usr/bin/env bash\necho '{_COMPANION_LINK_USED}' >&2\nexit 1\n".encode("utf-8"))
        return
    sh_args_list = ["companion"]
    if comp_origin:
        sh_args_list += ["--allow-origin", comp_origin]
    secret_setup = ""
    if comp_secret:
        secret_setup = (
            "mkdir -p \"$HOME/.config/z9-companion\"\n"
            "chmod 0700 \"$HOME/.config/z9-companion\"\n"
            "SECFILE=\"$HOME/.config/z9-companion/secret\"\n"
            f"printf '%s' '{comp_secret}' >\"$SECFILE\"\n"
            "chmod 0600 \"$SECFILE\"\n"
        )
        sh_args_list += ["--secret-file", "$SECFILE"]
    # The home folder may have a space in its name.
    sh_args = " ".join(sh_args_list).replace("$SECFILE", '"$SECFILE"')
    desktop_args = " ".join(sh_args_list).replace("$SECFILE", '\\"$SECFILE\\"')
    plist_args = "".join(f"    <string>{a}</string>\n" for a in sh_args_list)
    sh_script = (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "if [ \"$(id -u)\" = 0 ]; then\n"
        "  echo 'Run this as your own user, not root: the Tech Companion reads and writes files as the account it runs as.'\n"
        "  exit 1\n"
        "fi\n"
        "OS=$(uname -s | tr '[:upper:]' '[:lower:]')\n"
        "ARCH=$(uname -m)\n"
        "case \"$OS:$ARCH\" in\n"
        "  darwin:arm64|darwin:aarch64) SUFFIX='macos-aarch64' ;;\n"
        "  darwin:x86_64)               SUFFIX='macos-x86_64' ;;\n"
        "  linux:x86_64)                SUFFIX='linux-x86_64' ;;\n"
        "  linux:aarch64|linux:arm64)   SUFFIX='linux-aarch64' ;;\n"
        "  *) echo \"Unsupported platform: $OS/$ARCH\"; exit 1 ;;\n"
        "esac\n"
        "EXE=\"$HOME/.local/bin/lannoc-companion\"\n"
        "mkdir -p \"$HOME/.local/bin\"\n"
        # Moved into place: a program that is running cannot be written to.
        + _rmm._download_agent_sh("$EXE.new") + "\n"
        "if [ \"$OS\" = darwin ]; then SHA='shasum -a 256'; else SHA=sha256sum; fi\n"
        + _rmm._check_download_sh("$EXE.new", "$SHA") + "\n"
        "chmod 0755 \"$EXE.new\"\n"
        "mv -f \"$EXE.new\" \"$EXE\"\n"
        + secret_setup +
        "pkill -f 'lannoc-companion companion' 2>/dev/null || true\n"
        # Start it at every sign-in too, as the Windows installer does.
        "if [ \"$OS\" = darwin ]; then\n"
        "  PLIST=\"$HOME/Library/LaunchAgents/fi.z9.tech-companion.plist\"\n"
        "  mkdir -p \"$HOME/Library/LaunchAgents\"\n"
        "  cat >\"$PLIST\" <<EOF\n"
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
        "<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" \"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">\n"
        "<plist version=\"1.0\"><dict>\n"
        "  <key>Label</key><string>fi.z9.tech-companion</string>\n"
        "  <key>ProgramArguments</key><array>\n"
        "    <string>$EXE</string>\n"
        f"{plist_args}"
        "  </array>\n"
        "  <key>RunAtLoad</key><true/>\n"
        "</dict></plist>\n"
        "EOF\n"
        "else\n"
        "  mkdir -p \"$HOME/.config/autostart\"\n"
        f"  printf '%s\\n' '[Desktop Entry]' 'Type=Application' 'Name=Z9 Tech Companion' \"Exec=\\\"$EXE\\\" {desktop_args}\" 'NoDisplay=true' >\"$HOME/.config/autostart/z9-tech-companion.desktop\"\n"
        "fi\n"
        f"nohup \"$EXE\" {sh_args} >/dev/null 2>&1 &\n"
        "PID=$!\n"
        "sleep 1\n"
        "kill -0 \"$PID\" 2>/dev/null || { echo \"The Tech Companion ended right after its start. Run it by hand to see why: $EXE companion\"; exit 1; }\n"
        "echo 'Z9 Control Center Tech Companion installed & running on 127.0.0.1:17945 as your own user (not enrolled in RMM).'\n"
    )
    req.send_bytes(200, "text/plain; charset=utf-8", sh_script.encode("utf-8"))


_R = "/api/v56/rmm-agent/"
ROUTES = [
    ("POST", _R + "enroll-token", _route_enroll_token, "rmm"),
    ("POST", _R + "register", _route_register, "rmm"),
    ("GET", _R + "install.sh", _route_installer, "rmm"),
    ("GET", _R + "install.ps1", _route_installer, "rmm"),
    ("GET", _R + "install-mac.sh", _route_installer, "rmm"),
    ("GET", _R + "install-py.sh", _route_installer, "rmm"),
    ("GET", _R + "python-agent.py", _route_python_agent, "rmm"),
    ("GET", _R + "companion-secret", _route_companion_secret, "rmm"),
    ("GET", _R + "companion-install.ps1", _route_companion_ps1, "rmm"),
    ("GET", _R + "companion-install.sh", _route_companion_sh, "rmm"),
]
