"""New versions of the agent itself: the latest release on GitHub, the rules for updating, and how the tray icon looks."""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

from z9_rmm_store import _append_audit, _default_tray_theme, _default_update_policy, _load_state, _load_state_ro, _now_iso, _private_copy, _save_state, _sha256_hex, _STATE_LOCK, _TRAY_PALETTES


def _sanitize_hex_color(val: Any, fallback: str) -> str:
    s = str(val or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", s):
        return s.lower()
    return fallback


def _sanitize_tray_theme(raw: Any) -> dict[str, Any]:
    base = _default_tray_theme()
    if not isinstance(raw, dict):
        return base
    pal = str(raw.get("palette") or base["palette"]).strip().lower()
    if pal not in ("midnight", "arctic", "emerald", "amber", "custom"):
        pal = "midnight"
    base["palette"] = pal
    pal_defaults = _TRAY_PALETTES.get(pal, _TRAY_PALETTES["midnight"])
    base["brand_name"] = str(raw.get("brand_name") or base["brand_name"]).strip()[:64] or base["brand_name"]
    base["subtitle"] = str(raw.get("subtitle") or base["subtitle"]).strip()[:96]
    base["bg_color"] = _sanitize_hex_color(raw.get("bg_color"), pal_defaults["bg_color"])
    base["card_color"] = _sanitize_hex_color(raw.get("card_color"), pal_defaults["card_color"])
    base["accent_color"] = _sanitize_hex_color(raw.get("accent_color"), pal_defaults["accent_color"])
    base["text_color"] = _sanitize_hex_color(raw.get("text_color"), pal_defaults["text_color"])
    logo = str(raw.get("logo_url") or "").strip()[:512]
    if logo and not re.match(r"^(https?://|data:image/(png|jpeg|svg\+xml|webp);base64,)", logo, re.I):
        logo = ""
    base["logo_url"] = logo
    for k in ("show_copy_ip", "show_support", "show_netcheck", "show_reboot_banner"):
        if k in raw:
            base[k] = bool(raw.get(k))
    links_in = raw.get("custom_links")
    links_out: list[dict[str, str]] = []
    if isinstance(links_in, list):
        for item in links_in[:8]:
            if not isinstance(item, dict):
                continue
            lbl = str(item.get("label") or "").strip()[:48]
            url = str(item.get("url") or "").strip()[:512]
            if lbl and re.match(r"^(https?://|mailto:)", url, re.I):
                links_out.append({"label": lbl, "url": url})
    base["custom_links"] = links_out
    return base


_LAST_AUTO_REFRESH_TS: float = 0.0


def _maybe_auto_refresh_release(data_dir: Path, min_interval_sec: float = 1800.0) -> None:
    """Refresh auto_update.target_version & SHA256SUMS from GitHub Releases automatically every 30m."""
    global _LAST_AUTO_REFRESH_TS
    now = time.time()
    if now - _LAST_AUTO_REFRESH_TS < min_interval_sec:
        return
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        pol = st.get("auto_update") or _default_update_policy()
        if not pol.get("enabled", True):
            return
        repo = str(pol.get("repo") or "stsfin/lannoc")
    _LAST_AUTO_REFRESH_TS = now
    import threading

    def _refresh() -> None:
        try:
            fetch_github_agent_release(data_dir, repo=repo)
        except Exception as exc:  # network/GitHub errors must not kill the caller; record them
            _append_audit(data_dir, {"action": "rmm_release_refresh_failed", "repo": repo, "error": str(exc)[:300], "actor": "system"})

    threading.Thread(target=_refresh, name="lannoc-rmm-release-refresh", daemon=True).start()


def request_force_agent_update(data_dir: Path, agent_id: str, actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag or ag.get("revoked"):
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Unknown or revoked agent"}
        pol = st.get("auto_update") or _default_update_policy()
        has_bins = bool(pol.get("target_version") and (pol.get("binaries") or {}))
    # Refresh latest GitHub release metadata if binaries aren't cached yet
    if not has_bins:
        try:
            fetch_github_agent_release(data_dir)
        except Exception:
            pass
    with _STATE_LOCK:
        st = _load_state(data_dir)
        ag = st.get("agents", {}).get(agent_id)
        if not ag:
            return {"ok": False, "error_key": "commonErrAgentNotFound", "error": "Agent not found"}
        pol = st.get("auto_update") or _default_update_policy()
        tgt = str(pol.get("target_version") or "").strip().lstrip("v")
        ag["force_update_requested"] = True
        ag["force_update_requested_at"] = _now_iso()
        _save_state(data_dir, st)
        hostname = str(ag.get("hostname") or agent_id)
    _append_audit(data_dir, {"action": "rmm_force_update_requested", "agent_id": agent_id, "hostname": hostname, "target_version": tgt, "actor": actor})
    return {"ok": True, "agent_id": agent_id, "target_version": tgt, "message_key": "epPageForceUpdQueued", "message": f"Signed force-update queued for {hostname} (target v{tgt or 'latest'}) on next heartbeat."}


def get_update_policy(data_dir: Path) -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state_ro(data_dir)
        return {"ok": True, "policy": _private_copy(st.get("auto_update") or _default_update_policy())}


def public_update_policy(policy: dict[str, Any]) -> dict[str, Any]:
    """The policy for the console: whether an uninstall PIN is set, not its hash (a short PIN is quickly guessed from it)."""
    return {**{k: v for k, v in policy.items() if k != "win_uninstall_pin_hash"}, "win_uninstall_pin_set": bool(policy.get("win_uninstall_pin_hash"))}


def save_update_policy(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    with _STATE_LOCK:
        st = _load_state(data_dir)
        pol = _default_update_policy()
        pol.update(st.get("auto_update") or {})
        if "enabled" in body:
            pol["enabled"] = bool(body.get("enabled"))
        if "target_version" in body:
            pol["target_version"] = str(body.get("target_version") or "").strip().lstrip("v")[:32]
        if "repo" in body and str(body.get("repo") or "").strip():
            repo = str(body.get("repo")).strip()
            if not re.fullmatch(r"[A-Za-z0-9-]{1,39}/(?!\.\.?$)[A-Za-z0-9._-]{1,100}", repo):
                return {"ok": False, "error_key": "agentUpdErrRepo", "error": "Write the GitHub repository as owner/name."}
            pol["repo"] = repo
        if "win_show_tray_icon" in body:
            pol["win_show_tray_icon"] = bool(body.get("win_show_tray_icon"))
        if "win_tray_icon_path" in body:
            pol["win_tray_icon_path"] = str(body.get("win_tray_icon_path") or r"C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico").strip()[:260]
        if "win_tray_theme" in body and isinstance(body.get("win_tray_theme"), dict):
            pol["win_tray_theme"] = _sanitize_tray_theme(body.get("win_tray_theme"))
        else:
            pol["win_tray_theme"] = _sanitize_tray_theme(pol.get("win_tray_theme"))
        if body.get("clear_win_uninstall_pin"):
            pol["win_uninstall_pin_hash"] = ""
        elif str(body.get("win_uninstall_pin") or "").strip():
            raw_pin = str(body.get("win_uninstall_pin")).strip()[:64]
            pol["win_uninstall_pin_hash"] = _sha256_hex(raw_pin)
        pol["win_uninstall_pin_set"] = bool(pol.get("win_uninstall_pin_hash"))
        if isinstance(body.get("binaries"), dict):
            bins = pol.setdefault("binaries", {})
            for plat in ("linux-x86_64", "linux-aarch64", "linux-arm", "windows-x86_64", "windows-aarch64", "macos-x86_64", "macos-aarch64"):
                if isinstance(body["binaries"].get(plat), dict):
                    b = body["binaries"][plat]
                    bins[plat] = {
                        "url": str(b.get("url") or "").strip()[:512],
                        "sha256": str(b.get("sha256") or "").strip().lower()[:64],
                    }
        st["auto_update"] = pol
        _save_state(data_dir, st)
        _append_audit(data_dir, {
            "actor": actor,
            "action": "auto_update_policy_saved",
            "enabled": pol["enabled"],
            "target_version": pol["target_version"],
        })
        return {"ok": True, "policy": pol}


_AGENT_PLATFORM_SUFFIXES: dict[str, str] = {
    "linux-x86_64": "linux-x86_64",
    "linux-aarch64": "linux-aarch64",
    "linux-arm": "linux-armv6",
    "windows-x86_64": "windows-x86_64.exe",
    "windows-aarch64": "windows-aarch64.exe",
    "macos-x86_64": "macos-x86_64",
    "macos-aarch64": "macos-aarch64",
    "macos-support": "macos-support.zip",  # not an agent: the app for support with a PIN (z9_sos.py)
}
_AGENT_NAME_PREFIXES: tuple[str, ...] = ("z9-agent-", "lannoc-agent-")
_AGENT_SUMS_FILES: tuple[str, ...] = ("z9-agent-SHA256SUMS.txt", "lannoc-agent-SHA256SUMS.txt")


def _resolve_release_binaries(
    clean_repo: str,
    tag: str,
    assets: dict[str, str],
    sha_map: dict[str, str],
) -> dict[str, dict[str, str]]:
    """Map each platform to its download URL and SHA-256, preferring z9-agent-* over lannoc-agent-*."""
    bins: dict[str, dict[str, str]] = {}
    for plat, suffix in _AGENT_PLATFORM_SUFFIXES.items():
        candidates = [f"{prefix}{suffix}" for prefix in _AGENT_NAME_PREFIXES]
        # A program without a checksum cannot be installed, so one that has it goes first.
        chosen = next((c for c in candidates if c in assets and c in sha_map), "") or next((c for c in candidates if c in assets or c in sha_map), candidates[-1])
        bins[plat] = {
            "url": assets.get(chosen, f"https://github.com/{clean_repo}/releases/download/{tag}/{chosen}" if tag else ""),
            "sha256": sha_map.get(chosen, ""),
        }
    return bins


def fetch_github_agent_release(data_dir: Path, repo: str = "", timeout: float = 12.0) -> dict[str, Any]:
    """Fetch latest GitHub Release tag and z9-agent / lannoc-agent SHA256SUMS.txt to populate signed auto-update hashes."""
    clean_repo = (repo or str(get_update_policy(data_dir)["policy"].get("repo") or "stsfin/lannoc")).strip().strip("/")
    api_url = f"https://api.github.com/repos/{clean_repo}/releases/latest"
    req = urllib.request.Request(api_url, headers={"User-Agent": "LAN-NOC-RMM/1.0", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        rel = json.loads(r.read().decode("utf-8"))
    tag = str(rel.get("tag_name") or "").strip()
    ver = tag.lstrip("v")
    assets = {str(a.get("name") or ""): str(a.get("browser_download_url") or "") for a in (rel.get("assets") or [])}
    sha_map: dict[str, str] = {}
    # Read legacy sums first, then z9-agent sums so z9-agent entries take precedence if both exist.
    for sums_name in reversed(_AGENT_SUMS_FILES):
        sums_url = assets.get(sums_name, "")
        if not sums_url:
            continue
        sreq = urllib.request.Request(sums_url, headers={"User-Agent": "LAN-NOC-RMM/1.0"})
        with urllib.request.urlopen(sreq, timeout=timeout) as sr:
            for line in sr.read().decode("utf-8", "replace").splitlines():
                parts = line.strip().split()
                if len(parts) >= 2 and len(parts[0]) == 64:
                    sha_map[parts[1].lstrip("*")] = parts[0].lower()

    bins = _resolve_release_binaries(clean_repo, tag, assets, sha_map)

    with _STATE_LOCK:
        st = _load_state(data_dir)
        pol = _default_update_policy()
        pol.update(st.get("auto_update") or {})
        pol["repo"] = clean_repo
        if ver:
            pol["target_version"] = ver
        pol["last_checked_at"] = _now_iso()
        pol["binaries"] = bins
        st["auto_update"] = pol
        _save_state(data_dir, st)
        return {"ok": True, "tag": tag, "policy": public_update_policy(pol), "found_checksums": len(sha_map)}
