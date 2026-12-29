"""Compares installed endpoint apps against built-in and live public CVE feeds (CISA KEV + OSV.dev Linux distro security data), and dispatches 1-click app patches."""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from z9_common import KeyedError, read_json, write_json as _save_json
from z9_external_lookups import lookup_allowed


_LOCK = threading.RLock()

CISA_KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
OSV_QUERYBATCH_URL = "https://api.osv.dev/v1/querybatch"
OSV_VULN_URL = "https://api.osv.dev/v1/vulns/"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load_json(path: Path, default: Any) -> Any:
    return read_json(path, json.loads(json.dumps(default)))  # a copy: callers change it


# Built-in baseline catalog (checked against CVE / NVD / vendor advisories). "fixed" holds the first fixed version
# of every release line that got the fix; "since" is the first affected version; "os" limits an entry to one system.
BUILTIN_CVE_FEED: list[dict[str, Any]] = [
    {"cve": "CVE-2024-11477", "product": "7-zip", "aliases": ["7-zip", "7zip", "p7zip", "sevenzip"], "fixed": ["24.07"], "cvss": 7.8, "severity": "high", "summary": "7-Zip Zstandard decompression integer underflow RCE", "winget": "7zip.7zip", "apt": "p7zip-full", "brew": "sevenzip"},
    {"cve": "CVE-2025-0411", "product": "7-zip", "aliases": ["7-zip", "7zip"], "fixed": ["24.09"], "cvss": 7.0, "severity": "high", "os": "windows", "summary": "7-Zip Mark-of-the-Web (MotW) bypass on nested archives", "winget": "7zip.7zip", "apt": "", "brew": ""},
    {"cve": "CVE-2024-7971", "product": "google chrome", "aliases": ["google chrome", "chrome", "chromium", "google-chrome", "google-chrome-stable"], "fixed": ["128.0.6613.84"], "cvss": 8.8, "severity": "high", "summary": "V8 type confusion remote code execution (actively exploited)", "winget": "Google.Chrome", "apt": "google-chrome-stable", "brew": "google-chrome"},
    {"cve": "CVE-2025-2783", "product": "google chrome", "aliases": ["google chrome", "chrome"], "fixed": ["134.0.6998.177"], "cvss": 8.3, "severity": "high", "os": "windows", "summary": "Mojo sandbox escape on Windows", "winget": "Google.Chrome", "apt": "", "brew": ""},
    {"cve": "CVE-2024-7971-EDGE", "cve_alias": "CVE-2024-7971", "product": "microsoft edge", "aliases": ["microsoft edge", "msedge", "microsoft-edge-stable"], "fixed": ["128.0.2739.42"], "cvss": 8.8, "severity": "high", "summary": "Chromium V8 type confusion remote code execution in Microsoft Edge", "winget": "Microsoft.Edge", "apt": "microsoft-edge-stable", "brew": "microsoft-edge"},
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
    {"cve": "CVE-2024-31497-WINSCP", "cve_alias": "CVE-2024-31497", "product": "winscp", "aliases": ["winscp"], "fixed": ["6.3.3"], "cvss": 5.9, "severity": "medium", "os": "windows", "summary": "Biased ECDSA nonce generation enables NIST P-521 private key recovery", "winget": "WinSCP.WinSCP", "apt": "", "brew": ""},
    {"cve": "CVE-2024-2955", "product": "wireshark", "aliases": ["wireshark"], "fixed": ["4.0.14", "4.2.4"], "cvss": 7.5, "severity": "high", "summary": "T.38 dissector crash in Wireshark", "winget": "WiresharkFoundation.Wireshark", "apt": "wireshark", "brew": "wireshark"},
    {"cve": "CVE-2024-26165", "product": "visual studio code", "aliases": ["microsoft visual studio code", "visual studio code", "code"], "fixed": ["1.87.2"], "cvss": 8.8, "severity": "high", "summary": "Visual Studio Code elevation of privilege", "winget": "Microsoft.VisualStudioCode", "apt": "code", "brew": "visual-studio-code"},
    {"cve": "CVE-2024-24691", "product": "zoom", "aliases": ["zoom", "zoom workplace", "zoom desktop client"], "fixed": ["5.16.5"], "cvss": 9.6, "severity": "critical", "os": "windows", "summary": "Zoom Desktop Client improper input validation privilege escalation", "winget": "Zoom.Zoom", "apt": "", "brew": ""},
    {"cve": "CVE-2024-3044", "product": "libreoffice", "aliases": ["libreoffice"], "fixed": ["7.6.7", "24.2.3"], "cvss": 6.5, "severity": "medium", "summary": "LibreOffice arbitrary script execution via crafted document event", "winget": "TheDocumentFoundation.LibreOffice", "apt": "libreoffice", "brew": "libreoffice"},
    {"cve": "CVE-2024-41110", "product": "docker", "aliases": ["docker", "docker-ce", "docker.io"], "fixed": ["23.0.14", "24.0.9", "25.0.6", "26.1.5", "27.1.1"], "cvss": 10.0, "severity": "critical", "summary": "Docker Engine AuthZ plugin bypass via zero-length Content-Length", "winget": "", "apt": "docker-ce", "brew": ""},
    {"cve": "CVE-2024-41110-DESKTOP", "cve_alias": "CVE-2024-41110", "product": "docker desktop", "aliases": ["docker desktop"], "fixed": ["4.33.0"], "cvss": 10.0, "severity": "critical", "summary": "Docker Engine AuthZ plugin bypass via zero-length Content-Length", "winget": "Docker.DockerDesktop", "apt": "", "brew": "docker"},
    {"cve": "CVE-2024-27459", "product": "openvpn", "aliases": ["openvpn", "openvpn connect"], "fixed": ["2.6.10"], "cvss": 7.8, "severity": "high", "os": "windows", "summary": "OpenVPN Windows Interactive Service stack buffer overflow", "winget": "OpenVPNTechnologies.OpenVPN", "apt": "openvpn", "brew": "openvpn"},
    {"cve": "CVE-2024-7347", "product": "nginx", "aliases": ["nginx"], "fixed": ["1.26.2", "1.27.1"], "cvss": 5.3, "severity": "medium", "summary": "ngx_http_mp4_module buffer over-read worker crash", "winget": "", "apt": "nginx", "brew": "nginx"},
    {"cve": "CVE-2024-38476", "product": "apache http server", "aliases": ["apache2", "apache http server", "httpd"], "fixed": ["2.4.60"], "cvss": 9.8, "severity": "critical", "summary": "Apache HTTP Server backend output confusion leading to SSRF/code execution", "winget": "", "apt": "apache2", "brew": "httpd"},
    {"cve": "CVE-2024-7348", "product": "postgresql", "aliases": ["postgresql", "postgres"], "fixed": ["12.20", "13.16", "14.13", "15.8", "16.4"], "line": 1, "cvss": 8.8, "severity": "high", "summary": "PostgreSQL pg_dump time-of-check time-of-use arbitrary SQL execution", "winget": "PostgreSQL.PostgreSQL", "apt": "postgresql", "brew": "postgresql"},
    {"cve": "CVE-2024-21096", "product": "mariadb", "aliases": ["mariadb", "mariadb-server"], "fixed": ["10.5.25", "10.6.18", "10.11.8", "11.0.6", "11.1.5", "11.2.4", "11.4.2"], "cvss": 4.9, "severity": "medium", "summary": "MariaDB mysqldump client arbitrary command execution", "winget": "", "apt": "mariadb-server", "brew": "mariadb"},
    {"cve": "CVE-2024-31449", "product": "redis", "aliases": ["redis", "redis-server"], "fixed": ["6.2.16", "7.2.6", "7.4.1"], "cvss": 7.0, "severity": "high", "summary": "Redis Lua bit library stack buffer overflow RCE", "winget": "", "apt": "redis-server", "brew": "redis"},
    {"cve": "CVE-2024-9264", "product": "grafana", "aliases": ["grafana", "grafana-enterprise"], "fixed": ["11.0.6", "11.1.7", "11.2.2"], "since": "11.0.0", "cvss": 9.9, "severity": "critical", "summary": "Grafana SQL Expressions DuckDB command injection & local file inclusion", "winget": "", "apt": "grafana", "brew": "grafana"},
    {"cve": "CVE-2023-44442", "product": "gimp", "aliases": ["gimp", "gnu image manipulation program"], "fixed": ["2.10.36"], "cvss": 7.8, "severity": "high", "summary": "GIMP PSD file parsing heap buffer overflow RCE", "winget": "GIMP.GIMP", "apt": "gimp", "brew": "gimp"},
    {"cve": "CVE-2024-7479", "product": "teamviewer", "aliases": ["teamviewer"], "fixed": ["15.58.4"], "cvss": 8.8, "severity": "high", "os": "windows", "summary": "TeamViewer Windows client improper signature verification privilege escalation", "winget": "TeamViewer.TeamViewer", "apt": "", "brew": "teamviewer"},
    {"cve": "CVE-2024-45490", "product": "expat", "aliases": ["expat", "libexpat1"], "fixed": ["2.6.3"], "cvss": 9.8, "severity": "critical", "summary": "libexpat negative length integer overflow in XML_ParseBuffer", "winget": "", "apt": "libexpat1", "brew": "expat"},
]
_REPORT_FORMAT = 5  # raised when the list or the matching changes, so an old saved report is not shown again
_REPORT_MAX_AGE_SEC = 24 * 3600  # apps get updated meanwhile

