"""The web terminal: starting the shell on the endpoint, its output and input, and what is written down of it."""
from __future__ import annotations

import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any

import z9_live_guests
import z9_session_log as _slog
from z9_rmm_command_queue import dispatch_signed_command
from z9_rmm_live_sessions import _agent_outdated_error, _dispatch_refusal, _sent_cmd_id, _take_back_launch, agent_too_old_for_interactive, SESSION_NOT_ACTIVE
from z9_rmm_roles import check_rmm_permission, rmm_permission_error
from z9_rmm_store import _append_audit, _load_state, _STATE_LOCK


def _pty_launch_failed(cmd_id: str, detail: str) -> None:
    with _PTY_LOCK:
        for s in _PTY_SESSIONS.values():
            if s.get("launch_cmd_id") != cmd_id or s.get("stop") or s.get("next_seq", 1) > 1:
                continue
            s["stop"] = True
            s["status"] = "failed"
            s["error"] = (detail or "").strip()[-1500:] or "The terminal relay could not start on the endpoint."
            _PTY_COND.notify_all()
            _pty_log_end(s)


_PTY_LOCK = threading.RLock()
_PTY_SESSIONS: dict[str, dict[str, Any]] = {}

_PTY_RELAY_PY = r"""
import codecs,fcntl,hashlib,http.client,json,os,pty,re,select,socket,ssl,struct,subprocess,sys,termios,threading,time,urllib.parse
cfg=None
for cp in ('/etc/lannoc-agent/config.json','/etc/lannoc-rmm/config.json','/Library/Application Support/LAN-NOC/agent.json'):
    if os.path.exists(cp):
        cfg=json.loads(open(cp).read().lstrip('\ufeff')); break
if not cfg: raise SystemExit(1)
u=urllib.parse.urlparse(cfg['server'].rstrip('/')+'/api/v56/rmm-agent/pty/agent-sync')
tok=cfg.get('agent_token') or cfg.get('token') or ''
sid='__SID__'
def _pin_ok(d,p):
    # pin = SHA-256 of the whole certificate, or of its public key (SubjectPublicKeyInfo: survives LAN NOC renewing a self-signed certificate)
    def tl(i):
        n=d[i+1]; h=2
        if n&128: k=n&127; n=int.from_bytes(d[i+2:i+2+k],'big'); h=2+k
        return i+h, i+h+n
    if hashlib.sha256(d).hexdigest()==p: return True
    try:
        s=tl(tl(0)[0])[0]
        if d[s]==160: s=tl(s)[1]
        for _ in range(5): s=tl(s)[1]
        return hashlib.sha256(d[s:tl(s)[1]]).hexdigest()==p
    except Exception:
        return False
pin=re.sub('[^0-9a-f]','',str(cfg.get('pin_sha256') or cfg.get('tls_pin') or '').lower())
ctx=ssl.create_default_context()
if len(pin)==64:
    ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE  # the pinned fingerprint is checked on every connection below
else:
    pin=''
_tls=threading.local()
def _conn(timeout):
    c=getattr(_tls,'c',None)
    if c is not None and c.sock is not None:
        c.timeout=timeout
        try: c.sock.settimeout(timeout)
        except Exception: pass
        return c
    if u.scheme=='https': c=http.client.HTTPSConnection(u.hostname,u.port or 443,timeout=timeout,context=ctx)
    else: c=http.client.HTTPConnection(u.hostname,u.port or 80,timeout=timeout)
    c.connect()
    try: c.sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    except Exception: pass
    if pin and not _pin_ok(c.sock.getpeercert(True),pin):
        c.close()
        raise RuntimeError('TLS fingerprint mismatch')
    _tls.c=c
    return c
def _drop():
    c=getattr(_tls,'c',None)
    _tls.c=None
    if c is not None:
        try: c.close()
        except Exception: pass
def post(body,timeout):
    body['session_id']=sid
    payload=json.dumps(body)
    hdrs={'Content-Type':'application/json','Authorization':'Bearer '+tok,'Connection':'keep-alive'}
    for attempt in (0,1):
        try:
            c=_conn(timeout)
            c.request('POST',u.path,payload,hdrs)
            r=c.getresponse()
            raw=r.read()
            if r.will_close: _drop()
            return json.loads(raw.decode() or '{}')
        except Exception:
            _drop()
            if attempt: raise
m,s=pty.openpty()
def setsize(r,c):
    try: fcntl.ioctl(m,termios.TIOCSWINSZ,struct.pack('HHHH',max(5,min(200,int(r))),max(20,min(400,int(c))),0,0))
    except Exception: pass
setsize(24,80)
if sys.platform=='darwin' and os.path.exists('/bin/zsh'): sh='/bin/zsh'
elif os.path.exists('/bin/bash'): sh='/bin/bash'
else: sh='/bin/sh'
env=dict(os.environ,TERM='xterm-256color',COLORTERM='truecolor')
env.setdefault('LANG','en_US.UTF-8' if sys.platform=='darwin' else 'C.UTF-8')
default_home=('/var/root' if sys.platform=='darwin' and os.path.isdir('/var/root') else ('/root' if os.path.isdir('/root') else '/tmp')) if os.geteuid()==0 else '/tmp'
if not env.get('HOME') or not os.path.isdir(env['HOME']): env['HOME']=default_home
def _child():
    os.setsid()
    try: fcntl.ioctl(0,termios.TIOCSCTTY,0)
    except Exception: pass
p=subprocess.Popen([sh,'-i'],stdin=s,stdout=s,stderr=s,close_fds=True,env=env,cwd=env['HOME'],preexec_fn=_child)
os.close(s)
stop=threading.Event()
wlock=threading.Lock()
def handle(j):
    if j.get('stop'): stop.set()
    for inp in (j.get('inputs') or []):
        try:
            if isinstance(inp,dict):
                if inp.get('resize'): setsize(*inp['resize'][:2])
            else:
                with wlock: os.write(m,str(inp).encode('utf-8'))
        except Exception: pass
def input_loop():
    fails=0
    while not stop.is_set():
        try:
            handle(post({'wait':20},40)); fails=0
        except Exception:
            fails+=1
            if fails>10: stop.set()
            time.sleep(1)
threading.Thread(target=input_loop,daemon=True).start()
dec=codecs.getincrementaldecoder('utf-8')('replace')
hard_end=time.time()+12*3600
fails=0; out_n=0
try:
    while not stop.is_set() and time.time()<hard_end:
        out=''; eof=False
        if select.select([m],[],[],0.5)[0]:
            t_end=time.time()+0.015
            while True:
                try: ch=os.read(m,65536)
                except OSError: ch=b''
                if not ch: eof=True; break
                out+=dec.decode(ch)
                if len(out)>16000 or time.time()>t_end or not select.select([m],[],[],0.004)[0]: break
        exited=eof or p.poll() is not None
        if out or exited:
            out_n+=1
            try:
                handle(post({'output':out,'exited':exited,'out_n':out_n},15)); fails=0
            except Exception:
                fails+=1
                if fails>5: break
                time.sleep(0.5)
        if exited: break
finally:
    stop.set()
    try: p.terminate()
    except Exception: pass
    try: os.close(m)
    except Exception: pass
"""


