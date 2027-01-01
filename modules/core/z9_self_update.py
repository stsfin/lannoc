#!/usr/bin/env python3
"""
Z9 Control Center — Zero-Dependency Self-Update Manager
Supports:
  - Native Git checkout (git fetch + git pull --ff-only + os.execv restart)
  - Windows Standalone Installer (downloads Z9-Setup-*.exe & runs /SILENT); as a service the RMM agent runs it, see z9_service_update.py
  - Docker / Kubernetes (Watchtower/Portainer webhook trigger or copyable CLI command)
Pure Python 3.12 stdlib only.
"""
from __future__ import annotations

import json
import os
import pathlib
import platform
import re
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from z9_common import KeyedError, open_url, secret_for, service_refused
from z9_external_lookups import lookup_allowed
from z9_service_update import hand_over, local_agent

STORE_URL = "https://apps.microsoft.com/detail/9PKNHV8DW20V"
_CACHE_LOCK = threading.Lock()
_RELEASE_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_CACHE_TTL_SEC = 4 * 3600  # 4 hours


def _parse_ver(v: str) -> tuple[int, int, int]:
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", str(v or ""))
    if not m:
        return (0, 0, 0)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def detect_runtime_mode(app_dir: pathlib.Path) -> str:
    if getattr(sys, "frozen", False) and platform.system().lower().startswith("win"):
        # both set by packaging/windows/z9_win.py
        return "windows_store" if os.environ.get("Z9_STORE_APP") else "windows_service" if os.environ.get("Z9_WINDOWS_SERVICE") else "windows_exe"
    if os.environ.get("KUBERNETES_SERVICE_HOST"):
        return "kubernetes"
    if pathlib.Path("/.dockerenv").exists():
        return "docker"
    if (app_dir / ".git").exists():
        return "git"
    return "manual"


def get_update_config(saved: dict[str, Any], mask_secret: bool = True) -> dict[str, Any]:
    u = (saved or {}).get("selfUpdate") if isinstance((saved or {}).get("selfUpdate"), dict) else {}
    tok = str(u.get("webhookToken") or "")
    return {
        "autoCheck": bool(u.get("autoCheck", True)),
        "webhookUrl": str(u.get("webhookUrl") or ""),
        "webhookToken": "" if mask_secret else tok,
        "hasToken": bool(tok),
    }


def _validate_webhook_url(raw: str) -> str:
    u = str(raw or "").strip()
    if not u:
        return ""
    parsed = urllib.parse.urlparse(u)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError("Update webhook URL must use http:// or https:// with a valid host")
    if parsed.hostname in ("169.254.169.254", "metadata.google.internal"):
        raise ValueError("Cloud metadata hosts are not allowed for webhook URLs")
    return u


def save_update_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = get_update_config(saved, mask_secret=False)
    if "autoCheck" in body:
        cur["autoCheck"] = bool(body["autoCheck"])
    if "webhookUrl" in body and isinstance(body["webhookUrl"], str):
        new = _validate_webhook_url(body["webhookUrl"])
        if new and not body.get("clearWebhookToken"):
            cur["webhookToken"] = secret_for(body.get("webhookToken"), cur["webhookToken"], new, cur["webhookUrl"])
        elif not new:
            cur["webhookToken"] = ""  # it belongs to the address
        cur["webhookUrl"] = new
    if "webhookToken" in body:
        tok = str(body.get("webhookToken") or "").strip()
        if tok or body.get("clearWebhookToken"):
            cur["webhookToken"] = tok
    saved["selfUpdate"] = {
        "autoCheck": cur["autoCheck"],
        "webhookUrl": cur["webhookUrl"],
        "webhookToken": cur["webhookToken"],
    }
    return get_update_config(saved, mask_secret=True)


