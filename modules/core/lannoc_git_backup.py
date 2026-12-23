#!/usr/bin/env python3
"""
Z9 Control Center — Zero-Dependency Git-Backed Topology & Switch Config History
Supports GitHub, Gitea / Forgejo, and GitLab REST APIs using pure Python stdlib
(no git binary required inside Docker/Linux/Windows).
"""

import base64
import datetime
import hashlib
import json
import pathlib
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from lannoc_backup_routes import leave_demo
from lannoc_common import KeyedError, first_node_ip, open_url, secret_for, service_refused, to_float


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
    "lastWarning": None,        # "switchConfigs": the switch configs could not be read, only the map was pushed
    "pushHistory": [],
}

_PUSH_LOCK = threading.Lock()
_LAST_AUTO_PUSH_TS = 0.0
_AUTO_PUSH_DEBOUNCE_SEC = 25.0
_auto_lock = threading.Lock()
_auto_waiting: List[Dict[str, Any]] = []  # the newest map that waits for the next auto-push
_NAMES = {"github": "GitHub", "gitea": "Gitea / Forgejo", "gitlab": "GitLab"}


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


def _server(cfg: Dict[str, Any]) -> str:
    """The address the token is sent to."""
    base = str(cfg.get("apiBase") or "").strip().rstrip("/")
    if base and "://" not in base:
        base = "https://" + base
    return base or {"github": "https://api.github.com", "gitlab": "https://gitlab.com"}.get(str(cfg.get("provider") or "github"), "")


def save_git_backup_config(settings: Dict[str, Any], body: Dict[str, Any]) -> Dict[str, Any]:
    cur = get_git_backup_config(settings, mask_secret=False)
    saved_server = _server(cur)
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
    cur["token"] = secret_for(body.get("token"), cur.get("token"), _server(cur), saved_server)
    settings["gitBackup"] = cur
    return get_git_backup_config(settings, mask_secret=True)


def _http_json(
    url: str,
    method: str = "GET",
    headers: Optional[Dict[str, str]] = None,
    payload: Optional[Dict[str, Any]] = None,
    verify_ssl: bool = True,
    timeout: int = 30,
) -> Tuple[int, Any]:
    hdrs = {"User-Agent": "Z9-Control-Center", "Accept": "application/json", **(headers or {})}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with open_url(req, timeout, insecure=not verify_ssl) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    text = raw.decode("utf-8", errors="replace")
    try:
        answer = json.loads(text) if text else {}
    except ValueError:
        answer = None
    return status, answer if isinstance(answer, dict) else {"message": f"HTTP {status}"}


def _refused(prov: str, status: int, answer: Any) -> KeyedError:
    return service_refused(_NAMES[prov], status, (answer or {}).get("message") or (answer or {}).get("error"))