def install_python_on_mac(data_dir: Path, agent_id: str, operator: str = "admin", group_id: str = "ugrp_admins") -> dict[str, Any]:
    """For a Mac enrolled before the installer set up python3: install Apple's Command Line Tools through the agent."""
    from z9_rmm_installers import _MACOS_PYTHON_SH
    ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_scripting")
    if not ok_p:
        return rmm_permission_error(err_p)
    with _STATE_LOCK:
        ag = _load_state(data_dir).get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        if str(ag.get("os") or "").lower() not in ("macos", "darwin"):
            return {"ok": False, "error": "Only for macOS endpoints."}
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error_key": "commonErrRemoteExecDisabled", "error": "Agent is in read_only_telemetry mode. Enable Remote Exec opt-in for this agent first."}
    res = dispatch_signed_command(
        data_dir,
        agent_id,
        script="Z9_PYTHON=clt\n" + _MACOS_PYTHON_SH,
        shell="bash",
        script_name="Install python3 (Apple Command Line Tools)",
        timeout_sec=1800,
        actor=operator,
        inject_sdk=False,
        log_as_script=True,
    )
    if not res.get("ok"):
        return _dispatch_refusal(res)
    cmd_id = _sent_cmd_id(res)
    _append_audit(data_dir, {"action": "python_install_queued", "agent_id": agent_id, "operator": operator, "cmd_id": cmd_id})
    return {"ok": True, "cmd_id": cmd_id}


