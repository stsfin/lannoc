"""Shutdown sequences: switch hosts off one after another over SSH or a webhook, by hand or when a UPS runs low.

A live run takes as long as its waits, so it runs in the background and writes each step to the sequence ("lastRun").
A sequence starts by itself only with "autoRun" on: its UPS (a NUT server) must be on battery and at or below the limit.
It then runs once, and is ready again when the UPS is back on mains.
"""
from __future__ import annotations

import json
import threading
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable

from lannoc_common import kept_url, now_iso, read_json, url_without_secrets, write_json

_LOCK = threading.Lock()
_RUNNING: set[str] = set()
_UPS_EVERY_SEC = 60
_wait = threading.Event().wait  # the pause between steps; the tests replace it


def _file(data_dir: Path) -> Path:
    return Path(data_dir) / "v45_shutdown_seqs.json"


def _load(data_dir: Path) -> list[dict[str, Any]]:
    seqs = read_json(_file(data_dir), [])
    return [s for s in seqs if isinstance(s, dict)] if isinstance(seqs, list) else []


def _change(data_dir: Path, seq_id: str, **fields: Any) -> None:
    with _LOCK:
        seqs = _load(data_dir)
        for s in seqs:
            if s.get("id") == seq_id:
                s.update(fields)
        write_json(_file(data_dir), seqs)


def _shown(seq: dict[str, Any]) -> dict[str, Any]:
    steps = [{**st, "webhookUrl": url_without_secrets(st.get("webhookUrl"))} for st in seq.get("steps") or []]
    return {**seq, "steps": steps, "running": seq.get("id") in _RUNNING}


def list_shutdown_seqs(data_dir: Path) -> dict[str, Any]:
    return {"ok": True, "sequences": [_shown(s) for s in _load(data_dir)]}


