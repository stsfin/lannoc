"""Z9 Control Center Automation: webhook trigger bus, secrets bridge, risers, mobile quick actions, SSH key vault, script runner, flow builder engine, WoL orchestration, power cost, flow scheduler, approvals, workspaces, quarantine list, replacement forecast, local AI.
"""
from __future__ import annotations

import base64
import csv
import datetime as _dt
import difflib
import hashlib
import html as _html
import io
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from pathlib import Path
from typing import Any, Callable

from lannoc_automation_locks import block_lock
import ssh_host_keys
from lannoc_common import KeyedError, NumberError, caller_address, clean_mac, first_node_ip, is_node_online, list_full, node_ips, node_macs, now_iso, number_between, open_url, read_json, same_secret, to_float, url_without_secrets, write_json


# ============================================================================
# Z9 Control Center v4.3 — Phase 3 Resilience, Secrets, Multi-Floor Risers & Mobile Quick-Actions
#   (zero-dependency Python 3.12 stdlib):
#     1. Inbound Webhook & Event Trigger Bus for Visual Flows (/api/v41/flows/webhook/<id>)
#     2. External Secrets Bridge (${ENV:VAR}, ${VAULT:path#key}, ${BW:item#field}, ${OP:op://...})
#     3. Multi-Floor / Multi-Building Riser Links (auto-detect + manual riser portals)
#     4. PWA Mobile Quick-Actions & Web Push Alert Hub (/mobile + /api/v43/quick-actions + /api/v43/push/*)
# ============================================================================


# ── 1. Inbound Webhook & Event Trigger Bus for Flows ─────────────────────────

def result_within(seconds: float, fn: Callable[[], Any]) -> Any:
    """What fn returns or raises, or None when it takes longer: it then goes on by itself, and the caller is not kept waiting."""
    out: dict[str, Any] = {}

    def _run() -> None:
        try:
            out["value"] = fn()
        except Exception as exc:  # raised again where the answer is waited for
            out["error"] = exc

    th = threading.Thread(target=_run, daemon=True)
    th.start()
    th.join(seconds)
    if "error" in out:
        raise out["error"]
    return out.get("value")


