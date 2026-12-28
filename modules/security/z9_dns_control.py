#!/usr/bin/env python3
"""DNS zones at the provider, through the program DNSControl (`dnscontrol`): providers and their credentials, zones, import,
preview and push. Certificates with the same credentials are in z9_dns_certificates.py.

Pushes leave records that Z9 does not list alone (DNSControl `NO_PURGE`) unless a zone is set to full
sync. Error replies carry `error_key` / `error_params` so the console can translate them.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import textwrap
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from z9_common import read_json, write_json
from z9_dns_zone_text import _norm_domain, parse_zone_records_text

_LOCK = threading.RLock()

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")
_DOMAIN_RE = re.compile(r"^(?:\*\.)?(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$")
_LABEL_RE = re.compile(r"^(?:@|\*|(?:_?[A-Za-z0-9*](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9])?)(?:\._?[A-Za-z0-9*](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9])?)*)$")
_SECRET_HINTS = ("secret", "token", "key", "pass")
_MASK = "********"
_KEEP_VALUES = ("", "__KEEP__", _MASK)

ALLOWED_RECORD_TYPES: tuple[str, ...] = ("A", "AAAA", "CNAME", "TXT", "MX", "SRV", "CAA", "NS", "PTR")
AUTO_RENEW_INTERVAL_SEC = 12 * 3600


def _f(key: str, label_key: str, label: str, secret: bool = False, required: bool = True,
       lego_env: str = "", placeholder: str = "") -> dict[str, Any]:
    return {"key": key, "label_key": label_key, "label": label, "secret": secret, "required": required,
            "lego_env": lego_env, "placeholder": placeholder}


# Curated upstream DNSControl providers with their lego DNS-01 codes and environment variables.
DNS_PROVIDERS: dict[str, dict[str, Any]] = {
    "CLOUDFLAREAPI": {"label": "Cloudflare", "dnscontrol_type": "CLOUDFLAREAPI", "lego_code": "cloudflare", "fields": [
        _f("apitoken", "dnsCtlFApiToken", "API token", secret=True, lego_env="CF_DNS_API_TOKEN"),
        _f("accountid", "dnsCtlFAccountId", "Account ID", required=False),
    ]},
    "HETZNER_V2": {"label": "Hetzner Cloud DNS", "dnscontrol_type": "HETZNER_V2", "lego_code": "hetzner", "fields": [
        _f("api_token", "dnsCtlFApiToken", "API token", secret=True, lego_env="HETZNER_API_TOKEN"),
    ]},
    "HETZNER": {"label": "Hetzner DNS Console (old)", "dnscontrol_type": "HETZNER", "lego_code": "hetzner", "fields": [
        _f("api_key", "dnsCtlFApiToken", "API token", secret=True, lego_env="HETZNER_API_KEY"),
    ]},
    "ROUTE53": {"label": "AWS Route 53", "dnscontrol_type": "ROUTE53", "lego_code": "route53", "fields": [
        _f("KeyId", "dnsCtlFAccessKeyId", "Access key ID", lego_env="AWS_ACCESS_KEY_ID"),
        _f("SecretKey", "dnsCtlFSecretAccessKey", "Secret access key", secret=True, lego_env="AWS_SECRET_ACCESS_KEY"),
    ]},
    "DIGITALOCEAN": {"label": "DigitalOcean", "dnscontrol_type": "DIGITALOCEAN", "lego_code": "digitalocean", "fields": [
        _f("token", "dnsCtlFApiToken", "API token", secret=True, lego_env="DO_AUTH_TOKEN"),
    ]},
    "PORKBUN": {"label": "Porkbun", "dnscontrol_type": "PORKBUN", "lego_code": "porkbun", "fields": [
        _f("api_key", "dnsCtlFApiKey", "API key", secret=True, lego_env="PORKBUN_API_KEY"),
        _f("secret_key", "dnsCtlFSecretKey", "Secret key", secret=True, lego_env="PORKBUN_SECRET_API_KEY"),
    ]},
    "POWERDNS": {"label": "PowerDNS", "dnscontrol_type": "POWERDNS", "lego_code": "pdns", "fields": [
        _f("apiUrl", "dnsCtlFApiUrl", "API URL", lego_env="PDNS_API_URL", placeholder="https://pdns.example.com"),
        _f("apiKey", "dnsCtlFApiKey", "API key", secret=True, lego_env="PDNS_API_KEY"),
        _f("serverName", "dnsCtlFServerName", "Server name", required=False, lego_env="PDNS_SERVER_NAME", placeholder="localhost"),
    ]},
    # DNSControl's own "BIND" only writes files on this computer; AXFRDDNS talks to the server.
    "BIND": {"label": "BIND / RFC 2136", "dnscontrol_type": "AXFRDDNS", "lego_code": "rfc2136", "fields": [
        _f("server", "dnsCtlFNameserver", "Nameserver (host:port)", lego_env="RFC2136_NAMESERVER", placeholder="ns1.example.com:53"),
        _f("tsig_name", "dnsCtlFTsigName", "TSIG key name", required=False, lego_env="RFC2136_TSIG_KEY"),
        _f("tsig_secret", "dnsCtlFTsigSecret", "TSIG secret", secret=True, required=False, lego_env="RFC2136_TSIG_SECRET"),
        _f("tsig_algo", "dnsCtlFTsigAlgo", "TSIG algorithm", required=False, lego_env="RFC2136_TSIG_ALGORITHM", placeholder="hmac-sha256."),
    ]},
    "AZURE_DNS": {"label": "Azure DNS", "dnscontrol_type": "AZURE_DNS", "lego_code": "azuredns", "fields": [
        _f("SubscriptionID", "dnsCtlFSubscription", "Subscription ID", lego_env="AZURE_SUBSCRIPTION_ID"),
        _f("ResourceGroup", "dnsCtlFResourceGroup", "Resource group", lego_env="AZURE_RESOURCE_GROUP"),
        _f("TenantID", "dnsCtlFTenant", "Tenant ID", lego_env="AZURE_TENANT_ID"),
        _f("ClientID", "dnsCtlFClientId", "Client ID", lego_env="AZURE_CLIENT_ID"),
        _f("ClientSecret", "dnsCtlFClientSecret", "Client secret", secret=True, lego_env="AZURE_CLIENT_SECRET"),
    ]},
    "GCLOUD": {"label": "Google Cloud DNS", "dnscontrol_type": "GCLOUD", "lego_code": "gcloud", "fields": [
        _f("project_id", "dnsCtlFProject", "Project ID", lego_env="GCE_PROJECT"),
        _f("client_email", "dnsCtlFSaEmail", "Service account email"),
        _f("private_key", "dnsCtlFSaKey", "Service account key (JSON)", secret=True, lego_env="GCE_SERVICE_ACCOUNT"),
    ]},
    "LINODE": {"label": "Linode / Akamai", "dnscontrol_type": "LINODE", "lego_code": "linodev4", "fields": [
        _f("token", "dnsCtlFPat", "Personal access token", secret=True, lego_env="LINODE_TOKEN"),
    ]},
    "OVH": {"label": "OVH", "dnscontrol_type": "OVH", "lego_code": "ovh", "fields": [
        _f("app-key", "dnsCtlFAppKey", "Application key", lego_env="OVH_APPLICATION_KEY"),
        _f("app-secret-key", "dnsCtlFAppSecret", "Application secret", secret=True, lego_env="OVH_APPLICATION_SECRET"),
        _f("consumer-key", "dnsCtlFConsumerKey", "Consumer key", secret=True, lego_env="OVH_CONSUMER_KEY"),
    ]},
    "CUSTOM": {"label": "Custom DNSControl provider", "label_key": "dnsCtlProvCustom", "dnscontrol_type": "CUSTOM", "lego_code": "", "fields": [
        _f("custom_type", "dnsCtlFCustomType", "DNSControl provider type", placeholder="GANDI_V5"),
        _f("lego_code", "dnsCtlFLegoCode", "lego DNS code", required=False, placeholder="gandiv5"),
        _f("creds_json", "dnsCtlFCredsJson", "Credentials (JSON object)", secret=True),
    ]},
}


# ── helpers ────────────────────────────────────────────────────────────────────

def _err(key: str, english: str, **params: Any) -> dict[str, Any]:
    """Error reply with an English message plus a translation key and its {params}."""
    p = {k: ("" if v is None else v) for k, v in params.items()}
    try:
        msg = english.format(**p)
    except (KeyError, IndexError, ValueError):
        msg = english
    return {"ok": False, "error": msg, "error_key": key, "error_params": p}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _state_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_dns_control.json"


def _work_dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "dnscontrol"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _write_private(path: Path, text: str) -> None:
    """Atomically write a file that is 0600 from the moment it exists (POSIX)."""
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.unlink()
    except FileNotFoundError:
        pass
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)


def _default_state() -> dict[str, Any]:
    return {"providers": {}, "zones": {}, "acme_certs": {}, "run_history": [], "updated_at": ""}


def _load_state(data_dir: Path) -> dict[str, Any]:
    p = _state_path(data_dir)
    st, raw = _default_state(), read_json(p, {}, dict)
    for k in ("providers", "zones", "acme_certs"):
        if isinstance(raw.get(k), dict):
            st[k] = raw[k]
    if isinstance(raw.get("run_history"), list):
        st["run_history"] = raw["run_history"][-50:]
    st["updated_at"] = str(raw.get("updated_at") or "")
    return st


def _save_state(data_dir: Path, st: dict[str, Any]) -> None:
    st["updated_at"] = _now_iso()
    st["run_history"] = list(st.get("run_history") or [])[-50:]
    write_json(_state_path(data_dir), st)


def _find_binary(name: str, data_dir: Path | None = None) -> str:
    if data_dir is not None:
        for ext in ("", ".exe"):
            cand = Path(data_dir) / "bin" / f"{name}{ext}"
            if cand.is_file():
                return str(cand)
    return shutil.which(name) or ""


_BIN_CACHE: dict[str, Any] = {"at": 0.0, "key": "", "val": {}}


def detect_binaries(data_dir: Path | None = None, max_age: float = 60.0) -> dict[str, Any]:
    """Which of dnscontrol / lego are installed, and their versions (cached for a minute)."""
    key = str(data_dir or "")
    if _BIN_CACHE["key"] == key and time.monotonic() - _BIN_CACHE["at"] < max_age:
        return _BIN_CACHE["val"]
    out: dict[str, Any] = {}
    for tool, ver_args in (("dnscontrol", ["version"]), ("lego", ["--version"])):
        exe = _find_binary(tool, data_dir)
        info = {"installed": bool(exe), "path": exe, "version": ""}
        if exe:
            try:
                proc = subprocess.run([exe, *ver_args], capture_output=True, text=True, timeout=5)
                lines = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip().splitlines()
                info["version"] = lines[0].strip()[:120] if lines else ""
            except Exception:
                info["version"] = ""
        out[tool] = info
    _BIN_CACHE.update(at=time.monotonic(), key=key, val=out)
    return out


def _spec(ptype: str) -> dict[str, Any]:
    return DNS_PROVIDERS.get(ptype) or DNS_PROVIDERS["CUSTOM"]


def _is_secret_key(ptype: str, key: str) -> bool:
    spec = _spec(ptype)
    for f in spec["fields"]:
        if f["key"] == key:
            return bool(f.get("secret"))
    # Extra keys only exist on custom providers: treat anything that looks like a secret as one.
    return any(tok in key.lower() for tok in _SECRET_HINTS)


def _redact_provider(pid: str, prov: dict[str, Any]) -> dict[str, Any]:
    ptype = str(prov.get("type") or "CUSTOM")
    creds_in = prov.get("creds") if isinstance(prov.get("creds"), dict) else {}
    redacted: dict[str, Any] = {}
    has_secret = False
    for k, v in creds_in.items():
        if _is_secret_key(ptype, k):
            if str(v or "").strip():
                redacted[k] = _MASK
                has_secret = True
            else:
                redacted[k] = ""
        else:
            redacted[k] = str(v or "")
    return {
        "id": pid,
        "name": str(prov.get("name") or pid),
        "type": ptype,
        "lego_code": str(prov.get("lego_code") or _spec(ptype).get("lego_code") or ""),
        "creds": redacted,
        "has_secret": has_secret,
        "updated_at": str(prov.get("updated_at") or ""),
    }


def _record_audit(data_dir: Path, actor: str, action: str, target: str, ok: bool, details: dict[str, Any]) -> None:
    """Write to the hash-chained compliance audit log. Never raises."""
    try:
        import z9_compliance_log as _cs
        _cs.append_compliance_audit(data_dir, actor or "admin", action, target=target,
                                    outcome="ok" if ok else "failed", details=details)
    except Exception:
        pass


def _secret_values(st: dict[str, Any]) -> list[str]:
    vals: list[str] = []
    for prov in (st.get("providers") or {}).values():
        ptype = str(prov.get("type") or "CUSTOM")
        creds = prov.get("creds") if isinstance(prov.get("creds"), dict) else {}
        for k, v in creds.items():
            sv = str(v or "").strip()
            if not sv or not _is_secret_key(ptype, k):
                continue
            vals.append(sv)
            if ptype == "GCLOUD":
                vals.append(_google_key(sv)[0])
            if k == "creds_json":  # also each string inside the custom JSON object
                try:
                    inner = json.loads(sv)
                    if isinstance(inner, dict):
                        vals.extend(str(x) for x in inner.values() if isinstance(x, str))
                except Exception:
                    pass
    return sorted({v for v in vals if len(v) >= 6}, key=len, reverse=True)


def _scrub_secrets(text: str, st: dict[str, Any]) -> str:
    out = text or ""
    for sv in _secret_values(st):
        out = out.replace(sv, _MASK)
    return out


def _google_key(saved: str) -> tuple[str, dict[str, Any]]:
    """The saved service account key as (PEM text, the JSON file it came in): people paste either."""
    try:
        info = json.loads(saved)
    except ValueError:
        info = None
    info = info if isinstance(info, dict) else {}
    pem = str(info.get("private_key") or ("" if info else saved)).replace("\\n", "\n").strip()
    m = re.fullmatch(r"-----BEGIN ([A-Z ]+)-----(.*?)-----END \1-----", pem, re.S)
    if m:  # an input field takes the line breaks out
        pem = "\n".join([f"-----BEGIN {m[1]}-----", *textwrap.wrap("".join(m[2].split()), 64), f"-----END {m[1]}-----", ""])
    return pem, info


def _tool_creds(ptype: str, creds: dict[str, str]) -> dict[str, str]:
    """The saved fields under the names that DNSControl has for them."""
    if ptype == "POWERDNS":
        return {"serverName": "localhost", **creds}
    if ptype == "GCLOUD":
        return {**creds, "private_key": _google_key(creds.get("private_key", ""))[0]}
    if ptype == "BIND":
        out = {"master": creds.get("server", "")}
        if creds.get("tsig_name") and creds.get("tsig_secret"):
            key = ":".join((_tsig_algo(creds), creds["tsig_name"].rstrip("."), creds["tsig_secret"]))
            out.update({"transfer-key": key, "update-key": key})
        return out
    return creds


def _tsig_algo(creds: dict[str, Any]) -> str:
    return str(creds.get("tsig_algo") or "hmac-sha256").strip().rstrip(".").lower()


_NUM_FIELD_KEYS = {"TTL": "dnsCtlTtl", "priority": "dnsCtlPrio", "weight": "dnsCtlWeight", "port": "dnsCtlPort"}


def _num_err(field: str, name: str) -> dict[str, Any]:
    e = _err("dnsCtlErrNumber", "Invalid number for {field} in record '{name}'.", field=field, name=name)
    e["error_params"]["field_key"] = _NUM_FIELD_KEYS.get(field, "")
    return e


def _validate_record(rec: Any) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if not isinstance(rec, dict):
        return None, _err("dnsCtlErrBody", "Invalid request.")
    rtype = str(rec.get("type") or "").strip().upper()
    if rtype not in ALLOWED_RECORD_TYPES:
        return None, _err("dnsCtlErrRecType", "Unsupported record type '{type}'. Allowed: {allowed}", type=rtype, allowed=", ".join(ALLOWED_RECORD_TYPES))
    name = str(rec.get("name") or "@").strip()
    if not name or not _LABEL_RE.match(name):
        return None, _err("dnsCtlErrRecLabel", "Invalid record name '{name}'.", name=name)
    value = str(rec.get("value") or "").strip()
    if not value or any(ord(c) < 32 for c in value):
        return None, _err("dnsCtlErrRecValue", "Invalid value for {type} record '{name}'.", type=rtype, name=name)

    def _num(field: str, default: int, lo: int, hi: int) -> int | None:
        raw = rec.get(field)
        try:
            return max(lo, min(hi, int(default if raw is None or raw == "" else raw)))
        except (TypeError, ValueError):
            return None

    ttl = _num("ttl", 300, 1, 86400)
    if ttl is None:
        return None, _num_err("TTL", name)
    ttl = ttl if ttl == 1 else max(30, ttl)  # 1 is "automatic" at Cloudflare
    clean: dict[str, Any] = {"type": rtype, "name": name, "value": value, "ttl": ttl}
    if rtype == "MX":
        prio = _num("priority", 10, 0, 65535)
        if prio is None:
            return None, _num_err("priority", name)
        clean["priority"] = prio
    elif rtype == "SRV":
        for fk, default in (("priority", 10), ("weight", 5), ("port", 443)):
            val = _num(fk, default, 0, 65535)
            if val is None:
                return None, _num_err(fk, name)
            clean[fk] = val
    elif rtype == "CAA":
        tag = str(rec.get("tag") or "issue").strip().lower()
        if tag not in ("issue", "issuewild", "iodef"):
            return None, _err("dnsCtlErrCaaTag", "Invalid CAA tag '{tag}'.", tag=tag)
        clean["tag"] = tag
    if rec.get("proxied") is not None:
        clean["proxied"] = bool(rec.get("proxied"))
    return clean, None


# ── DNSControl files ───────────────────────────────────────────────────────────

def _build_dnscontrol(state: dict[str, Any]) -> tuple[str, dict[str, dict[str, Any]], int]:
    """Return (dnsconfig.js text, creds.json object, zone count) for the given state. Writes nothing."""
    creds_obj: dict[str, dict[str, Any]] = {}
    prov_lines = [
        "// Generated by Z9 Control Center — do not hand-edit (managed via Settings -> DNS Zones)",
        "var REG_NONE = NewRegistrar(\"none\");",
    ]
    prov_var_map: dict[str, str] = {}
    providers = state.get("providers") or {}
    for pid, prov in sorted(providers.items()):
        ptype = str(prov.get("type") or "CUSTOM")
        raw_creds = prov.get("creds") if isinstance(prov.get("creds"), dict) else {}
        entry: dict[str, Any] = {}
        if ptype == "CUSTOM":
            dc_type = str(raw_creds.get("custom_type") or "NONE").strip().upper()
            try:
                parsed = json.loads(str(raw_creds.get("creds_json") or "{}"))
                if isinstance(parsed, dict):
                    entry = {k: v for k, v in parsed.items() if str(k).upper() != "TYPE"}
            except Exception:
                entry = {}
        else:
            dc_type = _spec(ptype).get("dnscontrol_type") or ptype
            allowed = {f["key"] for f in _spec(ptype)["fields"]}
            entry = _tool_creds(ptype, {k: str(v) for k, v in raw_creds.items() if k in allowed and str(v or "").strip()})
        entry["TYPE"] = dc_type  # always last, so nothing in the credentials can override it
        creds_obj[pid] = entry
        var_name = "DSP_" + re.sub(r"[^A-Za-z0-9_]", "_", pid).upper()
        while var_name in prov_var_map.values():  # "a-b" and "a_b"
            var_name += "_"
        prov_var_map[pid] = var_name
        prov_lines.append(f"var {var_name} = NewDnsProvider({json.dumps(pid)});")

    zone_blocks: list[str] = []
    for domain, z in sorted((state.get("zones") or {}).items()):
        pid = str(z.get("provider_id") or "")
        dsp_var = prov_var_map.get(pid)
        if not dsp_var:
            continue
        is_cf = (providers.get(pid) or {}).get("type") == "CLOUDFLAREAPI"
        default_ttl = max(30, min(86400, int(z.get("default_ttl") or 300)))
        args = [json.dumps(domain), "REG_NONE", f"DnsProvider({dsp_var})", f"DefaultTTL({default_ttl})"]
        if not z.get("purge"):
            args.append("NO_PURGE")  # leave records at the provider that Z9 does not list
        for rec in (z.get("records") or []):
            rtype = rec.get("type", "A")
            rname = json.dumps(rec.get("name", "@"))
            rval = json.dumps(rec.get("value", ""))
            mods: list[str] = []
            rttl = int(rec.get("ttl") or default_ttl)
            if rttl != default_ttl:
                mods.append(f"TTL({rttl})")
            if is_cf and rec.get("proxied") is True:
                mods.append("CF_PROXY_ON")
            elif is_cf and rec.get("proxied") is False:
                mods.append("CF_PROXY_OFF")
            sfx = (", " + ", ".join(mods)) if mods else ""
            if rtype == "MX":
                args.append(f"MX({rname}, {int(rec.get('priority', 10))}, {rval}{sfx})")
            elif rtype == "SRV":
                args.append(f"SRV({rname}, {int(rec.get('priority', 10))}, {int(rec.get('weight', 5))}, "
                            f"{int(rec.get('port', 443))}, {rval}{sfx})")
            elif rtype == "CAA":
                args.append(f"CAA({rname}, {json.dumps(rec.get('tag', 'issue'))}, {rval}{sfx})")
            elif rtype == "NS" and rec.get("name", "@") == "@":
                args.append(f"NAMESERVER({rval})")  # DNSControl refuses NS("@", …)
            else:
                args.append(f"{rtype}({rname}, {rval}{sfx})")
        zone_blocks.append("D(\n  " + ",\n  ".join(args) + "\n);")

    js = "\n".join(prov_lines) + ("\n\n" + "\n\n".join(zone_blocks) if zone_blocks else "\n") + "\n"
    return js, creds_obj, len(zone_blocks)


def generate_dnscontrol_files(data_dir: Path, st: dict[str, Any] | None = None) -> dict[str, Any]:
    """Write `dnsconfig.js` and a 0600 `creds.json` into `DATA_DIR/dnscontrol/` for a dnscontrol run."""
    with _LOCK:
        state = st if st is not None else _load_state(data_dir)
        js, creds_obj, count = _build_dnscontrol(state)
        wd = _work_dir(data_dir)
        creds_path = wd / "creds.json"
        cfg_path = wd / "dnsconfig.js"
        _write_private(creds_path, json.dumps(creds_obj, indent=2))
        _write_private(cfg_path, js)
        return {"creds_path": str(creds_path), "config_path": str(cfg_path), "dnsconfig_js": js, "zone_count": count}


def _catalog_for_ui() -> dict[str, Any]:
    return {k: {kk: vv for kk, vv in v.items()} for k, v in DNS_PROVIDERS.items()}


def get_dns_control_state(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load_state(data_dir)
        js, _creds, _n = _build_dnscontrol(st)
        return {
            "ok": True,
            "binaries": detect_binaries(data_dir),
            "provider_catalog": _catalog_for_ui(),
            "record_types": list(ALLOWED_RECORD_TYPES),
            "providers": [_redact_provider(pid, p) for pid, p in sorted(st["providers"].items())],
            "zones": sorted(st["zones"].values(), key=lambda z: str(z.get("domain") or "")),
            "acme_certs": sorted(st["acme_certs"].values(), key=lambda c: str(c.get("id") or "")),
            "acme_dir": str(Path(data_dir) / "acme" / "certificates"),
            "auto_renew_interval_hours": AUTO_RENEW_INTERVAL_SEC // 3600,
            "dnsconfig_js": js,
            "run_history": list(reversed(st.get("run_history") or []))[:25],
            "updated_at": st.get("updated_at") or "",
        }


# ── providers ──────────────────────────────────────────────────────────────────

def save_provider(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        return _err("dnsCtlErrBody", "Invalid request.")
    pid = str(body.get("id") or "").strip().lower()
    if not pid:
        pid = re.sub(r"[^a-z0-9_-]+", "_", str(body.get("name") or "").strip().lower()).strip("_")
    if not pid or not _ID_RE.match(pid):
        return _err("dnsCtlErrProvId", "Provider ID must be 1-48 letters, digits, dashes or underscores.")
    ptype = str(body.get("type") or "CLOUDFLAREAPI").strip().upper()
    if ptype not in DNS_PROVIDERS:
        return _err("dnsCtlErrProvType", "Unknown DNS provider type '{type}'.", type=ptype)

    with _LOCK:
        st = _load_state(data_dir)
        existing = st["providers"].get(pid) if isinstance(st["providers"].get(pid), dict) else {}
        same_type = existing.get("type") == ptype
        existing_creds = existing.get("creds") if (same_type and isinstance(existing.get("creds"), dict)) else {}
        incoming = body.get("creds") if isinstance(body.get("creds"), dict) else {}

        merged: dict[str, str] = {}
        spec_fields = DNS_PROVIDERS[ptype]["fields"]
        allowed = {f["key"] for f in spec_fields}
        for f in spec_fields:
            k = f["key"]
            raw = incoming.get(k)
            val = "" if raw is None else str(raw).strip()
            # An empty, masked or "keep" value keeps what is saved (secrets are never sent back to the browser).
            if val in _KEEP_VALUES and (f.get("secret") or val == _MASK):
                val = str(existing_creds.get(k) or "")
            if f.get("required") and not val:
                return {**_err("dnsCtlErrFieldReq", "'{field}' is required for {provider}.", field=f["label"], provider=DNS_PROVIDERS[ptype]["label"]),
                        "error_params": {"field": f["label"], "field_key": f["label_key"], "provider": DNS_PROVIDERS[ptype]["label"]}}
            if val:
                merged[k] = val
        if ptype == "CUSTOM":  # custom providers may carry extra keys; TYPE is set by the provider type only
            for k, v in incoming.items():
                ks = str(k)
                if ks not in allowed and ks.upper() != "TYPE" and str(v or "").strip() and str(v).strip() != _MASK:
                    merged[ks] = str(v).strip()
            for k, v in existing_creds.items():
                if k not in allowed and k not in merged and str(incoming.get(k) or "").strip() == _MASK:
                    merged[k] = v

        lego_code = str(body.get("lego_code") or merged.get("lego_code") or DNS_PROVIDERS[ptype]["lego_code"] or "").strip().lower()
        st["providers"][pid] = {
            "id": pid,
            "name": str(body.get("name") or existing.get("name") or pid).strip()[:80],
            "type": ptype,
            "lego_code": lego_code,
            "creds": merged,
            "updated_at": _now_iso(),
        }
        _save_state(data_dir, st)
        return {"ok": True, "provider": _redact_provider(pid, st["providers"][pid])}


def delete_provider(data_dir: Path, provider_id: str) -> dict[str, Any]:
    pid = str(provider_id or "").strip().lower()
    with _LOCK:
        st = _load_state(data_dir)
        if not pid or pid not in st["providers"]:
            return _err("dnsCtlErrProvNotFound", "DNS provider '{id}' not found.", id=pid)
        zones = [d for d, z in st["zones"].items() if z.get("provider_id") == pid]
        certs = [c["id"] for c in st["acme_certs"].values() if c.get("provider_id") == pid]
        if zones or certs:
            return _err("dnsCtlErrProvInUse", "DNS provider '{id}' is still used by: {used}", id=pid, used=", ".join(zones + certs))
        del st["providers"][pid]
        _save_state(data_dir, st)
        return {"ok": True, "deleted": pid}


# ── zones ──────────────────────────────────────────────────────────────────────

def save_zone(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        return _err("dnsCtlErrBody", "Invalid request.")
    domain = _norm_domain(body.get("domain"))
    if not domain or domain.startswith("*.") or not _DOMAIN_RE.match(domain):
        return _err("dnsCtlErrDomain", "Invalid domain '{domain}'.", domain=domain)
    pid = str(body.get("provider_id") or "").strip().lower()
    with _LOCK:
        st = _load_state(data_dir)
        if pid not in st["providers"]:
            return _err("dnsCtlErrProvNotFound", "DNS provider '{id}' not found.", id=pid)
        try:
            default_ttl = max(30, min(86400, int(body.get("default_ttl") or 300)))
        except (TypeError, ValueError):
            return _num_err("TTL", "@")
        raw_records = body.get("records") if isinstance(body.get("records"), list) else []
        clean_records: list[dict[str, Any]] = []
        seen: set[tuple[Any, ...]] = set()
        for r in raw_records:
            clean, err = _validate_record(r)
            if err or clean is None:
                return err or _err("dnsCtlErrBody", "Invalid request.")
            key = (clean["type"], clean["name"].lower(), clean["value"], clean.get("priority"), clean.get("weight"), clean.get("port"), clean.get("tag"))
            if key not in seen:
                seen.add(key)
                clean_records.append(clean)
        old = st["zones"].get(domain) if isinstance(st["zones"].get(domain), dict) else {}
        purge = bool(body["purge"]) if "purge" in body else bool(old.get("purge", False))
        st["zones"][domain] = {
            "domain": domain,
            "provider_id": pid,
            "default_ttl": default_ttl,
            "purge": purge,
            "records": clean_records,
            "notes": str(body.get("notes") or "")[:300],
            "updated_at": _now_iso(),
        }
        _save_state(data_dir, st)
        js, _c, _n = _build_dnscontrol(st)
        return {"ok": True, "zone": st["zones"][domain], "dnsconfig_js": js}


def delete_zone(data_dir: Path, domain: str) -> dict[str, Any]:
    dom = _norm_domain(domain)
    with _LOCK:
        st = _load_state(data_dir)
        if dom not in st["zones"]:
            return _err("dnsCtlErrZoneNotFound", "Zone '{domain}' not found.", domain=dom)
        del st["zones"][dom]
        _save_state(data_dir, st)
        return {"ok": True, "deleted": dom}


def import_zone(data_dir: Path, provider_id: str, domain: str, zone_text: str = "") -> dict[str, Any]:
    dom = _norm_domain(domain)
    pid = str(provider_id or "").strip().lower()
    if not dom or dom.startswith("*.") or not _DOMAIN_RE.match(dom):
        return _err("dnsCtlErrDomain", "Invalid domain '{domain}'.", domain=dom)
    with _LOCK:
        st = _load_state(data_dir)
        if pid not in st["providers"]:
            return _err("dnsCtlErrProvNotFound", "DNS provider '{id}' not found.", id=pid)

    raw_output = str(zone_text or "")
    source = "text"
    if not raw_output.strip():
        exe = _find_binary("dnscontrol", data_dir)
        if not exe:
            return {**_err("dnsCtlErrNoDnscontrol", "dnscontrol is not installed on this server. Install it, or paste BIND or DNSControl zone text to import offline."),
                    "binary_missing": True}
        source = "dnscontrol_get_zones"
        with _LOCK:
            gen = generate_dnscontrol_files(data_dir, _load_state(data_dir))
        cmd = [exe, "get-zones", "--format=js", "--creds", gen["creds_path"], pid, "-", dom]
        try:
            proc = subprocess.run(cmd, cwd=_work_dir(data_dir), capture_output=True, text=True, timeout=60)
        except Exception as exc:
            return _err("dnsCtlErrToolFailed", "{tool} failed (exit {code}): {detail}", tool="dnscontrol get-zones", code="-", detail=str(exc)[:300])
        if proc.returncode != 0:
            detail = _scrub_secrets((proc.stderr or proc.stdout or "").strip(), _load_state(data_dir))[:400]
            return _err("dnsCtlErrToolFailed", "{tool} failed (exit {code}): {detail}", tool="dnscontrol get-zones", code=proc.returncode, detail=detail)
        raw_output = proc.stdout or ""

    parsed = parse_zone_records_text(raw_output, dom)
    keep_purge = bool(((st.get("zones") or {}).get(dom) or {}).get("purge", False))
    saved = save_zone(data_dir, {"domain": dom, "provider_id": pid, "records": parsed, "purge": keep_purge})
    if not saved.get("ok"):
        return saved
    return {"ok": True, "source": source, "imported_count": len(saved["zone"]["records"]), "zone": saved["zone"]}


def _run_dnscontrol(data_dir: Path, subcommand: str, domain: str = "", actor: str = "admin") -> dict[str, Any]:
    if subcommand not in ("preview", "push"):
        raise ValueError(subcommand)
    dom = _norm_domain(domain)
    if dom and not _DOMAIN_RE.match(dom):
        return _err("dnsCtlErrDomain", "Invalid domain '{domain}'.", domain=dom)
    exe = _find_binary("dnscontrol", data_dir)
    with _LOCK:
        st = _load_state(data_dir)
        if dom and dom not in st["zones"]:
            return _err("dnsCtlErrZoneNotFound", "Zone '{domain}' not found.", domain=dom)
        if not exe:
            js, _c, _n = _build_dnscontrol(st)
            miss = _err("dnsCtlErrNoDnscontrol", "dnscontrol is not installed on this server. Install it, or paste BIND or DNSControl zone text to import offline.")
            return {**miss, "ok": subcommand == "preview", "binary_missing": True, "subcommand": subcommand,
                    "dnsconfig_js": js, "output": miss["error"]}
        gen = generate_dnscontrol_files(data_dir, st)

    cmd = [exe, subcommand, "--creds", gen["creds_path"], "--config", gen["config_path"]]
    if dom:
        cmd.extend(["--domains", dom])
    try:
        proc = subprocess.run(cmd, cwd=_work_dir(data_dir), capture_output=True, text=True, timeout=90)
    except Exception as exc:
        if subcommand == "push":
            _record_audit(data_dir, actor, "dns_control_push", dom or "*", False, {"error": str(exc)[:200]})
        return {**_err("dnsCtlErrToolFailed", "{tool} failed (exit {code}): {detail}", tool=f"dnscontrol {subcommand}", code="-", detail=str(exc)[:300]),
                "subcommand": subcommand}

    combined = _scrub_secrets(((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip(), st)
    ok = proc.returncode == 0
    with _LOCK:
        st2 = _load_state(data_dir)
        st2["run_history"].append({"ts": _now_iso(), "kind": f"dnscontrol_{subcommand}", "domain": dom or "*", "actor": actor,
                                   "ok": ok, "exit_code": proc.returncode, "summary": combined[:600]})
        _save_state(data_dir, st2)
    if subcommand == "push":
        _record_audit(data_dir, actor, "dns_control_push", dom or "*", ok, {"exit_code": proc.returncode})
    out = {"ok": ok, "binary_missing": False, "subcommand": subcommand, "exit_code": proc.returncode,
           "output": combined[:8000], "dnsconfig_js": gen["dnsconfig_js"]}
    if not ok:
        out.update({k: v for k, v in _err("dnsCtlErrToolFailed", "{tool} failed (exit {code}): {detail}", tool=f"dnscontrol {subcommand}",
                                          code=proc.returncode, detail=combined[-300:]).items() if k != "ok"})
    return out


def preview_changes(data_dir: Path, domain: str = "", actor: str = "admin") -> dict[str, Any]:
    return _run_dnscontrol(data_dir, "preview", domain=domain, actor=actor)


def push_changes(data_dir: Path, domain: str = "", actor: str = "admin") -> dict[str, Any]:
    return _run_dnscontrol(data_dir, "push", domain=domain, actor=actor)


# ---------------------------------------------------------------------------
# HTTP routes (served through modules/core/z9_router.py; module switch "dns_zones").
# Admin PIN / login gates for these paths stay in serve_map.py (ADMIN_PROTECTED_POST_PATHS).
# ---------------------------------------------------------------------------
_STEP_UP_KEY = "commonStepUpNeeded"


def route_state(req: Any) -> None:
    req.send(200, get_dns_control_state(req.data_dir))


def route_provider_save(req: Any) -> None:
    body = req.body()
    res = save_provider(req.data_dir, body)
    if res.get("ok"):
        prov = res.get("provider") if isinstance(res.get("provider"), dict) else {}
        creds = body.get("creds") if isinstance(body.get("creds"), dict) else {}
        plain = {f["key"] for f in _spec(str(prov.get("type") or "CUSTOM"))["fields"] if not f.get("secret")}
        # The page sends the fields that are filled in; an empty or masked secret keeps what is saved.
        new_secret = any(k not in plain and str(v or "").strip() not in _KEEP_VALUES for k, v in creds.items())
        _record_audit(
            req.data_dir,
            req.actor(),
            "dns_provider_save",
            str(prov.get("name") or prov.get("id") or body.get("id") or ""),
            True,
            {"provider_id": str(prov.get("id") or ""), "type": str(prov.get("type") or ""), "credentials_updated": new_secret},
        )
    req.send_result(res)


def route_provider_delete(req: Any) -> None:
    body = req.body()
    pid = str(body.get("id") or body.get("provider_id") or "")
    res = delete_provider(req.data_dir, pid)
    if res.get("ok"):
        _record_audit(req.data_dir, req.actor(), "dns_provider_delete", pid, True, {"provider_id": pid})
    req.send_result(res)


def route_zone_save(req: Any) -> None:
    body = req.body()
    res = save_zone(req.data_dir, body)
    if res.get("ok"):
        z = res.get("zone") if isinstance(res.get("zone"), dict) else {}
        dom = str(z.get("domain") or body.get("domain") or "")
        _record_audit(
            req.data_dir,
            req.actor(),
            "dns_zone_save",
            dom,
            True,
            {"provider_id": str(z.get("provider_id") or ""), "record_count": len(z.get("records") or [])},
        )
    req.send_result(res)


def route_zone_delete(req: Any) -> None:
    dom = str(req.body().get("domain") or "")
    res = delete_zone(req.data_dir, dom)
    if res.get("ok"):
        _record_audit(req.data_dir, req.actor(), "dns_zone_delete", dom, True, {})
    req.send_result(res)


def route_zone_import(req: Any) -> None:
    body = req.body()
    pid = str(body.get("provider_id") or "")
    dom = str(body.get("domain") or "")
    res = import_zone(req.data_dir, pid, dom, zone_text=str(body.get("zone_text") or ""))
    if res.get("ok"):
        z = res.get("zone") if isinstance(res.get("zone"), dict) else {}
        _record_audit(
            req.data_dir,
            req.actor(),
            "dns_zone_import",
            str(z.get("domain") or dom),
            True,
            {"provider_id": pid, "record_count": len(z.get("records") or [])},
        )
    req.send_result(res)


def route_preview(req: Any) -> None:
    body = req.body(allow_empty=True)
    req.send_result(preview_changes(req.data_dir, domain=str(body.get("domain") or ""), actor=req.actor()))


def route_push(req: Any) -> None:
    body = req.body(allow_empty=True)
    if body.get("confirm") is not True:
        req.send(400, {"ok": False, "confirm_required": True, "error_key": "dnsCtlErrPushConfirm",
                       "error": "Confirm the push first: it changes live DNS records."})
        return
    ok, stp = req.require_step_up(body, "Fresh Step-Up verification is required to push DNS zone changes.", _STEP_UP_KEY)
    if not ok:
        return
    req.send_result(push_changes(req.data_dir, domain=str(body.get("domain") or ""), actor=req.actor(stp)))


ROUTES = [
    ("GET", "/api/v87/dns/state", route_state, "dns_zones"),
    ("POST", "/api/v87/dns/provider/save", route_provider_save, "dns_zones"),
    ("POST", "/api/v87/dns/provider/delete", route_provider_delete, "dns_zones"),
    ("POST", "/api/v87/dns/zone/save", route_zone_save, "dns_zones"),
    ("POST", "/api/v87/dns/zone/delete", route_zone_delete, "dns_zones"),
    ("POST", "/api/v87/dns/zone/import", route_zone_import, "dns_zones"),
    ("POST", "/api/v87/dns/preview", route_preview, "dns_zones"),
    ("POST", "/api/v87/dns/push", route_push, "dns_zones"),
]
