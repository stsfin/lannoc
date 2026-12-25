"""References to secrets (${ENV:...}, ${VAULT:...}, ${BW:...}, ${OP:...}) in place of a saved password, and the settings of the stores they point to (/api/v43/secrets/*)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.request
from typing import Any, Callable

from lannoc_common import KeyedError, open_url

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


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v43/secrets/config",       _route_secrets_config_get,    None),
    ("POST", "/api/v43/secrets/config",       _route_secrets_config_post,   None),
    ("POST", "/api/v43/secrets/test",         _route_secrets_test,          None),
]
