"""Z9 Control Center — Phase 30 Wave 1 Backend:
- 30.3 Automated CVE & Software Vulnerability Scanner (Offline OSV/NVD Feed + 1-Click Patch)
- 30.5 Zero-Trust Break-Glass Ephemeral Local Admin (Built-In LAPS Encrypted Escrow)

Zero external dependencies (Python 3.12 stdlib only).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, read_json, write_json as _save_json

_LOCK = threading.RLock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load_json(path: Path, default: Any) -> Any:
    return read_json(path, json.loads(json.dumps(default)))  # a copy: callers change it


# ─────────────────────────────────────────────────────────────────────────────
# 30.3 Automated CVE & Software Vulnerability Scanner (Offline OSV / NVD Feed)
# ─────────────────────────────────────────────────────────────────────────────

# Checked against the CVE registry (cveawg.mitre.org) on 2026-12-22. "fixed" holds the first fixed version of every release
# line that got the fix; "since" is the first affected version; "os" limits an entry to one system.
BUILTIN_CVE_FEED: list[dict[str, Any]] = [
    {"cve": "CVE-2024-11477", "product": "7-zip", "aliases": ["7-zip", "7zip", "p7zip", "sevenzip"], "fixed": ["24.07"], "cvss": 7.8, "severity": "high", "summary": "7-Zip Zstandard decompression integer underflow RCE", "winget": "7zip.7zip", "apt": "p7zip-full", "brew": "sevenzip"},
    {"cve": "CVE-2025-0411", "product": "7-zip", "aliases": ["7-zip", "7zip"], "fixed": ["24.09"], "cvss": 7.0, "severity": "high", "os": "windows", "summary": "7-Zip Mark-of-the-Web (MotW) bypass on nested archives", "winget": "7zip.7zip", "apt": "", "brew": ""},
    {"cve": "CVE-2024-7971", "product": "google chrome", "aliases": ["google chrome", "chrome", "chromium", "google-chrome", "google-chrome-stable"], "fixed": ["128.0.6613.84"], "cvss": 8.8, "severity": "high", "summary": "V8 type confusion remote code execution (actively exploited)", "winget": "Google.Chrome", "apt": "google-chrome-stable", "brew": "google-chrome"},
    {"cve": "CVE-2025-2783", "product": "google chrome", "aliases": ["google chrome", "chrome"], "fixed": ["134.0.6998.177"], "cvss": 8.3, "severity": "high", "os": "windows", "summary": "Mojo sandbox escape on Windows", "winget": "Google.Chrome", "apt": "", "brew": ""},
    {"cve": "CVE-2024-9680", "product": "mozilla firefox", "aliases": ["mozilla firefox", "firefox", "firefox-esr"], "fixed": ["115.16.1", "128.3.1", "131.0.2"], "line": 1, "cvss": 9.8, "severity": "critical", "summary": "Animation timeline use-after-free RCE", "winget": "Mozilla.Firefox", "apt": "firefox", "brew": "firefox"},
    {"cve": "CVE-2024-6387", "product": "openssh", "aliases": ["openssh", "openssh-server"], "fixed": ["9.8"], "since": "8.5", "cvss": 8.1, "severity": "high", "os": "linux", "summary": "regreSSHion signal handler race condition RCE in sshd", "winget": "", "apt": "openssh-server", "brew": ""},
    {"cve": "CVE-2024-5535", "product": "openssl", "aliases": ["openssl"], "fixed": ["3.0.15", "3.1.7", "3.2.3", "3.3.2"], "cvss": 9.1, "severity": "medium", "summary": "SSL_select_next_proto buffer overread", "winget": "ShiningLight.OpenSSL", "apt": "openssl", "brew": "openssl@3"},
    {"cve": "CVE-2023-38545", "product": "curl", "aliases": ["curl", "libcurl", "libcurl4"], "fixed": ["8.4.0"], "since": "7.69.0", "cvss": 9.8, "severity": "critical", "summary": "SOCKS5 heap buffer overflow in curl/libcurl", "winget": "cURL.cURL", "apt": "curl", "brew": "curl"},
    {"cve": "CVE-2024-32002", "product": "git", "aliases": ["git", "git for windows"], "fixed": ["2.39.4", "2.40.2", "2.41.1", "2.42.2", "2.43.4", "2.44.1", "2.45.1"], "cvss": 9.0, "severity": "critical", "summary": "Recursive clone symlink RCE on case-insensitive filesystems", "winget": "Git.Git", "apt": "git", "brew": "git"},
    {"cve": "CVE-2024-41869", "product": "adobe acrobat reader", "aliases": ["adobe acrobat", "adobe acrobat reader", "adobe reader", "acrobat reader"], "fixed": ["20.005.30680", "24.001.30187", "24.003.20112"], "cvss": 7.8, "severity": "high", "summary": "Use-after-free arbitrary code execution in PDF parser", "winget": "Adobe.Acrobat.Reader.64-bit", "apt": "", "brew": "adobe-acrobat-reader"},
    {"cve": "CVE-2024-46461", "product": "vlc media player", "aliases": ["vlc", "vlc media player"], "fixed": ["3.0.21"], "cvss": 7.5, "severity": "high", "summary": "MMS integer overflow in VLC demuxer", "winget": "VideoLAN.VLC", "apt": "vlc", "brew": "vlc"},
    {"cve": "CVE-2023-40031", "product": "notepad++", "aliases": ["notepad++", "notepadplusplus"], "fixed": ["8.5.7"], "cvss": 7.8, "severity": "high", "summary": "Heap buffer write overflow in Utf8_16_Read::convert", "winget": "Notepad++.Notepad++", "apt": "", "brew": ""},
    {"cve": "CVE-2024-31497", "product": "putty", "aliases": ["putty"], "fixed": ["0.81"], "since": "0.68", "cvss": 5.9, "severity": "medium", "summary": "Biased ECDSA nonce generation enables NIST P-521 private key recovery", "winget": "PuTTY.PuTTY", "apt": "putty", "brew": "putty"},
    {"cve": "CVE-2023-38831", "product": "winrar", "aliases": ["winrar"], "fixed": ["6.23"], "cvss": 7.8, "severity": "high", "summary": "ZIP archive double-extension arbitrary code execution", "winget": "RARLab.WinRAR", "apt": "", "brew": ""},
    {"cve": "CVE-2024-22025", "product": "node.js", "aliases": ["node.js", "nodejs", "node"], "fixed": ["18.19.1", "20.11.1", "21.6.2"], "line": 1, "cvss": 6.5, "severity": "medium", "summary": "Denial of service in Brotli decompression", "winget": "OpenJS.NodeJS.LTS", "apt": "nodejs", "brew": "node"},
    {"cve": "CVE-2024-6232", "product": "python", "aliases": ["python", "python3", "python3.8", "python3.9", "python3.10", "python3.11", "python3.12"], "fixed": ["3.8.20", "3.9.20", "3.10.15", "3.11.10", "3.12.6"], "cvss": 7.5, "severity": "high", "summary": "tarfile regular expression denial of service", "winget": "Python.Python.3.12", "apt": "python3", "brew": "python@3.12"},
    {"cve": "CVE-2023-48795", "product": "filezilla", "aliases": ["filezilla", "filezilla client"], "fixed": ["3.66.4"], "cvss": 5.9, "severity": "medium", "summary": "Terrapin SSH prefix truncation vulnerability", "winget": "TimKosse.FileZilla.Client", "apt": "filezilla", "brew": "filezilla"},
]
_REPORT_FORMAT = 3  # raised when the list or the matching changes, so an old saved report is not shown again
_REPORT_MAX_AGE_SEC = 24 * 3600  # apps get updated meanwhile


def _parse_ver_tuple(ver_str: str) -> tuple[int, ...]:
    """Extract numeric version segments from arbitrary vendor version strings."""
    cleaned = str(ver_str or "").strip()
    if not cleaned:
        return ()
    # Strip epoch prefix like "1:" or distro suffix after "-"/"+"
    if ":" in cleaned:
        cleaned = cleaned.split(":", 1)[1]
    cleaned = re.split(r"[-+~ ]", cleaned, maxsplit=1)[0]
    nums = [int(x) for x in re.findall(r"\d+", cleaned)[:6]]
    return tuple(nums)


def _version_lt(installed: str, fixed: str) -> bool:
    a = _parse_ver_tuple(installed)
    b = _parse_ver_tuple(fixed)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    ap = a + (0,) * (n - len(a))
    bp = b + (0,) * (n - len(b))
    return ap < bp


def _advisory_match(adv: dict[str, Any], name: str, version: str) -> tuple[str, str] | None:
    """(installed version, version with the fix) when this program is one the advisory is about and is older; else None.

    The product must be the whole name, not a part of it: "git" is no part of "Logitech" and "Python Launcher" is no Python.
    """
    low = name.lower().strip()
    aliases = sorted({str(a).lower() for a in (adv.get("aliases") or [adv.get("product") or ""]) if a}, key=len, reverse=True)
    rest = next((low[len(a):] for a in aliases if low.startswith(a)
                 and re.match(r"$|@|\s*\(|\s+v?\d|\s+(?:version|release|esr|light|dc|client|x64|x86|64-bit|32-bit)\b", low[len(a):])), None)
    if rest is None:
        return None
    # Python's own version field says 3.11.9150.0 for 3.11.9, but its name has it right. Homebrew's "@3.12" is no version.
    in_name = None if rest.startswith("@") else re.search(r"\d+(?:\.\d+)+", rest)
    installed = in_name.group(0) if in_name else version
    fixed = [str(f) for f in (adv.get("fixed") or [adv.get("fixed_version")]) if f]
    have = _parse_ver_tuple(installed)
    if not have or not fixed or (adv.get("since") and _version_lt(installed, str(adv["since"]))):
        return None
    n = int(adv.get("line") or 2)
    same_line = [f for f in fixed if _parse_ver_tuple(f)[:n] == have[:n]]
    target = same_line[0] if same_line else fixed[-1]
    return (installed, target) if _version_lt(installed, target) else None


def get_cve_feed(data_dir: Path) -> list[dict[str, Any]]:
    cache = _load_json(Path(data_dir) / "cve_feed_cache_v30.json", {})
    extra = cache.get("advisories") if isinstance(cache.get("advisories"), list) else []
    by_cve = {c["cve"]: dict(c) for c in BUILTIN_CVE_FEED}
    for e in extra:
        if isinstance(e, dict) and e.get("cve"):
            by_cve[str(e["cve"])] = dict(e)
    return list(by_cve.values())


def scan_fleet_cves(
    data_dir: Path,
    agents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Cross-reference installed RMM endpoint software against the offline CVE feed."""
    if agents is None:
        try:
            from lannoc_rmm_agent import list_rmm_agents
            agents = list_rmm_agents(data_dir).get("agents") or []
        except Exception:
            agents = []

    from lannoc_rmm_agent import os_kind
    feed = get_cve_feed(data_dir)
    findings: list[dict[str, Any]] = []
    affected_agents: set[str] = set()
    sev_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    scanned = 0  # endpoints that have sent a list of their apps: the others are not known to be fine

    for ag in (agents or []):
        if not isinstance(ag, dict) or ag.get("revoked"):
            continue
        aid = str(ag.get("agent_id") or "").strip()
        host = str(ag.get("hostname") or aid)
        os_name = str(ag.get("os") or "windows").lower()
        kind = os_kind(os_name)
        inv = ag.get("inventory") if isinstance(ag.get("inventory"), dict) else {}
        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}
        sw_list = inv.get("software") or tel.get("software") or ag.get("installed_software") or []
        if not isinstance(sw_list, list):
            continue
        scanned += bool(sw_list)

        seen_agent_cve: set[str] = set()
        for sw in sw_list:
            if isinstance(sw, dict):
                sw_name = str(sw.get("name") or sw.get("display_name") or "").strip()
                sw_ver = str(sw.get("version") or "").strip()
            else:
                sw_name, sw_ver = str(sw or "").strip(), ""
            if not sw_name or not sw_ver:
                continue
            # Distributions put fixes into old version numbers, so a package version cannot show that the hole is open.
            distro = kind == "linux" and str((sw.get("source") if isinstance(sw, dict) else "") or "").lower() not in ("flatpak", "snap")
            for adv in feed:
                if adv.get("os") and adv["os"] != kind:
                    continue
                hit = _advisory_match(adv, sw_name, sw_ver)
                if not hit:
                    continue
                key = f"{aid}:{adv['cve']}"
                if key in seen_agent_cve:
                    continue
                seen_agent_cve.add(key)
                sev = str(adv.get("severity") or "medium").lower()
                if not distro:
                    sev_counts[sev] = sev_counts.get(sev, 0) + 1
                    affected_agents.add(aid)
                findings.append({
                    "cve": adv["cve"],
                    "severity": sev,
                    "cvss": float(adv.get("cvss") or 0.0),
                    "agent_id": aid,
                    "hostname": host,
                    "os": os_name,
                    "software": sw_name,
                    "installed_version": hit[0],
                    "fixed_version": hit[1],
                    "unsure": distro,
                    "summary": adv.get("summary") or "",
                    "winget": adv.get("winget") or "",
                    "apt": adv.get("apt") or "",
                    "brew": adv.get("brew") or "",
                    "patchable": bool(
                        adv.get({"windows": "winget", "macos": "brew"}.get(kind, "apt"))
                    ),
                })

    sev_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    findings.sort(key=lambda x: (x["unsure"], sev_rank.get(x["severity"], 9), -x["cvss"], x["hostname"]))
    report = {
        "ok": True,
        "format": _REPORT_FORMAT,
        "scanned_at": _now_iso(),
        "feed_size": len(feed),
        "endpoints_scanned": scanned,
        "affected_endpoints": len(affected_agents),
        "total_findings": sum(1 for f in findings if not f["unsure"]),
        "severity_counts": sev_counts,
        "findings": findings[:5000],
    }
    with _LOCK:
        _save_json(Path(data_dir) / "cve_scan_v30.json", report)
    return report


