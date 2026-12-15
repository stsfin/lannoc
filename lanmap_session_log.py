"""Session log for RMM: who did what on which endpoint, and when.

* Web Terminal (PTY) sessions: start, end, duration and a recording of the terminal output (plus the command
  lines typed, with lines typed at a password prompt masked) that can be played back.
* Manual script runs (single endpoint or a whole group): who ran which script, its output and exit code.
* Remote Desktop: who connected to which endpoint, when, for how long, and whether the user had to consent.

The index lives in session_log.json (newest MAX_ENTRIES entries); terminal recordings are JSON-lines files in
session_recordings/<session_id>.jsonl, each line {"t": seconds since start, "o": output} or {"t", "i": command}.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any

from lanmap_common import read_json as load_json_file, write_json as atomic_write_json

MAX_ENTRIES = 2000
MAX_RECORDING_BYTES = 5 * 1024 * 1024
MAX_RECORDINGS = 300
KINDS = ("pty", "script", "rd")

_LOCK = threading.RLock()
_FULL: set[str] = set()  # recordings that reached MAX_RECORDING_BYTES
_SAFE_ID = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")


def _index_path(data_dir: Path) -> Path:
    return Path(data_dir) / "session_log.json"


def _rec_dir(data_dir: Path) -> Path:
    return Path(data_dir) / "session_recordings"


def _rec_path(data_dir: Path, entry_id: str) -> Path | None:
    if not _SAFE_ID.match(entry_id or ""):
        return None
    return _rec_dir(data_dir) / f"{entry_id}.jsonl"


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _load(data_dir: Path) -> list[dict[str, Any]]:
    raw = load_json_file(_index_path(data_dir), {"entries": []})
    items = raw.get("entries") if isinstance(raw, dict) else None
    return [e for e in (items or []) if isinstance(e, dict)]


def _save(data_dir: Path, entries: list[dict[str, Any]]) -> None:
    if len(entries) > MAX_ENTRIES:
        for old in entries[:-MAX_ENTRIES]:
            p = _rec_path(data_dir, str(old.get("id") or ""))
            if p and p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
        entries = entries[-MAX_ENTRIES:]
    atomic_write_json(_index_path(data_dir), {"entries": entries})


def log_start(data_dir: Path, entry_id: str, kind: str, agent_id: str, hostname: str, operator: str, **extra: Any) -> None:
    if kind not in KINDS or not entry_id:
        return
    now = time.time()
    rec = {
        "id": entry_id,
        "kind": kind,
        "agent_id": agent_id,
        "hostname": hostname,
        "operator": (operator or "admin")[:64],
        "started_ts": now,
        "started_at": _iso(now),
        "status": extra.pop("status", "started"),
    }
    rec.update({k: v for k, v in extra.items() if v is not None})
    with _LOCK:
        entries = _load(data_dir)
        entries.append(rec)
        _save(data_dir, entries)
    if kind == "pty":
        _prune_recordings(data_dir)


def log_update(data_dir: Path, entry_id: str, ended: bool = False, **fields: Any) -> bool:
    """Update an entry; with ended=True also stamp the end time and duration (once)."""
    with _LOCK:
        entries = _load(data_dir)
        for e in reversed(entries):
            if e.get("id") == entry_id:
                if ended and e.get("ended_ts"):
                    return True  # the first end wins (e.g. "denied" is not overwritten by a later stop)
                e.update({k: v for k, v in fields.items() if v is not None})
                if ended and not e.get("ended_ts"):
                    now = time.time()
                    e["ended_ts"] = now
                    e["ended_at"] = _iso(now)
                    e["duration_sec"] = round(now - float(e.get("started_ts") or now), 1)
                _save(data_dir, entries)
                return True
    return False


def rec_append(data_dir: Path, entry_id: str, started_ts: float, output: str = "", typed: str = "") -> bool:
    """Append terminal output (or a typed command line) to a recording. False once the recording is full."""
    p = _rec_path(data_dir, entry_id)
    if not p or not (output or typed):
        return True
    line: dict[str, Any] = {"t": round(max(0.0, time.time() - float(started_ts or time.time())), 2)}
    if output:
        line["o"] = output
    else:
        line["i"] = typed
    data = json.dumps(line, ensure_ascii=False) + "\n"
    with _LOCK:
        if entry_id in _FULL:
            return False
        p.parent.mkdir(parents=True, exist_ok=True)
        size = p.stat().st_size if p.exists() else 0
        with p.open("a", encoding="utf-8") as f:
            if size + len(data.encode("utf-8")) > MAX_RECORDING_BYTES:
                f.write(json.dumps({"t": line["t"], "truncated": True}) + "\n")
                _FULL.add(entry_id)
                return False
            f.write(data)
    return True


def _prune_recordings(data_dir: Path) -> None:
    d = _rec_dir(data_dir)
    if not d.is_dir():
        return
    files = sorted(d.glob("*.jsonl"), key=lambda f: f.stat().st_mtime)
    for f in files[:-MAX_RECORDINGS]:
        try:
            f.unlink()
        except OSError:
            pass


def list_entries(data_dir: Path, kind: str = "", agent_id: str = "", query: str = "", page: int = 1, per_page: int = 25) -> dict[str, Any]:
    with _LOCK:
        entries = _load(data_dir)
    q = (query or "").strip().lower()
    out = []
    for e in reversed(entries):
        if kind and e.get("kind") != kind:
            continue
        if agent_id and e.get("agent_id") != agent_id:
            continue
        if q and q not in " ".join(str(e.get(k) or "") for k in ("hostname", "operator", "agent_id", "script_name", "reason", "status")).lower():
            continue
        out.append(e)
    per_page = max(1, min(int(per_page or 25), 100))
    pages = max(1, (len(out) + per_page - 1) // per_page)
    page = max(1, min(int(page or 1), pages))
    light = []
    for e in out[(page - 1) * per_page: page * per_page]:
        item = {k: v for k, v in e.items() if k not in ("script", "stdout", "stderr")}
        if e.get("kind") == "pty":
            p = _rec_path(data_dir, str(e.get("id") or ""))
            item["has_recording"] = bool(p and p.exists())
        light.append(item)
    return {"ok": True, "entries": light, "page": page, "pages": pages, "total": len(out)}


def get_entry(data_dir: Path, entry_id: str) -> dict[str, Any]:
    with _LOCK:
        entry = next((e for e in reversed(_load(data_dir)) if e.get("id") == entry_id), None)
    if not entry:
        return {"ok": False, "error": "Session not found"}
    res: dict[str, Any] = {"ok": True, "entry": entry}
    if entry.get("kind") == "pty":
        p = _rec_path(data_dir, entry_id)
        frames: list[dict[str, Any]] = []
        if p and p.exists():
            with p.open("r", encoding="utf-8", errors="replace") as f:
                for ln in f:
                    ln = ln.strip()
                    if not ln:
                        continue
                    try:
                        frames.append(json.loads(ln))
                    except ValueError:
                        continue
        res["recording"] = frames
    return res


_PW_PROMPT = re.compile(r"(password|passphrase|passwort|wachtwoord|salasana|mot de passe|contrase(?:n|ñ)a|senha|пароль|heslo|hasło|jelszó|lösenord|adgangskode|passord|pin)[^\n]{0,40}:\s*$", re.I)


def looks_like_password_prompt(clean_output: str) -> bool:
    last = (clean_output or "").rstrip("\n").splitlines()[-1:] or [""]
    return bool(_PW_PROMPT.search(last[0]))
