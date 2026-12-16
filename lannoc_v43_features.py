#!/usr/bin/env python3
"""
LAN NOC v4.3 — Phase 3 Resilience, Secrets, Multi-Floor Risers & Mobile Quick-Actions
(zero-dependency Python 3.12 stdlib):
  1. Inbound Webhook & Event Trigger Bus for Visual Flows (/api/v41/flows/webhook/<id>)
  2. External Secrets Bridge (${ENV:VAR}, ${VAULT:path#key}, ${BW:item#field}, ${OP:op://...})
  3. Multi-Floor / Multi-Building Riser Links (auto-detect + manual riser portals)
  4. PWA Mobile Quick-Actions & Web Push Alert Hub (/mobile + /api/v43/quick-actions + /api/v43/push/*)
"""

from __future__ import annotations

import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import lannoc_v41_features as v41


# ── 1. Inbound Webhook & Event Trigger Bus for Flows ─────────────────────────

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


def set_flow_webhook_enabled(saved: dict[str, Any], flow_id: str, enabled: bool) -> dict[str, Any]:
    entry = ensure_flow_webhook(saved, flow_id, rotate=False)
    saved["v43FlowWebhooks"][flow_id]["enabled"] = bool(enabled)
    entry["enabled"] = bool(enabled)
    return entry


def delete_flow_webhook(saved: dict[str, Any], flow_id: str) -> dict[str, Any]:
    fid = str(flow_id or "").strip()
    if not fid:
        raise ValueError("flowId is required")
    store = saved.setdefault("v43FlowWebhooks", {})
    if not isinstance(store, dict):
        store = {}
        saved["v43FlowWebhooks"] = store
    store[fid] = {
        "enabled": False,
        "deleted": True,
        "secret": "",
        "deletedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    return {"ok": True, "flowId": fid, "deleted": True}


def list_flow_webhooks(saved: dict[str, Any]) -> dict[str, Any]:
    flows = v41.list_flows(saved)
    store = saved.get("v43FlowWebhooks") if isinstance(saved.get("v43FlowWebhooks"), dict) else {}
    items: list[dict[str, Any]] = []
    for f in flows:
        fid = str(f.get("id") or "")
        if not fid:
            continue
        existing = store.get(fid) if isinstance(store.get(fid), dict) else None
        if existing and existing.get("deleted"):
            continue
        wh = ensure_flow_webhook(saved, fid, rotate=False)
        items.append({
            "flowId": fid,
            "flowName": str(f.get("name") or fid),
            "flowEnabled": bool(f.get("enabled", True)),
            "webhookEnabled": bool(wh.get("enabled", True)),
            "secret": str(wh.get("secret") or ""),
            "endpoint": f"/api/v41/flows/webhook/{fid}",
            "rotatedAt": str(wh.get("rotatedAt") or ""),
        })
    log = saved.get("v43WebhookLog")
    if not isinstance(log, list):
        log = []
    return {"webhooks": items, "log": log[:30]}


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
    flows = v41.list_flows(saved)
    flow = next((f for f in flows if str(f.get("id")) == fid), None)
    if not flow:
        raise ValueError("Flow not found")
    wh = ensure_flow_webhook(saved, fid, rotate=False)
    if not wh.get("enabled", True):
        raise PermissionError("Webhook is disabled for this flow")
    expected = str(wh.get("secret") or "")
    given = str(provided_secret or "").strip()
    if not expected or not given or not hmac.compare_digest(expected, given):
        raise PermissionError("Invalid webhook secret")

    body = payload if isinstance(payload, dict) else {}
    dry_run = bool(body.get("dryRun", False))
    # Hand the caller's payload to the flow as {{webhook.<field>}} (and node.ip / node.label when given).
    wctx: dict[str, Any] = {"trigger.reason": "Inbound webhook" + (f" from {source_ip}" if source_ip else "")}
    for k, v in list(body.items())[:40]:
        if isinstance(v, (str, int, float, bool)):
            wctx[f"webhook.{k}"] = str(v)[:500]
    for src, dst in (("ip", "node.ip"), ("host", "node.ip"), ("node", "node.label"), ("label", "node.label"), ("message", "prev.output")):
        if isinstance(body.get(src), (str, int, float)) and str(body.get(src)).strip():
            wctx.setdefault(dst, str(body[src])[:500])
    res = v41.execute_flow(saved, topology, data_dir, fid, dry_run=dry_run, initial_ctx=wctx)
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
        "ok": True,
    }
    log = saved.setdefault("v43WebhookLog", [])
    if not isinstance(log, list):
        log = []
        saved["v43WebhookLog"] = log
    log.insert(0, entry)
    del log[50:]
    return {"ok": True, "flowId": fid, "flowName": flow.get("name"), "dryRun": dry_run, "trace": res.get("trace") or [], "logEntry": entry}


