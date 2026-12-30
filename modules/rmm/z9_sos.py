"""Support with a PIN: Remote Desktop on a Windows computer or a Mac that has no agent.

The user opens /sos, starts a small program from there and reads a 6-digit PIN to the technician, who types it in the RMM
tab. The program is the agent with the address of this server and a one-time key: behind the last byte on Windows, in a file
of the app on a Mac (sos.rs). It installs nothing, asks the user before anything is shown and ends with the session.

macOS blocks an app that Apple has not checked until the user allows it, so on a Mac the technician can type the PIN before
the program runs, and gets the steps to read out.

Off unless an administrator turns it on: /sos needs no sign-in. A request is kept in memory only, for 15 minutes.
"""
from __future__ import annotations

import hashlib
import html
import io
import json
import re
import secrets
import ssl
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import z9_rmm_agent as _rmm
from z9_common import one_caller, plain_reason, read_json, write_json
from z9_page_text import html_lang, pick_lang, ui_text
from z9_rmm_remote_desktop import _rd_over, _RD_LOCK, _RD_SESSIONS, open_rd_session
from z9_rmm_store import _append_audit
from z9_standby_servers import SERVER_URL_RE

MIN_AGENT = (6, 0, 0)  # the first agent that can do this
VALID_SEC = 900
PROGRAM_GONE_SEC = 60
MAX_OPEN = 200
MAX_PER_CALLER = 10     # within VALID_SEC; an office shares one address
MAX_WRONG_PINS = 5      # of one technician, within WRONG_SEC
WRONG_SEC = 600
MAX_DOWNLOADS = 5
MAGIC = b"Z9SOS\x01\x00\x00"
# System: (key of the program in the release, file here, name of the download)
PROGRAMS = {"windows": ("windows-x86_64", "agent.exe", "Z9-Support.exe"), "macos": ("macos-support", "support-mac.zip", "Z9-Support.zip")}
# A file that macOS leaves out of the seal of a signed app, so writing it does not break the signature.
MAC_NOTE = "Z9 Support.app/Contents/Resources/en.lproj/locversion.plist"

_LOCK = threading.Lock()
_NEWS = threading.Condition(_LOCK)
_OPEN: dict[str, dict[str, Any]] = {}  # by key
_CALLS: dict[str, list[float]] = {}
_WRONG: dict[str, list[float]] = {}
_FETCH: dict[str, Any] = {"busy": False, "error": "", "tried": 0.0}


def enabled(data_dir: Path) -> bool:
    cfg = read_json(Path(data_dir) / "sos.json", {})
    return isinstance(cfg, dict) and bool(cfg.get("enabled"))


# --- The program -------------------------------------------------------------------------------------------------

def _version(text: str) -> tuple[int, ...]:
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def _wanted(data_dir: Path, system: str = "windows") -> tuple[str, dict[str, str]]:
    pol = _rmm.get_update_policy(data_dir)["policy"]
    return str(pol.get("target_version") or ""), dict((pol.get("binaries") or {}).get(PROGRAMS[system][0]) or {})


def _file(data_dir: Path, system: str = "windows") -> Path:
    return Path(data_dir) / "sos" / PROGRAMS[system][1]


def _kept(data_dir: Path, system: str = "windows") -> dict[str, Any]:
    path = _file(data_dir, system)
    info = read_json(path.with_suffix(".json"), {})
    return info if isinstance(info, dict) and path.is_file() else {}


def _has_sum(src: dict[str, str]) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{64}", src.get("sha256", "")))


def fetch_programs(data_dir: Path) -> None:
    """Both programs of the release the agents are updated to. The one for Macs can join a release later than the others."""
    pol = _rmm.get_update_policy(data_dir)["policy"]
    known = _version(str(pol.get("target_version") or "")) < MIN_AGENT or all(_has_sum(_wanted(data_dir, s)[1]) for s in PROGRAMS)
    # Asking GitHub also moves the agents to the newest version, so a version that somebody chose stays.
    if not pol.get("target_version") or pol.get("enabled", True) and not known:
        _rmm.fetch_github_agent_release(data_dir)
    failed = []
    for system in PROGRAMS:
        try:
            fetch_program(data_dir, system)
        except Exception as exc:
            failed.append(exc)
    if failed:
        raise failed[0]


