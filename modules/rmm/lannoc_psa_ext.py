#!/usr/bin/env python3
"""Z9 Control Center Phase 27.2 / 27.5 / 27.6 — PSA Core (Ticket Timers, Recurring
Per-Endpoint Contracts & Invoices), Custom Asset/Customer Fields + Script Variables,
and Smart Alert-to-Ticket Deduplication / Auto-Close / SLA Escalation Engine.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError, read_json, to_float, write_json

_LOCK = threading.RLock()
_SECRET_PREFIX = "enc:v1:"
_KEY_FILENAME = ".psa_secrets.key"


def _secret_key_path(data_dir: Path) -> Path:
    return Path(data_dir) / _KEY_FILENAME


def _key_trouble() -> KeyedError:
    return KeyedError("psaErrSecretKey", f"The file {_KEY_FILENAME} in the data folder is missing or damaged, so secret fields cannot be read or saved. "
                      "Restore it from a backup. Without one, delete it and enter the secret fields again.", {"file": _KEY_FILENAME})


def _secret_key(data_dir: Path, create: bool = False) -> bytes:
    """The key of the secret fields. A file that cannot be read is never replaced: that would lose every value saved with it."""
    kp = _secret_key_path(data_dir)
    if not kp.exists() and create:
        kp.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(kp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as fh:
            fh.write(secrets.token_bytes(32).hex() + "\n")
    try:
        key = bytes.fromhex(kp.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        raise _key_trouble() from None
    if len(key) != 32:
        raise _key_trouble()
    return key


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def _encrypt_secret(data_dir: Path, plaintext: str) -> str:
    """Authenticated stream encryption (HMAC-SHA256 CTR + Encrypt-then-MAC) for secret custom fields."""
    if not plaintext:
        return ""
    master = _secret_key(data_dir, create=True)
    nonce = secrets.token_bytes(16)
    enc_key = hmac.new(master, b"psa-secret-enc-v1:" + nonce, hashlib.sha256).digest()
    mac_key = hmac.new(master, b"psa-secret-mac-v1:" + nonce, hashlib.sha256).digest()
    pt = plaintext.encode("utf-8")
    ks = _keystream(enc_key, nonce, len(pt))
    ct = bytes(a ^ b for a, b in zip(pt, ks))
    tag = hmac.new(mac_key, _SECRET_PREFIX.encode("ascii") + nonce + ct, hashlib.sha256).digest()
    return _SECRET_PREFIX + base64.b64encode(nonce + tag + ct).decode("ascii")


def _decrypt_secret(data_dir: Path, value: Any) -> str | None:
    """The value of a secret field, or None when it cannot be read: without its key, or when it was changed."""
    if not isinstance(value, str) or not value.startswith(_SECRET_PREFIX):
        return "" if value is None else str(value)  # saved before the fields were encrypted
    try:
        master = _secret_key(data_dir)
        blob = base64.b64decode(value[len(_SECRET_PREFIX):].encode("ascii"), validate=True)
        nonce, tag, ct = blob[:16], blob[16:48], blob[48:]
        enc_key = hmac.new(master, b"psa-secret-enc-v1:" + nonce, hashlib.sha256).digest()
        mac_key = hmac.new(master, b"psa-secret-mac-v1:" + nonce, hashlib.sha256).digest()
        expected = hmac.new(mac_key, _SECRET_PREFIX.encode("ascii") + nonce + ct, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected):
            return None
        return bytes(a ^ b for a, b in zip(ct, _keystream(enc_key, nonce, len(ct)))).decode("utf-8")
    except (KeyedError, ValueError):
        return None


def _encrypt_plain_secrets(data_dir: Path, st: dict[str, Any]) -> bool:
    """Encrypts the values of secret fields that are still plain text. Returns whether there were any."""
    secret = {(d.get("scope"), d.get("key")) for d in st.get("custom_field_defs") or [] if d.get("field_type") == "secret"}
    found = False
    for target, bucket in (st.get("custom_field_values") or {}).items() if secret else ():
        for key, value in bucket.items() if isinstance(bucket, dict) else ():
            if value and (str(target).partition(":")[0], key) in secret and not str(value).startswith(_SECRET_PREFIX):
                bucket[key] = _encrypt_secret(data_dir, str(value))
                found = True
    return found


def _store_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_psa_ext.json"


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso(dt: datetime | None = None) -> str:
    return (dt or _now_utc()).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _load(data_dir: Path) -> dict[str, Any]:
    p = _store_path(data_dir)
    base: dict[str, Any] = {
        "time_entries": [],
        "contracts": [],
        "invoices": [],
        "custom_field_defs": [],
        "custom_field_values": {},
        "sla_policies": [
            {"priority": "critical", "response_min": 15, "resolve_min": 120},
            {"priority": "high", "response_min": 60, "resolve_min": 480},
            {"priority": "normal", "response_min": 240, "resolve_min": 1440},
            {"priority": "low", "response_min": 480, "resolve_min": 4320},
        ],
        "dedup_tickets": {},
    }
    base.update(read_json(p, {}, dict))
    try:
        if _encrypt_plain_secrets(data_dir, base):  # saved by a version that did not encrypt them
            _save(data_dir, base)
    except (KeyedError, OSError):
        pass  # reading must work all the same
    return base


def _save(data_dir: Path, st: dict[str, Any]) -> None:
    p = _store_path(data_dir)
    write_json(p, st)


# ── 27.2 Ticket Time Tracking, Recurring Contracts & Invoices ────────────────
def _amount(body: dict[str, Any], key: str) -> float:
    """A price from the request. "75,50" was saved as 0 and never billed, so what is no number is refused."""
    num = to_float(body.get(key))
    if num is None and body.get(key) not in (None, ""):
        raise KeyedError("errNotANumber", "A number in the request is not valid.")
    return max(0.0, num or 0.0)


def log_time_entry(data_dir: Path, body: dict[str, Any], actor: str = "admin") -> dict[str, Any]:
    tid = str(body.get("ticket_id") or "").strip()[:64]
    if not tid:
        return {"ok": False, "error": "ticket_id is required", "error_key": "v84ErrTicketIdReq"}
    minutes = to_float(body.get("minutes") or 15)
    if minutes is None:
        return {"ok": False, "error": "minutes must be an integer 1..1440", "error_key": "v84ErrMinutesRange"}
    mins = max(1, min(1440, int(minutes)))
    try:
        rate = min(10000.0, _amount(body, "hourly_rate"))
    except KeyedError as exc:
        return exc.refusal()
    billable = bool(body.get("billable", True))
    rec = {
        "id": f"tm_{secrets.token_hex(5)}",
        "ticket_id": tid,
        "customer_id": str(body.get("customer_id") or "").strip()[:64],
        "agent_id": str(body.get("agent_id") or "").strip()[:64],
        "actor": str(actor or "admin")[:64],
        "minutes": mins,
        "billable": billable,
        "hourly_rate": round(rate, 2),
        "amount": round((mins / 60.0) * rate, 2) if billable else 0.0,
        "note": str(body.get("note") or "").strip()[:300],
        "created_at": _now_iso(),
    }
    with _LOCK:
        st = _load(data_dir)
        st.setdefault("time_entries", []).insert(0, rec)
        # Only entries that need no invoice any more may fall off the end.
        st["time_entries"] = [te for i, te in enumerate(st["time_entries"])
                              if i < 1000 or (te.get("billable") and not te.get("invoiced_id") and float(te.get("amount") or 0) > 0)]
        _save(data_dir, st)
    return {"ok": True, "entry": rec}


def save_contract(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    name = str(body.get("name") or "").strip()[:96]
    cid = str(body.get("customer_id") or "").strip()[:64]
    if not name or not cid:
        return {"ok": False, "error": "name and customer_id are required", "error_key": "v84ErrContractFieldsReq"}
    try:
        per_ep, base_fee = _amount(body, "rate_per_endpoint"), _amount(body, "base_monthly_fee")
    except KeyedError as exc:
        return exc.refusal()
    rec_id = str(body.get("id") or "").strip()[:48] or f"ctr_{secrets.token_hex(5)}"
    rec = {
        "id": rec_id,
        "name": name,
        "customer_id": cid,
        "billing_cycle": str(body.get("billing_cycle") or "monthly").lower() if str(body.get("billing_cycle") or "monthly").lower() in ("monthly", "quarterly", "annual") else "monthly",
        "base_monthly_fee": round(base_fee, 2),
        "rate_per_endpoint": round(per_ep, 2),
        "currency": str(body.get("currency") or "EUR").upper()[:8],
        "active": bool(body.get("active", True)),
        "updated_at": _now_iso(),
    }
    with _LOCK:
        st = _load(data_dir)
        items = st.setdefault("contracts", [])
        idx = next((i for i, x in enumerate(items) if x.get("id") == rec_id), -1)
        if idx >= 0:
            if items[idx].get("billed_until"):
                rec["billed_until"] = items[idx]["billed_until"]
            items[idx] = rec
        else:
            items.append(rec)
        _save(data_dir, st)
    return {"ok": True, "contract": rec}


_CYCLE_MONTHS = {"monthly": 1, "quarterly": 3, "annual": 12}


def _period_end(now: datetime, months: int) -> str:
    """First day after a period of whole calendar months that starts with this month (YYYY-MM-DD)."""
    n = now.year * 12 + now.month - 1 + months
    return f"{n // 12:04d}-{n % 12 + 1:02d}-01"


def generate_invoice(data_dir: Path, customer_id: str, agents: list[dict[str, Any]], again: bool = False) -> dict[str, Any]:
    """Draft invoice for a customer: contract fees of the current period plus the time not invoiced yet.

    A contract is billed once per period (month, quarter or year, from the month of the invoice); again=True bills
    it once more, for example after a wrong price. Each currency gets its own invoice, all of them in "invoices"."""
    cid = str(customer_id or "").strip()
    if not cid:
        return {"ok": False, "error": "customer_id is required", "error_key": "v84ErrCustomerIdReq"}
    now = _now_utc()
    today = now.strftime("%Y-%m-%d")
    with _LOCK:
        st = _load(data_dir)
        contracts = [c for c in st.get("contracts", []) if c.get("customer_id") == cid and c.get("active", True)]
        ep_count = sum(1 for a in (agents or []) if not a.get("revoked") and str(a.get("customer_id") or a.get("customer") or "").strip() == cid)
        by_currency: dict[str, list[dict[str, Any]]] = {}
        billed_until = ""
        for c in contracts:
            if not again and str(c.get("billed_until") or "") > today:
                billed_until = max(billed_until, str(c["billed_until"]))
                continue
            months = _CYCLE_MONTHS.get(str(c.get("billing_cycle") or "monthly"), 1)
            lines = by_currency.setdefault(str(c.get("currency") or "EUR"), [])
            for label, qty, fee in (("Base Retainer", 1, float(c.get("base_monthly_fee") or 0)),
                                    (f"Managed Endpoints ({ep_count})", ep_count, float(c.get("rate_per_endpoint") or 0))):
                if fee > 0 and qty > 0:
                    lines.append({"description": f"{c['name']} — {label}" + (f" × {months} months" if months > 1 else ""),
                                  "qty": qty * months, "unit_price": fee, "total": round(qty * months * fee, 2)})
                    c["billed_until"] = _period_end(now, months)
        # Time entries carry no currency: they go with the customer's (first) contract.
        time_currency = str((contracts[0].get("currency") if contracts else "") or "EUR")
        billed_time = [te for te in st.get("time_entries", [])
                       if te.get("customer_id") == cid and te.get("billable") and not te.get("invoiced_id") and float(te.get("amount") or 0) > 0]
        for te in billed_time:
            hrs = round(int(te.get("minutes") or 0) / 60.0, 2)
            by_currency.setdefault(time_currency, []).append(
                {"description": f"Ticket #{te['ticket_id']} ({hrs}h): {te.get('note') or 'Support time'}", "qty": hrs,
                 "unit_price": float(te.get("hourly_rate") or 0), "total": round(float(te["amount"]), 2)})
        invoices = []
        for currency, lines in by_currency.items():
            if lines:
                invoices.append({
                    "id": f"INV-{now.strftime('%Y%m')}-{secrets.token_hex(3).upper()}",
                    "customer_id": cid,
                    "endpoint_count": ep_count,
                    "currency": currency,
                    "lines": lines,
                    "subtotal": round(sum(float(l["total"]) for l in lines), 2),
                    "status": "draft",
                    "issued_at": _now_iso(),
                    "due_at": _now_iso(now + timedelta(days=14)),
                })
        if not invoices:
            if billed_until:
                return {"ok": False, "error": f"This customer is already invoiced until {billed_until}. Create another invoice anyway?",
                        "error_key": "v88ErrAlreadyInvoiced", "error_params": {"date": billed_until}}
            # A typo'd or unknown customer used to get an empty 0.00 draft invoice.
            return {"ok": False, "error": "Nothing to invoice: no active contract and no unbilled time for this customer",
                    "error_key": "v85ErrNothingToInvoice"}
        for te in billed_time:
            te["invoiced_id"] = next(i["id"] for i in invoices if i["currency"] == time_currency)
        st["invoices"] = invoices + st.get("invoices", [])
        _save(data_dir, st)
    return {"ok": True, "invoice": invoices[0], "invoices": invoices}


def mark_invoice_sent(data_dir: Path, invoice_id: str) -> dict[str, Any]:
    """From now on the customer sees it on the portal, which shows no drafts."""
    with _LOCK:
        st = _load(data_dir)
        inv = next((i for i in st["invoices"] if i.get("id") == invoice_id), None)
        if inv is None:
            return {"ok": False, "error": "Invoice not found"}
        if inv.get("status") == "draft":
            inv.update(status="sent", sent_at=_now_iso())
            _save(data_dir, st)
    return {"ok": True, "invoice": inv}


# ── 27.5 Custom Asset & Customer Fields + Typed Script Variables ─────────────
def save_custom_field_def(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    key = _field_key(body.get("key"))
    label = str(body.get("label") or key).strip()[:64]
    scope = str(body.get("scope") or "asset").strip().lower()
    ftype = str(body.get("field_type") or "text").strip().lower()
    if not key:
        return {"ok": False, "error": "Field key is required", "error_key": "v84ErrFieldKeyReq"}
    if scope not in ("asset", "customer"):
        return {"ok": False, "error": "scope must be asset or customer"}
    if ftype not in ("text", "number", "checkbox", "select", "secret"):
        ftype = "text"
    rec = {
        "key": key,
        "label": label,
        "scope": scope,
        "field_type": ftype,
        "options": [str(x).strip()[:64] for x in (body.get("options") or []) if str(x).strip()][:20],
    }
    with _LOCK:
        st = _load(data_dir)
        defs = st.setdefault("custom_field_defs", [])
        idx = next((i for i, x in enumerate(defs) if x.get("key") == key and x.get("scope") == scope), -1)
        prev_type = defs[idx].get("field_type") if idx >= 0 else None
        if idx >= 0:
            defs[idx] = rec
        else:
            defs.append(rec)
        # The stored values follow: a field that becomes secret is encrypted, one that stops being secret is readable again.
        _encrypt_plain_secrets(data_dir, st)
        for target, bucket in (st.get("custom_field_values") or {}).items():
            if prev_type == "secret" != ftype and str(target).startswith(f"{scope}:") and isinstance(bucket, dict) and key in bucket:
                bucket[key] = _decrypt_secret(data_dir, bucket[key])
                if bucket[key] is None:
                    raise _key_trouble()
        _save(data_dir, st)
    return {"ok": True, "field": rec}


_VALUE_MAX = 8000  # a private key fits


def _field_key(key: Any) -> str:
    return str(key or "").strip().lower().replace(" ", "_")[:48]


def set_custom_field_values(data_dir: Path, scope: str, target_id: str, values: dict[str, Any]) -> dict[str, Any]:
    sc = str(scope or "asset").lower()
    tid = str(target_id or "").strip()
    if sc not in ("asset", "customer") or not tid or not isinstance(values, dict):
        return {"ok": False, "error": "scope, target_id, and values dict are required"}
    if any(len(str(v)) > _VALUE_MAX for v in values.values()):  # cut off, a password or key would be wrong without a word
        return KeyedError("psaErrValueLong", f"This value is too long: the limit is {_VALUE_MAX} characters.", {"max": _VALUE_MAX}).refusal()
    with _LOCK:
        st = _load(data_dir)
        secret_keys = {
            d["key"]
            for d in st.get("custom_field_defs", [])
            if d.get("scope") == sc and d.get("field_type") == "secret"
        }
        bucket = st.setdefault("custom_field_values", {}).setdefault(f"{sc}:{tid}", {})
        for k, v in values.items():
            kk = _field_key(k)  # like the key of the field, or a secret would be saved as plain text beside it
            if v == "__KEEP__" or not kk:
                continue
            text = "" if v is None else str(v)
            if kk in secret_keys:
                bucket[kk] = _encrypt_secret(data_dir, text)
            else:
                bucket[kk] = v if isinstance(v, bool) else text
        _save(data_dir, st)
    return {"ok": True, "target": f"{sc}:{tid}"}


def get_custom_field_values(data_dir: Path, scope: str, target_id: str, redact_secrets: bool = True) -> dict[str, Any]:
    sc = str(scope or "asset").lower()
    tid = str(target_id or "").strip()
    with _LOCK:
        st = _load(data_dir)
        defs = [d for d in st.get("custom_field_defs", []) if d.get("scope") == sc]
        secret_keys = {d["key"] for d in defs if d.get("field_type") == "secret"}
        raw_vals = dict(st.get("custom_field_values", {}).get(f"{sc}:{tid}", {}))
    out_vals = {}
    unreadable = []
    for k, v in raw_vals.items():
        if k in secret_keys and v:
            plain = "••••••••" if redact_secrets else _decrypt_secret(data_dir, v)
            if plain is None:
                unreadable.append(k)
            out_vals[k] = plain or ""
        else:
            out_vals[k] = v
    return {"ok": True, "defs": defs, "values": out_vals, **({"unreadable": unreadable} if unreadable else {})}


def refuse_unreadable(script: str, asset: dict[str, Any], customer: dict[str, Any]) -> None:
    """A script must not run with an empty value where a secret belongs."""
    for scope, res in (("asset", asset), ("customer", customer)):
        if any("{{" + f"{scope}.{k}" + "}}" in script for k in res.get("unreadable") or []):
            raise _key_trouble()


def substitute_script_variables(script: str, runtime_vars: dict[str, Any], asset_fields: dict[str, Any], customer_fields: dict[str, Any]) -> str:
    """Fills in {{var}}, {{asset.field}} and {{customer.field}}. A filled-in value is not looked at again: a text field that
    holds {{customer.password}} must not bring the password into the script."""
    vals = {str(k): v for k, v in (runtime_vars or {}).items()}
    vals.update({f"asset.{k}": v for k, v in (asset_fields or {}).items()})
    vals.update({f"customer.{k}": v for k, v in (customer_fields or {}).items()})
    return re.sub(r"\{\{([^{}]+)\}\}", lambda m: str(vals[m[1]]) if m[1] in vals else m[0], str(script or ""))


# ── 27.6 Smart Alert-to-Ticket Deduplication, Auto-Close & SLA Escalations ───
_PRIORITIES = ("critical", "high", "normal", "low")


def ingest_alert_dedup(data_dir: Path, alert_key: str, title: str, priority: str = "high", agent_id: str = "", customer_id: str = "",
                       i18n: dict[str, Any] | None = None, description: str = "") -> dict[str, Any]:
    """Deduplicate repeated alerts into a single open ticket; returns {action: 'created'|'grouped', ticket}."""
    akey = str(alert_key or "").strip()[:120]
    if not akey:
        return {"ok": False, "error": "alert_key required"}
    prio = str(priority or "high").lower()
    if prio not in _PRIORITIES:
        prio = "high"
    now = _now_utc()
    with _LOCK:
        st = _load(data_dir)
        sla = next((s for s in st.get("sla_policies", []) if s.get("priority") == prio), {"response_min": 60, "resolve_min": 480})
        dedup = st.setdefault("dedup_tickets", {})
        existing = dedup.get(akey)
        if existing and existing.get("status") == "open":
            existing["occurrences"] = int(existing.get("occurrences") or 1) + 1
            existing["last_seen_at"] = _now_iso(now)
            if description:
                existing["description"] = description
            if _PRIORITIES.index(prio) < _PRIORITIES.index(existing.get("priority") if existing.get("priority") in _PRIORITIES else "low"):
                # It got worse: the shorter times count from the first alert.
                since = datetime.fromisoformat(str(existing["opened_at"]).replace("Z", "+00:00"))
                existing.update(priority=prio, sla_response_due=_now_iso(since + timedelta(minutes=int(sla["response_min"]))),
                                sla_resolve_due=_now_iso(since + timedelta(minutes=int(sla["resolve_min"]))))
            _save(data_dir, st)
            return {"ok": True, "action": "grouped", "ticket": existing}
        rec = {
            "id": f"TKT-{secrets.token_hex(4).upper()}",
            "alert_key": akey,
            "title": str(title or akey)[:160],
            "description": description,
            "priority": prio,
            "agent_id": agent_id,
            "customer_id": customer_id,
            "status": "open",
            "occurrences": 1,
            "opened_at": _now_iso(now),
            "last_seen_at": _now_iso(now),
            "sla_response_due": _now_iso(now + timedelta(minutes=int(sla["response_min"]))),
            "sla_resolve_due": _now_iso(now + timedelta(minutes=int(sla["resolve_min"]))),
            "closed_at": "",
            "close_reason": "",
        }
        if isinstance(i18n, dict) and i18n.get("title_key"):
            # The console shows ui.<title_key> in the viewer's language; `title` stays English for the API.
            rec["title_key"] = str(i18n["title_key"])[:64]
            rec["title_params"] = dict(i18n.get("title_params") or {})
        dedup[akey] = rec
        _save(data_dir, st)
    return {"ok": True, "action": "created", "ticket": rec}


def resolve_alert_autoclose(data_dir: Path, alert_key: str, reason: str = "Condition cleared automatically") -> dict[str, Any]:
    akey = str(alert_key or "").strip()[:120]  # as it was saved
    with _LOCK:
        st = _load(data_dir)
        rec = st.get("dedup_tickets", {}).get(akey)
        if not rec or rec.get("status") != "open":
            return {"ok": True, "closed": False}
        rec["status"] = "closed"
        rec["closed_at"] = _now_iso()
        rec["close_reason"] = str(reason)[:160]
        _save(data_dir, st)
    return {"ok": True, "closed": True, "ticket": rec}


_SEVERITY_PRIORITY = {"critical": "critical", "crit": "critical", "err": "high", "error": "high", "high": "high",
                      "warn": "normal", "warning": "normal", "normal": "normal", "info": "low", "low": "low"}


def endpoint_alert_ticket(data_dir: Path, agent_id: str, title: str, severity: str = "warn", customer_id: str = "",
                          i18n: dict[str, Any] | None = None, description: str = "") -> dict[str, Any]:
    """Open (or group into) one PSA ticket per endpoint + alert title, so repeated alerts don't make new tickets."""
    t = str(title or "").strip()
    if not agent_id or not t:
        return {"ok": False, "error": "agent_id and title are required"}
    prio = _SEVERITY_PRIORITY.get(str(severity or "").strip().lower(), "normal")
    return ingest_alert_dedup(data_dir, f"agent:{agent_id}:{t}"[:120], t, prio, agent_id, customer_id, i18n, description)