def ensure_flow_webhook(saved: dict[str, Any], flow_id: str, rotate: bool = False) -> dict[str, Any]:
    fid = str(flow_id or "").strip()
    if not fid:
        raise ValueError("flowId is required")
    hooks = saved.setdefault("v43FlowWebhooks", {})
    if not isinstance(hooks, dict):
        hooks = {}
        saved["v43FlowWebhooks"] = hooks
    entry = hooks.get(fid)
    if not isinstance(entry, dict) or rotate or not entry.get("secret"):
        entry = {
            "flowId": fid,
            "secret": "whs_" + secrets.token_hex(16),
            "enabled": True if not isinstance(entry, dict) else bool(entry.get("enabled", True)),
            "rotatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        hooks[fid] = entry
    return dict(entry)


def _known_flow(saved: dict[str, Any], flow_id: Any) -> str:
    fid = str(flow_id or "").strip()
    if not any(str(f.get("id")) == fid for f in list_flows(saved)):
        raise KeyedError("v43ErrFlowGone", "This flow no longer exists.")
    return fid


def set_flow_webhook_enabled(saved: dict[str, Any], flow_id: str, enabled: bool) -> dict[str, Any]:
    """Also brings back a removed webhook, with a new secret."""
    fid = _known_flow(saved, flow_id)
    ensure_flow_webhook(saved, fid)
    saved["v43FlowWebhooks"][fid]["enabled"] = bool(enabled)
    return dict(saved["v43FlowWebhooks"][fid])


def delete_flow_webhook(saved: dict[str, Any], flow_id: str) -> dict[str, Any]:
    fid = _known_flow(saved, flow_id)
    store = saved.get("v43FlowWebhooks") if isinstance(saved.get("v43FlowWebhooks"), dict) else {}
    # Stays as a mark, because every flow without one gets a webhook.
    saved["v43FlowWebhooks"] = {**store, fid: {"enabled": False, "deleted": True, "secret": "", "deletedAt": now_iso()}}
    return {"ok": True, "flowId": fid, "deleted": True}


def _without_webhook(saved: dict[str, Any]) -> list[str]:
    """Flows that have no webhook yet (a removed one is left alone)."""
    store = saved.get("v43FlowWebhooks") if isinstance(saved.get("v43FlowWebhooks"), dict) else {}
    ids = [str(f.get("id") or "") for f in list_flows(saved)]
    return [i for i in ids if i and not (isinstance(store.get(i), dict) and (store[i].get("secret") or store[i].get("deleted")))]


def list_flow_webhooks(saved: dict[str, Any], with_secrets: bool = True) -> dict[str, Any]:
    store = saved.get("v43FlowWebhooks") if isinstance(saved.get("v43FlowWebhooks"), dict) else {}
    items: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    for f in list_flows(saved):
        fid = str(f.get("id") or "")
        name, wh = str(f.get("name") or fid), store.get(fid)
        if not isinstance(wh, dict):
            continue
        if wh.get("deleted"):
            removed.append({"flowId": fid, "flowName": name})
            continue
        items.append({
            "flowId": fid,
            "flowName": name,
            "flowEnabled": bool(f.get("enabled", True)),
            "webhookEnabled": bool(wh.get("enabled", True)),
            "secret": str(wh.get("secret") or "") if with_secrets else "",
            "endpoint": f"/api/v41/flows/webhook/{fid}",
            "rotatedAt": str(wh.get("rotatedAt") or ""),
        })
    log = saved.get("v43WebhookLog")
    return {"webhooks": items, "removed": removed, "log": log[:30] if isinstance(log, list) else []}


def trigger_flow_webhook(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Path,
    flow_id: str,
    provided_secret: str,
    payload: dict[str, Any] | None = None,
    source_ip: str = "",
) -> dict[str, Any]:
    fid = str(flow_id or "").strip()
    flows = list_flows(saved)
    flow = next((f for f in flows if str(f.get("id")) == fid), None)
    hooks = saved.get("v43FlowWebhooks") if isinstance(saved.get("v43FlowWebhooks"), dict) else {}
    wh = hooks.get(fid) if isinstance(hooks.get(fid), dict) else {}
    # The secret comes first: without it, nobody learns which flows there are or which are turned off.
    if not flow or not same_secret(provided_secret, wh.get("secret")):
        raise PermissionError("Invalid webhook secret")
    if not wh.get("enabled", True):
        raise PermissionError("Webhook is disabled for this flow")
    if not flow.get("enabled", True):
        raise PermissionError("This flow is turned off")

    body = payload if isinstance(payload, dict) else {}
    dry_run = str(body.get("dryRun") or "").strip().lower() in ("true", "1", "yes", "on")  # a form or a script may send "false"
    # Hand the caller's payload to the flow as {{webhook.<field>}} (and node.ip / node.label when given).
    wctx: dict[str, Any] = {"trigger.reason": "Inbound webhook" + (f" from {source_ip}" if source_ip else "")}
    for k, v in list(body.items())[:40]:
        if isinstance(v, (str, int, float, bool)):
            wctx[f"webhook.{k}"] = str(v)[:500]
    for src, dst in (("ip", "node.ip"), ("host", "node.ip"), ("node", "node.label"), ("label", "node.label"), ("message", "prev.output")):
        if isinstance(body.get(src), (str, int, float)) and str(body.get(src)).strip():
            wctx.setdefault(dst, str(body[src])[:500])
    hooks = tuple(str(n.get("id")) for n in flow.get("nodes") or [] if n.get("type") == "trigger_webhook")
    res = execute_flow(saved, topology, data_dir, fid, dry_run=dry_run, initial_ctx=wctx, start_at=hooks)
    event_label = str(body.get("event") or body.get("alertname") or body.get("source") or "webhook").strip()[:80]
    entry = {
        "id": "wh_" + secrets.token_hex(4),
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "flowId": fid,
        "flowName": str(flow.get("name") or fid),
        "sourceIp": str(source_ip or ""),
        "event": event_label,
        "dryRun": dry_run,
        "steps": len(res.get("trace") or []),
        "ok": not res.get("failed"),
    }
    log = saved.setdefault("v43WebhookLog", [])
    if not isinstance(log, list):
        log = []
        saved["v43WebhookLog"] = log
    log.insert(0, entry)
    del log[50:]
    return {"ok": True, "flowId": fid, "flowName": flow.get("name"), "dryRun": dry_run, "trace": res.get("trace") or [], "logEntry": entry}


def run_flow_webhook(read_settings: Callable[[], dict[str, Any]], update_settings: Callable[[Callable[[dict[str, Any]], Any]], Any], topology: dict[str, Any],
                     data_dir: Path, flow_id: str, secret: str, payload: dict[str, Any], source_ip: str) -> dict[str, Any]:
    """trigger_flow_webhook() on a copy of the settings, without holding their lock: a flow can wait, or call slow services.
    What the flow and the log changed is then saved, unless someone else changed the same setting meanwhile."""
    work = read_settings()
    before = json.loads(json.dumps(work))
    res = trigger_flow_webhook(work, topology, data_dir, flow_id, secret, payload, source_ip)

    def _inbox(settings: dict[str, Any]) -> list[Any]:
        push = settings.get("v43Push")
        items = push.get("inbox") if isinstance(push, dict) else None
        return items if isinstance(items, list) else []

    old_ids = {e.get("id") for e in _inbox(before) if isinstance(e, dict)}
    from_flow = [e for e in _inbox(work) if isinstance(e, dict) and e.get("id") not in old_ids]

    def _save(cur: dict[str, Any]) -> None:
        for k, v in work.items():
            if k not in ("v43WebhookLog", "v43Push") and v != before.get(k) and cur.get(k) == before.get(k):
                cur[k] = v
        log = cur.get("v43WebhookLog")
        cur["v43WebhookLog"] = [res["logEntry"], *(log if isinstance(log, list) else [])][:50]
        push = cur.get("v43Push") if isinstance(cur.get("v43Push"), dict) else {}
        if from_flow:
            push["inbox"] = [*from_flow, *_inbox(cur)][:25]
            cur["v43Push"] = push
        if push.get("notifyFlowTrigger", True):
            add_page_alert(cur, "flow", str(res.get("flowName") or flow_id), {"ip": source_ip or "?", "n": len(res.get("trace") or [])})

    update_settings(_save)
    return res


# ── 2. External Secrets Bridge (Env / Vault / Bitwarden / 1Password) ─────────

SECRET_REF_FORMS = "${ENV:NAME}, ${VAULT:path#key}, ${BW:item#field}, ${OP:op://vault/item/field}"
SECRET_REF_RE = re.compile(r"^\$\{(ENV|VAULT|BW|OP):([^}]+)\}$")


def _mask_secret(val: str) -> str:
    s = str(val or "")
    if len(s) <= 4:
        return "••••"
    return s[:2] + "•" * min(12, max(4, len(s) - 4)) + s[-2:]


class _Reason(str):
    """Why a reference has no value: English text that also carries the key of its translation."""
    key = ""
    params: dict[str, Any] = {}


def _why(key: str, text: str, **params: Any) -> _Reason:
    r = _Reason(text)
    r.key, r.params = key, params
    return r


def _off(name: str) -> _Reason:
    return _why("v43SecErrOff", f"{name} is not turned on.", name=name)


def _no_cli(name: str) -> _Reason:
    return _why("v43SecErrCli", f"The command {name} is not installed on the Z9 server.", name=name)


def _not_there(name: str, place: str) -> _Reason:
    return _why("v43SecErrMissing", f"{place} has no {name}.", name=name, place=place)


def _count_secret_refs(obj: Any) -> int:
    if isinstance(obj, str):
        return 1 if SECRET_REF_RE.match(obj.strip()) else 0
    if isinstance(obj, dict):
        return sum(_count_secret_refs(v) for v in obj.values())
    if isinstance(obj, list):
        return sum(_count_secret_refs(v) for v in obj)
    return 0


def get_secrets_config(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v43Secrets")
    if not isinstance(cfg, dict):
        cfg = {}
    env_prefix = str(cfg.get("envPrefix") if cfg.get("envPrefix") is not None else "LANNOC_").strip()
    matching_env = sorted(k for k in os.environ.keys() if (not env_prefix or k.startswith(env_prefix)))[:25]
    return {
        "envEnabled": bool(cfg.get("envEnabled", True)),
        "envPrefix": env_prefix,
        "matchingEnvVars": matching_env,
        "vaultEnabled": bool(cfg.get("vaultEnabled", False)),
        "vaultUrl": str(cfg.get("vaultUrl") or "").strip(),
        "vaultNamespace": str(cfg.get("vaultNamespace") or "").strip(),
        "vaultMount": str(cfg.get("vaultMount") or "secret").strip(),
        "hasVaultToken": bool(str(cfg.get("vaultToken") or "").strip() or os.environ.get("VAULT_TOKEN")),
        "bwEnabled": bool(cfg.get("bwEnabled", False)),
        "bwCliAvailable": bool(shutil.which("bw")),
        "opEnabled": bool(cfg.get("opEnabled", False)),
        "opCliAvailable": bool(shutil.which("op")),
        "activeRefCount": _count_secret_refs(saved),
    }


def save_secrets_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = saved.get("v43Secrets")
    if not isinstance(cur, dict):
        cur = {}
    cur["envEnabled"] = bool(body.get("envEnabled", cur.get("envEnabled", True)))
    cur["envPrefix"] = str(body.get("envPrefix", cur.get("envPrefix", "LANNOC_"))).strip()[:40]
    cur["vaultEnabled"] = bool(body.get("vaultEnabled", cur.get("vaultEnabled", False)))
    cur["vaultUrl"] = str(body.get("vaultUrl", cur.get("vaultUrl", ""))).strip().rstrip("/")[:200]
    cur["vaultNamespace"] = str(body.get("vaultNamespace", cur.get("vaultNamespace", ""))).strip()[:80]
    cur["vaultMount"] = str(body.get("vaultMount", cur.get("vaultMount", "secret"))).strip().strip("/")[:60] or "secret"
    tok = str(body.get("vaultToken") or "").strip()
    if tok:
        cur["vaultToken"] = tok
    elif body.get("clearVaultToken"):
        cur.pop("vaultToken", None)
    cur["bwEnabled"] = bool(body.get("bwEnabled", cur.get("bwEnabled", False)))
    cur["opEnabled"] = bool(body.get("opEnabled", cur.get("opEnabled", False)))
    saved["v43Secrets"] = cur
    return get_secrets_config(saved)


def resolve_secret_ref(ref_str: str, saved: dict[str, Any]) -> tuple[str | None, str, str]:
    """Return (resolved_value_or_None, provider, error_message)."""
    raw = str(ref_str or "").strip()
    m = SECRET_REF_RE.match(raw)
    if not m:
        return None, "none", _why("v43SecErrFormat", "Write the reference like this: " + SECRET_REF_FORMS, forms=SECRET_REF_FORMS)
    provider, expr = m.group(1), m.group(2).strip()
    cfg = (saved or {}).get("v43Secrets") if isinstance((saved or {}).get("v43Secrets"), dict) else {}

    if provider == "ENV":
        if not cfg.get("envEnabled", True):
            return None, "ENV", _off("ENV")
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", expr):
            return None, "ENV", _why("v43SecErrFormat", "Write the reference like this: ${ENV:NAME}", forms="${ENV:NAME}")
        prefix = str(cfg.get("envPrefix") if cfg.get("envPrefix") is not None else "LANNOC_").strip()
        if prefix and not expr.startswith(prefix):
            return None, "ENV", _why("v43SecErrPrefix", f"The name must start with {prefix}.", prefix=prefix)
        val = os.environ.get(expr)
        if val is None:
            return None, "ENV", _why("v43SecErrUnset", f"The Z9 server has no environment variable {expr}.", name=expr)
        return val, "ENV", ""

    if provider == "VAULT":
        if not cfg.get("vaultEnabled"):
            return None, "VAULT", _off("HashiCorp Vault")
        vurl = str(cfg.get("vaultUrl") or os.environ.get("VAULT_ADDR") or "").strip().rstrip("/")
        vtok = str(cfg.get("vaultToken") or os.environ.get("VAULT_TOKEN") or "").strip()
        if not vurl or not vtok:
            return None, "VAULT", _why("v43SecErrVault", "Save the address and the token of Vault first.")
        if "#" not in expr:
            return None, "VAULT", _why("v43SecErrFormat", "Write the reference like this: ${VAULT:lan/router#password}", forms="${VAULT:lan/router#password}")
        spath, key = expr.split("#", 1)
        mount = str(cfg.get("vaultMount") or "secret").strip().strip("/")
        api_url = f"{vurl}/v1/{mount}/data/{spath.lstrip('/')}"
        headers = {"X-Vault-Token": vtok, "Accept": "application/json"}
        ns = str(cfg.get("vaultNamespace") or "").strip()
        if ns:
            headers["X-Vault-Namespace"] = ns
        req = urllib.request.Request(api_url, headers=headers, method="GET")
        try:
            with open_url(req, 6) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            inner = (data.get("data") or {}).get("data") if isinstance(data.get("data"), dict) else data.get("data")
            if isinstance(inner, dict) and key in inner:
                return str(inner[key]), "VAULT", ""
            return None, "VAULT", _not_there(key, spath)
        except Exception as exc:
            return None, "VAULT", f"Vault error: {exc}"

    if provider == "BW":
        if not cfg.get("bwEnabled"):
            return None, "BW", _off("Bitwarden CLI")
        bw = shutil.which("bw")
        if not bw:
            return None, "BW", _no_cli("bw")
        item_name, field = (expr.split("#", 1) + ["password"])[:2]
        try:
            cp = subprocess.run([bw, "get", "item", "--", item_name], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
            if cp.returncode != 0:
                return None, "BW", (cp.stderr or cp.stdout or "bw CLI failed").strip()[:160]
            j = json.loads(cp.stdout)
            if field in ("username", "password") and isinstance(j.get("login"), dict):
                v = j["login"].get(field)
                if v is not None:
                    return str(v), "BW", ""
            for cf in (j.get("fields") or []):
                if str(cf.get("name") or "").lower() == field.lower():
                    return str(cf.get("value") or ""), "BW", ""
            return None, "BW", _not_there(field, item_name)
        except Exception as exc:
            return None, "BW", f"Bitwarden error: {exc}"

    if provider == "OP":
        if not cfg.get("opEnabled"):
            return None, "OP", _off("1Password CLI")
        op = shutil.which("op")
        if not op:
            return None, "OP", _no_cli("op")
        if not expr.startswith("op://"):
            return None, "OP", _why("v43SecErrFormat", "Write the reference like this: ${OP:op://vault/item/field}", forms="${OP:op://vault/item/field}")
        try:
            cp = subprocess.run([op, "read", expr], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
            if cp.returncode != 0:
                return None, "OP", (cp.stderr or cp.stdout or "op CLI failed").strip()[:160]
            return cp.stdout.strip(), "OP", ""
        except Exception as exc:
            return None, "OP", f"1Password error: {exc}"

    return None, provider, "Unsupported provider"


# Settings reader for resolve_secret(); serve_map.py sets it at startup (modules cannot find the
# settings file themselves). It must not take the settings lock: callers may already hold it.
_settings_reader: Callable[[], dict[str, Any]] | None = None


def set_settings_reader(reader: Callable[[], dict[str, Any]] | None) -> None:
    global _settings_reader
    _settings_reader = reader


def resolve_secret(value: str, saved: dict[str, Any] | None = None) -> str:
    """Resolves a ${ENV:...}, ${VAULT:...}, ${BW:...} or ${OP:...} reference to its value.

    Anything that is not a reference is returned as it is. A reference that cannot be resolved is
    also returned as it is (like resolve_secrets_in_dict), so the integration fails with its own
    login error, and the reason is logged without the value."""
    s = str(value or "").strip()
    if not s or not SECRET_REF_RE.match(s):
        return s
    if saved is None:
        try:
            saved = _settings_reader() if _settings_reader else {}
        except Exception:
            saved = {}
    val, provider, err = resolve_secret_ref(s, saved or {})
    if err or val is None:
        print(f"[secrets] could not resolve {provider} reference: {err or 'not resolved'}", flush=True)
        return s
    return val


def require_secret(value: str) -> str:
    """Like resolve_secret(), but a reference that cannot be looked up is refused (KeyedError): its text must not be sent as a password."""
    if not SECRET_REF_RE.match(str(value or "").strip()):
        return str(value or "")
    val, provider, err = resolve_secret_ref(value, (_settings_reader() if _settings_reader else {}) or {})
    if val is not None and not err:
        return val
    if isinstance(err, _Reason):
        raise KeyedError(err.key, str(err), err.params)
    raise KeyedError("v60WrFailed", f"{provider} did not answer: {err}", {"vendor": provider, "detail": str(err)})


def test_secret_ref(saved: dict[str, Any], ref_str: str) -> dict[str, Any]:
    val, provider, err = resolve_secret_ref(ref_str, saved)
    if err or val is None:
        return {"ok": False, "provider": provider, "error": str(err or "Not resolved"),
                **({"error_key": err.key, "error_params": err.params} if isinstance(err, _Reason) else {})}
    return {"ok": True, "provider": provider, "masked": _mask_secret(val), "length": len(val)}


def resolve_secrets_in_dict(obj: Any, saved: dict[str, Any]) -> Any:
    if isinstance(obj, str) and SECRET_REF_RE.match(obj.strip()):
        val, _, err = resolve_secret_ref(obj.strip(), saved)
        return val if (not err and val is not None) else obj
    if isinstance(obj, dict):
        return {k: resolve_secrets_in_dict(v, saved) for k, v in obj.items()}
    if isinstance(obj, list):
        return [resolve_secrets_in_dict(v, saved) for v in obj]
    return obj


# ── 3. Multi-Floor / Multi-Building Riser Links ──────────────────────────────

def _node_floor(node: dict[str, Any]) -> str:
    return str(node.get("floor") or node.get("building") or "").strip()


def list_risers(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    nodes = topology.get("nodes") or []
    links = topology.get("links") or []
    node_map = {str(n.get("id")): n for n in nodes if n.get("id")}
    floors = sorted({f for f in (_node_floor(n) for n in nodes) if f})

    manual_raw = (saved or {}).get("v43Risers")
    manual: list[dict[str, Any]] = []
    if isinstance(manual_raw, list):
        for r in manual_raw:
            if not isinstance(r, dict):
                continue
            fn = node_map.get(str(r.get("fromNodeId") or ""))
            tn = node_map.get(str(r.get("toNodeId") or ""))
            manual.append({
                "id": str(r.get("id") or ""),
                "label": str(r.get("label") or ""),
                "fromNodeId": str(r.get("fromNodeId") or ""),
                "fromLabel": str((fn or {}).get("label") or r.get("fromNodeId") or ""),
                "fromFloor": str(r.get("fromFloor") or _node_floor(fn or {})),
                "toNodeId": str(r.get("toNodeId") or ""),
                "toLabel": str((tn or {}).get("label") or r.get("toNodeId") or ""),
                "toFloor": str(r.get("toFloor") or _node_floor(tn or {})),
                "medium": str(r.get("medium") or ""),
                "speed": str(r.get("speed") or ""),
                "notes": str(r.get("notes") or ""),
                "auto": False,
            })

    seen_pairs = {(r["fromNodeId"], r["toNodeId"]) for r in manual} | {(r["toNodeId"], r["fromNodeId"]) for r in manual}
    auto_risers: list[dict[str, Any]] = []
    for lk in links:
        a = str(lk.get("from") or "")
        b = str(lk.get("to") or "")
        if not a or not b or (a, b) in seen_pairs:
            continue
        na, nb = node_map.get(a), node_map.get(b)
        if not na or not nb:
            continue
        fa, fb = _node_floor(na), _node_floor(nb)
        if fa and fb and fa != fb:
            seen_pairs.add((a, b))
            auto_risers.append({
                "id": f"auto_{a}_{b}",
                "label": f"{fa} ↔ {fb}",
                "fromNodeId": a,
                "fromLabel": str(na.get("label") or a),
                "fromFloor": fa,
                "toNodeId": b,
                "toLabel": str(nb.get("label") or b),
                "toFloor": fb,
                "medium": str(lk.get("type") or "uplink"),
                "speed": str(lk.get("speed") or ""),
                "notes": "",
                "auto": True,
            })

    infra_nodes = [
        {"id": str(n.get("id")), "label": str(n.get("label") or n.get("id")), "floor": _node_floor(n), "category": str(n.get("category") or "")}
        for n in nodes if n.get("id")
    ]
    infra_nodes.sort(key=lambda n: n["label"].lower())
    return {"risers": manual + auto_risers, "floors": floors, "nodes": infra_nodes}


def save_riser(saved: dict[str, Any], body: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """A riser between two devices of the map. An empty floor is taken from the device."""
    nodes = {str(n.get("id")): n for n in topology.get("nodes") or [] if n.get("id")}
    ends = [str(body.get(k) or "").strip() for k in ("fromNodeId", "toNodeId")]
    if ends[0] == ends[1] or not all(e in nodes for e in ends):
        raise KeyedError("v43ErrRiserNodes", "Choose two different devices that are on the map.")
    floors = []
    for end, field in zip(ends, ("fromFloor", "toFloor")):
        floor = str(body.get(field) or "").strip()[:50] or _node_floor(nodes[end])[:50]
        if not floor:
            name = str(nodes[end].get("label") or end)
            raise KeyedError("v43ErrRiserFloor", f"Enter the floor or building of {name}.", {"name": name})
        floors.append(floor)
    arr = [r for r in (saved.get("v43Risers") or []) if isinstance(r, dict) and str(r.get("id")) != str(body.get("id") or "")]
    if len(arr) >= 60:
        raise list_full(60)
    rec = {
        "id": str(body.get("id") or ("riser_" + secrets.token_hex(4))).strip()[:40],
        "label": str(body.get("label") or f"{floors[0]} ↔ {floors[1]}").strip()[:110],
        "fromNodeId": ends[0], "fromFloor": floors[0], "toNodeId": ends[1], "toFloor": floors[1],
        "medium": str(body.get("medium") or "").strip()[:40],
        "speed": str(body.get("speed") or "").strip()[:24],
        "notes": str(body.get("notes") or "").strip()[:160],
    }
    saved["v43Risers"] = [rec, *arr]
    return rec


def delete_riser(saved: dict[str, Any], riser_id: str) -> None:
    arr = [r for r in (saved.get("v43Risers") or []) if isinstance(r, dict) and str(r.get("id")) != str(riser_id)]
    saved["v43Risers"] = arr


# ── 4. PWA Mobile Quick-Actions & Web Push Alert Hub ─────────────────────────

def get_push_config(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v43Push")
    if not isinstance(cfg, dict):
        cfg = {}
    inbox = cfg.get("inbox") if isinstance(cfg.get("inbox"), list) else []
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "notifyCriticalOffline": bool(cfg.get("notifyCriticalOffline", True)),
        "notifyFlowTrigger": bool(cfg.get("notifyFlowTrigger", True)),
        "notifyRogueArp": bool(cfg.get("notifyRogueArp", True)),
        "inbox": inbox[:20],
    }


def save_push_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = saved.get("v43Push")
    if not isinstance(cur, dict):
        cur = {}
    if "enabled" in body:
        cur["enabled"] = bool(body.get("enabled"))
    if "notifyCriticalOffline" in body:
        cur["notifyCriticalOffline"] = bool(body.get("notifyCriticalOffline"))
    if "notifyFlowTrigger" in body:
        cur["notifyFlowTrigger"] = bool(body.get("notifyFlowTrigger"))
    if "notifyRogueArp" in body:
        cur["notifyRogueArp"] = bool(body.get("notifyRogueArp"))
    cur.pop("subscriptions", None)  # older versions kept made-up ones: nothing was ever sent to them
    saved["v43Push"] = cur
    return get_push_config(saved)


def push_alert_event(saved: dict[str, Any], title: str, message: str, severity: str = "info") -> dict[str, Any]:
    cur = saved.setdefault("v43Push", {})
    if not isinstance(cur, dict):
        cur = {}
        saved["v43Push"] = cur
    inbox = cur.setdefault("inbox", [])
    if not isinstance(inbox, list):
        inbox = []
        cur["inbox"] = inbox
    ev = {
        "id": "push_" + secrets.token_hex(4),
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "title": str(title or "Z9 Control Center Alert")[:80],
        "message": str(message or "")[:240],
        "severity": str(severity or "info")[:16],
    }
    inbox.insert(0, ev)
    del inbox[25:]
    return ev


# What the page alerts are about: the switch in the card, and the text (English, and the keys of its translation).
_PAGE_ALERTS: dict[str, tuple[str, str, str, str, str, str]] = {
    "critical_offline": ("notifyCriticalOffline", "v43EvOffline", "{name} is offline", "", "", "critical"),
    "rogue_arp": ("notifyRogueArp", "v43EvMac", "{ip} ({name}) answers from an unknown device: {mac}", "", "", "critical"),
    "flow": ("notifyFlowTrigger", "v43EvFlow", "A webhook started the flow {name}", "v43EvFlowMsg", "From {ip}, steps: {n}", "info"),
    "config_drift": ("", "v43EvDrift", "The configuration of {name} has changed", "", "", "warn"),
}


def wants_page_alert(saved: dict[str, Any], kind: str) -> bool:
    return bool(get_push_config(saved).get(_PAGE_ALERTS[kind][0]))


def add_page_alert(saved: dict[str, Any], kind: str, name: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    _, title_key, title, message_key, message, severity = _PAGE_ALERTS[kind]
    vals = {**(params or {}), "name": name}
    ev = push_alert_event(saved, title.format(**vals), message.format(**vals), severity)
    ev.update({"titleKey": title_key, "messageKey": message_key, "params": vals})
    return ev


def important_device_at(topology: dict[str, Any], ips: list[Any]) -> dict[str, str] | None:
    """The router, firewall or critical device that the map has at one of these addresses, if its MAC address is known."""
    want = {str(ip) for ip in ips}
    for n in topology.get("nodes") or []:
        important = n.get("critical") is True or str(n.get("category") or "").lower() in ("router", "gateway", "firewall", "modem")
        ip = next((i for i in node_ips(n) if i in want), "") if important and (n.get("mac") or n.get("macs")) else ""
        if ip:
            return {"label": str(n.get("label") or n.get("id") or ip), "ip": ip}
    return None


def get_quick_actions_snapshot(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    nodes = topology.get("nodes") or []
    total = len(nodes)
    offline_nodes = [n for n in nodes if n.get("online") is False]
    critical_offline = [
        {"id": str(n.get("id")), "label": str(n.get("label") or n.get("id")), "ip": ((n.get("ips") or [""])[0])}
        for n in offline_nodes if n.get("critical") is True
    ][:10]

    wol_targets = []
    for n in nodes:
        mac = str(n.get("mac") or "").strip()
        if not mac or len(mac) < 11:
            continue
        wol_targets.append({
            "id": str(n.get("id") or ""),
            "label": str(n.get("label") or n.get("id") or ""),
            "mac": mac,
            "ip": str((n.get("ips") or [""])[0]),
            "online": n.get("online") is not False,
            "critical": bool(n.get("critical")),
        })
    wol_targets.sort(key=lambda x: (not x["critical"], x["online"], x["label"].lower()))

    flows = [
        {"id": str(f.get("id")), "name": str(f.get("name") or f.get("id")), "enabled": bool(f.get("enabled", True))}
        for f in list_flows(saved)[:12]
    ]

    return {
        "summary": {
            "total": total,
            "online": max(0, total - len(offline_nodes)),
            "offline": len(offline_nodes),
            "criticalOffline": critical_offline,
        },
        "wolTargets": wol_targets[:12],
        "flows": flows,
        "push": get_push_config(saved),
    }


# ============================================================================
# Z9 Control Center v4.1 — Phase 1 Automation, Power & Recovery Engine (zero-dependency Python 3.12 stdlib):
#   1. Secure SSH Key Vault (/data/ssh_keys/, 0600 perms, Ed25519 keygen, import, never exposes private key)
#   2. Quick Remote Console & Script Runner (Bash via SSH, PowerShell via SSH or local)
#   3. Visual Automation & Recovery Flow Builder Engine (node-graph DAG executor + dry-run trace)
#   4. Wake-on-LAN (WoL) Magic Packet & Dependency Boot Orchestrator
#   5. 3-2-1 Backup Health Auditor
#   6. Rack Power Cost (€/month) & Thermal (BTU/hr) Calculator
# ============================================================================


# ── 1. Secure SSH Key Vault ──────────────────────────────────────────────────

def _ssh_vault_dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "ssh_keys"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def _vault_index_path(data_dir: Path) -> Path:
    return _ssh_vault_dir(data_dir) / "index.json"


_VAULT_LOCK = threading.Lock()
MAX_SSH_KEYS = 50


def _read_vault_index(data_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(_vault_index_path(data_dir), [])
    return [it for it in raw if isinstance(it, dict)] if isinstance(raw, list) else []


def _add_to_vault(data_dir: Path, meta: dict[str, Any]) -> None:
    with _VAULT_LOCK:
        write_json(_vault_index_path(data_dir), [meta, *_read_vault_index(data_dir)])


def _safe_key_chmod(path: Path) -> None:
    """Only this account may read the key: ssh ignores one that others can open. Windows files get the rights of their folder."""
    try:
        os.chmod(path, 0o600)
        if os.name == "nt":
            who = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
            sid = re.search(r"S-1-[0-9-]+", who.stdout)
            if sid:
                subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", f"*{sid[0]}:F", "*S-1-5-18:F"],
                               capture_output=True, timeout=10, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass


def _keygen() -> str:
    exe = shutil.which("ssh-keygen")
    if not exe:
        raise RuntimeError("ssh-keygen is not installed on this host")
    return exe


def _fingerprint_for(path: Path) -> str:
    """The key's fingerprint, or "" when ssh-keygen cannot read the file as a key."""
    try:
        cp = subprocess.run([_keygen(), "-lf", str(path)], capture_output=True, text=True, timeout=5, stdin=subprocess.DEVNULL)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return ""
    parts = cp.stdout.split()
    return parts[1] if cp.returncode == 0 and len(parts) >= 2 else ""


def _public_half(path: Path) -> str:
    """The public key of a private key file. KeyedError when ssh could not use it either: nobody is there to type a passphrase."""
    cp = subprocess.run([_keygen(), "-y", "-P", "", "-f", str(path)], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
    if cp.returncode == 0 and cp.stdout.strip():
        return cp.stdout.strip()
    if "passphrase" in cp.stderr.lower():
        raise KeyedError("errSshKeyPass", "This key has a passphrase, so flows and the console can't use it. Import a key without one.")
    raise KeyedError("errSshKeyBad", "This isn't a private key that ssh can read.")


def list_ssh_keys(data_dir: Path) -> list[dict[str, Any]]:
    """Return SSH key metadata only — NEVER returns private key material.
    Also auto-discovers manually placed or Docker read-only mounted *.key / id_* files in /data/ssh_keys/.
    """
    d = _ssh_vault_dir(data_dir)
    out: list[dict[str, Any]] = []
    seen_files: set[str] = set()
    for it in _read_vault_index(data_dir):
        kid = str(it.get("id") or "")
        fp = d / f"{kid}.key"
        if not kid or not fp.is_file():
            continue
        seen_files.add(fp.name)
        out.append({
            "id": kid,
            "name": str(it.get("name") or kid),
            "keyType": str(it.get("keyType") or "ed25519"),
            "fingerprint": str(it.get("fingerprint") or ""),
            "publicKey": str(it.get("publicKey") or ""),
            "createdAt": str(it.get("createdAt") or ""),
            "manual": False,
        })
    # Auto-discover manually mounted/placed keys (e.g. Docker :ro bind mounts)
    for fp in sorted(d.iterdir()):
        if not fp.is_file() or fp.name in seen_files or fp.name == "index.json" or fp.name.endswith(".pub"):
            continue
        if not (fp.name.endswith((".key", ".pem")) or fp.name.startswith("id_")):
            continue
        kid = fp.stem if fp.name.endswith((".key", ".pem")) else fp.name
        pub_fp = Path(str(fp) + ".pub")
        pub_txt = pub_fp.read_text(encoding="utf-8", errors="replace").strip() if pub_fp.is_file() else ""
        fp_str = _fingerprint_for(fp)
        out.append({
            "id": f"file:{fp.name}",
            "name": f"{kid} (mounted)",
            "keyType": "manual",
            "fingerprint": fp_str,
            "publicKey": pub_txt,
            "createdAt": time.strftime("%Y-%m-%d", time.gmtime(fp.stat().st_mtime)),
            "manual": True,
        })
    return out


def generate_ssh_key(data_dir: Path, name: str) -> dict[str, Any]:
    label = str(name or "").strip()[:60]
    if not label:
        raise ValueError("Key name is required")
    keygen = _keygen()
    if len(_read_vault_index(data_dir)) >= MAX_SSH_KEYS:
        raise list_full(MAX_SSH_KEYS)
    d = _ssh_vault_dir(data_dir)
    kid = "k_" + secrets.token_hex(6)
    priv_path = d / f"{kid}.key"
    pub_path = d / f"{kid}.key.pub"
    comment = re.sub(r"[^a-zA-Z0-9._@-]", "-", f"lannoc-{label}")
    cp = subprocess.run(
        [keygen, "-t", "ed25519", "-N", "", "-C", comment, "-f", str(priv_path)],
        capture_output=True, text=True, timeout=15,
    )
    if cp.returncode != 0 or not priv_path.is_file():
        raise RuntimeError(cp.stderr.strip() or "ssh-keygen failed")
    _safe_key_chmod(priv_path)
    pub_txt = pub_path.read_text(encoding="utf-8", errors="replace").strip() if pub_path.is_file() else ""
    fp = _fingerprint_for(priv_path)
    meta = {
        "id": kid,
        "name": label,
        "keyType": "ed25519",
        "fingerprint": fp,
        "publicKey": pub_txt,
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    _add_to_vault(data_dir, meta)
    return meta


def import_ssh_key(data_dir: Path, name: str, private_key: str, public_key: str = "") -> dict[str, Any]:
    del public_key  # worked out from the private key, so the two always belong together
    label = str(name or "").strip()[:60]
    pem = str(private_key or "").strip()
    if not label:
        raise ValueError("Key name is required")
    if "PRIVATE KEY" not in pem or "-----BEGIN " not in pem:
        raise ValueError("Valid PEM / OpenSSH private key is required")
    if len(_read_vault_index(data_dir)) >= MAX_SSH_KEYS:
        raise list_full(MAX_SSH_KEYS)
    d = _ssh_vault_dir(data_dir)
    kid = "k_" + secrets.token_hex(6)
    priv_path = d / f"{kid}.key"
    with os.fdopen(os.open(priv_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(pem.replace("\r\n", "\n") + "\n")
    _safe_key_chmod(priv_path)
    try:
        pub_txt = _public_half(priv_path)
    except Exception:
        priv_path.unlink()
        raise
    (d / f"{kid}.key.pub").write_text(pub_txt + "\n", encoding="utf-8", newline="\n")
    ktype = pub_txt.split()[0].removeprefix("ssh-").removeprefix("ecdsa-sha2-")
    fp = _fingerprint_for(priv_path)
    meta = {
        "id": kid,
        "name": label,
        "keyType": ktype,
        "fingerprint": fp,
        "publicKey": pub_txt,
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    _add_to_vault(data_dir, meta)
    return meta


def delete_ssh_key(data_dir: Path, key_id: str) -> list[dict[str, Any]]:
    if str(key_id or "").startswith("file:"):
        raise KeyedError("errSshKeyMounted", "This key was put on the server as a file. Remove the file there.")
    kid = re.sub(r"[^a-zA-Z0-9_-]", "", str(key_id or ""))
    d = _ssh_vault_dir(data_dir)
    with _VAULT_LOCK:
        items = _read_vault_index(data_dir)
        if kid not in [str(it.get("id")) for it in items]:
            raise ValueError("SSH key not found")
        for suffix in (".key", ".key.pub"):
            (d / f"{kid}{suffix}").unlink(missing_ok=True)
        write_json(_vault_index_path(data_dir), [it for it in items if str(it.get("id")) != kid])
    return list_ssh_keys(data_dir)


def resolve_ssh_key_path(data_dir: Path, key_id: str) -> Path | None:
    raw = str(key_id or "").strip()
    if not raw:
        return None
    if raw.startswith("file:"):
        fname = Path(raw[5:]).name
        p = _ssh_vault_dir(data_dir) / fname
        return p if p.is_file() else None
    kid = re.sub(r"[^a-zA-Z0-9_-]", "", raw)
    if not kid:
        return None
    p = _ssh_vault_dir(data_dir) / f"{kid}.key"
    return p if p.is_file() else None


# ── 2. Quick Remote Console & Script Runner (Bash / PowerShell) ──────────────

SCRIPT_TIMEOUT_SEC = 180  # default max runtime (3 minutes) for SSH/PowerShell/Ansible blocks
SCRIPT_MAX_TIMEOUT_SEC = 3600  # upper bound (60 minutes) for configurable block max runtime


def parse_max_runtime_sec(cfg: dict[str, Any] | None, *, default: int = SCRIPT_TIMEOUT_SEC, min_sec: int = 3, max_sec: int = SCRIPT_MAX_TIMEOUT_SEC) -> int:
    """Parse maxRuntimeSec / maxRuntime (accepting seconds or '5m'/'120s' strings) with safe bounds."""
    raw = (cfg or {}).get("maxRuntimeSec")
    if raw in (None, ""):
        raw = (cfg or {}).get("maxRuntime")
    if raw in (None, ""):
        return max(min_sec, min(max_sec, int(default)))
    s = str(raw).strip().lower()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(s|sec|secs|seconds?|m|min|mins|minutes?)?", s)
    if not m:
        return max(min_sec, min(max_sec, int(default)))
    val = float(m.group(1))
    unit = m.group(2) or "s"
    sec = int(round(val * 60.0)) if unit.startswith("m") else int(round(val))
    return max(min_sec, min(max_sec, sec))


def _run_script(cmd: list[str], stdin: bytes | None, timeout: int) -> "subprocess.CompletedProcess[bytes]":
    try:  # bytes: text mode would send the script with this computer's line ends and character set
        return subprocess.run(cmd, input=stdin if stdin is not None else b"", capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:  # its own text shows the whole command
        raise KeyedError("errScriptTimeout", f"No result within {timeout} seconds, so Z9 stopped waiting.", {"sec": timeout}) from None


# Reads the script as base64 from standard input: a command line on Windows ends at 8191 characters. The end that is
# added gives the exit code of the last program; it is left out where it does not fit (begin / process / end blocks).
_POWERSHELL_START = """
$ProgressPreference = 'SilentlyContinue'
try { [Console]::OutputEncoding = New-Object Text.UTF8Encoding $false } catch {}
$z9s = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((@($input) -join '')))
try { $z9b = [ScriptBlock]::Create($z9s + "`nif (-not `$?) { if (`$LASTEXITCODE) { exit `$LASTEXITCODE }; exit 1 }") } catch { $z9b = [ScriptBlock]::Create($z9s) }
. $z9b
"""


def _powershell_run(script: str) -> tuple[list[str], bytes]:
    """(arguments for PowerShell, what goes to its standard input)"""
    start = base64.b64encode(_POWERSHELL_START.encode("utf-16le")).decode("ascii")
    return (["-NoProfile", "-NonInteractive", "-OutputFormat", "Text", "-EncodedCommand", start],
            base64.encodebytes(script.encode("utf-8")))


def _powershell_errors(raw: bytes) -> bytes:
    """Windows PowerShell writes its errors as XML when nobody sits at the screen: only their text is kept."""
    text = (raw or b"").decode("utf-8", errors="replace")
    if "#< CLIXML" not in text:
        return raw or b""

    def plain(m: "re.Match[str]") -> str:
        said = "".join(re.findall(r'<S S="(?:Error|Warning)">(.*?)</S>', m.group(0), re.S))
        return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda c: chr(int(c.group(1), 16)), _html.unescape(said))
    return re.sub(r"#< CLIXML\s*<Objs.*?</Objs>", plain, text, flags=re.S).encode("utf-8", errors="replace")


def _tail(raw: bytes, limit: int) -> str:
    return (raw or b"").decode("utf-8", errors="replace").replace("\r\n", "\n")[-limit:]


def run_remote_script(
    data_dir: Path,
    host: str,
    script: str,
    mode: str = "bash_ssh",
    user: str = "root",
    port: int = 22,
    key_id: str = "",
    timeout: int = SCRIPT_TIMEOUT_SEC,
) -> dict[str, Any]:
    """Execute Bash over SSH, PowerShell over SSH (Windows OpenSSH), or local PowerShell."""
    mode = str(mode or "bash_ssh").strip().lower()
    script_text = str(script or "").strip()
    if not script_text:
        raise ValueError("Script or command is required")
    timeout = max(3, min(SCRIPT_MAX_TIMEOUT_SEC, int(timeout or SCRIPT_TIMEOUT_SEC)))
    t0 = time.monotonic()

    if mode == "powershell_local":
        ps_bin = shutil.which("pwsh") or shutil.which("powershell")
        if not ps_bin:
            raise RuntimeError("PowerShell (powershell / pwsh) is not installed on this host")
        args, stdin_data = _powershell_run(script_text)
        cp = _run_script([ps_bin, *args], stdin_data, timeout)
        return {
            "ok": cp.returncode == 0,
            "exitCode": cp.returncode,
            "stdout": _tail(cp.stdout, 12000),
            "stderr": _tail(_powershell_errors(cp.stderr), 6000),
            "durationMs": int((time.monotonic() - t0) * 1000),
            "mode": mode,
            "host": "localhost",
        }

    safe_host = str(host or "").strip()
    safe_user = str(user or "").strip() or "root"
    if not safe_host:
        raise ValueError("Target host / IP is required")
    # Refused, not cleaned: a name with characters left out can be another computer or another user
    if not re.fullmatch(r"[A-Za-z0-9:][A-Za-z0-9._:%-]*", safe_host) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._@\\$-]*", safe_user):
        raise KeyedError("errSshTarget", "The host or user name has characters that can't be used.")
    safe_port = int(number_between("port", port or 22, 1, 65535))
    ssh_bin = shutil.which("ssh")
    if not ssh_bin:
        raise RuntimeError("ssh client is not installed on this host")

    cmd = [
        ssh_bin,
        "-o", "BatchMode=yes",
        *ssh_host_keys.options(),
        "-o", "ConnectTimeout=6",
        "-p", str(safe_port),
    ]
    key_path = resolve_ssh_key_path(data_dir, key_id)
    if key_id and not key_path:
        raise KeyedError("errSshKeyGone", "The chosen SSH key is no longer in the vault. Choose another one.")
    if key_path:
        cmd += ["-i", str(key_path), "-o", "IdentitiesOnly=yes"]

    target = f"{safe_user}@{safe_host}"
    if mode == "powershell_ssh":
        args, stdin_data = _powershell_run(script_text)
        cmd += [target, " ".join(["powershell", *args])]
    else:
        cmd += [target, "bash -s"]
        stdin_data = (script_text.replace("\r\n", "\n") + "\n").encode("utf-8")

    cp = _run_script(cmd, stdin_data, timeout)
    if cp.returncode == 255 and ssh_host_keys.refused(cp.stderr):
        raise ssh_host_keys.refusal(safe_host)
    return {
        "ok": cp.returncode == 0,
        "exitCode": cp.returncode,
        "stdout": _tail(cp.stdout, 12000),
        "stderr": _tail(_powershell_errors(cp.stderr), 6000),
        "durationMs": int((time.monotonic() - t0) * 1000),
        "mode": mode,
        "host": safe_host,
    }


# ── 3. Visual Automation & Recovery Flow Builder Engine ──────────────────────

DEFAULT_STARTER_FLOW: dict[str, Any] = {
    "id": "flow_ont_recovery",
    "name": "Fiber ONT Auto-Recovery",
    "enabled": False,  # an example: its plug and addresses are made up
    "nodes": [
        {"id": "n1", "type": "trigger_offline", "label": "Device Offline", "x": 30, "y": 120, "cfg": {"target": "192.168.0.1", "offlineMin": 2}},
        {"id": "n2", "type": "logic_maint", "label": "Maintenance Check", "x": 270, "y": 120, "cfg": {"target": "Fiber ONT"}},
        {"id": "n3", "type": "act_plug", "label": "Smart Plug Cycle", "x": 510, "y": 120, "cfg": {"plug": "Shelly ONT Power", "offSec": 10}},
        {"id": "n4", "type": "logic_ping", "label": "Wait & Ping Check", "x": 750, "y": 120, "cfg": {"host": "192.168.0.1", "port": 80, "delaySec": 5}},
        {"id": "n5", "type": "notify_alert", "label": "Recovered Alert", "x": 1010, "y": 40, "cfg": {"message": "Fiber ONT recovered automatically!"}},
        {"id": "n6", "type": "act_ansible", "label": "Ansible Failover", "x": 1010, "y": 210, "cfg": {"playbook": "ping-all.yml", "limit": ""}},
    ],
    "edges": [
        {"from": "n1", "to": "n2", "branch": "ok"},
        {"from": "n2", "to": "n3", "branch": "ok"},
        {"from": "n3", "to": "n4", "branch": "ok"},
        {"from": "n4", "to": "n5", "branch": "ok"},
        {"from": "n4", "to": "n6", "branch": "fail"},
    ],
}


FLOW_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "tpl_wan_ticket",
        "name": "WAN Outage → Plug Reboot → Verify → Ticket",
        "description": "Auto-cycle smart plug on WAN outage, re-verify reachability, and open a Zendesk/Jira ticket if still down.",
        "nodes": [
            {"id": "n1", "type": "trigger_offline", "label": "WAN Gateway Offline", "x": 30, "y": 120, "cfg": {"target": "192.168.0.1", "offlineMin": 2}},
            {"id": "n2", "type": "logic_maint", "label": "Maintenance Check", "x": 260, "y": 120, "cfg": {"target": "Gateway"}},
            {"id": "n3", "type": "act_plug", "label": "Smart Plug Cycle", "x": 490, "y": 120, "cfg": {"plug": "Modem Plug", "offSec": 15}},
            {"id": "n4", "type": "logic_ping", "label": "Verify Online", "x": 720, "y": 120, "cfg": {"host": "192.168.0.1", "port": 80}},
            {"id": "n5", "type": "notify_audio", "label": "Recovery Chime", "x": 960, "y": 40, "cfg": {"kind": "recovery", "message": "WAN Gateway recovered!"}},
            {"id": "n6", "type": "act_ticket", "label": "Open Helpdesk Ticket", "x": 960, "y": 210, "cfg": {"subject": "WAN Gateway Unreachable", "priority": "urgent", "description": "Auto-reboot failed to restore WAN connectivity."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
            {"from": "n4", "to": "n5", "branch": "ok"},
            {"from": "n4", "to": "n6", "branch": "fail"},
        ],
    },
    {
        "id": "tpl_spot_price",
        "name": "Spot-Price Spike → Time Gate → Shed Load",
        "description": "Trigger when electricity spot price exceeds threshold, check daytime window, and run SSH/Webhook power-saving action.",
        "nodes": [
            {"id": "n1", "type": "trigger_spot_price", "label": "Spot Price Spike", "x": 30, "y": 120, "cfg": {"centsKwh": 25}},
            {"id": "n2", "type": "logic_time_window", "label": "Daytime Window", "x": 270, "y": 120, "cfg": {"startHHMM": "07:00", "endHHMM": "22:00"}},
            {"id": "n3", "type": "act_http_webhook", "label": "HA Power-Save Hook", "x": 520, "y": 120, "cfg": {"url": "http://homeassistant.local:8123/api/webhook/noc_save", "method": "POST", "body": "{\"mode\":\"eco\"}"}},
            {"id": "n4", "type": "notify_alert", "label": "Spot Spike Alert", "x": 770, "y": 120, "cfg": {"message": "Electricity spot price spike — eco mode enabled."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_ups_postmortem",
        "name": "UPS Low Battery → Shutdown → Post-Mortem",
        "description": "Gracefully alert, run Proxmox/NAS shutdown script, and auto-generate an Incident Post-Mortem.",
        "nodes": [
            {"id": "n1", "type": "trigger_ups_battery", "label": "UPS Battery < 20%", "x": 30, "y": 120, "cfg": {"thresholdPct": 20}},
            {"id": "n2", "type": "notify_audio", "label": "Critical Voice Alert", "x": 270, "y": 120, "cfg": {"kind": "critical", "message": "UPS battery critical. Initiating graceful shutdown."}},
            {"id": "n3", "type": "act_bash_ssh", "label": "Shutdown Non-Critical", "x": 520, "y": 120, "cfg": {"host": "192.168.0.10", "user": "root", "port": 22, "script": "echo 'Graceful shutdown triggered'"}},
            {"id": "n4", "type": "act_postmortem", "label": "Generate Post-Mortem", "x": 770, "y": 120, "cfg": {"title": "UPS Battery Power Event", "durationMin": 20}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_presence_wol",
        "name": "Presence Arrived → Wake Workstation",
        "description": "When a tracked phone arrives on the LAN, wake a desktop workstation via WoL and notify.",
        "nodes": [
            {"id": "n1", "type": "trigger_presence", "label": "Member Arrived Home", "x": 30, "y": 120, "cfg": {"target": "Phone", "event": "arrived"}},
            {"id": "n2", "type": "logic_time_window", "label": "Active Hours", "x": 270, "y": 120, "cfg": {"startHHMM": "07:00", "endHHMM": "23:00"}},
            {"id": "n3", "type": "act_wol", "label": "Wake Workstation", "x": 520, "y": 120, "cfg": {"mac": "AA:BB:CC:DD:EE:FF"}},
            {"id": "n4", "type": "notify_alert", "label": "Welcome Alert", "x": 770, "y": 120, "cfg": {"message": "Workstation WoL packet sent on arrival."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_nightly_cmdb",
        "name": "Nightly Schedule → IT Glue & CMDB Sync",
        "description": "Scheduled nightly sync of topology, racks, and VLANs to IT Glue and NetBox/Snipe-IT.",
        "nodes": [
            {"id": "n1", "type": "trigger_cron", "label": "Nightly 03:00", "x": 30, "y": 120, "cfg": {"cron": "0 3 * * *"}},
            {"id": "n2", "type": "act_itglue_sync", "label": "Sync IT Glue Docs", "x": 280, "y": 60, "cfg": {}},
            {"id": "n3", "type": "act_cmdb_sync", "label": "Compare with NetBox/Snipe-IT", "x": 280, "y": 190, "cfg": {}},
            {"id": "n4", "type": "notify_alert", "label": "Sync Complete", "x": 560, "y": 120, "cfg": {"message": "Nightly MSP & CMDB documentation sync finished."}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n1", "to": "n3", "branch": "ok"},
            {"from": "n2", "to": "n4", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_itglue_zendesk",
        "name": "IT Glue Pull → Filter/Map → Push Zendesk/Jira Ticket",
        "description": "Cross-integration MSP pipeline: pull IT Glue assets/expiries, filter & map fields into {{item.*}}, and push a Zendesk/Jira ticket.",
        "nodes": [
            {"id": "n1", "type": "trigger_cron", "label": "Daily 08:00", "x": 30, "y": 120, "cfg": {"cron": "0 8 * * *"}},
            {"id": "n2", "type": "pull_itglue", "label": "Pull IT Glue Assets", "x": 260, "y": 120, "cfg": {"resource": "configurations", "filter": "expiring<14d"}},
            {"id": "n3", "type": "logic_map_fields", "label": "Filter & Map Fields", "x": 500, "y": 120, "cfg": {"condition": "count>0", "mapSubject": "IT Glue Alert: {{item.name}}", "mapBody": "IP {{item.ip}} requires review ({{prev.output}})"}},
            {"id": "n4", "type": "act_ticket", "label": "Push Zendesk / Jira Ticket", "x": 760, "y": 120, "cfg": {"subject": "{{item.subject}}", "priority": "high", "description": "{{item.body}}"}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
        ],
    },
    {
        "id": "tpl_honeypot_quarantine",
        "name": "Honeypot Alert → Circuit-Breaker → Approval → Quarantine",
        "description": "Guard against flapping, request Admin approval, then quarantine rogue host and open a P1 ticket.",
        "nodes": [
            {"id": "n1", "type": "trigger_webhook", "label": "Honeypot / ARP Alert", "x": 30, "y": 120, "cfg": {"target": "192.168.1.99"}},
            {"id": "n2", "type": "logic_circuit_breaker", "label": "Flap Guard (3/hr)", "x": 260, "y": 120, "cfg": {"maxPerHour": 3, "cooldownSec": 300}},
            {"id": "n3", "type": "logic_approval", "label": "Admin Approval Gate", "x": 500, "y": 120, "cfg": {"prompt": "Quarantine suspicious host {{node.ip}}?"}},
            {"id": "n4", "type": "act_quarantine", "label": "Quarantine Host", "x": 750, "y": 60, "cfg": {"target": "{{node.ip}}", "reason": "Honeypot tripwire"}},
            {"id": "n5", "type": "act_ticket", "label": "Open P1 Security Ticket", "x": 750, "y": 190, "cfg": {"subject": "Security: {{node.ip}} quarantined", "priority": "urgent", "description": "{{prev.output}}"}},
        ],
        "edges": [
            {"from": "n1", "to": "n2", "branch": "ok"},
            {"from": "n2", "to": "n3", "branch": "ok"},
            {"from": "n3", "to": "n4", "branch": "ok"},
            {"from": "n4", "to": "n5", "branch": "ok"},
        ],
    },
]


def list_flow_templates() -> list[dict[str, Any]]:
    return json.loads(json.dumps(FLOW_TEMPLATES))


def _flow_history_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v41_flow_history.json"


def list_flow_history(data_dir: Path) -> list[dict[str, Any]]:
    arr = read_json(_flow_history_path(data_dir), [])
    return arr if isinstance(arr, list) else []


_FLOW_FILE_LOCK = threading.Lock()  # history and approvals


def _record_flow_history(data_dir: Path, entry: dict[str, Any]) -> None:
    with _FLOW_FILE_LOCK:
        try:
            write_json(_flow_history_path(data_dir), [entry, *list_flow_history(data_dir)][:40])
        except OSError as exc:
            print(f"[flows] history not saved: {exc}", flush=True)


# Sounds of flows that ran by themselves, for open pages (GET /api/v49/audio/events)
_FLOW_SOUNDS: list[dict[str, Any]] = []


def recent_flow_sounds() -> list[dict[str, Any]]:
    return list(_FLOW_SOUNDS)


def list_flows(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v41Flows")
    if isinstance(arr, list):
        return list(arr)
    return [json.loads(json.dumps(DEFAULT_STARTER_FLOW))]


MAX_FLOWS, MAX_FLOW_NODES, MAX_FLOW_EDGES = 25, 60, 120


def save_flow(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    fid = str(body.get("id") or ("flow_" + secrets.token_hex(5))).strip()
    name = str(body.get("name") or "Untitled Flow").strip()[:80]
    nodes = body.get("nodes") if isinstance(body.get("nodes"), list) else []
    edges = body.get("edges") if isinstance(body.get("edges"), list) else []
    if body.get("limited"):  # what a visitor gets has no blocks: saving it would empty the flow
        raise KeyedError("errFlowLimited", "Sign in as an administrator to see and change flows.")
    if len(nodes) > MAX_FLOW_NODES or len(edges) > MAX_FLOW_EDGES:
        raise KeyedError("errFlowTooBig", f"A flow can have {MAX_FLOW_NODES} blocks and {MAX_FLOW_EDGES} connections. Split it with a sub-flow.",
                         {"nodes": MAX_FLOW_NODES, "edges": MAX_FLOW_EDGES})
    if not all(isinstance(n, dict) and n.get("id") for n in nodes) or not all(isinstance(e, dict) for e in edges):
        raise KeyedError("errFlowJson", "This is not a flow that Z9 can read.")
    flow = {
        "id": fid,
        "name": name,
        "enabled": bool(body.get("enabled", True)),
        "nodes": nodes,
        "edges": edges,
        "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    arr = [f for f in list_flows(saved) if str(f.get("id")) != fid]
    if len(arr) >= MAX_FLOWS:
        raise list_full(MAX_FLOWS)
    arr.insert(0, flow)
    saved["v41Flows"] = arr
    return flow


def delete_flow(saved: dict[str, Any], flow_id: str) -> list[dict[str, Any]]:
    arr = [f for f in list_flows(saved) if str(f.get("id")) != str(flow_id)]
    saved["v41Flows"] = arr
    if isinstance(saved.get("v43FlowWebhooks"), dict):
        saved["v43FlowWebhooks"].pop(str(flow_id), None)
    return list(arr)


def _eval_flow_condition(ctx: dict[str, Any], field: str, op: str, expected: Any) -> tuple[bool, str]:
    """Evaluate a single IF/AND/OR condition against flow ctx (stdout, exit_code, JSON keys, metrics)."""
    import re as _re
    aliases = {
        "stdout": "prev.output",
        "output": "prev.output",
        "stderr": "prev.stderr",
        "exit_code": "prev.exit_code",
        "exitCode": "prev.exit_code",
    }
    key = aliases.get(str(field or "").strip(), str(field or "").strip())
    actual = ctx.get(key)
    if actual is None and key and isinstance(ctx.get("prev.output"), str):
        raw_out = ctx["prev.output"].strip()
        if raw_out.startswith("{"):
            try:
                jobj = json.loads(raw_out)
                cur = jobj
                for part in key.split("."):
                    if isinstance(cur, dict) and part in cur:
                        cur = cur[part]
                    else:
                        cur = None
                        break
                actual = cur
            except Exception:
                pass
    act_str = "" if actual is None else str(actual)
    exp_str = "" if expected is None else str(expected)
    op_n = str(op or "==").strip().lower()

    def _to_num(v: str) -> float | None:
        try:
            return float(v.strip())
        except Exception:
            return None

    matched = False
    if op_n in ("==", "eq", "equals"):
        matched = act_str.strip().lower() == exp_str.strip().lower()
    elif op_n in ("!=", "ne", "not_equals"):
        matched = act_str.strip().lower() != exp_str.strip().lower()
    elif op_n == "contains":
        matched = exp_str.lower() in act_str.lower()
    elif op_n == "not_contains":
        matched = exp_str.lower() not in act_str.lower()
    elif op_n == "regex":
        try:
            matched = bool(_re.search(exp_str, act_str, _re.I))
        except Exception:
            matched = False
    elif op_n in (">", "<", ">=", "<="):
        an, en = _to_num(act_str), _to_num(exp_str)
        if an is not None and en is not None:
            matched = (an > en) if op_n == ">" else ((an < en) if op_n == "<" else ((an >= en) if op_n == ">=" else (an <= en)))
    return matched, f"{key} ({act_str[:48]!r}) {op_n} {exp_str[:48]!r} => {'TRUE' if matched else 'FALSE'}"


def _tcp_or_ping_check(host: str, port: int = 80, timeout: float = 1.5) -> bool:
    if not host:
        return False
    try:
        with socket.create_connection((host, max(1, min(65535, int(port or 80)))), timeout=timeout):
            return True
    except OSError:
        return False


# Settings of a block that must be numbers, and what they can be.
_BLOCK_NUMBERS = {"port": (1, 65535), "delaySec": (0, 600), "expectStatus": (100, 599), "maxPerHour": (1, 1000), "cooldownSec": (0, 604800),
                  "offSec": (2, 600), "durationMin": (0, 525600), "timeoutSec": (0, 86400)}


def _with_numbers(cfg: dict[str, Any], fill: Callable[[Any], str]) -> dict[str, Any]:
    """The block's settings with its numbers as numbers. NumberError when one is not."""
    nums = {k: int(number_between(k, fill(cfg[k]), *lim)) for k, lim in _BLOCK_NUMBERS.items() if str(cfg.get(k) or "").strip()}
    return {**cfg, **nums}


def _http_url(url: str) -> str:
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("The address must start with http:// or https://")
    return url


def execute_flow(
    saved: dict[str, Any],
    topology: dict[str, Any],
    data_dir: Path,
    flow_id: str,
    dry_run: bool = True,
    initial_ctx: dict[str, Any] | None = None,
    start_after: str = "",
    start_branch: str = "ok",
    start_at: tuple[str, ...] = (),
    record: bool = True,
    _call_stack: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Run a flow. initial_ctx carries what fired it (trigger device, webhook payload, ...); start_at names the triggers that
    fired, and without it every trigger starts. start_after resumes after a node on start_branch (an Approval Gate that an
    admin decided). record=False keeps the run out of the history."""
    MAX_SUBFLOW_DEPTH = 5
    call_stack = tuple(_call_stack) + (str(flow_id),)
    flows = list_flows(saved)
    flow = next((f for f in flows if str(f.get("id")) == str(flow_id)), None)
    if not flow:
        raise ValueError("Flow not found")

    node_map = {str(n.get("id")): n for n in (flow.get("nodes") or []) if n.get("id")}
    edges = flow.get("edges") or []
    incoming = {str(e.get("to")) for e in edges}
    roots = [nid for nid, n in node_map.items() if str(n.get("type", "")).startswith("trigger_")]
    if not roots:
        roots = [nid for nid in node_map if nid not in incoming]

    trace: list[dict[str, Any]] = []
    visited: set[str] = set()
    queue = [str(n) for n in start_at if str(n) in node_map] or list(roots)
    if start_after:
        if start_after not in node_map:
            raise ValueError("Resume point is no longer in this flow")
        visited.add(start_after)
        queue = [str(e.get("to")) for e in edges if str(e.get("from")) == start_after and str(e.get("branch") or "ok") in (start_branch, "any", "next")]
    t_start = time.monotonic()
    ctx: dict[str, str] = {
        "node.ip": "",
        "node.label": "",
        "prev.output": "",
        "item.name": "Device",
        "item.ip": "",
        "item.subject": "Z9 Control Center Integration Alert",
        "item.body": "",
        "spot.cents": "",
    }
    for k, v in (initial_ctx or {}).items():
        ctx[str(k)] = "" if v is None else str(v)

    def _rv(val: Any, quoted: Callable[[str], str] = str) -> str:
        s = str(val or "")
        for k, v in ctx.items():
            s = s.replace("{{" + k + "}}", quoted(str(v)))
        return s

    def _in_url(v: str) -> str:
        return urllib.parse.quote(v, safe=":")

    def _in_json(v: str) -> str:
        return json.dumps(v, ensure_ascii=False)[1:-1]

    paused = False
    while queue:  # every block runs once, so this ends
        nid = queue.pop(0)
        if nid in visited or nid not in node_map:
            continue
        visited.add(nid)
        node = node_map[nid]
        ntype = str(node.get("type") or "")
        cfg = node.get("cfg") if isinstance(node.get("cfg"), dict) else {}
        ts = time.strftime("%H:%M:%S")
        branch = "ok"
        detail = ""
        extra: dict[str, Any] = {}
        output: str | None = None  # what the next block reads as {{prev.output}}; without it, the detail
        bad_number = ""
        try:
            cfg = _with_numbers(cfg, _rv)
        except NumberError as exc:
            bad_number = str(exc)
        is_action = ntype.startswith(("act_", "rmm_")) and ntype != "rmm_branch"
        if is_action:
            ctx.pop("prev.exit_code", None)

        locked = block_lock(data_dir, topology, str(flow.get("name") or flow_id), ntype, cfg, ctx, _rv) if is_action and not dry_run else None
        if bad_number:
            branch = "fail"
            detail = bad_number
            extra = {"badSetting": True}
        elif locked:
            branch = "fail"
            detail = f"Skipped: {locked['error']}"
            extra = {"skipped": True}
        elif ntype.startswith("trigger_"):
            tgt = str(cfg.get("target") or "").strip()
            if tgt and not ctx.get("node.ip"):
                ctx["node.ip"] = tgt
            if tgt and not ctx.get("node.label"):
                ctx["node.label"] = tgt
            if ntype == "trigger_latency":
                detail = f"High latency trigger armed ({tgt or 'target'} > {cfg.get('ms') or 150}ms)"
            elif ntype == "trigger_ssl_expiry":
                detail = f"SSL / Cipher expiry trigger armed (< {cfg.get('daysLeft') or 14} days left)"
            elif ntype == "trigger_rmm_endpoint":
                svc = str(cfg.get("serviceName") or "").strip()
                detail = f"RMM Endpoint alert trigger armed ({cfg.get('condition') or 'service_down'}{': ' + svc if svc else ''} on {cfg.get('agentId') or 'any agent'})"
            elif ntype == "trigger_win_event":
                eid = str(cfg.get("eventId") or "").strip()
                logn = str(cfg.get("logName") or "System").strip()
                lvl = str(cfg.get("level") or "").strip()
                aid = str(cfg.get("agentId") or "").strip()
                contains = str(cfg.get("contains") or "").strip()
                if dry_run:
                    detail = f"Windows Event Viewer trigger armed ({logn} EventID={eid or '*'}{', ' + lvl if lvl else ''})"
                else:
                    try:
                        from lannoc_rmm_agent import query_agent_events
                        ev_res = query_agent_events(data_dir, agent_id=aid, log_name=logn, level=lvl, event_id=eid, q=contains, limit=5)
                        hits = ev_res.get("events") or []
                        if hits:
                            h0 = hits[0]
                            ctx["node.label"] = h0.get("hostname") or aid
                            output = f"[{h0.get('log')}] Event {h0.get('event_id')} ({h0.get('source')}): {h0.get('message')}"
                            detail = f"Matched {len(hits)} event(s): {h0.get('hostname')} EventID {h0.get('event_id')} ({h0.get('source')})"
                        else:
                            branch = "fail"
                            detail = f"No matching Windows events ({logn} EventID={eid or '*'})"
                    except Exception as exc:
                        branch = "fail"
                        detail = f"Event query error: {exc}"
            elif ntype == "trigger_snmp_trap" and not ctx.get("trap.oid"):
                detail = (f"SNMP trap trigger armed (OID {cfg.get('oidPrefix') or 'any'}, from {cfg.get('source') or 'any device'}, "
                          f"severity ≥ {cfg.get('minSeverity') or 'info'}); it starts when the trap receiver gets a matching trap")
            elif ctx.get("trigger.reason"):
                detail = f"Fired: {ctx['trigger.reason']}"
            else:
                detail = f"Started manually ({tgt or cfg.get('cron') or cfg.get('centsKwh') or cfg.get('thresholdPct') or 'event'})"
        elif ntype in ("pull_itglue", "pull_cmdb"):
            # These blocks never called IT Glue / NetBox / JSM: they used to report "Pulled N items" while copying the
            # first device of the map. Until a real pull exists, say so instead of passing made-up data on.
            what = "IT Glue" if ntype == "pull_itglue" else "CMDB / JSM"
            branch = "fail"
            detail = (f"{what} pull is not available yet: nothing was read. Use the {what} Sync block to push the inventory, "
                      "or an HTTP Webhook block to call its API.")
        elif ntype == "pull_rmm":
            # Z9 Control Center's own RMM agents: offline endpoints and stopped services (Syncro / Datto are not read here).
            try:
                from lannoc_rmm_agent import list_rmm_agents
                agents = list_rmm_agents(data_dir).get("agents") or []
                problems = []
                for ag in agents:
                    if not ag.get("online"):
                        problems.append(f"{ag.get('hostname')}: offline")
                    for sv in ((ag.get("telemetry") or {}).get("services") or []):
                        if isinstance(sv, dict) and str(sv.get("status") or "").lower() in ("stopped", "failed"):
                            problems.append(f"{ag.get('hostname')}: {sv.get('name')} {sv.get('status')}")
                output = "\n".join(problems[:20])
                if problems:
                    ctx["item.name"] = problems[0].split(":")[0]
                branch = "ok" if problems else "fail"
                extra["answer"] = True
                detail = f"{len(problems)} RMM alert(s) across {len(agents)} agent(s)" + (f": {problems[0]}" if problems else "")
            except Exception as exc:
                branch = "fail"
                detail = f"RMM read error: {exc}"
        elif ntype == "pull_tickets":
            try:
                from lannoc_helpdesk import list_psa_tickets
                from lannoc_tickets import list_tickets
                open_tks = [x for x in list_tickets(data_dir)["tickets"] if x.get("status") not in ("resolved", "closed")]
                titles = {str(x.get("title") or "") for x in open_tks}  # one ticket can be in Z9 and in the helpdesk
                open_tks += [x for x in list_psa_tickets(data_dir) if x.get("status") == "open" and str(x.get("subject") or "") not in titles]
                output = "\n".join(f"{x.get('id')}: {x.get('title') or x.get('subject') or ''}" for x in open_tks[:50])
                detail = f"{len(open_tks)} open ticket(s)" + (f": {output.splitlines()[0]}" if open_tks else "")
            except Exception as exc:
                branch = "fail"
                detail = f"Ticket pull error: {exc}"
        elif ntype == "logic_map_fields":
            ctx["item.subject"] = _rv(cfg.get("mapSubject") or "Integration Alert: {{item.name}}")
            ctx["item.body"] = _rv(cfg.get("mapBody") or "Host {{item.name}} ({{item.ip}}) — {{prev.output}}")
            detail = f"Mapped fields → subject='{ctx['item.subject'][:60]}'"
        elif ntype == "logic_circuit_breaker":
            mx = max(1, int(cfg.get("maxPerHour") or 3))
            cd = max(10, int(cfg.get("cooldownSec") or 300))
            if dry_run:
                detail = f"Circuit-breaker OK (limit {mx}/hr, cooldown {cd}s) [dry-run]"
            else:
                try:
                    from lannoc_automation import check_circuit_breaker, record_circuit_run
                    guard = f"{flow_id}:{nid}"  # its own count: the scheduler counts the runs of the flow
                    ok_cb, msg_cb = check_circuit_breaker(guard, max_per_hour=mx, cooldown_sec=cd)
                    branch = "ok" if ok_cb else "fail"
                    detail = msg_cb
                    if ok_cb:
                        record_circuit_run(guard)
                except Exception as exc:
                    branch = "fail"
                    detail = str(exc)
        elif ntype == "logic_approval":
            pr = _rv(cfg.get("prompt") or "Approve automated recovery action?")
            if dry_run:
                detail = f"Approval Gate simulated OK: '{pr}'"
            else:
                try:
                    from lannoc_automation import create_approval_request
                    apr = create_approval_request(data_dir, flow_id, str(flow.get("name") or flow_id), nid, pr, ctx=ctx)
                    branch = "paused"  # nothing after it runs before an admin decides
                    paused = True
                    detail = f"Paused: waiting for an admin to approve ({apr.get('id')}): {pr}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Approval error: {exc}"
        elif ntype == "act_quarantine":
            tgt = _rv(cfg.get("target") or ctx.get("node.ip") or "")
            rsn = _rv(cfg.get("reason") or "Automated Flow quarantine")
            if dry_run:
                detail = f"Dry-run quarantine host '{tgt or 'target'}' ({rsn})"
            else:
                try:
                    from lannoc_automation import quarantine_host
                    quarantine_host(saved, data_dir, target=tgt, reason=rsn)
                    branch = "fail"  # so that a flow never goes on as if the device were cut off
                    detail = f"{tgt} added to the quarantine list ({rsn}), but not blocked: Z9 can't block a device on the router or switch yet"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Quarantine error: {exc}"
        elif ntype == "act_jsm_assets_sync":
            if dry_run:
                detail = "Dry-run comparison with Atlassian JSM Assets"
            else:
                try:
                    from lannoc_jsm_assets import compare_jsm_assets
                    detail = compare_jsm_assets(saved, topology)["summary"]
                except Exception as exc:
                    branch = "fail"
                    detail = f"JSM Assets error: {exc}"
        elif ntype == "act_ai_analyze":
            mode = str(cfg.get("mode") or "triage")
            instr = _rv(cfg.get("instruction") or "Classify severity and summarize")
            inp = _rv(cfg.get("input") or ctx.get("prev.output") or ctx.get("item.body") or "")
            if not get_v51_ai_options(saved)["enableFlowTriage"]:
                branch = "fail"
                detail = "The AI step is turned off in Settings (Local AI & Copilot)"
            elif dry_run:
                ctx["ai.summary"] = f"[Dry-Run AI {mode}] {inp[:120]}"
                ctx["ai.severity"] = "warn"
                detail = f"Dry-run Local AI ({mode}): {instr[:80]}"
            else:
                try:
                    from lannoc_automation import ai_triage_for_flow
                    r = ai_triage_for_flow(saved, inp, mode=mode, instruction=instr)
                    branch = str(r.get("branch") or "ok")
                    ctx["ai.summary"] = str(r.get("summary") or "")
                    ctx["ai.severity"] = str(r.get("severity") or "warn")
                    if r.get("ok"):
                        extra["answer"] = True  # "ignore" takes the red connection, but the step did its work
                        detail = f"AI ({r.get('source')}, {ctx['ai.severity']}): {ctx['ai.summary'][:160]}"
                    else:
                        detail = f"Nothing was analysed. {r.get('reason') or ''}".strip()
                except Exception as exc:
                    branch = "fail"
                    detail = f"AI error: {exc}"
        elif ntype == "act_plugin_block":
            pid = str(cfg.get("pluginId") or "").strip()
            bid = str(cfg.get("blockId") or "").strip()
            inp = _rv(cfg.get("input") or ctx.get("prev.output") or "")
            if not pid:
                branch = "fail"
                detail = "Plugin ID is required"
            elif dry_run:
                ctx["plugin.output"] = f"[Dry-Run Plugin {pid}/{bid or 'default'}]"
                detail = f"Dry-run Plugin Block: {pid} ({bid or 'poll'})"
            else:
                try:
                    from lannoc_plugins import run_plugin_action
                    r = run_plugin_action(data_dir, pid, action="flow_block" if bid else "poll", params={"blockId": bid, "input": inp}, topology=topology)
                    branch = "ok" if r.get("ok") else "fail"
                    out_txt = json.dumps(r.get("result"), ensure_ascii=False) if r.get("ok") else str(r.get("error") or "Plugin failed")
                    ctx["plugin.output"] = out_txt[:400]
                    detail = f"Plugin {pid}: {out_txt[:180]}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Plugin error: {exc}"
        elif ntype == "act_subflow":
            sub_id = str(cfg.get("flowId") or "").strip()
            if not sub_id:
                branch = "fail"
                detail = "Sub-flow ID is required"
            elif sub_id in call_stack:
                branch = "fail"
                detail = f"Sub-flow cycle blocked ('{sub_id}' is already in call chain)"
            elif len(call_stack) > MAX_SUBFLOW_DEPTH:
                branch = "fail"
                detail = f"Max sub-flow depth ({MAX_SUBFLOW_DEPTH}) reached"
            elif dry_run:
                detail = f"Dry-run Sub-Flow '{sub_id}' (depth {len(call_stack)}/{MAX_SUBFLOW_DEPTH})"
            else:
                try:
                    sr = execute_flow(
                        saved,
                        topology,
                        data_dir,
                        sub_id,
                        dry_run=dry_run,
                        initial_ctx=ctx,
                        _call_stack=call_stack,
                    )
                    sub_trace = sr.get("trace") or []
                    if sr.get("paused"):
                        branch = "fail"
                        detail = f"Sub-Flow '{sub_id}' waits for an approval. Approving finishes the sub-flow, not this flow."
                    elif sr.get("failed"):
                        branch = "fail"
                        detail = f"Sub-Flow '{sub_id}' failed: {sr['failed']}"
                    else:
                        detail = f"Sub-Flow '{sub_id}' completed ({len(sub_trace)} steps, depth {len(call_stack)}/{MAX_SUBFLOW_DEPTH})"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Sub-Flow error: {exc}"
        elif ntype == "logic_if":
            fld = str(cfg.get("field") or "prev.output")
            op = str(cfg.get("op") or "contains")
            val = cfg.get("value", "")
            neg = bool(cfg.get("negate", False))
            ok_c, desc_c = _eval_flow_condition(ctx, fld, op, val)
            if neg:
                ok_c = not ok_c
            branch = "ok" if ok_c else "fail"
            detail = f"IF {'NOT ' if neg else ''}{desc_c} → {'IF (ok)' if ok_c else 'ELSE (fail)'}"
        elif ntype == "logic_and_or":
            mode = str(cfg.get("mode") or "AND").strip().upper()
            if mode not in ("AND", "OR"):
                mode = "AND"
            neg = bool(cfg.get("negate", False))
            rules = cfg.get("rules") if isinstance(cfg.get("rules"), list) else []
            if not rules:
                branch = "ok" if not neg else "fail"
                detail = f"{mode} gate (no rules configured)"
            else:
                evals = [_eval_flow_condition(ctx, r.get("field", "prev.output"), r.get("op", "=="), r.get("value", "")) for r in rules[:6] if isinstance(r, dict)]
                res_b = all(x[0] for x in evals) if mode == "AND" else any(x[0] for x in evals)
                if neg:
                    res_b = not res_b
                branch = "ok" if res_b else "fail"
                summary = f" {mode} ".join(x[1] for x in evals)
                detail = f"{'NOT ' if neg else ''}({summary}) → {'TRUE (ok)' if res_b else 'FALSE (fail)'}"
        elif ntype == "logic_maint":
            # Running windows from the one maintenance store that cover the target (name, room, IP, ID, CIDR or all).
            import lannoc_maintenance as _mw
            tgt = _rv(cfg.get("target")).strip()
            n_ip, n_label = str(ctx.get("node.ip") or ""), str(ctx.get("node.label") or "")
            hit = _mw.active_window_for_device(Path(data_dir), ip=tgt or n_ip, node_id=tgt, label=tgt or n_label, room=tgt)
            shown = tgt or n_ip or n_label
            branch = "fail" if hit else "ok"
            detail = (f"Skipped: maintenance window '{hit.get('name') or hit.get('scope_id') or 'all'}' is running" if hit
                      else f"No maintenance window running{' for ' + shown if shown else ''}")
        elif ntype == "logic_time_window":
            now_hm = time.strftime("%H:%M")
            s_hm = str(cfg.get("startHHMM") or "07:00")[:5]
            e_hm = str(cfg.get("endHHMM") or "22:00")[:5]
            inside = (s_hm <= now_hm <= e_hm) if s_hm <= e_hm else (now_hm >= s_hm or now_hm <= e_hm)
            branch = "ok" if inside else "fail"
            detail = f"Current {now_hm} is {'inside' if inside else 'outside'} window {s_hm}–{e_hm}"
        elif ntype == "logic_delay":
            sec = max(1, int(cfg.get("delaySec") or 5))
            if not dry_run:
                time.sleep(sec)
            detail = f"Waited {sec}s" + (" (simulated)" if dry_run else "")
        elif ntype == "logic_ping":
            host = _rv(cfg.get("host") or cfg.get("target") or ctx.get("node.ip")).strip()
            port = int(cfg.get("port") or 0)
            wait = int(cfg.get("delaySec") or 0)
            shown = f"{host}:{port}" if port else host
            if dry_run:
                detail = f"Dry-run check of {shown}" + (f" after {wait}s" if wait else "")
            elif not re.fullmatch(r"[A-Za-z0-9:][A-Za-z0-9._:%-]*", host):
                branch = "fail"
                detail = "Ping check has no valid host"
            else:
                time.sleep(wait)
                if port:
                    up = _tcp_or_ping_check(host, port)
                else:
                    from lannoc_ping_matrix import probe
                    up = probe(host) is not None
                branch = "ok" if up else "fail"
                detail = f"{shown} {'answers' if up else 'does not answer'}"
        elif ntype == "logic_http_check":
            url = _rv(cfg.get("url"), _in_url).strip()
            exp = int(cfg.get("expectStatus") or 200)
            if dry_run:
                detail = f"Dry-run HTTP check {url_without_secrets(url) or '(no URL)'} (expect {exp})"
            else:
                try:
                    try:
                        with urllib.request.urlopen(urllib.request.Request(_http_url(url), method="GET"), timeout=6) as resp:
                            status, output = resp.status, resp.read(65536).decode("utf-8", errors="replace")[:8000]
                    except urllib.error.HTTPError as exc:  # 404 and the like can be what is expected
                        status = exc.code
                    branch = "ok" if status == exp else "fail"
                    detail = f"HTTP {status} (expected {exp})"
                except Exception as exc:
                    branch = "fail"
                    detail = f"HTTP check failed: {exc}"
        elif ntype == "act_http_webhook":
            url = _rv(cfg.get("url"), _in_url).strip()
            shown = url_without_secrets(url)  # the address of a webhook often holds its key
            method = str(cfg.get("method") or "POST").upper()
            body_txt = _rv(cfg.get("body") or "{}", _in_json)
            if dry_run:
                detail = f"Dry-run HTTP {method} → {shown or '(no URL)'}"
            else:
                try:
                    data = body_txt.encode("utf-8") if method in ("POST", "PUT", "PATCH") else None
                    req = urllib.request.Request(_http_url(url), data=data, method=method, headers={"Content-Type": "application/json"} if data is not None else {})
                    with urllib.request.urlopen(req, timeout=8) as resp:
                        output = resp.read(65536).decode("utf-8", errors="replace")[:8000]
                        detail = f"HTTP {method} {shown} → {resp.status}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Webhook error: {exc}"
        elif ntype in ("act_ticket", "rmm_open_ticket"):
            subj = _rv(cfg.get("subject") or node.get("label") or "Z9 Control Center Flow Incident")
            desc = _rv(cfg.get("description") or ctx.get("prev.output") or "")
            prio = str(cfg.get("priority") or "high")
            node_ip = _rv(cfg.get("target") or ctx.get("node.ip") or "")
            if dry_run:
                detail = f"Dry-run create helpdesk ticket: '{subj}' ({prio})"
            else:
                notes, problems = [], []
                try:
                    from lannoc_tickets import create_ticket as _create_lite_ticket
                    lr = _create_lite_ticket(data_dir, {
                        "subject": subj,
                        "description": desc,
                        "priority": prio,
                        "node_ip": node_ip,
                        "source": "flow",
                    })
                    if lr.get("ok") and lr.get("ticket"):
                        notes.append(f"Internal #{lr['ticket'].get('id')}")
                    else:
                        problems.append(str(lr.get("error") or "not created"))
                except Exception as exc:
                    problems.append(str(exc))
                try:
                    from lannoc_helpdesk import create_psa_ticket as create_ticket
                    r = create_ticket(saved, data_dir, subj, desc, node_ip=node_ip, priority=prio, source="flow")
                    tk = r.get("ticket") or {}
                    notes.append(f"PSA {tk.get('id')} ({tk.get('note') or 'created'})")
                except Exception as exc:
                    problems.append(str(exc))
                branch = "ok" if notes else "fail"
                detail = ("Ticket created: " + " · ".join(notes) if notes else "No ticket was created") + (f" ({'; '.join(problems)})" if problems else "")
        elif ntype == "act_email":
            to_addr = _rv(cfg.get("to") or "").strip()
            subj = _rv(cfg.get("subject") or node.get("label") or "Z9 Control Center Flow Alert")
            body = _rv(cfg.get("body") or cfg.get("message") or ctx.get("prev.output") or "")
            rep_cfg = dict((saved.get("reports") or {})) if isinstance(saved, dict) else {}
            provider = str(rep_cfg.get("provider") or "smtp").strip().lower()
            if not to_addr:
                to_addr = str(rep_cfg.get("to") or "").strip()
            if dry_run:
                prov_label = provider or "unconfigured"
                detail = f"Dry-run email via {prov_label} to '{to_addr or '(default recipient)'}': '{subj}'"
            else:
                # Never send direct MX mail from Z9 Control Center: require configured Google Workspace, M365, or external SMTP relay
                from report_mailer import mail_ready
                has_relay = mail_ready(rep_cfg)
                if not has_relay:
                    branch = "fail"
                    detail = "Email relay not configured: configure Google Workspace (Gmail), Microsoft 365, or External SMTP in Settings → Scheduled Reports (direct sending is disabled)."
                else:
                    try:
                        from report_mailer import send_report_email
                        mail_cfg = dict(rep_cfg)
                        if to_addr:
                            mail_cfg["to"] = to_addr
                        res = send_report_email(mail_cfg, subj, body or subj, [])
                        if res.get("ok"):
                            detail = f"Email sent via {res.get('provider')} to {', '.join(res.get('recipients') or [])}"
                        else:
                            branch = "fail"
                            detail = f"Email failed: {res.get('error') or 'unknown error'}"
                    except Exception as exc:
                        branch = "fail"
                        detail = f"Email error: {exc}"
        elif ntype == "act_postmortem":
            title = _rv(cfg.get("title") or "Automated Incident Post-Mortem")
            if dry_run:
                detail = f"Dry-run generate Post-Mortem: '{title}'"
            else:
                try:
                    from lannoc_postmortems import generate_postmortem
                    r = generate_postmortem(saved, topology, data_dir, {"title": title, "nodeId": _rv(cfg.get("target")), "durationMin": int(cfg.get("durationMin") or 15)})
                    detail = f"Generated Post-Mortem {(r.get('postmortem') or {}).get('id')}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Post-Mortem error: {exc}"
        elif ntype == "act_itglue_sync":
            if dry_run:
                detail = "Dry-run IT Glue MSP Documentation Sync"
            else:
                try:
                    from lannoc_itglue import sync_itglue
                    r = sync_itglue(saved, topology, data_dir, dry_run=False)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"IT Glue synced {r.get('syncedCount')}/{r.get('deviceCount')} devices"
                except Exception as exc:
                    branch = "fail"
                    detail = f"IT Glue sync error: {exc}"
        elif ntype == "act_cmdb_sync":
            if dry_run:
                detail = "Dry-run NetBox / Snipe-IT comparison"
            else:
                try:
                    from lannoc_cmdb import compare_cmdb
                    r = compare_cmdb(saved, topology)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = str(r.get("summary") or "")
                except Exception as exc:
                    branch = "fail"
                    detail = f"CMDB error: {exc}"
        elif ntype == "notify_audio":
            kind = str(cfg.get("kind") or "alert")
            msg = _rv(cfg.get("message") or node.get("label") or "Z9 Control Center Alert")
            extra["audioEvent"] = {"kind": kind, "message": msg}
            if ctx.get("trigger.reason") and not dry_run:  # nobody clicked Run, so open pages must ask for it
                _FLOW_SOUNDS.insert(0, {"ts": now_iso(), "nodeId": nid, "label": msg, "kind": "flow", "detail": kind})
                del _FLOW_SOUNDS[20:]
            detail = f"Audio {kind}: {msg}" + (" [dry-run]" if dry_run else "")
        elif ntype == "act_bash_ssh" or ntype == "act_powershell":
            mode = "bash_ssh" if ntype == "act_bash_ssh" else str(cfg.get("psMode") or "powershell_ssh")
            host = _rv(cfg.get("host")).strip()
            max_rt = parse_max_runtime_sec(cfg)
            if dry_run:
                detail = f"Dry-run {mode} on {host or '?'} ({len(str(cfg.get('script') or ''))} chars, max {max_rt}s)"
            else:
                try:
                    res = run_remote_script(
                        data_dir,
                        host=host,
                        script=str(cfg.get("script") or ""),
                        mode=mode,
                        user=str(cfg.get("user") or "root"),
                        port=int(cfg.get("port") or 22),
                        key_id=str(cfg.get("keyId") or ""),
                        timeout=max_rt,
                    )
                    branch = "ok" if res.get("ok") else "fail"
                    if res.get("exitCode") is not None:
                        ctx["prev.exit_code"] = str(res["exitCode"])
                    output = str(res.get("stdout") or res.get("stderr") or "").strip()[-8000:]
                    ctx["prev.stderr"] = str(res.get("stderr") or "").strip()[-2000:]
                    out_snip = (res.get("stdout") or res.get("stderr") or "").strip().splitlines()
                    detail = f"Exit {res.get('exitCode')} ({res.get('durationMs')}ms): {(out_snip[0] if out_snip else 'done')[:120]}"
                except KeyedError as exc:
                    branch = "fail"
                    detail = f"Timed out after {max_rt}s: {exc}" if exc.key == "errScriptTimeout" else f"Script error: {exc}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Script error: {exc}"
        elif ntype == "act_ansible":
            pb = str(cfg.get("playbook") or "").strip()
            max_rt = parse_max_runtime_sec(cfg)
            if dry_run:
                detail = f"Dry-run Ansible playbook '{pb or '?'}' (max {max_rt}s)"
            elif not pb:
                branch = "fail"
                detail = "Ansible block has no playbook"
            else:
                try:
                    from lannoc_ansible import run_playbook_async, wait_for_job
                    r = run_playbook_async(data_dir, topology, pb, limit_target=_rv(cfg.get("limit")), timeout=max_rt)
                    if r.get("ok"):
                        job = wait_for_job(str(r["job"]["id"]))
                        out = str(job.get("output") or "").strip()
                        ctx["prev.output"] = out[-2000:]
                        branch = "ok" if job["status"] == "success" else "fail"
                        detail = f"Playbook {pb}: exit {job.get('exitCode')}" + (f": {out.splitlines()[-1][:160]}" if branch == "fail" and out else "")
                    else:
                        branch, detail = "fail", str(r.get("error") or "Failed")
                except Exception as exc:
                    branch = "fail"
                    detail = f"Ansible error: {exc}"
        elif ntype == "logic_rmm_wait":
            aid = str(cfg.get("agentId") or "").strip()
            svc = str(cfg.get("serviceName") or "").strip()
            tsec = int(cfg.get("timeoutSec") or 60)
            if dry_run:
                detail = f"Dry-run wait up to {tsec}s for '{svc or 'service'}' on {aid or 'agent'} to recover"
            else:
                try:
                    from lannoc_rmm_agent import list_rmm_agents
                    agents = list_rmm_agents(data_dir).get("agents") or []
                    ag = next((a for a in agents if a.get("agent_id") == aid or a.get("hostname") == aid), None)
                    if not ag:
                        branch = "fail"
                        detail = f"RMM agent '{aid}' not found"
                    else:
                        bad_svcs = [s for s in (ag.get("telemetry", {}).get("services") or []) if str(s.get("name") or "").lower() == svc.lower() and str(s.get("status") or "").lower() != "running"]
                        if bad_svcs:
                            branch = "fail"
                            detail = f"Service '{svc}' still unhealthy on {ag.get('hostname')}"
                        else:
                            branch = "ok"
                            detail = f"Service '{svc or 'endpoint'}' healthy on {ag.get('hostname')}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"RMM check error: {exc}"
        elif ntype.startswith("rmm_"):
            import lannoc_flow_endpoint_blocks as _ep_blocks
            try:
                branch, detail = _ep_blocks.run(data_dir, ntype, cfg, ctx, dry_run)
            except Exception as exc:
                branch = "fail"
                detail = f"Endpoint block error: {exc}"
        elif ntype == "act_rmm_script":
            aid = str(cfg.get("agentId") or "").strip()
            shell = str(cfg.get("shell") or "bash").strip()
            script = str(cfg.get("script") or "").strip()
            if dry_run:
                detail = f"Dry-run signed RMM {shell} script on {aid or 'agent'} ({len(script)} chars)"
            else:
                try:
                    from lannoc_rmm_agent import dispatch_signed_command
                    r = dispatch_signed_command(data_dir, aid, script, shell=shell, script_name="Flow Remediation", actor="flow")
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Queued signed command {r.get('command', {}).get('cmd_id')}" if r.get("ok") else str(r.get("error") or "Failed")
                except Exception as exc:
                    branch = "fail"
                    detail = f"RMM script error: {exc}"
        elif ntype == "act_semaphore":
            tid = str(cfg.get("templateId") or "").strip()
            if dry_run:
                detail = f"Dry-run Semaphore/AWX Template #{tid or '?'}"
            else:
                try:
                    from lannoc_ansible import trigger_bridge_template
                    r = trigger_bridge_template(saved, tid)
                    detail = f"Triggered {r.get('provider')} template #{tid}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Semaphore error: {exc}"
        elif ntype == "act_wol":
            mac = _rv(cfg.get("mac")).strip()
            if dry_run:
                detail = f"Dry-run WoL Magic Packet → {mac or 'AA:BB:CC:DD:EE:FF'}"
            else:
                try:
                    send_wol_magic_packet(mac)
                    detail = f"Sent WoL Magic Packet to {mac}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"WoL error: {exc}"
        elif ntype == "act_plug":
            # These three used to report success in a live run without doing anything.
            tgt = _rv(cfg.get("target") or cfg.get("plug") or "").strip()
            off = int(cfg.get("offSec") or 10)
            kind = str(cfg.get("kind") or "shelly")
            ha_max_off = parse_max_runtime_sec(cfg, default=30, min_sec=3, max_sec=600)
            if kind == "ha" and off > ha_max_off:
                branch = "fail"
                detail = f"A plug in Home Assistant can be off for {ha_max_off} seconds at most: Z9 has to switch it on again itself. Raise Max runtime (up to 600), or use a Shelly plug, which does that alone."
            elif dry_run:
                detail = f"Dry-run power-cycle smart plug '{tgt or 'plug'}' ({off}s off)"
            else:
                try:
                    from lannoc_smart_plugs import power_cycle_plug
                    r = power_cycle_plug(saved, {"kind": kind, "target": tgt, "delaySec": off}, max_off=ha_max_off if kind == "ha" else 600)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Power-cycled {tgt} ({off}s)" if r.get("ok") else f"Smart plug failed: {r.get('error') or 'unknown error'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Smart plug error: {exc}"
        elif ntype == "act_docker":
            cont = _rv(cfg.get("container") or "").strip()
            act = str(cfg.get("action") or "restart").strip().lower()
            if dry_run:
                detail = f"Dry-run Docker {act} '{cont or 'container'}'"
            elif not cont:
                branch = "fail"
                detail = "Docker block has no container name or ID"
            else:
                try:
                    from lannoc_docker_actions import run_docker_quick_action
                    r = run_docker_quick_action(cont, act, host=_rv(cfg.get("host") or ""), port=int(cfg.get("port") or 2375))
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Docker {act} {cont}: {'done' if r.get('ok') else r.get('error') or 'failed'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Docker error: {exc}"
        elif ntype == "act_proxmox":
            vmid = _rv(cfg.get("vmid") or "").strip()
            act = str(cfg.get("action") or "reboot").strip().lower()
            if dry_run:
                detail = f"Dry-run Proxmox {act} VM/CT {vmid or '?'}"
            elif not vmid or not str(cfg.get("node") or "").strip():
                branch = "fail"
                detail = "Proxmox block needs the node name and VM/CT ID"
            else:
                try:
                    from lannoc_proxmox import run_proxmox_quick_action
                    r = run_proxmox_quick_action(saved, str(cfg.get("node")), str(cfg.get("vmtype") or "qemu"), vmid, act)
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Proxmox {act} {vmid}: {'done' if r.get('ok') else r.get('error') or 'failed'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Proxmox error: {exc}"
        elif ntype == "notify_alert":
            msg = _rv(cfg.get("message") or node.get("label") or "Z9 Control Center flow alert")
            title = _rv(cfg.get("title") or str(flow.get("name") or "Z9 Control Center Flow"))
            if dry_run:
                detail = f"Dry-run routed alert: '{msg[:80]}'"
            else:
                try:
                    from lannoc_alert_routing import send_routed_alert
                    r = send_routed_alert(saved, title, msg, severity=str(cfg.get("severity") or "warning"))
                    branch = "ok" if r.get("ok") else "fail"
                    detail = f"Alert sent: {msg[:80]}" if r.get("ok") else f"Alert not sent: {r.get('error') or r.get('reason') or 'alert routing not configured'}"
                except Exception as exc:
                    branch = "fail"
                    detail = f"Alert error: {exc}"
        else:
            branch = "fail"
            detail = f"Unknown block type '{ntype}': nothing was done"

        ctx["prev.output"] = detail if output is None else output
        if is_action:  # what "exit_code" in a condition reads: the step's own code, else 0 for success and 1 for failure
            ctx.setdefault("prev.exit_code", "0" if branch == "ok" else "1")
        step_rec = {
            "ts": ts,
            "nodeId": nid,
            "label": str(node.get("label") or ntype),
            "type": ntype,
            "branch": branch,
            "detail": detail,
        }
        if extra:
            step_rec.update(extra)
        trace.append(step_rec)

        for e in edges:
            if str(e.get("from")) == nid:
                eb = str(e.get("branch") or "ok")
                if branch != "paused" and eb in (branch, "any", "next"):
                    queue.append(str(e.get("to")))

    dur_ms = int((time.monotonic() - t_start) * 1000)
    # A condition or a check that says no is an answer, not a failure
    fails = [x for x in trace if x["branch"] == "fail" and (x.get("badSetting") or not (x["type"].startswith("logic_") or x["type"] == "rmm_branch" or x.get("answer")))]
    # For whoever started the flow: a failure with a red connection was planned for, and the flow went on along it.
    planned = {str(e.get("from")) for e in edges if str(e.get("branch") or "ok") in ("fail", "any", "next")}
    said = [f"{x['label']}: {x['detail']}"[:240] for x in fails if x["nodeId"] not in planned]
    if record:
        _record_flow_history(data_dir, {
            "ts": now_iso(),
            "flowId": flow_id,
            "flowName": str(flow.get("name") or flow_id),
            "dryRun": dry_run,
            "steps": len(trace),
            "status": "paused" if paused else ("warn" if fails else "ok"),
            "failed": f"{fails[0]['label']}: {fails[0]['detail']}"[:240] if fails else "",
            "durationMs": dur_ms,
        })

    return {"ok": True, "flowId": flow_id, "dryRun": dry_run, "durationMs": dur_ms, "paused": paused, "failed": said[0] if said else "", "trace": trace}


# ── 4. Wake-on-LAN (WoL) & Dependency Boot Orchestrator ──────────────────────

def send_wol_magic_packet(mac: str, broadcast: str = "255.255.255.255", port: int = 9) -> dict[str, Any]:
    clean = re.sub(r"[^0-9a-fA-F]", "", str(mac or ""))
    if len(clean) != 12:
        raise ValueError("Valid MAC address (12 hex digits) is required")
    mac_bytes = bytes.fromhex(clean)
    packet = b"\xff" * 6 + mac_bytes * 16
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        sock.sendto(packet, (broadcast or "255.255.255.255", int(port or 9)))
    finally:
        sock.close()
    fmt = ":".join(clean[i:i + 2].upper() for i in range(0, 12, 2))
    return {"ok": True, "mac": fmt, "broadcast": broadcast, "port": int(port or 9)}


def list_boot_sequences(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v41BootSeq")
    return list(arr) if isinstance(arr, list) else []


def save_boot_sequence(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:64]
    steps = body.get("steps") if isinstance(body.get("steps"), list) else []
    if not name or not steps:
        raise ValueError("Sequence name and at least one step are required")
    if len(steps) > 15:
        raise list_full(15)
    for st in steps:
        mac = str(st.get("mac") or "").strip() if isinstance(st, dict) else ""
        if not isinstance(st, dict) or not (mac or str(st.get("waitIp") or "").strip()) or (mac and len(re.sub(r"[^0-9a-fA-F]", "", mac)) != 12):
            raise ValueError("Valid MAC address (12 hex digits) is required")
        for k, lim in (("waitPort", (1, 65535)), ("waitSec", (10, 300))):
            if st.get(k):
                number_between(k, st[k], *lim)
    seq = {
        "id": str(body.get("id") or ("boot_" + secrets.token_hex(5))),
        "name": name,
        "steps": steps,
    }
    arr = [s for s in list_boot_sequences(saved) if str(s.get("id")) != seq["id"]]
    if len(arr) >= 20:
        raise list_full(20)
    arr.insert(0, seq)
    saved["v41BootSeq"] = arr
    return seq


def delete_boot_sequence(saved: dict[str, Any], seq_id: str) -> list[dict[str, Any]]:
    arr = [s for s in list_boot_sequences(saved) if str(s.get("id")) != str(seq_id)]
    saved["v41BootSeq"] = arr
    return arr


def run_boot_sequence(saved: dict[str, Any], seq_id: str) -> dict[str, Any]:
    seq = next((s for s in list_boot_sequences(saved) if str(s.get("id")) == str(seq_id)), None)
    if not seq:
        raise ValueError("Boot sequence not found")
    log = []
    for st in seq.get("steps") or []:
        lbl = str(st.get("label") or st.get("mac") or "Host")
        mac = str(st.get("mac") or "").strip()
        wait_ip = str(st.get("waitIp") or "").strip()
        wait_port = int(st.get("waitPort") or 22)
        if mac:
            send_wol_magic_packet(mac)
            log.append({"label": lbl, "action": "wol", "status": "sent", "detail": f"WoL → {mac}"})
        if wait_ip:
            # Wait until the host answers before the next step (it used to check once, 1.5 s after the packet).
            # Port 22 is the UI default; Windows hosts usually answer on 3389/445 instead.
            ports = [wait_port] + [p for p in (3389, 445, 443, 80) if p != wait_port]
            limit = max(10, min(300, int(st.get("waitSec") or 120)))
            t0 = time.monotonic()
            up_port = 0
            while time.monotonic() - t0 < limit and not up_port:
                up_port = next((p for p in ports if _tcp_or_ping_check(wait_ip, p, timeout=1.0)), 0)
                if not up_port:
                    time.sleep(3)
            secs = int(time.monotonic() - t0)
            if not up_port:
                log.append({"label": lbl, "action": "check", "status": "timeout", "detail": f"{wait_ip} did not come up within {limit}s"})
                return {"ok": False, "sequence": seq["name"], "log": log, "error": f"{lbl}: {wait_ip} did not come up within {limit}s, sequence stopped"}
            log.append({"label": lbl, "action": "check", "status": "ok", "detail": f"{wait_ip}:{up_port} up after {secs}s"})
    return {"ok": True, "sequence": seq["name"], "log": log}


# ── 6. Rack Power Cost (€/month) & Thermal (BTU/hr) Calculator ───────────────

def build_power_cost_summary(
    saved: dict[str, Any],
    topology: dict[str, Any],
    eur_per_kwh: float | None = None,
    cabinets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    cfg = (saved or {}).get("v41PowerCfg") or {}
    if not isinstance(cfg, dict):
        cfg = {}
    rate = to_float(eur_per_kwh if eur_per_kwh is not None else (saved or {}).get("v41PowerRateEur")) or 0.15
    rate = max(0.01, min(5.0, rate))
    include_rack = bool(cfg.get("includeRack", True))
    extra_devices = cfg.get("extraDevices") if isinstance(cfg.get("extraDevices"), list) else []

    nodes = (topology or {}).get("nodes") or []
    node_map = {str(n.get("id") or ""): n for n in nodes}
    racks = cabinets if isinstance(cabinets, list) else (((saved or {}).get("v24Rack") or {}).get("cabinets") or [])

    total_w = 0.0
    top_consumers: list[dict[str, Any]] = []
    rack_slot_count = 0

    if include_rack:
        for cab in racks:
            for sl in (cab.get("slots") or []):
                w = to_float(sl.get("watts")) or 0.0
                if w <= 0:
                    continue
                rack_slot_count += 1
                nid = str(sl.get("nodeId") or "")
                lbl = str(sl.get("label") or (node_map.get(nid) or {}).get("label") or nid or "Rack Device")
                total_w += w
                top_consumers.append({"label": lbl, "watts": round(w, 1), "source": "rack"})

    for ex in extra_devices:
        if not isinstance(ex, dict):
            continue
        w = to_float(ex.get("watts")) or 0.0
        lbl = str(ex.get("label") or "").strip()
        if lbl and w > 0:
            total_w += w
            top_consumers.append({"label": lbl, "watts": round(w, 1), "source": "extra"})

    top_consumers.sort(key=lambda x: x["watts"], reverse=True)
    kwh_month = round((total_w / 1000.0) * 24.0 * 30.4, 1)
    eur_month = round(kwh_month * rate, 2)
    eur_year = round(eur_month * 12.0, 2)
    btu_hr = round(total_w * 3.412, 0)
    return {
        "ok": True,
        "rateEurKwh": rate,
        "includeRack": include_rack,
        "extraDevices": extra_devices,
        "rackDeviceCount": rack_slot_count,
        "totalWatts": round(total_w, 1),
        "kwhMonth": kwh_month,
        "eurMonth": eur_month,
        "eurYear": eur_year,
        "btuHr": btu_hr,
        "topConsumers": top_consumers[:6],
    }


# ── 7. Saved Remote Console Scripts Library ──────────────────────────────────

def list_saved_scripts(saved: dict[str, Any]) -> list[dict[str, Any]]:
    arr = (saved or {}).get("v41SavedScripts")
    return list(arr) if isinstance(arr, list) else []


def save_console_script(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:64]
    script = str(body.get("script") or "").strip()
    if not name or not script:
        raise ValueError("Script name and content are required")
    if len(script) > 8000:
        raise KeyedError("v86ErrScriptTooLong", "Script is too long: the limit is 8000 characters.", {"max": 8000})
    item = {
        "id": str(body.get("id") or ("scr_" + secrets.token_hex(5))),
        "name": name,
        "mode": str(body.get("mode") or "bash_ssh").strip(),
        "script": script,
        "host": str(body.get("host") or "").strip()[:120],
        "user": str(body.get("user") or "").strip()[:64],
        "port": int(number_between("port", body.get("port") or 22, 1, 65535)),
        "keyId": str(body.get("keyId") or "").strip()[:64],
    }
    arr = [s for s in list_saved_scripts(saved) if str(s.get("id")) != item["id"]]
    if len(arr) >= 40:
        raise list_full(40)
    arr.insert(0, item)
    saved["v41SavedScripts"] = arr
    return item


def delete_console_script(saved: dict[str, Any], script_id: str) -> list[dict[str, Any]]:
    arr = [s for s in list_saved_scripts(saved) if str(s.get("id")) != str(script_id)]
    saved["v41SavedScripts"] = arr
    return arr


# ============================================================================
# Z9 Control Center v5.0 — Phase 9 Autonomous Engine, Cross-Integration Pipelines, Multi-Tenant MSP & Quality Hardening:
#   1. 24/7 Background Flow Scheduler & Event Engine (cron/offline/spot-price/presence + flap-damping cooldowns)
#   2. Human-in-the-Loop Flow Approval Queue (pending/approve/deny)
#   3. Client networks list
#   4. White-Label Public / Internal Status Page (/status)
#   5. Quarantine list
#   6. Hardware Lifecycle & 3-Year Replacement Forecast
# ============================================================================


# ── 1. 24/7 Background Flow Scheduler & Flap-Damping ─────────────────────────

_SCHED_STATE: dict[str, Any] = {
    "running": False,
    "lastTickAt": "",
    "ticks": 0,
    "autoRuns": 0,
    "lastError": "",
    "lastAutoRun": {},
    "recentEvents": [],
    "runTimestamps": {},  # flowId (or flowId:node for a Flap Guard block) -> list[float] for circuit-breaker / cooldown
    "startedAt": 0.0,
}
_SCHED_LOCK = threading.Lock()


def get_scheduler_config(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v50Scheduler")
    cfg = raw if isinstance(raw, dict) else {}
    with _SCHED_LOCK:
        st = {
            "running": _SCHED_STATE["running"],
            "lastTickAt": _SCHED_STATE["lastTickAt"],
            "ticks": _SCHED_STATE["ticks"],
            "autoRuns": _SCHED_STATE["autoRuns"],
            "lastError": _SCHED_STATE["lastError"],
            "lastAutoRun": dict(_SCHED_STATE["lastAutoRun"]),
            "recentEvents": list(_SCHED_STATE["recentEvents"][:20]),
        }
    return {
        "ok": True,
        "enabled": bool(cfg.get("enabled", False)),
        "intervalSec": max(30, min(3600, int(cfg.get("intervalSec") or 60))),
        "maxRunsPerHour": max(1, min(60, int(cfg.get("maxRunsPerHour") or 3))),
        "cooldownSec": max(60, min(86400, int(cfg.get("cooldownSec") or 300))),
        "state": st,
    }


def save_scheduler_config(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v50Scheduler")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    if "enabled" in body:
        cfg["enabled"] = bool(body.get("enabled"))
    if "intervalSec" in body:
        cfg["intervalSec"] = max(30, min(3600, int(body.get("intervalSec") or 60)))
    if "maxRunsPerHour" in body:
        cfg["maxRunsPerHour"] = max(1, min(60, int(body.get("maxRunsPerHour") or 3)))
    if "cooldownSec" in body:
        cfg["cooldownSec"] = max(60, min(86400, int(body.get("cooldownSec") or 300)))
    saved["v50Scheduler"] = cfg
    return get_scheduler_config(saved)


def check_circuit_breaker(flow_id: str, max_per_hour: int = 3, cooldown_sec: int = 300) -> tuple[bool, str]:
    now = time.time()
    with _SCHED_LOCK:
        runs = _SCHED_STATE["runTimestamps"].get(flow_id, [])
        if runs and (now - runs[-1]) < cooldown_sec:
            rem = int(cooldown_sec - (now - runs[-1]))
            return False, f"Cooldown active ({rem}s remaining)"
        arr = [ts for ts in runs if (now - ts) < 3600]
        if len(arr) >= max_per_hour:
            return False, f"Circuit-breaker tripped ({len(arr)}/{max_per_hour} runs in last hour)"
        return True, f"Allowed ({len(arr)}/{max_per_hour} runs in last hour)"


def record_circuit_run(flow_id: str) -> None:
    now = time.time()
    with _SCHED_LOCK:
        arr = [ts for ts in _SCHED_STATE["runTimestamps"].get(flow_id, []) if (now - ts) < 3600]
        _SCHED_STATE["runTimestamps"][flow_id] = [*arr, now]


def normalize_cron(expr: Any) -> str:
    """A 5-field cron (minute hour day month weekday), or "" if it cannot be one. Quartz-style 6/7-field forms that AI
    models often write ("0 0 7 * * *", "0 0 7 ? * MON-FRI 2027") lose their seconds (and year) field, "?" becomes "*"."""
    parts = str(expr or "").strip().split()
    if len(parts) == 7:
        parts = parts[1:6]
    elif len(parts) == 6:
        parts = parts[1:]
    parts = ["*" if t == "?" else t for t in parts]
    if len(parts) != 5 or not all(re.fullmatch(r"[0-9A-Za-z*/,\-]+", t) for t in parts):
        return ""
    return " ".join(parts)


def _cron_expr(cfg: Any) -> str:
    """The schedule of a cron trigger node: its "cron" setting, or the names models use for it."""
    cfg = cfg if isinstance(cfg, dict) else {}
    return normalize_cron(next((cfg.get(k) for k in ("cron", "schedule", "cronExpression", "expression") if cfg.get(k)), ""))


_CRON_NAMES = {**{d: i for i, d in enumerate(("sun", "mon", "tue", "wed", "thu", "fri", "sat"))},
               **{m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}}


def _cron_field_matches(tok: str, val: int, lo: int, hi: int, weekday: bool = False) -> bool:
    """One cron field: *, */n, n, a-b, a-b/n, comma lists of those, and day/month names. Weekday 7 is Sunday too."""
    def num(t: str) -> int:
        t = t.strip().lower()
        n = _CRON_NAMES[t] if t in _CRON_NAMES else int(t)
        return 0 if weekday and n == 7 else n
    for part in tok.split(","):
        rng, _, step_s = part.partition("/")
        step = int(step_s) if step_s else 1
        if step < 1:
            raise ValueError("cron step")
        if rng == "*":
            a, b = lo, hi
        elif "-" in rng:
            a_s, b_s = rng.split("-", 1)
            a, b = num(a_s), num(b_s)
            if weekday and b_s.strip() == "7":
                b = 7
        else:
            a = num(rng)
            b = hi if step_s else a
        if weekday and val == 0 and b == 7 and (7 - a) % step == 0:
            return True
        if a <= val <= b and (val - a) % step == 0:
            return True
    return False


def _cron_matches_now(expr: str, now_dt: _dt.datetime) -> bool:
    parts = normalize_cron(expr).split()
    if len(parts) != 5:
        return False
    checks = [
        (parts[0], now_dt.minute, 0, 59, False),
        (parts[1], now_dt.hour, 0, 23, False),
        (parts[2], now_dt.day, 1, 31, False),
        (parts[3], now_dt.month, 1, 12, False),
        (parts[4], (now_dt.weekday() + 1) % 7, 0, 6, True),
    ]
    try:
        return all(_cron_field_matches(tok, val, lo, hi, wd) for tok, val, lo, hi, wd in checks)
    except (ValueError, KeyError):
        return False


def cron_is_valid(expr: Any) -> bool:
    """Whether each of the five fields can match some time."""
    parts = normalize_cron(expr).split()
    try:
        return len(parts) == 5 and all(any(_cron_field_matches(tok, v, lo, hi, wd) for v in range(lo, hi + 1))
                                       for tok, (lo, hi, wd) in zip(parts, ((0, 59, False), (0, 23, False), (1, 31, False), (1, 12, False), (0, 6, True))))
    except (ValueError, KeyError):
        return False


# Per-trigger memory between scheduler ticks, so a trigger fires once when its condition starts
# (device goes offline, latency crosses the limit, battery drops below the threshold, ...) and not on
# every tick while it lasts. Cron remembers the last minute it checked so no minute is skipped when the
# tick interval is longer than a minute or the loop drifts.
# "handled": for triggers that watch many things (any endpoint, any certificate), those a run was started for and that are still bad.
_TRIG_STATE: dict[str, Any] = {"cronLast": {}, "active": {}, "offlineSince": {}, "seenEvents": {}, "presenceSeen": {}, "waiting": {}, "handled": {}}
# These last for a while: a start that had to wait is dropped when the condition is over before its turn.
_STATE_TRIGGERS = ("trigger_offline", "trigger_latency", "trigger_spot_price", "trigger_ups_battery", "trigger_ssl_expiry", "trigger_rmm_endpoint")


_TRIGGER_FILE = "flow_trigger_state.json"  # the memory above, so that a restart of Z9 does not start flows again
_TRIGGER_SAVED: dict[str, Any] = {"text": "", "at": 0.0}
_CATCH_UP_MIN = 180


def _trigger_state_parts() -> dict[str, Any]:
    now = time.time()
    with _SCHED_LOCK:
        runs = {k: v for k, v in ((k, [ts for ts in v if ts == v[-1] or now - ts < 3600]) for k, v in _SCHED_STATE["runTimestamps"].items()) if v and now - v[-1] < 604800}
        _SCHED_STATE["runTimestamps"] = dict(runs)
    return {**{k: v for k, v in _TRIG_STATE.items() if k != "cronLast"}, "runTimestamps": runs}


def save_trigger_state(data_dir: Path) -> None:
    """Writes the memory when it changed. The minute that schedules were last checked changes all the time: that alone is saved
    every 10 minutes, and a schedule that matched is always saved with its run."""
    parts = _trigger_state_parts()
    text = json.dumps(parts, sort_keys=True)
    if text == _TRIGGER_SAVED["text"] and time.time() - _TRIGGER_SAVED["at"] < 600:
        return
    try:
        write_json(Path(data_dir) / _TRIGGER_FILE, {**parts, "cronLast": {k: v.isoformat() for k, v in _TRIG_STATE["cronLast"].items()}})
        _TRIGGER_SAVED.update(text=text, at=time.time())
    except OSError as exc:
        print(f"[flow scheduler] memory of the triggers not saved: {exc}", flush=True)


def load_trigger_state(data_dir: Path) -> None:
    """After a start. Anything that cannot be read is left out: the flow then starts as if Z9 were new."""
    raw = read_json(Path(data_dir) / _TRIGGER_FILE, {})
    raw = raw if isinstance(raw, dict) else {}

    def _part(name: str, read: Callable[[Any], Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in (raw[name].items() if isinstance(raw.get(name), dict) else ()):
            try:
                out[k] = read(v)
            except (TypeError, ValueError, AttributeError, KeyError):
                pass
        return out

    def _texts(v: Any) -> list[str]:
        if not isinstance(v, list):
            raise ValueError("not a list")
        return [str(x) for x in v]

    _TRIG_STATE["active"] = _part("active", bool)
    _TRIG_STATE["offlineSince"] = _part("offlineSince", float)
    _TRIG_STATE["presenceSeen"] = _part("presenceSeen", str)
    _TRIG_STATE["cronLast"] = _part("cronLast", _dt.datetime.fromisoformat)
    _TRIG_STATE["seenEvents"] = _part("seenEvents", _texts)
    _TRIG_STATE["handled"] = _part("handled", _texts)
    _TRIG_STATE["waiting"] = _part("waiting", lambda v: {nid: (str(r), {str(a): str(b) for a, b in c.items()}) for nid, (r, c) in v.items()})
    with _SCHED_LOCK:
        _SCHED_STATE["runTimestamps"] = _part("runTimestamps", lambda v: [float(x) for x in _texts(v)])


def _forget_removed(flows: list[dict[str, Any]]) -> None:
    keys = {f"{f.get('id') or ''}:{n.get('id') or ''}" for f in flows for n in f.get("nodes") or [] if isinstance(n, dict)}
    fids = {str(f.get("id") or "") for f in flows}
    for part, known in _TRIG_STATE.items():
        for k in [k for k in known if k not in (fids if part == "waiting" else keys)]:
            known.pop(k, None)


def _next_new(key: str, bad: list[Any], name_of: Callable[[Any], str], commit: bool, cache: dict[str, Any]) -> Any:
    """The first one that no run was started for since it went bad, or None. Several at once get their turn one after another."""
    names = {name_of(x) for x in bad}
    handled = [n for n in _TRIG_STATE.setdefault("handled", {}).get(key, []) if n in names]
    if commit:
        _TRIG_STATE["handled"][key] = handled
    new = next((x for x in bad if name_of(x) not in handled), None)
    if new is not None:
        cache.setdefault("started", {})[key] = name_of(new)
    return new


def _edge(key: str, cond: bool, commit: bool) -> bool:
    """True only on the tick where cond turns from False to True."""
    was = bool(_TRIG_STATE["active"].get(key))
    if commit:
        _TRIG_STATE["active"][key] = bool(cond)
    return bool(cond) and not was


def _tcp_rtt_ms(host: str, port: int, timeout: float = 2.0) -> float | None:
    import socket
    t0 = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return (time.monotonic() - t0) * 1000.0
    except OSError:
        return None


def _flow_trigger_reason(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, fid: str, nid: str, nt: str,
                         nc: dict[str, Any], now_dt: "_dt.datetime", commit: bool, cache: dict[str, Any]) -> tuple[str, dict[str, str]]:
    """Return (reason, context) when this trigger node fires now, else ("", {})."""
    key = f"{fid}:{nid}"
    tgt = str(nc.get("target") or "").strip()
    if nt == "trigger_cron":
        expr = _cron_expr(nc)
        cur_min = now_dt.replace(second=0, microsecond=0)
        last = _TRIG_STATE["cronLast"].get(key)
        minutes = [cur_min] if last is None else []
        if last is not None:
            m = max(last + _dt.timedelta(minutes=1), cur_min - _dt.timedelta(minutes=_CATCH_UP_MIN - 1))
            while m <= cur_min:
                minutes.append(m)
                m += _dt.timedelta(minutes=1)
        if commit:
            _TRIG_STATE["cronLast"][key] = cur_min
        hit = next((m for m in minutes if _cron_matches_now(expr, m)), None)
        return (f"Cron matched ({expr} at {hit.strftime('%H:%M')})", {}) if hit else ("", {})
    if nt == "trigger_offline":
        if not tgt:
            return "", {}
        node = next((n for n in (topology.get("nodes") or []) if tgt in (*node_ips(n), str(n.get("id") or ""), str(n.get("label") or ""))), None)
        off = bool(node) and (node.get("online") is False or str(node.get("status") or "").lower() == "offline")
        if node and not off and node.get("online") is None and not node.get("status"):
            return "", {}  # not checked yet, as after a start: neither gone nor back
        since = _TRIG_STATE["offlineSince"].get(key)
        if off and since is None and commit:
            _TRIG_STATE["offlineSince"][key] = since = time.time()
        if not off and commit:
            _TRIG_STATE["offlineSince"].pop(key, None)
        need = max(0.0, float(nc.get("offlineMin") or 0)) * 60.0
        long_enough = off and since is not None and (time.time() - since) >= need
        ctx = {"node.ip": first_node_ip(node or {}) or tgt, "node.label": str((node or {}).get("label") or tgt)}
        return (f"{ctx['node.label']} offline for {int(need // 60)}+ min", ctx) if _edge(key, long_enough, commit) else ("", {})
    if nt == "trigger_latency":
        if not tgt:
            return "", {}
        limit = float(nc.get("ms") or 150)
        port = int(nc.get("port") or 0)
        rtt = None
        for pt in ([port] if port else [443, 80, 22, 53]):
            rtt = _tcp_rtt_ms(tgt, pt)
            if rtt is not None:
                break
        high = rtt is None or rtt > limit
        ctx = {"node.ip": tgt, "node.label": tgt, "prev.output": "unreachable" if rtt is None else f"{rtt:.0f}"}
        return (f"{tgt} latency {'unreachable' if rtt is None else f'{rtt:.0f} ms'} > {limit:.0f} ms", ctx) if _edge(key, high, commit) else ("", {})
    if nt == "trigger_spot_price":
        try:
            if "spot" not in cache:
                from lannoc_spot_price import get_spot_price_summary
                cache["spot"] = get_spot_price_summary(saved, topology, data_dir)
            cents = float(cache["spot"]["currentTotalCents"])
        except Exception:
            return "", {}  # no price is not a low price
        thresh = float(nc.get("centsKwh") or 25.0)
        return (f"Spot price {cents} >= {thresh} c/kWh", {"spot.cents": str(cents)}) if _edge(key, cents >= thresh, commit) else ("", {})
    if nt == "trigger_ups_battery":
        thresh = float(nc.get("thresholdPct") or 20)
        host = tgt or str(((saved.get("integrations") or {}).get("upsHost")) or "")
        if not host:
            return "", {}
        try:
            from lannoc_ups import fetch_nut_ups
            ck = f"ups:{host}"
            if ck not in cache:
                cache[ck] = fetch_nut_ups(host, int(nc.get("port") or 3493), str(nc.get("upsName") or "ups"))
            u = cache[ck] or {}
            charge = u.get("chargePct")
            charge = None if charge is None else float(charge)
        except Exception:
            return "", {}
        if charge is None:
            return "", {}  # no answer is not a full battery
        low = charge <= thresh
        return (f"UPS {host} battery {charge:.0f}% <= {thresh:.0f}%", {"node.ip": host, "prev.output": str(charge)}) if _edge(key, low, commit) else ("", {})
    if nt == "trigger_ssl_expiry":
        days = int(nc.get("daysLeft") or 14)
        items = [x for x in (saved.get("trackedDomainsCerts") or []) if isinstance(x, dict)]
        soon = [x for x in items if isinstance(x.get("daysLeft"), (int, float)) and x["daysLeft"] <= days and (not tgt or tgt in str(x.get("target") or ""))]
        new = _next_new(key, soon, lambda x: str(x.get("target") or ""), commit, cache)
        if new is None:
            return "", {}
        ctx = {"node.label": str(new.get("target") or ""), "prev.output": ", ".join(f"{x.get('target')} {x.get('daysLeft')}d" for x in soon[:5])}
        return f"{new.get('target')}: certificate or domain expires in {new.get('daysLeft')} days", ctx
    if nt == "trigger_presence":
        want = str(nc.get("event") or "arrived").lower()
        try:
            if "presence" not in cache:
                from lannoc_presence import get_presence_dashboard
                cache["presence"] = get_presence_dashboard(saved, topology, data_dir)
            evs = cache["presence"].get("events") or []
        except Exception:
            return "", {}
        seen = _TRIG_STATE["presenceSeen"].get(key)
        sig = lambda e: f"{e.get('date')} {e.get('ts')} {e.get('memberId')} {e.get('event')}"
        new_evs = []
        for e in evs:
            if seen is not None and sig(e) == seen:
                break
            new_evs.append(e)
        if commit and evs:
            _TRIG_STATE["presenceSeen"][key] = sig(evs[0])
        if seen is None:
            return "", {}  # first tick only records where the log stands
        hit = next((e for e in new_evs if str(e.get("event")) == want and (not tgt or tgt.lower() in str(e.get("name") or "").lower())), None)
        return (f"{hit.get('name')} {want}", {"node.label": str(hit.get("name") or "")}) if hit else ("", {})
    if nt == "trigger_rmm_endpoint":
        try:
            if "agents" not in cache:
                from lannoc_rmm_agent import list_rmm_agents
                cache["agents"] = list_rmm_agents(data_dir).get("agents") or []
        except Exception:
            return "", {}
        aid = str(nc.get("agentId") or "").strip()
        cond = str(nc.get("condition") or "service_down").strip()
        svc = str(nc.get("serviceName") or "").strip().lower()
        if cond in ("agent_offline", "offline") and time.time() - _SCHED_STATE["startedAt"] < 300:
            return "", {}  # Z9 was off itself: endpoints get time to report again
        hits = []
        for ag in cache["agents"]:
            if aid and aid not in (ag.get("agent_id"), ag.get("hostname")):
                continue
            tel = ag.get("telemetry") or {}
            if cond in ("agent_offline", "offline"):
                bad = not ag.get("online")
            elif cond in ("disk_full", "disk_low"):
                bad = any(float(d.get("used_pct") or 0) >= float(nc.get("thresholdPct") or 90) for d in (tel.get("disks") or []) if isinstance(d, dict))
            elif cond in ("cpu_high",):
                bad = float(tel.get("cpu_pct") or 0) >= float(nc.get("thresholdPct") or 90)
            else:
                from lannoc_rmm_services import service_key
                want = service_key(svc)
                # Watched services are checked every few minutes; the check-in itself lists only some of the stopped ones.
                bad = (any(service_key(x.get("name")) == want and str(x.get("status") or "").lower() != "running" for x in (tel.get("services") or []) if isinstance(x, dict))
                       or any(service_key(x.get("service")) == want for x in (ag.get("watched_services_down") or []) if isinstance(x, dict)))
            if bad:
                hits.append(ag)
        first = _next_new(key, hits, lambda x: str(x.get("agent_id") or x.get("hostname") or ""), commit, cache)
        if first is None:
            return "", {}
        ctx = {"agent.id": str(first.get("agent_id") or ""), "node.label": str(first.get("hostname") or ""), "node.ip": str(first.get("ip") or first.get("lan_ip") or "")}
        what = f"{cond}{': ' + svc if svc and cond == 'service_down' else ''}"
        return f"RMM {what} on {first.get('hostname')}", ctx
    if nt == "trigger_win_event":
        try:
            from lannoc_rmm_agent import query_agent_events
            res = query_agent_events(data_dir, agent_id=str(nc.get("agentId") or ""), log_name=str(nc.get("logName") or ""),
                                     level=str(nc.get("level") or ""), event_id=str(nc.get("eventId") or ""), q=str(nc.get("contains") or ""), limit=300)
        except Exception:
            return "", {}
        evs = res.get("events") or []
        sigs = [hashlib.sha256(f"{e.get('agent_id')}|{e.get('ts') or e.get('time')}|{e.get('event_id')}|{str(e.get('message') or '')[:60]}".encode()).hexdigest()[:16] for e in evs]
        seen = _TRIG_STATE["seenEvents"].get(key)
        if commit:
            _TRIG_STATE["seenEvents"][key] = list(dict.fromkeys([*sigs, *(seen or [])]))[:1000]
        if seen is None:
            return "", {}  # first tick only learns the events that already exist
        new = [e for e, sg in zip(evs, sigs) if sg not in seen]
        if not new:
            return "", {}
        e0 = new[0]
        return (f"Event {e0.get('event_id')} on {e0.get('hostname')}" + (f" (the newest of {len(new)} new events)" if len(new) > 1 else ""), {"node.label": str(e0.get("hostname") or ""),
                "agent.id": str(e0.get("agent_id") or ""), "prev.output": f"[{e0.get('log')}] Event {e0.get('event_id')} ({e0.get('source')}): {e0.get('message')}"})
    return "", {}


_RUNNING_FLOWS: set[str] = set()
_TICK_LOCK = threading.Lock()
_LATE_ERRORS: list[str] = []


def start_flow_in_background(flow_id: str, run: Callable[[], Any]) -> bool:
    """Runs a flow in a thread of its own, so that a slow one holds up nothing else. False: this flow is still running."""
    with _SCHED_LOCK:
        if flow_id in _RUNNING_FLOWS:
            return False
        _RUNNING_FLOWS.add(flow_id)

    def _go() -> None:
        try:
            run()
        except Exception as exc:
            print(f"[flows] {flow_id}: {exc}", flush=True)
            with _SCHED_LOCK:
                _LATE_ERRORS.append(f"{flow_id}: {exc}")
        finally:
            with _SCHED_LOCK:
                _RUNNING_FLOWS.discard(flow_id)

    threading.Thread(target=_go, name=f"lannoc-flow-{flow_id}", daemon=True).start()
    return True


def _due_flows(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, force_dry: bool, background: bool,
               errors: list[str]) -> list[tuple[str, str, dict[str, tuple[str, dict[str, str]]]]]:
    """(flow, name, {trigger: (reason, context)}) of the flows to start now."""
    cfg = (saved or {}).get("v50Scheduler") or {}
    max_hr = max(1, min(60, int(cfg.get("maxRunsPerHour") or 3)))
    cool_s = max(60, min(86400, int(cfg.get("cooldownSec") or 300)))
    now_dt = _dt.datetime.now()
    commit = not force_dry  # a test run (force_dry) must not move the trigger state on
    cache: dict[str, Any] = {}
    waiting = _TRIG_STATE.setdefault("waiting", {})  # flow -> {trigger: (reason, context)}, held back by the pause between runs
    due = []
    flows = list_flows(saved)
    if commit:
        _forget_removed(flows)
    for fl in flows:
        fid, fname = str(fl.get("id") or ""), str(fl.get("name") or fl.get("id") or "")
        triggers = [(str(n.get("type") or ""), str(n.get("id") or ""), n) for n in fl.get("nodes") or [] if str(n.get("type") or "").startswith("trigger_")]
        if not fl.get("enabled", True):
            if commit:
                waiting.pop(fid, None)
                for _nt, nid, _nd in triggers:  # turned on again, it must not run for the time it was off
                    _TRIG_STATE["cronLast"].pop(f"{fid}:{nid}", None)
            continue
        fired: dict[str, tuple[str, dict[str, str]]] = {}
        held = waiting.get(fid, {})
        for nt, nid, nd in triggers:
            nc = nd.get("cfg") if isinstance(nd.get("cfg"), dict) else {}
            try:
                r, c = _flow_trigger_reason(saved, topology, data_dir, fid, nid, nt, nc, now_dt, commit, cache)
            except Exception as exc:
                errors.append(f"{fname}: {nd.get('label') or nt}: {exc}")
                continue
            if r:
                fired[nid] = (r, c)
            elif nid in held and (nt not in _STATE_TRIGGERS or _TRIG_STATE["active"].get(f"{fid}:{nid}")):
                fired[nid] = held[nid]
        if commit:
            waiting.pop(fid, None)
        if not fired:
            continue
        ok_cb, _cb_msg = check_circuit_breaker(fid, max_per_hour=max_hr, cooldown_sec=cool_s)
        if commit and (not ok_cb or (background and fid in _RUNNING_FLOWS)):
            waiting[fid] = fired
            continue
        if commit:
            record_circuit_run(fid)
            for nid in fired:
                name = cache.get("started", {}).get(f"{fid}:{nid}")
                if name is not None:
                    _TRIG_STATE["handled"].setdefault(f"{fid}:{nid}", []).append(name)
        due.append((fid, fname, fired))
    return due


def evaluate_scheduled_flows(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, force_dry: bool = False,
                             background: bool = False) -> dict[str, Any]:
    """Starts the flows whose trigger fired. background: each in a thread of its own, without waiting for its end."""
    topology = topology or {}
    triggered: list[dict[str, Any]] = []
    errors: list[str] = []
    with _TICK_LOCK:
        due = _due_flows(saved, topology, data_dir, force_dry, background, errors)
        if not force_dry:
            save_trigger_state(data_dir)  # before the flows run: one of them may restart this computer

    def _run(fid: str, fname: str, fired: dict[str, tuple[str, dict[str, str]]]) -> dict[str, Any]:
        reason, tctx = next(iter(fired.values()))
        try:
            res = execute_flow(saved, topology, data_dir, fid, dry_run=force_dry, initial_ctx=dict(tctx, **{"trigger.reason": reason}),
                               start_at=tuple(fired), record=not force_dry)
        except Exception as exc:
            raise RuntimeError(f"{fname}: {exc}") from exc
        ev = {"ts": time.strftime("%H:%M:%S"), "flowId": fid, "flowName": fname, "reason": reason, "dryRun": force_dry, "steps": len(res.get("trace") or [])}
        if not force_dry:
            with _SCHED_LOCK:
                _SCHED_STATE["autoRuns"] += 1
                _SCHED_STATE["lastAutoRun"][fid] = ev["ts"]
                _SCHED_STATE["recentEvents"] = [ev, *_SCHED_STATE["recentEvents"]][:25]
        return ev

    for fid, fname, fired in due:
        if background and not force_dry:
            if start_flow_in_background(fid, lambda fid=fid, fname=fname, fired=fired: _run(fid, fname, fired)):
                triggered.append({"ts": time.strftime("%H:%M:%S"), "flowId": fid, "flowName": fname, "reason": next(iter(fired.values()))[0], "dryRun": False})
            continue
        try:
            triggered.append(_run(fid, fname, fired))
        except Exception as exc:  # the other flows still get their turn
            errors.append(str(exc))

    if not force_dry:
        with _SCHED_LOCK:
            errors += _LATE_ERRORS
            _LATE_ERRORS.clear()
            _SCHED_STATE["ticks"] += 1
            _SCHED_STATE["lastTickAt"] = now_iso()
            _SCHED_STATE["lastError"] = "; ".join(errors)[:300]
    return {"ok": True, "triggered": triggered, "errors": errors, "ticks": _SCHED_STATE["ticks"]}


def start_flow_scheduler(
    data_dir: Path,
    read_settings_fn: Callable[[], dict[str, Any]],
    load_topology_fn: Callable[[], dict[str, Any]],
) -> None:
    with _SCHED_LOCK:
        if _SCHED_STATE["running"]:
            return
        _SCHED_STATE["running"] = True
        _SCHED_STATE["startedAt"] = time.time()
    load_trigger_state(data_dir)

    def _loop() -> None:
        while True:
            interval = 60
            try:
                saved = read_settings_fn() or {}
                cfg = saved.get("v50Scheduler") or {}
                interval = max(30, min(3600, int(cfg.get("intervalSec") or 60)))
                if cfg.get("enabled"):
                    evaluate_scheduled_flows(saved, load_topology_fn() or {}, data_dir, background=True)
                else:  # switched on again, it must not run what was due meanwhile
                    _TRIG_STATE["cronLast"].clear()
            except Exception as exc:
                print(f"[flow scheduler] {exc}", flush=True)
                with _SCHED_LOCK:
                    _SCHED_STATE["lastError"] = str(exc)[:300]
            time.sleep(interval)

    th = threading.Thread(target=_loop, name="lannoc-flow-scheduler", daemon=True)
    th.start()


# ── 2. Human-in-the-Loop Approval Queue ──────────────────────────────────────

def _approvals_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v50_approvals.json"


_APPROVAL_DAYS = 7


def list_approvals(data_dir: Path) -> list[dict[str, Any]]:
    """Newest first. A question nobody answered in a week is out of date: what it was about has long changed."""
    arr = read_json(_approvals_path(data_dir), [])
    arr = [a for a in arr if isinstance(a, dict)] if isinstance(arr, list) else []
    oldest = (_dt.datetime.now() - _dt.timedelta(days=_APPROVAL_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    return [{**a, "status": "expired"} if a.get("status") == "pending" and str(a.get("createdAt") or "") < oldest else a for a in arr]


def _save_approvals(data_dir: Path, arr: list[dict[str, Any]]) -> None:
    done = [a for a in arr if a.get("status") != "pending"][:50]
    write_json(_approvals_path(data_dir), [a for a in arr if a.get("status") == "pending" or a in done])


def create_approval_request(data_dir: Path, flow_id: str, flow_name: str, node_id: str, prompt: str, ctx: dict[str, Any] | None = None) -> dict[str, Any]:
    rec = {
        "id": "apr_" + secrets.token_hex(4),
        "flowId": flow_id,
        "flowName": flow_name,
        "nodeId": node_id,
        "prompt": str(prompt or "Approve automated recovery action?")[:240],
        "status": "pending",
        "createdAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        # what fired the flow and what the last block found, so an approved flow continues with the same values
        "ctx": {str(k): str(v)[:2000] for k, v in (ctx or {}).items()},
    }
    with _FLOW_FILE_LOCK:
        arr = list_approvals(data_dir)
        if sum(1 for a in arr if a.get("status") == "pending") >= 100:
            raise list_full(100)
        _save_approvals(data_dir, [rec, *arr])
    return rec


def _is_turned_off(saved: dict[str, Any], apr: dict[str, Any]) -> bool:
    """The flow of this question was turned off since. One that somebody ran by hand may be off all the time."""
    fl = next((f for f in list_flows(saved) if str(f.get("id")) == str(apr.get("flowId"))), None)
    return bool(fl) and not fl.get("enabled", True) and bool((apr.get("ctx") or {}).get("trigger.reason"))


def check_approval_flow(saved: dict[str, Any], data_dir: Path, approval_id: str, decision: str) -> None:
    """Refuses a yes for a flow that is gone or was turned off. The question stays open."""
    apr = next((x for x in list_approvals(data_dir) if x.get("id") == approval_id and x.get("status") == "pending"), None)
    if not apr or str(decision).lower() not in ("approve", "approved", "ok", "yes"):
        return
    if not any(str(f.get("id")) == str(apr.get("flowId")) for f in list_flows(saved)):
        raise KeyedError("errFlowGone", "This flow is no longer there. Decline the request to remove it.")
    if _is_turned_off(saved, apr):
        raise KeyedError("errFlowOff", "This flow has been turned off. Turn it on again first, or decline the request.")


def decide_approval(data_dir: Path, approval_id: str, decision: str) -> dict[str, Any]:
    dec = {"approve": "approved", "approved": "approved", "ok": "approved", "yes": "approved"}.get(str(decision).lower(), "denied")
    with _FLOW_FILE_LOCK:
        arr = list_approvals(data_dir)
        target = next((x for x in arr if x.get("id") == approval_id), None)
        if not target:
            raise ValueError("Approval request not found")
        if target.get("status") != "pending":
            raise KeyedError("errApprDone", "This request is no longer waiting for an answer.")
        target["status"] = dec
        target["decidedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
        _save_approvals(data_dir, arr)
    return {"ok": True, "approval": target}


# ── 4. List of client networks ───────────────────────────────────────────────
# Names and IT Glue IDs. Nothing switches: map, devices and settings are shared.

def _workspaces_index_path(data_dir: Path) -> Path:
    d = Path(data_dir) / "workspaces"
    d.mkdir(parents=True, exist_ok=True)
    return d / "index.json"


def list_workspaces(saved: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    items = read_json(_workspaces_index_path(data_dir), [], list)
    if not items:
        items = [{"id": "default", "name": "Primary Network", "client": "Default", "itglueOrgId": "", "createdAt": time.strftime("%Y-%m-%d")}]
    return {"ok": True, "workspaces": items}


def save_workspace(saved: dict[str, Any], data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    cur = list_workspaces(saved, data_dir)["workspaces"]
    if body.get("deleteId") and str(body.get("deleteId")) != "default":
        did = str(body.get("deleteId"))
        cur = [w for w in cur if w.get("id") != did]
    elif body.get("renameId") and str(body.get("newName") or "").strip():
        rid = str(body.get("renameId"))
        new_name = str(body.get("newName") or "").strip()[:60]
        for w in cur:
            if w.get("id") == rid:
                w["name"] = new_name
                if rid != "default":
                    w["client"] = new_name
                if "itglueOrgId" in body:
                    w["itglueOrgId"] = str(body.get("itglueOrgId") or "").strip()
                break
    else:
        name = str(body.get("name") or "New Client").strip()[:60]
        slug = re.sub(r"[^a-z0-9_-]", "-", name.lower()).strip("-") or ("ws-" + secrets.token_hex(3))
        raw_id = str(body.get("id") or slug).strip().lower()
        safe_id = re.sub(r"[^a-z0-9_-]", "-", raw_id).strip("-")[:60] or slug
        item = {
            "id": safe_id,
            "name": name,
            "client": str(body.get("client") or name).strip()[:60],
            "itglueOrgId": str(body.get("itglueOrgId") or "").strip(),
            "notes": str(body.get("notes") or "").strip()[:200],
            "createdAt": time.strftime("%Y-%m-%d"),
        }
        cur = [w for w in cur if w.get("id") != item["id"]]
        cur.append(item)
    if len(cur) > 30:
        raise list_full(30)
    write_json(_workspaces_index_path(data_dir), cur)
    return list_workspaces(saved, data_dir)


# ── 5. White-Label Public / Internal Status Page (/status) ───────────────────

_STATUS_SETTINGS_JS = '\n(function(){\n  var KEY = "lanmap_status_tok_v1";\n  var tok = ""; try { tok = sessionStorage.getItem(KEY) || ""; } catch (e) {}\n  var paused = false;\n  // Refresh every 30 s, but not while the settings are open or the tab is hidden.\n  setInterval(function(){ if (!paused && !document.hidden) location.reload(); }, 30000);\n  var tr = function(k, fb){ return (window.LanMapI18n && window.LanMapI18n.t) ? window.LanMapI18n.t("ui." + k, fb) : fb; };\n  var esc = function(x){ return String(x == null ? "" : x).replace(/[&<>"\']/g, function(c){ return {"&":"&amp;","<":"&lt;",">":"&gt;",\'"\':"&quot;","\'":"&#39;"}[c]; }); };\n  var ov = document.getElementById("st-ov"), body = ov.querySelector(".st-ov-body");\n  var hdr = function(){ return {"Content-Type": "application/json", "X-LanMap-Token": tok}; };\n  var open = function(){ paused = true; ov.style.display = "flex"; document.getElementById("st-ov-title").textContent = tr("v69StSetTitle", "Status page settings"); if (tok) load(); else pinForm(""); };\n  var close = function(){ paused = false; ov.style.display = "none"; };\n  document.getElementById("st-gear").addEventListener("click", open);\n  document.getElementById("st-ov-close").addEventListener("click", close);\n  ov.addEventListener("click", function(e){ if (e.target === ov) close(); });\n  document.addEventListener("keydown", function(e){ if (e.key === "Escape" && ov.style.display === "flex") close(); });\n\n  function pinForm(err){\n    body.innerHTML = \'<p class="muted" style="margin:0 0 8px">\' + esc(tr("v69StPinHint", "Enter the Z9 Control Center Admin PIN to change which devices this page shows.")) + \'</p>\'\n      + \'<form id="st-pin-f" style="display:flex;gap:6px"><input type="password" id="st-pin" autocomplete="current-password" style="flex:1" placeholder="\' + esc(tr("v69StPinPh", "Admin PIN")) + \'"><button class="pri" type="submit">\' + esc(tr("v69StUnlock", "Unlock")) + \'</button></form>\'\n      + (err ? \'<p style="color:#f87171;font-size:12.5px;margin:8px 0 0">\' + esc(err) + \'</p>\' : \'\');\n    var f = document.getElementById("st-pin-f");\n    document.getElementById("st-pin").focus();\n    f.addEventListener("submit", function(e){\n      e.preventDefault();\n      fetch("/api/auth/unlock", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({pin: document.getElementById("st-pin").value})})\n        .then(function(r){ return r.json().then(function(j){ return [r, j]; }); })\n        .then(function(x){\n          if (!x[0].ok || !x[1].token) { pinForm(x[1].error || tr("v69StPinWrong", "Wrong PIN.")); return; }\n          tok = x[1].token; try { sessionStorage.setItem(KEY, tok); } catch (e2) {}\n          load();\n        }).catch(function(){ pinForm(tr("v69StNetErr", "Could not reach Z9 Control Center.")); });\n    });\n  }\n\n  function load(){\n    body.innerHTML = \'<p class="muted">…</p>\';\n    Promise.all([\n      fetch("/api/v39/status-page/config", {headers: hdr()}),\n      fetch("/api/topology", {headers: hdr()})\n    ]).then(function(rs){\n      if (rs[0].status === 401 || rs[1].status === 401) { tok = ""; try { sessionStorage.removeItem(KEY); } catch (e) {} pinForm(""); return null; }\n      return Promise.all([rs[0].json(), rs[1].json()]);\n    }).then(function(x){ if (x) render(x[0].config || {}, (x[1].nodes || []).filter(function(n){ return n && n.id; })); })\n      .catch(function(){ body.innerHTML = \'<p style="color:#f87171">\' + esc(tr("v69StNetErr", "Could not reach Z9 Control Center.")) + \'</p>\'; });\n  }\n\n  function render(cfg, nodes){\n    var custom = cfg.filterMode === "custom";\n    var inc = new Set(cfg.includeIds || []), exc = new Set(cfg.excludeIds || []);\n    nodes.sort(function(a, b){ return String(a.label || a.id).localeCompare(String(b.label || b.id)); });\n    var modes = [["all", tr("v69StModeAll", "All devices")], ["critical_only", tr("v69StModeCrit", "Only critical and infrastructure devices")], ["online_only", tr("v69StModeOn", "Only devices that are online")], ["offline_only", tr("v69StModeOff", "Only devices that are offline")], ["custom", tr("v69StModeCustom", "Only the devices ticked below")]];\n    body.innerHTML =\n      \'<label class="muted" for="st-c-title">\' + esc(tr("v69StTitleLbl", "Page title")) + \'</label><input id="st-c-title" style="width:100%;margin:2px 0 8px" value="\' + esc(cfg.title || "") + \'">\'\n      + \'<label class="muted" for="st-c-mode">\' + esc(tr("v69StShowLbl", "Show")) + \'</label><select id="st-c-mode" style="width:100%;margin:2px 0 8px">\' + modes.map(function(m){ return \'<option value="\' + m[0] + \'"\' + (cfg.filterMode === m[0] ? " selected" : "") + \'>\' + esc(m[1]) + \'</option>\'; }).join("") + \'</select>\'\n      + \'<div style="display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px;margin-bottom:8px">\'\n      + \'<label><input type="checkbox" id="st-c-on"\' + (cfg.showOnline !== false ? " checked" : "") + \'> \' + esc(tr("v69StShowOn", "List online devices")) + \'</label>\'\n      + \'<label><input type="checkbox" id="st-c-off"\' + (cfg.showOffline !== false ? " checked" : "") + \'> \' + esc(tr("v69StShowOff", "List offline devices")) + \'</label>\'\n      + \'<label><input type="checkbox" id="st-c-ips"\' + (cfg.showIps ? " checked" : "") + \'> \' + esc(tr("v69StShowIps", "Show IP addresses")) + \'</label>\'\n      + \'<label>\' + esc(tr("v69StMax", "At most")) + \' <input type="number" id="st-c-max" min="1" max="500" value="\' + esc(cfg.maxDevices || 100) + \'" style="width:70px"></label></div>\'\n      + \'<div class="muted" id="st-c-listhint"></div>\'\n      + \'<input id="st-c-q" type="search" style="width:100%;margin-top:6px" placeholder="\' + esc(tr("v69StSearch", "Search devices…")) + \'">\'\n      + \'<div style="display:flex;gap:6px;margin-top:6px"><button type="button" id="st-c-all">\' + esc(tr("v69StTickAll", "Tick all")) + \'</button><button type="button" id="st-c-none">\' + esc(tr("v69StTickNone", "Untick all")) + \'</button></div>\'\n      + \'<div class="st-devs">\' + nodes.map(function(n){\n          var on = custom ? inc.has(n.id) : !exc.has(n.id);\n          var st = n.online === true ? "●" : (n.online === false ? "○" : "·");\n          return \'<label data-q="\' + esc(((n.label || "") + " " + (n.ips || []).join(" ") + " " + (n.room || "")).toLowerCase()) + \'"><input type="checkbox" value="\' + esc(n.id) + \'"\' + (on ? " checked" : "") + \'> <span title="\' + (n.online === true ? "online" : n.online === false ? "offline" : "unknown") + \'">\' + st + \'</span> \' + esc(n.label || n.id) + \' <span class="muted">\' + esc((n.ips || [])[0] || "") + \' \' + esc(n.room || "") + \'</span></label>\';\n        }).join("") + \'</div>\'\n      + \'<div style="display:flex;gap:6px;justify-content:space-between;margin-top:10px;flex-wrap:wrap"><button type="button" id="st-c-lock">\' + esc(tr("v69StLock", "Lock")) + \'</button><span><span class="muted" id="st-c-msg"></span> <button type="button" class="pri" id="st-c-save">\' + esc(tr("v69StSave", "Save")) + \'</button></span></div>\';\n    var modeSel = document.getElementById("st-c-mode");\n    var hint = function(){ document.getElementById("st-c-listhint").textContent = modeSel.value === "custom" ? tr("v69StHintCustom", "Ticked devices are shown; nothing else is.") : tr("v69StHintExclude", "Unticked devices are never shown (excluded)."); };\n    modeSel.addEventListener("change", hint); hint();\n    document.getElementById("st-c-q").addEventListener("input", function(e){ var q = e.target.value.toLowerCase(); body.querySelectorAll(".st-devs label").forEach(function(l){ l.style.display = l.dataset.q.indexOf(q) >= 0 ? "" : "none"; }); });\n    var tick = function(v){ body.querySelectorAll(".st-devs label").forEach(function(l){ if (l.style.display !== "none") l.querySelector("input").checked = v; }); };\n    document.getElementById("st-c-all").addEventListener("click", function(){ tick(true); });\n    document.getElementById("st-c-none").addEventListener("click", function(){ tick(false); });\n    document.getElementById("st-c-lock").addEventListener("click", function(){ tok = ""; try { sessionStorage.removeItem(KEY); } catch (e) {} close(); });\n    document.getElementById("st-c-save").addEventListener("click", function(){\n      var boxes = Array.prototype.slice.call(body.querySelectorAll(".st-devs input"));\n      var isCustom = modeSel.value === "custom";\n      var payload = {\n        title: document.getElementById("st-c-title").value.trim(),\n        filterMode: modeSel.value,\n        showOnline: document.getElementById("st-c-on").checked,\n        showOffline: document.getElementById("st-c-off").checked,\n        showIps: document.getElementById("st-c-ips").checked,\n        maxDevices: parseInt(document.getElementById("st-c-max").value || "100", 10),\n        includeIds: isCustom ? boxes.filter(function(b){ return b.checked; }).map(function(b){ return b.value; }) : (cfg.includeIds || []),\n        excludeIds: isCustom ? (cfg.excludeIds || []) : boxes.filter(function(b){ return !b.checked; }).map(function(b){ return b.value; })\n      };\n      fetch("/api/v39/status-page/config", {method: "POST", headers: hdr(), body: JSON.stringify(payload)})\n        .then(function(r){ return r.json().then(function(j){ return [r, j]; }); })\n        .then(function(x){\n          if (x[0].status === 401) { tok = ""; pinForm(""); return; }\n          if (!x[1].ok) { document.getElementById("st-c-msg").textContent = "❌ " + (x[1].error || x[0].status); return; }\n          paused = false; location.reload();\n        });\n    });\n  }\n})();\n'


def build_status_page_html(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path) -> str:
    brand_name = "Z9 Control Center"
    brand_sub = "Live Network & Service Status"
    logo_html = ""
    try:
        from lannoc_branding import get_branding_config
        br = get_branding_config(saved, data_dir)
        if br.get("enabled"):
            brand_name = br.get("brandName") or "Z9 Control Center"
            brand_sub = br.get("brandSubtitle") or brand_sub
            url = br.get("reportLogoUrl") or br.get("topbarLogoUrl") or ""
            if url:
                logo_html = f'<img src="{_html.escape(url)}" alt="{_html.escape(brand_name)}" style="max-height:38px;max-width:180px;object-fit:contain;margin-right:12px" />'
    except Exception:
        pass

    try:
        from lannoc_status_page import DEFAULT_TITLE, get_status_page_config
        from lannoc_uptime_kuma import kuma_for_status_page
        sp_cfg = get_status_page_config(saved)
        if sp_cfg["title"] != DEFAULT_TITLE:
            brand_name = sp_cfg["title"]
        kuma = kuma_for_status_page(saved)
    except Exception:
        kuma = {}
        sp_cfg = {"filterMode": "all", "showOnline": True, "showOffline": True, "maxDevices": 100, "includeIds": [], "excludeIds": []}

    raw_nodes = (topology or {}).get("nodes") or []
    fmode = str(sp_cfg.get("filterMode") or "all")
    show_on = bool(sp_cfg.get("showOnline", True))
    show_off = bool(sp_cfg.get("showOffline", True))
    if fmode == "online_only":
        show_on, show_off = True, False
    elif fmode == "offline_only":
        show_on, show_off = False, True
    inc_set = set(sp_cfg.get("includeIds") or [])
    exc_set = set(sp_cfg.get("excludeIds") or [])
    max_dev = max(1, min(500, int(sp_cfg.get("maxDevices", 100) or 100)))

    def _state(n: dict[str, Any]) -> str:
        # Never-scanned devices are "unknown", not "Operational".
        if n.get("online") is False or str(n.get("status") or "").lower() == "offline":
            return "down"
        return "up" if n.get("online") is True else "unknown"

    def _is_up(n: dict[str, Any]) -> bool:
        return _state(n) == "up"

    def _is_crit(n: dict[str, Any]) -> bool:
        if n.get("critical") or n.get("isCritical"):
            return True
        return str(n.get("category") or n.get("type") or "").lower() in ("router", "gateway", "firewall", "switch", "server", "nas", "ap", "modem")

    nodes = []
    checked = False
    for n in raw_nodes:
        nid = str(n.get("id") or "")
        if fmode == "custom":
            if nid not in inc_set:
                continue
        else:
            if nid in exc_set:
                continue
            if fmode == "critical_only" and not _is_crit(n):
                continue
        st = _state(n)
        checked = checked or st != "unknown"
        if st == "up" and not show_on:
            continue
        if st == "down" and not show_off:
            continue
        nodes.append(n)

    online = [n for n in nodes if _state(n) == "up"]
    offline = [n for n in nodes if _state(n) == "down"]
    all_ok = len(offline) == 0
    banner_col = "#16a34a" if all_ok else ("#d97706" if len(offline) <= 2 else "#dc2626")
    banner_txt = "All Systems Operational" if all_ok else f"{len(offline)} Device(s) Currently Offline"

    # Maintenance: one-off windows for map devices that are running or still to come, from the one store.
    import lannoc_maintenance as _mw
    now_local = time.strftime("%Y-%m-%dT%H:%M")
    show_ips = bool(sp_cfg.get("showIps", False))

    def _whose(m: dict[str, Any]) -> str | None:
        """What a window is shown for. None: it is for a device that this page does not show."""
        target = str(m.get("target") or "").strip()
        if target.lower() in ("", "*", "all"):
            return "All devices"
        hit = [n for n in nodes if any(_mw._window_matches_device({"scope_type": k, "scope_id": target}, ip, str(n.get("id") or ""), str(n.get("label") or ""), str(n.get("room") or ""))
                                       for k in ("device", "name") for ip in (node_ips(n) or [""]))]
        if not hit:
            return None
        if any(target.lower() in (str(n.get("label") or "").lower(), str(n.get("room") or "").lower()) for n in hit) or (show_ips and re.search(r"\d+\.\d+|:", target)):
            return target
        return ", ".join(str(n.get("label") or "Device") for n in hit[:3]) + (" …" if len(hit) > 3 else "")

    maint = [(who, m) for m in _mw.ops_advisor_view(Path(data_dir)) if not m.get("end") or str(m["end"])[:16] >= now_local for who in (_whose(m),) if who]
    def _when(m: dict[str, Any]) -> str:
        st_, en_ = str(m.get("start") or "")[:16].replace("T", " "), str(m.get("end") or "")[:16].replace("T", " ")
        running = (not st_ or st_ <= now_local.replace("T", " "))
        return ('<span class="st-now">Now</span>' if running else _html.escape(st_)) + (f" – {_html.escape(en_)}" if en_ else "")
    maint_html = "".join(
        f'<div class="row"><span>{'<span class="st-all">All devices</span>' if who == "All devices" else _html.escape(who)} <span class="muted">{_html.escape(str(m.get("reason") or ""))}</span></span><span class="pill warn">{_when(m)}</span></div>'
        for who, m in maint[:6]
    ) or '<div class="muted">No active maintenance windows.</div>'

    try:
        from lannoc_status_history import device_history
        hist = device_history(data_dir)
    except Exception:
        hist = {}
    pill_txt = {"up": "Operational", "down": "Offline", "unknown": "Unknown"}
    pill_cls = {"up": "ok", "down": "bad", "unknown": "unk"}
    order = {"down": 0, "unknown": 1, "up": 2}
    svc_rows = []
    for n in sorted(nodes, key=lambda x: (order[_state(x)], str(x.get("label") or "").lower()))[:max_dev]:
        st = _state(n)
        lbl = str(n.get("label") or n.get("id") or "Device")
        ip = str((n.get("ips") or [n.get("ip") or ""])[0] or "") if show_ips else ""
        h = hist.get(str(n.get("id") or "")) or {}
        bars = "".join(f'<span class="bar {c}"></span>' for c in (h.get("bars") or ["none"] * 30))
        up_pct = h.get("uptime_pct")
        svc_rows.append(
            f'<div class="row"><div><b>{_html.escape(lbl)}</b> <span class="muted">{_html.escape(ip)}</span></div>'
            f'<div style="display:flex;align-items:center;gap:10px"><span class="muted" title="30-day uptime">{"" if up_pct is None else f"{up_pct:g}%"}</span><div class="bars" title="Last 30 days, oldest first">{bars}</div>'
            f'<span class="pill {pill_cls[st]}">{pill_txt[st]}</span></div></div>'
        )

    kuma_txt = {"up": ("ok", "Operational"), "down": ("bad", "Offline"), "pending": ("unk", "Unknown"), "maintenance": ("warn", "Maintenance window")}
    kuma_rows = "".join(
        f'<div class="row"><div><b>{_html.escape(str(m.get("name") or ""))}</b> <span class="muted">{_html.escape(str(m.get("group") or ""))}</span></div>'
        f'<div style="display:flex;align-items:center;gap:10px"><span class="muted" title="24 h">{"" if m.get("uptime24Pct") is None else str(m.get("uptime24Pct")) + "%"}</span>'
        f'<span class="pill {kuma_txt.get(m.get("state"), ("unk", "Unknown"))[0]}">{kuma_txt.get(m.get("state"), ("unk", "Unknown"))[1]}</span></div></div>'
        for m in (kuma.get("monitors") or [])[:100])
    if kuma and not kuma.get("ok"):
        kuma_rows = '<div class="row"><span>Uptime Kuma</span><span class="pill unk">Unknown</span></div>'
    kuma_html = f'<div class="card"><h3 style="margin:0 0 8px;font-size:14px">Uptime Kuma</h3>{kuma_rows}</div>' if kuma_rows else ""
    kuma_down = sum(1 for m in kuma.get("monitors") or [] if m.get("state") == "down")
    if kuma_down:
        all_ok = False
        banner_col = "#d97706" if len(offline) + kuma_down <= 2 else "#dc2626"
        banner_txt = f"{len(offline) + kuma_down} Device(s) Currently Offline"

    state = "ok" if all_ok else "off"
    if all_ok and not checked and not any(m.get("state") == "up" for m in kuma.get("monitors") or []):
        state, banner_col, banner_txt = "unknown", "#475569", "Nothing has been checked yet"

    now_str = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_html.escape(brand_name)} — Status</title>
<style>
body{{margin:0;font-family:system-ui,-apple-system,sans-serif;background:#0b1120;color:#e2e8f0;line-height:1.5}}
.wrap{{max-width:860px;margin:28px auto;padding:0 18px}}
.hdr{{display:flex;align-items:center;justify-content:space-between;margin-bottom:18px;gap:10px}}
.banner{{background:{banner_col};color:#fff;padding:14px 18px;border-radius:12px;font-weight:700;font-size:16px;margin-bottom:18px;display:flex;justify-content:space-between;align-items:center}}
.card{{background:#111827;border:1px solid #1f2937;border-radius:12px;padding:14px 16px;margin-bottom:16px}}
.row{{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:8px 0;border-bottom:1px solid #1f2937;font-size:13px;flex-wrap:wrap}}
.row:last-child{{border-bottom:none}}
.bars{{display:flex;gap:2px}}.bar{{width:4px;height:16px;border-radius:2px;background:#334155}}.bar.ok{{background:#22c55e}}.bar.partial{{background:#f59e0b}}.bar.down{{background:#ef4444}}
.pill{{padding:2px 9px;border-radius:999px;font-size:11px;font-weight:700}}
.pill.ok{{background:rgba(34,197,94,.16);color:#4ade80}}.pill.bad{{background:rgba(239,68,68,.16);color:#f87171}}.pill.warn{{background:rgba(245,158,11,.16);color:#fbbf24}}.pill.unk{{background:rgba(148,163,184,.16);color:#cbd5e1}}
.muted{{color:#94a3b8;font-size:12px}}
#st-gear{{position:fixed;right:14px;bottom:14px;width:38px;height:38px;border-radius:50%;border:1px solid #334155;background:#111827;color:#cbd5e1;font-size:18px;cursor:pointer}}
#st-ov{{position:fixed;inset:0;background:rgba(2,6,23,.72);display:none;align-items:flex-start;justify-content:center;padding:30px 12px;overflow:auto;z-index:9}}
.st-ov-box{{background:#111827;border:1px solid #334155;border-radius:12px;padding:16px;width:100%;max-width:560px;box-sizing:border-box}}
.st-ov-box input,.st-ov-box select{{background:#0b1120;color:#e2e8f0;border:1px solid #334155;border-radius:6px;padding:6px 8px;font-size:13px;box-sizing:border-box}}
.st-ov-box button{{background:#1e293b;color:#e2e8f0;border:1px solid #334155;border-radius:6px;padding:6px 12px;cursor:pointer;font-size:13px}}
.st-ov-box button.pri{{background:#2563eb;border-color:#2563eb}}
.st-devs{{max-height:300px;overflow:auto;border:1px solid #1f2937;border-radius:8px;padding:4px 8px;margin-top:6px}}
.st-devs label{{display:flex;gap:8px;align-items:center;padding:3px 0;font-size:12.5px}}
</style></head><body><div class="wrap">
<div class="hdr"><div style="display:flex;align-items:center">{logo_html}<div><h1 style="margin:0;font-size:20px">{_html.escape(brand_name)}</h1><div class="muted" id="st-sub">{_html.escape(brand_sub)}</div></div></div><div class="muted"><span id="st-upd-lbl">Updated</span> <span id="st-upd-ts" data-ts="{int(time.time())}">{_html.escape(now_str)}</span></div></div>
<div class="banner"><span id="st-banner" data-state="{state}" data-off-cnt="{len(offline) + kuma_down}">{"✓" if state == "ok" else ("⚠" if state == "off" else "…")} {_html.escape(banner_txt)}</span><span id="st-online-cnt" style="font-size:13px;opacity:.92">{len(online)} / {len(nodes)} Online</span></div>
<div class="card"><h3 id="st-hdr-infra" style="margin:0 0 8px;font-size:14px">Monitored Infrastructure (30-Day History)</h3>{"".join(svc_rows) or '<div class="muted" id="st-no-dev">No devices discovered yet.</div>'}</div>
{kuma_html}
<div class="card"><h3 id="st-hdr-maint" style="margin:0 0 8px;font-size:14px">Planned Maintenance Windows</h3>{maint_html}</div>
</div>
<button type="button" id="st-gear" title="Status page settings (Admin PIN)" aria-label="Status page settings">⚙</button>
<div id="st-ov" role="dialog" aria-modal="true"><div class="st-ov-box"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><b id="st-ov-title">Status page settings</b><button type="button" id="st-ov-close" aria-label="Close">✕</button></div><div class="st-ov-body"></div></div></div>
<script src="/modules/core/lannoc-i18n.js"></script>
<script src="/lang/lannoc-i18n-en.js"></script>
<script>
(function(){{
  // "Updated" in the viewer's own time zone and date style (Settings > My preferences), not server UTC.
  try {{
    var u = document.getElementById("st-upd-ts");
    if (u && window.LanMapI18n && window.LanMapI18n.formatDateTime) u.textContent = window.LanMapI18n.formatDateTime(Number(u.dataset.ts));
  }} catch(e) {{}}
}})();
(function(){{
  try {{
    var l = (localStorage.getItem("lanmap_lang_v1") || "en").toLowerCase();
    if (l && l !== "en" && /^[a-z]{{2}}$/.test(l)) {{
      var s = document.createElement("script");
      s.src = "/lang/lannoc-i18n-" + l + ".js";
      s.onload = function() {{
        try {{
          window.LanMapI18n && window.LanMapI18n.setLang && window.LanMapI18n.setLang(l, {{ silent: true }});
          var tr = function(k, fb){{ return (window.LanMapI18n && window.LanMapI18n.t) ? window.LanMapI18n.t("ui." + k, fb) : fb; }};
          var onTxt = tr("v56OnlineLbl", "Online");
          var offTxt = tr("v56OfflineLbl", "Offline");
          var opTxt = tr("v50StOperational", "Operational");
          var sub = document.getElementById("st-sub");
          if (sub && sub.textContent.trim() === "Live Network & Service Status") sub.textContent = tr("v50StSub", "Live Network & Service Status");
          var upd = document.getElementById("st-upd-lbl");
          if (upd) upd.textContent = tr("v50StUpdated", "Updated");
          var cnt = document.getElementById("st-online-cnt");
          if (cnt) cnt.textContent = cnt.textContent.replace("Online", onTxt);
          var b = document.getElementById("st-banner");
          if (b) {{
            if (b.dataset.state === "ok") b.textContent = "✓ " + tr("v50StAllOk", "All Systems Operational");
            else if (b.dataset.state === "unknown") b.textContent = "… " + tr("stNotChecked", "Nothing has been checked yet");
            else b.textContent = "⚠ " + (b.dataset.offCnt || "0") + " " + tr("v50StDevOff", "Device(s) Currently Offline");
          }}
          var hi = document.getElementById("st-hdr-infra");
          if (hi) hi.textContent = tr("v50StInfraHdr", "Monitored Infrastructure (30-Day History)");
          var hm = document.getElementById("st-hdr-maint");
          if (hm) hm.textContent = tr("v50StMaintHdr", "Planned Maintenance Windows");
          var nd = document.getElementById("st-no-dev");
          if (nd) nd.textContent = tr("v50StNoDev", "No devices discovered yet.");
          document.querySelectorAll(".card .muted").forEach(function(el){{
            if (el.textContent.trim() === "No active maintenance windows.") el.textContent = tr("v50StNoMaint", "No active maintenance windows.");
          }});
          document.querySelectorAll(".pill.ok").forEach(function(el){{
            var tx = el.textContent.trim();
            if (tx === "Operational") el.textContent = opTxt;
            else if (tx === "Online") el.textContent = onTxt;
          }});
          document.querySelectorAll(".pill.bad").forEach(function(el){{ if (el.textContent.trim() === "Offline") el.textContent = offTxt; }});
          document.querySelectorAll(".pill.warn").forEach(function(el){{ if (el.textContent.trim() === "Maintenance window") el.textContent = tr("v74UpcMaint", "Maintenance window"); }});
          document.querySelectorAll(".st-now").forEach(function(el){{ el.textContent = tr("stNow", "Now"); }});
          document.querySelectorAll(".st-all").forEach(function(el){{ el.textContent = tr("stAllDevices", "All devices"); }});
          document.querySelectorAll(".pill.unk").forEach(function(el){{ el.textContent = tr("v69StUnknown", "Unknown"); }});
        }} catch(e) {{}}
      }};
      document.head.appendChild(s);
    }}
  }} catch(e) {{}}
}})();
</script>
<script>""" + _STATUS_SETTINGS_JS + """</script></body></html>"""


# ── 6. Quarantine list ───────────────────────────────────────────────────────
# A list of devices to keep an eye on. Nothing here blocks them on a router or switch.

_QUARANTINE_LOCK = threading.Lock()


def _quarantine_path(data_dir: Path) -> Path:
    return Path(data_dir) / "v50_quarantine.json"


def list_quarantined(data_dir: Path) -> list[dict[str, Any]]:
    arr = read_json(_quarantine_path(data_dir), [])
    return [x for x in arr if isinstance(x, dict)] if isinstance(arr, list) else []


def _ip_or_mac(target: str) -> tuple[str, str]:
    raw = str(target or "").strip()
    try:
        return str(ipaddress.ip_address(raw)), ""
    except ValueError:
        pass
    if re.fullmatch(r"([0-9a-fA-F]{2}[:-]?){5}[0-9a-fA-F]{2}", raw):
        digits = re.sub(r"[^0-9a-f]", "", raw.lower())
        return "", ":".join(digits[i:i + 2] for i in range(0, 12, 2))
    raise KeyedError("errIpOrMac", "Enter an IP address or a MAC address.")


def quarantine_host(saved: dict[str, Any], data_dir: Path, ip: str = "", mac: str = "", reason: str = "", release: bool = False, target: str = "") -> dict[str, Any]:
    del saved
    ip_s, mac_s = _ip_or_mac(target or ip or mac)
    with _QUARANTINE_LOCK:
        arr = [x for x in list_quarantined(data_dir) if not ((ip_s and x.get("ip") == ip_s) or (mac_s and x.get("mac") == mac_s))]
        res: dict[str, Any] = {"ok": True, "action": "released"}
        if not release:
            if len(arr) >= 200:
                raise list_full(200)
            rec = {"id": "q_" + secrets.token_hex(4), "ip": ip_s, "mac": mac_s, "reason": str(reason or "").strip()[:160], "createdAt": now_iso()}
            arr.insert(0, rec)
            res = {"ok": True, "action": "quarantined", "blocked": False, "record": rec}
        write_json(_quarantine_path(data_dir), arr)
    return {**res, "quarantined": arr}


# ── 8. Hardware Lifecycle & 3-Year Replacement Forecast ──────────────────────

def build_tco_forecast(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    """What the devices in the asset register cost to replace, in the year their warranty ends. One that has ended counts now."""
    from lannoc_asset_register import list_assets
    del saved
    cur_year = _dt.datetime.now().year
    years = {cur_year + i: 0.0 for i in range(3)}
    rows, undated = [], []
    for a in list_assets(topology)["assets"]:
        if a["cost"] <= 0 and not a["warrantyEnd"]:
            continue
        m = re.match(r"(20\d{2})", a["warrantyEnd"])
        if not m:
            undated.append(a)
            continue
        yr = max(cur_year, int(m.group(1)))
        if yr in years:
            years[yr] = round(years[yr] + a["cost"], 2)
        rows.append({"nodeId": a["id"], "name": a["label"], "eol": a["warrantyEnd"], "cost": a["cost"], "serial": a["serial"]})

    rows.sort(key=lambda x: x["eol"])
    return {
        "ok": True,
        "total3YearEur": round(sum(years.values()), 2),
        "assetCount": len(rows) + len(undated),
        "undatedCount": len(undated),
        "undatedEur": round(sum(a["cost"] for a in undated), 2),
        "byYear": [{"year": y, "eur": years[y]} for y in sorted(years)],
        "items": rows[:20],
    }


# ============================================================================
# Z9 Control Center v5.1 — Phase 10 Deeper Local AI / Self-Hosted Ollama Integration (100% Local & Optional):
#   1. AI Triage, Summary & Decision Node for Visual Automation Flows (act_ai_analyze)
#   2. Natural-Language Flow Builder ("Describe a Flow -> Auto-Build Canvas")
#   3. AI-Enhanced Executive NOC Report Narrative (in user's selected UI language)
#   4. AI Incident Write-Up & Client-Ready Incident Report Authoring (Opt-In, MD + Branded PDF + Ticket Push)
#   5. AI-Assisted Data Import Column Mapping & Fuzzy Device / CMDB Matching
#   6. AI Config-Drift Diff & CVE Remediation Explainer
#   7. Natural-Language Topology Map Filter & Log Search
# ============================================================================

_V51_DATA_DIR: Path | None = None


def set_v51_data_dir(data_dir: Path) -> None:
    global _V51_DATA_DIR
    _V51_DATA_DIR = Path(data_dir)


def _resolve_v51_data_dir() -> Path | None:
    if _V51_DATA_DIR is not None:
        return _V51_DATA_DIR
    for cand in (os.environ.get("DATA_DIR"), os.environ.get("LANMAP_DATA_DIR"), "/data", str(Path(__file__).resolve().parents[2] / "data")):
        if cand and (Path(cand) / "v45_ai_copilot.json").is_file():
            return Path(cand)
    return None


def _ai_cfg(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v45Ai")
    cfg = dict(raw) if isinstance(raw, dict) else {}
    # Primary source of truth: v45_ai_copilot.json managed by Settings -> Local AI & Copilot
    ddir = _resolve_v51_data_dir()
    if ddir is not None:
        try:
            from lannoc_local_ai import get_ai_config
            v45 = (get_ai_config(ddir, redact=False) or {}).get("config") or {}
            if isinstance(v45, dict) and (v45.get("enabled") or v45.get("baseUrl")):
                cfg = {**cfg, **v45}
        except Exception:
            pass
    endpoint = str(cfg.get("baseUrl") or cfg.get("endpoint") or "http://localhost:11434").strip().rstrip("/")
    mode = str(cfg.get("provider") or cfg.get("mode") or "ollama").strip().lower()
    return {
        "enabled": bool(cfg.get("enabled", False)),
        "endpoint": endpoint,
        "model": str(cfg.get("model") or "llama3.2").strip(),
        "apiKey": str(cfg.get("apiKey") or "").strip(),
        "mode": mode,
        "systemPrompt": str(cfg.get("systemPrompt") or ""),
        "responseLanguage": str(cfg.get("responseLanguage") or "auto").strip().lower(),
    }


def get_v51_ai_options(saved: dict[str, Any]) -> dict[str, Any]:
    raw = (saved or {}).get("v51AiOpts")
    cfg = raw if isinstance(raw, dict) else {}
    base = _ai_cfg(saved)
    return {
        "ok": True,
        "aiConfigured": bool(base["enabled"] and base["endpoint"]),
        "model": base["model"],
        "includeInExecReports": bool(cfg.get("includeInExecReports", True)),
        "enableFlowTriage": bool(cfg.get("enableFlowTriage", True)),
        "defaultLang": str(cfg.get("defaultLang") or "en"),
    }


def save_v51_ai_options(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    cur = (saved or {}).get("v51AiOpts")
    cfg = dict(cur) if isinstance(cur, dict) else {}
    for k in ("includeInExecReports", "enableFlowTriage"):
        if k in body:
            cfg[k] = bool(body.get(k))
    if "defaultLang" in body:
        cfg["defaultLang"] = str(body.get("defaultLang") or "en").strip()[:8]
    saved["v51AiOpts"] = cfg
    return get_v51_ai_options(saved)


def _ai_effective_lang(saved: dict[str, Any], lang: str = "") -> str:
    """The language an AI answer is written in, by the same rule as the Copilot chat: a fixed AI Response Language
    in Settings wins; on Auto, the language the request sent (the screen's current language), then the saved one."""
    fixed = _ai_cfg(saved)["responseLanguage"]
    if fixed not in ("", "auto"):
        return fixed
    ui = ((saved or {}).get("uiPreferences") or {}) if isinstance(saved, dict) else {}
    return str(lang or (ui.get("lang") if isinstance(ui, dict) else "") or "en").strip().lower()[:8]


class _NoAnswer(str):
    """Where an answer would come from ("fallback_…"), with the reason why there is none."""
    why: KeyedError | None = None


def _no_answer(source: str, why: KeyedError | None = None) -> _NoAnswer:
    s = _NoAnswer(source)
    s.why = why
    return s


def _ai_error(source: str) -> dict[str, Any]:
    """{"aiError": reason} for the page when the model was asked and gave nothing usable."""
    why = getattr(source, "why", None)
    return {"aiError": why.refusal()} if why else {}


def _call_local_llm(saved: dict[str, Any], system_prompt: str, user_prompt: str, timeout: int = 120, lang: str = "") -> tuple[str, str]:
    """Asks the local AI. Returns (text, source); without an answer the text is "" and the source says why (_NoAnswer).
    lang: the language the request asked for."""
    cfg = _ai_cfg(saved)
    if not cfg["enabled"]:
        return "", _no_answer("fallback_disabled")
    try:
        from lannoc_local_ai import ask_model, with_role
        from lannoc_local_ai import resolve_ai_language_instruction
        li = resolve_ai_language_instruction(_ai_effective_lang(saved, lang))
        system_prompt = with_role(system_prompt, cfg)
        if li and li not in system_prompt:
            system_prompt = f"{system_prompt}\n{li}"
        text = ask_model({"provider": cfg["mode"], "baseUrl": cfg["endpoint"], "model": cfg["model"], "apiKey": cfg["apiKey"]},
                         [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}], timeout=timeout)
        return text, f"{cfg['mode']}:{cfg['model']}"
    except Exception as exc:  # a flow or a report goes on without the AI, and says why
        why = exc if isinstance(exc, KeyedError) else KeyedError("v64AiFailed", f"The AI did not answer: {exc}", {"detail": str(exc)})
        print(f"[ai] {why}", flush=True)
        return "", _no_answer("fallback_unreachable", why)


# ── 1. AI Triage, Summary & Decision Node for Flows ──────────────────────────

def _severity_said(answer: str) -> str:
    """The first severity an answer names. "Not critical" is none, and a list of all three only repeats the question."""
    low = re.sub(r"critical\W+(?:or\W+)?warn(?:ing)?\W+(?:or\W+)?ignore\b", " ", answer.lower())
    low = re.sub(r"\b(?:not|non|no|isn't|never|nothing)\b[\s-]+(?:\w+\s+){0,2}?critical\b", " ", low)
    m = re.search(r"\b(critical|warn|ignore)", low)
    return m.group(1) if m else "warn"


def ai_triage_for_flow(saved: dict[str, Any], text: str, mode: str = "triage", instruction: str = "") -> dict[str, Any]:
    raw = str(text or "").strip()[:3000]
    m = str(mode or "triage").strip().lower()
    sys_p = "You are a concise NOC triage assistant. Reply in plain text without markdown fences."
    if m == "triage":
        user_p = f"{instruction or 'Classify severity as CRITICAL, WARN, or IGNORE and give a 1-sentence reason.'}\n\nInput:\n{raw}"
    elif m == "extract":
        user_p = f"{instruction or 'Extract key host, IP, and issue into a single JSON object.'}\n\nInput:\n{raw}"
    else:
        user_p = f"{instruction or 'Summarize this NOC output into 2 concise sentences for a helpdesk ticket.'}\n\nInput:\n{raw}"

    if m == "triage":
        sys_p += " Start your answer with exactly one of the words CRITICAL, WARN or IGNORE, whatever its language."

    ans, src = _call_local_llm(saved, sys_p, user_p, timeout=90)
    if not ans:  # nothing is guessed: whoever reads the text gets it as it came
        return {"ok": False, "source": src, "mode": m, "severity": "unknown", "branch": "fail", "summary": raw[:600],
                "reason": str(getattr(src, "why", None) or "The local AI is switched off.")}
    severity = _severity_said(ans)
    return {
        "ok": True,
        "source": src,
        "mode": m,
        "severity": severity,
        "branch": "fail" if (m == "triage" and severity == "ignore") else "ok",
        "summary": ans[:600],
    }


# ── 2. Natural-Language Flow Builder ("Describe a Flow -> Auto-Build Canvas") ─

def _layout_flow_nodes(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Compute a clean left-to-right topological DAG layout (no stacked/overlapping nodes)."""
    clean_nodes: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, raw in enumerate(nodes or []):
        if not isinstance(raw, dict):
            continue
        nid = str(raw.get("id") or f"n{idx + 1}").strip() or f"n{idx + 1}"
        if nid in seen_ids:
            nid = f"{nid}_{idx + 1}"
        seen_ids.add(nid)
        n = dict(raw)
        n["id"] = nid
        if not isinstance(n.get("cfg"), dict):
            n["cfg"] = {}
        clean_nodes.append(n)

    if not clean_nodes:
        return clean_nodes, []

    node_order = {n["id"]: i for i, n in enumerate(clean_nodes)}
    clean_edges: list[dict[str, Any]] = []
    children: dict[str, list[str]] = {n["id"]: [] for n in clean_nodes}
    parents: dict[str, list[str]] = {n["id"]: [] for n in clean_nodes}
    seen_edges: set[tuple[str, str, str]] = set()
    for raw_e in (edges or []):
        if not isinstance(raw_e, dict):
            continue
        u = str(raw_e.get("from") or "").strip()
        v = str(raw_e.get("to") or "").strip()
        br = "fail" if str(raw_e.get("branch") or "ok").strip().lower() == "fail" else "ok"
        if u in node_order and v in node_order and u != v and (u, v, br) not in seen_edges:
            seen_edges.add((u, v, br))
            clean_edges.append({"from": u, "to": v, "branch": br})
            if v not in children[u]:
                children[u].append(v)
            if u not in parents[v]:
                parents[v].append(u)

    # Longest-path topological column assignment (cycle-safe)
    col: dict[str, int] = {}
    roots = [n["id"] for n in clean_nodes if not parents[n["id"]]]
    if not roots:
        roots = [clean_nodes[0]["id"]]

    max_depth = max(0, len(clean_nodes) - 1)
    queue: list[str] = []
    for r in roots:
        col[r] = 0
        queue.append(r)

    while queue:
        u = queue.pop(0)
        cu = col[u]
        for v in children[u]:
            cand = min(cu + 1, max_depth)
            if v not in col or cand > col[v]:
                if cand > cu:
                    col[v] = cand
                    queue.append(v)

    for n in clean_nodes:
        if n["id"] not in col:
            col[n["id"]] = 0

    cols: dict[int, list[dict[str, Any]]] = {}
    for n in clean_nodes:
        cols.setdefault(col[n["id"]], []).append(n)

    max_rows = max((len(v) for v in cols.values()), default=1)
    col_gap = 260
    row_gap = 145
    start_x = 40
    base_y = 120 if max_rows == 1 else 60
    total_h = max(0, (max_rows - 1) * row_gap)

    y_pos: dict[str, float] = {}
    for c in sorted(cols.keys()):
        group = cols[c]

        def _parent_avg_y(node: dict[str, Any]) -> tuple[float, int]:
            ps = [y_pos[p] for p in parents[node["id"]] if p in y_pos]
            if ps:
                return (sum(ps) / len(ps), node_order[node["id"]])
            return (1e9, node_order[node["id"]])

        group.sort(key=_parent_avg_y)

        if c > 0 and any(p in y_pos for n in group for p in parents[n["id"]]):
            # Place each node near its parent's Y, resolve overlaps, then recenter around avg desired Y
            desired_list: list[float] = []
            placed: list[tuple[dict[str, Any], float]] = []
            for idx, n in enumerate(group):
                ps = [y_pos[p] for p in parents[n["id"]] if p in y_pos]
                desired = (sum(ps) / len(ps)) if ps else (base_y + idx * row_gap)
                desired_list.append(desired)
                y_val = desired
                if placed and y_val < placed[-1][1] + row_gap:
                    y_val = placed[-1][1] + row_gap
                placed.append((n, y_val))
            if placed:
                avg_desired = sum(desired_list) / len(desired_list)
                avg_placed = sum(y for _, y in placed) / len(placed)
                shift = avg_desired - avg_placed
                if placed[0][1] + shift < base_y:
                    shift = base_y - placed[0][1]
                placed = [(n, y + shift) for n, y in placed]
            for n, y in placed:
                y_pos[n["id"]] = y
        else:
            col_h = max(0, (len(group) - 1) * row_gap)
            col_start_y = base_y + (total_h - col_h) / 2.0
            for idx, n in enumerate(group):
                y_pos[n["id"]] = col_start_y + idx * row_gap

        for n in group:
            n["x"] = int(start_x + c * col_gap)
            n["y"] = int(round(y_pos[n["id"]]))

    return clean_nodes, clean_edges


def _prompt_time(prompt: str) -> tuple[int, int] | None:
    """The time of day stated in a prompt ("at 7", "18:30", "7:30pm", "klo 6.15") as (hour, minute), or None."""
    low = str(prompt or "").lower()
    m = (re.search(r"\b(?:at|klo|kello)\s*(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm)?\b", low)
         or re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", low)
         or re.search(r"\b(\d{1,2}):(\d{2})()\b", low))
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3) == "pm" and hour < 12:
        hour += 12
    elif m.group(3) == "am" and hour == 12:
        hour = 0
    if hour > 23 or minute > 59:
        return None
    return hour, minute


# Every block of the page and the settings that it reads (the list in lannoc-automation.js; a test compares the two).
FLOW_BLOCKS: dict[str, tuple[str, ...]] = {
    "trigger_offline": ("target", "offlineMin"), "trigger_latency": ("target", "ms"), "trigger_cron": ("cron",), "trigger_spot_price": ("centsKwh",),
    "trigger_presence": ("target", "event"), "trigger_ups_battery": ("thresholdPct",), "trigger_ssl_expiry": ("daysLeft",), "trigger_webhook": (),
    "trigger_rmm_endpoint": ("agentId", "condition", "serviceName"), "trigger_snmp_trap": ("oidPrefix", "source", "minSeverity", "contains"),
    "trigger_win_event": ("agentId", "logName", "eventId", "level", "contains"),
    "pull_itglue": ("resource", "filter"), "pull_cmdb": ("provider",), "pull_rmm": (), "pull_tickets": (),
    "logic_if": ("field", "op", "value", "negate"), "logic_and_or": ("mode", "negate", "rules"), "logic_maint": ("target",), "logic_time_window": ("startHHMM", "endHHMM"),
    "logic_delay": ("delaySec",), "logic_ping": ("host", "port"), "logic_http_check": ("url", "expectStatus"), "logic_map_fields": ("mapSubject", "mapBody"),
    "logic_circuit_breaker": ("maxPerHour", "cooldownSec"), "logic_approval": ("prompt",), "logic_rmm_wait": ("agentId", "serviceName", "timeoutSec"),
    "act_bash_ssh": ("host", "user", "port", "keyId", "script", "maxRuntimeSec"), "act_powershell": ("psMode", "host", "user", "port", "keyId", "script", "maxRuntimeSec"), "act_ansible": ("playbook", "limit", "maxRuntimeSec"),
    "act_rmm_script": ("agentId", "shell", "script"), "rmm_check_disk": ("agentId", "drive", "min_free_pct"), "rmm_clear_temp": ("agentId", "older_than_days"),
    "rmm_restart_service": ("agentId", "service_name", "wait_seconds"), "rmm_branch": ("field", "op", "value"), "rmm_open_ticket": ("subject", "priority"),
    "act_semaphore": ("templateId",), "act_plug": ("plug", "offSec"), "act_docker": ("container",), "act_proxmox": ("vmid",), "act_wol": ("mac",),
    "act_http_webhook": ("url", "method", "body"), "act_ticket": ("subject", "priority", "description"), "act_postmortem": ("title", "durationMin"),
    "act_itglue_sync": (), "act_cmdb_sync": (), "act_jsm_assets_sync": (), "act_ai_analyze": ("mode", "instruction", "input"),
    "act_plugin_block": ("pluginId", "blockId", "input"), "act_quarantine": ("target", "reason"), "act_subflow": ("flowId",),
    "notify_alert": ("message",), "act_email": ("to", "subject", "body"), "notify_audio": ("kind", "message"),
}
_ENDPOINT_CONDITIONS = ("agent_offline", "service_down", "disk_full", "cpu_high")
_BLOCK_HINTS = (
    "trigger_offline: a device on the network is offline, down or does not answer. trigger_rmm_endpoint: only for an endpoint (a computer with the Z9 agent) or a service on it. "
    "For an event that no trigger names, such as a failed backup, use trigger_webhook. act_plug: restart a device through its smart plug; offSec is how long it has no power, 10 unless stated. "
    "act_bash_ssh: a command on another computer over SSH. notify_alert: a notification or push message; act_email only when the user asks for an email. act_ticket: open a ticket. "
    'trigger_presence event: "arrived" or "departed". trigger_rmm_endpoint condition: "agent_offline", "service_down", "disk_full" or "cpu_high"; an empty agentId means any endpoint. '
    'logic_if and rmm_branch op: "==", "!=", "contains", ">", "<"; field: "prev.output" or "exit_code". logic_and_or mode: "AND" or "OR"; rules: [{"field","op","value"}]. '
    'act_ai_analyze mode: "triage", "extract" or "summarize". priority: "low", "medium", "high" or "critical". '
    "pull_itglue and pull_cmdb read nothing yet, and act_quarantine only adds to a list: use them only when asked by name. "
)


# Settings that name something of this network. A model cannot know them.
_NAMED_SETTINGS = ("target", "host", "url", "limit", "source", "plug", "to", "agentId", "keyId", "user", "playbook", "container", "vmid", "templateId",
                   "flowId", "pluginId", "blockId", "serviceName", "service_name")


def _only_what_was_said(cfg: dict[str, Any], prompt: str) -> dict[str, Any]:
    """Leaves empty what the description does not say: addresses, names and IDs that the model made up."""
    low, out = prompt.lower(), dict(cfg)
    for k, v in cfg.items():
        said = str(v or "").strip().lower()
        if k == "mac":
            if not (re.fullmatch(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", said) and said in low):
                out[k] = ""
        elif k in _NAMED_SETTINGS and said:
            name = (urllib.parse.urlsplit(said).hostname or said) if k == "url" else re.sub(r"\.ya?ml$", "", said)
            if name not in low:
                out[k] = ""
    return out


def _flow_from_answer(answer: str, prompt: str) -> tuple[dict[str, Any] | None, str]:
    """(flow, "") or (None, what is wrong with the answer)."""
    m = re.search(r"\{.*\}", answer, re.S)
    try:
        flow = json.loads(m.group(0)) if m else None
    except ValueError:
        flow = None
    nodes = flow.get("nodes") if isinstance(flow, dict) else None
    if not isinstance(nodes, list) or not nodes or not all(isinstance(n, dict) for n in nodes):
        return None, "The answer was not the JSON object that was asked for."
    unknown = sorted({str(n.get("type")) for n in nodes if n.get("type") not in FLOW_BLOCKS})
    if unknown:
        return None, f"These types do not exist: {', '.join(unknown)}. Use only the allowed types."
    for n in nodes:
        cfg = n["cfg"] = _only_what_was_said(n["cfg"], prompt) if isinstance(n.get("cfg"), dict) else {}
        if n["type"] == "trigger_rmm_endpoint" and cfg.get("condition") not in _ENDPOINT_CONDITIONS:
            return None, f"trigger_rmm_endpoint has no condition {cfg.get('condition')}. Use one of {', '.join(_ENDPOINT_CONDITIONS)}, or trigger_webhook."
        if n["type"] == "act_plug" and (to_float(cfg.get("offSec")) or 0) < 2:
            cfg["offSec"] = 10
    return flow, ""


_PROMPT_DAYS = (("weekday", "1-5"), ("arkipäiv", "1-5"), ("arkisin", "1-5"), ("weekend", "6,0"), ("viikonlop", "6,0"),
                ("monday", "1"), ("maanantai", "1"), ("tuesday", "2"), ("tiistai", "2"), ("wednesday", "3"), ("keskiviikko", "3"),
                ("thursday", "4"), ("torstai", "4"), ("friday", "5"), ("perjantai", "5"), ("saturday", "6"), ("lauantai", "6"),
                ("sunday", "0"), ("sunnuntai", "0"))


def _prompt_has_schedule(prompt: str) -> bool:
    low = str(prompt or "").lower()
    return bool(_prompt_time(low) or _prompt_names_days(low))


def _prompt_names_days(low: str) -> bool:
    """"every day", "nightly", "arkisin": not "every device" or "a device that …" ("laite, joka …")."""
    return bool(any(k in low for k, _ in _PROMPT_DAYS)
                or re.search(r"\bevery\s+(?:other\s+)?(?:\d+\s*(?:min|hour|h\b)|minute|hour|day|night|morning|evening|afternoon|week|month)", low)
                or re.search(r"\b(?:cron|daily|nightly|mornings?|hourly|weekly|monthly)\b", low)
                or re.search(r"\b(?:päivittäin|tunneittain|viikoittain|kuukausittain|öisin|aamuisin|iltaisin)\b", low)
                or re.search(r"\bjoka\s+(?:toinen\s+)?(?:päivä|yö|aamu|ilta|tunti|viikko|kuukausi|minuutti)", low))


def _cron_from_prompt(prompt: str) -> str:
    """A cron from the prompt: "every N minutes", "hourly", or a time of day (08:00 if none) on the days it names
    (weekdays, weekends, a day name, "monthly" = the 1st, "weekly" = Monday)."""
    low = str(prompt or "").lower()
    m = re.search(r"\bevery\s+(\d+)\s*min", low)
    if m and 1 <= int(m.group(1)) <= 59:
        return f"*/{int(m.group(1))} * * * *"
    if "hourly" in low or "every hour" in low:
        return "0 * * * *"
    hour, minute = _prompt_time(low) or (8, 0)
    dow = next((v for k, v in _PROMPT_DAYS if k in low), "*")
    dom = "1" if ("monthly" in low or "every month" in low) else "*"
    if dow == "*" and dom == "*" and "weekly" in low:
        dow = "1"
    return f"{minute} {hour} {dom} * {dow}"


def _cron_with_prompt_time(expr: str, prompt: str) -> str:
    """Small models get the hour or minute wrong now and then ("18:30" -> "30 17"). When the prompt states a time and the
    model's minute and hour are plain numbers, the prompt's time is used; the model's days, months and weekdays stay."""
    t = _prompt_time(prompt)
    parts = expr.split()
    if not t or len(parts) != 5 or not (parts[0].isdigit() and parts[1].isdigit()):
        return expr
    return " ".join([str(t[1]), str(t[0])] + parts[2:])


def generate_flow_from_prompt(saved: dict[str, Any], prompt: str, lang: str = "") -> dict[str, Any]:
    p = str(prompt or "").strip()
    if not p:
        raise ValueError("Describe the automation flow you want to build")
    sys_p = (
        "You build Z9 Control Center visual automation flows as strict JSON ONLY: "
        '{"name":"...","nodes":[{"id":"n1","type":"...","label":"...","x":40,"y":120,"cfg":{}}],"edges":[{"from":"n1","to":"n2","branch":"ok"}]}. '
        "An edge has the branch \"ok\" or \"fail\" of the block it leaves. The only allowed types, each with the settings of its cfg: "
        + ", ".join(f"{k} {{{','.join(v)}}}" for k, v in FLOW_BLOCKS.items()) + ". "
        "trigger_cron: standard 5-field cron syntax \"minute hour day-of-month month day-of-week\", no seconds field; times are the user's local 24-hour time exactly as written, never convert time zones; e.g. \"15 3 1 * *\" = 03:15 on the 1st of every month. "
        + _BLOCK_HINTS +
        "Never make up an address, a host name, an ID or a file name: leave a setting that the user did not state empty (\"\")."
    )
    ask = f"Build a Z9 Control Center flow for: {p}"
    # The first answer after a pause takes long: the server loads the model first.
    ans, src = _call_local_llm(saved, sys_p, ask, timeout=90, lang=lang)
    flow_obj, wrong = _flow_from_answer(ans, p) if ans else (None, "")
    if wrong:  # small models invent a block name now and then: one more try, told what was wrong
        again, src2 = _call_local_llm(saved, sys_p, f"{ask}\n\nYour last answer could not be used. {wrong}\nLast answer:\n{ans[:4000]}", timeout=90, lang=lang)
        flow_obj = _flow_from_answer(again, p)[0] if again else None
        src = src2 if flow_obj else _no_answer("fallback_invalid_answer", KeyedError("aiErrBadFlow", "The AI did not give a usable flow."))  # the model answered, but not with a usable flow: say so, not the model's name

    if not flow_obj:
        # Without a model: whole words of the description decide, in English and Finnish. What it does not state stays empty.
        low = p.lower()
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []

        def _add(nt: str, lbl: str, cfg: dict[str, Any]) -> None:
            nid = f"n{len(nodes) + 1}"
            if nodes:
                edges.append({"from": nodes[-1]["id"], "to": nid, "branch": "ok"})
            nodes.append({"id": nid, "type": nt, "label": lbl, "x": 30 + 240 * len(nodes), "y": 120, "cfg": cfg})

        def _has(words: str) -> bool:
            return bool(re.search(rf"\b(?:{words})\b", low))

        ip = next(iter(re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", p)), "")
        days = _prompt_names_days(low)
        if _has(r"spot|electricity prices?|power prices?|kwh|pörssisähkö\w*|sähkön hin\w*"):
            _add("trigger_spot_price", "Spot-Price Spike", {"centsKwh": 25})
        elif days:
            _add("trigger_cron", "Scheduled Trigger", {"cron": _cron_from_prompt(p)})
        elif _has(r"ups|batter(?:y|ies)|akku|akun"):
            _add("trigger_ups_battery", "UPS Low Battery", {"thresholdPct": 20})
        elif _has(r"ssl|tls|cert(?:ificate)?s?|varmen\w*|varmenteet|sertifikaat\w*"):
            _add("trigger_ssl_expiry", "SSL / Cipher Alert", {"daysLeft": 14})
        elif _has(r"disk (?:is |gets |runs )?(?:almost )?full|low disk(?: space)?|levy (?:on |tulee )?(?:melkein )?täynnä"):
            _add("trigger_rmm_endpoint", "RMM Endpoint Alert", {"agentId": "", "condition": "disk_full", "serviceName": ""})
        elif _has(r"latency|slow|viive\w*|hidas\w*"):
            _add("trigger_latency", "High Latency", {"target": ip, "ms": 150})
        elif _has(r"offline|down|unreachable|stops? (?:answering|responding)|does(?: not|n't) (?:answer|respond)|alhaalla|sammuu|ei vastaa|lakkaa vastaamasta|katoaa verkosta"):
            _add("trigger_offline", "Device Offline", {"target": ip, "offlineMin": 2})
        elif _has(r"presence|arrives?|comes? home|gets? home|leaves?(?: home)?|departs?|saapuu|tulee kotiin|lähtee(?: kotoa)?"):
            _add("trigger_presence", "Presence Event", {"target": "", "event": "departed" if _has(r"leaves?|departs?|lähtee") else "arrived"})
        elif _has(r"snmp"):
            _add("trigger_snmp_trap", "SNMP Trap Received", {"oidPrefix": "", "source": ip, "minSeverity": "warn", "contains": ""})
        elif _prompt_has_schedule(p):
            _add("trigger_cron", "Scheduled Trigger", {"cron": _cron_from_prompt(p)})
        else:  # nothing Z9 watches itself: whatever knows of it can call
            _add("trigger_webhook", "Inbound Webhook", {})

        if _has(r"ai|ollama|triage|analy[sz]\w*|tekoäly\w*|analysoi\w*"):
            _add("act_ai_analyze", "AI Triage & Summary", {"mode": "triage", "instruction": "Classify severity and summarize"})
        if _has(r"approv\w*|confirm\w*|hyväksy\w*|vahvist\w*"):
            _add("logic_approval", "Admin Approval Gate", {"prompt": "Approve automated action?"})
        restart = _has(r"restarts?|reboots?|power[- ]?cycles?|cycles?|uudelleenkäynnist\w*|käynnist\w+\b[^.,;]*\buudelleen|uudelleen\b[^.,;]*\bkäynnist\w+")
        if _has(r"wake|wol|wake-on-lan|herätä") or (_has(r"käynnistä") and not restart):
            _add("act_wol", "Wake-on-LAN", {"mac": next(iter(re.findall(r"(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}", low)), "")})
        if _has(r"ansible|playbooks?"):
            _add("act_ansible", "Ansible Playbook", {"playbook": "", "limit": "{{node.ip}}"})
        if _has(r"semaphore|awx|tower"):
            _add("act_semaphore", "Semaphore / AWX", {"templateId": ""})
        if _has(r"sub-?flow|call flow|aliprosessi\w*"):
            _add("act_subflow", "Call Sub-Flow", {"flowId": ""})
        if _has(r"docker|containers?|kontti|kontin"):
            _add("act_docker", "Docker Restart", {"container": ""})
        elif restart and _has(r"proxmox|vms?|virtual machines?|virtuaalikone\w*"):
            _add("act_proxmox", "Proxmox Reboot", {"vmid": ""})
        elif restart and _has(r"services?|palvelu\w*"):
            _add("rmm_restart_service", "Restart OS Service", {"agentId": "", "service_name": "", "wait_seconds": 5})
        elif restart or _has(r"(?:smart )?plugs?|älypistorasia\w*|pistorasia\w*"):
            _add("act_plug", "Smart Plug Cycle", {"plug": "", "offSec": 10})
        if _has(r"quarantin\w*|isolat\w*|block (?:it|the|this|that|unknown|new)|karanteeni\w*|eristä"):
            _add("act_quarantine", "Add to quarantine list", {"target": "{{node.ip}}", "reason": "Automated policy"})
        if _has(r"zendesk|jira|zoho|zammad|tickets?|tiketti\w*|tiketin"):
            _add("act_ticket", "Create Helpdesk Ticket", {"subject": p[:80], "priority": "high", "description": "{{prev.output}}"})
        if _has(r"post-?mortem|incident report|vikaraportti|tapausraportti"):
            _add("act_postmortem", "Generate Post-Mortem", {"title": "", "durationMin": 15})
        if _has(r"e-?mails?|sähköposti\w*"):
            _add("act_email", "Send Email", {"to": next(iter(re.findall(r"[\w.+-]+@[\w-]+\.[\w.-]*\w", p)), ""), "subject": p[:80], "body": "{{prev.output}}"})
        if _has(r"chimes?|voice|tts|audio|speak|announce|ääni\w*|kuuluta"):
            _add("notify_audio", "Audio Chime / TTS", {"kind": "alert", "message": "{{prev.output}}"})
        if _has(r"alert|notify|notification|tell me|ilmoit\w*|hälyt\w*") or len(nodes) < 2:
            _add("notify_alert", "Routed Alert", {"message": p[:120]})

        flow_obj = {"name": p[:60], "nodes": nodes, "edges": edges}

    for node in flow_obj.get("nodes") or []:
        if isinstance(node, dict) and node.get("type") == "trigger_cron":
            cfg = node.get("cfg") if isinstance(node.get("cfg"), dict) else {}
            expr = _cron_with_prompt_time(_cron_expr(cfg), p) or _cron_from_prompt(p)
            node["cfg"] = {**{k: v for k, v in cfg.items() if k not in ("schedule", "cronExpression", "expression")}, "cron": expr}
    norm_nodes, norm_edges = _layout_flow_nodes(flow_obj.get("nodes") or [], flow_obj.get("edges") or [])
    flow_obj["nodes"] = norm_nodes
    flow_obj["edges"] = norm_edges
    flow_obj["id"] = "flow_" + secrets.token_hex(4)
    flow_obj["enabled"] = False  # a draft: somebody looks at it and fills in what is missing, then turns it on
    return {"ok": True, "source": src, **_ai_error(src), "flow": flow_obj}


# ── 3. AI-Enhanced Executive NOC Report Narrative ────────────────────────────

def _is_down(node: dict[str, Any]) -> bool:
    """Known to be offline. A device that was never checked is neither online nor offline."""
    return not is_node_online(node) and (node.get("online") is False or str(node.get("status") or "").lower() == "offline")


def generate_ai_exec_summary(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, lang: str = "") -> dict[str, Any]:
    lang = _ai_effective_lang(saved, lang)
    nodes = (topology or {}).get("nodes") or []
    online = sum(1 for n in nodes if is_node_online(n))
    offline = [str(n.get("label") or first_node_ip(n) or n.get("id")) for n in nodes if _is_down(n)]
    watts = 0.0
    try:
        from lannoc_automation import build_power_cost_summary
        from lannoc_racks import load_rack_cabinets
        pc = build_power_cost_summary(saved, topology, cabinets=load_rack_cabinets(data_dir))
        watts = float(pc.get("totalWatts") or 0.0)
    except Exception:
        pass
    facts = f"Total devices: {len(nodes)}, Online: {online}, Offline ({len(offline)}): {', '.join(offline[:8]) or 'none'}"
    unknown = len(nodes) - online - len(offline)
    facts += (f", Not checked: {unknown}" if unknown > 0 else "") + (f", Estimated Rack Load: {watts:g}W." if watts > 0 else ".")
    sys_p = f"You are a senior Network Operations Director. Write a concise executive NOC summary in language '{lang}' with 3 short sections: Health Overview, Top Risks, and Recommended Actions. Use only the facts you are given and make nothing up."
    ans, src = _call_local_llm(saved, sys_p, facts, timeout=90, lang=lang)
    if not ans:
        ans = "\n".join([
            f"Devices: {len(nodes)}. Online: {online}. Offline: {len(offline)}." + (f" Not checked: {unknown}." if unknown > 0 else ""),
            *([f"Offline now: {', '.join(offline[:20])}{' …' if len(offline) > 20 else ''}"] if offline else []),
            *([f"Power use of the racks: {watts:g} W"] if watts > 0 else []),
        ])
    return {"ok": True, "source": src, **_ai_error(src), "lang": lang, "facts": facts, "narrative": ans,
            "counts": {"total": len(nodes), "online": online, "offline": len(offline), "unknown": unknown, "offlineNames": offline[:20], "watts": watts},
            "generatedAt": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}


# ── 4. AI Incident Write-Up & Full Client-Ready Incident Report (Opt-In) ─────

def draft_ai_incident_report(saved: dict[str, Any], topology: dict[str, Any], data_dir: Path, body: dict[str, Any], events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """An incident report from what Z9 knows. events: what was recorded of the device, oldest first ({ts, field, from, to}).
    Without a model the parts nobody has filled in stay empty: a report for a customer must not state what nobody saw."""
    device = str(body.get("device") or body.get("nodeId") or "").strip()[:80]
    if not device:
        raise KeyedError("aiErrDevice", "Enter the device the incident was about.")
    title = str(body.get("title") or "").strip()[:120] or f"Incident report: {device}"
    duration_min = int(number_between("durationMin", body.get("durationMin") or 15, 1, 525600))
    notes = str(body.get("notes") or "").strip()[:1500]
    lang = _ai_effective_lang(saved, str(body.get("lang") or "").strip()[:8])

    nodes = [n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict)]
    node_map = {str(n.get("id")): n for n in nodes}
    matched = next((n for n in nodes if device.lower() in (str(n.get("id") or "").lower(), str(n.get("label") or "").lower(), *node_ips(n))), None) or {}
    dev_ip = first_node_ip(matched) or "-"
    dev_lbl = str(matched.get("label") or device)
    mid = str(matched.get("id") or "")
    joined: list[str] = []
    for e in (topology or {}).get("links") or []:
        ends = [str(e.get("from") or e.get("source") or ""), str(e.get("to") or e.get("target") or "")]
        if mid and mid in ends:
            joined += [x for x in ends if x != mid and x in node_map and x not in joined]
    near = [f"{node_map[x].get('label') or x} ({first_node_ip(node_map[x]) or '-'})" for x in joined[:10]]
    sla_pct = round((duration_min / (30.0 * 24.0 * 60.0)) * 100.0, 4)
    timeline = [f"{e.get('ts')}: {e.get('field')} {e.get('from') + ' -> ' if e.get('from') else ''}{e.get('to')}" for e in events or []]

    sys_p = (
        f"You are a senior SRE/NOC Incident Commander writing in language '{lang}'. "
        "Draft a client-ready Incident Report in Markdown with sections: "
        "1) Summary, 2) Timeline, 3) Impact, 4) Possible causes and follow-ups, 5) Update email to the customer. "
        "Use only the facts below. Do not make up times, causes, actions or a recovery: where a fact is missing, write [to fill in]."
    )
    user_p = (f"Title: {title}\nDevice: {dev_lbl} ({dev_ip})\nDuration: {duration_min} min ({sla_pct}% of 30 days)\n"
              f"Connected directly to it: {', '.join(near) or 'nothing on the map'}\nRecorded events: {'; '.join(timeline) or 'none'}\nNotes: {notes or 'none'}")
    ans, src = _call_local_llm(saved, sys_p, user_p, timeout=90, lang=lang)
    now_txt = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())

    if not ans:
        ans = "\n".join([
            f"# {title}", "",
            f"- Device: {dev_lbl} ({dev_ip})", f"- Duration: {duration_min} min ({sla_pct}% of 30 days)", f"- Written: {now_txt}", "",
            "## 1. Summary", notes or "[to fill in]", "",
            "## 2. Timeline", *([f"- {x}" for x in timeline] or ["[to fill in: Z9 recorded nothing about this device in the last 24 hours]"]), "",
            "## 3. Connected directly to the device", *([f"- {x}" for x in near] or ["- nothing on the map"]), "",
            "## 4. Cause and follow-ups", "[to fill in]",
        ])

    brand_name = "Z9 Control Center"
    logo_html = ""
    try:
        from lannoc_branding import get_branding_config
        br = get_branding_config(saved, data_dir)
        if br.get("enabled") and br.get("applyToReports", True):
            brand_name = br.get("brandName") or "Z9 Control Center"
            if br.get("reportLogoUrl"):
                logo_html = f'<img src="{_html.escape(br["reportLogoUrl"])}" style="max-height:44px;max-width:220px;object-fit:contain;margin-right:12px" />'
    except Exception:
        pass

    html_doc = f"""<!doctype html><html><head><meta charset="utf-8"><title>{_html.escape(title)}</title>
<style>body{{font-family:system-ui,-apple-system,sans-serif;max-width:840px;margin:28px auto;padding:0 18px;color:#0f172a;line-height:1.55}}
.hdr{{display:flex;align-items:center;border-bottom:2px solid #0ea5e9;padding-bottom:10px;margin-bottom:18px}}
pre{{white-space:pre-wrap;background:#f8fafc;border:1px solid #e2e8f0;padding:16px;border-radius:8px;font-family:inherit}}</style></head>
<body><div class="hdr">{logo_html}<div><h1 style="margin:0;font-size:20px">{_html.escape(title)}</h1><div style="color:#64748b;font-size:12px">{_html.escape(brand_name)} · {_html.escape(now_txt)}</div></div></div>
<pre>{_html.escape(ans)}</pre></body></html>"""

    return {
        "ok": True,
        "id": "air_" + secrets.token_hex(4),
        "title": title,
        "device": dev_lbl,
        "ip": dev_ip if matched else "",
        "durationMin": duration_min,
        "slaImpactPct": sla_pct,
        "source": src, **_ai_error(src),
        "markdown": ans,
        "html": html_doc,
        "createdAt": now_txt,
    }


# ── 5. AI-Assisted Data Import Column Mapping & Fuzzy Device Matching ────────

COLUMN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "mac": ("mac", "macaddress", "macaddr", "hwaddr", "ethernet", "physicaladdress"),
    "ip": ("ip", "ips", "ipaddr", "ipaddress", "ipv4", "primaryip", "address"),
    "serial": ("serial", "sn", "serialno", "serialnumber", "servicetag"),
    "vendor": ("vendor", "manufacturer", "make", "brand"),
    "room": ("room", "location", "site", "rack", "floor"),
    "name": ("name", "hostname", "host", "label", "computer", "title", "asset", "device"),
}
IMPORT_ROWS = 50


def _column_map(columns: list[str]) -> dict[str, str]:
    """Which column holds what: whole names first ("Host"), then names with the word in them ("Primary IP"). Each kind once."""
    out: dict[str, str] = {}
    for whole in (True, False):
        for col in columns:
            words = re.findall(r"[a-z0-9]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z][a-z])|(?<=[a-z])(?=[A-Z])", " ", col).lower())
            asked = {"".join(words)} if whole else set(words)
            kind = next((k for k, syns in COLUMN_SYNONYMS.items() if k not in out.values() and asked & set(syns)), "")
            if kind and col not in out:
                out[col] = kind
    return out


def _import_rows(txt: str) -> list[dict[str, Any]]:
    bad = KeyedError("fzErrRows", "Z9 could not read the rows. Paste CSV with a header row, or a JSON list of objects.")
    if txt[:1] in "[{":
        try:
            parsed = json.loads(txt)
        except ValueError:
            raise bad from None
        rows = parsed if isinstance(parsed, list) else [parsed]
    else:
        head = txt.splitlines()[0]
        sep = max(",;\t|", key=head.count)  # a spreadsheet in Finnish or German saves CSV with semicolons
        rows = [{k: v for k, v in r.items() if k} for r in csv.DictReader(io.StringIO(txt), delimiter=sep)]
    rows = [r for r in rows if isinstance(r, dict)]
    if not rows:
        raise bad
    return rows


def ai_fuzzy_match_import(saved: dict[str, Any], topology: dict[str, Any], raw_text: str) -> dict[str, Any]:
    txt = str(raw_text or "").strip().lstrip("\ufeff")
    if not txt:
        raise KeyedError("errFillIn", "Fill in the field first.")
    rows = _import_rows(txt)
    col_map = _column_map(list(dict.fromkeys(str(k) for r in rows for k in r)))
    nodes = [n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict)]
    matches: list[dict[str, Any]] = []
    for row in rows[:IMPORT_ROWS]:
        mapped = {col_map.get(str(k), str(k)): str(v if v is not None else "").strip() for k, v in row.items()}
        r_name, r_ip, r_mac = mapped.get("name", "").lower(), mapped.get("ip", "").split("/")[0], clean_mac(mapped.get("mac"))
        best, node, how = 0.0, None, "none"
        for n in nodes:
            name = str(n.get("label") or n.get("id") or "").strip().lower()
            alike = difflib.SequenceMatcher(None, r_name, name).ratio() if r_name and name else 0.0
            score, why = ((1.0, "mac") if r_mac and r_mac in node_macs(n) else (0.96, "ip") if r_ip and r_ip in node_ips(n)
                          else (round(alike * 0.92, 2), "name") if alike > 0.55 else (0.0, ""))
            if score > best:
                best, node, how = score, n, why
        matches.append({
            "imported": mapped,
            "matchedNodeId": str(node.get("id") or "") if node else "",
            "matchedLabel": str(node.get("label") or node.get("id") or "") if node else "",
            "matchedIp": first_node_ip(node) if node else "",
            "confidencePct": int(round(best * 100)),
            "matchedBy": how,
        })
    return {"ok": True, "columnMap": col_map, "rowCount": len(matches), "total": len(rows), "matches": matches}


# ── 6. AI Config-Drift Diff & CVE Remediation Explainer ──────────────────────

def ai_explain_diff_or_cve(saved: dict[str, Any], content: str, kind: str = "diff", lang: str = "") -> dict[str, Any]:
    raw = str(content or "").strip()[:4000]
    if not raw:
        raise KeyedError("errFillIn", "Fill in the field first.")
    lang = _ai_effective_lang(saved, lang)
    sys_p = f"You are a network security engineer writing in '{lang}'. Explain the security/operational impact of this {kind} in 3 bullets and provide a concise remediation checklist or Ansible/CLI fix."
    ans, src = _call_local_llm(saved, sys_p, raw, timeout=90, lang=lang)
    if not ans:  # only a model can explain it: no ready-made text that looks like an analysis
        raise getattr(src, "why", None) or KeyedError("aiErrOff", "The local AI is not set up or did not answer. Check it in Settings.")
    return {"ok": True, "source": src, "kind": kind, "explanation": ans}


# ── 7. Natural-Language Topology Map Filter & Search ─────────────────────────

_DOWN_WORDS = {"offline", "down", "unreachable", "alhaalla", "poissa"}
_UP_WORDS = {"online", "up", "päällä", "verkossa"}
_FILLER = {"show", "find", "all", "highlight", "the", "a", "an", "device", "devices", "host", "hosts", "node", "nodes", "with", "that", "are", "is", "in", "on",
           "of", "and", "me", "every", "vlan", "näytä", "etsi", "kaikki", "laite", "laitteet", "korosta", "jotka", "ovat", "ja"}
_KINDS = (("switch", "switch"), ("kytki", "switch"), ("router", "router"), ("reitit", "router"), ("tukiasem", "ap"), ("palveli", "server"), ("server", "server"),
          ("camera", "camera"), ("kamera", "camera"), ("printer", "printer"), ("tulosti", "printer"))


def _word_fits(word: str, hay: str, tokens: set[str]) -> bool:
    if word in tokens:
        return True
    forms = {word, *(word[:-n] for n in (1, 2) if word.endswith("s" if n == 1 else "es")), *(to for start, to in _KINDS if word.startswith(start))}
    return any(f in tokens or (len(f) > 3 and f in hay) for f in forms)


def ai_nl_map_query(saved: dict[str, Any], topology: dict[str, Any], query: str) -> dict[str, Any]:
    q = str(query or "").strip()
    if not q:
        raise KeyedError("errFillIn", "Fill in the field first.")
    nodes = [n for n in (topology or {}).get("nodes") or [] if isinstance(n, dict)]
    low = q.lower().replace("access point", "ap ").replace("pois päältä", "offline")
    vlan_m = re.search(r"vlan\s*(\d+)", low)
    low = re.sub(r"vlan\s*\d+", " ", low)
    words = [w.strip(".-:") for w in re.findall(r"[\w.:-]+", low)]
    want_down, want_up = bool(_DOWN_WORDS & set(words)), bool(_UP_WORDS & set(words))
    ips = {w for w in words if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", w)}
    wanted = [w for w in words if w and w not in _FILLER | _DOWN_WORDS | _UP_WORDS | ips]

    found: list[tuple[dict[str, Any], int]] = []
    for n in nodes:
        if (want_down and not _is_down(n)) or (want_up and not want_down and not is_node_online(n)):
            continue
        if (vlan_m and str(n.get("vlan") or "") != vlan_m.group(1)) or (ips and not ips & set(node_ips(n))):
            continue
        hay = " ".join([*(str(n.get(k) or "") for k in ("id", "label", "vendor", "model", "type", "category", "room", "site", "notes")), *node_ips(n), *node_macs(n)]).lower()
        found.append((n, sum(_word_fits(w, hay, set(re.findall(r"\w+", hay)) | set(hay.split())) for w in wanted)))
    every = [n for n, hits in found if hits == len(wanted)]
    matched = every or [n for n, hits in found if hits]  # no device has all the words: those with some of them
    ids = [str(n.get("id") or "") for n in matched]

    ans, src = _call_local_llm(
        saved,
        "Reply in 1 short sentence summarizing the matched LAN devices.",
        f"Query: {q}\nMatched ({len(ids)}): {', '.join(str(n.get('label') or n.get('id')) for n in matched[:15])}",
        timeout=12,
    ) if ids else ("", "")
    return {"ok": True, "source": src, "query": q, "matchedIds": ids, "count": len(ids), "total": len(nodes), "partly": bool(ids and not every),
            "labels": [str(n.get("label") or n.get("id")) for n in matched[:15]], "summary": ans[:260]}


# ── Feature router handlers (/api/v50/*) ─────────────────────────────────────

def _route_scheduler_status(req: Any) -> None:
    req.send(200, get_scheduler_config(req.settings()))


def _route_approvals_get(req: Any) -> None:
    req.send(200, {"ok": True, "approvals": [{k: v for k, v in a.items() if k != "ctx"} for a in list_approvals(req.data_dir)]})


def _route_workspaces_get(req: Any) -> None:
    req.send(200, list_workspaces(req.settings(), req.data_dir))


def _route_quarantine_get(req: Any) -> None:
    req.send(200, {"ok": True, "quarantined": list_quarantined(req.data_dir)})


def _route_tco_forecast(req: Any) -> None:
    req.send(200, build_tco_forecast(req.settings(), req.topology()))


def _route_scheduler_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: save_scheduler_config(cur, body)))


def _route_scheduler_evaluate(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, evaluate_scheduled_flows(req.settings(), req.topology(), req.data_dir, force_dry=bool(body.get("dryRun", True)), background=True))


def _route_approvals_decide(req: Any) -> None:
    body = req.body(allow_empty=False)
    aid, decision = str(body.get("id") or ""), str(body.get("decision") or "deny")
    saved = req.settings()
    check_approval_flow(saved, req.data_dir, aid, decision)
    res = decide_approval(req.data_dir, aid, decision)
    apr = res["approval"]
    res["approval"] = {k: v for k, v in apr.items() if k != "ctx"}
    yes = apr.get("status") == "approved"
    if not yes and (_is_turned_off(saved, apr) or not any(str(f.get("id")) == str(apr.get("flowId")) for f in list_flows(saved))):
        return req.send(200, res)  # the red connections of a flow that is off or gone lead nowhere
    topology = req.topology()

    def _go_on() -> dict[str, Any]:  # yes goes on along the green connections of the gate, no along the red ones
        return execute_flow(saved, topology, req.data_dir, str(apr.get("flowId")), dry_run=False,
                            initial_ctx={**(apr.get("ctx") or {}), "trigger.reason": f"{'Approved' if yes else 'Denied'} ({apr.get('id')})"},
                            start_after=str(apr.get("nodeId")), start_branch="ok" if yes else "fail")
    try:
        run = result_within(20, _go_on)
        res["resumed"] = {"ok": True, "steps": len(run["trace"]), "trace": run["trace"]} if run else {"ok": True, "running": True}
    except Exception as exc:
        res["resumed"] = {"ok": False, "error": str(exc)}
    req.send(200, res)


def _route_workspaces_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: save_workspace(cur, req.data_dir, body)))


def _route_quarantine_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, quarantine_host(req.settings(), req.data_dir, ip=str(body.get("ip") or ""), mac=str(body.get("mac") or ""),
                                  target=str(body.get("target") or ""), reason=str(body.get("reason") or ""), release=bool(body.get("release", False))))


# ── /api/v41: SSH keys, console scripts, flows, Wake-on-LAN, boot sequences, power cost ──

def _route_ssh_keys_get(req: Any) -> None:
    req.send(200, {"ok": True, "keys": list_ssh_keys(req.data_dir)})


def _route_ssh_keys_generate(req: Any) -> None:
    body = req.body(allow_empty=False)
    meta = generate_ssh_key(req.data_dir, str(body.get("name") or ""))
    req.send(200, {"ok": True, "key": meta, "keys": list_ssh_keys(req.data_dir)})


def _route_ssh_keys_import(req: Any) -> None:
    body = req.body(allow_empty=False)
    meta = import_ssh_key(req.data_dir, str(body.get("name") or ""), str(body.get("privateKey") or ""), str(body.get("publicKey") or ""))
    req.send(200, {"ok": True, "key": meta, "keys": list_ssh_keys(req.data_dir)})


def _route_ssh_keys_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "keys": delete_ssh_key(req.data_dir, str(body.get("id") or ""))})


def _route_console_run(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, run_remote_script(
        req.data_dir,
        host=str(body.get("host") or ""),
        script=str(body.get("script") or ""),
        mode=str(body.get("mode") or "bash_ssh"),
        user=str(body.get("user") or "root"),
        port=int(body.get("port") or 22),
        key_id=str(body.get("keyId") or ""),
        timeout=int(body.get("timeout") or SCRIPT_TIMEOUT_SEC),
    ))


def _route_scripts_get(req: Any) -> None:
    scripts = list_saved_scripts(req.settings())
    if not req.is_admin():  # scripts often hold host names and passwords
        scripts = [{"id": s.get("id"), "name": s.get("name")} for s in scripts]
    req.send(200, {"ok": True, "scripts": scripts})


def _route_scripts_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    item, scripts = req.update_settings(lambda cur: (save_console_script(cur, body), list_saved_scripts(cur)))
    req.send(200, {"ok": True, "script": item, "scripts": scripts})


def _route_scripts_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "scripts": req.update_settings(lambda cur: delete_console_script(cur, str(body.get("id") or "")))})


def _route_flows_get(req: Any) -> None:
    flows = list_flows(req.settings())
    if not req.is_admin():  # blocks hold scripts, addresses and webhook keys; the app and the wallboard need names and triggers
        flows = [{"id": f.get("id"), "name": f.get("name"), "enabled": f.get("enabled", True), "limited": True, "edges": [], "nodes": [
            {"id": n.get("id"), "type": n.get("type"), "label": n.get("label"), "cfg": {k: v for k, v in (n.get("cfg") or {}).items() if k == "cron"}}
            for n in f.get("nodes") or [] if str(n.get("type") or "").startswith("trigger_")]} for f in flows]
    req.send(200, {"ok": True, "flows": flows})


def _route_flows_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    fl, flows = req.update_settings(lambda cur: (save_flow(cur, body), list_flows(cur)))
    req.send(200, {"ok": True, "flow": fl, "flows": flows})


def _route_flows_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "flows": req.update_settings(lambda cur: delete_flow(cur, str(body.get("id") or "")))})


def _route_flows_run(req: Any) -> None:
    body = req.body(allow_empty=False)
    cur = req.settings()
    req.send(200, execute_flow(cur, req.topology(), req.data_dir, str(body.get("id") or ""), dry_run=bool(body.get("dryRun", True))))


def _route_flow_templates(req: Any) -> None:
    req.send(200, {"ok": True, "templates": list_flow_templates()})


def _route_flow_history(req: Any) -> None:
    rows, admin = list_flow_history(req.data_dir), req.is_admin()
    req.send(200, {"ok": True, "history": [r if admin else {k: v for k, v in r.items() if k != "failed"} for r in rows]})


def _route_wol_send(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, send_wol_magic_packet(str(body.get("mac") or ""), str(body.get("broadcast") or "255.255.255.255"), int(body.get("port") or 9)))


def _route_boot_seq_get(req: Any) -> None:
    req.send(200, {"ok": True, "sequences": list_boot_sequences(req.settings())})


def _route_boot_seq_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    seq, seqs = req.update_settings(lambda cur: (save_boot_sequence(cur, body), list_boot_sequences(cur)))
    req.send(200, {"ok": True, "sequence": seq, "sequences": seqs})


def _route_boot_seq_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "sequences": req.update_settings(lambda cur: delete_boot_sequence(cur, str(body.get("id") or "")))})


def _route_boot_seq_run(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, run_boot_sequence(req.settings(), str(body.get("id") or "")))


def _route_power_cost_get(req: Any) -> None:
    from lannoc_racks import load_rack_cabinets
    saved = req.settings()
    raw_rate = req.query("rate")
    rate = number_between("rate", raw_rate, 0.01, 5) if raw_rate else None
    req.send(200, build_power_cost_summary(saved, req.topology(), eur_per_kwh=rate, cabinets=load_rack_cabinets(req.data_dir)))


def _route_power_cost_post(req: Any) -> None:
    from lannoc_racks import load_rack_cabinets
    body = req.body(allow_empty=False)
    raw_r = body.get("rateEurKwh") if body.get("rateEurKwh") is not None else body.get("rate")

    def _mut(cur: dict[str, Any]) -> tuple[float, dict[str, Any]]:
        rate = to_float(raw_r if raw_r is not None else (cur.get("v41PowerRateEur") or 0.15))
        if rate is None:
            raise NumberError("rate", 0.01, 5)
        rate = max(0.01, min(5.0, rate))
        cur["v41PowerRateEur"] = rate
        pcfg = dict(cur.get("v41PowerCfg") or {}) if isinstance(cur.get("v41PowerCfg"), dict) else {}
        if "includeRack" in body:
            pcfg["includeRack"] = bool(body["includeRack"])
        if "extraDevices" in body and isinstance(body["extraDevices"], list):
            pcfg["extraDevices"] = [
                {"label": str(x.get("label") or "").strip()[:60], "watts": round(number_between("watts", x.get("watts"), 0, 1_000_000), 1)}
                for x in body["extraDevices"][:50]
                if isinstance(x, dict) and str(x.get("label") or "").strip() and x.get("watts")
            ]
        cur["v41PowerCfg"] = pcfg
        return rate, dict(cur)
    rate, cur = req.update_settings(_mut)
    req.send(200, build_power_cost_summary(cur, req.topology(), eur_per_kwh=rate, cabinets=load_rack_cabinets(req.data_dir)))


# ── /api/v43: flow webhooks, secrets vault, risers, quick actions, push alerts ──

def _route_flow_webhooks_get(req: Any) -> None:
    saved = req.settings()
    if _without_webhook(saved):  # every new flow gets one
        saved = req.update_settings(lambda cur: ([ensure_flow_webhook(cur, i) for i in _without_webhook(cur)], dict(cur))[1])
    # The secret starts the flow, so it is not for users who only read.
    req.send(200, {"ok": True, **list_flow_webhooks(saved, with_secrets=req.is_admin())})


def _route_flow_webhooks_rotate(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "webhook": req.update_settings(lambda cur: ensure_flow_webhook(cur, _known_flow(cur, body.get("flowId")), rotate=True))})


def _route_flow_webhooks_toggle(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, "webhook": req.update_settings(
        lambda cur: set_flow_webhook_enabled(cur, str(body.get("flowId") or ""), bool(body.get("enabled", True))))})


def _route_flow_webhooks_delete(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, req.update_settings(lambda cur: delete_flow_webhook(cur, str(body.get("flowId") or ""))))


def _route_secrets_config_get(req: Any) -> None:
    cfg = get_secrets_config(req.settings())
    if not req.is_admin():
        cfg.update({"matchingEnvVars": [], "vaultUrl": "", "vaultNamespace": ""})
    req.send(200, {"ok": True, **cfg})


def _route_secrets_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, **req.update_settings(lambda cur: save_secrets_config(cur, body))})


def _route_secrets_test(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, test_secret_ref(req.settings(), str(body.get("ref") or "")))


def _route_risers_get(req: Any) -> None:
    req.send(200, {"ok": True, **list_risers(req.settings(), req.topology())})


def _route_risers_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    topo = req.topology()
    rec, cur = req.update_settings(lambda cur: (save_riser(cur, body, topo), dict(cur)))
    req.send(200, {"ok": True, "riser": rec, **list_risers(cur, topo)})


def _route_risers_delete(req: Any) -> None:
    body = req.body(allow_empty=False)

    def _mut(cur: dict[str, Any]) -> dict[str, Any]:
        delete_riser(cur, str(body.get("id") or ""))
        return dict(cur)
    cur = req.update_settings(_mut)
    req.send(200, {"ok": True, **list_risers(cur, req.topology())})


def _route_quick_actions(req: Any) -> None:
    req.send(200, {"ok": True, **get_quick_actions_snapshot(req.settings(), req.topology())})


def _route_push_config_get(req: Any) -> None:
    req.send(200, {"ok": True, **get_push_config(req.settings())})


def _route_push_config_post(req: Any) -> None:
    body = req.body(allow_empty=False)
    req.send(200, {"ok": True, **req.update_settings(lambda cur: save_push_config(cur, body))})


def _route_push_test(req: Any) -> None:
    body = req.body(allow_empty=True)

    def _mut(cur: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        ev = push_alert_event(
            cur,
            str(body.get("title") or "Z9 Control Center Test Alert"),
            str(body.get("message") or "Push notification pipeline is active."),
            str(body.get("severity") or "info"),
        )
        return ev, get_push_config(cur)
    ev, push = req.update_settings(_mut)
    req.send(200, {"ok": True, "event": ev, "push": push})


# ── /api/v51: AI options, flow builder, executive summary, incident report, fuzzy import, explain, map query ──

def _route_ai_options_get(req: Any) -> None:
    set_v51_data_dir(req.data_dir)
    req.send(200, get_v51_ai_options(req.settings()))


def _route_ai_options_post(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, req.update_settings(lambda cur: save_v51_ai_options(cur, body)))


def _route_ai_build_flow(req: Any) -> None:
    set_v51_data_dir(req.data_dir)
    body = req.body(allow_empty=True)
    req.send(200, generate_flow_from_prompt(req.settings(), str(body.get("prompt") or ""), lang=str(body.get("lang") or "")))


def _route_ai_exec_summary(req: Any) -> None:
    set_v51_data_dir(req.data_dir)
    body = req.body(allow_empty=True)
    cur = req.settings()
    req.send(200, generate_ai_exec_summary(cur, req.topology(), req.data_dir, lang=str(body.get("lang") or "")))


def _device_events(req: Any, topo: dict[str, Any], device: str) -> list[dict[str, Any]]:
    """What was recorded of a device in the last 24 hours, oldest first, at most 12."""
    want = device.strip().lower()
    node = next((n for n in topo.get("nodes") or [] if want and want in (str(n.get("id") or "").lower(), str(n.get("label") or "").lower(), *node_ips(n))), None)
    if node is None:
        return []
    from lannoc_device_history import get_device_history
    since, out = time.time() - 86400, []
    for e in get_device_history(req.data_dir, str(node.get("id")), req.service("history").get_payload())["entries"]:
        try:
            if _dt.datetime.fromisoformat(str(e.get("ts")).replace("Z", "+00:00")).timestamp() >= since:
                out.append(e)
        except ValueError:
            continue
    return out[:12][::-1]


def _route_ai_incident_report(req: Any) -> None:
    body = req.body(allow_empty=True)
    topo = req.topology()
    req.send(200, draft_ai_incident_report(req.settings(), topo, req.data_dir, body, events=_device_events(req, topo, str(body.get("device") or ""))))


def _route_ai_fuzzy_match(req: Any) -> None:
    body = req.body(allow_empty=True)
    cur = req.settings()
    req.send(200, ai_fuzzy_match_import(cur, req.topology(), str(body.get("rawText") or "")))


def _route_ai_explain(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send(200, ai_explain_diff_or_cve(req.settings(), str(body.get("content") or ""), kind=str(body.get("kind") or "diff"), lang=str(body.get("lang") or "")))


def _route_ai_map_query(req: Any) -> None:
    body = req.body(allow_empty=True)
    cur = req.settings()
    req.send(200, ai_nl_map_query(cur, req.topology(), str(body.get("query") or "")))


def _route_flow_webhook(req: Any) -> None:
    """Starts a flow from outside: no sign-in, but the secret of that flow (header, Bearer, ?secret= or in the body)."""
    fid = req.path[len("/api/v41/flows/webhook/"):].strip("/")
    body = req.body(allow_empty=True)
    auth = str(req.headers.get("Authorization") or "")
    bearer = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    secret = str(req.headers.get("X-Webhook-Secret") or "").strip() or bearer or str(req.query("secret")).strip() or str(body.get("secret") or "").strip()
    peer = getattr(req.http, "client_address", None)
    src_ip = caller_address(req.headers, str(peer[0]) if peer else "")
    try:
        topology = req.topology()
        res = result_within(8, lambda: run_flow_webhook(req.settings, req.update_settings, topology, req.data_dir, fid, secret, body, src_ip))
        req.send(200, res or {"ok": True, "flowId": fid, "running": True, "trace": []})  # many callers give up, and call again, after 10 s
    except PermissionError as exc:
        req.send(401, {"ok": False, "error": str(exc)})


ROUTES = [
    ("GET",  "/api/v50/scheduler/status",   _route_scheduler_status,      None),
    ("GET",  "/api/v50/approvals",          _route_approvals_get,         None),
    ("GET",  "/api/v50/workspaces",         _route_workspaces_get,        None),
    ("GET",  "/api/v50/quarantine",         _route_quarantine_get,        None),
    ("GET",  "/api/v50/tco-forecast",       _route_tco_forecast,          None),
    ("POST", "/api/v50/scheduler/config",   _route_scheduler_config_post, None),
    ("POST", "/api/v50/scheduler/evaluate", _route_scheduler_evaluate,    None),
    ("POST", "/api/v50/approvals/decide",   _route_approvals_decide,      None),
    ("POST", "/api/v50/workspaces",         _route_workspaces_post,       None),
    ("POST", "/api/v50/quarantine",         _route_quarantine_post,       None),
    ("GET",  "/api/v41/ssh-keys",           _route_ssh_keys_get,          None),
    ("GET",  "/api/v41/scripts",            _route_scripts_get,           None),
    ("GET",  "/api/v41/flows",              _route_flows_get,             None),
    ("GET",  "/api/v41/flows/templates",    _route_flow_templates,        None),
    ("GET",  "/api/v41/flows/history",      _route_flow_history,          None),
    ("GET",  "/api/v41/boot-seq",           _route_boot_seq_get,          None),
    ("GET",  "/api/v41/power-cost",         _route_power_cost_get,        None),
    ("GET",  "/api/v41/power/cost",         _route_power_cost_get,        None),
    ("POST", "/api/v41/ssh-keys/generate",  _route_ssh_keys_generate,     None),
    ("POST", "/api/v41/ssh-keys/import",    _route_ssh_keys_import,       None),
    ("POST", "/api/v41/ssh-keys/delete",    _route_ssh_keys_delete,       None),
    ("POST", "/api/v41/console/run",        _route_console_run,           None),
    ("POST", "/api/v41/scripts",            _route_scripts_post,          None),
    ("POST", "/api/v41/scripts/delete",     _route_scripts_delete,        None),
    ("POST", "/api/v41/flows",              _route_flows_post,            None),
    ("POST", "/api/v41/flows/delete",       _route_flows_delete,          None),
    ("POST", "/api/v41/flows/run",          _route_flows_run,             None),
    ("POST", "/api/v41/wol/send",           _route_wol_send,              None),
    ("POST", "/api/v41/boot-seq",           _route_boot_seq_post,         None),
    ("POST", "/api/v41/boot-seq/delete",    _route_boot_seq_delete,       None),
    ("POST", "/api/v41/boot-seq/run",       _route_boot_seq_run,          None),
    ("POST", "/api/v41/power-cost/rate",    _route_power_cost_post,       None),
    ("POST", "/api/v41/power/cost",         _route_power_cost_post,       None),
    ("GET",  "/api/v43/flow-webhooks",        _route_flow_webhooks_get,     None),
    ("GET",  "/api/v43/secrets/config",       _route_secrets_config_get,    None),
    ("GET",  "/api/v43/risers",               _route_risers_get,            None),
    ("GET",  "/api/v43/quick-actions",        _route_quick_actions,         None),
    ("GET",  "/api/v43/push/config",          _route_push_config_get,       None),
    ("POST", "/api/v43/flow-webhooks/rotate", _route_flow_webhooks_rotate,  None),
    ("POST", "/api/v43/flow-webhooks/toggle", _route_flow_webhooks_toggle,  None),
    ("POST", "/api/v43/flow-webhooks/delete", _route_flow_webhooks_delete,  None),
    ("POST", "/api/v43/secrets/config",       _route_secrets_config_post,   None),
    ("POST", "/api/v43/secrets/test",         _route_secrets_test,          None),
    ("POST", "/api/v43/risers",               _route_risers_post,           None),
    ("POST", "/api/v43/risers/delete",        _route_risers_delete,         None),
    ("POST", "/api/v43/push/config",          _route_push_config_post,      None),
    ("POST", "/api/v43/push/test",            _route_push_test,             None),
    ("GET",  "/api/v51/ai/options",          _route_ai_options_get,        None),
    ("POST", "/api/v51/ai/options",          _route_ai_options_post,       None),
    ("POST", "/api/v51/ai/build-flow",       _route_ai_build_flow,         None),
    ("POST", "/api/v51/ai/exec-summary",     _route_ai_exec_summary,       None),
    ("POST", "/api/v51/ai/incident-report",  _route_ai_incident_report,    None),
    ("POST", "/api/v51/ai/fuzzy-match",      _route_ai_fuzzy_match,        None),
    ("POST", "/api/v51/ai/explain",          _route_ai_explain,            None),
    ("POST", "/api/v51/ai/map-query",        _route_ai_map_query,          None),
    ("POST", "/api/v41/flows/webhook/*", _route_flow_webhook, None),
]