def fetch_program(data_dir: Path, system: str = "windows") -> None:
    """Keeps a checked copy of one program."""
    version, src = _wanted(data_dir, system)
    if _version(version) < MIN_AGENT or not _has_sum(src) or _kept(data_dir, system).get("sha256") == src["sha256"]:
        return
    if not src.get("url", "").startswith("https://"):
        raise ValueError("The address of the program is not https.")
    with urllib.request.urlopen(urllib.request.Request(src["url"], headers={"User-Agent": "LAN-NOC-RMM/1.0"}), timeout=60) as r:
        raw = r.read(200_000_000)
    if hashlib.sha256(raw).hexdigest() != src["sha256"]:
        raise ValueError("The checksum of the downloaded program is wrong.")
    path = _file(data_dir, system)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(raw)
    tmp.replace(path)
    write_json(path.with_suffix(".json"), {"version": version, "sha256": src["sha256"]})


def tick(data_dir: Path, now: bool = False) -> None:
    """Once a minute: gets the program when there is a newer one. After a failure it waits ten minutes."""
    if not enabled(data_dir):
        return
    with _LOCK:
        if _FETCH["busy"] or (not now and time.time() - _FETCH["tried"] < 600):
            return
        _FETCH.update(busy=True, tried=time.time())

    def work() -> None:
        why = ""
        try:
            fetch_programs(data_dir)
        except Exception as exc:
            why = plain_reason(exc)
            print(f"[sos] The support program could not be fetched: {why}", flush=True)
        with _LOCK:
            _FETCH.update(busy=False, error=why)

    threading.Thread(target=work, name="z9-sos-program", daemon=True).start()


def program_state(data_dir: Path, system: str = "windows") -> dict[str, Any]:
    version, src = _wanted(data_dir, system)
    with _LOCK:
        busy, why = _FETCH["busy"], _FETCH["error"]
    kept = _kept(data_dir, system)
    old = bool(version) and _version(version) < MIN_AGENT
    state = "ready" if kept else "loading" if busy else "old" if old else "missing" if version and not _has_sum(src) else "failed" if why else "loading"
    return {"state": state, "version": str(kept.get("version") or version), "error": why}


def _with_address(program: bytes, info: dict[str, str]) -> bytes:
    note = json.dumps(info).encode()
    return program + note + len(note).to_bytes(8, "little") + MAGIC


def _app_with_address(archive: bytes, info: dict[str, str]) -> bytes:
    out = io.BytesIO(archive)
    with zipfile.ZipFile(out, "a") as z:
        z.writestr(MAC_NOTE, json.dumps(info))
    return out.getvalue()


# --- Requests ----------------------------------------------------------------------------------------------------

def _recent(book: dict[str, list[float]], who: str, within: float) -> list[float]:
    now = time.time()
    for k in [k for k, v in book.items() if not v or now - v[-1] > within]:
        del book[k]
    return [x for x in book.get(who, []) if now - x < within]


def _session(r: dict[str, Any]) -> dict[str, Any] | None:
    return _RD_SESSIONS.get(r["session_id"]) if r["session_id"] else None


def _state(r: dict[str, Any]) -> str:
    if r["stop"]:
        return "over"
    if r["session_id"]:
        s = _session(r)
        return "over" if not s or _rd_over(s) else "active" if s.get("status") == "active" else "asking"
    return "ready" if time.time() - r["seen"] < PROGRAM_GONE_SEC else "waiting"


def _clean() -> None:
    now = time.time()
    for key, r in list(_OPEN.items()):
        if now - r["created"] > VALID_SEC and _state(r) in ("over", "waiting", "ready"):
            del _OPEN[key]


def new_request(caller: str, server: str, pin_sha256: str, lang: str, system: str = "windows") -> dict[str, Any] | None:
    """A new request, or None when there are too many."""
    with _LOCK:
        _clean()
        mine = _recent(_CALLS, caller, VALID_SEC)
        if len(mine) >= MAX_PER_CALLER or len(_OPEN) >= MAX_OPEN:
            return None
        _CALLS[caller] = [*mine, time.time()]
        used = {r["pin"] for r in _OPEN.values()}
        pin = next(p for p in iter(lambda: f"{secrets.randbelow(10 ** 6):06d}", "") if p not in used)
        r = {"id": secrets.token_hex(6), "key": secrets.token_urlsafe(32), "pin": pin, "created": time.time(), "seen": 0.0, "host": "", "lang": lang, "system": system, "agreed": False,
             "server": server, "pin_sha256": pin_sha256, "session_id": "", "start": None, "given": False, "asks": 0, "stop": False, "downloads": 0}
        _OPEN[r["key"]] = r
        return r


