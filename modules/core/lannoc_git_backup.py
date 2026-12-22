#!/usr/bin/env python3
"""
Z9 Control Center — Zero-Dependency Git-Backed Topology & Switch Config History
Supports GitHub, Gitea / Forgejo, and GitLab REST APIs using pure Python stdlib
(no git binary required inside Docker/Linux/Windows).
"""

import base64
import datetime
import json
import pathlib
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_GIT_CFG: Dict[str, Any] = {
    "enabled": False,
    "provider": "github",       # github | gitea | gitlab
    "apiBase": "",              # optional for github; required for gitea/gitlab (e.g. https://git.example.com)
    "repo": "",                 # owner/repo
    "branch": "main",
    "pathPrefix": "lannoc-backups",
    "token": "",
    "autoPushOnSave": False,
    "includeSwitchConfigs": True,
    "verifySsl": True,
    "lastPushAt": None,
    "lastCommitSha": None,
    "lastCommitUrl": None,
    "lastStatus": None,
    "lastError": None,
    "pushHistory": [],
}

_PUSH_LOCK = threading.Lock()
_LAST_AUTO_PUSH_TS = 0.0
_AUTO_PUSH_DEBOUNCE_SEC = 25.0


def get_git_backup_config(settings: Dict[str, Any], mask_secret: bool = True) -> Dict[str, Any]:
    raw = settings.get("gitBackup") if isinstance(settings.get("gitBackup"), dict) else {}
    cfg = dict(DEFAULT_GIT_CFG)
    cfg.update(raw)
    has_tok = bool(cfg.get("token"))
    if mask_secret:
        cfg["token"] = ""
    cfg["hasToken"] = has_tok
    if not isinstance(cfg.get("pushHistory"), list):
        cfg["pushHistory"] = []
    return cfg


