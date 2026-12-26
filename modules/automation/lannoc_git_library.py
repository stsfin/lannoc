"""Flows and compliance rules from Git repositories (/api/automation/git-library/*).

  - flows/*.json -> v41Flows in settings.json; new and changed ones are switched off until somebody has looked at them
  - rules/*.json -> config_compliance_v29.json
"""
from __future__ import annotations

import base64
import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, list_full, now_iso, read_json, write_json
from lannoc_compliance_log import append_compliance_audit
from lannoc_secret_box import decrypt_text, encrypt_text

_LOCK = threading.RLock()
_TOKEN_PURPOSE = "git-library-token-v1"
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,80}$")
_ALLOWED_SCHEMES = ("https://", "http://", "ssh://", "git@", "file://")
MAX_REPOS = 20
MAX_ITEMS_PER_KIND = 100
MAX_FILE_BYTES = 512 * 1024


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "git_library_v1.json"


def _load(data_dir: Path) -> dict[str, Any]:
    st = read_json(_store_path(data_dir), {"repos": []})
    if not isinstance(st, dict):
        st = {"repos": []}
    if not isinstance(st.get("repos"), list):
        st["repos"] = []
    return st


def _redact_repo(repo: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in repo.items() if k != "token"}
    out["has_token"] = bool(repo.get("token"))
    out["token"] = "********" if repo.get("token") else ""
    return out