def wait(key: str, host: str, sec: float = 20.0) -> dict[str, Any]:
    """The program asks whether it may start. It is answered at once when a technician has typed the PIN."""
    with _LOCK:
        r = _OPEN.get(key)
        if not r or time.time() - r["created"] > VALID_SEC and not r["session_id"]:
            return {"ok": True, "state": "over"}
        r["seen"] = time.time()
        r["host"] = re.sub(r"[^\w.\- ]", "", str(host or ""))[:64] or r["host"]
        if not r["asks"]:  # a second copy of the program is answered at once, so that it cannot hold connections
            r["asks"] = 1
            try:
                _NEWS.wait_for(lambda: r["start"] or r["stop"], timeout=sec)
            finally:
                r["asks"] = 0
        r["seen"] = time.time()
        if r["start"] and not r["given"] and _state(r) != "over":
            r["given"] = True
            return {"ok": True, "state": "start", **r["start"]}
        if r["given"]:
            # macOS closes the app and opens it again when the user allows the recording of the screen. It then goes on.
            if r["system"] == "macos" and _state(r) != "over":
                r["agreed"] = r["agreed"] or _state(r) == "active"
                return {"ok": True, "state": "start", "agreed": r["agreed"], **r["start"]}
            return {"ok": True, "state": "over"}
        return {"ok": True, "state": _state(r) if _state(r) == "over" else "waiting"}


def stop(data_dir: Path, key: str) -> None:
    with _LOCK:
        r = _OPEN.get(key)
        if not r:
            return
        r["stop"] = True
        sid = r["session_id"]
        _NEWS.notify_all()
    if sid:
        _rmm.stop_rd_session(data_dir, sid, actor="user")


def _refusal(data_dir: Path, group_id: str) -> dict[str, Any] | None:
    """Why this role may not use a PIN."""
    ok, why = _rmm.check_rmm_permission(data_dir, group_id, "rmm_remote_desktop")
    if not ok:
        return _rmm.rmm_permission_error(why)
    if _rmm.rmm_group_customer_scope(data_dir, group_id) is not None:
        return {"ok": False, "error_key": "sosErrScope", "error": "Your role or account is limited to some customers. A computer without an agent belongs to none, so you cannot use a PIN."}
    return None


def _by_pin(data_dir: Path, pin: str, operator: str, use: bool) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """The request with this PIN, or why there is none. `use`: the PIN is used up, and the program has to be running."""
    pin = re.sub(r"\D", "", str(pin or ""))
    with _LOCK:
        wrong = _recent(_WRONG, operator, WRONG_SEC)
        if len(wrong) >= MAX_WRONG_PINS:
            return None, {"ok": False, "error_key": "sosErrBusy", "error": "Too many tries. Try again in some minutes."}
        good = lambda x: _state(x) == "ready" or not use and x["system"] == "macos" and _state(x) == "waiting"  # noqa: E731
        r = next((x for x in _OPEN.values() if len(pin) == 6 and secrets.compare_digest(x["pin"], pin) and good(x)), None)
        if not r or time.time() - r["created"] > VALID_SEC:
            _WRONG[operator] = [*wrong, time.time()]
            r = None
        elif use:
            r["pin"] = ""  # good for one session
    if not r:
        _append_audit(data_dir, {"action": "sos_wrong_pin", "actor": operator})
        return None, {"ok": False, "error_key": "sosErrPin", "error": "No computer is waiting with this PIN. It is valid for 15 minutes, and only while the program is running there."}
    return r, {}


def look(data_dir: Path, pin: str, operator: str, group_id: str) -> dict[str, Any]:
    """What waits with this PIN: a Mac may still need the user's help before the program can start there."""
    if no := _refusal(data_dir, group_id):
        return no
    r, why = _by_pin(data_dir, pin, operator, use=False)
    return {"ok": True, "os": r["system"], "ready": _state(r) == "ready"} if r else why