def start_pty_session(
    data_dir: Path,
    agent_id: str,
    operator: str = "admin",
    group_id: str = "ugrp_admins",
    idle_timeout_sec: int = 300,
    shell: str = "",
) -> dict[str, Any]:
    ok_p, err_p = check_rmm_permission(data_dir, group_id, "rmm_scripting")
    if not ok_p:
        return rmm_permission_error(err_p)
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        os_l = str(ag.get("os") or "").lower()
        is_win = os_l.startswith("win")
        if not is_win and os_l not in ("linux", "macos", "darwin"):
            return {"ok": False, "error": f"The web terminal is for Windows, Linux and macOS endpoints (agent OS is '{os_l}')."}
        if agent_too_old_for_interactive(ag):
            return _agent_outdated_error(ag, "Web Terminal")
        if not (ag.get("capabilities") or {}).get("remote_exec"):
            return {"ok": False, "error_key": "commonErrRemoteExecDisabled", "error": "Agent is in read_only_telemetry mode. Enable Remote Exec opt-in for this agent first."}
        hostname = str(ag.get("hostname") or agent_id)
    idle_sec = max(60, min(1800, int(idle_timeout_sec or 300)))
    sid = "pty_" + secrets.token_hex(8)
    now_ts = time.time()
    sess = {
        "session_id": sid,
        "agent_id": agent_id,
        "hostname": hostname,
        "operator": str(operator or "admin")[:64],
        "group_id": group_id,
        "status": "active",
        "stop": False,
        "started_ts": now_ts,
        "last_activity_ts": now_ts,
        "operator_seen_ts": now_ts,
        "agent_seen_ts": 0.0,
        "os": "windows" if is_win else "",
        "idle_timeout_sec": idle_sec,
        "input_queue": [],
        "line_buf": "",
        "chunks": [],  # [{"seq": int, "data": str, "ts": float}]
        "next_seq": 1,
        "transcript": [],
        "data_dir": str(data_dir),
        "pw_prompt": False,
        "shell": ("powershell" if shell == "powershell" else "cmd") if is_win else "sh",
    }
    owner_key = z9_live_guests.add_owner(sess)
    with _PTY_LOCK:
        _PTY_SESSIONS[sid] = sess
    if is_win:
        # Windows: a ConPTY relay (cmd.exe or powershell.exe) in its own process; same agent-sync protocol.
        from z9_win_pty import build_windows_pty_launcher
        win_res = dispatch_signed_command(
            data_dir,
            agent_id,
            script=build_windows_pty_launcher(sid, sess["shell"]),
            shell="powershell",
            script_name=f"Web Terminal {sess['shell']} ({sid})",
            timeout_sec=60,
            actor=sess["operator"],
            inject_sdk=False,
        )
        if not win_res.get("ok"):
            with _PTY_LOCK:
                _PTY_SESSIONS.pop(sid, None)
            return _dispatch_refusal(win_res)
        with _PTY_LOCK:
            sess["launch_cmd_id"] = _sent_cmd_id(win_res)
        _slog.log_start(data_dir, sid, "pty", agent_id, hostname, sess["operator"], status="active")
        _append_audit(data_dir, {"action": "pty_session_started", "session_id": sid, "agent_id": agent_id, "hostname": hostname,
                                 "operator": sess["operator"], "idle_timeout_sec": idle_sec, "shell": sess["shell"]})
        return {"ok": True, "session_id": sid, "viewer": owner_key, "hostname": hostname, "idle_timeout_sec": idle_sec, "shell": sess["shell"]}
    # Dispatch the PTY relay to the Linux/macOS agent; it connects outbound to /pty/agent-sync.
    pty_py = _PTY_RELAY_PY.replace("__SID__", sid)
    import base64 as _b64
    b64_py = _b64.b64encode(pty_py.encode("utf-8")).decode("ascii")
    relay_sh = (
        "PY=''; "
        "for c in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /usr/bin/python3; do "
        "  if command -v \"$c\" >/dev/null 2>&1 && \"$c\" -c 'import pty' >/dev/null 2>&1; then PY=\"$c\"; break; fi; "
        "done; "
        "if [ -z \"$PY\" ]; then "
        "  if [ \"$(uname -s)\" = Darwin ]; then echo 'NO_PYTHON_MAC: the Web Terminal needs python3 on this Mac. Install the Command Line Tools (xcode-select --install) or Python from python.org, then try again.' >&2; "
        "  else echo 'NO_PYTHON: the Web Terminal needs python3 on this endpoint (for example: apt install python3), then try again.' >&2; fi; "
        "  exit 1; "
        "fi; "
        # No nohup: under launchd (the macOS agent) it fails with "can't detach from console". The relay
        # ignores SIGHUP itself, which is all nohup did.
        "LOG=\"$(mktemp /tmp/lannoc-pty.XXXXXX)\" || exit 1; "
        f"\"$PY\" -c \"import signal; signal.signal(signal.SIGHUP, signal.SIG_IGN); import base64; exec(base64.b64decode('{b64_py}').decode())\" </dev/null >\"$LOG\" 2>&1 & "
        # A relay that stops at once (no config access, no route to the server, ...) would leave the operator
        # waiting forever: report its log instead.
        "RP=$!; sleep 3; "
        "if ! kill -0 \"$RP\" 2>/dev/null; then echo 'RELAY_EXITED: the terminal relay stopped right after it started:' >&2; tail -n 15 \"$LOG\" >&2; rm -f \"$LOG\"; exit 1; fi; rm -f \"$LOG\"; "
        "echo \"PTY relay running with $PY (pid $RP)\""
    )
    dispatch_res = dispatch_signed_command(
        data_dir,
        agent_id,
        script=relay_sh,
        shell="bash",
        script_name=f"PTY Web Terminal ({sid})",
        timeout_sec=30,
        actor=sess["operator"],
        inject_sdk=False,
    )
    if not dispatch_res.get("ok"):
        with _PTY_LOCK:
            _PTY_SESSIONS.pop(sid, None)
        return _dispatch_refusal(dispatch_res)
    with _PTY_LOCK:
        sess["launch_cmd_id"] = _sent_cmd_id(dispatch_res)
    _slog.log_start(data_dir, sid, "pty", agent_id, hostname, sess["operator"], status="active")
    _append_audit(data_dir, {
        "action": "pty_session_started",
        "session_id": sid,
        "agent_id": agent_id,
        "hostname": hostname,
        "operator": sess["operator"],
        "idle_timeout_sec": idle_sec,
    })
    return {"ok": True, "session_id": sid, "viewer": owner_key, "hostname": hostname, "idle_timeout_sec": idle_sec}


