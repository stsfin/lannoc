"""Compares the apps endpoints report with a built-in list of well-known vulnerabilities, and updates an affected app."""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from lannoc_common import read_json, write_json as _save_json


_LOCK = threading.RLock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load_json(path: Path, default: Any) -> Any:
    return read_json(path, json.loads(json.dumps(default)))  # a copy: callers change it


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


ROUTES = [
    ("GET", "/api/v86/cve/report", route_cve_report, "audit"),
    ("POST", "/api/v86/cve/scan", route_cve_scan, "audit"),
    ("POST", "/api/v86/cve/patch", route_cve_patch, "audit"),
]
