"""The test button of PrusaLink, TrueNAS and Windows in Settings (/api/integrations/test)."""
from __future__ import annotations

import json
import re
from typing import Any

from z9_common import build_base_url as _build_base_url, http_get_text as _http_get_text, KeyedError, secret_for, url_host
from z9_integration_settings import windows_logins
from z9_router import error_answer
from z9_truenas_client import _truenas_ws_pool_query
from z9_windows_metrics import _probe_windows_exporter, _probe_windows_powershell_ssh


def _connected(service: str, address: str, detail: str = "") -> dict[str, Any]:
    more = f" ({detail})" if detail else ""
    return {"ok": True, "message": f"Connected to {service} at {address}{more}", "message_key": "integConnected",
            "message_params": {"service": service, "address": address, "detail": more}}


def _pool_names(pools: list[Any]) -> str:
    return ", ".join(str(p.get("name")) for p in pools if isinstance(p, dict) and p.get("name"))


def test_integration_connection(kind: str, host: str, api_key: str = "", port: int = 22, user: str = "") -> dict[str, Any]:
    """Test PrusaLink or TrueNAS SCALE API connectivity and return a concise summary."""
    k = str(kind or "").strip().lower()
    raw_h = str(host or "").strip()
    if not raw_h:
        return KeyedError("hwErrHost", "Enter the device's host name or IP address.").refusal()
    base = raw_h if (raw_h.startswith("http://") or raw_h.startswith("https://")) else (f"https://{url_host(raw_h)}" if k == "truenas" else f"http://{url_host(raw_h)}")
    base = base.rstrip("/")
    if k == "prusa":
        try:
            headers = {"Accept": "application/json"}
            if api_key:
                headers["X-Api-Key"] = str(api_key).strip()
            raw = _http_get_text(f"{base}/api/v1/status", headers=headers, timeout_sec=2.5, insecure_ssl=True, secret_to_redact=str(api_key or ""))
            data = json.loads(raw)
            printer = data.get("printer") if isinstance(data, dict) and isinstance(data.get("printer"), dict) else (data if isinstance(data, dict) else {})
            st = str(printer.get("state") or "Connected")
            return {**_connected("PrusaLink", base, st), "details": data}
        except Exception as exc:
            msg = str(exc or "")
            low = msg.lower()
            if any(tok in low for tok in ("unreachable", "timed out", "timeout", "refused", "errno 113", "errno 111", "errno 10060", "errno 10061", "urlopen error", "reset by peer")):
                return {"ok": False, "offline": True, "error": "PrusaLink 3D Printer is offline", "error_key": "commonWrFailed", "error_params": {"vendor": f"PrusaLink ({base})", "detail": msg}}
            return KeyedError("commonWrFailed", f"PrusaLink ({base}): {msg}", {"vendor": f"PrusaLink ({base})", "detail": msg}).refusal()
    if k == "truenas":
        candidates = [base]  # never http:// on its own: TrueNAS cancels a key it gets that way
        errs: list[str] = []
        headers = {"Accept": "application/json"}
        key_clean = str(api_key or "").strip()
        if key_clean:
            headers["Authorization"] = f"Bearer {key_clean}"
        for cand in candidates:
            try:
                raw = _http_get_text(f"{cand}/api/v2.0/pool", headers=headers, timeout_sec=2.5, insecure_ssl=True, secret_to_redact=key_clean)
                data = json.loads(raw)
                pools = data if isinstance(data, list) else []
                return {**_connected("TrueNAS", cand, _pool_names(pools)), "details": {"pools": len(pools)}}
            except Exception as rest_exc:
                try:
                    ws_pools = _truenas_ws_pool_query(cand, key_clean)
                    return {**_connected("TrueNAS", cand, _pool_names(ws_pools)), "details": {"pools": len(ws_pools)}}
                except Exception as ws_exc:
                    errs.append(f"{cand} (REST: {rest_exc}; WS: {ws_exc})")
        return KeyedError("commonWrFailed", f"TrueNAS did not answer: {' | '.join(errs)}", {"vendor": "TrueNAS", "detail": " | ".join(errs)}).refusal()
    if k == "windows":
        p = int(port or 22)
        why: list[Exception] = []
        if user and api_key and p in (22, 2222):
            try:
                res = _probe_windows_powershell_ssh(raw_h, p, user, str(api_key))
            except Exception as exc:
                res = why.append(exc)
        else:
            res = _probe_windows_exporter(raw_h, p, why=why)
        if not res:
            exc = why[0] if why else KeyedError("metricsErrNothing", "It answered, but gave no readings.")
            return exc.refusal() if isinstance(exc, KeyedError) else KeyedError("commonWrFailed", f"{raw_h}:{p} did not answer: {exc}", {"vendor": f"{raw_h}:{p}", "detail": str(exc)}).refusal()
        parts = []
        if res.get("cpuPct") is not None:
            parts.append(f"CPU {res['cpuPct']}%")
        if res.get("memPct") is not None:
            parts.append(f"RAM {res['memPct']}%")
        if res.get("diskPct") is not None:
            parts.append(f"C: {res['diskPct']}%")
        if res.get("tempC") is not None:
            parts.append(f"{res['tempC']}°C")
        return {**_connected("Windows Server", f"{raw_h}:{p}", ", ".join(parts)), "details": res}
    return KeyedError("integErrKind", "Invalid integration kind.").refusal()


def _route_integration_test(req: Any) -> None:
    """Tries the typed values; what was left out comes from the saved settings."""
    try:
        body = req.body(allow_empty=True)
        kind = str(body.get("kind") or "").strip().lower()
        secret = {"prusa": "prusaApiKey", "truenas": "truenasApiKey", "windows": "windowsPass"}.get(kind)
        if not secret:
            req.send(400, KeyedError("integErrKind", "Invalid integration kind.").refusal())
            return
        saved = req.service("raw_integrations")
        host = str(body.get("host") or saved.get(f"{kind}Host") or "").strip()
        key, old = body.get("apiKey"), str(saved.get(f"{kind}Host") or "")
        if kind == "windows":
            host = re.split(r"[,;\s]+", host)[0]
            login = windows_logins({**saved, "windowsEnabled": True}).get(host.lower())
            key = secret_for(key, saved.get(secret) if not login else login["pass"], host, host if login else old)
        else:
            scheme = "https" if kind == "truenas" else "http"
            key = secret_for(key, saved.get(secret), _build_base_url(host, scheme)[0], _build_base_url(old, scheme)[0])
        if kind == "windows":
            port = int(body.get("port") or saved.get("windowsPort") or 22)
            user = str(body.get("user") or saved.get("windowsUser") or "").strip()
            req.send(200, test_integration_connection(kind, host, key, port=port, user=user))
        else:
            req.send(200, test_integration_connection(kind, host, key))
    except Exception as exc:
        req.send(200, error_answer(exc, "integrations/test"))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("POST", "/api/integrations/test", _route_integration_test, None),
]
