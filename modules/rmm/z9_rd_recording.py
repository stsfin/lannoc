"""Recordings of Remote Desktop sessions: off unless an administrator turns them on, then of every session.

Once a second the server writes down what has changed in the picture since the last time, so a still screen takes no space.
Every half minute it writes the whole picture, where playback can begin. A recorded session gets its picture as images
through this server: no video and no direct connection (WebRTC), which the server could not keep.

session_recordings/<session_id>.rdrec: JSON lines {"t": seconds, "w", "h", "f": whole JPEG, "tiles": [...]}
session_recordings/<session_id>.rdidx: "<seconds> <offset>" of each whole picture, and "end <seconds>" when it is over
"""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

import z9_session_log as _slog
from z9_common import read_json, write_json
from z9_rmm_store import _append_audit

EVERY_SEC = 1.0
WHOLE_EVERY_SEC = 30.0
MIN_FREE_BYTES = 1024 ** 3
PART_SEC = 60.0
PART_BYTES = 6_000_000
_LOCK = threading.RLock()
_RUNNING: set[str] = set()


def get_config(data_dir: Path) -> dict[str, Any]:
    cfg = read_json(Path(data_dir) / "rd_recording.json", {})
    cfg = cfg if isinstance(cfg, dict) else {}
    return {"enabled": bool(cfg.get("enabled")), "keepDays": int(cfg.get("keepDays") or 30), "maxGb": int(cfg.get("maxGb") or 10)}


def set_config(data_dir: Path, body: dict[str, Any], actor: str) -> dict[str, Any]:
    try:
        cfg = {"enabled": bool(body.get("enabled")), "keepDays": int(body.get("keepDays") or 30), "maxGb": int(body.get("maxGb") or 10)}
    except (TypeError, ValueError):
        cfg = {"keepDays": 0, "maxGb": 0}
    if not 1 <= cfg["keepDays"] <= 3650 or not 1 <= cfg["maxGb"] <= 10000:
        return {"ok": False, "error_key": "rdRecErrNumbers", "error": "Days: 1 to 3650. Space: 1 to 10000 GB."}
    write_json(Path(data_dir) / "rd_recording.json", cfg)
    _append_audit(data_dir, {"action": "rd_recording_settings", "actor": actor, **cfg})
    prune(data_dir)
    return {"ok": True, **cfg}


def _dir(data_dir: Path) -> Path:
    return Path(data_dir) / "session_recordings"


def _file(data_dir: Path, session_id: str) -> Path | None:
    return _dir(data_dir) / f"{session_id}.rdrec" if _slog._SAFE_ID.match(session_id or "") else None


def has_recording(data_dir: Path, session_id: str) -> bool:
    p = _file(data_dir, session_id)
    return bool(p and p.is_file())


def _remove(path: Path) -> None:
    path.unlink(missing_ok=True)
    path.with_suffix(".rdidx").unlink(missing_ok=True)


def forget(data_dir: Path, session_id: str) -> None:
    p = _file(data_dir, session_id)
    if p:
        _remove(p)


def prune(data_dir: Path, now: float | None = None) -> bool:
    """Deletes recordings that are too old, and the oldest ones when all of them take too much space. False when there is
    still no room: the sessions recorded now take it all, or the disk of the server is nearly full."""
    folder, cfg = _dir(data_dir), get_config(data_dir)
    if not folder.is_dir():
        return True
    now = time.time() if now is None else now
    with _LOCK:
        rows = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in folder.glob("*.rdrec")), key=lambda r: r[0])
        total = sum(r[1] for r in rows)
        limit = cfg["maxGb"] * 1024 ** 3
        for mtime, size, path in rows:
            if path.stem in _RUNNING or (now - mtime <= cfg["keepDays"] * 86400 and total <= limit):
                continue
            _remove(path)
            total -= size
        return total <= limit and shutil.disk_usage(folder).free >= MIN_FREE_BYTES


def _changes(s: dict[str, Any], since: int) -> dict[str, Any]:
    """What a page with the picture number `since` does not have yet. Call under the lock of the sessions."""
    parts = s["tiles"] if isinstance(s.get("tiles"), dict) else {}
    out: dict[str, Any] = {"w": int(s.get("out_width") or s.get("width") or 0), "h": int(s.get("out_height") or s.get("height") or 0)}
    if s.get("frame_b64") and int(s.get("base_seq") or 0) > since:
        out["f"] = s["frame_b64"]
    tiles = [tl for n, tl in parts.values() if n > since]
    if tiles:
        out["tiles"] = tiles
    return out


