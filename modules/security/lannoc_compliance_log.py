"""The audit log for NIS2 and ISO 27001: every record holds the hash of the one before it, so a changed or removed line shows."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()


def _audit_chain_path(data_dir: Path) -> Path:
    return Path(data_dir) / "compliance_audit_chain.jsonl"


def _chain_lines(p: Path) -> list[str]:
    """The lines of the log. Only a line feed ends one: splitlines() also cuts at characters that a name may hold."""
    return [ln for ln in p.read_text(encoding="utf-8", errors="replace").split("\n") if ln.strip()] if p.exists() else []


def append_compliance_audit(
    data_dir: Path,
    actor: str,
    action: str,
    target: str = "",
    framework: str = "NIS2/ISO27001",
    outcome: str = "ok",
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Append a tamper-evident SHA-256 hash-chained audit record."""
    with _LOCK:
        p = _audit_chain_path(data_dir)
        p.parent.mkdir(parents=True, exist_ok=True)
        prev_hash = "0" * 64
        seq = 1
        lines = _chain_lines(p)
        if lines:
            try:
                last = json.loads(lines[-1])
                prev_hash = str(last.get("hash") or ("0" * 64))
                seq = int(last.get("seq") or len(lines)) + 1
            except Exception:
                seq = len(lines) + 1
        rec = {
            "seq": seq,
            "ts": int(time.time()),
            "actor": str(actor or "system")[:100],
            "action": str(action or "event")[:120],
            "target": str(target or "")[:160],
            "framework": str(framework or "NIS2/ISO27001")[:64],
            "outcome": str(outcome or "ok")[:32],
            "details": details or {},
            "prev_hash": prev_hash,
        }
        canonical = json.dumps(rec, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        rec["hash"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        cut_off = bool(lines) and p.read_bytes()[-1:] != b"\n"  # the last write was interrupted: keep this record off its line
        with p.open("a", encoding="utf-8") as fh:
            fh.write(("\n" if cut_off else "") + json.dumps(rec, ensure_ascii=False) + "\n")
        return rec


def query_compliance_audit(data_dir: Path, query: str = "", limit: int = 100) -> dict[str, Any]:
    """Search immutable compliance audit records and verify the entire SHA-256 chain."""
    with _LOCK:
        p = _audit_chain_path(data_dir)
        records: list[dict[str, Any]] = []
        valid = True
        broken_at: int | None = None
        expected_prev = "0" * 64
        for idx, ln in enumerate(_chain_lines(p), 1):
            try:
                rec = json.loads(ln)
            except ValueError:
                rec = None
            if not isinstance(rec, dict):
                valid = False
                broken_at = broken_at or idx
                continue
            claimed_hash = rec.get("hash", "")
            check_obj = {k: v for k, v in rec.items() if k != "hash"}
            canonical = json.dumps(check_obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            recalc = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if rec.get("prev_hash") != expected_prev or recalc != claimed_hash:
                valid = False
                broken_at = broken_at or idx
            expected_prev = claimed_hash
            records.append(rec)

        q = str(query or "").strip().lower()
        if q:
            filtered = [
                r for r in records
                if q in str(r.get("actor", "")).lower()
                or q in str(r.get("action", "")).lower()
                or q in str(r.get("target", "")).lower()
                or q in str(r.get("framework", "")).lower()
            ]
        else:
            filtered = records
        lim = max(1, min(500, int(limit or 100)))
        return {
            "chain_valid": valid,
            "broken_at_line": broken_at,
            "total_records": len(records),
            "records": list(reversed(filtered[-lim:])),
        }


def route_v82_compliance_audit_get(req: Any) -> None:
    from lannoc_msp_fleet_data import customer_scope
    if customer_scope(req) is not None:  # one chain for everybody: it cannot be shown in part
        req.send(403, {"ok": False, "error_key": "v63ErrScope", "error": "Your role is limited to some customers. It can only change what belongs to them."})
        return
    q = req.query("q", "")
    try:
        lim = int(req.query("limit", "100") or 100)
    except ValueError:
        lim = 100
    res = query_compliance_audit(req.data_dir, query=q, limit=lim)
    req.send(200, {"ok": True, **res})


def route_v82_compliance_audit_append(req: Any) -> None:
    body = req.body(allow_empty=False)
    rec = append_compliance_audit(
        req.data_dir,
        req.actor(),
        str(body.get("action") or "manual.note"),
        str(body.get("target") or ""),
        framework=str(body.get("framework") or "NIS2/ISO27001"),
        details=body.get("details") if isinstance(body.get("details"), dict) else {},
    )
    req.send(200, {"ok": True, "record": rec})


ROUTES = [
    ("GET", "/api/v82/compliance-audit", route_v82_compliance_audit_get, "audit"),
    ("POST", "/api/v82/compliance-audit/append", route_v82_compliance_audit_append, "audit"),
]
