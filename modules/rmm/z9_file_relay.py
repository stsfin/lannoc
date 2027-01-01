"""Remote file manager: browse an endpoint's files and copy files to and from it.

Same pattern as the web terminal and remote desktop: a helper on the endpoint connects out to Z9 Control Center and
long-polls /api/v56/rmm-agent/fs/agent-sync for requests; the browser calls /api/v56/rmm-agent/fs/request and
waits for the answer. Windows runs `lannoc-agent.exe fs-helper` (agents that report the "fs-helper" feature); Linux and macOS run a
small Python relay, as the terminal does.

Requests (one at a time per browser call):
  roots                      -> {"entries": [...]}           drives on Windows, "/" and the home folders elsewhere
  list   path                -> {"path", "entries": [{"name", "dir", "size", "mtime"}], "total"}   at most 5000 entries
  read   path offset length  -> {"data_b64", "size", "eof"}   at most CHUNK bytes per call
  write  path offset data_b64 final -> {"written", "complete"}  written to "<path>.lannoc-part", renamed on final
  mkdir  path                -> {}

Copying is all this does: nothing is deleted or overwritten except the file being written (and only once the
last chunk has arrived). A replaced file keeps its owner and rights, and a link still points where it did.
"""
from __future__ import annotations

import base64
import secrets
import threading
import time
from pathlib import Path
from typing import Any

import z9_session_log as _slog

CHUNK = 512 * 1024
IDLE_SEC = 900

_LOCK = threading.Lock()
_COND = threading.Condition(_LOCK)
_SESS: dict[str, dict[str, Any]] = {}

_OPS = ("roots", "list", "read", "write", "mkdir")


def _linux_relay(session_id: str) -> str:
    """Python relay for Linux/macOS agents; config lookup and TLS pinning as in the web terminal relay."""
    return r'''
import base64, hashlib, http.client, json, os, re, ssl, time, urllib.parse
SID = "__SID__"
cfg = None
for cp in ("/etc/lannoc-agent/config.json", "/etc/lannoc-rmm/config.json", "/Library/Application Support/LAN-NOC/agent.json"):
    if os.path.exists(cp):
        cfg = json.loads(open(cp).read().lstrip("\ufeff")); break
if not cfg:
    raise SystemExit(1)
U = urllib.parse.urlparse(cfg["server"].rstrip("/") + "/api/v56/rmm-agent/fs/agent-sync")
TOK = cfg.get("agent_token") or cfg.get("token") or ""
def _pin_ok(d,p):
    # pin = SHA-256 of the whole certificate, or of its public key (SubjectPublicKeyInfo: survives LAN NOC renewing a self-signed certificate)
    def tl(i):
        n=d[i+1]; h=2
        if n&128: k=n&127; n=int.from_bytes(d[i+2:i+2+k],"big"); h=2+k
        return i+h, i+h+n
    if hashlib.sha256(d).hexdigest()==p: return True
    try:
        s=tl(tl(0)[0])[0]
        if d[s]==160: s=tl(s)[1]
        for _ in range(5): s=tl(s)[1]
        return hashlib.sha256(d[s:tl(s)[1]]).hexdigest()==p
    except Exception:
        return False
PIN = re.sub("[^0-9a-f]", "", str(cfg.get("pin_sha256") or cfg.get("tls_pin") or "").lower())
CTX = ssl.create_default_context()
if len(PIN) == 64:
    CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE  # the pinned fingerprint is checked on every connection
else:
    PIN = ""
def post(body, timeout):
    if U.scheme == "https": c = http.client.HTTPSConnection(U.hostname, U.port or 443, timeout=timeout, context=CTX)
    else: c = http.client.HTTPConnection(U.hostname, U.port or 80, timeout=timeout)
    try:
        c.connect()
        if PIN and not _pin_ok(c.sock.getpeercert(True), PIN): raise RuntimeError("TLS fingerprint mismatch")
        c.request("POST", U.path, json.dumps(body), {"Content-Type": "application/json", "Authorization": "Bearer " + TOK})
        return json.loads(c.getresponse().read().decode() or "{}")
    finally:
        c.close()
def entry(d, name):
    p = os.path.join(d, name)
    try:
        st = os.stat(p)
        return {"name": name, "dir": os.path.isdir(p), "size": st.st_size, "mtime": int(st.st_mtime)}
    except OSError:
        return {"name": name, "dir": False, "size": 0, "mtime": 0}
MAX_ENTRIES = 5000
PARTS = set()
def drop_parts():
    for p in list(PARTS):
        PARTS.discard(p)
        try: os.unlink(p)
        except OSError: pass
def write(path, off, data, final):
    path = os.path.realpath(path)  # through a link: the file it points to
    part = path + ".lannoc-part"
    if not off:
        try: os.unlink(part)
        except OSError: pass
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)  # the old file may be private
        PARTS.add(part)
    else:
        fd = os.open(part, os.O_WRONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "wb" if not off else "r+b") as f:
        f.seek(off); f.write(data)
    if final:
        try:
            st = os.stat(path)
            if hasattr(os, "chown"): os.chown(part, st.st_uid, st.st_gid)
            os.chmod(part, st.st_mode & 0o7777)
        except FileNotFoundError:
            os.chmod(part, 0o644)
        os.replace(part, path)
        PARTS.discard(part)
def handle(r):
    op, path = r.get("op"), r.get("path") or ""
    if op == "roots":
        ents = [{"name": "/", "dir": True, "size": 0, "mtime": 0}]
        home = os.path.expanduser("~")
        if home and home != "/":
            ents.append({"name": home, "dir": True, "size": 0, "mtime": 0})
        return {"entries": ents}
    if not os.path.isabs(path):
        raise ValueError("absolute path required")
    if op == "list":
        names = sorted(os.listdir(path), key=str.lower)
        return {"path": path, "entries": [entry(path, n) for n in names[:MAX_ENTRIES]], "total": len(names)}
    if op == "read":
        off, ln = int(r.get("offset") or 0), min(int(r.get("length") or 524288), 1048576)
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            f.seek(off); data = f.read(ln)
        return {"data_b64": base64.b64encode(data).decode(), "size": size, "eof": off + len(data) >= size}
    if op == "write":
        data = base64.b64decode(r.get("data_b64") or "")
        try:
            write(path, int(r.get("offset") or 0), data, r.get("final"))
        except Exception:
            drop_parts(); raise
        return {"written": len(data)}
    if op == "mkdir":
        os.makedirs(path, exist_ok=True); return {}
    raise ValueError("unknown op")
results, last = [], time.time()
while time.time() - last < 900:
    body = {"session_id": SID, "wait": 20, "results": results}
    try:
        resp = post(body, 40)
        results = []
    except Exception:
        time.sleep(2); continue
    if resp.get("stop"):
        break
    for r in resp.get("requests") or []:
        last = time.time()
        try:
            out = handle(r); out.update({"id": r.get("id"), "ok": True})
        except Exception as e:
            out = {"id": r.get("id"), "ok": False, "error": str(e)[:300]}
        results.append(out)
drop_parts()
'''.replace("__SID__", session_id)