def close_endpoint_alert_tickets(data_dir: Path, agent_id: str, title: str = "", reason: str = "Alert cleared") -> int:
    """Close the endpoint's open alert tickets: one title, or all of them when no title is given."""
    prefix = f"agent:{agent_id}:"
    closed = 0
    with _LOCK:
        st = _load(data_dir)
        for key, rec in (st.get("dedup_tickets") or {}).items():
            if not key.startswith(prefix) or rec.get("status") != "open":
                continue
            if title and key != f"{prefix}{title}"[:120]:
                continue
            rec["status"] = "closed"
            rec["closed_at"] = _now_iso()
            rec["close_reason"] = str(reason)[:160]
            closed += 1
        if closed:
            _save(data_dir, st)
    return closed


def get_psa_summary(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load(data_dir)
    now = _now_utc()
    open_tkts = []
    breached = 0
    for t in (st.get("dedup_tickets") or {}).values():
        if t.get("status") == "open":
            rec = dict(t)
            due_s = str(t.get("sla_resolve_due") or "").replace("Z", "+00:00")
            is_breach = False
            try:
                if due_s and now > datetime.fromisoformat(due_s):
                    is_breach = True
                    breached += 1
            except Exception:
                pass
            rec["sla_breached"] = is_breach
            open_tkts.append(rec)
    return {
        "ok": True,
        "time_entries": st.get("time_entries", []),
        "contracts": st.get("contracts", []),
        "invoices": st.get("invoices", []),
        "custom_field_defs": st.get("custom_field_defs", []),
        "dedup_open_tickets": open_tkts,
        "sla_breached_count": breached,
    }


# ── HTTP Router table (modules/core/lannoc_router.py) ────────────────────────
def _may(req: Any, *customers: Any) -> bool:
    from lannoc_rmm_scope_gate import own_customers_only
    return own_customers_only(req, *customers)


def _may_target(req: Any, scope: Any, target_id: Any) -> bool:
    """Custom fields hang on a customer or on an endpoint."""
    if str(scope or "").lower() == "customer":  # "Customer" is one too
        return _may(req, target_id)
    from lannoc_rmm_agent import rmm_scope_refusal
    why = rmm_scope_refusal(req.data_dir, req.group(), [str(target_id or "")])
    if why:
        req.send(403, {"ok": False, "error_key": "epErrScope", "error": why})
    return not why


def _customer_of(data_dir: Path, rows: str, rid: str, default: Any) -> Any:
    """The customer a contract (by id) or an alert ticket (by alert key) already belongs to, else default."""
    with _LOCK:
        have = _load(data_dir).get(rows) or []
    row = have.get(rid) if isinstance(have, dict) else next((r for r in have if r.get("id") == rid), None)
    return row.get("customer_id") if row else default


def route_psa_summary(req: Any) -> None:
    from lannoc_rmm_scope_gate import own_rows
    res = get_psa_summary(req.data_dir)
    for key in ("time_entries", "contracts", "invoices", "dedup_open_tickets"):
        res[key] = own_rows(req, res[key])
    for key in ("time_entries", "invoices"):  # the newest of what the role may see
        res[key] = res[key][:50]
    res["sla_breached_count"] = sum(1 for t in res["dedup_open_tickets"] if t.get("sla_breached"))
    req.send(200, res)


def route_psa_custom_fields(req: Any) -> None:
    sc = req.query("scope", "asset").strip()
    tid = req.query("target_id", "").strip()
    if not _may_target(req, sc, tid):
        return
    req.send(200, get_custom_field_values(req.data_dir, sc, tid, redact_secrets=True))


def route_psa_time(req: Any) -> None:
    body = req.body(allow_empty=False)
    if _may(req, body.get("customer_id")):
        req.send_result(log_time_entry(req.data_dir, body, actor=req.actor()))


def route_psa_contracts_save(req: Any) -> None:
    body = req.body(allow_empty=False)
    cid = body.get("customer_id")
    if _may(req, cid, _customer_of(req.data_dir, "contracts", str(body.get("id") or "").strip()[:48], cid)):
        req.send_result(save_contract(req.data_dir, body))


def route_psa_invoices_generate(req: Any) -> None:
    from lannoc_rmm_agent import list_rmm_agents
    body = req.body(allow_empty=False)
    if not _may(req, body.get("customer_id")):
        return
    ags = list_rmm_agents(req.data_dir).get("agents") or []
    req.send_result(generate_invoice(req.data_dir, str(body.get("customer_id") or ""), ags, again=body.get("again") is True))


def route_psa_invoices_sent(req: Any) -> None:
    iid = str(req.body(allow_empty=False).get("id") or "")
    if _may(req, *[c for c in [_customer_of(req.data_dir, "invoices", iid, None)] if c is not None]):
        req.send_result(mark_invoice_sent(req.data_dir, iid), 404)


def _may_script(req: Any) -> bool:
    """Field values become part of scripts, and changing a secret field to text shows its values: both need Scripting."""
    from lannoc_rmm_endpoint_tools import allowed
    return allowed(req, "rmm_scripting")


def route_psa_custom_fields_def(req: Any) -> None:
    if _may_script(req) and _may(req, ""):
        req.send_result(save_custom_field_def(req.data_dir, req.body(allow_empty=False)))


def route_psa_custom_fields_set(req: Any) -> None:
    body = req.body(allow_empty=False)
    if not _may_script(req) or not _may_target(req, body.get("scope") or "asset", body.get("target_id")):
        return
    req.send_result(
        set_custom_field_values(
            req.data_dir,
            str(body.get("scope") or "asset"),
            str(body.get("target_id") or ""),
            body.get("values") or {},
        )
    )


def route_psa_alerts_dedup(req: Any) -> None:
    body = req.body(allow_empty=False)
    cid = body.get("customer_id")
    if not _may(req, cid, _customer_of(req.data_dir, "dedup_tickets", str(body.get("alert_key") or "").strip()[:120], cid)):
        return
    req.send_result(
        ingest_alert_dedup(
            req.data_dir,
            str(body.get("alert_key") or ""),
            str(body.get("title") or ""),
            str(body.get("priority") or "high"),
            str(body.get("agent_id") or ""),
            str(body.get("customer_id") or ""),
        )
    )


def route_psa_alerts_autoclose(req: Any) -> None:
    body = req.body(allow_empty=False)
    if not _may(req, *[c for c in [_customer_of(req.data_dir, "dedup_tickets", str(body.get("alert_key") or "").strip()[:120], None)] if c is not None]):
        return
    req.send(
        200,
        resolve_alert_autoclose(
            req.data_dir,
            str(body.get("alert_key") or ""),
            str(body.get("reason") or "Condition cleared"),
        ),
    )


ROUTES = [
    ("GET", "/api/v56/psa/summary", route_psa_summary, "psa_billing"),
    ("GET", "/api/v56/psa/custom-fields", route_psa_custom_fields, "psa_billing"),
    ("POST", "/api/v56/psa/time", route_psa_time, "psa_billing"),
    ("POST", "/api/v56/psa/contracts/save", route_psa_contracts_save, "psa_billing"),
    ("POST", "/api/v56/psa/invoices/generate", route_psa_invoices_generate, "psa_billing"),
    ("POST", "/api/v56/psa/invoices/sent", route_psa_invoices_sent, "psa_billing"),
    ("POST", "/api/v56/psa/custom-fields/def", route_psa_custom_fields_def, "psa_billing"),
    ("POST", "/api/v56/psa/custom-fields/set", route_psa_custom_fields_set, "psa_billing"),
    ("POST", "/api/v56/psa/alerts/dedup", route_psa_alerts_dedup, "psa_billing"),
    ("POST", "/api/v56/psa/alerts/autoclose", route_psa_alerts_autoclose, "psa_billing"),
]