def claim(data_dir: Path, pin: str, operator: str, reason: str, group_id: str) -> dict[str, Any]:
    """The technician has typed the PIN: starts the session, which first asks the user."""
    if no := _refusal(data_dir, group_id):
        return no
    r, why = _by_pin(data_dir, pin, operator, use=True)
    if not r:
        return why

    ready: dict[str, Any] = {}

    def launch(rec: dict[str, Any], token: str, ui: dict[str, str]) -> None:
        ready.update(session_id=rec["session_id"], token=token, operator=rec["operator"], reason=rec["reason"], ui=ui)

    res = open_rd_session(data_dir, agent_id=f"sos_{r['id']}", hostname=r["host"] or ("Mac" if r["system"] == "macos" else "PC"), operator=operator, reason=reason, group_id=group_id,
                          lang=r["lang"], require_consent=True, launch=launch, sos=True, os=r["system"])
    with _LOCK:
        r["session_id"], r["start"] = ready["session_id"], ready  # now that the session is there
        _NEWS.notify_all()
    return res


# --- The page ----------------------------------------------------------------------------------------------------

_TEXTS = {
    "title": ("sosTitle", "Get help from your support"),
    "warn": ("sosWarn", "Go on only if you know the person who helps you, or if you called them yourself. They will see your screen and can use your computer."),
    "begin": ("sosBegin", "Download the support program"),
    "open": ("sosOpen", "Open the downloaded file. If Windows warns you, choose “More info” and then “Run anyway”. Nothing is installed."),
    "pin": ("sosPin", "Read this PIN to your support:"),
    "ready": ("sosReady", "The program is running. Waiting for your support…"),
    "asking": ("sosAsking", "Your support is ready. Answer the question on your screen."),
    "active": ("sosActive", "Your support is connected."),
    "over": ("sosOver", "The session has ended, and the program deletes itself. Reload this page to start again."),
    "stop": ("sosStop", "End the session"),
    "windows": ("sosWindows", "This works only on a Mac or a computer with Windows."),
    "mac1": ("sosMac1", "Open the downloaded file, then “Z9 Support”. Nothing is installed."),
    "mac2": ("sosMac2", "macOS blocks it the first time. Close that message, and do not move the program to the Trash."),
    "mac3": ("rdNoPicGuide1", "Open the Apple menu > System Settings > Privacy & Security (on macOS 12 and older: System Preferences > Security & Privacy > Privacy)."),
    "mac4": ("sosMac3", "Scroll down to “Z9 Support”, click “Open Anyway” and confirm with the password of the Mac."),
    "macover": ("sosMacOver", "The session has ended. Move “Z9 Support” to the Trash. Reload this page to start again."),
    "busy": ("sosErrBusy", "Too many tries. Try again in some minutes."),
    "notready": ("sosErrProgram", "The support program is not ready yet. Try again later."),
    "lost": ("sosLost", "Z9 cannot be reached. Check the internet connection."),
}

_STYLE = """body{margin:0;background:#0b1120;color:#e2e8f0;font:16px/1.5 system-ui,sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh}
main{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:28px;width:min(460px,92vw);box-sizing:border-box}h1{margin:0 0 12px;font-size:22px}
p{margin:12px 0}ol{margin:12px 0;padding-left:22px}li{margin:6px 0}button{padding:12px 16px;border:0;border-radius:8px;background:#0284c7;color:#fff;font:inherit;font-weight:600;cursor:pointer;width:100%}
#stop{background:#334155}#pin{font-size:44px;font-weight:700;letter-spacing:.18em;text-align:center;margin:8px 0}[hidden]{display:none!important}"""

