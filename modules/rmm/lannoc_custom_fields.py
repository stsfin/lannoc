"""Custom fields of endpoints and customers, and their values in scripts ({{asset.key}}, {{customer.key}})."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_common import KeyedError
from lannoc_psa_store import _LOCK, _load, _may, _save
from lannoc_secret_fields import _decrypt_secret, _encrypt_plain_secrets, _encrypt_secret, _key_trouble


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


def _may_target(req: Any, scope: Any, target_id: Any) -> bool:
    """Custom fields hang on a customer or on an endpoint."""
    if str(scope or "").lower() == "customer":  # "Customer" is one too
        return _may(req, target_id)
    from lannoc_rmm_agent import rmm_scope_refusal
    why = rmm_scope_refusal(req.data_dir, req.group(), [str(target_id or "")])
    if why:
        req.send(403, {"ok": False, "error_key": "epErrScope", "error": why})
    return not why


def _may_script(req: Any) -> bool:
    """Field values become part of scripts, and changing a secret field to text shows its values: both need Scripting."""
    from lannoc_rmm_endpoint_tools import allowed
    return allowed(req, "rmm_scripting")


def route_psa_custom_fields(req: Any) -> None:
    sc = req.query("scope", "asset").strip()
    tid = req.query("target_id", "").strip()
    if not _may_target(req, sc, tid):
        return
    req.send(200, get_custom_field_values(req.data_dir, sc, tid, redact_secrets=True))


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


def delete_custom_field_def(data_dir: Path, scope: str, key: str) -> dict[str, Any]:
    sc = str(scope or "asset").strip().lower()
    kk = _field_key(key)
    if sc not in ("asset", "customer") or not kk:
        return {"ok": False, "error": "scope and key are required"}
    with _LOCK:
        st = _load(data_dir)
        defs = st.get("custom_field_defs", [])
        before = len(defs)
        st["custom_field_defs"] = [d for d in defs if not (d.get("scope") == sc and d.get("key") == kk)]
        for target, bucket in (st.get("custom_field_values") or {}).items():
            if str(target).startswith(f"{sc}:") and isinstance(bucket, dict):
                bucket.pop(kk, None)
        _save(data_dir, st)
    return {"ok": True, "deleted": len(st["custom_field_defs"]) < before}


def route_psa_custom_fields_def_delete(req: Any) -> None:
    if _may_script(req) and _may(req, ""):
        body = req.body(allow_empty=False)
        req.send_result(delete_custom_field_def(req.data_dir, str(body.get("scope") or "asset"), str(body.get("key") or "")))


ROUTES = [
    ("GET", "/api/v56/psa/custom-fields", route_psa_custom_fields, "psa_billing"),
    ("POST", "/api/v56/psa/custom-fields/def", route_psa_custom_fields_def, "psa_billing"),
    ("POST", "/api/v56/psa/custom-fields/def/delete", route_psa_custom_fields_def_delete, "psa_billing"),
    ("POST", "/api/v56/psa/custom-fields/set", route_psa_custom_fields_set, "psa_billing"),
]