def list_git_library(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
        return {
            "ok": True,
            "git_available": bool(shutil.which("git")),
            "repos": [_redact_repo(r) for r in st["repos"] if isinstance(r, dict)],
        }


def _valid_repo_url(url: str) -> bool:
    u = str(url or "").strip()
    if not u or len(u) > 400 or any(c in u for c in ("\n", "\r", "\x00")) or u.startswith("-"):
        return False
    if u.startswith(("https://", "http://")) and "@" in urllib.parse.urlsplit(u).netloc:  # a password there would be saved and shown as it is
        return False
    return u.startswith(_ALLOWED_SCHEMES)


def save_git_repo(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    url = str(body.get("repo_url") or "").strip()
    if not _valid_repo_url(url):
        raise KeyedError("gitLibErrUrl", "Enter the address of a Git repository (https://, ssh:// or git@…), without a password in it.")
    branch = str(body.get("branch") or "main").strip()
    if not _BRANCH_RE.fullmatch(branch) or ".." in branch or branch.startswith("-"):
        raise KeyedError("gitLibErrBranch", "This is not a valid branch name.")
    rid = str(body.get("id") or "").strip() or f"glib-{uuid.uuid4().hex[:8]}"
    name = str(body.get("name") or url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") or rid).strip()[:100]
    raw_tok = str(body.get("token") or "")
    with _LOCK:
        st = _load(data_dir)
        prev = next((r for r in st["repos"] if isinstance(r, dict) and r.get("id") == rid), None)
        if prev is None and len(st["repos"]) >= MAX_REPOS:
            raise list_full(MAX_REPOS)
        if "token" not in body or raw_tok == "********":
            enc_tok = str((prev or {}).get("token") or "")
        elif raw_tok.strip():
            enc_tok = encrypt_text(data_dir, raw_tok.strip(), purpose=_TOKEN_PURPOSE)
        else:
            enc_tok = ""
        sync_hours_raw = body.get("sync_interval_hours", (prev or {}).get("sync_interval_hours", 0))
        try:
            sync_hours = max(0, min(168, int(sync_hours_raw or 0)))
        except (TypeError, ValueError):
            sync_hours = 0
        rec = {
            "id": rid,
            "name": name,
            "repo_url": url,
            "branch": branch,
            "token": enc_tok,
            "sync_interval_hours": sync_hours,
            "last_sync_at": str((prev or {}).get("last_sync_at") or ""),
            "last_commit": str((prev or {}).get("last_commit") or ""),
            "last_summary": dict((prev or {}).get("last_summary") or {}),
            "flow_ids": list((prev or {}).get("flow_ids") or []),
            "rule_ids": list((prev or {}).get("rule_ids") or []),
            "comstore_ids": list((prev or {}).get("comstore_ids") or []),
            "held": list((prev or {}).get("held") or []),
            "updated_at": now_iso(),
        }
        st["repos"] = [r for r in st["repos"] if isinstance(r, dict) and r.get("id") != rid] + [rec]
        write_json(_store_path(data_dir), st)
    return {"ok": True, "repo": _redact_repo(rec)}


def delete_git_repo(data_dir: Path, repo_id: str) -> dict[str, Any]:
    rid = str(repo_id or "").strip()
    with _LOCK:
        st = _load(data_dir)
        kept = [r for r in st["repos"] if not (isinstance(r, dict) and r.get("id") == rid)]
        if len(kept) == len(st["repos"]):
            raise KeyedError("v63ErrGone", "This no longer exists.")
        st["repos"] = kept
        write_json(_store_path(data_dir), st)
    return {"ok": True, "deleted": rid}


def _scan_json_dir(root: Path, sub: str) -> list[dict[str, Any]]:
    folder = root / sub
    if folder.is_symlink() or not folder.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(folder.glob("*.json"))[:MAX_ITEMS_PER_KIND]:
        if p.is_symlink() or not p.is_file() or p.stat().st_size > MAX_FILE_BYTES:  # a link could lead to a file of this server
            continue
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if isinstance(obj, dict) and str(obj.get("name") or "").strip():
            out.append({**obj, "_file": p.stem})
    return out


def _clone(git_exe: str, url: str, branch: str, token: str, dest: Path) -> str:
    """Reads the newest state of the branch into dest. Returns the short commit."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": os.environ.get("GIT_SSH_COMMAND") or "ssh -oBatchMode=yes"}
    if token and url.startswith(("https://", "http://")):
        # Not on the command line, where every user of this computer could read it; and not sent on to another server.
        basic = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode("ascii")
        env.update({"GIT_CONFIG_COUNT": "2", "GIT_CONFIG_KEY_0": "http.extraHeader", "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
                    "GIT_CONFIG_KEY_1": "http.followRedirects", "GIT_CONFIG_VALUE_1": "false"})
    run = {"env": env, "capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "stdin": subprocess.DEVNULL}
    try:
        proc = subprocess.run([git_exe, "-c", "core.symlinks=false", "clone", "--depth", "1", "--branch", branch, "--", url, str(dest)], timeout=60, **run)
        if proc.returncode == 0:
            return subprocess.run([git_exe, "-C", str(dest), "rev-parse", "--short", "HEAD"], timeout=10, **run).stdout.strip()[:16]
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:] or [f"exit {proc.returncode}"]
        detail = detail[0].replace(token, "********") if token else detail[0]
    except subprocess.TimeoutExpired:
        detail = "timeout (60 s)"
    raise KeyedError("gitLibErrClone", f"Git could not read the repository: {detail[:300]}", {"detail": detail[:300]})


def _is_rule(r: dict[str, Any]) -> bool:
    lists = [r.get(k) for k in ("required_lines", "forbidden_lines", "regex_forbidden", "device_types")]
    return any(lists[:3]) and all(x is None or isinstance(x, list) for x in lists)


def _is_comstore_item(c: dict[str, Any]) -> bool:
    has_os = isinstance(c.get("os"), list) and bool(c.get("os"))
    has_pkg = any(str(c.get(k) or "").strip() for k in ("winget", "apt", "brew")) or bool(c.get("script"))
    return has_os and has_pkg


def sync_git_repo(
    data_dir: Path,
    repo_id: str,
    update_settings: Callable[[Callable[[dict[str, Any]], Any]], Any],
    dry_run: bool = False,
    actor: str = "admin",
    scheduled: bool = False,
) -> dict[str, Any]:
    """scheduled: nobody looks, so software that changed waits for Sync Now. A policy would install it, or run its script,
    on every endpoint. Takes the flows, rules and ComStore software of a repository over. What Z9 has under the same ID from somewhere else stays as it is."""
    from lannoc_comstore import all_comstore_catalog, comstore_entry, upsert_custom_comstore_item
    from lannoc_config_rules import get_config_compliance_state, upsert_compliance_rule
    from lannoc_flows import list_flows, save_flow
    git_exe = shutil.which("git")
    if not git_exe:
        raise KeyedError("gitLibErrNoGit", "Git is not installed on the Z9 server.")
    with _LOCK:
        repo = next((r for r in _load(data_dir)["repos"] if isinstance(r, dict) and r.get("id") == str(repo_id or "").strip()), None)
    if not repo:
        raise KeyedError("v63ErrGone", "This no longer exists.")

    with tempfile.TemporaryDirectory(prefix="z9_gitlib_", ignore_cleanup_errors=True) as tmp:
        dest = Path(tmp) / "repo"
        commit = _clone(git_exe, str(repo["repo_url"]), str(repo.get("branch") or "main"),
                        decrypt_text(data_dir, repo.get("token") or "", purpose=_TOKEN_PURPOSE), dest)
        flows = [x for x in _scan_json_dir(dest, "flows") if isinstance(x.get("nodes"), list)]
        rules = [x for x in _scan_json_dir(dest, "rules") if _is_rule(x)]
        comstore = [x for x in (_scan_json_dir(dest, "comstore") + _scan_json_dir(dest, "software")) if _is_comstore_item(x)]
    for x in (*flows, *rules, *comstore):
        x["id"] = str(x.get("id") or f"{repo['id']}-{x['_file']}").strip()[:120]
        x["name"] = str(x["name"]).strip()[:80]

    skipped: list[str] = []
    turned_off: list[str] = []
    mine = {str(x) for x in repo.get("flow_ids") or []}
    taken: list[str] = []

    def apply_flows(saved: dict[str, Any]) -> None:
        for fl in flows:
            now = next((x for x in list_flows(saved) if str(x.get("id")) == fl["id"]), None)
            if now and fl["id"] not in mine:
                skipped.append(fl["name"])
                continue
            taken.append(fl["id"])
            new = {"id": fl["id"], "name": fl["name"], "nodes": fl["nodes"], "edges": fl.get("edges") if isinstance(fl.get("edges"), list) else []}
            if now and all(now.get(k) == v for k, v in new.items()):
                continue
            if now and now.get("enabled", True):
                turned_off.append(fl["name"])  # nobody here has seen what it does now
            save_flow(saved, {**new, "enabled": False})

    if dry_run:
        apply_flows({"v41Flows": list_flows(update_settings(dict))})
    elif flows:
        update_settings(apply_flows)

    known_rules = {str(r.get("id")): r for r in get_config_compliance_state(data_dir)["rules"]}
    mine_rules = {str(x) for x in repo.get("rule_ids") or []}
    taken_rules: list[str] = []
    for rl in rules:
        if rl["id"] in known_rules and rl["id"] not in mine_rules:
            skipped.append(rl["name"])
            continue
        if not dry_run:
            fields = {k: rl[k] for k in ("id", "name", "device_types", "required_lines", "forbidden_lines", "regex_forbidden", "schedule", "alert_on_drift") if k in rl}
            try:
                upsert_compliance_rule(data_dir, fields)  # a rule that was switched off here stays off
            except ValueError as exc:
                skipped.append(f"{rl['name']} ({exc})")
                continue
        taken_rules.append(rl["id"])

    known_cs = {str(c.get("id")): c for c in all_comstore_catalog(data_dir)}
    mine_cs = {str(x) for x in repo.get("comstore_ids") or []}
    taken_cs: list[str] = []
    held: list[str] = []
    for cs in comstore:
        if cs["id"] in known_cs and cs["id"] not in mine_cs:
            skipped.append(cs["name"])
            continue
        try:
            entry = comstore_entry({**cs, "source": f"git:{repo['name']}"})
        except ValueError as exc:
            skipped.append(f"{cs['name']} ({exc})")
            continue
        if scheduled and cs["id"] in known_cs and entry != known_cs[cs["id"]]:
            held.append(entry["name"])
            continue
        if not dry_run:
            upsert_custom_comstore_item(data_dir, entry)
        taken_cs.append(cs["id"])

    summary: dict[str, int] = {"flows": len(taken), "rules": len(taken_rules)}
    if taken_cs:
        summary["comstore"] = len(taken_cs)
    names = {
        "flows": [x["name"] for x in flows if x["id"] in taken],
        "rules": [x["name"] for x in rules if x["id"] in taken_rules],
        "comstore": [x["name"] for x in comstore if x["id"] in taken_cs],
    }
    if not dry_run:
        with _LOCK:
            st = _load(data_dir)
            for r in st["repos"]:
                if isinstance(r, dict) and r.get("id") == repo["id"]:
                    r.update({
                        "last_sync_at": now_iso(),
                        "last_commit": commit,
                        "last_summary": summary,
                        "held": held,
                        "flow_ids": sorted(mine | set(taken)),
                        "rule_ids": sorted(mine_rules | set(taken_rules)),
                        "comstore_ids": sorted(mine_cs | set(taken_cs)),
                    })
            write_json(_store_path(data_dir), st)
        append_compliance_audit(data_dir, actor, "git_library.sync", repo["name"], details={**summary, "commit": commit})
    return {"ok": True, "dry_run": dry_run, "repo_id": repo["id"], "commit": commit, "summary": summary, "names": names,
            "skipped": skipped, "turned_off": turned_off, "held": held}


_SCHED_LOCK = threading.Lock()
_LAST_SCHED_CHECK: float = 0.0
_TRIED: dict[str, float] = {}  # a repository that fails is tried once an hour, not every five minutes


def _repo_sync_due(repo: dict[str, Any], now_ts: float) -> bool:
    hours = int(repo.get("sync_interval_hours") or 0)
    if hours <= 0:
        return False
    last_s = str(repo.get("last_sync_at") or "").strip()
    if not last_s:
        return True
    try:
        last_ts = _dt.datetime.fromisoformat(last_s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return True
    return (now_ts - last_ts) >= (hours * 3600)


def sync_due_git_repos(
    data_dir: Path,
    update_settings: Callable[[Callable[[dict[str, Any]], Any]], Any],
    log: Callable[[str], None] | None = None,
) -> list[dict[str, Any]]:
    """Synchronize every Git library repo whose sync_interval_hours schedule is due."""
    now_ts = time.time()
    with _LOCK:
        due_ids = [str(r["id"]) for r in _load(data_dir)["repos"] if isinstance(r, dict) and r.get("id") and _repo_sync_due(r, now_ts)]
    results: list[dict[str, Any]] = []
    for rid in due_ids:
        if now_ts - _TRIED.get(rid, 0.0) < 3600:
            continue
        _TRIED[rid] = now_ts
        try:
            results.append(sync_git_repo(data_dir, rid, update_settings, dry_run=False, actor="scheduler", scheduled=True))
        except Exception as exc:
            if log:
                log(f"Scheduled Git library sync failed ({rid}): {exc}")
    return results


def maybe_sync_due_git_repos(
    data_dir: Path,
    update_settings: Callable[[Callable[[dict[str, Any]], Any]], Any],
    log: Callable[[str], None] | None = None,
) -> bool:
    """Non-blocking background scheduler hook called from serve_map's periodic loop."""
    global _LAST_SCHED_CHECK
    now = time.time()
    if (now - _LAST_SCHED_CHECK) < 300:
        return False
    if not _SCHED_LOCK.acquire(blocking=False):
        return False
    _LAST_SCHED_CHECK = now

    def _run() -> None:
        try:
            sync_due_git_repos(data_dir, update_settings, log=log)
        finally:
            _SCHED_LOCK.release()

    threading.Thread(target=_run, name="z9-git-library-sync", daemon=True).start()
    return True


def _route_list(req: Any) -> None:
    req.send(200, list_git_library(req.data_dir))


def _route_save(req: Any) -> None:
    req.send_result(save_git_repo(req.data_dir, req.body()))


def _route_delete(req: Any) -> None:
    req.send_result(delete_git_repo(req.data_dir, str(req.body().get("id") or "")))


def _route_sync(req: Any) -> None:
    body = req.body()
    dry = bool(body.get("dry_run", False))
    stp = None
    if not dry:
        ok, stp = req.require_step_up(body, "Fresh Step-Up confirmation is required to import flows and rules from Git.", "v87StepUpNeeded")
        if not ok:
            return
    req.send_result(sync_git_repo(req.data_dir, str(body.get("id") or ""), req.update_settings, dry_run=dry, actor=req.actor(stp)))


ROUTES = [
    ("GET",  "/api/automation/git-library",        _route_list,   "flows"),
    ("POST", "/api/automation/git-library/save",   _route_save,   "flows", "settings:write"),
    ("POST", "/api/automation/git-library/delete", _route_delete, "flows", "settings:write"),
    ("POST", "/api/automation/git-library/sync",   _route_sync,   "flows", "settings:write"),
]
