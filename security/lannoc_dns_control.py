#!/usr/bin/env python3
"""Z9 Control Center — Domain & DNS Zone Management (DNSControl) + ACME DNS-01 Renewals.

Wraps the unmodified upstream DNSControl binary (`dnscontrol`) for multi-provider DNS zone
management (40+ DNS providers) and optional `lego` ACME client for zero-port-80 Let's Encrypt
DNS-01 certificate issuance and renewal (including wildcard certificates), reusing the exact
same DNS provider credentials stored with 0600 permissions inside DATA_DIR.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOCK = threading.RLock()

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")
_DOMAIN_RE = re.compile(r"^(?:\*\.)?(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$")
_LABEL_RE = re.compile(r"^(?:@|\*|(?:_?[A-Za-z0-9*](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9])?)(?:\._?[A-Za-z0-9*](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9])?)*)$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ALLOWED_RECORD_TYPES: tuple[str, ...] = ("A", "AAAA", "CNAME", "TXT", "MX", "SRV", "CAA", "NS", "PTR")
ALLOWED_DEPLOY_TARGETS: tuple[str, ...] = ("export_only", "z9_tls", "custom_dir", "rmm_endpoint")

# Curated upstream DNSControl providers + their corresponding lego DNS-01 provider codes & env mappings.
DNS_PROVIDERS: dict[str, dict[str, Any]] = {
    "CLOUDFLAREAPI": {
        "label": "Cloudflare",
        "dnscontrol_type": "CLOUDFLAREAPI",
        "lego_code": "cloudflare",
        "fields": [
            {"key": "apitoken", "label": "API Token", "secret": True, "required": True, "lego_env": "CF_DNS_API_TOKEN"},
            {"key": "accountid", "label": "Account ID (optional)", "secret": False, "required": False, "lego_env": ""},
        ],
    },
    "HETZNER": {
        "label": "Hetzner DNS",
        "dnscontrol_type": "HETZNER",
        "lego_code": "hetzner",
        "fields": [
            {"key": "api_key", "label": "API Token", "secret": True, "required": True, "lego_env": "HETZNER_API_KEY"},
        ],
    },
    "ROUTE53": {
        "label": "AWS Route 53",
        "dnscontrol_type": "ROUTE53",
        "lego_code": "route53",
        "fields": [
            {"key": "KeyId", "label": "AWS Access Key ID", "secret": False, "required": True, "lego_env": "AWS_ACCESS_KEY_ID"},
            {"key": "SecretKey", "label": "AWS Secret Access Key", "secret": True, "required": True, "lego_env": "AWS_SECRET_ACCESS_KEY"},
        ],
    },
    "DIGITALOCEAN": {
        "label": "DigitalOcean",
        "dnscontrol_type": "DIGITALOCEAN",
        "lego_code": "digitalocean",
        "fields": [
            {"key": "token", "label": "API Token", "secret": True, "required": True, "lego_env": "DO_AUTH_TOKEN"},
        ],
    },
    "PORKBUN": {
        "label": "Porkbun",
        "dnscontrol_type": "PORKBUN",
        "lego_code": "porkbun",
        "fields": [
            {"key": "api_key", "label": "API Key", "secret": True, "required": True, "lego_env": "PORKBUN_API_KEY"},
            {"key": "secret_key", "label": "Secret Key", "secret": True, "required": True, "lego_env": "PORKBUN_SECRET_API_KEY"},
        ],
    },
    "POWERDNS": {
        "label": "PowerDNS",
        "dnscontrol_type": "POWERDNS",
        "lego_code": "pdns",
        "fields": [
            {"key": "apiUrl", "label": "API URL (https://...)", "secret": False, "required": True, "lego_env": "PDNS_API_URL"},
            {"key": "apiKey", "label": "API Key", "secret": True, "required": True, "lego_env": "PDNS_API_KEY"},
            {"key": "serverName", "label": "Server Name (default: localhost)", "secret": False, "required": False, "lego_env": ""},
        ],
    },
    "BIND": {
        "label": "BIND / RFC 2136",
        "dnscontrol_type": "BIND",
        "lego_code": "rfc2136",
        "fields": [
            {"key": "server", "label": "Nameserver (host:port)", "secret": False, "required": True, "lego_env": "RFC2136_NAMESERVER"},
            {"key": "tsig_name", "label": "TSIG Key Name", "secret": False, "required": False, "lego_env": "RFC2136_TSIG_KEY"},
            {"key": "tsig_secret", "label": "TSIG Secret", "secret": True, "required": False, "lego_env": "RFC2136_TSIG_SECRET"},
            {"key": "tsig_algo", "label": "TSIG Algorithm (e.g. hmac-sha256.)", "secret": False, "required": False, "lego_env": "RFC2136_TSIG_ALGORITHM"},
        ],
    },
    "AZURE_DNS": {
        "label": "Azure DNS",
        "dnscontrol_type": "AZURE_DNS",
        "lego_code": "azuredns",
        "fields": [
            {"key": "SubscriptionID", "label": "Subscription ID", "secret": False, "required": True, "lego_env": "AZURE_SUBSCRIPTION_ID"},
            {"key": "ResourceGroup", "label": "Resource Group", "secret": False, "required": True, "lego_env": "AZURE_RESOURCE_GROUP"},
            {"key": "TenantID", "label": "Tenant ID", "secret": False, "required": True, "lego_env": "AZURE_TENANT_ID"},
            {"key": "ClientID", "label": "Client ID", "secret": False, "required": True, "lego_env": "AZURE_CLIENT_ID"},
            {"key": "ClientSecret", "label": "Client Secret", "secret": True, "required": True, "lego_env": "AZURE_CLIENT_SECRET"},
        ],
    },
    "GCLOUD": {
        "label": "Google Cloud DNS",
        "dnscontrol_type": "GCLOUD",
        "lego_code": "gcloud",
        "fields": [
            {"key": "project_id", "label": "GCP Project ID", "secret": False, "required": True, "lego_env": "GCE_PROJECT"},
            {"key": "client_email", "label": "Service Account Email", "secret": False, "required": True, "lego_env": ""},
            {"key": "private_key", "label": "Service Account Private Key / JSON", "secret": True, "required": True, "lego_env": "GCE_SERVICE_ACCOUNT"},
        ],
    },
    "LINODE": {
        "label": "Linode / Akamai",
        "dnscontrol_type": "LINODE",
        "lego_code": "linodev4",
        "fields": [
            {"key": "token", "label": "Personal Access Token", "secret": True, "required": True, "lego_env": "LINODE_TOKEN"},
        ],
    },
    "OVH": {
        "label": "OVH",
        "dnscontrol_type": "OVH",
        "lego_code": "ovh",
        "fields": [
            {"key": "app-key", "label": "Application Key", "secret": False, "required": True, "lego_env": "OVH_APPLICATION_KEY"},
            {"key": "app-secret-key", "label": "Application Secret", "secret": True, "required": True, "lego_env": "OVH_APPLICATION_SECRET"},
            {"key": "consumer-key", "label": "Consumer Key", "secret": True, "required": True, "lego_env": "OVH_CONSUMER_KEY"},
        ],
    },
    "CUSTOM": {
        "label": "Custom DNSControl Provider (40+ supported)",
        "dnscontrol_type": "CUSTOM",
        "lego_code": "",
        "fields": [
            {"key": "custom_type", "label": "DNSControl TYPE (e.g. GANDI_V5, NAMECOM)", "secret": False, "required": True, "lego_env": ""},
            {"key": "lego_code", "label": "lego DNS code (optional)", "secret": False, "required": False, "lego_env": ""},
            {"key": "creds_json", "label": "Provider Credentials JSON object", "secret": True, "required": True, "lego_env": ""},
        ],
    },
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _state_path(data_dir: Path) -> Path:
    return Path(data_dir) / "z9_dns_control.json"


def _work_dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "dnscontrol"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _acme_dir(data_dir: Path) -> Path:
    d = Path(data_dir) / "acme"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _default_state() -> dict[str, Any]:
    return {
        "providers": {},
        "zones": {},
        "acme_certs": {},
        "run_history": [],
        "updated_at": "",
    }


def _load_state(data_dir: Path) -> dict[str, Any]:
    p = _state_path(data_dir)
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                st = _default_state()
                for k in ("providers", "zones", "acme_certs"):
                    if isinstance(raw.get(k), dict):
                        st[k] = raw[k]
                if isinstance(raw.get("run_history"), list):
                    st["run_history"] = raw["run_history"][-50:]
                st["updated_at"] = str(raw.get("updated_at") or "")
                return st
        except Exception:
            pass
    return _default_state()


def _save_state(data_dir: Path, st: dict[str, Any]) -> None:
    st["updated_at"] = _now_iso()
    st["run_history"] = list(st.get("run_history") or [])[-50:]
    p = _state_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(p)


def _find_binary(name: str, data_dir: Path | None = None) -> str:
    if data_dir is not None:
        for ext in ("", ".exe"):
            cand = Path(data_dir) / "bin" / f"{name}{ext}"
            if cand.is_file():
                return str(cand)
    found = shutil.which(name)
    return found or ""


def detect_binaries(data_dir: Path | None = None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for tool, ver_args in (("dnscontrol", ["version"]), ("lego", ["--version"])):
        exe = _find_binary(tool, data_dir)
        info = {"installed": bool(exe), "path": exe, "version": ""}
        if exe:
            try:
                proc = subprocess.run([exe, *ver_args], capture_output=True, text=True, timeout=5)
                ver_line = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip().splitlines()
                info["version"] = (ver_line[0].strip()[:120] if ver_line else "")
            except Exception:
                info["version"] = ""
        out[tool] = info
    return out


def _provider_secret_keys(ptype: str) -> set[str]:
    spec = DNS_PROVIDERS.get(ptype) or DNS_PROVIDERS["CUSTOM"]
    return {f["key"] for f in spec["fields"] if f.get("secret")}


def _redact_provider(pid: str, prov: dict[str, Any]) -> dict[str, Any]:
    ptype = str(prov.get("type") or "CUSTOM")
    secret_keys = _provider_secret_keys(ptype)
    creds_in = prov.get("creds") if isinstance(prov.get("creds"), dict) else {}
    redacted_creds: dict[str, Any] = {}
    has_secret = False
    for k, v in creds_in.items():
        if k in secret_keys or any(tok in k.lower() for tok in ("secret", "token", "key", "pass")):
            if str(v or "").strip():
                redacted_creds[k] = "********"
                has_secret = True
            else:
                redacted_creds[k] = ""
        else:
            redacted_creds[k] = str(v or "")
    return {
        "id": pid,
        "name": str(prov.get("name") or pid),
        "type": ptype,
        "lego_code": str(prov.get("lego_code") or (DNS_PROVIDERS.get(ptype) or {}).get("lego_code") or ""),
        "creds": redacted_creds,
        "has_secret": has_secret,
        "updated_at": str(prov.get("updated_at") or ""),
    }


def _record_audit(data_dir: Path, actor: str, action: str, detail: dict[str, Any]) -> None:
    try:
        import lannoc_security_ops as _sec
        if hasattr(_sec, "append_compliance_audit"):
            _sec.append_compliance_audit(data_dir, actor, action, detail)
    except Exception:
        pass


def _scrub_secrets(text: str, st: dict[str, Any]) -> str:
    if not text:
        return ""
    out = text
    for prov in (st.get("providers") or {}).values():
        creds = prov.get("creds") if isinstance(prov.get("creds"), dict) else {}
        for k, v in creds.items():
            sv = str(v or "").strip()
            if len(sv) >= 6 and any(tok in k.lower() for tok in ("secret", "token", "key", "pass")):
                out = out.replace(sv, "********")
    return out


def _validate_record(rec: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
    if not isinstance(rec, dict):
        return None, "Record must be an object."
    rtype = str(rec.get("type") or "").strip().upper()
    if rtype not in ALLOWED_RECORD_TYPES:
        return None, f"Unsupported record type '{rtype}'. Allowed: {', '.join(ALLOWED_RECORD_TYPES)}"
    name = str(rec.get("name") or "@").strip()
    if not name or not _LABEL_RE.match(name):
        return None, f"Invalid record label '{name}'."
    value = str(rec.get("value") or "").strip()
    if not value or any(ord(c) < 32 for c in value):
        return None, f"Invalid record value for {rtype} '{name}'."
    try:
        ttl = int(rec.get("ttl") if rec.get("ttl") is not None else 300)
    except (TypeError, ValueError):
        return None, f"Invalid TTL for {rtype} '{name}'."
    ttl = max(30, min(86400, ttl))
    clean: dict[str, Any] = {
        "type": rtype,
        "name": name,
        "value": value,
        "ttl": ttl,
    }
    if rtype == "MX":
        try:
            prio = int(rec.get("priority") if rec.get("priority") is not None else 10)
        except (TypeError, ValueError):
            return None, f"Invalid MX priority for '{name}'."
        clean["priority"] = max(0, min(65535, prio))
    elif rtype == "SRV":
        for fk, default in (("priority", 10), ("weight", 5), ("port", 443)):
            try:
                val = int(rec.get(fk) if rec.get(fk) is not None else default)
            except (TypeError, ValueError):
                return None, f"Invalid SRV {fk} for '{name}'."
            clean[fk] = max(0, min(65535, val))
    elif rtype == "CAA":
        tag = str(rec.get("tag") or "issue").strip().lower()
        if tag not in ("issue", "issuewild", "iodef"):
            return None, f"Invalid CAA tag '{tag}'."
        clean["tag"] = tag
    if rec.get("proxied") is not None:
        clean["proxied"] = bool(rec.get("proxied"))
    return clean, ""


def generate_dnscontrol_files(data_dir: Path, st: dict[str, Any] | None = None) -> dict[str, Any]:
    """Generate deterministic `dnsconfig.js` and `0600` `creds.json` inside `DATA_DIR/dnscontrol/`."""
    with _LOCK:
        state = st if st is not None else _load_state(data_dir)
        wd = _work_dir(data_dir)

        creds_obj: dict[str, dict[str, Any]] = {}
        prov_lines = [
            "// Generated by Z9 Control Center — do not hand-edit (managed via Settings -> DNS Zones)",
            "var REG_NONE = NewRegistrar(\"none\");",
        ]
        prov_var_map: dict[str, str] = {}

        for pid, prov in sorted((state.get("providers") or {}).items()):
            ptype = str(prov.get("type") or "CUSTOM")
            raw_creds = prov.get("creds") if isinstance(prov.get("creds"), dict) else {}
            if ptype == "CUSTOM":
                dc_type = str(raw_creds.get("custom_type") or "NONE").strip().upper()
                extra: dict[str, Any] = {}
                try:
                    parsed = json.loads(str(raw_creds.get("creds_json") or "{}"))
                    if isinstance(parsed, dict):
                        extra = parsed
                except Exception:
                    extra = {}
                entry = {"TYPE": dc_type, **extra}
            else:
                dc_type = (DNS_PROVIDERS.get(ptype) or {}).get("dnscontrol_type") or ptype
                entry = {"TYPE": dc_type}
                for k, v in raw_creds.items():
                    if str(v or "").strip():
                        entry[k] = str(v)
            creds_obj[pid] = entry
            var_name = "DSP_" + re.sub(r"[^A-Za-z0-9_]", "_", pid).upper()
            prov_var_map[pid] = var_name
            prov_lines.append(f"var {var_name} = NewDnsProvider({json.dumps(pid)});")

        zone_blocks: list[str] = []
        for domain, z in sorted((state.get("zones") or {}).items()):
            pid = str(z.get("provider_id") or "")
            dsp_var = prov_var_map.get(pid)
            if not dsp_var:
                continue
            default_ttl = max(30, min(86400, int(z.get("default_ttl") or 300)))
            args = [
                json.dumps(domain),
                "REG_NONE",
                f"DnsProvider({dsp_var})",
                f"DefaultTTL({default_ttl})",
            ]
            for rec in (z.get("records") or []):
                rtype = rec.get("type", "A")
                rname = json.dumps(rec.get("name", "@"))
                rval = json.dumps(rec.get("value", ""))
                mods: list[str] = []
                rttl = int(rec.get("ttl") or default_ttl)
                if rttl != default_ttl:
                    mods.append(f"TTL({rttl})")
                if rec.get("proxied") is True and (state["providers"].get(pid, {}).get("type") == "CLOUDFLAREAPI"):
                    mods.append("CF_PROXY_ON")
                elif rec.get("proxied") is False and (state["providers"].get(pid, {}).get("type") == "CLOUDFLAREAPI"):
                    mods.append("CF_PROXY_OFF")
                mod_suffix = (", " + ", ".join(mods)) if mods else ""
                if rtype == "MX":
                    prio = int(rec.get("priority", 10))
                    args.append(f"MX({rname}, {prio}, {rval}{mod_suffix})")
                elif rtype == "SRV":
                    args.append(
                        f"SRV({rname}, {int(rec.get('priority', 10))}, {int(rec.get('weight', 5))}, "
                        f"{int(rec.get('port', 443))}, {rval}{mod_suffix})"
                    )
                elif rtype == "CAA":
                    tag = json.dumps(rec.get("tag", "issue"))
                    args.append(f"CAA({rname}, {tag}, {rval}{mod_suffix})")
                else:
                    args.append(f"{rtype}({rname}, {rval}{mod_suffix})")
            zone_blocks.append("D(\n  " + ",\n  ".join(args) + "\n);")

        dnsconfig_js = "\n".join(prov_lines) + ("\n\n" + "\n\n".join(zone_blocks) if zone_blocks else "\n") + "\n"

        creds_path = wd / "creds.json"
        cfg_path = wd / "dnsconfig.js"
        tmp_creds = creds_path.with_suffix(".tmp")
        tmp_creds.write_text(json.dumps(creds_obj, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp_creds, 0o600)
        except OSError:
            pass
        tmp_creds.replace(creds_path)

        tmp_cfg = cfg_path.with_suffix(".tmp")
        tmp_cfg.write_text(dnsconfig_js, encoding="utf-8")
        tmp_cfg.replace(cfg_path)

        return {
            "creds_path": str(creds_path),
            "config_path": str(cfg_path),
            "dnsconfig_js": dnsconfig_js,
            "zone_count": len(zone_blocks),
        }


def get_dns_control_state(data_dir: Path) -> dict[str, Any]:
    with _LOCK:
        st = _load_state(data_dir)
        gen = generate_dnscontrol_files(data_dir, st)
        providers = [_redact_provider(pid, p) for pid, p in sorted(st["providers"].items())]
        zones = sorted(st["zones"].values(), key=lambda z: str(z.get("domain") or ""))
        certs = sorted(st["acme_certs"].values(), key=lambda c: str(c.get("id") or ""))
        return {
            "ok": True,
            "binaries": detect_binaries(data_dir),
            "provider_catalog": DNS_PROVIDERS,
            "record_types": list(ALLOWED_RECORD_TYPES),
            "deploy_targets": list(ALLOWED_DEPLOY_TARGETS),
            "providers": providers,
            "zones": zones,
            "acme_certs": certs,
            "dnsconfig_js": gen["dnsconfig_js"],
            "run_history": list(reversed(st.get("run_history") or []))[:25],
            "updated_at": st.get("updated_at") or "",
        }


def save_provider(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        return {"ok": False, "error": "Invalid JSON body."}
    pid = str(body.get("id") or "").strip().lower()
    if not pid:
        pid = re.sub(r"[^a-z0-9_-]+", "_", str(body.get("name") or "").strip().lower()).strip("_")
    if not pid or not _ID_RE.match(pid):
        return {"ok": False, "error": "Provider ID must be 1-48 alphanumeric/dash/underscore characters."}
    ptype = str(body.get("type") or "CLOUDFLAREAPI").strip().upper()
    if ptype not in DNS_PROVIDERS:
        return {"ok": False, "error": f"Unknown DNS provider type '{ptype}'."}

    with _LOCK:
        st = _load_state(data_dir)
        existing = st["providers"].get(pid) if isinstance(st["providers"].get(pid), dict) else {}
        existing_creds = existing.get("creds") if isinstance(existing.get("creds"), dict) else {}
        incoming_creds = body.get("creds") if isinstance(body.get("creds"), dict) else {}

        secret_keys = _provider_secret_keys(ptype)
        merged_creds: dict[str, str] = {}
        spec_fields = DNS_PROVIDERS[ptype]["fields"]
        allowed_keys = {f["key"] for f in spec_fields}
        for f in spec_fields:
            k = f["key"]
            raw_val = incoming_creds.get(k)
            val = "" if raw_val is None else str(raw_val).strip()
            if k in secret_keys and val in ("", "__KEEP__", "********"):
                val = str(existing_creds.get(k) or "")
            if f.get("required") and not val:
                return {"ok": False, "error": f"Field '{f['label']}' is required for {DNS_PROVIDERS[ptype]['label']}."}
            if val:
                merged_creds[k] = val
        # Keep any extra non-empty keys for custom providers
        for k, v in incoming_creds.items():
            if k not in allowed_keys and str(v or "").strip():
                merged_creds[str(k)] = str(v).strip()

        lego_code = str(body.get("lego_code") or merged_creds.get("lego_code") or DNS_PROVIDERS[ptype]["lego_code"] or "").strip().lower()
        st["providers"][pid] = {
            "id": pid,
            "name": str(body.get("name") or pid).strip()[:80],
            "type": ptype,
            "lego_code": lego_code,
            "creds": merged_creds,
            "updated_at": _now_iso(),
        }
        _save_state(data_dir, st)
        generate_dnscontrol_files(data_dir, st)
        return {"ok": True, "provider": _redact_provider(pid, st["providers"][pid])}


def delete_provider(data_dir: Path, provider_id: str) -> dict[str, Any]:
    pid = str(provider_id or "").strip().lower()
    if not pid:
        return {"ok": False, "error": "provider_id is required."}
    with _LOCK:
        st = _load_state(data_dir)
        if pid not in st["providers"]:
            return {"ok": False, "error": f"Provider '{pid}' not found."}
        in_use_zones = [d for d, z in st["zones"].items() if z.get("provider_id") == pid]
        in_use_certs = [c["id"] for c in st["acme_certs"].values() if c.get("provider_id") == pid]
        if in_use_zones or in_use_certs:
            return {
                "ok": False,
                "error": f"Provider '{pid}' is still referenced by zones ({', '.join(in_use_zones) or 'none'}) or ACME certs ({', '.join(in_use_certs) or 'none'}).",
            }
        del st["providers"][pid]
        _save_state(data_dir, st)
        generate_dnscontrol_files(data_dir, st)
        return {"ok": True, "deleted": pid}


def save_zone(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        return {"ok": False, "error": "Invalid JSON body."}
    domain = str(body.get("domain") or "").strip().lower().rstrip(".")
    if not domain or domain.startswith("*.") or not _DOMAIN_RE.match(domain):
        return {"ok": False, "error": f"Invalid DNS zone domain '{domain}'."}
    pid = str(body.get("provider_id") or "").strip().lower()
    with _LOCK:
        st = _load_state(data_dir)
        if pid not in st["providers"]:
            return {"ok": False, "error": f"DNS provider '{pid}' not found. Configure a provider first."}
        try:
            default_ttl = max(30, min(86400, int(body.get("default_ttl") or 300)))
        except (TypeError, ValueError):
            return {"ok": False, "error": "Invalid default_ttl."}

        raw_records = body.get("records") if isinstance(body.get("records"), list) else []
        clean_records: list[dict[str, Any]] = []
        seen: set[tuple[Any, ...]] = set()
        for r in raw_records:
            clean, err = _validate_record(r)
            if err or clean is None:
                return {"ok": False, "error": err or "Invalid record."}
            dedup_key = (clean["type"], clean["name"], clean["value"], clean.get("priority"), clean.get("port"), clean.get("tag"))
            if dedup_key not in seen:
                seen.add(dedup_key)
                clean_records.append(clean)

        st["zones"][domain] = {
            "domain": domain,
            "provider_id": pid,
            "default_ttl": default_ttl,
            "records": clean_records,
            "notes": str(body.get("notes") or "")[:300],
            "updated_at": _now_iso(),
        }
        _save_state(data_dir, st)
        gen = generate_dnscontrol_files(data_dir, st)
        return {"ok": True, "zone": st["zones"][domain], "dnsconfig_js": gen["dnsconfig_js"]}


def delete_zone(data_dir: Path, domain: str) -> dict[str, Any]:
    dom = str(domain or "").strip().lower().rstrip(".")
    with _LOCK:
        st = _load_state(data_dir)
        if dom not in st["zones"]:
            return {"ok": False, "error": f"Zone '{dom}' not found."}
        del st["zones"][dom]
        _save_state(data_dir, st)
        generate_dnscontrol_files(data_dir, st)
        return {"ok": True, "deleted": dom}


def parse_zone_records_text(raw_text: str) -> list[dict[str, Any]]:
    """Parse records from either DNSControl `get-zones --format=js` output or simple BIND zone lines."""
    records: list[dict[str, Any]] = []
    if not raw_text:
        return records
    # 1. DNSControl JS DSL lines: A("www", "192.0.2.10"), MX("@", 10, "mail.example.com."), etc.
    js_simple = re.compile(r'\b(A|AAAA|CNAME|TXT|NS|PTR)\(\s*"([^"]+)"\s*,\s*"([^"]+)"(?:[^)]*?TTL\((\d+)\))?')
    js_mx = re.compile(r'\bMX\(\s*"([^"]+)"\s*,\s*(\d+)\s*,\s*"([^"]+)"(?:[^)]*?TTL\((\d+)\))?')
    js_srv = re.compile(r'\bSRV\(\s*"([^"]+)"\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*"([^"]+)"(?:[^)]*?TTL\((\d+)\))?')
    js_caa = re.compile(r'\bCAA\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"(?:[^)]*?TTL\((\d+)\))?')

    for m in js_simple.finditer(raw_text):
        records.append({"type": m.group(1), "name": m.group(2), "value": m.group(3), "ttl": int(m.group(4) or 300)})
    for m in js_mx.finditer(raw_text):
        records.append({"type": "MX", "name": m.group(1), "priority": int(m.group(2)), "value": m.group(3), "ttl": int(m.group(4) or 300)})
    for m in js_srv.finditer(raw_text):
        records.append({"type": "SRV", "name": m.group(1), "priority": int(m.group(2)), "weight": int(m.group(3)), "port": int(m.group(4)), "value": m.group(5), "ttl": int(m.group(6) or 300)})
    for m in js_caa.finditer(raw_text):
        records.append({"type": "CAA", "name": m.group(1), "tag": m.group(2), "value": m.group(3), "ttl": int(m.group(4) or 300)})

    if records:
        return records

    # 2. Fallback: standard BIND zone file lines (`www 300 IN A 192.0.2.10`)
    bind_re = re.compile(r'^\s*([^\s;]+)\s+(?:(\d+)\s+)?(?:IN\s+)?(A|AAAA|CNAME|TXT|MX|NS|PTR)\s+(.+?)\s*$', re.I)
    for line in raw_text.splitlines():
        line = line.strip()
        if not line or line.startswith((";", "$")):
            continue
        m = bind_re.match(line)
        if not m:
            continue
        lbl = m.group(1).rstrip(".") or "@"
        ttl = int(m.group(2) or 300)
        rt = m.group(3).upper()
        val = m.group(4).strip().strip('"')
        if rt == "MX":
            parts = val.split(None, 1)
            if len(parts) == 2 and parts[0].isdigit():
                records.append({"type": "MX", "name": lbl, "priority": int(parts[0]), "value": parts[1], "ttl": ttl})
        else:
            records.append({"type": rt, "name": lbl, "value": val, "ttl": ttl})
    return records


def import_zone(data_dir: Path, provider_id: str, domain: str, zone_text: str = "") -> dict[str, Any]:
    dom = str(domain or "").strip().lower().rstrip(".")
    pid = str(provider_id or "").strip().lower()
    if not dom or dom.startswith("*.") or not _DOMAIN_RE.match(dom):
        return {"ok": False, "error": f"Invalid domain '{dom}'."}
    with _LOCK:
        st = _load_state(data_dir)
        if pid not in st["providers"]:
            return {"ok": False, "error": f"Provider '{pid}' not found."}
        gen = generate_dnscontrol_files(data_dir, st)

    raw_output = str(zone_text or "")
    source = "text"
    if not raw_output.strip():
        exe = _find_binary("dnscontrol", data_dir)
        if not exe:
            return {
                "ok": False,
                "binary_missing": True,
                "error": "dnscontrol binary not found on PATH (or DATA_DIR/bin). Install upstream DNSControl or paste BIND/JS zone text to import offline.",
            }
        source = "dnscontrol_get_zones"
        cmd = [exe, "get-zones", "--format=js", "--creds", gen["creds_path"], pid, "-", dom]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except Exception as exc:
            return {"ok": False, "error": f"dnscontrol get-zones failed: {exc}"}
        if proc.returncode != 0:
            err_txt = _scrub_secrets((proc.stderr or proc.stdout or "").strip(), _load_state(data_dir))
            return {"ok": False, "error": f"dnscontrol get-zones exited {proc.returncode}: {err_txt[:400]}"}
        raw_output = proc.stdout or ""

    parsed = parse_zone_records_text(raw_output)
    saved = save_zone(data_dir, {"domain": dom, "provider_id": pid, "records": parsed})
    if not saved.get("ok"):
        return saved
    return {
        "ok": True,
        "source": source,
        "imported_count": len(saved["zone"]["records"]),
        "zone": saved["zone"],
    }


def _run_dnscontrol(data_dir: Path, subcommand: str, domain: str = "", actor: str = "admin") -> dict[str, Any]:
    assert subcommand in ("preview", "push")
    dom = str(domain or "").strip().lower().rstrip(".")
    if dom and not _DOMAIN_RE.match(dom):
        return {"ok": False, "error": f"Invalid domain filter '{dom}'."}
    with _LOCK:
        st = _load_state(data_dir)
        gen = generate_dnscontrol_files(data_dir, st)

    exe = _find_binary("dnscontrol", data_dir)
    if not exe:
        return {
            "ok": True if subcommand == "preview" else False,
            "binary_missing": True,
            "subcommand": subcommand,
            "dnsconfig_js": gen["dnsconfig_js"],
            "output": "dnscontrol binary is not installed on this host. Install upstream DNSControl (https://docs.dnscontrol.org/getting-started/getting-started) to execute live preview/push against your DNS provider.",
            "error": "" if subcommand == "preview" else "dnscontrol binary not installed on host.",
        }

    cmd = [exe, subcommand, "--creds", gen["creds_path"], "--config", gen["config_path"]]
    if dom:
        cmd.extend(["--domains", dom])
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    except Exception as exc:
        return {"ok": False, "subcommand": subcommand, "error": f"dnscontrol {subcommand} failed: {exc}"}

    combined = _scrub_secrets(((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip(), st)
    ok = proc.returncode == 0
    rec = {
        "ts": _now_iso(),
        "kind": f"dnscontrol_{subcommand}",
        "domain": dom or "*",
        "actor": actor,
        "ok": ok,
        "exit_code": proc.returncode,
        "summary": combined[:600],
    }
    with _LOCK:
        st2 = _load_state(data_dir)
        st2["run_history"].append(rec)
        _save_state(data_dir, st2)
    if subcommand == "push":
        _record_audit(data_dir, actor, "dns_control_push", {"domain": dom or "*", "ok": ok, "exit_code": proc.returncode})
    return {
        "ok": ok,
        "binary_missing": False,
        "subcommand": subcommand,
        "exit_code": proc.returncode,
        "output": combined[:8000],
        "dnsconfig_js": gen["dnsconfig_js"],
    }


def preview_changes(data_dir: Path, domain: str = "", actor: str = "admin") -> dict[str, Any]:
    return _run_dnscontrol(data_dir, "preview", domain=domain, actor=actor)


def push_changes(data_dir: Path, domain: str = "", actor: str = "admin") -> dict[str, Any]:
    return _run_dnscontrol(data_dir, "push", domain=domain, actor=actor)


# ─────────────────────────────────────────────────────────────────────────────
# ACME DNS-01 Let's Encrypt Certificates (reusing DNSControl provider creds)
# ─────────────────────────────────────────────────────────────────────────────

def save_acme_cert(data_dir: Path, body: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(body, dict):
        return {"ok": False, "error": "Invalid JSON body."}
    raw_domains = body.get("domains")
    if isinstance(raw_domains, str):
        raw_domains = [x.strip() for x in re.split(r"[,\s]+", raw_domains) if x.strip()]
    if not isinstance(raw_domains, list) or not raw_domains:
        return {"ok": False, "error": "At least one domain (e.g. z9.example.com or *.internal.example.com) is required."}
    domains: list[str] = []
    for d in raw_domains:
        dl = str(d or "").strip().lower().rstrip(".")
        if not dl or not _DOMAIN_RE.match(dl):
            return {"ok": False, "error": f"Invalid ACME domain '{dl}'."}
        if dl not in domains:
            domains.append(dl)

    email = str(body.get("email") or "").strip()
    if not email or not _EMAIL_RE.match(email):
        return {"ok": False, "error": "A valid ACME contact email is required for Let's Encrypt."}

    pid = str(body.get("provider_id") or "").strip().lower()
    deploy_target = str(body.get("deploy_target") or "export_only").strip().lower()
    if deploy_target not in ALLOWED_DEPLOY_TARGETS:
        deploy_target = "export_only"

    try:
        renew_days = max(5, min(60, int(body.get("renew_before_days") or 30)))
    except (TypeError, ValueError):
        renew_days = 30

    with _LOCK:
        st = _load_state(data_dir)
        if pid not in st["providers"]:
            return {"ok": False, "error": f"DNS provider '{pid}' not found."}
        cid = str(body.get("id") or "").strip().lower()
        if not cid:
            cid = "acme_" + uuid.uuid4().hex[:10]
        if not _ID_RE.match(cid):
            return {"ok": False, "error": "Invalid certificate ID."}
        existing = st["acme_certs"].get(cid) if isinstance(st["acme_certs"].get(cid), dict) else {}
        st["acme_certs"][cid] = {
            "id": cid,
            "domains": domains,
            "email": email,
            "provider_id": pid,
            "staging": bool(body.get("staging", False)),
            "auto_renew": bool(body.get("auto_renew", True)),
            "renew_before_days": renew_days,
            "deploy_target": deploy_target,
            "deploy_path": str(body.get("deploy_path") or "").strip()[:240],
            "last_status": str(existing.get("last_status") or "pending"),
            "last_renewed_at": str(existing.get("last_renewed_at") or ""),
            "last_error": str(existing.get("last_error") or ""),
            "updated_at": _now_iso(),
        }
        _save_state(data_dir, st)
        return {"ok": True, "cert": st["acme_certs"][cid]}


def delete_acme_cert(data_dir: Path, cert_id: str) -> dict[str, Any]:
    cid = str(cert_id or "").strip().lower()
    with _LOCK:
        st = _load_state(data_dir)
        if cid not in st["acme_certs"]:
            return {"ok": False, "error": f"ACME certificate '{cid}' not found."}
        del st["acme_certs"][cid]
        _save_state(data_dir, st)
        return {"ok": True, "deleted": cid}


def _build_lego_env(prov: dict[str, Any]) -> tuple[str, dict[str, str]]:
    ptype = str(prov.get("type") or "CUSTOM")
    spec = DNS_PROVIDERS.get(ptype) or DNS_PROVIDERS["CUSTOM"]
    lego_code = str(prov.get("lego_code") or spec.get("lego_code") or "").strip().lower()
    creds = prov.get("creds") if isinstance(prov.get("creds"), dict) else {}
    env: dict[str, str] = {}
    for f in spec["fields"]:
        env_key = str(f.get("lego_env") or "").strip()
        if env_key and str(creds.get(f["key"]) or "").strip():
            env[env_key] = str(creds[f["key"]])
    return lego_code, env


def _register_with_tls_radar(data_dir: Path, domains: list[str]) -> None:
    """Ensure issued ACME domains (non-wildcard) are visible in Z9's TLS Certificate Expiry Radar."""
    try:
        import lannoc_tls_radar as _tr
        if not hasattr(_tr, "add_custom_target"):
            return
        for d in domains:
            if not d.startswith("*."):
                _tr.add_custom_target(data_dir, d, 443)
    except Exception:
        pass