_SCRIPT = """(() => {
  const T = __TEXTS__, $ = (id) => document.getElementById(id);
  let key = "";
  const post = (path, body) => fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).then(async (r) => ({ status: r.status, ...(await r.json()) }));
  const mac = /Macintosh/i.test(navigator.userAgent) && navigator.maxTouchPoints < 2; // an iPad calls itself a Mac too
  const say = (text) => { $("say").textContent = text; };
  const over = () => { key = ""; $("run").hidden = $("stop").hidden = true; say(mac ? T.macover : T.over); };
  $(mac ? "win" : "mac").hidden = true;
  if (!mac && !/Windows/i.test(navigator.userAgent)) { $("begin").hidden = true; say(T.windows); }
  $("begin").addEventListener("click", async () => {
    $("begin").disabled = true;
    try {
      const r = await post("/api/sos/start", { origin: location.origin, system: mac ? "macos" : "windows" });
      if (!r.ok) { say(r.status === 429 ? T.busy : T.notready); $("begin").disabled = false; return; }
      key = r.key;
      $("pin").textContent = r.pin.slice(0, 3) + " " + r.pin.slice(3);
      $("begin").hidden = true;
      $("run").hidden = $("stop").hidden = false;
      say("");
      location.href = "/api/sos/program?key=" + encodeURIComponent(key);
      watch();
    } catch (_) { say(T.lost); $("begin").disabled = false; }
  });
  async function watch() {
    while (key) {
      await new Promise((r) => setTimeout(r, 2000));
      if (!key) return;
      try {
        const { state } = await post("/api/sos/status", { key });
        if (state === "over") { over(); return; }
        $("run").hidden = state === "asking" || state === "active";
        say(state === "waiting" ? "" : T[state]);
      } catch (_) { say(T.lost); }
    }
  }
  $("stop").addEventListener("click", async () => { const k = key; try { await post("/api/sos/stop", { key: k }); over(); } catch (_) { say(T.lost); } });
})();"""


def _page(lang: str) -> tuple[str, str]:
    """The page and the nonce of its script."""
    t = {k: ui_text(lang, key, fb) for k, (key, fb) in _TEXTS.items()}
    e = {k: html.escape(v) for k, v in t.items()}
    nonce = secrets.token_urlsafe(16)
    script = _SCRIPT.replace("__TEXTS__", json.dumps(t, ensure_ascii=False).replace("<", "\\u003c"))
    return (f"<!doctype html><html {html_lang(lang)}><head><meta charset='utf-8'/><meta name='viewport' content='width=device-width,initial-scale=1'/>"
            f"<meta name='robots' content='noindex'/><title>{e['title']}</title><style nonce='{nonce}'>{_STYLE}</style></head><body><main><h1>{e['title']}</h1><p>{e['warn']}</p>"
            f"<button id='begin'>{e['begin']}</button><div id='run' hidden><p id='win'>{e['open']}</p><ol id='mac'><li>{e['mac1']}</li><li>{e['mac2']}</li><li>{e['mac3']}</li><li>{e['mac4']}</li></ol><p>{e['pin']}</p><div id='pin'></div></div>"
            f"<p id='say' role='status'></p><button id='stop' hidden>{e['stop']}</button></main><script nonce='{nonce}'>{script}</script></body></html>"), nonce


def _off(req: Any) -> bool:
    if enabled(req.data_dir):
        return False
    req.send(404, {"ok": False, "error": "Not found"})
    return True


