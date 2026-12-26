"""Git-backed library of flows, compliance rules, and ComStore components (/api/automation/git-library/*).

Subscribes to a public or private Git repository, previews or imports:
  - flows/*.json    -> imported into settings.json (v41Flows) with enabled=False by default for safety
  - rules/*.json    -> imported into config_compliance_v29.json via upsert_compliance_rule
  - comstore/*.json -> stored in git_library_v1.json (imported_comstore)
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from lannoc_common import KeyedError, now_iso, read_json, write_json
from lannoc_compliance_log import append_compliance_audit
from lannoc_secret_box import decrypt_text, encrypt_text

_LOCK = threading.RLock()
_TOKEN_PURPOSE = "git-library-token-v1"
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,80}$")
_ALLOWED_SCHEMES = ("https://", "http://", "ssh://", "git@", "file://")
MAX_REPOS = 20
MAX_ITEMS_PER_KIND = 100


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "git_library_v1.json"


def _load(data_dir: Path) -> dict[str, Any]:
    st = read_json(_store_path(data_dir), {"repos": [], "imported_comstore": []})
    if not isinstance(st, dict):
        st = {"repos": [], "imported_comstore": []}
    if not isinstance(st.get("repos"), list):
        st["repos"] = []
    if not isinstance(st.get("imported_comstore"), list):
        st["imported_comstore"] = []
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
            "imported_comstore": list(st["imported_comstore"]),
        }


def _valid_repo_url(url: str) -> bool:
    u = str(url or "").strip()
    if not u or len(u) > 400 or any(c in u for c in ("\n", "\r", "\x00")) or u.startswith("-"):
        return False
    return u.startswith(_ALLOWED_SCHEMES)


def save_git_repo(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    url = str(body.get("repo_url") or "").strip()
    if not _valid_repo_url(url):
        raise KeyedError("gitLibErrUrl", "Enter a valid Git repository URL (https://, ssh://, git@, or file://).")
    branch = str(body.get("branch") or "main").strip()
    if not _BRANCH_RE.fullmatch(branch) or ".." in branch or branch.startswith("-"):
        raise KeyedError("gitLibErrBranch", "Invalid branch name.")
    rid = str(body.get("id") or "").strip() or f"glib-{uuid.uuid4().hex[:8]}"
    name = str(body.get("name") or url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git") or rid).strip()[:100]
    raw_tok = str(body.get("token") or "")
    with _LOCK:
        st = _load(data_dir)
        prev = next((r for r in st["repos"] if isinstance(r, dict) and r.get("id") == rid), None)
        if prev is None and len(st["repos"]) >= MAX_REPOS:
            raise KeyedError("gitLibErrLimit", f"At most {MAX_REPOS} Git library repositories are supported.")
        if raw_tok == "__KEEP__" or raw_tok == "********":
            enc_tok = str((prev or {}).get("token") or "")
        elif raw_tok.strip():
            enc_tok = encrypt_text(data_dir, raw_tok.strip(), purpose=_TOKEN_PURPOSE)
        else:
            enc_tok = ""
        rec = {
            "id": rid,
            "name": name,
            "repo_url": url,
            "branch": branch,
            "token": enc_tok,
            "last_sync_at": str((prev or {}).get("last_sync_at") or ""),
            "last_commit": str((prev or {}).get("last_commit") or ""),
            "last_summary": dict((prev or {}).get("last_summary") or {}),
            "updated_at": now_iso(),
        }
        st["repos"] = [r for r in st["repos"] if isinstance(r, dict) and r.get("id") != rid] + [rec]
        write_json(_store_path(data_dir), st)
    return {"ok": True, "repo": _redact_repo(rec)}


def delete_git_repo(data_dir: Path, repo_id: str) -> dict[str, Any]:
    rid = str(repo_id or "").strip()
    if not rid:
        return {"ok": False, "error": "id is required"}
    with _LOCK:
        st = _load(data_dir)
        kept = [r for r in st["repos"] if not (isinstance(r, dict) and r.get("id") == rid)]
        if len(kept) == len(st["repos"]):
            return {"ok": False, "error": "Git repository not found"}
        st["repos"] = kept
        write_json(_store_path(data_dir), st)
    return {"ok": True, "deleted": rid}


def _scan_json_dir(root: Path, sub: str) -> list[dict[str, Any]]:
    folder = root / sub
    if not folder.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for p in sorted(folder.glob("*.json"))[:MAX_ITEMS_PER_KIND]:
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(obj, dict):
            obj.setdefault("_file", p.name)
            out.append(obj)
    return out


def sync_git_repo(
    data_dir: Path,
    repo_id: str,
    update_settings: Callable[[Callable[[dict[str, Any]], Any]], Any],
    dry_run: bool = False,
    actor: str = "admin",
) -> dict[str, Any]:
    git_exe = shutil.which("git")
    if not git_exe:
        return {"ok": False, "error": "git is not installed on this server."}
    with _LOCK:
        st = _load(data_dir)
        repo = next((r for r in st["repos"] if isinstance(r, dict) and r.get("id") == str(repo_id or "").strip()), None)
    if not repo:
        return {"ok": False, "error": "Git repository not found"}

    token = decrypt_text(data_dir, repo.get("token") or "", purpose=_TOKEN_PURPOSE)
    url = str(repo["repo_url"])
    branch = str(repo.get("branch") or "main")

    with tempfile.TemporaryDirectory(prefix="z9_gitlib_") as tmp:
        dest = Path(tmp) / "repo"
        cmd = [git_exe]
        if token and url.startswith(("https://", "http://")):
            b64 = base64.b64encode(f"x-access-token:{token}".encode("utf-8")).decode("ascii")
            cmd += ["-c", f"http.extraHeader=Authorization: Basic {b64}"]
        cmd += ["clone", "--depth", "1", "--branch", branch, "--", url, str(dest)]
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
        except Exception as exc:
            return {"ok": False, "error": f"Git clone failed: {exc}"}
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()
            if token:
                detail = detail.replace(token, "********")
            return {"ok": False, "error": f"Git clone failed: {detail[:300]}"}

        rev_p = subprocess.run([git_exe, "-C", str(dest), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10)
        commit = (rev_p.stdout or "").strip()[:16]

        raw_flows = [f for f in _scan_json_dir(dest, "flows") if f.get("name") and isinstance(f.get("nodes"), list)]
        raw_rules = [r for r in _scan_json_dir(dest, "rules") if r.get("name")]
        raw_cs = [c for c in _scan_json_dir(dest, "comstore") if c.get("id") and c.get("name")]

    summary = {
        "flows": len(raw_flows),
        "rules": len(raw_rules),
        "comstore": len(raw_cs),
        "commit": commit,
    }
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "repo_id": repo["id"],
            "commit": commit,
            "summary": summary,
            "preview": {
                "flows": [str(f.get("name")) for f in raw_flows],
                "rules": [str(r.get("name")) for r in raw_rules],
                "comstore": [str(c.get("name")) for c in raw_cs],
            },
        }

    # Apply flows (always disabled by default unless already enabled locally)
    if raw_flows:
        from lannoc_flows import list_flows, save_flow

        def _apply_flows(saved: dict[str, Any]) -> None:
            existing_enabled = {str(f.get("id")): bool(f.get("enabled")) for f in list_flows(saved)}
            for fl in raw_flows:
                fid = str(fl.get("id") or f"git_{repo['id']}_{fl.get('_file', '')}").strip()
                payload = {
                    "id": fid,
                    "name": str(fl["name"])[:80],
                    "enabled": existing_enabled.get(fid, False),
                    "nodes": fl.get("nodes") or [],
                    "edges": fl.get("edges") or [],
                }
                save_flow(saved, payload)

        update_settings(_apply_flows)

    # Apply compliance rules
    if raw_rules:
        from lannoc_config_rules import upsert_compliance_rule
        for rl in raw_rules:
            rid = str(rl.get("id") or f"git-{repo['id']}-{rl.get('_file', '')}").strip()
            upsert_compliance_rule(data_dir, {**rl, "id": rid})

    # Apply ComStore items + record sync metadata
    with _LOCK:
        st2 = _load(data_dir)
        by_id = {str(x.get("id")): x for x in st2["imported_comstore"] if isinstance(x, dict) and x.get("id")}
        for item in raw_cs:
            clean_item = {k: v for k, v in item.items() if k != "_file"}
            clean_item["source_repo"] = repo["id"]
            by_id[str(clean_item["id"])] = clean_item
        st2["imported_comstore"] = list(by_id.values())[:MAX_ITEMS_PER_KIND]
        for r in st2["repos"]:
            if isinstance(r, dict) and r.get("id") == repo["id"]:
                r["last_sync_at"] = now_iso()
                r["last_commit"] = commit
                r["last_summary"] = summary
        write_json(_store_path(data_dir), st2)

    append_compliance_audit(data_dir, actor, "git_library.sync", repo["name"], details=summary)
    return {"ok": True, "dry_run": False, "repo_id": repo["id"], "commit": commit, "summary": summary}


def _route_list(req: Any) -> None:
    req.send(200, list_git_library(req.data_dir))


def _route_save(req: Any) -> None:
    req.send_result(save_git_repo(req.data_dir, req.body()))


def _route_delete(req: Any) -> None:
    req.send_result(delete_git_repo(req.data_dir, str(req.body().get("id") or "")), fail_status=404)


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