def save_git_backup_config(settings: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_git_backup_config(settings, mask_secret=False)
    for k in ("provider", "apiBase", "repo", "branch", "pathPrefix"):
        if k in body and isinstance(body[k], str):
            cur[k] = body[k].strip()
    if cur["provider"] not in ("github", "gitea", "gitlab"):
        cur["provider"] = "github"
    if not cur["branch"]:
        cur["branch"] = "main"
    cur["pathPrefix"] = cur["pathPrefix"].strip("/")
    for bk in ("enabled", "autoPushOnSave", "includeSwitchConfigs", "verifySsl"):
        if bk in body:
            cur[bk] = bool(body[bk])
    tok = str(body.get("token") or "").strip()
    if tok:
        cur["token"] = tok
    settings["gitBackup"] = cur
    return get_git_backup_config(settings, mask_secret=True)


def _ssl_ctx(verify_ssl: bool) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if not verify_ssl:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _http_json(
    url: str,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    payload: Optional[Dict[str, Any]] = None,
    verify_ssl: bool = True,
    timeout: int = 20,
) -> Tuple[int, Any]:
    hdrs = {"User-Agent": "LAN-NOC-GitBackup/3.6", "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx(verify_ssl)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw) if raw else {}
            except Exception:
                return resp.status, {"raw": raw}
    except urllib.error.HTTPError as exc:
        err_raw = exc.read().decode("utf-8", errors="replace")
        try:
            err_obj = json.loads(err_raw)
        except Exception:
            err_obj = {"message": err_raw or exc.reason}
        return exc.code, err_obj


def _provider_base_and_headers(cfg: Dict[str, Any]) -> Tuple[str, Dict[str, str]]:
    prov = cfg.get("provider") or "github"
    tok = str(cfg.get("token") or "").strip()
    if not tok:
        raise ValueError("Personal Access Token is required")
    repo = str(cfg.get("repo") or "").strip().strip("/")
    if not repo or "/" not in repo:
        raise ValueError("Repository must be in owner/repo format")
    base = str(cfg.get("apiBase") or "").strip().rstrip("/")
    if prov == "github":
        base = base or "https://api.github.com"
        return base, {
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
        }
    if prov == "gitea":
        if not base:
            raise ValueError("API Base URL is required for Gitea / Forgejo (e.g. https://git.example.com)")
        if not base.endswith("/api/v1"):
            base = base + "/api/v1"
        return base, {"Authorization": f"token {tok}"}
    if prov == "gitlab":
        base = base or "https://gitlab.com"
        if not base.endswith("/api/v4"):
            base = base + "/api/v4"
        return base, {"PRIVATE-TOKEN": tok}
    raise ValueError(f"Unsupported provider: {prov}")


def test_git_backup(settings: Dict[str, Any], override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = get_git_backup_config(settings, mask_secret=False)
    if override:
        for k in ("provider", "apiBase", "repo", "branch", "pathPrefix", "verifySsl"):
            if k in override and override[k] is not None:
                cfg[k] = override[k].strip() if isinstance(override[k], str) else override[k]
        if override.get("token"):
            cfg["token"] = str(override["token"]).strip()

    base, hdrs = _provider_base_and_headers(cfg)
    prov = cfg["provider"]
    repo = cfg["repo"].strip("/")
    branch = cfg.get("branch") or "main"
    verify = bool(cfg.get("verifySsl", True))

    if prov == "github":
        code, res = _http_json(f"{base}/repos/{repo}", "GET", hdrs, verify_ssl=verify)
        if code != 200:
            raise RuntimeError(f"GitHub HTTP {code}: {res.get('message', res)}")
        return {
            "ok": True,
            "provider": "github",
            "repo": res.get("full_name") or repo,
            "defaultBranch": res.get("default_branch") or branch,
            "private": bool(res.get("private")),
        }
    if prov == "gitea":
        code, res = _http_json(f"{base}/repos/{repo}", "GET", hdrs, verify_ssl=verify)
        if code != 200:
            raise RuntimeError(f"Gitea HTTP {code}: {res.get('message', res)}")
        return {
            "ok": True,
            "provider": "gitea",
            "repo": res.get("full_name") or repo,
            "defaultBranch": res.get("default_branch") or branch,
            "private": bool(res.get("private")),
        }
    if prov == "gitlab":
        enc = urllib.parse.quote(repo, safe="")
        code, res = _http_json(f"{base}/projects/{enc}", "GET", hdrs, verify_ssl=verify)
        if code != 200:
            raise RuntimeError(f"GitLab HTTP {code}: {res.get('message', res)}")
        return {
            "ok": True,
            "provider": "gitlab",
            "repo": res.get("path_with_namespace") or repo,
            "defaultBranch": res.get("default_branch") or branch,
            "private": res.get("visibility") == "private",
        }
    raise RuntimeError(f"Unsupported provider: {prov}")


def _upsert_file_github(
    base: str, hdrs: Dict[str, str], repo: str, branch: str, path: str, content_bytes: bytes, message: str, verify: bool
) -> Tuple[str, Optional[str]]:
    url = f"{base}/repos/{repo}/contents/{urllib.parse.quote(path, safe='/')}"
    code, existing = _http_json(f"{url}?ref={urllib.parse.quote(branch)}", "GET", hdrs, verify_ssl=verify)
    sha = existing.get("sha") if code == 200 and isinstance(existing, dict) else None
    payload: Dict[str, Any] = {
        "message": message,
        "content": base64.b64encode(content_bytes).decode("ascii"),
        "branch": branch,
    }
    if sha:
        payload["sha"] = sha
    pcode, res = _http_json(url, "PUT", hdrs, payload=payload, verify_ssl=verify)
    if pcode not in (200, 201):
        raise RuntimeError(f"GitHub PUT {path} failed ({pcode}): {res.get('message', res)}")
    commit = res.get("commit") if isinstance(res, dict) else {}
    return str(commit.get("sha") or "")[:12], commit.get("html_url")


def _upsert_file_gitea(
    base: str, hdrs: Dict[str, str], repo: str, branch: str, path: str, content_bytes: bytes, message: str, verify: bool
) -> Tuple[str, Optional[str]]:
    url = f"{base}/repos/{repo}/contents/{urllib.parse.quote(path, safe='/')}"
    code, existing = _http_json(f"{url}?ref={urllib.parse.quote(branch)}", "GET", hdrs, verify_ssl=verify)
    sha = existing.get("sha") if code == 200 and isinstance(existing, dict) else None
    payload: Dict[str, Any] = {
        "message": message,
        "content": base64.b64encode(content_bytes).decode("ascii"),
        "branch": branch,
    }
    method = "PUT" if sha else "POST"
    if sha:
        payload["sha"] = sha
    pcode, res = _http_json(url, method, hdrs, payload=payload, verify_ssl=verify)
    if pcode not in (200, 201):
        raise RuntimeError(f"Gitea {method} {path} failed ({pcode}): {res.get('message', res)}")
    commit = res.get("commit") if isinstance(res, dict) else {}
    return str(commit.get("sha") or "")[:12], commit.get("html_url")


def _upsert_file_gitlab(
    base: str, hdrs: Dict[str, str], repo: str, branch: str, path: str, content_bytes: bytes, message: str, verify: bool
) -> Tuple[str, Optional[str]]:
    enc_repo = urllib.parse.quote(repo, safe="")
    enc_path = urllib.parse.quote(path, safe="")
    url = f"{base}/projects/{enc_repo}/repository/files/{enc_path}"
    code, _ = _http_json(f"{url}?ref={urllib.parse.quote(branch)}", "GET", hdrs, verify_ssl=verify)
    method = "PUT" if code == 200 else "POST"
    payload = {
        "branch": branch,
        "content": base64.b64encode(content_bytes).decode("ascii"),
        "encoding": "base64",
        "commit_message": message,
    }
    pcode, res = _http_json(url, method, hdrs, payload=payload, verify_ssl=verify)
    if pcode not in (200, 201):
        raise RuntimeError(f"GitLab {method} {path} failed ({pcode}): {res.get('message', res)}")
    return str(res.get("commit_id") or res.get("branch") or "ok")[:12], None


def push_git_backup(
    settings: Dict[str, Any],
    topology: Dict[str, Any],
    data_dir: pathlib.Path,
    reason: str = "Manual backup",
) -> Dict[str, Any]:
    with _PUSH_LOCK:
        cfg = get_git_backup_config(settings, mask_secret=False)
        base, hdrs = _provider_base_and_headers(cfg)
        prov = cfg["provider"]
        repo = cfg["repo"].strip("/")
        branch = cfg.get("branch") or "main"
        prefix = (cfg.get("pathPrefix") or "").strip("/")
        verify = bool(cfg.get("verifySsl", True))
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        msg = f"LAN NOC backup ({now_iso}): {reason}"

        files_to_push: List[Tuple[str, bytes]] = []
        topo_json = json.dumps(topology, indent=2, ensure_ascii=False, sort_keys=True).encode("utf-8")
        topo_path = f"{prefix}/topology.json" if prefix else "topology.json"
        files_to_push.append((topo_path, topo_json))

        if cfg.get("includeSwitchConfigs", True):
            try:
                import lannoc_config_backup
                raw_cb = lannoc_config_backup.export_for_git(data_dir)
                if raw_cb:
                    cb_bytes = json.dumps(raw_cb, indent=2, ensure_ascii=False, sort_keys=True).encode("utf-8")
                    cb_path = f"{prefix}/switch-configs.json" if prefix else "switch-configs.json"
                    files_to_push.append((cb_path, cb_bytes))
            except Exception:
                pass

        upsert_fn = {
            "github": _upsert_file_github,
            "gitea": _upsert_file_gitea,
            "gitlab": _upsert_file_gitlab,
        }[prov]

        last_sha = ""
        last_url = None
        pushed_paths: List[str] = []
        try:
            for fpath, fbytes in files_to_push:
                sha, url = upsert_fn(base, hdrs, repo, branch, fpath, fbytes, msg, verify)
                last_sha = sha or last_sha
                last_url = url or last_url
                pushed_paths.append(fpath)
        except Exception as exc:
            cfg["lastStatus"] = "error"
            cfg["lastError"] = str(exc)
            settings["gitBackup"] = cfg
            raise

        entry = {
            "pushedAt": now_iso,
            "sha": last_sha,
            "url": last_url,
            "files": pushed_paths,
            "reason": reason,
        }
        hist = list(cfg.get("pushHistory") or [])
        hist.insert(0, entry)
        cfg["pushHistory"] = hist[:10]
        cfg["lastPushAt"] = now_iso
        cfg["lastCommitSha"] = last_sha
        cfg["lastCommitUrl"] = last_url
        cfg["lastStatus"] = "ok"
        cfg["lastError"] = None
        settings["gitBackup"] = cfg
        return {
            "ok": True,
            "commitSha": last_sha,
            "commitUrl": last_url,
            "filesPushed": pushed_paths,
            "pushedAt": now_iso,
        }


_PUSH_STATUS_KEYS = ("pushHistory", "lastPushAt", "lastCommitSha", "lastCommitUrl", "lastStatus", "lastError")


def apply_push_status(target: Dict[str, Any], pushed: Dict[str, Any]) -> Dict[str, Any]:
    """Copy only a push's result (status, error, commit, history) from the settings copy the push ran on into `target`,
    the settings as they are now. A push can take seconds; writing the whole old copy back would undo every setting
    saved meanwhile."""
    src = pushed.get("gitBackup") if isinstance(pushed.get("gitBackup"), dict) else {}
    cur = dict(target.get("gitBackup") or {}) if isinstance(target.get("gitBackup"), dict) else {}
    for k in _PUSH_STATUS_KEYS:
        if k in src:
            cur[k] = src[k]
    target["gitBackup"] = cur
    return target


def maybe_schedule_auto_push(
    settings_loader,
    settings_saver,
    topology: Dict[str, Any],
    data_dir: pathlib.Path,
    settings_updater=None,
) -> None:
    """Non-blocking debounced Git auto-push when topology is saved."""
    global _LAST_AUTO_PUSH_TS
    try:
        settings = settings_loader()
        cfg = get_git_backup_config(settings, mask_secret=False)
        if not cfg.get("enabled") or not cfg.get("autoPushOnSave") or not cfg.get("token") or not cfg.get("repo"):
            return
        now = time.time()
        if now - _LAST_AUTO_PUSH_TS < _AUTO_PUSH_DEBOUNCE_SEC:
            return
        _LAST_AUTO_PUSH_TS = now
        topo_copy = json.loads(json.dumps(topology))

        def _bg():
            try:
                st = settings_loader()
            except Exception:
                return
            try:
                push_git_backup(st, topo_copy, data_dir, reason="Auto-push on topology save")
            except Exception:
                pass  # the error is in st and is saved below
            try:
                if settings_updater is not None:
                    settings_updater(lambda fresh: apply_push_status(fresh, st))
                else:
                    settings_saver(apply_push_status(settings_loader(), st))
            except Exception:
                pass

        threading.Thread(target=_bg, daemon=True, name="lannoc-git-autopush").start()
    except Exception:
        pass


def fetch_git_topology_at_sha(settings: Dict[str, Any], ref: str) -> Dict[str, Any]:
    """Fetch topology.json at a specific Git commit SHA / ref from GitHub, Gitea, or GitLab."""
    cfg = get_git_backup_config(settings, mask_secret=False)
    base, hdrs = _provider_base_and_headers(cfg)
    prov = cfg["provider"]
    repo = cfg["repo"].strip("/")
    prefix = (cfg.get("pathPrefix") or "").strip("/")
    topo_path = f"{prefix}/topology.json" if prefix else "topology.json"
    verify = bool(cfg.get("verifySsl", True))
    ref_s = str(ref or cfg.get("branch") or "main").strip()

    if prov in ("github", "gitea"):
        url = f"{base}/repos/{repo}/contents/{urllib.parse.quote(topo_path, safe='/')}?ref={urllib.parse.quote(ref_s)}"
        code, res = _http_json(url, "GET", hdrs, verify_ssl=verify)
        if code != 200 or not isinstance(res, dict) or not res.get("content"):
            raise RuntimeError(f"{prov} GET {topo_path}@{ref_s} failed ({code}): {res.get('message', res)}")
        raw_bytes = base64.b64decode(str(res["content"]).replace("\n", ""))
        return json.loads(raw_bytes.decode("utf-8"))

    if prov == "gitlab":
        enc_repo = urllib.parse.quote(repo, safe="")
        enc_path = urllib.parse.quote(topo_path, safe="")
        url = f"{base}/projects/{enc_repo}/repository/files/{enc_path}?ref={urllib.parse.quote(ref_s)}"
        code, res = _http_json(url, "GET", hdrs, verify_ssl=verify)
        if code != 200 or not isinstance(res, dict) or not res.get("content"):
            raise RuntimeError(f"GitLab GET {topo_path}@{ref_s} failed ({code}): {res.get('message', res)}")
        raw_bytes = base64.b64decode(str(res["content"]).replace("\n", ""))
        return json.loads(raw_bytes.decode("utf-8"))

    raise RuntimeError(f"Unsupported provider: {prov}")


def diff_git_backup_commit(settings: Dict[str, Any], current_topology: Dict[str, Any], sha: str) -> Dict[str, Any]:
    """Compare a past Git commit's topology.json against the current topology."""
    old_topo = fetch_git_topology_at_sha(settings, sha)
    cur_nodes = {str(n.get("id")): n for n in (current_topology or {}).get("nodes") or [] if n.get("id")}
    old_nodes = {str(n.get("id")): n for n in (old_topo or {}).get("nodes") or [] if n.get("id")}
    added_since = [cur_nodes[k].get("name") or k for k in sorted(set(cur_nodes) - set(old_nodes))]
    removed_since = [old_nodes[k].get("name") or k for k in sorted(set(old_nodes) - set(cur_nodes))]
    changed = []
    for k in sorted(set(cur_nodes) & set(old_nodes)):
        if (cur_nodes[k].get("ip"), cur_nodes[k].get("name"), cur_nodes[k].get("room")) != (
            old_nodes[k].get("ip"), old_nodes[k].get("name"), old_nodes[k].get("room")
        ):
            changed.append(old_nodes[k].get("name") or k)
    return {
        "ok": True,
        "sha": sha,
        "commitNodes": len(old_nodes),
        "currentNodes": len(cur_nodes),
        "commitLinks": len((old_topo or {}).get("links") or []),
        "currentLinks": len((current_topology or {}).get("links") or []),
        "addedSinceCommit": added_since[:25],
        "removedSinceCommit": removed_since[:25],
        "changedNodes": changed[:25],
    }


# ── Routes (/api/v36/git-backup: settings, test, push, diff, restore) ──

def _route_git_backup_config_get(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_git_backup_config(req.settings())})


def _route_git_backup_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "config": req.update_settings(lambda cur: save_git_backup_config(cur, body))})