def _windows_installer(assets: Any) -> tuple[str, str, str]:
    """Name, address and address of the checksums. A release has the same file as Z9-Setup and, before 6.0, only as LAN-NOC-Setup."""
    urls = {str(a.get("name") or ""): str(a.get("browser_download_url") or "") for a in assets or [] if isinstance(a, dict)}
    found = [(n, urls[n], urls.get(f"{kind}-SHA256SUMS.txt", "")) for kind in ("Z9-Setup", "LAN-NOC-Setup")
             for n in urls if n.startswith(f"{kind}-") and n.endswith(".exe")]
    return next((f for f in found if f[2]), found[0] if found else ("", "", ""))  # rather one that can be checked


def _restart_command(mode: str) -> str:
    if mode == "kubernetes":
        return f"kubectl rollout restart deployment/{os.environ.get('Z9_DEPLOYMENT') or 'lannoc'}"
    return "docker compose pull && docker compose up -d" if mode == "docker" else "git pull --ff-only"


def check_latest_release(current_version: str, app_dir: pathlib.Path, saved: dict[str, Any], force: bool = False,
                         data_dir: pathlib.Path | None = None) -> dict[str, Any]:
    if not lookup_allowed(saved, "updateCheck"):
        return {
            "ok": True,
            "disabled": True,
            "checkOff": True,
            "currentVersion": current_version,
            "latestVersion": "",
            "updateAvailable": False,
            "mode": detect_runtime_mode(app_dir),
            "config": get_update_config(saved, mask_secret=True),
        }
    mode = detect_runtime_mode(app_dir)
    ucfg = get_update_config(saved, mask_secret=True)
    now = time.time()
    rel = None
    with _CACHE_LOCK:
        if not force and _RELEASE_CACHE["data"] and (now - _RELEASE_CACHE["ts"]) < _CACHE_TTL_SEC:
            rel = _RELEASE_CACHE["data"]

    if rel is None:
        req = urllib.request.Request(
            "https://api.github.com/repos/stsfin/lannoc/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": f"LAN-NOC/{current_version}"},
        )
        with urllib.request.urlopen(req, timeout=10, context=ssl.create_default_context()) as resp:
            try:
                rel = json.loads(resp.read().decode("utf-8", errors="replace"))
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"GitHub release API returned invalid JSON: {exc}") from exc
        with _CACHE_LOCK:
            _RELEASE_CACHE["data"] = rel
            _RELEASE_CACHE["ts"] = now

    tag = str(rel.get("tag_name") or "").strip()
    latest_ver = tag.lstrip("v")
    cur_t = _parse_ver(current_version)
    lat_t = _parse_ver(latest_ver)
    avail = lat_t > cur_t

    win_name, win_url, sums_url = _windows_installer(rel.get("assets"))
    can_one_click = (mode in ("git", "windows_exe") or (mode in ("docker", "kubernetes") and bool(ucfg.get("webhookUrl")))
                     or (mode == "windows_service" and bool(local_agent(data_dir))))
    return {
        "ok": True,
        "currentVersion": current_version,
        "latestVersion": latest_ver or current_version,
        "tagName": tag,
        "updateAvailable": avail,
        "releaseUrl": str(rel.get("html_url") or "https://github.com/stsfin/lannoc/releases"),
        "releaseTitle": str(rel.get("name") or tag),
        "releaseNotes": str(rel.get("body") or "")[:2000],
        "storeUrl": STORE_URL if mode == "windows_store" else "",
        "windowsAssetUrl": "" if mode == "windows_store" else win_url,  # it would become a second copy beside the one from the Store
        "windowsAssetName": win_name,
        "windowsSha256SumsUrl": sums_url,
        "runtimeMode": mode,
        "canOneClick": can_one_click,
        "hasWebhook": bool(ucfg.get("webhookUrl")),
        "cliHint": "" if mode in ("windows_store", "windows_service") else _restart_command(mode),
    }


class SafetyBackupError(RuntimeError):
    """The backup before the update failed, so the update was not started."""
    error_key = "selfUpdBackupFailed"