def _route_page(req: Any) -> None:
    """The page for the user who needs help."""
    if _off(req):
        return
    page, nonce = _page(pick_lang(str(req.headers.get("Accept-Language") or "")))
    req.send_bytes(200, "text/html; charset=utf-8", page.encode("utf-8"), {
        "Content-Security-Policy": f"default-src 'none'; connect-src 'self'; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})


def _own_address(req: Any, origin: str) -> str:
    """The address the page was opened with, which the program will use too. It has to name the host of this request."""
    host = urllib.parse.urlsplit(origin).netloc.lower() if SERVER_URL_RE.fullmatch(origin) else ""
    hosts = {str(req.headers.get("Host") or "").strip().lower(), *(h.strip().lower() for h in str(req.headers.get("X-Forwarded-Host") or "").split(","))}
    return origin.rstrip("/") if host and host in hosts else ""


def _route_start(req: Any) -> None:
    """The user asks for help: a PIN, and the key of the program."""
    if _off(req):
        return
    server = _own_address(req, str(req.body().get("origin") or ""))
    system = "macos" if req.body().get("system") == "macos" else "windows"
    if not server or not _kept(req.data_dir, system):
        req.send(503, {"ok": False, "error_key": "sosErrProgram", "error": "The support program is not ready yet. Try again later."})
        return
    pin = req.service("tls_manager").pin_info().get("spki_sha256", "") if isinstance(req.http.connection, ssl.SSLSocket) else ""
    r = new_request(one_caller(req.http.client_address[0]), server, pin, pick_lang(str(req.headers.get("Accept-Language") or "")), system)
    if not r:
        req.send(429, {"ok": False, "error_key": "sosErrBusy", "error": "Too many tries. Try again in some minutes."})
        return
    _append_audit(req.data_dir, {"action": "sos_requested", "sos_id": r["id"], "actor": "user", "ip": req.http.client_address[0]})
    req.send(200, {"ok": True, "key": r["key"], "pin": r["pin"], "valid_sec": VALID_SEC})


def _route_program(req: Any) -> None:
    """The support program for one request, with its key inside."""
    if _off(req):
        return
    with _LOCK:
        r = _OPEN.get(str(req.query("key")))
        ok = bool(r) and not r["session_id"] and not r["stop"] and r["downloads"] < MAX_DOWNLOADS
        if ok:
            r["downloads"] += 1
    if not ok or not _kept(req.data_dir, r["system"]):
        req.send(404, {"ok": False, "error": "Not found"})
        return
    info = {"server": r["server"], "key": r["key"], "pin_sha256": r["pin_sha256"], "title": ui_text(r["lang"], *_TEXTS["title"]), "lost": ui_text(r["lang"], *_TEXTS["lost"])}
    program = _file(req.data_dir, r["system"]).read_bytes()
    program = _app_with_address(program, info) if r["system"] == "macos" else _with_address(program, info)
    req.send_bytes(200, "application/zip" if r["system"] == "macos" else "application/octet-stream", program, {"Content-Disposition": f'attachment; filename="{PROGRAMS[r["system"]][2]}"'})


def _route_status(req: Any) -> None:
    """How far the request of this page is."""
    with _LOCK:
        r = _OPEN.get(str(req.body().get("key") or ""))
        state = _state(r) if r else "over"
    req.send(200, {"ok": True, "state": state})


def _route_wait(req: Any) -> None:
    """The support program waits here for the technician."""
    body = req.body()
    req.send(200, wait(str(body.get("key") or ""), str(body.get("host") or "")))


def _route_stop(req: Any) -> None:
    """The user ends the session from the page."""
    stop(req.data_dir, str(req.body().get("key") or ""))
    req.send(200, {"ok": True})


def _route_claim(req: Any) -> None:
    """Starts Remote Desktop on the computer that waits with this PIN."""
    from z9_rmm_session_routes import _step_up
    body = req.body()
    ok, stp = _step_up(req, body, "Confirm with your PIN or password, a passkey or single sign-on before starting Remote Desktop.")
    if not ok:
        return
    if not enabled(req.data_dir):
        req.send(403, {"ok": False, "error_key": "sosErrOff", "error": "Support with a PIN is turned off in the settings."})
        return
    req.send_result(claim(req.data_dir, str(body.get("pin") or ""), req.actor(stp), str(body.get("reason") or ""), req.group()), fail_status=403)


def _route_look(req: Any) -> None:
    """Whether the program is running on the computer with this PIN, and what system it has."""
    if not enabled(req.data_dir):
        req.send(403, {"ok": False, "error_key": "sosErrOff", "error": "Support with a PIN is turned off in the settings."})
        return
    req.send_result(look(req.data_dir, str(req.body().get("pin") or ""), req.actor(), req.group()), fail_status=403)


def _route_config(req: Any) -> None:
    req.send(200, {"ok": True, "enabled": enabled(req.data_dir), "programs": {s: program_state(req.data_dir, s) for s in PROGRAMS}})


def _route_config_save(req: Any) -> None:
    """Turns support with a PIN on or off."""
    on = bool(req.body().get("enabled"))
    write_json(Path(req.data_dir) / "sos.json", {"enabled": on})
    _append_audit(req.data_dir, {"action": "sos_settings", "enabled": on, "actor": req.actor()})
    tick(req.data_dir, now=True)
    _route_config(req)


_R = "/api/v56/rmm-agent/sos/"
ROUTES = [
    ("GET",  "/sos",             _route_page,        "remote_desktop"),
    ("GET",  "/api/sos/program", _route_program,     "remote_desktop"),
    ("POST", "/api/sos/start",   _route_start,       "remote_desktop"),
    ("POST", "/api/sos/status",  _route_status,      "remote_desktop"),
    ("POST", "/api/sos/wait",    _route_wait,        "remote_desktop"),
    ("POST", "/api/sos/stop",    _route_stop,        "remote_desktop"),
    ("GET",  _R + "config",      _route_config,      "remote_desktop"),
    ("POST", _R + "config",      _route_config_save, "remote_desktop"),
    ("POST", _R + "look",        _route_look,        "remote_desktop"),
    ("POST", _R + "start",       _route_claim,       "remote_desktop"),
]