def _windows_launch(session_id: str) -> str:
    """Start `fs-helper` as SYSTEM through a one-shot scheduled task, so it outlives this command."""
    return (
        "$ErrorActionPreference = 'Stop'\n"
        "$cfg = [IO.File]::ReadAllText('C:\\ProgramData\\LAN-NOC-Agent\\config.json').TrimStart([char]0xFEFF) | ConvertFrom-Json\n"
        "$exe = 'C:\\Program Files\\LAN-NOC-Agent\\lannoc-agent.exe'\n"
        f"$a = \"fs-helper --server `\"$($cfg.server)`\" --token `\"$($cfg.agent_token)`\" --session-id {session_id}\"\n"
        f"$name = 'LANNOC-FS-{session_id}'\n"
        "$act = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument ('--headless \"' + $exe + '\" ' + $a) -WorkingDirectory 'C:\\Program Files\\LAN-NOC-Agent'\n"
        "$prin = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest\n"
        "$set = New-ScheduledTaskSettingsSet -Hidden -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)\n"
        "Register-ScheduledTask -TaskName $name -Action $act -Principal $prin -Settings $set -Force | Out-Null\n"
        "Start-ScheduledTask -TaskName $name\n"
        "Start-Sleep -Seconds 2\n"
        "Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue\n"
        "Write-Output 'File manager helper started'\n"
    )


# go <program> ...: runs it in the background; fails with its last words when it stops right away.
_START_HELPER_SH = (
    "go() { LOG=\"$(mktemp /tmp/lannoc-fs.XXXXXX)\" || return 1; \"$@\" </dev/null >\"$LOG\" 2>&1 & RP=$!; sleep 2; "
    "if kill -0 \"$RP\" 2>/dev/null; then rm -f \"$LOG\"; return 0; fi; tail -n 15 \"$LOG\" >&2; rm -f \"$LOG\"; return 1; }; "
)