def run_acme_renew(data_dir: Path, cert_id: str, dry_run: bool = False, actor: str = "admin") -> dict[str, Any]:
    cid = str(cert_id or "").strip().lower()
    with _LOCK:
        st = _load_state(data_dir)
        cert = st["acme_certs"].get(cid)
        if not isinstance(cert, dict):
            return {"ok": False, "error": f"ACME certificate '{cid}' not found."}
        prov = st["providers"].get(str(cert.get("provider_id") or ""))
        if not isinstance(prov, dict):
            return {"ok": False, "error": "Linked DNS provider no longer exists."}

    lego_code, lego_env = _build_lego_env(prov)
    if not lego_code:
        return {"ok": False, "error": f"Provider '{prov.get('id')}' has no lego DNS-01 provider code configured."}

    acme_root = _acme_dir(data_dir)
    cmd = ["lego", "--accept-tos", "--email", cert["email"], "--dns", lego_code, "--path", str(acme_root)]
    if cert.get("staging"):
        cmd.extend(["--server", "https://acme-staging-v02.api.letsencrypt.org/directory"])
    for d in cert["domains"]:
        cmd.extend(["--domains", d])
    action = "renew" if (acme_root / "certificates" / f"{cert['domains'][0].replace('*', '_')}.crt").exists() else "run"
    cmd.append(action)

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "cert_id": cid,
            "lego_code": lego_code,
            "env_keys": sorted(lego_env.keys()),
            "command_preview": " ".join(cmd),
            "staging": bool(cert.get("staging")),
            "domains": cert["domains"],
        }

    exe = _find_binary("lego", data_dir)
    if not exe:
        return {
            "ok": False,
            "binary_missing": True,
            "cert_id": cid,
            "command_preview": " ".join(cmd),
            "error": "lego ACME binary not found on PATH (or DATA_DIR/bin). Install upstream lego (https://go-acme.github.io/lego/) to issue/renew ACME DNS-01 certificates.",
        }

    run_cmd = [exe, *cmd[1:]]
    proc_env = {**os.environ, **lego_env}
    try:
        proc = subprocess.run(run_cmd, env=proc_env, capture_output=True, text=True, timeout=180)
    except Exception as exc:
        return {"ok": False, "cert_id": cid, "error": f"lego failed: {exc}"}

    output = _scrub_secrets(((proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")).strip(), st)
    ok = proc.returncode == 0
    with _LOCK:
        st2 = _load_state(data_dir)
        if cid in st2["acme_certs"]:
            st2["acme_certs"][cid]["last_status"] = "issued" if ok else "failed"
            st2["acme_certs"][cid]["last_error"] = "" if ok else output[:400]
            if ok:
                st2["acme_certs"][cid]["last_renewed_at"] = _now_iso()
        st2["run_history"].append({
            "ts": _now_iso(),
            "kind": f"acme_{action}",
            "domain": ", ".join(cert["domains"]),
            "actor": actor,
            "ok": ok,
            "exit_code": proc.returncode,
            "summary": output[:600],
        })
        _save_state(data_dir, st2)

    if ok:
        _register_with_tls_radar(data_dir, cert["domains"])
    _record_audit(data_dir, actor, f"acme_dns01_{action}", {"cert_id": cid, "domains": cert["domains"], "ok": ok})
    return {
        "ok": ok,
        "cert_id": cid,
        "exit_code": proc.returncode,
        "output": output[:8000],
    }


def list_due_acme_renewals(data_dir: Path) -> list[str]:
    """Return IDs of auto-renew ACME certs that are due for renewal."""
    with _LOCK:
        st = _load_state(data_dir)
        due: list[str] = []
        now = datetime.now(timezone.utc)
        for cid, cert in st["acme_certs"].items():
            if not cert.get("auto_renew"):
                continue
            last_raw = str(cert.get("last_renewed_at") or "").strip()
            if not last_raw:
                due.append(cid)
                continue
            try:
                last_dt = datetime.fromisoformat(last_raw.replace("Z", "+00:00"))
                # Let's Encrypt certs are valid 90 days; renew when (90 - age) <= renew_before_days
                age_days = (now - last_dt).total_seconds() / 86400.0
                if (90.0 - age_days) <= float(cert.get("renew_before_days") or 30):
                    due.append(cid)
            except Exception:
                due.append(cid)
        return due