# ── 2. External Secrets Bridge (Env / Vault / Bitwarden / 1Password) ─────────

SECRET_REF_RE = re.compile(r"^\$\{(ENV|VAULT|BW|OP):([^}]+)\}$")


def _mask_secret(val: str) -> str:
    s = str(val or "")
    if len(s) <= 4:
        return "••••"
    return s[:2] + "•" * min(12, max(4, len(s) - 4)) + s[-2:]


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
        return None, "none", "Reference must match ${ENV:VAR}, ${VAULT:path#key}, ${BW:item#field}, or ${OP:op://vault/item/field}"
    provider, expr = m.group(1), m.group(2).strip()
    cfg = (saved or {}).get("v43Secrets") if isinstance((saved or {}).get("v43Secrets"), dict) else {}

    if provider == "ENV":
        if not cfg.get("envEnabled", True):
            return None, "ENV", "ENV provider is disabled"
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", expr):
            return None, "ENV", "Invalid environment variable name"
        prefix = str(cfg.get("envPrefix") if cfg.get("envPrefix") is not None else "LANNOC_").strip()
        if prefix and not expr.startswith(prefix):
            return None, "ENV", f"Variable must start with allowed prefix '{prefix}'"
        val = os.environ.get(expr)
        if val is None:
            return None, "ENV", f"Environment variable '{expr}' is not set"
        return val, "ENV", ""

    if provider == "VAULT":
        if not cfg.get("vaultEnabled"):
            return None, "VAULT", "HashiCorp Vault provider is disabled"
        vurl = str(cfg.get("vaultUrl") or os.environ.get("VAULT_ADDR") or "").strip().rstrip("/")
        vtok = str(cfg.get("vaultToken") or os.environ.get("VAULT_TOKEN") or "").strip()
        if not vurl or not vtok:
            return None, "VAULT", "Vault URL and token are required"
        if "#" not in expr:
            return None, "VAULT", "Vault ref must be path#key (e.g. lan/router#password)"
        spath, key = expr.split("#", 1)
        mount = str(cfg.get("vaultMount") or "secret").strip().strip("/")
        api_url = f"{vurl}/v1/{mount}/data/{spath.lstrip('/')}"
        headers = {"X-Vault-Token": vtok, "Accept": "application/json"}
        ns = str(cfg.get("vaultNamespace") or "").strip()
        if ns:
            headers["X-Vault-Namespace"] = ns
        req = urllib.request.Request(api_url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            inner = (data.get("data") or {}).get("data") if isinstance(data.get("data"), dict) else data.get("data")
            if isinstance(inner, dict) and key in inner:
                return str(inner[key]), "VAULT", ""
            return None, "VAULT", f"Key '{key}' not found at '{spath}'"
        except Exception as exc:
            return None, "VAULT", f"Vault error: {exc}"

    if provider == "BW":
        if not cfg.get("bwEnabled"):
            return None, "BW", "Bitwarden CLI provider is disabled"
        bw = shutil.which("bw")
        if not bw:
            return None, "BW", "Bitwarden CLI ('bw') not installed on host"
        item_name, field = (expr.split("#", 1) + ["password"])[:2]
        try:
            cp = subprocess.run([bw, "get", "item", item_name], capture_output=True, text=True, timeout=10)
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
            return None, "BW", f"Field '{field}' not found in Bitwarden item '{item_name}'"
        except Exception as exc:
            return None, "BW", f"Bitwarden error: {exc}"

    if provider == "OP":
        if not cfg.get("opEnabled"):
            return None, "OP", "1Password CLI provider is disabled"
        op = shutil.which("op")
        if not op:
            return None, "OP", "1Password CLI ('op') not installed on host"
        if not expr.startswith("op://"):
            return None, "OP", "1Password ref must start with op://"
        try:
            cp = subprocess.run([op, "read", expr], capture_output=True, text=True, timeout=10)
            if cp.returncode != 0:
                return None, "OP", (cp.stderr or cp.stdout or "op CLI failed").strip()[:160]
            return cp.stdout.strip(), "OP", ""
        except Exception as exc:
            return None, "OP", f"1Password error: {exc}"

    return None, provider, "Unsupported provider"


def test_secret_ref(saved: dict[str, Any], ref_str: str) -> dict[str, Any]:
    val, provider, err = resolve_secret_ref(ref_str, saved)
    if err or val is None:
        return {"ok": False, "provider": provider, "error": err or "Not resolved"}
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
                "fromFloor": str(r.get("fromFloor") or _node_floor(fn or {}) or "Floor 1"),
                "toNodeId": str(r.get("toNodeId") or ""),
                "toLabel": str((tn or {}).get("label") or r.get("toNodeId") or ""),
                "toFloor": str(r.get("toFloor") or _node_floor(tn or {}) or "Floor 2"),
                "medium": str(r.get("medium") or "10G SFP+ Fiber"),
                "speed": str(r.get("speed") or "10 Gbps"),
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
                "notes": "Auto-detected cross-floor link",
                "auto": True,
            })

    infra_nodes = [
        {"id": str(n.get("id")), "label": str(n.get("label") or n.get("id")), "floor": _node_floor(n), "category": str(n.get("category") or "")}
        for n in nodes if n.get("id")
    ]
    return {"risers": manual + auto_risers, "floors": floors, "nodes": infra_nodes[:300]}