class _Recorder:
    def __init__(self, data_dir: Path, session: dict[str, Any], lock: Any) -> None:
        self.data_dir, self.s, self.lock = Path(data_dir), session, lock
        self.sid = str(session["session_id"])
        self.path = _file(self.data_dir, self.sid)
        self.began, self.seq, self.whole_at, self.t = time.time(), -1, -WHOLE_EVERY_SEC, 0.0

    def _append(self, path: Path, data: bytes) -> int:
        """Where the data begins in the file. Only the user of the server can read it."""
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0), 0o600)
        with os.fdopen(fd, "ab") as f:
            at = f.seek(0, os.SEEK_END)
            f.write(data)
        return at

    def step(self) -> None:
        t = round(time.time() - self.began, 1)
        with self.lock:
            seq = int(self.s.get("frame_seq") or 0)
            if seq == self.seq:
                return
            whole = t - self.whole_at >= WHOLE_EVERY_SEC
            row = _changes(self.s, -1 if whole else self.seq)
        if "f" not in row and "tiles" not in row:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        at = self._append(self.path, json.dumps({"t": t, **row}).encode() + b"\n")
        if "f" in row and whole:
            self._append(self.path.with_suffix(".rdidx"), f"{t} {at}\n".encode())
            self.whole_at = t
        self.seq, self.t = seq, t

    def run(self) -> None:
        checked, why = time.monotonic(), ""
        try:
            while not why and not (self.s.get("stop") or self.s.get("ended_ts")):
                self.step()
                if time.monotonic() - checked > 60:
                    checked = time.monotonic()
                    why = "" if prune(self.data_dir) else "full"
                time.sleep(EVERY_SEC)
            if not why:
                self.step()
        except OSError as exc:
            why = "failed"
            print(f"[rd-recording] {self.sid}: {exc}", flush=True)
        finally:
            with _LOCK:
                _RUNNING.discard(self.sid)
        if why:  # the session goes on, and its entry says that the recording does not show all of it
            _slog.log_update(self.data_dir, self.sid, recording_stopped=why)
            self.s["recording"] = False
        if has_recording(self.data_dir, self.sid):
            end = self.t if why else round(time.time() - self.began, 1)
            self._append(self.path.with_suffix(".rdidx"), f"end {end}\n".encode())


def begin(data_dir: Path, session: dict[str, Any], lock: Any) -> None:
    """The user has agreed: records until the session is over."""
    with _LOCK:
        if session["session_id"] in _RUNNING:
            return
        _RUNNING.add(session["session_id"])
    if not prune(data_dir):
        with _LOCK:
            _RUNNING.discard(session["session_id"])
        session["recording"] = False
        _slog.log_update(data_dir, session["session_id"], recording_stopped="full")
        return
    threading.Thread(target=_Recorder(data_dir, session, lock).run, name="z9-rd-recording", daemon=True).start()


def read_part(data_dir: Path, session_id: str, at: float = 0.0) -> dict[str, Any]:
    """The pictures from the last whole one before `at`, for about a minute. next: where the following part begins, or None."""
    p = _file(data_dir, session_id)
    if not p or not p.is_file():
        return {"ok": False, "error_key": "slogErrNoRec", "error": "No recording was kept for this session."}
    idx = p.with_suffix(".rdidx")
    marks: list[tuple[float, int]] = []
    total = 0.0
    for line in idx.read_text(encoding="ascii").splitlines() if idx.is_file() else []:
        first, _, second = line.partition(" ")
        if first == "end":
            total = float(second)
        elif second:
            marks.append((float(first), int(second)))
    if not marks:
        return {"ok": False, "error_key": "slogErrNoRec", "error": "No recording was kept for this session."}
    k = max((i for i, m in enumerate(marks) if m[0] <= at), default=0)
    stop = k + 1
    while stop < len(marks) and marks[stop][0] - marks[k][0] < PART_SEC and marks[stop][1] - marks[k][1] < PART_BYTES:
        stop += 1
    frames = []
    with p.open("rb") as f:
        f.seek(marks[k][1])
        data = f.read(marks[stop][1] - marks[k][1]) if stop < len(marks) else f.read()
    for raw in data.split(b"\n"):
        try:
            frames.append(json.loads(raw)) if raw else None
        except ValueError:  # the line that is being written now
            break
    return {"ok": True, "frames": frames, "total": max(total, marks[-1][0], frames[-1]["t"] if frames else 0),
            "next": marks[stop][0] if stop < len(marks) else None}


def _route_config(req: Any) -> None:
    req.send(200, {"ok": True, **get_config(req.data_dir)})


def _route_config_save(req: Any) -> None:
    """Whether Remote Desktop sessions are recorded, for how many days and in how much space."""
    req.send_result(set_config(req.data_dir, req.body(), req.actor()))


def _route_part(req: Any) -> None:
    """About a minute of a recorded Remote Desktop session."""
    from z9_rmm_endpoint_tools import allowed
    if not allowed(req, "rmm_agent_admin"):
        return
    sid = str(req.query("id")).strip()
    seen = _slog.get_entry(req.data_dir, sid)
    if not seen.get("ok"):
        req.send(404, seen)
        return
    if not allowed(req, "rmm_agent_admin", [str(seen["entry"].get("agent_id") or "")]):
        return
    try:
        at = max(0.0, float(req.query("t", "0") or 0))
    except ValueError:
        at = 0.0
    if at == 0:
        _append_audit(req.data_dir, {"action": "rd_recording_watched", "session_id": sid, "agent_id": seen["entry"].get("agent_id"), "actor": req.actor()})
    req.send_result(read_part(req.data_dir, sid, at), fail_status=404)


_R = "/api/v56/rmm-agent/"
ROUTES = [
    ("GET",  _R + "rd/recording-config", _route_config,      "remote_desktop"),
    ("POST", _R + "rd/recording-config", _route_config_save, "remote_desktop"),
    ("GET",  _R + "session-log/recording", _route_part,      "rmm"),
]