def start_session(data_dir: Path, agent_id: str, operator: str, group_id: str) -> dict[str, Any]:
    from z9_rmm_agent import (_load_state, _STATE_LOCK, check_rmm_permission, dispatch_signed_command, _append_audit, rmm_permission_error,
                                  _dispatch_refusal, _sent_cmd_id)
    with _STATE_LOCK:
        ag = (_load_state(data_dir).get("agents") or {}).get(agent_id)
    if not ag or ag.get("revoked"):
        return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
    ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_scripting", customer_id=str(ag.get("customer_id") or ""))
    if not ok_p:
        return rmm_permission_error(err_p)
    if not (ag.get("capabilities") or {}).get("remote_exec"):
        return {"ok": False, "error_key": "commonErrRemoteExecDisabled", "error": "This agent is read-only (telemetry). Turn on Remote Exec for it first."}
    from z9_rmm_agent import os_kind
    is_win = os_kind(ag.get("os")) == "windows"
    if is_win and "fs-helper" not in (ag.get("features") or []):
        return {"ok": False, "error_key": "commonFmNeedsUpdate", "error": f"This agent (v{ag.get('agent_version') or '?'}) has no file manager yet. Update the agent first.", "needs_update": True}
    sid = "fs_" + secrets.token_hex(8)
    now = time.time()
    hostname = str(ag.get("hostname") or agent_id)
    sess = {
        "session_id": sid, "agent_id": agent_id, "hostname": hostname, "operator": str(operator or "admin")[:64],
        "os": "windows" if is_win else "unix", "status": "connecting", "stop": False, "started_ts": now,
        "last_ts": now, "agent_seen_ts": 0.0, "queue": [], "waiting": set(), "results": {}, "data_dir": str(data_dir),
        "uploads": 0, "downloads": 0, "bytes": 0, "files": [],
    }
    if is_win:
        disp = dispatch_signed_command(data_dir, agent_id, script=_windows_launch(sid), shell="powershell",
                                       script_name=f"[File manager] {sess['operator']}", timeout_sec=120, actor=sess["operator"], inject_sdk=False)
    else:
        b64 = base64.b64encode(_linux_relay(sid).encode("utf-8")).decode("ascii")
        has_native_fs = "fs-helper" in (ag.get("features") or [])
        # First the agent that runs (this script's parent): its self-update may have left the copy in the app bundle old.
        find_bin = ("BIN=\"$(ps -o comm= -p \"$PPID\" 2>/dev/null)\"; case \"$BIN\" in */lannoc-agent) ;; *) BIN='' ;; esac; "
                    "[ -x \"$BIN\" ] || BIN='/Library/Application Support/LAN-NOC/LAN NOC Agent.app/Contents/MacOS/lannoc-agent'; "
                    "[ -x \"$BIN\" ] || BIN=/usr/local/bin/lannoc-agent; ")
        if "fs-own-config" in (ag.get("features") or []):
            native_prefix = find_bin + f"if [ -x \"$BIN\" ]; then go \"$BIN\" fs-helper --session-id {sid} && exit 0; fi; "
        elif has_native_fs:
            # Agents up to 5.28.0 want the address and the token on the command line.
            native_prefix = find_bin + (
                "CFG=''; for f in '/Library/Application Support/LAN-NOC/agent.json' /etc/lannoc-rmm/config.json; do [ -r \"$f\" ] && CFG=\"$f\" && break; done; "
                "if [ -x \"$BIN\" ] && [ -n \"$CFG\" ]; then "
                "jv() { /usr/bin/sed -n \"s/.*\\\"$1\\\"[[:space:]]*:[[:space:]]*\\\"\\([^\\\"]*\\)\\\".*/\\1/p\" \"$CFG\" 2>/dev/null | head -n 1; }; "
                "SRV=\"$(jv server)\"; TOK=\"$(jv agent_token)\"; "
                f"if [ -n \"$SRV\" ] && [ -n \"$TOK\" ]; then go \"$BIN\" fs-helper --server \"$SRV\" --token \"$TOK\" --session-id {sid} && exit 0; fi; fi; ")
        else:
            native_prefix = ""
        disp = dispatch_signed_command(
            data_dir, agent_id, shell="bash", timeout_sec=30, actor=sess["operator"], inject_sdk=False,
            # Prefer native compiled `lannoc-agent fs-helper` when available (no Python/Xcode stub issues on macOS);
            # otherwise fall back to the Python relay.
            script=(_START_HELPER_SH + native_prefix
                    + "PY=python3; for c in /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do "
                    "[ -x \"$c\" ] && \"$c\" -c 'import os' >/dev/null 2>&1 && PY=\"$c\" && break; done; "
                    f"go \"$PY\" -c \"import signal; signal.signal(signal.SIGHUP, signal.SIG_IGN); import base64; exec(base64.b64decode('{b64}').decode())\""),
            script_name=f"[File manager] {sess['operator']}",
        )
    if not disp.get("ok"):
        return _dispatch_refusal(disp)
    sess["launch_cmd_id"] = _sent_cmd_id(disp)
    with _LOCK:
        for k in [k for k, v in _SESS.items() if now - v["last_ts"] > IDLE_SEC * 2]:
            _SESS.pop(k, None)
        _SESS[sid] = sess
    _slog.log_start(data_dir, sid, "files", agent_id, hostname, sess["operator"], status="active")
    _append_audit(data_dir, {"action": "file_manager_started", "session_id": sid, "agent_id": agent_id, "hostname": hostname, "operator": sess["operator"]})
    return {"ok": True, "session_id": sid, "hostname": hostname, "os": sess["os"], "chunk": CHUNK}


