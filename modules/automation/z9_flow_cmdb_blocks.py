"""Flow blocks for Z9's built-in CMDB: look up, create, and update items (owner, stage, specs, config, dependencies)."""
from __future__ import annotations

import json
from typing import Any

from z9_cmdb_items import find_item, items_for
from z9_cmdb_store import details_of, read_store, save_details, save_item, set_need
from z9_device_history import add_changes, now_text


def _flat_item(item: dict[str, Any], details: dict[str, Any]) -> dict[str, Any]:
    return {
        "key": item.get("key", ""),
        "id": item.get("id", ""),
        "name": item.get("name", ""),
        "kind": item.get("kind", ""),
        "owner": item.get("owner", ""),
        "technical": item.get("technical", ""),
        "team": item.get("team", ""),
        "stage": item.get("stage", ""),
        "customer": item.get("customer", ""),
        "customerId": item.get("customerId", ""),
        "vendor": item.get("vendor", ""),
        "model": item.get("model", ""),
        "serial": item.get("serial", ""),
        "ip": (item.get("ips") or [""])[0] if isinstance(item.get("ips"), list) else "",
        "ips": item.get("ips") or [],
        "notes": details.get("notes", ""),
        "specs": (details.get("specs") or {}).get("rows") or [],
        "config": (details.get("config") or {}).get("rows") or [],
        "needs": details.get("needs") or [],
    }


def _match_item(items: list[dict[str, Any]], query: str, part: bool = False) -> dict[str, Any] | None:
    """By key, ID, name, address or endpoint. With part also by a piece of the name, if only one item has it: never for a change, "sw1" would change "sw10"."""
    q = query.strip()
    if not q:
        return None
    direct = find_item(items, q)
    if direct:
        return direct
    ql = q.lower()
    for it in items:
        if str(it.get("name") or "").strip().lower() == ql:
            return it
    for it in items:
        if ql in [str(ip).strip().lower() for ip in (it.get("ips") or [])]:
            return it
    for it in items:
        if str(it.get("agentId") or "").strip().lower() == ql or str(it.get("nodeId") or "").strip().lower() == ql:
            return it
    hits = [it for it in items if ql in str(it.get("name") or "").lower()] if part else []
    return hits[0] if len(hits) == 1 else None


def _upsert_row(rows: list[dict[str, Any]], name: str, value: str) -> list[dict[str, Any]]:
    out = [dict(r) for r in rows if isinstance(r, dict)]
    nl = name.strip().lower()
    for r in out:
        if str(r.get("name") or "").strip().lower() == nl:
            r["name"] = name.strip()
            r["value"] = value.strip()
            return out
    out.append({"name": name.strip(), "value": value.strip()})
    return out


def _publish_ctx(b: Any, flat: dict[str, Any]) -> None:
    """Expose CMDB item fields both as ctx['cmdb'] and as flat {{cmdb.*}} template keys."""
    b.ctx["cmdb"] = flat
    for k, v in flat.items():
        if isinstance(v, (str, int, float)):
            b.ctx[f"cmdb.{k}"] = str(v)


def cmdb_lookup(b: Any) -> None:
    """Look up a CMDB item by key, ID, name, IP, or endpoint ID and store it in ctx['cmdb'] for later blocks."""
    query = b.fill(b.cfg.get("query") or "{{node.ip}}").strip()
    items = items_for(b.data_dir, b.topology, None)
    item = _match_item(items, query, part=True)
    if not item:
        b.branch = "fail"
        b.extra["answer"] = True
        b.detail = f"No CMDB item matched '{query}'"
        b.output = ""
        return
    det = details_of(read_store(b.data_dir), [item["key"]])
    flat = _flat_item(item, det)
    _publish_ctx(b, flat)
    b.branch = "ok"
    b.detail = f"Found CMDB item: {flat['name']} ({flat['key']})"
    b.output = json.dumps(flat)
    b.extra["cmdb"] = flat


