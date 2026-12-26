"""Encrypts the recovery keys and runbook secrets that were saved as plain text before v5.34.0."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import lannoc_rmm_filevault as _filevault
import lannoc_runbook_wiki as _wiki
from lannoc_common import read_json, write_json
from lannoc_rmm_store import _load_state, _save_state, _STATE_LOCK
from lannoc_secret_box import encrypt_text, is_encrypted


def _encrypt_in(data_dir: Path, records: Any, field: str, purpose: str) -> int:
    """Encrypts the field in each of the records. Returns how many were still plain text."""
    done = 0
    for rec in records if isinstance(records, (list, type({}.values()))) else []:
        text = rec.get(field) if isinstance(rec, dict) else None
        if isinstance(text, str) and text.strip() and not is_encrypted(text):
            rec[field] = encrypt_text(data_dir, text, purpose=purpose)
            done += 1
    return done


def encrypt_saved_secrets(data_dir: Path, log: Callable[[str], None] | None = None) -> dict[str, int]:
    """Run once at the start. Each file is written by its own store and under its lock, and only when something changed."""
    data_dir = Path(data_dir)
    counts = {"bitlocker": 0, "filevault": 0, "runbook": 0}
    if (data_dir / "rmm_agents.json").exists():
        with _STATE_LOCK:
            state = _load_state(data_dir)
            counts["bitlocker"] = _encrypt_in(data_dir, (state.get("agents") or {}).values(), "escrow_recovery_key", "bitlocker-recovery-v1")
            if counts["bitlocker"]:
                _save_state(data_dir, state)
    with _filevault._LOCK:
        path = _filevault._fv_path(data_dir)
        keys = read_json(path, {}, dict)
        counts["filevault"] = _encrypt_in(data_dir, keys.values(), "recovery_key", _filevault._FV_PURPOSE)
        if counts["filevault"]:
            write_json(path, keys)
    with _wiki._LOCK:
        path = _wiki._wiki_path(data_dir)
        articles = read_json(path, [], list)
        counts["runbook"] = _encrypt_in(data_dir, articles, "secret_snippet", _wiki._SECRET_PURPOSE)
        if counts["runbook"]:
            write_json(path, articles)
    if log and any(counts.values()):
        log(f"Secrets saved as plain text are now encrypted: {counts['bitlocker']} BitLocker keys, {counts['filevault']} FileVault keys, {counts['runbook']} runbook secrets")
    return counts