def launch_failed(cmd_id: str, detail: str) -> None:
    """The helper could not start on the endpoint: end the waiting session and say why."""
    with _LOCK:
        for s in _SESS.values():
            if s.get("launch_cmd_id") == cmd_id and not s["stop"] and not s["agent_seen_ts"]:
                s.update(stop=True, status="failed", error=(detail or "").strip()[-300:])
                _end_log(s)
        _COND.notify_all()


def _live(s: dict[str, Any] | None) -> bool:
    if not s or s["stop"]:
        return False
    if time.time() - s["last_ts"] > IDLE_SEC:
        s["stop"] = True
        s["status"] = "idle_timeout"
        _end_log(s)
        _COND.notify_all()
        return False
    return True


def _end_log(s: dict[str, Any]) -> None:
    if s.get("logged_end"):
        return
    s["logged_end"] = True
    try:
        _slog.log_update(Path(s["data_dir"]), s["session_id"], ended=True, status=s.get("status") or "ended",
                         files=s["files"][-200:], uploads=s["uploads"], downloads=s["downloads"], bytes=s["bytes"])
    except Exception:
        pass


CONNECT_SEC = 180


def sweep_idle() -> None:
    """End sessions that sat idle, and ones whose helper never connected, so the session log does not say "active"."""
    from z9_rmm_agent import _take_back_launch
    now = time.time()
    never: list[tuple[Path, str]] = []
    with _LOCK:
        for sid, s in list(_SESS.items()):
            if not s["stop"] and not s["agent_seen_ts"] and now - s["started_ts"] > CONNECT_SEC:
                s["stop"] = True
                s["status"] = "not_connected"
                _end_log(s)
                never.append((Path(s["data_dir"]), str(s.get("launch_cmd_id") or "")))
            else:
                _live(s)
            if s["stop"] and now - s["last_ts"] > IDLE_SEC * 2:
                _SESS.pop(sid, None)
        _COND.notify_all()
    for where, cmd_id in never:
        _take_back_launch(where, cmd_id, "server")