def cmdb_create(b: Any) -> None:
    """Create a new CMDB item and optionally set its owner, technical contact, team, stage, and notes."""
    name = b.fill(b.cfg.get("name") or "").strip()
    kind = b.fill(b.cfg.get("itemType") or "application").strip() or "application"
    kind = next((x["id"] for x in read_store(b.data_dir)["types"] if x["name"].lower() == kind.lower()), kind)  # a type of one's own goes by its name
    owner = b.fill(b.cfg.get("owner") or "").strip()
    technical = b.fill(b.cfg.get("technical") or "").strip()
    team = b.fill(b.cfg.get("team") or "").strip()
    stage = b.fill(b.cfg.get("stage") or "").strip()
    notes = b.fill(b.cfg.get("notes") or "").strip()
    if not name:
        b.branch = "error"
        b.detail = "CMDB item name is required"
        return
    if b.dry_run:
        b.branch = "ok"
        b.detail = f"[dry-run] Would create CMDB item '{name}' ({kind})"
        b.output = name
        return
    row, _ = save_item(b.data_dir, {"name": name, "type": kind})
    key = f"item:{row['id']}"
    add_changes(b.data_dir, {key: [{"ts": now_text(), "by": "Flow", "field": "item_added", "from": "", "to": name}]})
    item = find_item(items_for(b.data_dir, b.topology, None), key) or {"key": key, "id": row["id"], "name": name, "kind": kind}
    if any((owner, technical, team, stage, notes)):
        det_body: dict[str, Any] = {}
        if owner:
            det_body["owner"] = owner
        if technical:
            det_body["technical"] = technical
        if team:
            det_body["team"] = team
        if stage:
            det_body["stage"] = stage
        if notes:
            det_body["notes"] = notes
        changed = save_details(b.data_dir, item, det_body)
        if changed:
            add_changes(b.data_dir, {key: [{"ts": now_text(), "by": "Flow", "field": f, "from": a, "to": c} for f, a, c in changed]})
        item = find_item(items_for(b.data_dir, b.topology, None), key) or item
    flat = _flat_item(item, details_of(read_store(b.data_dir), [key]))
    _publish_ctx(b, flat)
    b.branch = "ok"
    b.detail = f"Created CMDB item: {name} ({key})"
    b.output = json.dumps(flat)
    b.extra["cmdb"] = flat


def cmdb_update(b: Any) -> None:
    """Update an existing CMDB item's owner, stage, notes, specifications, configuration, or dependencies."""
    key_q = b.fill(b.cfg.get("key") or "{{cmdb.key}}").strip()
    items = items_for(b.data_dir, b.topology, None)
    item = _match_item(items, key_q)
    if not item:
        b.branch = "error"
        b.detail = f"CMDB item not found: '{key_q}'"
        return
    owner = b.fill(b.cfg.get("owner") or "").strip()
    technical = b.fill(b.cfg.get("technical") or "").strip()
    team = b.fill(b.cfg.get("team") or "").strip()
    stage = b.fill(b.cfg.get("stage") or "").strip()
    notes = b.fill(b.cfg.get("notes") or "").strip()
    spec_n = b.fill(b.cfg.get("specName") or "").strip()
    spec_v = b.fill(b.cfg.get("specValue") or "").strip()
    cfg_n = b.fill(b.cfg.get("configName") or "").strip()
    cfg_v = b.fill(b.cfg.get("configValue") or "").strip()
    need_k = b.fill(b.cfg.get("needKey") or "").strip()
    need_r = b.fill(b.cfg.get("needRel") or "uses").strip()

    if b.dry_run:
        b.branch = "ok"
        b.detail = f"[dry-run] Would update CMDB item '{item['name']}' ({item['key']})"
        return

    cur = details_of(read_store(b.data_dir), [item["key"]])
    det_body: dict[str, Any] = {}
    if owner:
        det_body["owner"] = owner
    if technical:
        det_body["technical"] = technical
    if team:
        det_body["team"] = team
    if stage:
        det_body["stage"] = stage
    if notes:
        det_body["notes"] = notes
    if spec_n:
        specs = dict(cur.get("specs") or {"rows": [], "links": []})
        specs["rows"] = _upsert_row(specs.get("rows") or [], spec_n, spec_v)
        det_body["specs"] = specs
    if cfg_n:
        cfg_sec = dict(cur.get("config") or {"rows": [], "links": []})
        cfg_sec["rows"] = _upsert_row(cfg_sec.get("rows") or [], cfg_n, cfg_v)
        det_body["config"] = cfg_sec

    changed_fields: list[str] = []
    hist_target = item.get("nodeId") or item.get("formerNode") or item["key"]
    if det_body:
        changed = save_details(b.data_dir, item, det_body)
        if changed:
            add_changes(b.data_dir, {hist_target: [{"ts": now_text(), "by": "Flow", "field": f, "from": a, "to": c} for f, a, c in changed]})
            changed_fields.extend(f for f, _, _ in changed)

    if need_k:
        other = _match_item(items, need_k)
        if not other:
            b.branch = "error"
            b.detail = f"Dependency CMDB item not found: '{need_k}'"
            return
        if set_need(b.data_dir, item, other, need_r):
            add_changes(b.data_dir, {hist_target: [{"ts": now_text(), "by": "Flow", "field": "need_added" if need_r else "need_removed", "from": "", "to": other["name"]}]})
            changed_fields.append("needs")

    refreshed = find_item(items_for(b.data_dir, b.topology, None), item["key"]) or item
    flat = _flat_item(refreshed, details_of(read_store(b.data_dir), [item["key"]]))
    _publish_ctx(b, flat)
    b.branch = "ok"
    b.detail = f"Updated CMDB item {item['name']}: {', '.join(changed_fields) or 'no changes'}"
    b.output = json.dumps(flat)
    b.extra["cmdb"] = flat
