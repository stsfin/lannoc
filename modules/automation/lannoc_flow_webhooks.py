"""Web addresses that start a flow, each with a secret of its own."""
from __future__ import annotations

import json
import secrets
import time
from pathlib import Path
from typing import Any, Callable

from lannoc_common import caller_address, KeyedError, now_iso, same_secret
from lannoc_flow_engine import execute_flow, result_within
from lannoc_flows import list_flows
from lannoc_page_alerts import add_page_alert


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


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v43/flow-webhooks",        _route_flow_webhooks_get,     None),
    ("POST", "/api/v43/flow-webhooks/rotate", _route_flow_webhooks_rotate,  None),
    ("POST", "/api/v43/flow-webhooks/toggle", _route_flow_webhooks_toggle,  None),
    ("POST", "/api/v43/flow-webhooks/delete", _route_flow_webhooks_delete,  None),
    ("POST", "/api/v41/flows/webhook/*", _route_flow_webhook, None),
]