def save_shutdown_seq(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()
    if not name:
        return {"ok": False, "error_key": "errFillFields", "error": "Sequence name is required"}
    steps_in = [st for st in payload.get("steps") or [] if isinstance(st, dict)]
    if not steps_in:
        return {"ok": False, "error_key": "errFillFields", "error": "At least one shutdown step is required"}
    auto = bool(payload.get("autoRun", False))
    ups_host = str(payload.get("upsHost") or "").strip()
    if auto and not ups_host:
        return {"ok": False, "error_key": "v45SdUpsHost", "error": "UPS address (NUT server)"}
    sid = str(payload.get("id") or "").strip() or f"sd-{uuid.uuid4().hex[:8]}"
    with _LOCK:
        seqs = _load(data_dir)
        prev = next((s for s in seqs if s.get("id") == sid), {})
        old_steps = prev.get("steps") or []
        clean = []
        for i, st in enumerate(steps_in[:30]):
            # A step may have moved: "was" is its place in the saved sequence, where its webhook address is with the secret.
            was = st.get("was") if isinstance(st.get("was"), int) else i
            old = old_steps[was] if 0 <= was < len(old_steps) else {}
            clean.append({
                "label": str(st.get("label") or st.get("host") or f"#{i + 1}").strip()[:80],
                "method": "webhook" if str(st.get("method") or "").strip().lower() == "webhook" else "ssh",
                "host": str(st.get("host") or "").strip(),
                "user": str(st.get("user") or "root").strip(),
                "keyId": str(st.get("keyId") or "").strip(),
                "command": str(st.get("command") or "sudo shutdown -h now").strip()[:240],
                "webhookUrl": kept_url(st.get("webhookUrl"), old.get("webhookUrl")),
                "delaySec": max(0, min(600, int(st.get("delaySec") or 0))),
            })
        entry = {
            "id": sid,
            "name": name[:80],
            "upsThresholdPct": max(5, min(90, int(payload.get("upsThresholdPct") or 20))),
            "autoRun": auto,
            "upsHost": ups_host,
            "upsName": str(payload.get("upsName") or prev.get("upsName") or "ups").strip()[:40],
            "steps": clean,
            "updatedAt": now_iso(),
            "lastRun": prev.get("lastRun"),
        }
        write_json(_file(data_dir), [s for s in seqs if s.get("id") != sid] + [entry])
    return {"ok": True, "sequence": _shown(entry)}


def delete_shutdown_seq(data_dir: Path, seq_id: str) -> dict[str, Any]:
    with _LOCK:
        seqs = _load(data_dir)
        left = [s for s in seqs if s.get("id") != seq_id]
        write_json(_file(data_dir), left)
    return {"ok": True, "deleted": len(seqs) - len(left)}


def _run_step(data_dir: Path, seq_name: str, st: dict[str, Any]) -> tuple[bool, str]:
    if st.get("method") == "webhook":
        body = json.dumps({"event": "lan_noc_graceful_shutdown", "sequence": seq_name, "step": st.get("label")}).encode("utf-8")
        req = urllib.request.Request(st["webhookUrl"], data=body, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=8) as resp:
            return True, f"HTTP {resp.status}"
    from lannoc_remote_console import run_remote_script
    host, command = st.get("host") or "", st.get("command") or "sudo shutdown -h now"
    # Not the 3 minutes of other scripts: on battery one host that hangs must not hold up the next
    who = {"user": st.get("user") or "root", "key_id": st.get("keyId") or "", "timeout": 25}
    res = run_remote_script(data_dir, host, command, **who)
    if not res.get("ok") and "'bash'" in str(res.get("stderr") or ""):  # a Windows server without bash: nothing has run yet
        res = run_remote_script(data_dir, host, command, mode="powershell_ssh", **who)
    said = (res.get("stderr") or res.get("stdout") or "").strip()
    # The host may close the connection before the command has answered: it is going down, as asked.
    gone = res.get("exitCode") == 255 and "closed by remote host" in said.lower()
    return bool(res.get("ok") or gone), (said or f"exit {res.get('exitCode')}")[-200:]


def _run_live(data_dir: Path, seq: dict[str, Any], reason: str) -> None:
    run: dict[str, Any] = {"startedAt": now_iso(), "finishedAt": "", "reason": reason, "steps": []}
    _change(data_dir, seq["id"], lastRun=run)
    try:
        for idx, st in enumerate(seq.get("steps") or [], start=1):
            if st.get("delaySec"):
                _wait(int(st["delaySec"]))
            try:
                ok, detail = _run_step(data_dir, seq["name"], st)
            except Exception as exc:  # one host that does not answer must not keep the others running
                ok, detail = False, str(exc)[:200]
            run["steps"].append({"step": idx, "label": st.get("label") or st.get("host"), "status": "ok" if ok else "error", "detail": detail})
            _change(data_dir, seq["id"], lastRun=run)
    finally:
        run["finishedAt"] = now_iso()
        _change(data_dir, seq["id"], lastRun=run)
        _RUNNING.discard(seq["id"])


def run_shutdown_seq(data_dir: Path, seq_id: str, dry_run: bool = True, reason: str = "manual") -> dict[str, Any]:
    """A dry run lists the steps; a live run starts in the background, and the list shows how it goes."""
    seq = next((s for s in _load(data_dir) if s.get("id") == seq_id), None)
    if not seq:
        return {"ok": False, "error": "Shutdown sequence not found"}
    if dry_run:
        steps = []
        for idx, st in enumerate(seq.get("steps") or [], start=1):
            what = f"POST {url_without_secrets(st.get('webhookUrl'))}" if st.get("method") == "webhook" else f"ssh {st.get('user') or 'root'}@{st.get('host')}: {st.get('command')}"
            steps.append({"step": idx, "label": st.get("label") or st.get("host"), "status": "dry-run", "detail": f"+{int(st.get('delaySec') or 0)} s · {what}"})
        return {"ok": True, "sequence": seq["name"], "dryRun": True, "steps": steps}
    with _LOCK:
        if seq_id in _RUNNING:
            return {"ok": False, "error_key": "v40MaintRunning", "error": "running"}
        _RUNNING.add(seq_id)
    threading.Thread(target=_run_live, args=(Path(data_dir), seq, reason), daemon=True, name="shutdown-seq").start()
    return {"ok": True, "sequence": seq["name"], "dryRun": False, "started": True}


def check_ups(data_dir: Path, notify: Callable[..., Any] | None = None, read: Callable[..., dict[str, Any]] | None = None) -> list[str]:
    """Reads the UPS of each armed sequence and starts those whose UPS is on battery and low. Returns the started ids."""
    from lannoc_ups import fetch_nut_ups
    started: list[str] = []
    for seq in _load(data_dir):
        if not (seq.get("autoRun") and seq.get("upsHost")):
            continue
        try:
            u = (read or fetch_nut_ups)(seq["upsHost"], 3493, seq.get("upsName") or "ups")
        except Exception as exc:
            u = {"ok": False, "error": str(exc)[:160]}
        state = str(u.get("status") or "").upper().split()
        charge = u.get("chargePct")
        on_battery = "OB" in state
        low = on_battery and ("LB" in state or (charge is not None and charge <= seq["upsThresholdPct"]))
        fields: dict[str, Any] = {"ups": {"checkedAt": now_iso(), "status": " ".join(state), "chargePct": charge, "error": "" if u.get("ok") else str(u.get("error") or "")}}
        if u.get("ok") and state and not on_battery:
            fields["firedAt"] = ""
        if low and not seq.get("firedAt"):
            fields["firedAt"] = now_iso()  # saved before the start: the server may be one of the hosts
        _change(data_dir, seq["id"], **fields)
        if low and not seq.get("firedAt"):
            text = f"UPS {seq['upsHost']} is on battery ({'low' if charge is None else f'{charge:.0f}%'}): shutdown sequence {seq['name']} started"
            if notify:
                notify("ups_shutdown", seq["id"], seq["name"], text, now_iso())
            if run_shutdown_seq(data_dir, seq["id"], dry_run=False, reason="ups")["ok"]:
                started.append(seq["id"])
    return started


def start_ups_watch(data_dir: Path, stop_event: threading.Event, notify: Callable[..., Any] | None = None, log: Callable[[str], None] = print) -> None:
    def loop() -> None:
        from lannoc_modules import is_module_enabled
        while not stop_event.wait(_UPS_EVERY_SEC):
            try:
                if is_module_enabled(data_dir, "flows"):
                    for sid in check_ups(data_dir, notify):
                        log(f"UPS low: shutdown sequence {sid} started")
            except Exception as exc:
                log(f"UPS check for shutdown sequences failed: {exc}")
    threading.Thread(target=loop, daemon=True, name="shutdown-ups").start()


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def route_list(req: Any) -> None:
    req.send(200, list_shutdown_seqs(req.data_dir))


def route_save(req: Any) -> None:
    req.send(200, save_shutdown_seq(req.data_dir, req.body()))


def route_delete(req: Any) -> None:
    req.send(200, delete_shutdown_seq(req.data_dir, str(req.body().get("id") or "")))


def route_run(req: Any) -> None:
    body = req.body()
    req.send(200, run_shutdown_seq(req.data_dir, str(body.get("id") or ""), dry_run=body.get("dryRun") is not False))


ROUTES = [
    ("GET", "/api/v45/shutdown-seqs", route_list, None),
    ("POST", "/api/v45/shutdown-seqs", route_save, None),
    ("POST", "/api/v45/shutdown-seqs/delete", route_delete, None),
    ("POST", "/api/v45/shutdown-seqs/run", route_run, None),
]