_PTY_COND = threading.Condition(_PTY_LOCK)
_ANSI_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[()*+#%][0-9A-Za-z@]|[ -~])|\r")

# Keystrokes: drop escape sequences (arrow keys, ...) but keep \r, which is the Enter key.
_ANSI_INPUT_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[()*+#%][0-9A-Za-z@]|O.|[ -~])")


def _pty_session_live(s: dict[str, Any] | None) -> bool:
    if not s or s.get("stop") or s.get("status") != "active":
        return False
    if (time.time() - s["last_activity_ts"]) > s["idle_timeout_sec"]:
        s["stop"] = True
        s["status"] = "idle_timeout"
        _PTY_COND.notify_all()
        _pty_log_end(s)
        return False
    return True


def _pty_log_end(s: dict[str, Any]) -> None:
    s.setdefault("ended_ts", time.time())
    if s.get("logged_end") or not s.get("data_dir"):
        return
    s["logged_end"] = True
    cmds = sum(1 for ln in (s.get("transcript") or []) if str(ln).startswith("> "))
    _slog.log_update(Path(s["data_dir"]), s["session_id"], ended=True, status=s.get("status") or "ended", commands=cmds)


def _pty_record_input(s: dict[str, Any], txt: str) -> list[str]:
    """Keystrokes arrive one by one: rebuild whole command lines for the audit transcript."""
    buf = s.get("line_buf", "")
    typed_lines: list[str] = []
    for ch in _ANSI_INPUT_RE.sub("", txt):
        if ch in "\r\n":
            if buf.strip() or s.get("pw_prompt"):
                # Typed at a password prompt (sudo, ssh, ...): never store what was typed.
                line = "••••••••" if s.get("pw_prompt") else buf.strip()[:200]
                s["pw_prompt"] = False
                s["transcript"].append(f"> {line}")
                typed_lines.append(line)
            buf = ""
        elif ch in "\x7f\x08":
            buf = buf[:-1]
        elif ch == "\x15":  # Ctrl+U
            buf = ""
        elif ch >= " ":
            buf += ch
    s["line_buf"] = buf[-400:]
    s["transcript"] = s["transcript"][-200:]
    return typed_lines


def pty_operator_input(session_id: str, data_str: str, resize: Any = None) -> dict[str, Any]:
    txt = str(data_str or "")[:8192]
    size = None
    if isinstance(resize, dict):
        try:
            size = [max(5, min(200, int(resize.get("rows")))), max(20, min(400, int(resize.get("cols"))))]
        except (TypeError, ValueError):
            size = None
    if not txt and not size:
        return {"ok": False, "error": "Input data is required"}
    typed_lines: list[str] = []
    rec_dir: Path | None = None
    rec_started = 0.0
    with _PTY_LOCK:
        s = _PTY_SESSIONS.get(session_id)
        if not _pty_session_live(s):
            if s and s.get("status") == "idle_timeout":
                return {"ok": False, "error_key": "slogPtyIdle", "error": "PTY session expired due to inactivity"}
            return dict(SESSION_NOT_ACTIVE)
        if txt:
            s["last_activity_ts"] = time.time()
            s["input_queue"].append(txt)
            typed_lines = _pty_record_input(s, txt)
            if typed_lines and s.get("data_dir"):
                rec_dir = Path(s["data_dir"])
                rec_started = s["started_ts"]
        if size:
            s["input_queue"] = [i for i in s["input_queue"] if not isinstance(i, dict)]  # only the latest size matters
            s["input_queue"].append({"resize": size})
            s["size"] = size  # those who joined show the same lines
        _PTY_COND.notify_all()
    if rec_dir is not None:
        for line in typed_lines:
            _slog.rec_append(rec_dir, session_id, rec_started, typed=line)
    return {"ok": True, "queued": len(txt)}


def pty_agent_sync(data_dir: Path, agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """The relay on the endpoint: posts shell output, and long-polls (wait=N s) for keystrokes."""
    sid = str(body.get("session_id") or "").strip()
    if not sid:
        return {"ok": False, "error": "session_id required", "stop": True}
    try:
        wait = max(0.0, min(25.0, float(body.get("wait") or 0)))
    except (TypeError, ValueError):
        wait = 0.0
    rec_output: tuple[float, str] | None = None
    with _PTY_LOCK:
        s = _PTY_SESSIONS.get(sid)
        if not s or s.get("agent_id") != agent_id:
            return {"ok": False, "error": "PTY session not found", "stop": True}
        now_ts = s["agent_seen_ts"] = time.time()
        _pty_session_live(s)
        out_txt = str(body.get("output") or "")[:65536]
        out_n = body.get("out_n")
        if isinstance(out_n, int):  # the relay sends a piece again when the answer to it was lost
            if out_n <= s.get("out_n", 0):
                out_txt = ""
            else:
                s["out_n"] = out_n
        if out_txt:
            s["last_activity_ts"] = now_ts
            seq = s["next_seq"]
            s["next_seq"] = seq + 1
            s["chunks"].append({"seq": seq, "data": out_txt, "ts": now_ts})
            s["chunks"] = s["chunks"][-400:]
            if not s.get("rec_full"):
                rec_output = (s["started_ts"], out_txt)
            clean = _ANSI_RE.sub("", out_txt).strip()
            if clean:
                s["pw_prompt"] = _slog.looks_like_password_prompt(clean)
                s["transcript"].append(clean[:200])
                s["transcript"] = s["transcript"][-200:]
        if body.get("exited") and not s.get("stop"):
            s["stop"] = True
            s["status"] = "ended"
            _pty_log_end(s)
        if out_txt or body.get("exited"):
            _PTY_COND.notify_all()
        if wait and not s["input_queue"] and not s.get("stop"):
            _PTY_COND.wait_for(lambda: bool(s["input_queue"]) or bool(s.get("stop")), timeout=wait)
        inputs = list(s["input_queue"])
        s["input_queue"].clear()
        stop = bool(s.get("stop"))
        status = s["status"]
    if rec_output is not None:
        if not _slog.rec_append(data_dir, sid, rec_output[0], output=rec_output[1]):
            with _PTY_LOCK:
                s = _PTY_SESSIONS.get(sid)
                if s is not None:
                    s["rec_full"] = True
    return {"ok": True, "inputs": inputs, "stop": stop, "status": status}


def pty_operator_poll(session_id: str, since_seq: int = 0, wait: float = 0, viewer: str | None = None) -> dict[str, Any]:
    """Output since `since_seq`; with wait > 0 the call returns as soon as there is new output (long-poll)."""
    wait = max(0.0, min(25.0, float(wait or 0)))
    with _PTY_LOCK:
        s = _PTY_SESSIONS.get(session_id)
        if not s:
            return dict(SESSION_NOT_ACTIVE)
        why = z9_live_guests.refusal(s, viewer)
        if why:
            return why
        z9_live_guests.seen(s, viewer)
        about0 = (z9_live_guests.for_page(s, viewer), s.get("size"))
        _pty_session_live(s)
        if wait and (s["next_seq"] - 1) <= since_seq and not s["stop"]:
            _PTY_COND.wait_for(lambda: (s["next_seq"] - 1) > since_seq or bool(s["stop"]) or (z9_live_guests.for_page(s, viewer), s.get("size")) != about0, timeout=wait)
            why = z9_live_guests.refusal(s, viewer)  # sent out meanwhile
            if why:
                return why
            z9_live_guests.seen(s, viewer)
            _pty_session_live(s)
        elapsed_idle = time.time() - s["last_activity_ts"]
        chunks = [c for c in s["chunks"] if c["seq"] > since_seq]
        rem = max(0, int(s["idle_timeout_sec"] - elapsed_idle))
        return {
            "ok": True,
            "session_id": session_id,
            "status": s["status"],
            "stop": bool(s["stop"]),
            "error": s.get("error") or "",
            "idle_remaining_sec": rem,
            "chunks": chunks,
            "last_seq": s["next_seq"] - 1,
            "size": s.get("size"),
            **z9_live_guests.for_page(s, viewer),
        }


def stop_pty_session(data_dir: Path, session_id: str, actor: str = "admin", status: str = "ended") -> dict[str, Any]:
    with _PTY_LOCK:
        s = _PTY_SESSIONS.get(session_id)
        if not s:
            return {"ok": True, "stopped": False}
        s["stop"] = True
        if s.get("status") == "active":
            s["status"] = status
        _PTY_COND.notify_all()
        _pty_log_end(s)
        dur = round(time.time() - s["started_ts"], 1)
        transcript_tail = "\n".join(s.get("transcript") or [])[-2000:]
        meta = {
            "action": "pty_session_ended",
            "session_id": session_id,
            "agent_id": s["agent_id"],
            "hostname": s["hostname"],
            "operator": s["operator"],
            "duration_sec": dur,
            "transcript_lines": len(s.get("transcript") or []),
            "transcript_tail": transcript_tail,
        }
        cmd_id = str(s.get("launch_cmd_id") or "")
    _take_back_launch(data_dir, cmd_id, actor)
    _append_audit(data_dir, meta)
    return {"ok": True, "stopped": True, "duration_sec": dur, "transcript_lines": meta["transcript_lines"]}
