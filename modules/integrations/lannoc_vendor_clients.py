"""Asks one router, modem or smart-home device of the card *Vendor & IoT APIs*: picks the client of its brand."""
from __future__ import annotations

from typing import Any

from lannoc_common import KeyedError, number_between
from lannoc_fortinet import probe_fortinet_api
from lannoc_homekit import probe_homekit_hap
from lannoc_huawei import probe_huawei_router
from lannoc_linksys import probe_linksys_jnap
from lannoc_netgear import probe_netgear_soap
from lannoc_tplink import probe_tplink_archer_c6u, probe_tplink_cloud, probe_tplink_smarthome
from lannoc_zte import probe_zte_goform


def dispatch_vendor_probe(body: dict[str, Any]) -> dict[str, Any]:
    vendor = str(body.get("vendor") or "").strip().lower()
    host = str(body.get("host") or body.get("ip") or "").strip()
    user = str(body.get("username") or "").strip()
    pw = str(body.get("password") or "")
    tok = str(body.get("apiToken") or body.get("token") or "").strip()
    port = int(number_between("port", body.get("port") or 0, 0, 65535))
    if not host and vendor != "tplink_cloud":
        return KeyedError("hwErrHost", "Enter the device's host name or IP address.").refusal()

    if vendor == "tplink_smarthome":
        return probe_tplink_smarthome(host, port or 9999)
    if vendor == "tplink_cloud":
        return probe_tplink_cloud(user, pw)
    if vendor == "tplink_c6u":
        return probe_tplink_archer_c6u(host, pw, port)
    if vendor == "homekit_hap":
        return probe_homekit_hap(host, port or 51827)
    if vendor == "netgear_soap":
        return probe_netgear_soap(host, user or "admin", pw, port or 5000)
    if vendor == "linksys_jnap":
        return probe_linksys_jnap(host, pw, user or "admin", port)
    if vendor == "fortinet":
        return probe_fortinet_api(host, tok or pw.strip(), port or 443)
    if vendor == "zte_goform":
        return probe_zte_goform(host, pw, port or 80)
    if vendor == "huawei":
        return probe_huawei_router(host, user, pw, port)
    return {"ok": False, "error": f"Unknown vendor: {vendor}"}


# ── Routes (/api/noc/vendor-probe: one-off vendor API test) ──

def _route_vendor_probe(req: Any) -> None:
    req.send(200, dispatch_vendor_probe(req.body(allow_empty=True)))


ROUTES = [
    ("POST", "/api/noc/vendor-probe",  _route_vendor_probe,  None),
]