def _route_git_backup_test(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, test_git_backup(req.settings(), body if isinstance(body, dict) else None))


def _route_git_backup_push(req: Any) -> None:
    body = req.body(allow_empty=True)
    reason = str(body.get("reason") or "Manual backup") if isinstance(body, dict) else "Manual backup"
    cur = req.settings()
    try:
        res = push_git_backup(cur, req.topology(), req.data_dir, reason=reason)
    finally:
        # Only the push's own status goes back, also when it failed, so the card can show the error.
        fresh = req.update_settings(lambda now: apply_push_status(now, cur))
    res["config"] = get_git_backup_config(fresh)
    req.send(200, res)


def _route_git_backup_diff(req: Any) -> None:
    body = req.body(allow_empty=False)
    sha = str(body.get("sha") or "").strip()
    req.send(200, diff_git_backup_commit(req.settings(), req.topology(), sha))


def _route_git_backup_restore(req: Any) -> None:
    body = req.body(allow_empty=False)
    sha = str(body.get("sha") or "").strip()
    old_topo = fetch_git_topology_at_sha(req.settings(), sha)
    try:
        req.service("backups").create_snapshot(req.topology(), reason=f"pre-git-restore-{sha[:8]}")
    except Exception:
        pass
    (old_topo.get("meta") or {}).pop("pgVersion", None)
    req.service("save_topology")(old_topo)
    req.send(200, {"ok": True, "sha": sha, "nodes": len(old_topo.get("nodes") or [])})


ROUTES = [
    ("GET",  "/api/v36/git-backup/config",   _route_git_backup_config_get,   None),
    ("POST", "/api/v36/git-backup/config",   _route_git_backup_config_post,  None),
    ("POST", "/api/v36/git-backup/test",     _route_git_backup_test,         None),
    ("POST", "/api/v36/git-backup/push",     _route_git_backup_push,         None),
    ("POST", "/api/v36/git-backup/diff",     _route_git_backup_diff,         None),
    ("POST", "/api/v36/git-backup/restore",  _route_git_backup_restore,      None),
]