def agent_sync(agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    sid = str(body.get("session_id") or "")
    try:
        wait = max(0.0, min(25.0, float(body.get("wait") or 0)))
    except (TypeError, ValueError):
        wait = 0.0
    with _LOCK:
        s = _SESS.get(sid)
        if not s or s["agent_id"] != agent_id:
            return {"ok": False, "error": "File manager session not found", "stop": True}
        s["agent_seen_ts"] = time.time()
        if s["status"] == "connecting":
            s["status"] = "active"
        for r in body.get("results") or []:
            if isinstance(r, dict) and str(r.get("id") or "") in s["waiting"]:
                s["results"][str(r["id"])] = r
        if body.get("results"):
            _COND.notify_all()
        if wait and not s["queue"] and _live(s):
            _COND.wait_for(lambda: bool(s["queue"]) or s["stop"], timeout=wait)
        reqs, s["queue"] = s["queue"][:4], s["queue"][4:]
        return {"ok": True, "requests": reqs, "stop": bool(s["stop"])}


def _ended(s: dict[str, Any] | None) -> dict[str, Any]:
    out = {"ok": False, "ended": True, "error_key": "liveErrNotActive", "error": "The file manager session has ended."}
    if s and s.get("status") == "failed":
        out.update(error_key="fsErrStart", error_params={"why": s.get("error") or "?"},
                   error=f"The file manager could not start on the endpoint: {s.get('error') or '?'}")
    elif s and s.get("status") == "not_connected":
        out.update(error_key="liveErrNoConnect", error="The endpoint did not connect in time. It may be offline.")
    return out


def request(session_id: str, op: str, args: dict[str, Any], timeout: float = 40.0) -> dict[str, Any]:
    if op not in _OPS:
        return {"ok": False, "error": "Unknown operation"}
    req: dict[str, Any] = {"id": secrets.token_hex(6), "op": op, "path": str(args.get("path") or "")[:1024]}
    if op == "read":
        req["offset"] = max(0, int(args.get("offset") or 0))
        req["length"] = max(1, min(CHUNK, int(args.get("length") or CHUNK)))
    if op == "write":
        data = str(args.get("data_b64") or "")
        if len(data) > CHUNK * 4 // 3 + 8:
            return {"ok": False, "error": "Chunk too large"}
        req.update({"offset": max(0, int(args.get("offset") or 0)), "data_b64": data, "final": bool(args.get("final"))})
    with _LOCK:
        s = _SESS.get(session_id)
        if not _live(s):
            return _ended(s)
        s["last_ts"] = time.time()
        s["waiting"].add(req["id"])
        s["queue"].append(req)
        _COND.notify_all()
        got = _COND.wait_for(lambda: req["id"] in s["results"] or s["stop"], timeout=timeout)
        res = s["results"].pop(req["id"], None)
        s["waiting"].discard(req["id"])
        if not got or res is None:
            # The page says that it failed, so an endpoint that comes back must not do it after all.
            s["queue"] = [r for r in s["queue"] if r["id"] != req["id"]]
            if s["stop"]:
                return _ended(s)
            if not s["agent_seen_ts"]:
                return {"ok": False, "pending": True, "error_key": "liveErrWaiting", "error": "The helper on the endpoint has not connected yet."}
            return {"ok": False, "error_key": "fsErrNoAnswer", "error": "The endpoint did not answer in time."}
        res = dict(res)
        res.pop("id", None)
        # Bookkeeping for the audit trail: a transfer counts once, when it completes.
        if res.get("ok"):
            size = 0
            if op == "write":
                res["complete"] = req["final"]
                if not req["final"]:
                    res["note"] = f"Not there yet: the file is {req['path']}.lannoc-part until a part is sent with \"final\": true."
            if op == "read" and res.get("eof"):
                size = int(res.get("size") or 0)
                s["downloads"] += 1
                s["files"].append(f"⬇ {req['path']} ({size} B)")
            elif op == "write" and req["final"]:
                size = req["offset"] + int(res.get("written") or 0)
                s["uploads"] += 1
                s["files"].append(f"⬆ {req['path']} ({size} B)")
            if size:
                s["bytes"] += size
                try:
                    from z9_rmm_agent import _append_audit
                    _append_audit(Path(s["data_dir"]), {
                        "action": "file_downloaded" if op == "read" else "file_uploaded", "session_id": session_id,
                        "agent_id": s["agent_id"], "hostname": s["hostname"], "operator": s["operator"], "path": req["path"], "bytes": size,
                    })
                except Exception:
                    pass
        return res


def stop_session(session_id: str) -> dict[str, Any]:
    with _LOCK:
        s = _SESS.get(session_id)
        if not s:
            return {"ok": False, "error_key": "liveErrNotActive", "error": "Unknown session"}
        if not s["stop"]:
            s["stop"] = True
            s["status"] = "ended"
            _end_log(s)
        _COND.notify_all()
        where, cmd_id = Path(s["data_dir"]), str(s.get("launch_cmd_id") or "")
    from z9_rmm_agent import _take_back_launch
    _take_back_launch(where, cmd_id, s["operator"])
    return {"ok": True}


def session_info(session_id: str) -> dict[str, Any]:
    with _LOCK:
        s = _SESS.get(session_id)
        if not s:
            return {"ok": False, "error_key": "liveErrNotActive", "error": "Unknown session"}
        _live(s)
        return {"ok": True, "status": s["status"], "connected": bool(s["agent_seen_ts"]), "hostname": s["hostname"], "os": s["os"]}