def _provider_base_and_headers(cfg: Dict[str, Any]) -> Tuple[str, Dict[str, str]]:
    prov = cfg.get("provider") or "github"
    tok = str(cfg.get("token") or "").strip()
    if not tok:
        raise KeyedError("gitErrToken", "Enter a personal access token.")
    if not re.fullmatch(r"[\w.-]+(/[\w.-]+)+", str(cfg.get("repo") or "").strip().strip("/")):
        raise KeyedError("gitErrRepo", "Write the repository as owner/repo.")
    base = _server(cfg)
    if not base:
        raise KeyedError("gitErrBase", "Enter the address of the Gitea or Forgejo server.")
    if prov == "gitea":
        return base if base.endswith("/api/v1") else base + "/api/v1", {"Authorization": f"token {tok}"}
    if prov == "gitlab":
        return base if base.endswith("/api/v4") else base + "/api/v4", {"PRIVATE-TOKEN": tok}
    return base, {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"}


class _Repo:
    """The repository the settings point at."""

    def __init__(self, cfg: Dict[str, Any]) -> None:
        self.base, self.hdrs = _provider_base_and_headers(cfg)
        self.prov = str(cfg["provider"])
        self.name = str(cfg["repo"]).strip().strip("/")
        self.branch = str(cfg.get("branch") or "main")
        self.verify = bool(cfg.get("verifySsl", True))
        self.root = f"{self.base}/projects/{urllib.parse.quote(self.name, safe='')}" if self.prov == "gitlab" else f"{self.base}/repos/{self.name}"

    def ask(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None, accept: str = "") -> Tuple[int, Dict[str, Any]]:
        hdrs = {**self.hdrs, "Accept": accept} if accept else self.hdrs
        return _http_json(self.root + path, method, hdrs, payload=payload, verify_ssl=self.verify)

    def _file(self, path: str) -> str:
        return f"/repository/files/{urllib.parse.quote(path, safe='')}" if self.prov == "gitlab" else f"/contents/{urllib.parse.quote(path, safe='/')}"

    def blob(self, path: str) -> str:
        """Git's own id of the file on the branch, "" when there is none yet."""
        # GitHub leaves the content of a file over 1 MB out of its usual answer but still gives the id with this type.
        accept = "application/vnd.github.object+json" if self.prov == "github" else ""
        status, answer = self.ask("GET", f"{self._file(path)}?ref={urllib.parse.quote(self.branch, safe='')}", accept=accept)
        if status == 404:
            return ""
        if status != 200:
            raise _refused(self.prov, status, answer)
        return str(answer.get("blob_id") or answer.get("sha") or "")

    def commit(self, files: List[Tuple[str, bytes]], message: str) -> Tuple[str, Optional[str], List[str]]:
        """Writes the files that differ from the branch. ("", None, []) when none does."""
        todo = []
        for path, content in files:
            old = self.blob(path)
            if old != hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest():
                todo.append((path, old, base64.b64encode(content).decode("ascii")))
        sha, url = "", None
        if self.prov == "gitlab" and todo:
            actions = [{"action": "update" if old else "create", "file_path": p, "content": c, "encoding": "base64"} for p, old, c in todo]
            status, answer = self.ask("POST", "/repository/commits", {"branch": self.branch, "commit_message": message, "actions": actions})
            if status not in (200, 201):
                raise _refused(self.prov, status, answer)
            return str(answer.get("id") or ""), answer.get("web_url"), [p for p, _, _ in todo]
        for path, old, content in todo:
            payload: Dict[str, Any] = {"message": message, "content": content, "branch": self.branch}
            if old:
                payload["sha"] = old
            method = "POST" if self.prov == "gitea" and not old else "PUT"
            status, answer = self.ask(method, self._file(path), payload)
            if status not in (200, 201):
                raise _refused(self.prov, status, answer)
            done = answer.get("commit") or {}
            sha, url = str(done.get("sha") or sha), done.get("html_url") or url
        return sha, url, [p for p, _, _ in todo]

    def read_json(self, path: str, ref: str) -> Any:
        """A JSON file as it was in a commit."""
        where = f"{self._file(path)}?ref={urllib.parse.quote(ref, safe='')}"
        if self.prov == "github":  # the raw type also works for files over 1 MB
            status, answer = self.ask("GET", where, accept="application/vnd.github.raw+json")
        else:
            status, answer = self.ask("GET", where)
        if status == 404:
            raise KeyedError("gitErrCommit", "This commit has no saved map at the path in the settings.")
        if status != 200:
            raise _refused(self.prov, status, answer)
        return answer if self.prov == "github" else json.loads(base64.b64decode(str(answer.get("content") or "")).decode("utf-8"))


def test_git_backup(settings: Dict[str, Any], override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Whether the token reaches the repository, may write to it and finds the branch. Writes nothing."""
    cfg = get_git_backup_config(settings, mask_secret=False)
    saved_server = _server(cfg)
    for k in ("provider", "apiBase", "repo", "branch", "pathPrefix", "verifySsl"):
        if (override or {}).get(k) is not None:
            cfg[k] = override[k].strip() if isinstance(override[k], str) else override[k]
    cfg["token"] = secret_for((override or {}).get("token"), cfg.get("token"), _server(cfg), saved_server)
    repo = _Repo(cfg)
    status, res = repo.ask("GET", "")
    if status != 200:
        raise _refused(repo.prov, status, res)
    rights = res.get("permissions") or {}
    if repo.prov == "gitlab":
        levels = [int((rights.get(k) or {}).get("access_level") or 0) for k in ("project_access", "group_access")]
        may_write = max(levels) >= 30 if any(levels) else None  # 30: Developer
    else:
        may_write = rights.get("push")
    if repo.prov == "gitea" and may_write:
        # Gitea tells the rights of the account, not of the token. Deleting a branch that cannot exist changes nothing,
        # and a token that may only read is refused before that.
        may_write = repo.ask("DELETE", f"/branches/z9-no-such-branch-{secrets.token_hex(8)}")[0] != 403
    if may_write is False:
        raise KeyedError("gitErrReadOnly", "The token can read the repository but not write to it.")
    branches = "/repository/branches/" if repo.prov == "gitlab" else "/branches/"
    b_status, _ = repo.ask("GET", branches + urllib.parse.quote(repo.branch, safe=""))
    return {
        "ok": True,
        "provider": repo.prov,
        "repo": res.get("full_name") or res.get("path_with_namespace") or repo.name,
        "branch": repo.branch,
        # The first push into an empty repository makes the branch.
        "branchFound": b_status == 200 or bool(res.get("empty") or res.get("empty_repo")),
        "defaultBranch": res.get("default_branch") or "",
        "private": res.get("visibility") == "private" if repo.prov == "gitlab" else bool(res.get("private")),
    }


def push_git_backup(
    settings: Dict[str, Any],
    topology: Dict[str, Any],
    data_dir: pathlib.Path,
    reason: str = "Manual backup",
) -> Dict[str, Any]:
    with _PUSH_LOCK:
        cfg = get_git_backup_config(settings, mask_secret=False)
        settings["gitBackup"] = cfg
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            files = [(_path(cfg, "topology.json"), _as_file(topology))]
            warning = None
            if cfg.get("includeSwitchConfigs", True):
                try:
                    import lannoc_config_backup
                    configs = lannoc_config_backup.export_for_git(data_dir)
                    if configs:
                        files.append((_path(cfg, "switch-configs.json"), _as_file(configs)))
                except Exception as exc:
                    print(f"[git backup] the switch configs could not be read: {exc}", flush=True)
                    warning = "switchConfigs"
            sha, url, pushed = _Repo(cfg).commit(files, f"Z9 Control Center backup ({now_iso}): {reason}")
        except Exception as exc:
            cfg.update(lastStatus="error", lastError=str(exc))
            if isinstance(exc, KeyedError):
                cfg.update(lastErrorKey=exc.key, lastErrorParams=exc.params)
            raise
        cfg.update(lastStatus="ok", lastError=None, lastErrorKey=None, lastErrorParams=None, lastWarning=warning)
        if pushed:
            entry = {"pushedAt": now_iso, "sha": sha, "url": url, "files": pushed, "reason": reason}
            cfg["pushHistory"] = [entry, *(cfg.get("pushHistory") or [])][:10]
            cfg.update(lastPushAt=now_iso, lastCommitSha=sha, lastCommitUrl=url)
        return {"ok": True, "unchanged": not pushed, "commitSha": sha, "commitUrl": url, "filesPushed": pushed,
                "pushedAt": now_iso, "warning": warning}


def _path(cfg: Dict[str, Any], name: str) -> str:
    prefix = str(cfg.get("pathPrefix") or "").strip("/")
    return f"{prefix}/{name}" if prefix else name


def _as_file(obj: Any) -> bytes:
    return json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True).encode("utf-8")


_PUSH_STATUS_KEYS = ("pushHistory", "lastPushAt", "lastCommitSha", "lastCommitUrl", "lastStatus", "lastError",
                     "lastErrorKey", "lastErrorParams", "lastWarning")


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
    """Pushes the map after a save, in the background. Saves that follow each other quickly become one more push at the
    end, with the newest map."""
    try:
        settings = settings_loader()
        cfg = get_git_backup_config(settings, mask_secret=False)
        if not cfg.get("enabled") or not cfg.get("autoPushOnSave") or not cfg.get("token") or not cfg.get("repo"):
            return
        topo_copy = json.loads(json.dumps(topology))
        with _auto_lock:
            someone_waits = bool(_auto_waiting)
            _auto_waiting[:] = [topo_copy]
            wait = max(0.0, _LAST_AUTO_PUSH_TS + _AUTO_PUSH_DEBOUNCE_SEC - time.time())
        if someone_waits:
            return

        def _bg():
            global _LAST_AUTO_PUSH_TS
            if wait:
                time.sleep(wait)
            with _auto_lock:
                topo_copy = _auto_waiting.pop()
                _LAST_AUTO_PUSH_TS = time.time()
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
    """The map as it was in a commit."""
    cfg = get_git_backup_config(settings, mask_secret=False)
    if not re.fullmatch(r"[0-9a-fA-F]{7,64}", str(ref or "").strip()):
        raise KeyedError("gitErrCommit", "This commit has no saved map at the path in the settings.")
    topo = _Repo(cfg).read_json(_path(cfg, "topology.json"), str(ref).strip())
    lists = [topo.get("nodes"), topo.get("links")] if isinstance(topo, dict) else [None]
    if not all(isinstance(rows, list) and all(isinstance(row, dict) for row in rows) for rows in lists):
        raise KeyedError("gitErrNotMap", "The file in this commit is not a map.")
    return topo


def diff_git_backup_commit(settings: Dict[str, Any], current_topology: Dict[str, Any], sha: str) -> Dict[str, Any]:
    """What has changed on the map since a commit."""
    old_topo = fetch_git_topology_at_sha(settings, sha)

    def by_id(topo: Dict[str, Any]) -> Dict[str, Any]:
        return {str(n["id"]): n for n in (topo or {}).get("nodes") or [] if n.get("id")}

    def name(n: Dict[str, Any]) -> str:
        return str(n.get("label") or n.get("name") or n["id"])

    def shown(n: Dict[str, Any]) -> Tuple[Any, ...]:
        return (name(n), first_node_ip(n), *(str(n.get(k) or "") for k in ("mac", "category", "room", "vendor", "notes")))

    cur, old = by_id(current_topology), by_id(old_topo)
    return {
        "ok": True,
        "sha": sha,
        "commitNodes": len(old),
        "currentNodes": len(cur),
        "commitLinks": len(old_topo["links"]),
        "currentLinks": len((current_topology or {}).get("links") or []),
        "addedSinceCommit": [name(cur[k]) for k in cur if k not in old],
        "removedSinceCommit": [name(old[k]) for k in old if k not in cur],
        "changedNodes": [name(cur[k]) for k in cur if k in old and shown(cur[k]) != shown(old[k])],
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
    restored = fetch_git_topology_at_sha(req.settings(), sha)
    with req.service("scan_lock"):
        now = req.topology()
        req.service("backups").create_backup(now, label="pre-git-restore")  # no backup, no restore
        meta = restored["meta"] = dict(restored.get("meta") or {})
        meta.pop("pgVersion", None)
        # Newer than both, as in a restore from a local backup: open pages and saves notice the change by this number.
        meta["version"] = 1 + max(int(to_float((m or {}).get("version")) or 1) for m in (meta, now.get("meta")))
        req.service("save_topology")(restored)
        req.service("forget_new_macs_on_map")(restored)
        leave_demo(req, restored)
    req.send(200, {"ok": True, "sha": sha, "nodes": len(restored["nodes"])})


ROUTES = [
    ("GET",  "/api/v36/git-backup/config",   _route_git_backup_config_get,   None),
    ("POST", "/api/v36/git-backup/config",   _route_git_backup_config_post,  None),
    ("POST", "/api/v36/git-backup/test",     _route_git_backup_test,         None),
    ("POST", "/api/v36/git-backup/push",     _route_git_backup_push,         None),
    ("POST", "/api/v36/git-backup/diff",     _route_git_backup_diff,         None),
    ("POST", "/api/v36/git-backup/restore",  _route_git_backup_restore,      None),
]