_DEFAULT_FEED_CONFIG = {
    "auto_sync_enabled": True,
    "auto_sync_hours": 24,
}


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


def detect_linux_osv_ecosystem(os_str: str) -> str:
    """Map an RMM agent's Linux os/os_version string to an OSV.dev distribution ecosystem name."""
    s = str(os_str or "").lower()
    if not s:
        return ""
    if "ubuntu" in s:
        m = re.search(r"\b(18\.04|20\.04|22\.04|24\.04|26\.04)\b", s)
        if m:
            return f"Ubuntu:{m.group(1)}:LTS"
        codenames = {"bionic": "18.04", "focal": "20.04", "jammy": "22.04", "noble": "24.04", "resolute": "26.04"}
        for cname, ver in codenames.items():
            if cname in s:
                return f"Ubuntu:{ver}:LTS"
        m2 = re.search(r"\b(\d{2}\.\d{2})\b", s)
        if m2:
            return f"Ubuntu:{m2.group(1)}"
        return ""
    if "debian" in s or "raspbian" in s:
        m = re.search(r"\b(10|11|12|13)\b", s)
        if m:
            return f"Debian:{m.group(1)}"
        codenames = {"buster": "10", "bullseye": "11", "bookworm": "12", "trixie": "13"}
        for cname, ver in codenames.items():
            if cname in s:
                return f"Debian:{ver}"
        return ""
    if "alpine" in s:
        m = re.search(r"\b(3\.\d+)\b", s)
        if m:
            return f"Alpine:v{m.group(1)}"
        return ""
    if "rocky" in s:
        m = re.search(r"\b([89]|10)\b", s)
        if m:
            return f"Rocky Linux:{m.group(1)}"
        return ""
    if "alma" in s:
        m = re.search(r"\b([89]|10)\b", s)
        if m:
            return f"AlmaLinux:{m.group(1)}"
        return ""
    if "red hat" in s or "rhel" in s:
        m = re.search(r"\b([89]|10)\b", s)
        if m:
            return f"Red Hat:{m.group(1)}"
        return ""
    return ""