_UPDATE_LOCK = threading.Lock()
_LAST_UPDATE: dict[str, Any] = {"ts": 0.0, "result": None}


def perform_self_update(
    saved: dict[str, Any],
    app_dir: pathlib.Path,
    current_version: str,
    backup_fn: Callable[[], None] | None = None,
    data_dir: pathlib.Path | None = None,
    actor: str = "admin",
) -> dict[str, Any]:
    """One update at a time: a second request within a minute gets the answer of the one that was just started."""
    with _UPDATE_LOCK:
        if _LAST_UPDATE["result"] and time.monotonic() - _LAST_UPDATE["ts"] < 60:
            return dict(_LAST_UPDATE["result"])
        res = _run_self_update(saved, app_dir, current_version, backup_fn, data_dir, actor)
        _LAST_UPDATE.update({"ts": time.monotonic(), "result": res})
        return res


def _run_self_update(
    saved: dict[str, Any],
    app_dir: pathlib.Path,
    current_version: str,
    backup_fn: Callable[[], None] | None = None,
    data_dir: pathlib.Path | None = None,
    actor: str = "admin",
) -> dict[str, Any]:
    mode = detect_runtime_mode(app_dir)
    ucfg = get_update_config(saved, mask_secret=False)
    if mode == "windows_store":
        raise KeyedError("updModeStore", "Microsoft Store: the Store installs new versions")
    agent = local_agent(data_dir) if mode == "windows_service" else ""
    if mode == "windows_service" and not agent:  # its own account is no administrator
        raise KeyedError("updModeService", "Windows service: download the new installer and run it on the server")
    if mode in ("windows_exe", "windows_service") and not lookup_allowed(saved, "updateCheck"):  # the installer is found through GitHub
        raise KeyedError("extLkDisabled", "This outside lookup is turned off in Settings → Security & API → Outside Lookups.")

    # Always create a safety backup first
    if backup_fn:
        try:
            backup_fn()
        except Exception as exc:
            raise SafetyBackupError(f"The safety backup could not be made, so the update was not started. ({exc})") from exc

    if mode == "git":
        proc_f = subprocess.run(["git", "-C", str(app_dir), "fetch"], capture_output=True, text=True, timeout=45)
        if proc_f.returncode != 0:
            raise RuntimeError(f"git fetch failed: {(proc_f.stderr or proc_f.stdout).strip()[:240]}")
        proc_p = subprocess.run(["git", "-C", str(app_dir), "pull", "--ff-only"], capture_output=True, text=True, timeout=60)
        if proc_p.returncode != 0:
            raise RuntimeError(f"git pull failed: {(proc_p.stderr or proc_p.stdout).strip()[:240]}")

        def _restart_later() -> None:
            time.sleep(1.5)
            try:
                os.execv(sys.executable, [sys.executable, *sys.argv])
            except Exception:
                os._exit(0)

        threading.Thread(target=_restart_later, daemon=True, name="lannoc-self-restart").start()
        return {
            "ok": True,
            "mode": "git",
            "restarting": True,
            "output": (proc_p.stdout or "Updated via git pull").strip()[:400],
        }

    if mode in ("windows_exe", "windows_service"):
        import hashlib, re as _re
        info = check_latest_release(current_version, app_dir, saved, force=True)
        url = str(info.get("windowsAssetUrl") or "").strip()
        sums_url = str(info.get("windowsSha256SumsUrl") or "").strip()
        asset_name = str(info.get("windowsAssetName") or "").strip()
        if not url:
            raise RuntimeError("No Windows installer (.exe) found on latest GitHub Release")
        allowed_hosts = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
        parsed_u = urllib.parse.urlparse(url)
        if parsed_u.scheme != "https" or parsed_u.hostname not in allowed_hosts:
            raise RuntimeError(f"Refusing untrusted installer download host: {parsed_u.hostname}")
        if not sums_url:
            raise RuntimeError("The release has no checksums for the installer — refusing unverified installer execution")
        parsed_s = urllib.parse.urlparse(sums_url)
        if parsed_s.scheme != "https" or parsed_s.hostname not in allowed_hosts:
            raise RuntimeError(f"Refusing untrusted checksum host: {parsed_s.hostname}")
        req_s = urllib.request.Request(sums_url, headers={"User-Agent": f"LAN-NOC/{current_version}"})
        with urllib.request.urlopen(req_s, timeout=30, context=ssl.create_default_context()) as rs:
            sums_txt = rs.read().decode("utf-8", errors="replace")
        expected_sha = ""
        for line in sums_txt.splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[-1].lstrip("*") == asset_name and _re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
                expected_sha = parts[0].lower()
                break
        if not expected_sha:
            raise RuntimeError(f"SHA-256 entry for {asset_name} not found in the checksums of the release")
        req = urllib.request.Request(url, headers={"User-Agent": f"LAN-NOC/{current_version}"})
        with urllib.request.urlopen(req, timeout=180, context=ssl.create_default_context()) as resp:
            data = resp.read()
        if len(data) < 100_000 or not data.startswith(b"MZ"):
            raise RuntimeError("Downloaded file is not a valid Windows installer executable")
        actual_sha = hashlib.sha256(data).hexdigest().lower()
        if actual_sha != expected_sha:
            raise RuntimeError(f"Windows installer SHA-256 mismatch (expected {expected_sha[:12]}…, got {actual_sha[:12]}…)")
        if data_dir and agent:
            res = hand_over(data_dir, agent, data, actor)
            return {**res, "mode": mode, "restarting": True, "sha256Verified": True} if res.get("ok") else res
        safe_ver = _re.sub(r"[^0-9A-Za-z._-]", "", str(info.get("latestVersion") or "latest")) or "latest"
        priv_dir = pathlib.Path(tempfile.mkdtemp(prefix="lannoc_update_"))
        out_path = priv_dir / f"Z9-Setup-{safe_ver}.exe"
        out_path.write_bytes(data)
        subprocess.Popen([str(out_path), "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"])
        return {
            "ok": True,
            "mode": "windows_exe",
            "restarting": True,
            "installerPath": str(out_path),
            "version": safe_ver,
            "sha256Verified": True,
        }

    if mode in ("docker", "kubernetes"):
        hook = _validate_webhook_url(str(ucfg.get("webhookUrl") or ""))
        if not hook:
            raise RuntimeError(
                "Configure a Watchtower / Portainer Update Webhook URL or run: "
                + _restart_command(mode)
            )
        hdrs = {"User-Agent": f"LAN-NOC/{current_version}"}
        if ucfg.get("webhookToken"):
            hdrs["Authorization"] = f"Bearer {ucfg['webhookToken']}"
        req = urllib.request.Request(hook, data=b"{}", headers={**hdrs, "Content-Type": "application/json"}, method="POST")
        with open_url(req, 20) as resp:
            return {"ok": True, "mode": "webhook", "restarting": True, "status": resp.status}

    raise RuntimeError("Automatic self-update is unavailable for this installation method; download the latest release from GitHub.")


