"""The signatures of commands to agents: HMAC with the key of the agent, and Ed25519 with the key of the server."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from pathlib import Path
from typing import Any


MAX_COMMAND_TTL_SEC = 60


def sign_command_payload(signing_key: str, cmd_body: dict[str, Any]) -> str:
    """Compute canonical HMAC-SHA256 hex signature for a command payload."""
    # Must be byte-identical to the agent's serde_json::to_string(), which writes non-ASCII as raw
    # UTF-8. Python's default ensure_ascii=True would emit "ä" instead, so every script with
    # non-ASCII text (e.g. Finnish comments, "ä"/"ö" in paths) failed verification. ASCII-only
    # payloads serialize identically either way, so existing signatures are unaffected.
    canonical = json.dumps(cmd_body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hmac.new(signing_key.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def _attach_ed25519_sig(data_dir: Path, payload: dict[str, Any], env: dict[str, Any]) -> dict[str, Any]:
    """Attach asymmetric Ed25519 signature alongside HMAC-SHA256 for zero-trust verification."""
    try:
        from lannoc_ed25519 import sign_canonical_json_ed25519
        ed_sig, _ = sign_canonical_json_ed25519(data_dir, payload)
        env["ed25519_sig"] = ed_sig
        env["alg"] = "Ed25519+HMAC-SHA256"
    except Exception:
        pass
    return env


def _server_ed25519_pubkey(data_dir: Path) -> str:
    try:
        from lannoc_ed25519 import get_or_create_ed25519_keypair
        return get_or_create_ed25519_keypair(data_dir)["public_hex"]
    except Exception:
        return ""


def verify_command_signature(signing_key: str, cmd_body: dict[str, Any], signature: str, now_ts: float | None = None) -> tuple[bool, str]:
    """Verify HMAC-SHA256 signature and anti-replay TTL (<= 60s)."""
    now = float(now_ts if now_ts is not None else time.time())
    exp = float(cmd_body.get("expires_at") or 0)
    iss = float(cmd_body.get("issued_at") or 0)
    if exp < now:
        return False, "Command expired (anti-replay window exceeded)"
    if (exp - iss) > (MAX_COMMAND_TTL_SEC + 5):
        return False, "Command TTL exceeds maximum 60s anti-replay window"
    expected = sign_command_payload(signing_key, cmd_body)
    if not hmac.compare_digest(expected, str(signature or "")):
        return False, "Invalid HMAC-SHA256 command signature"
    return True, ""
