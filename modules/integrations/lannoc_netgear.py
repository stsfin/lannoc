"""Netgear routers over SOAP (port 5000)."""
from __future__ import annotations

import re
import urllib.request
from typing import Any

from lannoc_vendor_http import device_url, failed, nothing, open_device, refused


def probe_netgear_soap(host: str, username: str = "admin", password: str = "", port: int = 5000) -> dict[str, Any]:
    """Authenticate and query Netgear router via SOAP (/soap/server_sa/)."""
    host_s = str(host or "").strip()
    if not host_s:
        return {"ok": False, "error": "Netgear host/IP is required"}
    session_id = "A7D88AE69687E58D9A00"

    def _soap_call(service: str, method: str, body_xml: str) -> str:
        envelope = (
            '<?xml version="1.0" encoding="utf-8" standalone="no"?>'
            '<SOAP-ENV:Envelope xmlns:SOAPSDK1="http://www.w3.org/2001/XMLSchema" '
            'xmlns:SOAPSDK2="http://www.w3.org/2001/XMLSchema-instance" '
            'xmlns:SOAPSDK3="http://schemas.xmlsoap.org/soap/encoding/" '
            'xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">'
            f'<SOAP-ENV:Header><SessionID>{session_id}</SessionID></SOAP-ENV:Header>'
            f'<SOAP-ENV:Body><M1:{method} xmlns:M1="urn:NETGEAR-ROUTER:service:{service}:1">'
            f'{body_xml}</M1:{method}></SOAP-ENV:Body></SOAP-ENV:Envelope>'
        )
        req = urllib.request.Request(
            f"{device_url(host_s, int(port or 5000))}/soap/server_sa/",
            data=envelope.encode("utf-8"),
            headers={
                "Content-Type": "text/xml; charset=utf-8",
                "SOAPAction": f"urn:NETGEAR-ROUTER:service:{service}:1#{method}",
            },
            method="POST",
        )
        with open_device(req, 6) as resp:
            return resp.read().decode("utf-8", errors="replace")

    try:
        from xml.sax.saxutils import escape as _xml_esc
        signed_in = _soap_call("ParentalControl", "Authenticate", f"<NewPassword>{_xml_esc(str(password or ''))}</NewPassword><NewUsername>{_xml_esc(str(username or 'admin'))}</NewUsername>")
        code = re.search(r"<ResponseCode>\s*(\d+)", signed_in)
        if code and int(code.group(1)):
            return refused()
        info_xml = _soap_call("DeviceInfo", "GetInfo", "")
        code = re.search(r"<ResponseCode>\s*(\d+)", info_xml)
        if code and int(code.group(1)):
            return refused() if code.group(1) == "401" else nothing()
        if "GetInfoResponse" not in info_xml and "ModelName" not in info_xml:
            return nothing()
        att_xml = ""
        try:
            att_xml = _soap_call("DeviceInfo", "GetAttachDevice", "")
        except Exception:
            pass
        return {
            "ok": True,
            "protocol": "netgear-soap",
            "host": host_s,
            "deviceInfoXml": info_xml[:20000],
            "attachedDevicesXml": att_xml[:200000],
        }
    except Exception as exc:
        return failed(exc, host_s)