def get_cve_scan_report(data_dir: Path) -> dict[str, Any]:
    rep = _load_json(Path(data_dir) / "cve_scan_v30.json", {})
    if rep.get("format") == _REPORT_FORMAT and isinstance(rep.get("findings"), list):
        try:
            if time.time() - datetime.fromisoformat(str(rep.get("scanned_at")).replace("Z", "+00:00")).timestamp() < _REPORT_MAX_AGE_SEC:
                return rep
        except ValueError:
            pass
    return scan_fleet_cves(data_dir)


def patch_vulnerable_app(
    data_dir: Path,
    agent_id: str,
    cve_id: str,
    actor: str = "admin",
    agents: list[dict[str, Any]] | None = None,
    dispatch_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """1-click Patch Vulnerable App: dispatch signed winget/apt/brew upgrade command."""
    aid = str(agent_id or "").strip()
    cid = str(cve_id or "").strip().upper()
    if not aid or not cid:
        return {"ok": False, "error": "agent_id and cve are required"}
    adv = next((a for a in get_cve_feed(data_dir) if str(a.get("cve") or "").upper() == cid), None)
    if not adv:
        return {"ok": False, "error": f"Unknown CVE advisory: {cid}"}
    if agents is None:
        from lannoc_rmm_agent import list_rmm_agents
        agents = list_rmm_agents(data_dir).get("agents") or []
    ag = next((a for a in (agents or []) if str(a.get("agent_id") or "") == aid), None)
    if not ag:
        return {"ok": False, "error": "Agent not found"}
    # The same script as the scheduled app updates: finds winget for the system account, runs brew as its owner.
    from lannoc_rmm_agent import build_app_patch_script, os_kind
    app = {k: str(adv.get(k) or "") for k in ("winget", "brew", "apt")}
    built = build_app_patch_script(os_kind(ag.get("os")), [app])
    if not built:
        return {"ok": False, "error": f"No package is known for {adv['product']} on this system"}
    shell, script = built

    if dispatch_fn is None:
        from lannoc_rmm_agent import dispatch_signed_command
        dispatch_fn = dispatch_signed_command
    res = dispatch_fn(
        data_dir,
        aid,
        script,
        shell=shell,
        script_name=f"[CVE Patch] {cid} ({adv['product']})",
        timeout_sec=300,
        actor=actor,
    )
    if res.get("ok"):
        try:
            import lannoc_compliance_log as _csc
            _csc.append_compliance_audit(data_dir, actor, "cve.patch_dispatched", f"{aid}:{cid} ({adv['product']})")
        except Exception:
            pass
    return res


# ─────────────────────────────────────────────────────────────────────────────
# 30.5 Zero-Trust Break-Glass Ephemeral Local Admin (Built-In LAPS)
# ─────────────────────────────────────────────────────────────────────────────

_LAPS_ALPHABET_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_LAPS_ALPHABET_LOWER = "abcdefghijkmnopqrstuvwxyz"
_LAPS_ALPHABET_DIGIT = "23456789"
_LAPS_ALPHABET_SYM = "!@#%^&*()-_=+"
_OLDER_MAX = 5
_RETRY_SEC = 24 * 3600  # after a rotation that did not work, before the next automatic one


def _laps_master_key(data_dir: Path) -> bytes:
    kp = Path(data_dir) / "laps_master.key"
    with _LOCK:
        if kp.exists():
            raw = kp.read_bytes().strip()
            if re.fullmatch(rb"[0-9a-fA-F]{64}", raw):
                return bytes.fromhex(raw.decode("ascii"))
            # Never a new key in its place: no saved password could be opened with it.
            raise KeyedError("fileErrDamaged", f"{kp.name} is damaged. Restore it from a backup.", {"file": kp.name})
        key = secrets.token_bytes(32)
        if any(isinstance(r, dict) for r in (_load_json(_laps_store_path(data_dir), {}).get("escrow") or {}).values()):
            raise KeyedError("fileErrDamaged", f"{kp.name} is missing. Restore it from a backup.", {"file": kp.name})
        kp.parent.mkdir(parents=True, exist_ok=True)
        tmp = kp.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as fh:
            fh.write(key.hex())
        os.replace(tmp, kp)
        return key


def _laps_encrypt(key: bytes, plaintext: str) -> str:
    """Authenticated stream encryption (SHA-256 CTR + HMAC-SHA256) using Python stdlib."""
    nonce = secrets.token_bytes(16)
    pt = plaintext.encode("utf-8")
    ct = bytearray(len(pt))
    blk = 0
    pos = 0
    while pos < len(pt):
        ks = hashlib.sha256(key + nonce + blk.to_bytes(4, "big")).digest()
        for b in ks:
            if pos >= len(pt):
                break
            ct[pos] = pt[pos] ^ b
            pos += 1
        blk += 1
    mac = hmac.new(key, b"laps-v1:" + nonce + bytes(ct), hashlib.sha256).hexdigest()
    return f"v1:{nonce.hex()}:{bytes(ct).hex()}:{mac}"


def _escrow_damaged() -> KeyedError:
    name = _laps_store_path(Path()).name
    return KeyedError("fileErrDamaged", f"{name} is damaged. Restore it from a backup.", {"file": name})


def _laps_decrypt(key: bytes, token: str) -> str:
    parts = str(token or "").split(":")
    if len(parts) != 4 or parts[0] != "v1":
        raise _escrow_damaged()
    nonce = bytes.fromhex(parts[1])
    ct = bytes.fromhex(parts[2])
    expected = hmac.new(key, b"laps-v1:" + nonce + ct, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, parts[3]):
        raise _escrow_damaged()
    pt = bytearray(len(ct))
    blk = 0
    pos = 0
    while pos < len(ct):
        ks = hashlib.sha256(key + nonce + blk.to_bytes(4, "big")).digest()
        for b in ks:
            if pos >= len(ct):
                break
            pt[pos] = ct[pos] ^ b
            pos += 1
        blk += 1
    return pt.decode("utf-8")


def _generate_laps_password(length: int = 20) -> str:
    length = max(14, min(32, int(length or 20)))
    all_chars = _LAPS_ALPHABET_UPPER + _LAPS_ALPHABET_LOWER + _LAPS_ALPHABET_DIGIT + _LAPS_ALPHABET_SYM
    chars = [
        secrets.choice(_LAPS_ALPHABET_UPPER),
        secrets.choice(_LAPS_ALPHABET_LOWER),
        secrets.choice(_LAPS_ALPHABET_DIGIT),
        secrets.choice(_LAPS_ALPHABET_SYM),
    ] + [secrets.choice(all_chars) for _ in range(length - 4)]
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _laps_store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "laps_escrow_v30.json"


def _default_laps_store() -> dict[str, Any]:
    return {
        "policy": {
            "enabled": True,
            "rotation_days": 14,
            "password_length": 20,
            "win_account": "Administrator",
            "linux_account": "root",
            "auto_rotate": True,
        },
        "escrow": {},
    }


def _laps_command_status(data_dir: Path, cmd_id: str) -> str:
    """Status of the rotation command ("queued", "dispatched", "completed", "failed"; "never_sent" when the endpoint
    stayed off for too long; "" once it left the history)."""
    try:
        from lannoc_rmm_agent import get_command_statuses
        cmd = get_command_statuses(data_dir, [cmd_id]).get(cmd_id) or {}
        return "never_sent" if cmd.get("never_sent") else str(cmd.get("status") or "")
    except Exception:
        return ""


def _keep_older(rec: dict[str, Any], entry: dict[str, Any]) -> None:
    """Keeps a password the endpoint may still use: Reveal shows it below the current one."""
    if entry.get("ciphertext"):
        kept = {k: entry[k] for k in ("ciphertext", "account", "rotated_at", "expires_at", "expires_epoch", "rotated_by", "cmd_id") if entry.get(k)}
        rec["older"] = [kept, *(rec.get("older") or [])][:_OLDER_MAX]


def _confirmed(rec: dict[str, Any], entry: dict[str, Any]) -> None:
    """This password is the one in use now. Of another account, the last one stays: nothing has changed it there."""
    if rec.get("account") != entry.get("account"):
        _keep_older(rec, {k: v for k, v in rec.items() if k != "cmd_id"})
    rec["older"] = [o for o in rec.get("older") or [] if o.get("account") != entry.get("account")]
    if not rec["older"]:
        rec.pop("older")
    for k in ("ciphertext", "account", "rotated_at", "expires_at", "expires_epoch", "rotated_by"):
        rec[k] = entry.get(k)
    rec["rotation_count"] = int(rec.get("rotation_count") or 0) + 1
    rec.pop("last_error", None)
    rec.pop("retry_epoch", None)


def _laps_settle(data_dir: Path, st: dict[str, Any]) -> bool:
    """Promote a pending rotation once the endpoint ran it without error; drop it if the command failed.

    The new password only replaces the escrowed one after the endpoint confirmed the change, so a rotation
    that never ran (agent offline, wrong account name) cannot leave the escrow holding a password the
    machine does not use. When the endpoint got the command but never answered, it may have run: that password is
    kept beside the escrowed one. Returns True when the store changed. Caller holds _LOCK.
    """
    changed = False
    for rec in (st.get("escrow") or {}).values():
        if not isinstance(rec, dict):
            continue
        for old in [o for o in rec.get("older") or [] if o.get("cmd_id")]:  # an answer that came late
            status = _laps_command_status(data_dir, str(old["cmd_id"]))
            if status in ("completed", "failed"):
                rec["older"] = [o for o in rec.get("older") or [] if o is not old]
                if status == "completed" and str(old.get("rotated_at") or "") > str(rec.get("rotated_at") or ""):
                    _confirmed(rec, old)
                if not rec.get("older"):
                    rec.pop("older", None)
                changed = True
        pend = rec.get("pending")
        if not isinstance(pend, dict):
            continue
        status = _laps_command_status(data_dir, str(pend.get("cmd_id") or ""))
        gone = status == "" and time.time() - float(pend.get("queued_epoch") or 0) > 24 * 3600
        if status == "completed":
            rec.pop("pending")
            _confirmed(rec, pend)
            changed = True
        elif status in ("failed", "never_sent", "cancelled", "timed_out") or gone:
            rec["last_error"] = "rotation_failed" if status == "failed" else "rotation_not_confirmed"
            rec["retry_epoch"] = time.time() + _RETRY_SEC
            rec.pop("pending")
            if status == "timed_out" or gone:
                _keep_older(rec, pend)
            changed = True
    return changed


def _account_name(raw: Any, windows: bool) -> str:
    """The account name without anything a script could trip over. Windows names its administrator in its own language
    ("Järjestelmänvalvoja") and allows spaces, so letters of every language stay."""
    return re.sub(r"[^\w .-]" if windows else r"[^A-Za-z0-9._-]", "", str(raw or "")).strip()[:48]


def get_laps_state(data_dir: Path) -> dict[str, Any]:
    """Return LAPS policy + redacted per-endpoint escrow metadata (NEVER returns passwords or ciphertext)."""
    with _LOCK:
        st = _load_json(_laps_store_path(data_dir), _default_laps_store())
        if _laps_settle(data_dir, st):
            _save_json(_laps_store_path(data_dir), st)
        pol = dict(_default_laps_store()["policy"])
        if isinstance(st.get("policy"), dict):
            pol.update(st["policy"])
        now = time.time()
        items: list[dict[str, Any]] = []
        for aid, rec in (st.get("escrow") or {}).items():
            if not isinstance(rec, dict):
                continue
            exp = float(rec.get("expires_epoch") or 0)
            items.append({
                "agent_id": aid,
                "hostname": rec.get("hostname") or aid,
                "os": rec.get("os") or "",
                "account": rec.get("account") or "",
                "rotated_at": rec.get("rotated_at") or "",
                "expires_at": rec.get("expires_at") or "",
                "expired": bool(exp and now >= exp),
                "days_left": max(0, int((exp - now) / 86400)) if exp else 0,
                "rotated_by": rec.get("rotated_by") or "",
                "rotation_count": int(rec.get("rotation_count") or 0),
                "has_escrow": bool(rec.get("ciphertext") or rec.get("older") or isinstance(rec.get("pending"), dict)),
                "pending": isinstance(rec.get("pending"), dict),
                "last_error": rec.get("last_error") or "",
            })
        items.sort(key=lambda x: x["hostname"].lower())
        return {"ok": True, "policy": pol, "endpoints": items}


def save_laps_policy(data_dir: Path, patch: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    with _LOCK:
        p = _laps_store_path(data_dir)
        st = _load_json(p, _default_laps_store())
        pol = dict(_default_laps_store()["policy"])
        if isinstance(st.get("policy"), dict):
            pol.update(st["policy"])
        if "enabled" in patch:
            pol["enabled"] = bool(patch["enabled"])
        if "auto_rotate" in patch:
            pol["auto_rotate"] = bool(patch["auto_rotate"])
        if "rotation_days" in patch:
            pol["rotation_days"] = max(7, min(90, int(patch["rotation_days"] or 14)))
        if "password_length" in patch:
            pol["password_length"] = max(14, min(32, int(patch["password_length"] or 20)))
        if "win_account" in patch and str(patch["win_account"]).strip():
            pol["win_account"] = _account_name(patch["win_account"], True) or "Administrator"
        if "linux_account" in patch and str(patch["linux_account"]).strip():
            pol["linux_account"] = _account_name(patch["linux_account"], False) or "root"
        st["policy"] = pol
        _save_json(p, st)
    try:
        import lannoc_compliance_log as _csc
        _csc.append_compliance_audit(data_dir, actor, "laps.policy_save", f"rotation_days={pol['rotation_days']}")
    except Exception:
        pass
    return {"ok": True, "policy": pol}


def rotate_laps_password(
    data_dir: Path,
    agent_id: str,
    actor: str = "admin",
    account_override: str = "",
    agents: list[dict[str, Any]] | None = None,
    dispatch_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate ephemeral local admin password, dispatch signed rotation command, and escrow encrypted."""
    aid = str(agent_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    if agents is None:
        from lannoc_rmm_agent import list_rmm_agents
        agents = list_rmm_agents(data_dir).get("agents") or []
    ag = next((a for a in (agents or []) if str(a.get("agent_id") or "") == aid), None)
    if not ag:
        return {"ok": False, "error": "Agent not found"}

    st_meta = get_laps_state(data_dir)
    pol = st_meta["policy"]
    os_low = str(ag.get("os") or "windows").lower()
    is_win = os_low.startswith("win")
    is_mac = "mac" in os_low or "darwin" in os_low
    default_acct = pol["win_account"] if is_win else pol["linux_account"]
    acct = _account_name(account_override or default_acct, is_win) or default_acct
    pw = _generate_laps_password(int(pol.get("password_length") or 20))

    if is_win:
        shell = "powershell"
        script = (
            f"$pw = ConvertTo-SecureString '{pw}' -AsPlainText -Force; "
            f"Set-LocalUser -Name '{acct}' -Password $pw -ErrorAction Stop; "
            f"Write-Output 'LAPS_ROTATED_OK'"
        )
    elif is_mac:
        shell = "bash"
        script = f"dscl . -passwd '/Users/{acct}' '{pw}' && echo 'LAPS_ROTATED_OK'"
    else:
        shell = "bash"
        script = f"printf '%s:%s\\n' '{acct}' '{pw}' | chpasswd && echo 'LAPS_ROTATED_OK'"

    if dispatch_fn is None:
        from lannoc_rmm_agent import dispatch_signed_command
        dispatch_fn = dispatch_signed_command
    now = time.time()
    rot_days = max(7, min(90, int(pol.get("rotation_days") or 14)))
    exp_epoch = now + rot_days * 86400
    exp_iso = datetime.fromtimestamp(exp_epoch, timezone.utc).isoformat().replace("+00:00", "Z")
    # Saved before it is sent: a password that is on the endpoint and nowhere else locks everybody out.
    with _LOCK:
        ct = _laps_encrypt(_laps_master_key(data_dir), pw)
        p = _laps_store_path(data_dir)
        st = _load_json(p, _default_laps_store())
        before = (st.setdefault("escrow", {})).get(aid)
        if isinstance(before, dict) and isinstance(before.get("pending"), dict):
            return {"ok": False, "error_key": "v86LapsPending", "error": "Waiting for the endpoint to confirm the new password"}
        rec = st["escrow"].setdefault(aid, {"agent_id": aid, "rotation_count": 0})
        rec["hostname"] = str(ag.get("hostname") or aid)
        rec["os"] = os_low
        # Held apart until the endpoint confirms the change (see _laps_settle); the escrowed password stays valid.
        rec["pending"] = {
            "cmd_id": "",
            "queued_epoch": now,
            "account": acct,
            "ciphertext": ct,
            "rotated_at": _now_iso(),
            "expires_at": exp_iso,
            "expires_epoch": exp_epoch,
            "rotated_by": actor,
        }
        _save_json(p, st)
        cmd_res: dict[str, Any] = {}
        try:
            cmd_res = dispatch_fn(
                data_dir,
                aid,
                script,
                shell=shell,
                script_name=f"[LAPS] Rotate Local Admin ({acct})",
                timeout_sec=60,
                actor=actor,
                secret_values=[pw],
            )
        finally:
            if cmd_res.get("ok"):
                rec["pending"]["cmd_id"] = str((cmd_res.get("command") or {}).get("cmd_id") or "")
            elif rec.get("ciphertext") or rec.get("older"):
                rec.pop("pending")
            else:
                st["escrow"].pop(aid)
            _save_json(p, st)
        if not cmd_res.get("ok"):
            return cmd_res

    try:
        import lannoc_compliance_log as _csc
        _csc.append_compliance_audit(data_dir, actor, "laps.rotate", f"{ag.get('hostname') or aid} ({acct})")
    except Exception:
        pass
    return {
        "ok": True,
        "agent_id": aid,
        "hostname": str(ag.get("hostname") or aid),
        "account": acct,
        "expires_at": exp_iso,
        "pending": True,
        "command": cmd_res.get("command"),
    }


def reveal_laps_password(data_dir: Path, agent_id: str, actor: str = "admin", reason: str = "") -> dict[str, Any]:
    """Decrypt and return escrowed LAPS password (caller MUST enforce Step-Up Auth first)."""
    aid = str(agent_id or "").strip()
    if not aid:
        return {"ok": False, "error": "agent_id is required"}
    with _LOCK:
        st = _load_json(_laps_store_path(data_dir), _default_laps_store())
        if _laps_settle(data_dir, st):
            _save_json(_laps_store_path(data_dir), st)
        rec = (st.get("escrow") or {}).get(aid)
    pend = rec.get("pending") if isinstance(rec, dict) else None
    if not isinstance(rec, dict) or not (rec.get("ciphertext") or rec.get("older") or isinstance(pend, dict)):
        return {"ok": False, "error": "No LAPS password escrowed for this endpoint yet"}
    key = _laps_master_key(data_dir)
    pw = _laps_decrypt(key, str(rec["ciphertext"])) if rec.get("ciphertext") else ""
    pending_pw = _laps_decrypt(key, str(pend["ciphertext"])) if isinstance(pend, dict) else ""
    if not pw:
        # First rotation not confirmed yet: the endpoint uses either this password or its old one.
        pw, pending_pw = pending_pw, ""
    older = [{"account": o.get("account") or "", "password": _laps_decrypt(key, str(o.get("ciphertext"))), "rotated_at": o.get("rotated_at") or ""}
             for o in rec.get("older") or []]
    try:
        import lannoc_compliance_log as _csc
        _csc.append_compliance_audit(
            data_dir,
            actor,
            "laps.reveal",
            f"{rec.get('hostname') or aid} ({rec.get('account')})",
            details={"reason": str(reason or "")[:160]},
        )
    except Exception:
        pass
    return {
        "ok": True,
        "agent_id": aid,
        "hostname": rec.get("hostname") or aid,
        "password": pw,
        # Set while a newer rotation waits for the endpoint to confirm it: until then either password may be in use.
        "pending_password": pending_pw,
        "unconfirmed": isinstance(pend, dict),
        # Of rotations without an answer, and the last ones of accounts that were used before.
        "older": older,
        "account": rec.get("account") or (pend or {}).get("account") or "",
        "rotated_at": rec.get("rotated_at") or "",
        "expires_at": rec.get("expires_at") or "",
    }


def rotate_due_laps_passwords(
    data_dir: Path,
    agents: list[dict[str, Any]] | None = None,
    dispatch_fn: Callable[..., dict[str, Any]] | None = None,
    now_epoch: float | None = None,
) -> dict[str, Any]:
    """Automatically rotate expired LAPS passwords for online agents when auto_rotate is enabled."""
    now = float(now_epoch if now_epoch is not None else time.time())
    with _LOCK:
        st = _load_json(_laps_store_path(data_dir), _default_laps_store())
        if _laps_settle(data_dir, st):
            _save_json(_laps_store_path(data_dir), st)
    pol = st.get("policy") or {}
    if not pol.get("enabled", True) or not pol.get("auto_rotate", True):
        return {"ok": True, "rotated": 0}
    if agents is None:
        try:
            from lannoc_rmm_agent import list_rmm_agents
            agents = list_rmm_agents(data_dir).get("agents") or []
        except Exception:
            agents = []
    online_ids = {str(a.get("agent_id")) for a in (agents or []) if a.get("online") and not a.get("revoked")}
    rotated = 0
    for aid, rec in list((st.get("escrow") or {}).items()):
        if aid not in online_ids or isinstance(rec.get("pending"), dict):
            continue  # offline, or a rotation is still waiting for the endpoint
        if now >= max(float(rec.get("expires_epoch") or 0), float(rec.get("retry_epoch") or 0)):
            r = rotate_laps_password(data_dir, aid, actor="z9-laps-auto", agents=agents, dispatch_fn=dispatch_fn)
            if r.get("ok"):
                rotated += 1
    return {"ok": True, "rotated": rotated}


def restore_laps_escrow(data_dir: Path, saved: Any, key_hex: str) -> int:
    """Takes passwords out of a backup: closed again with this server's key, and never over a newer one. key_hex is the key
    of the server that made it ("" when the backup has none: then only what this server's own key opens). Returns how many
    endpoints it had something for."""
    rows = saved.get("escrow") if isinstance(saved, dict) else None
    taken = 0
    with _LOCK:
        p = _laps_store_path(data_dir)
        st = _load_json(p, {**_default_laps_store(), "policy": saved.get("policy")} if rows and isinstance(saved.get("policy"), dict) else _default_laps_store())
        own = _laps_master_key(data_dir)
        old_key = bytes.fromhex(key_hex) if re.fullmatch(r"[0-9a-fA-F]{64}", key_hex.strip()) else own

        def again(entry: dict[str, Any]) -> dict[str, Any] | None:
            try:
                return {**{k: v for k, v in entry.items() if k != "cmd_id"}, "ciphertext": _laps_encrypt(own, _laps_decrypt(old_key, str(entry.get("ciphertext"))))}
            except ValueError:
                return None

        for aid, theirs in (rows or {}).items():
            if not isinstance(theirs, dict):
                continue
            pend = theirs.get("pending") if isinstance(theirs.get("pending"), dict) else None
            old = [e for e in map(again, [e for e in (pend, *(theirs.get("older") or [])) if isinstance(e, dict)]) if e]
            main = again({k: v for k, v in theirs.items() if k not in ("pending", "older")})
            if not main and not old:
                continue
            taken += 1
            here = st.setdefault("escrow", {}).get(aid)
            if not isinstance(here, dict):
                here = st["escrow"][aid] = main or {k: theirs.get(k) for k in ("agent_id", "hostname", "os", "rotation_count")}
                main = None
            mine = {_laps_decrypt(own, str(e["ciphertext"])) for e in (here, here.get("pending") or {}, *(here.get("older") or [])) if e.get("ciphertext")}
            for entry in [*reversed(old), *([main] if main else [])]:
                if _laps_decrypt(own, entry["ciphertext"]) not in mine:
                    _keep_older(here, entry)
        _save_json(p, st)
    return taken


# ── HTTP routes (served through modules/core/lannoc_router.py) ──────────────

def _own_findings(req: Any, report: dict[str, Any]) -> dict[str, Any]:
    """The report about the endpoints of the customers the caller's role is limited to."""
    from lannoc_rmm_endpoint_tools import scoped_agent_ids
    ids = scoped_agent_ids(req)
    if ids is None:
        return report
    rows = [f for f in report.get("findings") or [] if f.get("agent_id") in ids]
    sure = [f for f in rows if not f.get("unsure")]
    counts = {sev: sum(1 for f in sure if f.get("severity") == sev) for sev in report.get("severity_counts") or {}}
    return {**report, "findings": rows, "total_findings": len(sure), "severity_counts": counts,
            "affected_endpoints": len({f["agent_id"] for f in sure}), "endpoints_scanned": len(ids)}


def route_cve_report(req: Any) -> None:
    req.send(200, _own_findings(req, get_cve_scan_report(req.data_dir)))


def route_cve_scan(req: Any) -> None:
    req.send(200, _own_findings(req, scan_fleet_cves(req.data_dir)))


def route_cve_patch(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed
    body = req.body()
    if not allowed(req, "rmm_updates", [body.get("agent_id")]):
        return
    req.send_result(patch_vulnerable_app(
        req.data_dir,
        str(body.get("agent_id") or ""),
        str(body.get("cve") or ""),
        actor=req.actor(),
    ))


def route_laps_state(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import visible
    res = get_laps_state(req.data_dir)
    req.send(200, {**res, "endpoints": visible(req, res["endpoints"])})


def route_laps_policy(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed
    from lannoc_rmm_scope_gate import own_customers_only
    if not allowed(req, "rmm_agent_admin") or not own_customers_only(req, ""):
        return
    req.send(200, save_laps_policy(req.data_dir, req.body(), actor=req.actor()))


def route_laps_rotate(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed
    body = req.body()
    if not allowed(req, "rmm_agent_admin", [body.get("agent_id")]):
        return
    ok, stp = req.require_step_up(body, "Fresh Step-Up verification is required to rotate LAPS credentials.", "stepUpRequired")
    if not ok:
        return
    req.send_result(rotate_laps_password(
        req.data_dir,
        str(body.get("agent_id") or ""),
        actor=req.actor(stp),
        account_override=str(body.get("account") or ""),
    ))


def route_laps_reveal(req: Any) -> None:
    from lannoc_rmm_endpoint_tools import allowed
    body = req.body()
    if not allowed(req, "rmm_agent_admin", [body.get("agent_id")]):
        return
    ok, stp = req.require_step_up(body, "Fresh Step-Up verification is required to reveal escrowed LAPS passwords.", "stepUpRequired")
    if not ok:
        return
    req.send_result(reveal_laps_password(
        req.data_dir,
        str(body.get("agent_id") or ""),
        actor=req.actor(stp),
        reason=str(body.get("reason") or ""),
    ), fail_status=404)


ROUTES = [
    ("GET", "/api/v86/cve/report", route_cve_report, "audit"),
    ("POST", "/api/v86/cve/scan", route_cve_scan, "audit"),
    ("POST", "/api/v86/cve/patch", route_cve_patch, "audit"),
    ("GET", "/api/v86/laps/state", route_laps_state, "rmm"),
    ("POST", "/api/v86/laps/policy", route_laps_policy, "rmm"),
    ("POST", "/api/v86/laps/rotate", route_laps_rotate, "rmm"),
    ("POST", "/api/v86/laps/reveal", route_laps_reveal, "rmm"),
]
