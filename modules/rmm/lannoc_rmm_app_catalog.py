"""App catalog: the built-in and own apps, and installing or removing one on many endpoints."""
from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, list_full
from lannoc_rmm_endpoint_tools import (
    _LOCK, _agent_os_kind, _audit, _load_agents, _now_iso, _queue_agent_cmd,
    _read_json, _write_json, allowed, confirmed_actor, scoped_agent_ids,
)


_CATALOG_PKG_MANAGERS = ("winget", "choco", "apt", "dnf", "pacman", "zypper", "apk", "flatpak", "snap", "brew")

BUILTIN_APP_CATALOG: list[dict[str, Any]] = [
    {"id": "app_7zip", "name": "7-Zip", "category": "Utilities", "winget": "7zip.7zip", "choco": "7zip", "apt": "p7zip-full", "dnf": "p7zip", "pacman": "p7zip", "zypper": "p7zip", "apk": "p7zip", "brew": "sevenzip"},
    {"id": "app_firefox", "name": "Mozilla Firefox", "category": "Browser", "winget": "Mozilla.Firefox", "choco": "firefox", "apt": "firefox", "dnf": "firefox", "pacman": "firefox", "zypper": "MozillaFirefox", "apk": "firefox", "flatpak": "org.mozilla.firefox", "snap": "firefox", "brew": "firefox"},
    {"id": "app_chrome", "name": "Google Chrome", "category": "Browser", "winget": "Google.Chrome", "choco": "googlechrome", "apt": "google-chrome-stable", "dnf": "google-chrome-stable", "flatpak": "com.google.Chrome", "brew": "google-chrome"},
    {"id": "app_vscode", "name": "Visual Studio Code", "category": "Developer", "winget": "Microsoft.VisualStudioCode", "choco": "vscode", "apt": "code", "dnf": "code", "pacman": "code", "zypper": "code", "flatpak": "com.visualstudio.code", "snap": "code", "snap_classic": True, "brew": "visual-studio-code"},
    {"id": "app_git", "name": "Git", "category": "Developer", "winget": "Git.Git", "choco": "git", "apt": "git", "dnf": "git", "pacman": "git", "zypper": "git", "apk": "git", "brew": "git"},
    {"id": "app_notepadpp", "name": "Notepad++", "category": "Utilities", "winget": "Notepad++.Notepad++", "choco": "notepadplusplus", "apt": "", "dnf": "", "brew": ""},
    {"id": "app_vlc", "name": "VLC Media Player", "category": "Media", "winget": "VideoLAN.VLC", "choco": "vlc", "apt": "vlc", "dnf": "vlc", "pacman": "vlc", "zypper": "vlc", "apk": "vlc", "flatpak": "org.videolan.VLC", "snap": "vlc", "brew": "vlc"},
    {"id": "app_wireguard", "name": "WireGuard VPN", "category": "Network", "winget": "WireGuard.WireGuard", "choco": "wireguard", "apt": "wireguard", "dnf": "wireguard-tools", "pacman": "wireguard-tools", "zypper": "wireguard-tools", "apk": "wireguard-tools", "brew": "wireguard-tools"},
    {"id": "app_tailscale", "name": "Tailscale", "category": "Network", "winget": "Tailscale.Tailscale", "choco": "tailscale", "apt": "tailscale", "dnf": "tailscale", "pacman": "tailscale", "zypper": "tailscale", "apk": "tailscale", "brew": "tailscale"},
    {"id": "app_libreoffice", "name": "LibreOffice", "category": "Productivity", "winget": "TheDocumentFoundation.LibreOffice", "choco": "libreoffice-fresh", "apt": "libreoffice", "dnf": "libreoffice", "pacman": "libreoffice-fresh", "zypper": "libreoffice", "flatpak": "org.libreoffice.LibreOffice", "snap": "libreoffice", "brew": "libreoffice"},
    {"id": "app_htop", "name": "htop / System Monitor", "category": "Admin", "winget": "", "apt": "htop", "dnf": "htop", "pacman": "htop", "zypper": "htop", "apk": "htop", "brew": "htop"},
    {"id": "app_curl_jq", "name": "jq JSON CLI", "category": "Admin", "winget": "jqlang.jq", "choco": "jq", "apt": "jq", "dnf": "jq", "pacman": "jq", "zypper": "jq", "apk": "jq", "brew": "jq"},
]


MAX_CUSTOM_APPS = 200
INSTALL_TIMEOUT_SEC = 1800