def save_riser(saved: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    from_id = str(body.get("fromNodeId") or "").strip()
    to_id = str(body.get("toNodeId") or "").strip()
    if not from_id or not to_id or from_id == to_id:
        raise ValueError("Two distinct nodes are required")
    rid = str(body.get("id") or ("riser_" + secrets.token_hex(4))).strip()
    rec = {
        "id": rid,
        "label": str(body.get("label") or f"{body.get('fromFloor') or 'Floor A'} ↔ {body.get('toFloor') or 'Floor B'}").strip()[:80],
        "fromNodeId": from_id,
        "fromFloor": str(body.get("fromFloor") or "").strip()[:50],
        "toNodeId": to_id,
        "toFloor": str(body.get("toFloor") or "").strip()[:50],
        "medium": str(body.get("medium") or "10G SFP+ Fiber").strip()[:40],
        "speed": str(body.get("speed") or "10 Gbps").strip()[:24],
        "notes": str(body.get("notes") or "").strip()[:160],
    }
    arr = [r for r in (saved.get("v43Risers") or []) if isinstance(r, dict) and str(r.get("id")) != rid]
    arr.insert(0, rec)
    saved["v43Risers"] = arr[:60]
    return rec


def delete_riser(saved: dict[str, Any], riser_id: str) -> None:
    arr = [r for r in (saved.get("v43Risers") or []) if isinstance(r, dict) and str(r.get("id")) != str(riser_id)]
    saved["v43Risers"] = arr


# ── 4. PWA Mobile Quick-Actions & Web Push Alert Hub ─────────────────────────

def get_push_config(saved: dict[str, Any]) -> dict[str, Any]:
    cfg = (saved or {}).get("v43Push")
    if not isinstance(cfg, dict):
        cfg = {}
    subs = cfg.get("subscriptions") if isinstance(cfg.get("subscriptions"), list) else []
    inbox = cfg.get("inbox") if isinstance(cfg.get("inbox"), list) else []
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "notifyCriticalOffline": bool(cfg.get("notifyCriticalOffline", True)),
        "notifyFlowTrigger": bool(cfg.get("notifyFlowTrigger", True)),
        "notifyRogueArp": bool(cfg.get("notifyRogueArp", True)),
        "subscriptionCount": len(subs),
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
    sub = body.get("subscription")
    if isinstance(sub, dict) and sub.get("endpoint"):
        subs = cur.setdefault("subscriptions", [])
        if not isinstance(subs, list):
            subs = []
            cur["subscriptions"] = subs
        ep = str(sub.get("endpoint"))
        subs = [s for s in subs if str(s.get("endpoint")) != ep]
        subs.insert(0, {"endpoint": ep, "ua": str(body.get("ua") or "")[:120], "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        cur["subscriptions"] = subs[:20]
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
        "title": str(title or "LAN NOC Alert")[:80],
        "message": str(message or "")[:240],
        "severity": str(severity or "info")[:16],
    }
    inbox.insert(0, ev)
    del inbox[25:]
    return ev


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

    plugs_raw = (saved or {}).get("smartPlugs") or (saved or {}).get("shellyPlugs") or []
    plugs = []
    if isinstance(plugs_raw, list):
        for p in plugs_raw[:12]:
            if isinstance(p, dict) and (p.get("name") or p.get("host")):
                plugs.append({
                    "id": str(p.get("id") or p.get("host") or p.get("name")),
                    "name": str(p.get("name") or p.get("host")),
                    "host": str(p.get("host") or ""),
                    "kind": str(p.get("kind") or "shelly"),
                })

    flows = [
        {"id": str(f.get("id")), "name": str(f.get("name") or f.get("id")), "enabled": bool(f.get("enabled", True))}
        for f in v41.list_flows(saved)[:12]
    ]

    return {
        "summary": {
            "total": total,
            "online": max(0, total - len(offline_nodes)),
            "offline": len(offline_nodes),
            "criticalOffline": critical_offline,
        },
        "wolTargets": wol_targets[:12],
        "smartPlugs": plugs,
        "flows": flows,
        "push": get_push_config(saved),
    }