_update_cache: dict[str, Any] = {"ts": 0.0, "data": None}


def _parse_semver(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(tag or ""))
    return tuple(int(x) for x in nums[:4]) if nums else (0,)


def update_check_failed(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, urllib.error.HTTPError):
        return service_refused("GitHub", exc.code, exc.reason).refusal()
    why = str(getattr(exc, "reason", None) or exc)
    return KeyedError("commonWrFailed", f"GitHub did not answer: {why}", {"vendor": "GitHub", "detail": why}).refusal()


def check_github_update(current_version: str, force: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force and _update_cache["data"] and (now - _update_cache["ts"]) < 1800:
        res = dict(_update_cache["data"])
        res["currentVersion"] = current_version
        res["updateAvailable"] = _parse_semver(res.get("latestVersion", "")) > _parse_semver(current_version)
        return res

    url = "https://api.github.com/repos/stsfin/lannoc/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"LAN-NOC/{current_version}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            rel = json.loads(resp.read().decode("utf-8", errors="replace"))
        tag = str(rel.get("tag_name") or "").lstrip("v")
        data = {
            "ok": True,
            "currentVersion": current_version,
            "latestVersion": tag,
            "updateAvailable": _parse_semver(tag) > _parse_semver(current_version),
            "releaseName": str(rel.get("name") or f"v{tag}"),
            "releaseUrl": str(rel.get("html_url") or "https://github.com/stsfin/lannoc/releases"),
            "publishedAt": str(rel.get("published_at") or ""),
            "notes": str(rel.get("body") or "")[:1500],
            "windowsInstallerUrl": _windows_installer(rel.get("assets"))[1],
        }
        _update_cache["ts"] = now
        _update_cache["data"] = data
        return data
    except Exception as exc:
        return {"currentVersion": current_version, "latestVersion": current_version, "updateAvailable": False, **update_check_failed(exc)}


# ── HTTP routes (served through modules/core/z9_router.py) ──────────────
def _forced(req: Any) -> bool:
    return req.query("force").lower() in ("1", "true", "yes")


def _check_is_off(req: Any) -> bool:
    """Turned off in Outside Lookups (never contacts GitHub) or autoCheck off (only when forced)."""
    version = req.service("app_version")
    if not lookup_allowed(req.settings(), "updateCheck"):
        req.send(200, {"ok": True, "disabled": True, "checkOff": True, "currentVersion": version, "latestVersion": "", "updateAvailable": False})
        return True
    if _forced(req) or get_update_config(req.settings())["autoCheck"]:
        return False
    req.send(200, {"ok": True, "checkOff": True, "currentVersion": version, "latestVersion": "", "updateAvailable": False})
    return True


def _route_whats_new(req: Any) -> None:
    if _check_is_off(req):
        return
    req.send(200, check_github_update(req.service("app_version"), force=_forced(req)))


def _route_check(req: Any) -> None:
    if _check_is_off(req):
        return
    version = req.service("app_version")
    try:
        req.send(200, check_latest_release(version, req.service("app_dir"), req.settings(), force=_forced(req), data_dir=req.data_dir))
    except Exception as exc:
        req.send(200, {"ok": False, "currentVersion": version, "updateAvailable": False, **update_check_failed(exc)})


def _route_config(req: Any) -> None:
    cfg = get_update_config(req.settings())
    if not req.http._report_admin_ok():
        cfg["webhookUrl"] = ""  # whoever knows the address can start an update
    req.send(200, {"ok": True, "config": cfg})


def _route_config_save(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_update_config(cur, body))})


def _route_apply(req: Any) -> None:
    version = req.service("app_version")

    def backup() -> None:
        req.service("backups").create_backup(req.topology(), label=f"pre-self-update-{version}")
    try:
        req.body(allow_empty=True)
        res = perform_self_update(req.settings(), req.service("app_dir"), version, backup_fn=backup, data_dir=req.data_dir, actor=req.actor())
        req.send(200 if res.get("ok") else 400, res)
    except SafetyBackupError as exc:
        req.send(400, {"ok": False, "error": str(exc), "error_key": exc.error_key})
    except KeyedError as exc:
        req.send(400, exc.refusal())
    except Exception as exc:
        req.service("log")(f"Self-update failed: {exc}")
        req.send(500, KeyedError("updErrStep", f"The update was not completed: {exc}", {"reason": str(exc)}).refusal())


ROUTES = [
    ("GET", "/api/v25/update-check", _route_whats_new, None),
    ("GET", "/api/v39/update/check", _route_check, None),
    ("GET", "/api/v39/update/config", _route_config, None),
    ("POST", "/api/v39/update/config", _route_config_save, None),
    ("POST", "/api/v39/update/apply", _route_apply, None),

]