def _own_apps(data_dir: Path) -> list[dict[str, Any]]:
    rows = _read_json(data_dir / "rmm_app_catalog.json", [])
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def list_software_catalog(data_dir: Path) -> dict[str, Any]:
    deploys = _read_json(data_dir / "rmm_app_deployments.json", [])
    if not isinstance(deploys, list):
        deploys = []
    return {
        "ok": True,
        "catalog": BUILTIN_APP_CATALOG + [{**a, "own": True} for a in _own_apps(data_dir)],
        "deployments": list(reversed(deploys[-100:])),
    }


def _bad_package(name: str) -> KeyedError:
    return KeyedError("v90ErrPackage", f"This is not a package ID: {name[:80]}", {"id": name[:80]})


def save_custom_catalog_app(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    name = str(payload.get("name") or "").strip()[:120]
    if not name or not any(str(payload.get(k) or "").strip() for k in _CATALOG_PKG_MANAGERS):
        raise KeyedError("epErrPkgReq", "Enter a name and at least one package ID.")
    from lannoc_rmm_package_tools import _SAFE_INSTALL_PKG_RE
    for k in _CATALOG_PKG_MANAGERS:
        v = str(payload.get(k) or "").strip()
        if v and not _SAFE_INSTALL_PKG_RE.fullmatch(v):
            raise _bad_package(v)
    given = str(payload.get("id") or "")[:80]
    app = {
        "id": given if given and not any(a["id"] == given for a in BUILTIN_APP_CATALOG) else "app_" + secrets.token_hex(4),
        "name": name,
        "category": str(payload.get("category") or "Custom").strip(),
        **{k: str(payload.get(k) or "").strip() for k in _CATALOG_PKG_MANAGERS},
        "custom": True,
    }
    with _LOCK:
        custom = [c for c in _own_apps(data_dir) if c.get("id") != app["id"]]
        if len(custom) >= MAX_CUSTOM_APPS:
            raise list_full(MAX_CUSTOM_APPS)
        custom.append(app)
        _write_json(data_dir / "rmm_app_catalog.json", custom)
    return {"ok": True, "app": app}


def remove_custom_catalog_app(data_dir: Path, app_id: str) -> dict[str, Any]:
    with _LOCK:
        custom = _own_apps(data_dir)
        left = [c for c in custom if c.get("id") != app_id]
        if len(left) == len(custom):
            raise KeyedError("epErrGone", "This app is not in the list any more.")
        _write_json(data_dir / "rmm_app_catalog.json", left)
    return {"ok": True}


def _linux_script(app: dict[str, Any], act: str) -> str:
    """The package manager of the system first; Snap and Flatpak when it is missing or does not have the package."""
    get = lambda k: str(app.get(k) or "")  # noqa: E731
    add = act == "install"
    own = []
    if get("apt"):
        own.append(("apt-get", "export DEBIAN_FRONTEND=noninteractive; " + (f"apt-get update -qq; apt-get install -y '{get('apt')}'" if add else f"apt-get remove -y '{get('apt')}'")))
    if get("dnf"):
        own += [(m, f"{m} {'install' if add else 'remove'} -y '{get('dnf')}'") for m in ("dnf", "yum")]
    if get("pacman"):
        own.append(("pacman", f"pacman -Sy --noconfirm --needed '{get('pacman')}'" if add else f"pacman -R --noconfirm '{get('pacman')}'"))
    if get("zypper"):
        own.append(("zypper", f"zypper --non-interactive {'install' if add else 'remove'} '{get('zypper')}'"))
    if get("apk"):
        own.append(("apk", f"apk add --no-cache '{get('apk')}'" if add else f"apk del '{get('apk')}'"))
    more = []
    if get("snap"):
        more.append(("snap", f"snap install {'--classic ' if app.get('snap_classic') else ''}'{get('snap')}'" if add else f"snap remove '{get('snap')}'"))
    if get("flatpak"):
        more.append(("flatpak", f"flatpak {'install' if add else 'uninstall'} -y --noninteractive '{get('flatpak')}'"))
    lines = ["r=1; tried="]
    if own:
        lines.append("if " + "; elif ".join(f"command -v {m} >/dev/null 2>&1; then tried=1; {{ {c}; }} && r=0" for m, c in own) + "; fi")
    lines += [f"if [ $r -ne 0 ] && command -v {m} >/dev/null 2>&1; then tried=1; {c} && r=0; fi" for m, c in more]
    # A host with none of the matching package managers must fail, not report success.
    return "\n".join([*lines, "[ -n \"$tried\" ] || echo 'No supported Linux package manager (apt/dnf/pacman/zypper/apk/flatpak/snap) for this package' >&2", "exit $r"])


def deploy_catalog_app(
    data_dir: Path,
    app_id: str,
    action: str = "install",
    agent_ids: list[str] | None = None,
    group_id: str = "",
    customer_id: str = "",
    actor: str = "admin",
    custom_pkg: str = "",
    pkg_manager: str = "",
    os_filter: str = "",
    role_filter: str = "",
    only_agents: set[str] | None = None,
) -> dict[str, Any]:
    """agent_ids None means every endpoint the filters leave; only_agents limits that to the ones the caller may touch."""
    from lannoc_rmm_agent import WINGET_RESOLVE_PS, _SAFE_INSTALL_PKG_RE, brew_as_owner_sh, resolve_group_agent_ids
    act = str(action or "").strip().lower()
    if act not in ("install", "uninstall"):  # "remove" used to install
        raise KeyedError("errUnknownAction", "Unknown action.")
    custom_pkg = str(custom_pkg or "").strip()
    pkg_manager = str(pkg_manager or "").strip().lower()
    if custom_pkg and not _SAFE_INSTALL_PKG_RE.fullmatch(custom_pkg):
        raise _bad_package(custom_pkg)
    if custom_pkg and pkg_manager in _CATALOG_PKG_MANAGERS:
        app = {
            "id": app_id or f"adhoc_{pkg_manager}_{custom_pkg}",
            "name": f"{custom_pkg} ({pkg_manager})",
            **{k: (custom_pkg if k == pkg_manager else "") for k in _CATALOG_PKG_MANAGERS},
        }
    else:
        cat = list_software_catalog(data_dir)["catalog"]
        app = next((a for a in cat if a.get("id") == app_id), None)
        if not app:
            raise KeyedError("epErrGone", "This app is not in the list any more.")
    for k in _CATALOG_PKG_MANAGERS:
        v = str(app.get(k) or "").strip()
        if v and not _SAFE_INSTALL_PKG_RE.fullmatch(v):
            raise _bad_package(v)

    store = _load_agents(data_dir)
    all_agents = store.get("agents") or {}
    # Asset-group membership is computed (members, filters), not stored on the agent.
    group_members: set[str] | None = None
    if group_id:
        grp = next((g for g in (store.get("asset_groups") or []) if isinstance(g, dict) and g.get("id") == group_id), None)
        if not grp:
            raise KeyedError("epErrGone", "This group does not exist any more.")
        group_members = set(resolve_group_agent_ids(store, grp))
    targets: list[tuple[str, dict[str, Any]]] = []
    if agent_ids is not None:
        for aid in agent_ids:
            if aid in all_agents and not all_agents[aid].get("revoked"):
                targets.append((aid, all_agents[aid]))
    else:
        for aid, ag in all_agents.items():
            if not isinstance(ag, dict) or ag.get("revoked"):
                continue
            if customer_id and str(ag.get("customer_id") or "") != customer_id:
                continue
            if group_members is not None and aid not in group_members:
                continue
            if os_filter and _agent_os_kind(ag) != os_filter.lower():
                continue
            if role_filter and str(ag.get("device_role") or "workstation").lower() != role_filter.lower():
                continue
            targets.append((aid, ag))

    if only_agents is not None:
        targets = [t for t in targets if t[0] in only_agents]
    if not targets:
        return {"ok": False, "error_key": "epErrNoTargets", "error": "No endpoint matches. Select at least one."}

    results = []
    for aid, ag in targets:
        os_k = _agent_os_kind(ag)
        if os_k == "windows":
            pkg_w = app.get("winget") or ""
            pkg_c = app.get("choco") or ""
            if not pkg_w and not pkg_c:
                results.append({"agent_id": aid, "status": "skipped", "reason": "No winget or choco package ID"})
                continue
            shell = "powershell"
            wg_args = (f"install --id '{pkg_w}' -e --silent --accept-package-agreements --accept-source-agreements"
                       if act == "install" else f"uninstall --id '{pkg_w}' -e --silent")
            choco_cmd = f"choco {act} '{pkg_c}' -y --no-progress; exit $LASTEXITCODE"
            if pkg_c and (pkg_manager == "choco" or not pkg_w):
                cmd = choco_cmd
            elif pkg_w and pkg_c:
                cmd = (
                    f"{WINGET_RESOLVE_PS}\n"
                    f"if ($wg) {{ & $wg {wg_args}; exit $LASTEXITCODE }} "
                    f"elseif (Get-Command choco -ErrorAction SilentlyContinue) {{ {choco_cmd} }} "
                    f"else {{ Write-Error 'Neither winget nor choco is installed on this Windows host.'; exit 1 }}"
                )
            else:
                cmd = (f"{WINGET_RESOLVE_PS}\n"
                       f"if (-not $wg) {{ Write-Error 'winget is not installed on this Windows host.'; exit 1 }}\n"
                       f"& $wg {wg_args}; exit $LASTEXITCODE")
        elif os_k == "macos":
            pkg = app.get("brew") or ""
            if not pkg:
                results.append({"agent_id": aid, "status": "skipped", "reason": "No Homebrew package ID"})
                continue
            shell = "bash"
            cmd = brew_as_owner_sh(f"{act} '{pkg}'")
        else:
            if not any(app.get(k) for k in ("apt", "dnf", "pacman", "zypper", "apk", "flatpak", "snap")):
                results.append({"agent_id": aid, "status": "skipped", "reason": "No Linux package ID"})
                continue
            shell = "bash"
            cmd = _linux_script(app, act)

        q = _queue_agent_cmd(data_dir, aid, f"App {act.title()}: {app['name']}", shell, cmd, actor=actor, timeout_sec=INSTALL_TIMEOUT_SEC)
        results.append({"agent_id": aid, "hostname": ag.get("hostname") or aid, "status": "queued" if q.get("ok") else "failed", "command_id": q.get("command_id"), "error": q.get("error"),
                        **{k: q[k] for k in ("error_key", "error_params") if q.get(k)}})

    dep_rec = {
        "id": "dep_" + secrets.token_hex(5),
        "app_id": app_id,
        "app_name": app["name"],
        "action": act,
        "actor": actor,
        "ts": _now_iso(),
        "results": results,
    }
    with _LOCK:
        deploys = _read_json(data_dir / "rmm_app_deployments.json", [])
        if not isinstance(deploys, list):
            deploys = []
        deploys.append(dep_rec)
        _write_json(data_dir / "rmm_app_deployments.json", deploys[-200:])
    _audit(data_dir, f"rmm_app_{act}", actor=actor, detail=f"{app['name']} -> {len(results)} endpoint(s)")
    if not any(r["status"] == "queued" for r in results):
        failed = next((r for r in results if r["status"] == "failed"), None)
        why = ({k: failed[k] for k in ("error", "error_key", "error_params") if failed.get(k)} if failed else
               {"error_key": "epErrNoPackage", "error": "The app has no package for the system of the selected endpoints."})
        return {"ok": False, **why, "deployment": dep_rec}
    return {"ok": True, "deployment": dep_rec}


# --- routes --------------------------------------------------------------------------------------------------------

def _route_catalog(req: Any) -> None:
    if allowed(req, "rmm_view", [req.query("agent_id")]):
        res, ids = list_software_catalog(req.data_dir), scoped_agent_ids(req)
        if ids is not None:
            own = [{**d, "results": [r for r in d.get("results") or [] if r.get("agent_id") in ids]} for d in res["deployments"]]
            res["deployments"] = [d for d in own if d["results"]]
        req.send(200, res)


def _route_save(req: Any) -> None:
    body = req.body()
    if allowed(req, "rmm_agent_admin"):
        req.send_result(save_custom_catalog_app(req.data_dir, body))


def _route_remove(req: Any) -> None:
    body = req.body()
    if allowed(req, "rmm_agent_admin"):
        req.send_result(remove_custom_catalog_app(req.data_dir, str(body.get("id") or "")))


def _targets(body: dict[str, Any]) -> list[str] | None:
    """The endpoints a request names. None (all that the filters leave) only when it names none at all: a list that
    arrives empty or damaged must not become the whole fleet."""
    if "agent_ids" not in body and "agent_id" not in body:
        return None
    ids = body.get("agent_ids") if "agent_ids" in body else [body["agent_id"]]
    return [i for i in ids if isinstance(i, str) and i.strip()] if isinstance(ids, list) else []


def _route_deploy(req: Any) -> None:
    body = req.body()
    ids = _targets(body)
    if not allowed(req, "rmm_updates", ids or []) or not (who := confirmed_actor(req, body)):
        return
    req.send_result(deploy_catalog_app(
        req.data_dir,
        str(body.get("app_id") or ""),
        action=str(body.get("action") or "install"),
        agent_ids=ids,
        group_id=str(body.get("group_id") or ""),
        customer_id=str(body.get("customer_id") or ""),
        custom_pkg=str(body.get("custom_pkg") or ""),
        pkg_manager=str(body.get("pkg_manager") or ""),
        os_filter=str(body.get("os_filter") or ""),
        role_filter=str(body.get("role_filter") or ""),
        actor=who,
        only_agents=scoped_agent_ids(req),
    ))


ROUTES = [
    ("GET", "/api/v59/software-catalog", _route_catalog, "rmm"),
    ("POST", "/api/v59/software/save",    _route_save, "rmm"),
    ("POST", "/api/v59/software/remove",  _route_remove, "rmm"),
    ("POST", "/api/v59/software/deploy",  _route_deploy, "rmm"),
]
