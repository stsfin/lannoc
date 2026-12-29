"""Remote Desktop: consent, starting the helper on the endpoint, pictures, input, clipboard and chat."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any

import z9_live_guests
import z9_rd_recording
import z9_session_log as _slog
from z9_common import ps_literal
from z9_rmm_command_queue import dispatch_signed_command
from z9_rmm_live_sessions import _agent_outdated_error, _dispatch_refusal, _sent_cmd_id, _take_back_launch, agent_too_old_for_interactive, SESSION_NOT_ACTIVE
from z9_rmm_roles import check_rmm_permission, rmm_permission_error
from z9_rmm_store import _append_audit, _load_state, _now_iso, _save_state, _STATE_LOCK, os_kind


_RD_SESSIONS: dict[str, dict[str, Any]] = {}
_RD_LOCK = threading.Lock()
_RD_COND = threading.Condition(_RD_LOCK)

_RD_REFUSED = ("denied", "locked", "no_answer")


def _rd_over(s: dict[str, Any]) -> bool:
    """Ended for good: nothing the endpoint or the page sends later brings it back."""
    return bool(s.get("stop") or s.get("ended_ts")) or s.get("status") in (*_RD_REFUSED, "ended")


def set_agent_rd_consent(data_dir: Path, agent_id: str, require_consent: bool, group_id: str = "ugrp_admins", actor: str = "admin") -> dict[str, Any]:
    if not require_consent:
        ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_remote_unattended")
        if not ok_p:
            return rmm_permission_error(err_p)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        role = str(ag.get("device_role") or "workstation").lower()
        unatt_cap = bool((ag.get("capabilities") or {}).get("allow_unattended_rd", False))
        # STRICT ZERO-TRUST GUARD: Workstations NEVER allow disabling user consent remotely!
        if not require_consent and (role != "server" or not unatt_cap):
            return {
                "ok": False,
                "error_key": "rdErrUnattended",
                "error": "Unattended Remote Desktop override is only permitted on Server agents enrolled with allow_unattended_rd enabled. Workstation consent is hard-enforced ON.",
            }
        ag["rd_require_consent"] = bool(require_consent)
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "action": "agent_rd_consent_updated",
            "agent_id": agent_id,
            "hostname": ag.get("hostname", ""),
            "rd_require_consent": ag["rd_require_consent"],
            "actor": actor,
        })
        return {"ok": True, "agent_id": agent_id, "rd_require_consent": ag["rd_require_consent"]}


def _shown_text(text: str, limit: int) -> str:
    """What was typed, for the question to the user of the endpoint. On its way there it is part of two command lines, one
    of them made by the agent: a double quote or a backslash at the end would swallow what follows, also the order to ask."""
    return re.sub(r'[\x00-\x1f\x7f"\\]+', " ", text).strip().lstrip("- ")[:limit].rstrip()


_RD_UI_CACHE: dict[str, dict[str, str]] = {}
_RD_UI_DEFAULTS = {
    "rdEpConsentTitle": "Z9 Control Center — Remote Access",
    "rdEpConsentBody": "{operator} wants to view and control your screen.\nReason: {reason}\n\nAllow remote support?",
    "rdEpRecorded": "This session is recorded.",
    "rdEpJoined": "{name} has joined this session.",
    "rdEpAllowBtn": "Allow",
    "rdEpDenyBtn": "Deny",
    "rdEpChatTitle": "Z9 Control Center — Live Support Chat",
    "rdEpChatSend": "Send",
    "rdEpChatClose": "Close",
}


def resolve_rd_ui_strings(lang: str, operator: str, reason: str, recorded: bool = False) -> dict[str, str]:
    """Load localized endpoint consent & live-chat strings from the 31 language packs."""
    m = re.match(r"\s*([a-z]{2,3})\b", str(lang or "").lower())  # "fi", "ja-JP" or a whole Accept-Language header
    code = {"no": "nb", "nn": "nb"}.get(m[1], m[1]) if m else "en"
    pack = _RD_UI_CACHE.get(code)
    if pack is None:
        pack = dict(_RD_UI_DEFAULTS)
        lp = Path(__file__).resolve().parents[2] / "lang" / f"z9-i18n-{code}.js"
        if lp.is_file():
            try:
                raw = lp.read_text(encoding="utf-8")
                for k in _RD_UI_DEFAULTS:
                    m = re.search(rf'"{k}"\s*:\s*("(?:\\.|[^"\\])*")', raw)
                    if m:
                        pack[k] = json.loads(m.group(1))
            except Exception as exc:
                print(f"RD i18n load failed for {code}: {exc}")
        _RD_UI_CACHE[code] = pack
    op = _shown_text(operator, 80) or "Z9 Admin"
    rsn = _shown_text(reason, 160) or "Remote support"
    return {
        "lang": code,
        "consent_title": pack["rdEpConsentTitle"],
        "consent_body": pack["rdEpConsentBody"].replace("{operator}", op).replace("{reason}", rsn) + (f"\n\n{pack['rdEpRecorded']}" if recorded else ""),
        "allow_btn": pack["rdEpAllowBtn"],
        "recorded": pack["rdEpRecorded"],
        "joined": pack["rdEpJoined"],
        "deny_btn": pack["rdEpDenyBtn"],
        "chat_title": pack["rdEpChatTitle"],
        "chat_send": pack["rdEpChatSend"],
        "chat_close": pack["rdEpChatClose"],
    }


def _ui_b64(ui_strings: dict[str, str] | None) -> str:
    if not ui_strings:
        return ""
    import base64
    return base64.b64encode(json.dumps(ui_strings, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).decode("ascii")


def _build_windows_rd_relay_script(session_id: str, operator: str, reason: str, require_consent: bool, pass_pin: bool = False, ui_strings: dict[str, str] | None = None, helper_token: str = "") -> str:
    """Launch native compiled `lannoc-agent.exe rd-helper` inside the active interactive user desktop session.
    Zero PowerShell screen capture / Invoke-RestMethod -> never blocked by Windows Defender AMSI.
    """
    op, rsn = _shown_text(operator, 80) or "LAN NOC Admin", _shown_text(reason, 160) or "Remote support session"
    req_flag = " --require-consent" if require_consent else ""
    ui_env = f"$env:Z9_RD_UI_B64 = '{_ui_b64(ui_strings)}'\n" if ui_strings else ""
    tok_arg = helper_token if (helper_token and re.fullmatch(r"[A-Za-z0-9_-]{8,128}", helper_token)) else "$($cfg.agent_token)"
    # The fallback helper runs as the signed-in user, who may not read config.json (SYSTEM and
    # Administrators only), so it gets the TLS pin on its command line (agents reporting "rd-pin-arg").
    pin_flag = "$(if ($cfg.pin_sha256) { ' --pin-sha256 ' + (($cfg.pin_sha256 -replace '[^0-9a-fA-F]', '')) })" if pass_pin else ""
    return (
        "$ErrorActionPreference = 'SilentlyContinue'\n"
        + ui_env
        + "$cfgRaw = [IO.File]::ReadAllText('C:\\ProgramData\\LAN-NOC-Agent\\config.json').TrimStart([char]0xFEFF)\n"
        "$cfg = $cfgRaw | ConvertFrom-Json\n"
        "if (-not $cfg) { exit 1 }\n"
        "$exe = 'C:\\Program Files\\LAN-NOC-Agent\\lannoc-agent.exe'\n"
        "$targetUser = ''\n"
        "try {\n"
        "  $q = (query user 2>$null) | Select-Object -Skip 1\n"
        "  foreach ($ln in $q) {\n"
        "    if ($ln -match 'Active') {\n"
        "      $u = (($ln -replace '^>', '').Trim() -split '\\s+')[0]\n"
        "      if ($u) { $targetUser = $u; break }\n"
        "    }\n"
        "  }\n"
        "} catch {}\n"
        "if (-not $targetUser) { try { $targetUser = (Get-CimInstance Win32_ComputerSystem).UserName } catch {} }\n"
        "if (-not $targetUser) {\n"
        "  try {\n"
        "    $exp = Get-CimInstance Win32_Process -Filter \"Name='explorer.exe'\" | Select-Object -First 1\n"
        "    if ($exp) { $o = Invoke-CimMethod -InputObject $exp -MethodName GetOwner; if ($o.User) { $targetUser = if ($o.Domain) { \"$($o.Domain)\\$($o.User)\" } else { $o.User } } }\n"
        "  } catch {}\n"
        "}\n"
        # Only here as text: inside "..." PowerShell would run a $(...) that somebody typed.
        f"$op = {ps_literal(op)}\n"
        f"$rsn = {ps_literal(rsn)}\n"
        f"$spawnArgs = \"rd-spawn --server `\"$($cfg.server)`\" --token `\"{tok_arg}`\" --session-id {session_id}{req_flag} --operator `\"$op`\" --reason `\"$rsn`\"\"\n"
        # Not Start-Process -Wait: it puts the child in a job object, and a process in that job may not
        # start the helper in the user's session (ERROR_ACCESS_DENIED -> black or no picture).
        "$p = $null; $spMsg = ''\n"
        "try {\n"
        "  $psi = New-Object System.Diagnostics.ProcessStartInfo $exe, $spawnArgs\n"
        "  $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true\n"
        "  $psi.RedirectStandardOutput = $true; $psi.RedirectStandardError = $true\n"
        "  $p = [Diagnostics.Process]::Start($psi)\n"
        "  $errTask = $p.StandardError.ReadToEndAsync()\n"
        "  $spMsg = $p.StandardOutput.ReadToEnd()\n"
        "  if (-not $p.WaitForExit(60000)) { try { $p.Kill() } catch {} }\n"
        "  $spMsg = ($spMsg + ' ' + $errTask.Result).Trim()\n"
        "} catch { $spMsg = $_.Exception.Message }\n"
        "if ($p -and $p.ExitCode -eq 0) { Write-Output \"Launched SYSTEM rd-helper in active session (lock-screen & UAC enabled). $spMsg\"; exit 0 }\n"
        "Write-Output \"SYSTEM rd-spawn failed (exit $(if ($p) { $p.ExitCode } else { 'n/a' })): $spMsg -- falling back to a helper running as the signed-in user (no lock screen).\"\n"
        "if (-not $targetUser) { Write-Output 'No active desktop user session found.'; exit 1 }\n"
        f"$argsStr = \"rd-helper --server `\"$($cfg.server)`\" --token `\"{tok_arg}`\" --session-id {session_id}{req_flag}{pin_flag} --operator `\"$op`\" --reason `\"$rsn`\"\"\n"
        f"$taskName = 'LANNOC-RD-{session_id}'\n"
        "$act = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument ('--headless \"' + $exe + '\" ' + $argsStr) -WorkingDirectory 'C:\\Program Files\\LAN-NOC-Agent'\n"
        "$prin = New-ScheduledTaskPrincipal -UserId $targetUser -LogonType Interactive -RunLevel Highest\n"
        "$set = New-ScheduledTaskSettingsSet -Hidden -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)\n"
        "Register-ScheduledTask -TaskName $taskName -Action $act -Principal $prin -Settings $set -Force | Out-Null\n"
        "Start-ScheduledTask -TaskName $taskName\n"
        "Start-Sleep -Seconds 2\n"
        "Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue\n"
        "Write-Output \"Launched native lannoc-agent rd-helper in interactive session for $targetUser\"\n"
    )


def _build_macos_rd_relay_script(session_id: str, operator: str, reason: str, require_consent: bool, ui_strings: dict[str, str] | None = None, helper_token: str = "") -> str:
    """Start `lannoc-agent rd-helper` in the signed-in user's GUI session. The agent is a root LaunchDaemon,
    which cannot see the screen; `launchctl asuser` + `sudo -u` puts the helper in the user's session.
    With nobody signed in (login window) the helper runs as root and only reports that (status "locked")."""
    import shlex as _shlex
    op = _shlex.quote(_shown_text(operator, 80) or "LAN NOC Admin")
    rsn = _shlex.quote(_shown_text(reason, 160) or "Remote support session")
    sid = _shlex.quote(session_id)
    req = " --require-consent" if require_consent else ""
    ui_b64 = _ui_b64(ui_strings)
    ui_env = f'export Z9_RD_UI_B64={_shlex.quote(ui_b64)}\n' if ui_b64 else ""
    tok_line = f'TOK={_shlex.quote(helper_token)}\n' if helper_token else 'TOK="$(jv agent_token)"\n'
    return (
        ui_env
        + 'CFG="/Library/Application Support/LAN-NOC/agent.json"\n'
        'BIN="/Library/Application Support/LAN-NOC/LAN NOC Agent.app/Contents/MacOS/lannoc-agent"\n'
        '[ -x "$BIN" ] || BIN=/usr/local/bin/lannoc-agent\n'
        '[ -r "$CFG" ] || { echo "Agent config not found: $CFG" >&2; exit 1; }\n'
        # The config is JSON; read string values without needing python or jq.
        'jv() { /usr/bin/sed -n "s/.*\\"$1\\"[[:space:]]*:[[:space:]]*\\"\\([^\\"]*\\)\\".*/\\1/p" "$CFG" | head -n 1; }\n'
        # The helper runs as the signed-in user, who may not read the config: hand over the certificate pin and single-session token.
        'SRV="$(jv server)"; PIN="$(jv pin_sha256 | tr -cd 0-9a-fA-F)"\n'
        + tok_line +
        '[ -n "$SRV" ] && [ -n "$TOK" ] || { echo "server or session token missing" >&2; exit 1; }\n'
        'U="$(/usr/bin/stat -f %Su /dev/console 2>/dev/null)"\n'
        'if [ -z "$U" ] || [ "$U" = root ] || [ "$U" = loginwindow ] || [ "$U" = _mbsetupuser ]; then\n'
        '  echo "Nobody is signed in on this Mac (login window)."\n'
        f'  "$BIN" rd-helper --server "$SRV" --token "$TOK" --session-id {sid} --operator {op} --reason {rsn} --pin-sha256 "$PIN"{req} </dev/null >/dev/null 2>&1\n'
        '  exit 0\n'
        'fi\n'
        'UIDN="$(/usr/bin/id -u "$U")"\n'
        # No nohup: under launchd it fails with "can't detach from console". Output goes to a file so the
        # agent's script runner does not wait for the helper (it runs as long as the session).
        'LOG="$(mktemp /tmp/lannoc-rd.XXXXXX)" || exit 1\n'
        f'/bin/launchctl asuser "$UIDN" /usr/bin/sudo -u "$U" /usr/bin/env Z9_RD_UI_B64="$Z9_RD_UI_B64" "$BIN" rd-helper --server "$SRV" --token "$TOK" --session-id {sid} --operator {op} --reason {rsn} --pin-sha256 "$PIN"{req} </dev/null >"$LOG" 2>&1 &\n'
        'RP=$!; sleep 2\n'
        'if ! kill -0 "$RP" 2>/dev/null; then echo "The remote desktop helper stopped right after it started:" >&2; tail -n 15 "$LOG" >&2; rm -f "$LOG"; exit 1; fi\n'
        'rm -f "$LOG"\n'
        'echo "Remote desktop helper started in the session of $U (pid $RP)"\n'
    )


def start_rd_session(
    data_dir: Path,
    agent_id: str,
    operator: str = "admin",
    reason: str = "",
    group_id: str = "ugrp_admins",
    lang: str = "en",
) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        os_k = os_kind(str(ag.get("os") or ""))
        if os_k == "macos":
            if "mac-rd" not in (ag.get("features") or []):
                return {"ok": False, "error_code": "agent_outdated", "error_key": "rmmErrMacRdAgentOutdated",
                        "error": "Remote Desktop on a Mac needs the native Z9 Control Center agent v5.13.1 or newer. Update the agent first."}
        elif os_k != "windows":
            return {"ok": False, "error_key": "rdErrOs", "error": "Remote Desktop works on Windows and macOS. Use the Web Terminal for this endpoint."}
        if agent_too_old_for_interactive(ag):
            return _agent_outdated_error(ag, "Remote Desktop")
        cust_id = str(ag.get("customer_id") or "")
        hostname = str(ag.get("hostname") or agent_id)
        role = str(ag.get("device_role") or "workstation").lower()
        unatt_cap = bool((ag.get("capabilities") or {}).get("allow_unattended_rd", False))
        # Hard-enforce consent ON unless Server + allow_unattended_rd + explicitly disabled
        require_consent = True if (role != "server" or not unatt_cap) else bool(ag.get("rd_require_consent", True))

    ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_remote_desktop", customer_id=cust_id)
    if not ok_p:
        return rmm_permission_error(err_p)
    if not require_consent:
        ok_u, err_u = check_rmm_permission(data_dir, group_id, "rmm_remote_unattended", customer_id=cust_id)
        if not ok_u:
            return rmm_permission_error(err_u)

    def launch(rec: dict[str, Any], helper_token: str, ui_strings: dict[str, str]) -> dict[str, Any] | None:
        sid, is_mac = rec["session_id"], os_k == "macos"
        if is_mac:
            scr = _build_macos_rd_relay_script(sid, rec["operator"], rec["reason"], require_consent, ui_strings=ui_strings, helper_token=helper_token)
        else:
            scr = _build_windows_rd_relay_script(sid, rec["operator"], rec["reason"], require_consent,
                                                 pass_pin="rd-pin-arg" in (ag.get("features") or []), ui_strings=ui_strings, helper_token=helper_token)
        disp = dispatch_signed_command(
            data_dir,
            agent_id,
            scr,
            shell="bash" if is_mac else "powershell",
            script_name=f"[Remote Desktop] {rec['operator']} ({'consent' if require_consent else 'unattended'})",
            timeout_sec=600,
            actor=rec["operator"],
            inject_sdk=False,
        )
        if not disp.get("ok"):
            return _dispatch_refusal(disp)
        rec["launch_cmd_id"] = _sent_cmd_id(disp)
        return None

    return open_rd_session(data_dir, agent_id, hostname, operator, reason, group_id, lang or str(ag.get("lang") or "en"), require_consent, launch,
                           os=str(ag.get("os") or ""))


def open_rd_session(data_dir: Path, agent_id: str, hostname: str, operator: str, reason: str, group_id: str, lang: str, require_consent: bool,
                    launch: Any, **more: Any) -> dict[str, Any]:
    """Makes a session. launch(session, token of the helper, texts for the user) starts the helper; what it returns is why it could not."""
    sid = "rd_" + secrets.token_hex(8)
    helper_token = "rdtok_" + secrets.token_hex(24)
    helper_token_sha256 = hashlib.sha256(helper_token.encode("utf-8")).hexdigest()
    now = time.time()
    recorded = z9_rd_recording.get_config(data_dir)["enabled"]
    ui_strings = resolve_rd_ui_strings(lang, operator or "admin", reason or "Remote support", recorded)
    rec = {
        "session_id": sid,
        "agent_id": agent_id,
        "hostname": hostname,
        "operator": (operator or "admin")[:64],
        "group_id": group_id,
        "reason": (reason or "Remote support")[:160],
        "lang": ui_strings["lang"],
        "require_consent": require_consent,
        "recording": recorded,
        "helper_token_sha256": helper_token_sha256,
        "status": "pending_consent" if require_consent else "connecting",
        "created_at": _now_iso(),
        "created_ts": now,
        "updated_ts": now,
        "operator_seen_ts": now,
        "agent_seen_ts": 0.0,
        "data_dir": str(data_dir),
        "width": 0,
        "height": 0,
        "frame_b64": "",
        "frame_seq": 0,
        "inputs": [],
        "clipboard": "",
        "clip_seq": 0,
        "stop": False,
        **more,
    }
    owner_key = z9_live_guests.add_owner(rec)
    refusal = launch(rec, helper_token, ui_strings)
    if refusal:
        return refusal

    with _RD_LOCK:
        _RD_SESSIONS[sid] = rec
    _slog.log_start(data_dir, sid, "rd", agent_id, hostname, rec["operator"], status=rec["status"],
                    reason=rec["reason"], require_consent=require_consent, recorded=recorded or None)
    _append_audit(data_dir, {
        "action": "rd_session_started",
        "session_id": sid,
        "agent_id": agent_id,
        "hostname": hostname,
        "operator": rec["operator"],
        "require_consent": require_consent,
    })
    shown = {k: v for k, v in rec.items() if k not in ("frame_b64", "inputs", "clipboard", "data_dir", "helper_token_sha256", "owner_key", "guests")}
    return {"ok": True, "session": {**shown, "viewer": owner_key}}


def rd_agent_ui(session_id: str, lang: str, other: bool = False) -> dict[str, Any]:
    """The texts for the user of the endpoint, in the language their computer uses. The helper asks for them before it asks the user.
    other: for another user of the same Windows, who is asked and may say no."""
    with _RD_LOCK:
        s = _RD_SESSIONS.get(session_id)
        if not s or _rd_over(s):
            return dict(SESSION_NOT_ACTIVE)
        ui = resolve_rd_ui_strings(lang or s["lang"], s["operator"], s["reason"], bool(s.get("recording")))
        if not other:
            s["lang"] = ui["lang"]
    return {"ok": True, "ui": ui}


def authenticate_rd_helper(auth_header: str, session_id: str = "") -> dict[str, Any] | None:
    """Authenticate a single-session Remote Desktop helper token (`Bearer rdtok_...`), valid only for that active session."""
    raw = str(auth_header or "").strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    if not raw.startswith("rdtok_"):
        return None
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    want_sid = str(session_id or "").strip()
    with _RD_LOCK:
        candidates = [_RD_SESSIONS[want_sid]] if (want_sid and want_sid in _RD_SESSIONS) else list(_RD_SESSIONS.values())
        for sess in candidates:
            if _rd_over(sess):
                continue
            expected = str(sess.get("helper_token_sha256") or "")
            if expected and hmac.compare_digest(expected, digest):
                if want_sid and sess.get("session_id") != want_sid:
                    return None
                return {
                    "agent_id": str(sess.get("agent_id") or ""),
                    "hostname": str(sess.get("hostname") or ""),
                    "session_id": str(sess.get("session_id") or ""),
                    "rd_scoped": True,
                }
    return None


_VIDEO_MAX_CHUNKS = 300
_VIDEO_MAX_CHARS = 12_000_000


def _is_video_key(codec: str, b64: str, told: bool) -> bool:
    """Whether a video frame stands on its own. Agents name only the first VP9 frame, so there the frame itself is read."""
    if codec != "vp9":
        return told
    try:
        head = base64.b64decode(b64[:4])[0]
    except (ValueError, IndexError):
        return False
    return head & 0b1100_1100 == 0b1000_0000  # frame marker 2, no "show an earlier frame", frame type 0 (key)


def _keep_video(s: dict[str, Any], body: dict[str, Any]) -> bool:
    """Every frame since the last key frame: each builds on the one before, so a page that asks less often than the endpoint
    sends must still get all of them. Without a key frame to build on, a frame is of no use to anyone."""
    codec = str(body.get("video_codec") or "h264")[:16]
    got = body.get("video_chunks")  # agents up to 5.39 send one frame at a time
    if not isinstance(got, list) or not got:
        got = [{"b64": body.get("video_chunk_b64"), "key": body.get("video_keyframe")}]
    kept = s.get("video_chunks") or []
    if kept and (codec != s.get("video_codec") or len(kept) > _VIDEO_MAX_CHUNKS or sum(len(c["b64"]) for c in kept) > _VIDEO_MAX_CHARS):
        kept = []
    new = False
    for c in got[:120]:
        b64 = str(c.get("b64") or "") if isinstance(c, dict) else ""
        if not b64 or len(b64) > 4_000_000:
            kept = []  # a gap: what follows builds on it
            continue
        key = _is_video_key(codec, b64, bool(c.get("key")))
        if key:
            kept = []
        elif not kept:
            continue
        s["base_seq"] = s["frame_seq"] = int(s.get("frame_seq") or 0) + 1
        kept.append({"seq": s["frame_seq"], "b64": b64, "key": key})
        new = True
    s["video_chunks"], s["video_codec"] = kept, codec
    if new:
        s["frame_kind"], s["frame_b64"], s["tiles"] = "video", "", {}
    return new


def rd_agent_sync(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """The rd-helper on the endpoint. Frame posts send `no_inputs`; a separate input thread long-polls
    with `wait` (seconds). Older helpers do both in one request, which still works."""
    sid = str(body.get("session_id") or "").strip()
    if not sid:
        return {"ok": False, "error": "session_id required", "stop": True}
    try:
        wait = max(0.0, min(25.0, float(body.get("wait") or 0)))
    except (TypeError, ValueError):
        wait = 0.0
    with _RD_LOCK:
        s = _RD_SESSIONS.get(sid)
        if not s or s.get("agent_id") != agent_id:
            return {"ok": False, "error": "Unknown session", "stop": True}
        if _rd_over(s):  # a frame that was still on its way
            return {"ok": True, "inputs": [], "stop": True}
        s["agent_seen_ts"] = time.time()
        changed = False
        st_in = str(body.get("status") or "").strip().lower()
        st_changed = ""
        if st_in in ("active", "denied", "no_answer", "locked", "ended", "pending_consent") and s["status"] != st_in:
            s["status"] = st_in
            st_changed = st_in
            changed = True
            if st_in == "pending_consent":  # the user of another Windows session is asked: what was typed until now is not for them
                s["inputs"] = [i for i in s["inputs"] if i.get("type") in _RD_SETTINGS]
                s["asked_ts"] = time.time()
                s["chat_from"] = int(s.get("chat_seq") or 0)  # the chat until now was with somebody else
            elif st_in != "active":
                s["ended_ts"] = time.time()
                s["inputs"] = []
        # A picture is the last whole one (a JPEG or a video keyframe) and the parts that changed since. Each part keeps
        # the number of its update, so a page that missed some updates gets what it does not have yet.
        if body.get("frame_b64"):
            s["frame_b64"] = str(body["frame_b64"])[:4_000_000]
            s["frame_kind"] = "full"
            s["tiles"] = {}
            s["base_seq"] = s["frame_seq"] = int(s.get("frame_seq") or 0) + 1
            changed = True
        elif isinstance(body.get("tiles"), list) and body["tiles"]:
            clean_tiles = [
                {
                    "x": int(tl.get("x") or 0),
                    "y": int(tl.get("y") or 0),
                    "w": int(tl.get("w") or 0),
                    "h": int(tl.get("h") or 0),
                    "b64": str(tl["b64"])[:200_000],
                }
                for tl in body["tiles"][:128]
                if isinstance(tl, dict) and tl.get("b64")
            ]
            if clean_tiles:
                s["frame_kind"] = "tiles"
                s["frame_seq"] = int(s.get("frame_seq") or 0) + 1
                parts = s["tiles"] if isinstance(s.get("tiles"), dict) else {}
                for tl in clean_tiles:
                    parts[(tl["x"], tl["y"])] = (s["frame_seq"], tl)
                s["tiles"] = dict(list(parts.items())[-4096:])
                changed = True
        elif body.get("video_chunks") or body.get("video_chunk_b64"):
            changed = _keep_video(s, body) or changed
        if body.get("width"):
            s["width"] = int(body["width"])
        if body.get("height"):
            s["height"] = int(body["height"])
        if body.get("out_width"):
            s["out_width"] = int(body["out_width"])
        if body.get("out_height"):
            s["out_height"] = int(body["out_height"])
        for k in ("capture_ok", "as_system"):
            if isinstance(body.get(k), bool) and s.get(k) != body[k]:
                s[k] = body[k]
                changed = True
        if isinstance(body.get("desktop"), str):
            s["desktop"] = body["desktop"][:32]
        if isinstance(body.get("capture_error"), str):
            s["capture_error"] = body["capture_error"][:120]
        if isinstance(body.get("monitors"), list):
            mons = []
            for m in body["monitors"][:16]:
                if isinstance(m, dict):
                    mons.append({
                        "index": int(m.get("index") or len(mons)),
                        "width": int(m.get("width") or 0),
                        "height": int(m.get("height") or 0),
                        "primary": bool(m.get("primary")),
                    })
            s["monitors"] = mons
        if body.get("active_monitor") is not None:
            try:
                s["active_monitor"] = max(0, min(15, int(body.get("active_monitor") or 0)))
            except (TypeError, ValueError):
                pass
        if isinstance(body.get("privacy_curtain"), bool):
            if s.get("privacy_curtain") != body["privacy_curtain"]:
                s["privacy_curtain"] = body["privacy_curtain"]
                changed = True
        if isinstance(body.get("wts_sessions"), list):
            wlist = []
            for ws in body["wts_sessions"][:32]:
                if isinstance(ws, dict):
                    try:
                        ws_id = int(ws.get("id"))
                    except (TypeError, ValueError):
                        continue
                    wlist.append({
                        "id": ws_id,
                        "user": str(ws.get("user") or "")[:64],
                        "station": str(ws.get("station") or "")[:48],
                        "state": str(ws.get("state") or "")[:24],
                        "active": bool(ws.get("active")),
                    })
            s["asks_each_user"] = True  # agents that report the sessions also ask the user of each
            if wlist != s.get("wts_sessions"):
                s["wts_sessions"] = wlist
                changed = True
        if body.get("active_wts_session") is not None:
            try:
                s["active_wts_session"] = int(body.get("active_wts_session"))
            except (TypeError, ValueError):
                pass
        if body.get("session_answer") in ("asked", "yes", "no", "failed"):
            s["session_answer"] = {"n": (s.get("session_answer") or {}).get("n", 0) + 1, "answer": body["session_answer"]}
            if body["session_answer"] == "yes":
                s["chat_from"] = int(s.get("chat_seq") or 0)
            changed = True
        if body.get("actual_fps") is not None:
            try:
                s["actual_fps"] = round(max(0.0, min(120.0, float(body.get("actual_fps") or 0))), 1)
            except (TypeError, ValueError):
                pass
        if isinstance(body.get("hw_encoder"), str):
            s["hw_encoder"] = body["hw_encoder"][:48]
        if isinstance(body.get("transport_mode"), str) and body["transport_mode"] in ("webrtc", "ws", "http"):
            s["transport_mode"] = body["transport_mode"]
        if isinstance(body.get("clipboard"), str):
            s["clipboard"] = body["clipboard"][:100_000]
            s["clip_seq"] = int(s.get("clip_seq") or 0) + 1
            changed = True
        s["updated_ts"] = time.time()
        if changed:
            _RD_COND.notify_all()
        out_inputs: list[dict[str, Any]] = []
        if not body.get("no_inputs"):
            if wait and not s.get("inputs") and not s.get("stop"):
                _RD_COND.wait_for(lambda: bool(s.get("inputs")) or bool(s.get("stop")), timeout=wait)
            out_inputs = list(s.get("inputs") or [])
            s["inputs"] = []
        s["agent_seen_ts"] = time.time()
        stop_flag = _rd_over(s)
    if st_changed == "active" and s.get("recording"):
        z9_rd_recording.begin(data_dir, s, _RD_LOCK)
        if not s["require_consent"]:  # nobody was asked, so whoever sits at the screen is told in the chat
            rd_send_chat(data_dir, sid, "tech", "Z9", resolve_rd_ui_strings(s["lang"], "", "", True)["recorded"])
    if st_changed == "active":
        _slog.log_update(data_dir, sid, status="active", connected_at=_now_iso())
    elif st_changed in ("denied", "no_answer", "locked", "ended"):
        _slog.log_update(data_dir, sid, ended=True, status=st_changed)
    if st_in in ("denied", "no_answer", "ended"):
        _append_audit(data_dir, {"action": f"rd_session_{st_in}", "session_id": sid, "agent_id": agent_id})
    return {"ok": True, "inputs": out_inputs, "stop": stop_flag}


def rd_operator_poll(session_id: str, since_frame: int = -1, since_clip: int = -1, wait: float = 0, viewer: str | None = None) -> dict[str, Any]:
    """Latest frame. With `since_frame` the frame is only sent when it is newer; with `wait` the call
    returns as soon as there is a new frame, clipboard text or status (long-poll)."""
    wait = max(0.0, min(25.0, float(wait or 0)))
    with _RD_LOCK:
        s = _RD_SESSIONS.get(session_id)
        if not s:
            return dict(SESSION_NOT_ACTIVE)
        why = z9_live_guests.refusal(s, viewer)
        if why:
            return why
        z9_live_guests.seen(s, viewer)
        st0, people0 = s["status"], z9_live_guests.for_page(s, viewer)
        eff_wait = min(wait, 8.0) if st0 == "active" else wait
        if eff_wait and since_frame >= 0 and s["frame_seq"] <= since_frame and not s["stop"]:
            _RD_COND.wait_for(
                lambda: s["frame_seq"] > since_frame or s["stop"] or s["status"] != st0 or z9_live_guests.for_page(s, viewer) != people0
                or (since_clip >= 0 and int(s.get("clip_seq") or 0) > since_clip),
                timeout=eff_wait,
            )
        why = z9_live_guests.refusal(s, viewer)  # sent out meanwhile
        if why:
            return why
        z9_live_guests.seen(s, viewer)
        try:
            last_sync_ts = float(s.get("updated_ts") or s.get("created_ts") or time.time())
        except (TypeError, ValueError):
            last_sync_ts = time.time()
        parts = s["tiles"] if isinstance(s.get("tiles"), dict) else {}
        whole = int(s.get("base_seq") or 0) > since_frame
        out = {
            "ok": True,
            "session_id": s["session_id"],
            "status": s["status"],
            "agent_sync_age_sec": round(max(0.0, time.time() - last_sync_ts), 1),
            "require_consent": s["require_consent"],
            "recording": bool(s.get("recording")),
            "shared": bool(s.get("shared")),
            **z9_live_guests.for_page(s, viewer),
            "width": s["width"],
            "height": s["height"],
            "out_width": int(s.get("out_width") or s["width"] or 0),
            "out_height": int(s.get("out_height") or s["height"] or 0),
            "frame_seq": s["frame_seq"],
            "frame_kind": s.get("frame_kind") or "full",
            "frame_b64": s["frame_b64"] if whole else "",
            "tiles": [tl for n, tl in parts.values() if n > since_frame],
            "video_chunks": [{"b64": c["b64"], "key": c["key"]} for c in s.get("video_chunks") or [] if c["seq"] > since_frame],
            "video_codec": str(s.get("video_codec") or ""),
            "clip_seq": int(s.get("clip_seq") or 0),
            "stop": s["stop"],
            "error": s.get("error") or "",
            "capture_ok": s.get("capture_ok"),
            "as_system": s.get("as_system"),
            "desktop": s.get("desktop") or "",
            "capture_error": s.get("capture_error") or "",
            "monitors": s.get("monitors") or [],
            "active_monitor": int(s.get("active_monitor") or 0),
            "privacy_curtain": bool(s.get("privacy_curtain")),
            "wts_sessions": s.get("wts_sessions") or [],
            "active_wts_session": s.get("active_wts_session"),
            "asks_each_user": bool(s.get("asks_each_user")),
            "session_answer": s.get("session_answer"),
            "chat_seq": int(s.get("chat_seq") or 0),
            "chat_messages": list(s.get("chat_messages") or [])[-100:],
            "target_fps": int(s.get("target_fps") or 30),
            "actual_fps": float(s.get("actual_fps") or 0.0),
            "hw_encoder": str(s.get("hw_encoder") or ""),
            "transport_mode": str(s.get("transport_mode") or "ws"),
            "rtc_state": str(s.get("rtc_state") or "idle"),
        }
        if since_clip >= 0 and out["clip_seq"] > since_clip:
            out["clipboard"] = s.get("clipboard") or ""
        return out


def rd_send_chat(
    data_dir: Path,
    session_id: str,
    sender: str,
    author: str,
    text: str,
    agent_id: str = "",
) -> dict[str, Any]:
    """Phase 25.16: Append a Technician <-> End-User live support chat message to an active RD session."""
    sid = str(session_id or "").strip()
    snd = "user" if str(sender or "").strip().lower() == "user" else "tech"
    msg_txt = str(text or "").strip()[:1000]
    if not sid:
        return {"ok": False, "error": "session_id is required"}
    if not msg_txt:
        return {"ok": False, "error": "Message text is required"}
    auth_lbl = str(author or ("User" if snd == "user" else "Technician")).strip()[:64]
    with _RD_LOCK:
        s = _RD_SESSIONS.get(sid)
        if not s or _rd_over(s):
            return dict(SESSION_NOT_ACTIVE)
        if snd == "user" and agent_id and s.get("agent_id") != agent_id:
            return {"ok": False, "error": "Session does not belong to this agent"}
        seq = int(s.get("chat_seq") or 0) + 1
        s["chat_seq"] = seq
        rec = {
            "seq": seq,
            "sender": snd,
            "author": auth_lbl,
            "text": msg_txt,
            "ts": _now_iso(),
        }
        msgs = s.setdefault("chat_messages", [])
        msgs.append(rec)
        if len(msgs) > 200:
            del msgs[:-200]
        if snd == "tech":
            s.setdefault("inputs", []).append({
                "type": "chat",
                "seq": seq,
                "author": auth_lbl,
                "text": msg_txt,
                "ts": rec["ts"],
            })
        s["updated_ts"] = time.time()
        _RD_COND.notify_all()
        aid = str(s.get("agent_id") or "")
    _append_audit(data_dir, {"action": "rd_chat", "session_id": sid, "agent_id": aid, "sender": snd, "author": auth_lbl})
    return {"ok": True, "message": rec, "chat_seq": seq}


def rd_get_chat(session_id: str, since_seq: int = 0, agent_id: str = "") -> dict[str, Any]:
    """Phase 25.16: Fetch live support chat messages for an RD session (since `since_seq`)."""
    sid = str(session_id or "").strip()
    if not sid:
        return {"ok": False, "error": "session_id is required"}
    try:
        since = max(0, int(since_seq or 0))
    except (TypeError, ValueError):
        since = 0
    with _RD_LOCK:
        s = _RD_SESSIONS.get(sid)
        if not s:
            return {**SESSION_NOT_ACTIVE, "stop": True}
        if agent_id and s.get("agent_id") != agent_id:
            return {"ok": False, "error": "Session does not belong to this agent", "stop": True}
        if agent_id:
            since = max(since, int(s.get("chat_from") or 0))
        msgs = [m for m in (s.get("chat_messages") or []) if int(m.get("seq") or 0) > since]
        stop_flag = _rd_over(s)
        return {
            "ok": True,
            "session_id": sid,
            "chat_seq": int(s.get("chat_seq") or 0),
            "messages": msgs,
            "stop": stop_flag,
        }


_RD_INPUT_TYPES = ("click", "dblclick", "rclick", "mousedown", "mouseup", "move", "wheel", "text", "key", "cad", "paste", "quality", "monitor", "codec", "fps", "transport", "privacy", "session")
_RD_SETTINGS = ("quality", "codec", "fps", "transport")  # how the picture is sent: may be chosen before the session runs


def rd_operator_input(session_id: str, body: dict[str, Any]) -> dict[str, Any]:
    ev_type = str(body.get("type") or "").strip().lower()
    if ev_type not in _RD_INPUT_TYPES:
        return {"ok": False, "error": f"Unsupported input type '{ev_type}'"}
    with _RD_LOCK:
        s = _RD_SESSIONS.get(session_id)
        if not s or _rd_over(s):
            return dict(SESSION_NOT_ACTIVE)
        if s.get("status") != "active" and ev_type not in _RD_SETTINGS:
            # It would be kept and then played on the remote computer the moment its user agrees.
            return {"ok": False, "error_key": "liveErrWaiting", "error": "The remote computer has not started the session yet."}
        ev: dict[str, Any] = {"type": ev_type}
        if ev_type == "text":
            ev["text"] = str(body.get("text") or "")[:2000]
        elif ev_type == "quality":
            lvl = str(body.get("level") or "").strip().lower()
            if lvl not in ("low", "balanced", "high", "full"):
                return {"ok": False, "error": "level must be low, balanced, high or full"}
            ev["level"] = lvl
            s["quality"] = lvl
        elif ev_type == "monitor":
            try:
                idx = max(0, min(15, int(body.get("index") or 0)))
            except (TypeError, ValueError):
                return {"ok": False, "error": "index must be an integer 0..15"}
            ev["index"] = idx
            s["active_monitor"] = idx
        elif ev_type == "codec":
            c = str(body.get("codec") or "tiles").strip().lower()
            if c not in ("tiles", "h264", "vp8", "vp9", "jpeg", "auto"):
                return {"ok": False, "error": "codec must be tiles, h264, vp8, vp9, jpeg or auto"}
            if s.get("recording"):
                c = "tiles"  # images, which the recording can keep
            ev["codec"] = c
            s["preferred_codec"] = c
        elif ev_type == "fps":
            try:
                fps_v = max(8, min(60, int(body.get("fps") or 30)))
            except (TypeError, ValueError):
                return {"ok": False, "error": "fps must be an integer 8..60"}
            ev["fps"] = fps_v
            s["target_fps"] = fps_v
        elif ev_type == "transport":
            tr = str(body.get("transport") or "auto").strip().lower()
            if tr not in ("auto", "webrtc", "ws"):
                return {"ok": False, "error": "transport must be auto, webrtc, or ws"}
            ev["transport"] = tr
            if tr == "ws":
                s["transport_mode"] = "ws"
        elif ev_type == "privacy":
            en = bool(body.get("enabled"))
            ev["enabled"] = en  # shown as on when the endpoint reports it
        elif ev_type == "session":
            if s.get("require_consent") and not s.get("asks_each_user"):
                # An older agent would put another user's desktop on the screen without that user's password or consent.
                return {"ok": False, "error_key": "liveErrOtherUser", "error": "The user agreed only for their own Windows session."}
            try:
                ws_id = max(0, min(65535, int(body.get("wts_session_id"))))
            except (TypeError, ValueError):
                return {"ok": False, "error": "wts_session_id must be an integer"}
            ev["wts_session_id"] = ws_id
        elif ev_type == "paste":
            ev["text"] = str(body.get("text") or "")[:100_000]
        elif ev_type == "key":
            ev["key"] = str(body.get("key") or "")[:24]
            ev["ctrl"] = bool(body.get("ctrl", False))
            ev["alt"] = bool(body.get("alt", False))
            ev["shift"] = bool(body.get("shift", False))
            ev["meta"] = bool(body.get("meta", False))
        elif ev_type == "wheel":
            ev["x"] = max(0, min(int(body.get("x") or 0), 8192))
            ev["y"] = max(0, min(int(body.get("y") or 0), 8192))
            ev["delta"] = max(-1200, min(1200, int(body.get("delta") or 0)))
        elif ev_type in ("click", "dblclick", "rclick", "move", "mousedown", "mouseup"):
            ev["x"] = max(0, min(int(body.get("x") or 0), 8192))
            ev["y"] = max(0, min(int(body.get("y") or 0), 8192))
            if ev_type in ("mousedown", "mouseup"):
                ev["btn"] = max(0, min(2, int(body.get("btn") or 0)))
        q = s.setdefault("inputs", [])
        if ev_type == "move" and q and q[-1].get("type") == "move":
            q[-1] = ev  # only the newest pointer position matters
        else:
            q.append(ev)
        del q[:-500]
        _RD_COND.notify_all()
        return {"ok": True}


def stop_rd_session(data_dir: Path, session_id: str, actor: str = "admin", status: str = "ended", error: str = "") -> dict[str, Any]:
    """Ends a session. status: how it ended, for the session log (the page shows its own words for each)."""
    with _RD_LOCK:
        s = _RD_SESSIONS.get(session_id)
        if not s:
            return {"ok": True, "stopped": False}
        s["stop"] = True
        if not s.get("ended_ts"):
            s["ended_ts"] = time.time()
            s["status"] = status
            s["error"] = error
        s["inputs"] = []
        _RD_COND.notify_all()
        dur = round(time.time() - float(s.get("created_ts") or time.time()), 1)
        aid, cmd_id = s.get("agent_id", ""), str(s.get("launch_cmd_id") or "")
    _take_back_launch(data_dir, cmd_id, actor)
    _slog.log_update(data_dir, session_id, ended=True, status=status, ended_by=actor)
    _append_audit(data_dir, {"action": "rd_session_stopped", "session_id": session_id, "agent_id": aid, "actor": actor, "duration_sec": dur, "status": status})
    return {"ok": True, "stopped": True, "duration_sec": dur}