def _http_fetch_json(url: str, payload: dict[str, Any] | None = None, timeout: int = 20) -> Any:
    headers = {"User-Agent": "Z9-Control-Center-CVE-Sync/1.0", "Accept": "application/json"}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def cvss3_score(vector: str) -> float:
    """The base score of a CVSS 3.0 / 3.1 vector, 0.0 when it is no such vector (FIRST, CVSS v3.1 specification, 7.1)."""
    m = dict(x.split(":", 1) for x in str(vector or "").split("/") if ":" in x)
    if not str(m.get("CVSS") or "").startswith("3"):
        return 0.0
    try:
        changed = m["S"] == "C"
        impact = {"N": 0.0, "L": 0.22, "H": 0.56}
        iss = 1 - (1 - impact[m["C"]]) * (1 - impact[m["I"]]) * (1 - impact[m["A"]])
        imp = 7.52 * (iss - 0.029) - 3.25 * (iss - 0.02) ** 15 if changed else 6.42 * iss
        pr = {"N": 0.85, "L": 0.68 if changed else 0.62, "H": 0.5 if changed else 0.27}[m["PR"]]
        ease = 8.22 * {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}[m["AV"]] * {"L": 0.77, "H": 0.44}[m["AC"]] * pr * {"N": 0.85, "R": 0.62}[m["UI"]]
    except KeyError:
        return 0.0
    if imp <= 0:
        return 0.0
    tenths = round(min((1.08 if changed else 1.0) * (imp + ease), 10) * 100000)
    return tenths / 100000 if tenths % 10000 == 0 else (tenths // 10000 + 1) / 10


def _osv_severity(vuln: dict[str, Any]) -> tuple[str, float]:
    """(severity, CVSS score) of an OSV.dev record. A score of 0.0 means that it names none: it is never made up."""
    db_sev = str((vuln.get("database_specific") or {}).get("severity") or "").lower().strip()
    eco_sev = ""
    for aff in (vuln.get("affected") or []):
        if isinstance(aff, dict):
            s = str((aff.get("ecosystem_specific") or {}).get("urgency") or (aff.get("ecosystem_specific") or {}).get("severity") or "").lower().strip()
            if s:
                eco_sev = s
                break
    score = 0.0
    for sev_item in (vuln.get("severity") or []):
        if not isinstance(sev_item, dict):
            continue
        raw = str(sev_item.get("score") or "")
        try:
            score = max(score, float(raw))
        except ValueError:
            score = max(score, cvss3_score(raw))
    mapped = db_sev or eco_sev
    if mapped in ("critical", "high", "medium", "low"):
        sev = mapped
    elif mapped in ("moderate",):
        sev = "medium"
    elif mapped in ("negligible", "unimportant"):
        sev = "low"
    elif score >= 9.0:
        sev = "critical"
    elif score >= 7.0:
        sev = "high"
    elif score >= 4.0:
        sev = "medium"
    elif score > 0:
        sev = "low"
    else:
        sev = "medium"
    return sev, score


def _osv_extract_advisory(vuln: dict[str, Any], pkg_name: str, ecosystem: str) -> dict[str, Any]:
    """Normalize an OSV.dev vulnerability object into a compact distro advisory dict."""
    vid = str(vuln.get("id") or "").strip()
    aliases = [str(a).strip() for a in (vuln.get("aliases") or []) if a]
    cve = next((a for a in aliases if a.upper().startswith("CVE-")), "") or (vid if vid.upper().startswith("CVE-") else vid)
    sev, cvss = _osv_severity(vuln)
    fixed_ver = ""
    for aff in (vuln.get("affected") or []):
        if not isinstance(aff, dict):
            continue
        pkg = aff.get("package") or {}
        if str(pkg.get("name") or "").lower() != pkg_name.lower():
            continue
        if ecosystem and str(pkg.get("ecosystem") or "").lower() not in ("", ecosystem.lower()):
            continue
        for rng in (aff.get("ranges") or []):
            for ev in (rng.get("events") or []):
                if isinstance(ev, dict) and ev.get("fixed"):
                    fixed_ver = str(ev["fixed"]).strip()
                    break
            if fixed_ver:
                break
        if fixed_ver:
            break
    summary = str(vuln.get("summary") or vuln.get("details") or "").strip().splitlines()[0][:200] if (vuln.get("summary") or vuln.get("details")) else f"{cve} in {pkg_name}"
    return {
        "cve": cve,
        "osv_id": vid,
        "severity": sev,
        "cvss": cvss,
        "fixed_version": fixed_ver or "update via distro package manager",
        "summary": summary,
    }


def _load_feed_cache(data_dir: Path) -> dict[str, Any]:
    cache = _load_json(Path(data_dir) / "cve_feed_cache_v30.json", {})
    return cache if isinstance(cache, dict) else {}


def get_cve_feed_config(data_dir: Path) -> dict[str, Any]:
    cache = _load_feed_cache(data_dir)
    cfg = cache.get("config") if isinstance(cache.get("config"), dict) else {}
    return {
        "auto_sync_enabled": bool(cfg.get("auto_sync_enabled", _DEFAULT_FEED_CONFIG["auto_sync_enabled"])),
        "auto_sync_hours": max(6, min(168, int(cfg.get("auto_sync_hours", _DEFAULT_FEED_CONFIG["auto_sync_hours"]) or 24))),
    }


def save_cve_feed_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cache = _load_feed_cache(data_dir)
        cur = get_cve_feed_config(data_dir)
        if "auto_sync_enabled" in payload:
            cur["auto_sync_enabled"] = bool(payload["auto_sync_enabled"])
        if "auto_sync_hours" in payload:
            try:
                cur["auto_sync_hours"] = max(6, min(168, int(payload["auto_sync_hours"])))
            except (TypeError, ValueError):
                pass
        cache["config"] = cur
        _save_json(Path(data_dir) / "cve_feed_cache_v30.json", cache)
    return {"ok": True, "config": cur}


def sync_public_cve_feeds(
    data_dir: Path,
    agents: list[dict[str, Any]] | None = None,
    fetch_json_fn: Callable[..., Any] | None = None,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fetch public vulnerability feeds (CISA KEV + OSV.dev Linux distro security data) and cache locally."""
    if not lookup_allowed(settings, "cveFeeds"):
        raise KeyedError("extLkDisabled", "This outside lookup is turned off in Settings → Security & API → Outside Lookups.")
    fetcher = fetch_json_fn or _http_fetch_json
    cache = _load_feed_cache(data_dir)
    kev_cves = dict(cache.get("kev_cves") or {}) if isinstance(cache.get("kev_cves"), dict) else {}
    distro_verdicts = dict(cache.get("distro_verdicts") or {}) if isinstance(cache.get("distro_verdicts"), dict) else {}
    errors: list[str] = []

    # 1. CISA Known Exploited Vulnerabilities (KEV) public JSON catalog
    kev_updated = False
    try:
        kev_data = fetcher(CISA_KEV_URL)
        vulns = kev_data.get("vulnerabilities") if isinstance(kev_data, dict) else None
        if isinstance(vulns, list):
            new_kev: dict[str, dict[str, Any]] = {}
            for v in vulns:
                if not isinstance(v, dict):
                    continue
                cid = str(v.get("cveID") or "").strip().upper()
                if not cid:
                    continue
                new_kev[cid] = {
                    "date_added": str(v.get("dateAdded") or ""),
                    "ransomware": str(v.get("knownRansomwareCampaignUse") or ""),
                    "product": str(v.get("product") or ""),
                    "vendor": str(v.get("vendorProject") or ""),
                    "name": str(v.get("vulnerabilityName") or "")[:160],
                }
            if new_kev:
                kev_cves = new_kev
                kev_updated = True
    except Exception as exc:
        errors.append(f"CISA KEV: {exc}")

    # 2. OSV.dev Linux distribution security data for installed dpkg/rpm/apk packages
    if agents is None:
        try:
            from z9_rmm_agent import list_rmm_agents
            agents = list_rmm_agents(data_dir).get("agents") or []
        except Exception:
            agents = []

    from z9_rmm_agent import os_kind
    # Debian and Ubuntu list their holes under the source package: "openssl", and nothing at all under "libssl3".
    pkg_queries: list[tuple[str, str, str]] = []  # (ecosystem, pkg_name, pkg_version)
    source_of: dict[tuple[str, str, str], str] = {}
    seen_q: set[tuple[str, str, str]] = set()
    for ag in (agents or []):
        if not isinstance(ag, dict) or ag.get("revoked"):
            continue
        os_full = f"{ag.get('os') or ''} {ag.get('os_version') or ''}".strip()
        if os_kind(ag.get("os")) != "linux":
            continue
        eco = detect_linux_osv_ecosystem(os_full)
        if not eco:
            continue
        inv = ag.get("inventory") if isinstance(ag.get("inventory"), dict) else {}
        tel = ag.get("telemetry") if isinstance(ag.get("telemetry"), dict) else {}
        sw_list = inv.get("software") or tel.get("software") or ag.get("installed_software") or []
        if not isinstance(sw_list, list):
            continue
        for sw in sw_list:
            if not isinstance(sw, dict):
                continue
            src = str(sw.get("source") or "").lower()
            if src in ("flatpak", "snap"):
                continue
            pname = str(sw.get("name") or sw.get("display_name") or "").strip()
            pver = str(sw.get("version") or "").strip()
            if not pname or not pver:
                continue
            tup = (eco, pname, pver)
            if tup not in seen_q:
                seen_q.add(tup)
                pkg_queries.append(tup)
            if sw.get("source_package"):
                source_of[tup] = str(sw["source_package"])
    # At most 1000 packages in one go: those never asked about first, then the oldest answers.
    pkg_queries.sort(key=lambda q: str((distro_verdicts.get(f"{q[0]}|{q[1].lower()}|{q[2]}") or {}).get("checked_at") or ""))

    osv_checked = 0
    vuln_details_cache: dict[str, dict[str, Any]] = {}
    if pkg_queries:
        try:
            now_iso = _now_iso()
            for i in range(0, min(len(pkg_queries), 1000), 100):
                batch = pkg_queries[i : i + 100]
                body = {
                    "queries": [
                        {"package": {"name": source_of.get((eco, pn, pv), pn), "ecosystem": eco}, "version": pv}
                        for eco, pn, pv in batch
                    ]
                }
                resp = fetcher(OSV_QUERYBATCH_URL, payload=body)
                results = resp.get("results") if isinstance(resp, dict) else None
                if not isinstance(results, list):
                    continue
                for (eco, pn, pv), res_item in zip(batch, results):
                    key = f"{eco}|{pn.lower()}|{pv}"
                    raw_vulns = res_item.get("vulns") if isinstance(res_item, dict) else None
                    if not raw_vulns and eco.startswith(("Debian", "Ubuntu")) and (eco, pn, pv) not in source_of:
                        distro_verdicts.pop(key, None)  # its source package is not known yet: no answer is not "no hole"
                        continue
                    if not isinstance(raw_vulns, list) or not raw_vulns:
                        distro_verdicts[key] = {"vulnerable": False, "advisories": [], "checked_at": now_iso}
                        osv_checked += 1
                        continue
                    advs: list[dict[str, Any]] = []
                    for rv in raw_vulns[:10]:
                        vid = str((rv or {}).get("id") or "").strip()
                        if not vid:
                            continue
                        if vid not in vuln_details_cache:
                            try:
                                detail = fetcher(f"{OSV_VULN_URL}{vid}")
                                vuln_details_cache[vid] = detail if isinstance(detail, dict) else {"id": vid}
                            except Exception:
                                vuln_details_cache[vid] = {"id": vid}
                        advs.append(_osv_extract_advisory(vuln_details_cache[vid], source_of.get((eco, pn, pv), pn), eco))
                    distro_verdicts[key] = {"vulnerable": bool(advs), "advisories": advs, "checked_at": now_iso}
                    osv_checked += 1
        except Exception as exc:
            errors.append(f"OSV.dev: {exc}")

    # Trim distro verdict cache if huge
    if len(distro_verdicts) > 5000:
        newest = sorted(distro_verdicts.items(), key=lambda kv: str((kv[1] or {}).get("checked_at") or ""), reverse=True)[:4000]
        distro_verdicts = dict(newest)

    now_iso = _now_iso()
    sync_ok = not errors or kev_updated or osv_checked > 0
    with _LOCK:
        cache = _load_feed_cache(data_dir)
        cache["kev_cves"] = kev_cves
        cache["distro_verdicts"] = distro_verdicts
        cache["last_sync_at"] = now_iso
        cache["last_sync_ts"] = time.time()
        cache["last_sync_ok"] = sync_ok
        cache["last_sync_error"] = "; ".join(errors) if errors else ""
        cache["kev_count"] = len(kev_cves)
        cache["distro_checked_packages"] = len(distro_verdicts)
        _save_json(Path(data_dir) / "cve_feed_cache_v30.json", cache)

    return {
        "ok": sync_ok,
        "synced_at": now_iso,
        "kev_count": len(kev_cves),
        "distro_checked_packages": osv_checked,
        "cached_distro_packages": len(distro_verdicts),
        "errors": errors,
    }


def sync_cve_feeds_if_due(
    data_dir: Path,
    now: float | None = None,
    fetch_json_fn: Callable[..., Any] | None = None,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Background scheduler hook: sync public CVE feeds when auto_sync_enabled and interval elapsed."""
    cfg = get_cve_feed_config(data_dir)
    if not cfg.get("auto_sync_enabled", True) or not lookup_allowed(settings, "cveFeeds"):
        return None
    cache = _load_feed_cache(data_dir)
    last_ts = float(cache.get("last_sync_ts") or 0.0)
    cur_now = time.time() if now is None else float(now)
    wait = cfg["auto_sync_hours"] * 3600 if cache.get("last_sync_ok") else 3600  # after a failure again in an hour
    if last_ts > 0 and (cur_now - last_ts) < wait:
        return None
    res = sync_public_cve_feeds(data_dir, fetch_json_fn=fetch_json_fn, settings=settings)
    if res.get("ok"):
        try:
            scan_fleet_cves(data_dir)
        except Exception:
            pass
    return res


def get_cve_feed(data_dir: Path) -> list[dict[str, Any]]:
    cache = _load_feed_cache(data_dir)
    extra = cache.get("advisories") if isinstance(cache.get("advisories"), list) else []
    by_cve = {c["cve"]: dict(c) for c in BUILTIN_CVE_FEED}
    for e in extra:
        if isinstance(e, dict) and e.get("cve"):
            by_cve[str(e["cve"])] = dict(e)
    return list(by_cve.values())


def _feed_meta(data_dir: Path, feed_size: int) -> dict[str, Any]:
    cache = _load_feed_cache(data_dir)
    cfg = get_cve_feed_config(data_dir)
    return {
        "builtin_count": len(BUILTIN_CVE_FEED),
        "feed_size": feed_size,
        "kev_count": int(cache.get("kev_count") or len(cache.get("kev_cves") or {})),
        "distro_checked_packages": int(cache.get("distro_checked_packages") or len(cache.get("distro_verdicts") or {})),
        "last_sync_at": str(cache.get("last_sync_at") or ""),
        "last_sync_ok": cache.get("last_sync_ok"),
        "last_sync_error": str(cache.get("last_sync_error") or ""),
        "auto_sync_enabled": cfg["auto_sync_enabled"],
        "auto_sync_hours": cfg["auto_sync_hours"],
    }


def scan_fleet_cves(
    data_dir: Path,
    agents: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Cross-reference installed RMM endpoint software against built-in, CISA KEV, and Linux distro security data."""
    if agents is None:
        try:
            from z9_rmm_agent import list_rmm_agents
            agents = list_rmm_agents(data_dir).get("agents") or []
        except Exception:
            agents = []

    from z9_rmm_agent import os_kind
    feed = get_cve_feed(data_dir)
    cache = _load_feed_cache(data_dir)
    kev_cves = cache.get("kev_cves") if isinstance(cache.get("kev_cves"), dict) else {}
    distro_verdicts = cache.get("distro_verdicts") if isinstance(cache.get("distro_verdicts"), dict) else {}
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
        os_full = f"{ag.get('os') or ''} {ag.get('os_version') or ''}".strip()
        kind = os_kind(os_name)
        eco = detect_linux_osv_ecosystem(os_full) if kind == "linux" else ""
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
            # Distributions put fixes into old version numbers, so upstream version alone cannot prove a hole is open.
            distro = kind == "linux" and str((sw.get("source") if isinstance(sw, dict) else "") or "").lower() not in ("flatpak", "snap")

            # If we have official Linux distro security tracker data (via OSV.dev) for this exact package version, use it!
            verdict = distro_verdicts.get(f"{eco}|{sw_name.lower()}|{sw_ver}") if (distro and eco) else None
            if isinstance(verdict, dict):
                if verdict.get("vulnerable"):
                    for dadv in (verdict.get("advisories") or []):
                        cid = str(dadv.get("cve") or "").strip().upper()
                        if not cid:
                            continue
                        key = f"{aid}:{cid}"
                        if key in seen_agent_cve:
                            continue
                        seen_agent_cve.add(key)
                        sev = str(dadv.get("severity") or "medium").lower()
                        sev_counts[sev] = sev_counts.get(sev, 0) + 1
                        affected_agents.add(aid)
                        findings.append({
                            "cve": cid,
                            "severity": sev,
                            "cvss": float(dadv.get("cvss") or 0.0),
                            "agent_id": aid,
                            "hostname": host,
                            "os": os_name,
                            "software": sw_name,
                            "installed_version": sw_ver,
                            "fixed_version": str(dadv.get("fixed_version") or ""),
                            "unsure": False,
                            "distro_verified": True,
                            "kev": cid in kev_cves,
                            "summary": str(dadv.get("summary") or ""),
                            "winget": "",
                            "apt": sw_name,
                            "brew": "",
                            "patchable": True,
                        })
                # Whether vulnerable or confirmed clean by distro tracker, skip uncertain upstream-version guessing
                continue

            for adv in feed:
                if adv.get("os") and adv["os"] != kind:
                    continue
                hit = _advisory_match(adv, sw_name, sw_ver)
                if not hit:
                    continue
                display_cve = str(adv.get("cve_alias") or adv["cve"]).upper()
                key = f"{aid}:{display_cve}"
                if key in seen_agent_cve:
                    continue
                seen_agent_cve.add(key)
                sev = str(adv.get("severity") or "medium").lower()
                if not distro:
                    sev_counts[sev] = sev_counts.get(sev, 0) + 1
                    affected_agents.add(aid)
                findings.append({
                    "cve": display_cve,
                    "severity": sev,
                    "cvss": float(adv.get("cvss") or 0.0),
                    "agent_id": aid,
                    "hostname": host,
                    "os": os_name,
                    "software": sw_name,
                    "installed_version": hit[0],
                    "fixed_version": hit[1],
                    "unsure": distro,
                    "distro_verified": False,
                    "kev": display_cve in kev_cves,
                    "summary": adv.get("summary") or "",
                    "winget": adv.get("winget") or "",
                    "apt": adv.get("apt") or "",
                    "brew": adv.get("brew") or "",
                    "patchable": bool(
                        adv.get({"windows": "winget", "macos": "brew"}.get(kind, "apt"))
                    ),
                })

    sev_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    findings.sort(key=lambda x: (x["unsure"], not x.get("kev", False), sev_rank.get(x["severity"], 9), -x["cvss"], x["hostname"]))
    report = {
        "ok": True,
        "format": _REPORT_FORMAT,
        "scanned_at": _now_iso(),
        "feed_size": len(feed),
        "feed_meta": _feed_meta(data_dir, len(feed)),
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
                rep["feed_meta"] = _feed_meta(data_dir, int(rep.get("feed_size") or len(BUILTIN_CVE_FEED)))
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
    package_name: str = "",
) -> dict[str, Any]:
    """1-click Patch Vulnerable App: dispatch signed winget/apt/brew upgrade command."""
    aid = str(agent_id or "").strip()
    cid = str(cve_id or "").strip().upper()
    if not aid or not cid:
        return {"ok": False, "error": "agent_id and cve are required"}
    adv = next((a for a in get_cve_feed(data_dir) if str(a.get("cve") or "").upper() == cid or str(a.get("cve_alias") or "").upper() == cid), None)
    if agents is None:
        from z9_rmm_agent import list_rmm_agents
        agents = list_rmm_agents(data_dir).get("agents") or []
    ag = next((a for a in (agents or []) if str(a.get("agent_id") or "") == aid), None)
    if not ag:
        return {"ok": False, "error": "Agent not found"}
    from z9_rmm_agent import build_app_patch_script, os_kind
    kind = os_kind(ag.get("os"))
    if adv:
        app = {k: str(adv.get(k) or "") for k in ("winget", "brew", "apt")}
        prod = str(adv.get("product") or cid)
    elif package_name and kind == "linux":
        safe_pkg = re.sub(r"[^a-zA-Z0-9.+_-]", "", str(package_name).strip())
        if not safe_pkg:
            return {"ok": False, "error": f"Unknown CVE advisory: {cid}"}
        app = {"winget": "", "brew": "", "apt": safe_pkg}
        prod = safe_pkg
    else:
        return {"ok": False, "error": f"Unknown CVE advisory: {cid}"}
    built = build_app_patch_script(kind, [app])
    if not built:
        return {"ok": False, "error": f"No package is known for {prod} on this system"}
    shell, script = built

    if dispatch_fn is None:
        from z9_rmm_agent import dispatch_signed_command
        dispatch_fn = dispatch_signed_command
    res = dispatch_fn(
        data_dir,
        aid,
        script,
        shell=shell,
        script_name=f"[CVE Patch] {cid} ({prod})",
        timeout_sec=300,
        actor=actor,
    )
    if res.get("ok"):
        try:
            import z9_compliance_log as _csc
            _csc.append_compliance_audit(data_dir, actor, "cve.patch_dispatched", f"{aid}:{cid} ({prod})")
        except Exception:
            pass
    return res


def _own_findings(req: Any, report: dict[str, Any]) -> dict[str, Any]:
    """The report about the endpoints of the customers the caller's role is limited to."""
    from z9_rmm_endpoint_tools import scoped_agent_ids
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


def route_cve_sync(req: Any) -> None:
    sync_res = sync_public_cve_feeds(req.data_dir, settings=req.settings())
    rep = _own_findings(req, scan_fleet_cves(req.data_dir))
    req.send(200, {**rep, "sync": sync_res})


def route_cve_feed_config(req: Any) -> None:
    req.send(200, save_cve_feed_config(req.data_dir, req.body()))


def route_cve_patch(req: Any) -> None:
    from z9_rmm_endpoint_tools import allowed
    body = req.body()
    if not allowed(req, "rmm_updates", [body.get("agent_id")]):
        return
    req.send_result(patch_vulnerable_app(
        req.data_dir,
        str(body.get("agent_id") or ""),
        str(body.get("cve") or ""),
        actor=req.actor(),
        package_name=str(body.get("software") or body.get("apt") or ""),
    ))


ROUTES = [
    ("GET", "/api/v86/cve/report", route_cve_report, "audit"),
    ("POST", "/api/v86/cve/scan", route_cve_scan, "audit"),
    ("POST", "/api/v86/cve/sync", route_cve_sync, "audit"),
    ("POST", "/api/v86/cve/feed-config", route_cve_feed_config, "audit"),
    ("POST", "/api/v86/cve/patch", route_cve_patch, "audit"),
]
