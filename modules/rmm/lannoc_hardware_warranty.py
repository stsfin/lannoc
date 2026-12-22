"""Hardware warranties: entered by hand or looked up at Dell, HP, Lenovo and ASUS by serial number."""
from __future__ import annotations

import json
import re
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lannoc_common import now_iso as _now_iso, read_json as _read_json, write_json as _write_json
from lannoc_rmm_endpoint_tools import allowed, scoped_agent_ids

_LOCK = threading.Lock()


def _warranty_path(data_dir: Path) -> Path:
    return data_dir / "hardware_warranties.json"


def _warranty_api_cfg_path(data_dir: Path) -> Path:
    return data_dir / "warranty_api_config.json"


def get_warranty_api_config(data_dir: Path, redact: bool = True) -> dict[str, Any]:
    cfg = _read_json(_warranty_api_cfg_path(data_dir), {})
    if not isinstance(cfg, dict):
        cfg = {}
    out: dict[str, Any] = {
        "dell_client_id": str(cfg.get("dell_client_id") or ""),
        "dell_has_secret": bool(cfg.get("dell_client_secret")),
        "dell_has_api_key": bool(cfg.get("dell_api_key")),
        "hp_has_api_key": bool(cfg.get("hp_api_key")),
        "hp_has_api_secret": bool(cfg.get("hp_api_secret")),
        "lenovo_has_api_key": bool(cfg.get("lenovo_api_key")),
    }
    if not redact:
        for k in ("dell_client_secret", "dell_api_key", "hp_api_key", "hp_api_secret", "lenovo_api_key"):
            out[k] = str(cfg.get(k) or "")
    return out


def save_warranty_api_config(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    with _LOCK:
        cur = get_warranty_api_config(data_dir, redact=False)
        if "dell_client_id" in payload:
            cur["dell_client_id"] = str(payload.get("dell_client_id") or "").strip()[:160]
        for sk in ("dell_client_secret", "dell_api_key", "hp_api_key", "hp_api_secret", "lenovo_api_key"):
            if sk in payload and str(payload.get(sk) or "") != "__KEEP__":
                cur[sk] = str(payload.get(sk) or "").strip()[:300]
        _write_json(_warranty_api_cfg_path(data_dir), {
            "dell_client_id": cur.get("dell_client_id", ""),
            "dell_client_secret": cur.get("dell_client_secret", ""),
            "dell_api_key": cur.get("dell_api_key", ""),
            "hp_api_key": cur.get("hp_api_key", ""),
            "hp_api_secret": cur.get("hp_api_secret", ""),
            "lenovo_api_key": cur.get("lenovo_api_key", ""),
        })
    return {"ok": True, "config": get_warranty_api_config(data_dir, redact=True)}


def detect_warranty_vendor(manufacturer: str = "", serial: str = "", allow_serial_guess: bool = False) -> str:
    m = str(manufacturer or "").strip().lower()
    if m:
        if any(k in m for k in ("dell", "alienware")):
            return "dell"
        if any(k in m for k in ("hewlett-packard", "hewlett packard", "hpe", "compaq")) or m == "hp" or m.startswith("hp "):
            return "hp"
        if "lenovo" in m:
            return "lenovo"
        if "asus" in m:
            return "asus"
        return ""
    if allow_serial_guess:
        s = str(serial or "").strip().upper()
        if re.match(r"^[A-Z0-9]{7}$", s):
            return "dell"
        if re.match(r"^[A-Z0-9]{10}$", s):
            return "hp"
        if s:
            return "lenovo"
    return ""


def _compute_warranty_status(end_date_str: str, needs_api_key: bool = False) -> str:
    if not end_date_str:
        return "api_key_required" if needs_api_key else "unknown"
    try:
        dt = datetime.strptime(end_date_str[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        days_left = (dt - datetime.now(timezone.utc)).days
        if days_left < 0:
            return "expired"
        if days_left <= 90:
            return "expiring_soon"
        return "active"
    except Exception:
        return "api_key_required" if needs_api_key else "unknown"


def list_hardware_warranties(data_dir: Path) -> dict[str, Any]:
    db = _read_json(_warranty_path(data_dir), {})
    items = []
    if isinstance(db, dict):
        for k, rec in db.items():
            if not isinstance(rec, dict):
                continue
            r = dict(rec)
            r["status"] = _compute_warranty_status(str(r.get("warranty_end") or ""), bool(r.get("needs_api_key")))
            items.append(r)
    return {"ok": True, "items": items, "count": len(items), "api_config": get_warranty_api_config(data_dir, redact=True)}


def save_hardware_warranty(data_dir: Path, payload: dict[str, Any]) -> dict[str, Any]:
    dev_id = str(payload.get("device_id") or payload.get("agent_id") or "").strip()
    serial = str(payload.get("serial") or "").strip().upper()
    if not dev_id and not serial:
        return {"ok": False, "error": "device_id or serial is required", "error_key": "v60ErrWrSerial"}
    key = dev_id or serial
    needs_key = bool(payload.get("needs_api_key"))
    rec = {
        "id": key,
        "device_id": dev_id,
        "hostname": str(payload.get("hostname") or key).strip(),
        "vendor": str(payload.get("vendor") or "Auto").strip(),
        "model": str(payload.get("model") or "").strip(),
        "serial": serial,
        "purchase_date": str(payload.get("purchase_date") or "").strip()[:10],
        "warranty_end": str(payload.get("warranty_end") or "").strip()[:10],
        "support_tier": str(payload.get("support_tier") or "").strip(),
        "source": str(payload.get("source") or "manual").strip(),
        "portal_url": str(payload.get("portal_url") or "").strip(),
        "needs_api_key": needs_key,
        "api_note": str(payload.get("api_note") or "").strip()[:240],
        "updated_at": _now_iso(),
    }
    rec["status"] = _compute_warranty_status(rec["warranty_end"], needs_key)
    with _LOCK:
        db = _read_json(_warranty_path(data_dir), {})
        if not isinstance(db, dict):
            db = {}
        db[key] = rec
        _write_json(_warranty_path(data_dir), db)
    return {"ok": True, "item": rec}


def _extract_iso_dates(obj: Any) -> list[str]:
    found: list[str] = []
    if isinstance(obj, str):
        for m in re.findall(r"\b(20\d{2}-\d{2}-\d{2})\b", obj):
            found.append(m)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if any(w in kl for w in ("end", "expir", "validto")) and isinstance(v, str):
                m = re.search(r"(20\d{2}-\d{2}-\d{2})", v)
                if m:
                    found.append(m.group(1))
            elif isinstance(v, (dict, list)):
                found.extend(_extract_iso_dates(v))
    elif isinstance(obj, list):
        for it in obj:
            found.extend(_extract_iso_dates(it))
    return found


def lookup_hardware_warranty(
    data_dir: Path,
    vendor: str,
    serial: str,
    device_id: str = "",
    hostname: str = "",
    api_key: str = "",
    manufacturer: str = "",
) -> dict[str, Any]:
    """Lookup warranty for Dell, HP, or Lenovo by serial number using saved or supplied API credentials."""
    v_in = str(vendor or "").strip().lower()
    s = str(serial or "").strip().upper()
    if not s:
        return {"ok": False, "error": "Serial number / Service Tag is required", "error_key": "v60ErrWrSerial"}
    if v_in in ("dell", "hp", "lenovo", "asus"):
        v = v_in
    elif manufacturer:
        v = detect_warranty_vendor(manufacturer, s, allow_serial_guess=False)
        if not v:
            return {"ok": False, "unsupported_vendor": True, "vendor": manufacturer, "error": f"Warranty lookup is supported for Dell, HP, Lenovo, and ASUS (detected: {manufacturer})",
                    "error_key": "v60ErrWrVendor", "error_params": {"vendor": manufacturer}}
    else:
        v = detect_warranty_vendor("", s, allow_serial_guess=True)

    vendor_display = {"dell": "Dell", "hp": "HP", "lenovo": "Lenovo", "asus": "ASUS"}.get(v, v.title())
    portal_urls = {
        "dell": f"https://www.dell.com/support/home/en-us/product-support/servicetag/{urllib.parse.quote(s)}/overview",
        "hp": f"https://support.hp.com/us-en/check-warranty?serial={urllib.parse.quote(s)}",
        "lenovo": f"https://pcsupport.lenovo.com/us/en/warranty-lookup#/{urllib.parse.quote(s)}",
        "asus": "https://www.asus.com/support/warranty-status-inquiry/",
    }
    cfg = get_warranty_api_config(data_dir, redact=False)
    res_meta: dict[str, Any] = {
        "vendor": vendor_display,
        "serial": s,
        "portal_url": portal_urls.get(v, ""),
        "lookup_mode": "portal_assisted",
        "warranty_end": "",
        "support_tier": "",
        "needs_api_key": False,
        "api_note": "",
    }

    if v == "dell":
        bearer = str(api_key or cfg.get("dell_api_key") or "").strip()
        if not bearer and cfg.get("dell_client_id") and cfg.get("dell_client_secret"):
            try:
                tok_body = urllib.parse.urlencode({
                    "grant_type": "client_credentials",
                    "client_id": cfg["dell_client_id"],
                    "client_secret": cfg["dell_client_secret"],
                }).encode("utf-8")
                treq = urllib.request.Request(
                    "https://apigtwb2c.us.dell.com/auth/oauth/v2/token",
                    data=tok_body,
                    headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                )
                with urllib.request.urlopen(treq, timeout=8.0) as tresp:
                    tdata = json.loads(tresp.read().decode("utf-8", errors="replace"))
                    bearer = str(tdata.get("access_token") or "").strip()
            except Exception as exc:
                res_meta["api_note"] = f"Dell OAuth failed: {exc}"
        if bearer:
            try:
                req = urllib.request.Request(
                    f"https://apigtwb2c.us.dell.com/PROD/sbil/eapi/v5/asset-entitlements?servicetags={urllib.parse.quote(s)}",
                    headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if isinstance(data, list) and data and isinstance(data[0], dict):
                    ents = data[0].get("entitlements") or []
                    ends = [e for e in ents if isinstance(e, dict) and e.get("endDate")]
                    if ends:
                        last = max(ends, key=lambda e: str(e["endDate"])[:10])
                        res_meta["warranty_end"] = str(last["endDate"])[:10]
                        res_meta["support_tier"] = str(last.get("serviceLevelDescription") or "Dell Support")
                        res_meta["lookup_mode"] = "dell_techdirect_api"
            except Exception as exc:
                res_meta["api_note"] = str(exc)
        else:
            res_meta["needs_api_key"] = True
            res_meta["lookup_mode"] = "api_key_required"
            res_meta["api_note"] = "Dell detected — please configure API credentials in Settings"

    elif v == "hp":
        hp_key = str(api_key or cfg.get("hp_api_key") or "").strip()
        hp_sec = str(cfg.get("hp_api_secret") or "").strip()
        if hp_key and hp_sec:
            try:
                tok_body = urllib.parse.urlencode({
                    "grant_type": "client_credentials",
                    "apiKey": hp_key,
                    "apiSecret": hp_sec,
                }).encode("utf-8")
                treq = urllib.request.Request(
                    "https://warranty.api.hp.com/oauth/v1/token",
                    data=tok_body,
                    headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                )
                with urllib.request.urlopen(treq, timeout=8.0) as tresp:
                    tdata = json.loads(tresp.read().decode("utf-8", errors="replace"))
                bearer = str(tdata.get("access_token") or "").strip()
                if bearer:
                    qreq = urllib.request.Request(
                        "https://warranty.api.hp.com/productwarranty/v2/queries",
                        data=json.dumps([{"sn": s}]).encode("utf-8"),
                        headers={"Authorization": f"Bearer {bearer}", "Content-Type": "application/json", "Accept": "application/json"},
                    )
                    with urllib.request.urlopen(qreq, timeout=8.0) as qresp:
                        qdata = json.loads(qresp.read().decode("utf-8", errors="replace"))
                    ends = _extract_iso_dates(qdata)
                    if not ends and isinstance(qdata, dict) and qdata.get("jobId"):
                        jreq = urllib.request.Request(
                            f"https://warranty.api.hp.com/productwarranty/v2/queries/{urllib.parse.quote(str(qdata['jobId']))}",
                            headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"},
                        )
                        with urllib.request.urlopen(jreq, timeout=8.0) as jresp:
                            jdata = json.loads(jresp.read().decode("utf-8", errors="replace"))
                        ends = _extract_iso_dates(jdata)
                    if ends:
                        res_meta["warranty_end"] = max(ends)
                        res_meta["support_tier"] = "HP Warranty"
                        res_meta["lookup_mode"] = "hp_warranty_api"
            except Exception as exc:
                res_meta["api_note"] = str(exc)
        if not res_meta["warranty_end"]:
            # Public HP Support WCC lookup (no API key required): searchresult -> warranty/specs
            try:
                hp_hdrs = {
                    "User-Agent": "Mozilla/5.0",
                    "Accept": "application/json, text/plain, */*",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Referer": "https://support.hp.com/us-en/check-warranty",
                }
                sreq = urllib.request.Request(
                    f"https://support.hp.com/wcc-services/searchresult/us-en?q={urllib.parse.quote(s)}&context=pdp&authState=anonymous&template=WarrantyLanding",
                    headers=hp_hdrs,
                )
                with urllib.request.urlopen(sreq, timeout=8.0) as sresp:
                    sraw = sresp.read().decode("utf-8", errors="replace")
                pn_m = re.search(r'"(?:productNumber|sku|productId)"\s*:\s*"([A-Za-z0-9#_-]{4,24})"', sraw)
                prod_num = pn_m.group(1) if pn_m else ""
                w_payload = json.dumps({
                    "productNumber": prod_num,
                    "serialNumber": s,
                    "countryCode": "US",
                    "authState": "anonymous",
                    "languageCode": "en",
                }).encode("utf-8")
                wreq = urllib.request.Request(
                    "https://support.hp.com/wcc-services/profile/devices/warranty/specs?authState=anonymous&template=checkWarranty",
                    data=w_payload,
                    headers={**hp_hdrs, "Content-Type": "application/json", "Referer": "https://support.hp.com/us-en/warrantyresult"},
                )
                with urllib.request.urlopen(wreq, timeout=8.0) as wresp:
                    wdata = json.loads(wresp.read().decode("utf-8", errors="replace"))
                wraw = json.dumps(wdata)
                em = re.search(r'"warrantyEndDate"\s*:\s*"(20\d{2}-\d{2}-\d{2})', wraw)
                sm = re.search(r'"warrantyStartDate"\s*:\s*"(20\d{2}-\d{2}-\d{2})', wraw)
                pm = re.search(r'"productName"\s*:\s*"([^"]{2,120})"', wraw)
                ends = [em.group(1)] if em else _extract_iso_dates(wdata)
                if ends:
                    res_meta["warranty_end"] = max(ends)
                    if sm:
                        res_meta["purchase_date"] = sm.group(1)
                    if pm:
                        res_meta["model"] = pm.group(1).strip()
                    res_meta["support_tier"] = "HP Warranty"
                    res_meta["lookup_mode"] = "hp_public_api"
            except Exception as exc:
                res_meta["api_note"] = str(exc)
        if not res_meta["warranty_end"] and not (hp_key and hp_sec):
            res_meta["needs_api_key"] = True
            res_meta["lookup_mode"] = "api_key_required"
            res_meta["api_note"] = "HP detected — please configure API credentials in Settings"

    elif v == "asus":
        # Public ASUS warranty inquiry form (CSRF + session cookie)
        try:
            import http.cookiejar
            cj = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
            a_url = "https://www.asus.com/global/support/warranty-status-inquiry"
            req1 = urllib.request.Request(a_url, headers={"User-Agent": "Mozilla/5.0"})
            with opener.open(req1, timeout=8.0) as r1:
                h1 = r1.read().decode("utf-8", errors="replace")
            cm = re.search(r'name="_csrf"\s+value="([^"]+)"', h1)
            csrf = cm.group(1) if cm else ""
            post_body = urllib.parse.urlencode({"sn": s, "_csrf": csrf}).encode("utf-8")
            req2 = urllib.request.Request(
                a_url,
                data=post_body,
                headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/x-www-form-urlencoded"},
            )
            with opener.open(req2, timeout=8.0) as r2:
                h2 = r2.read().decode("utf-8", errors="replace")
            em = re.search(r'Warranty Expiration.*?<span[^>]*>\s*([0-9]{4}[/-][0-9]{2}[/-][0-9]{2})', h2, re.S | re.I)
            mm = re.search(r'Model.*?<span[^>]*>\s*([^<]{2,80})', h2, re.S | re.I)
            if em:
                res_meta["warranty_end"] = em.group(1).replace("/", "-")
                res_meta["support_tier"] = "ASUS Warranty"
                res_meta["lookup_mode"] = "asus_public_web"
            if mm:
                res_meta["model"] = mm.group(1).strip()
        except Exception as exc:
            res_meta["api_note"] = str(exc)

    elif v == "lenovo":
        len_key = str(api_key or cfg.get("lenovo_api_key") or "").strip()
        if len_key:
            try:
                req = urllib.request.Request(
                    f"https://supportapi.lenovo.com/v2.5/warranty?Serial={urllib.parse.quote(s)}",
                    headers={"ClientID": len_key, "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=8.0) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
                ends = _extract_iso_dates(data)
                if ends:
                    res_meta["warranty_end"] = max(ends)
                    res_meta["support_tier"] = "Lenovo Warranty"
                    res_meta["lookup_mode"] = "lenovo_warranty_api"
            except Exception as exc:
                res_meta["api_note"] = str(exc)
        if not res_meta["warranty_end"]:
            # Public Lenovo PCSupport lookup (no ClientID required): getproducts -> getIbaseInfo
            try:
                hdrs = {
                    "User-Agent": "Mozilla/5.0",
                    "Accept": "application/json, text/plain, */*",
                }
                machine_type = ""
                preq = urllib.request.Request(
                    f"https://pcsupport.lenovo.com/us/en/api/v4/mse/getproducts?productId={urllib.parse.quote(s)}",
                    headers=hdrs,
                )
                with urllib.request.urlopen(preq, timeout=8.0) as presp:
                    pdata = json.loads(presp.read().decode("utf-8", errors="replace"))
                first_prod = pdata[0] if isinstance(pdata, list) and pdata and isinstance(pdata[0], dict) else (pdata if isinstance(pdata, dict) else {})
                pname = str(first_prod.get("Name") or first_prod.get("name") or "")
                m_mt = re.search(r"Type\s+([A-Za-z0-9-]+)", pname)
                if m_mt:
                    machine_type = m_mt.group(1).strip()
                ib_payload = json.dumps({
                    "serialNumber": s,
                    "machineType": machine_type,
                    "country": "us",
                    "language": "en",
                }).encode("utf-8")
                ireq = urllib.request.Request(
                    "https://pcsupport.lenovo.com/us/en/api/v4/upsell/redport/getIbaseInfo",
                    data=ib_payload,
                    headers={**hdrs, "Content-Type": "application/json"},
                )
                with urllib.request.urlopen(ireq, timeout=8.0) as iresp:
                    idata = json.loads(iresp.read().decode("utf-8", errors="replace"))
                d_obj = idata.get("data") or idata.get("Data") or {}
                if isinstance(d_obj, dict):
                    w_list = []
                    for wk in ("baseWarranties", "upgradeWarranties", "BaseWarranties", "UpgradeWarranties"):
                        if isinstance(d_obj.get(wk), list):
                            w_list.extend(d_obj[wk])
                    best_end = ""
                    best_start = ""
                    best_tier = ""
                    for w_ent in w_list:
                        if not isinstance(w_ent, dict):
                            continue
                        ed = str(w_ent.get("endDate") or w_ent.get("EndDate") or "").strip()[:10]
                        sd = str(w_ent.get("startDate") or w_ent.get("StartDate") or "").strip()[:10]
                        if re.match(r"^20\d{2}-\d{2}-\d{2}$", ed) and ed > best_end:
                            best_end = ed
                            best_start = sd if re.match(r"^20\d{2}-\d{2}-\d{2}$", sd) else best_start
                            best_tier = str(w_ent.get("name") or w_ent.get("Name") or w_ent.get("type") or "Lenovo Support").strip()
                    if not best_end:
                        ends = _extract_iso_dates(d_obj)
                        if ends:
                            best_end = max(ends)
                    if best_end:
                        res_meta["warranty_end"] = best_end
                        res_meta["purchase_date"] = best_start
                        res_meta["support_tier"] = best_tier or "Lenovo Warranty"
                        res_meta["lookup_mode"] = "lenovo_public_api"
                        mi = d_obj.get("machineInfo") or d_obj.get("MachineInfo") or {}
                        if isinstance(mi, dict):
                            res_meta["model"] = str(mi.get("product") or mi.get("model") or "").strip()
            except Exception as exc:
                res_meta["api_note"] = str(exc)
        if not res_meta["warranty_end"] and not len_key:
            res_meta["needs_api_key"] = True
            res_meta["lookup_mode"] = "api_key_required"
            res_meta["api_note"] = "Lenovo detected — please configure API credentials in Settings"

    found = bool(res_meta["warranty_end"])
    if not found:
        # Nothing new: what was entered by hand or found before stays.
        old = _read_json(_warranty_path(data_dir), {})
        old = old.get(device_id or s) if isinstance(old, dict) else None
        if isinstance(old, dict) and old.get("warranty_end") and str(old.get("serial") or s) == s:
            for k in ("warranty_end", "purchase_date", "support_tier", "model"):
                res_meta[k] = str(old.get(k) or "")
            res_meta["kept_source"] = str(old.get("source") or "manual")
    saved_item = save_hardware_warranty(data_dir, {
        "device_id": device_id or s,
        "hostname": hostname or s,
        "vendor": res_meta["vendor"],
        "model": res_meta.get("model", ""),
        "serial": s,
        "purchase_date": res_meta.get("purchase_date", ""),
        "warranty_end": res_meta["warranty_end"],
        "support_tier": res_meta["support_tier"],
        "source": res_meta.get("kept_source") or res_meta["lookup_mode"],
        "portal_url": res_meta["portal_url"],
        "needs_api_key": res_meta["needs_api_key"],
        "api_note": res_meta["api_note"],
    })["item"]
    note_key = "" if found else ("v60WrNeedKey" if res_meta["needs_api_key"] else ("v60WrFailed" if res_meta["api_note"] else "v60WrNotFound"))
    return {
        "ok": True,
        "found": found,
        "note_key": note_key,
        "note_params": {"vendor": vendor_display, "detail": res_meta["api_note"]},
        "item": saved_item,
        "portal_url": res_meta["portal_url"],
        "lookup_mode": res_meta["lookup_mode"],
        "needs_api_key": res_meta["needs_api_key"],
        "api_note": res_meta["api_note"],
    }


def _route_list(req: Any) -> None:
    res = list_hardware_warranties(req.data_dir)
    ids = scoped_agent_ids(req)
    if ids is not None:
        res["items"] = [i for i in res["items"] if i.get("device_id") in ids]
        res["count"] = len(res["items"])
    req.send(200, res)


def _route_config(req: Any) -> None:
    req.send(200, {"ok": True, "config": get_warranty_api_config(req.data_dir, redact=True)})


def _route_config_save(req: Any) -> None:
    req.send_result(save_warranty_api_config(req.data_dir, req.body()))


def _to_endpoint(req: Any, body: dict[str, Any], res: dict[str, Any]) -> None:
    """Copies the entry to the endpoint it belongs to, whose page shows it."""
    if res.get("ok") and body.get("device_id"):
        from lannoc_rmm_agent import sync_agent_warranty
        sync_agent_warranty(req.data_dir, str(body.get("device_id") or ""), res.get("item") or {})


def _route_save(req: Any) -> None:
    body = req.body()
    if not allowed(req, "rmm_view", [body.get("device_id") or body.get("agent_id")]):
        return
    res = save_hardware_warranty(req.data_dir, body)
    _to_endpoint(req, body, res)
    req.send_result(res)


def _route_lookup(req: Any) -> None:
    body = req.body()
    if not allowed(req, "rmm_view", [body.get("device_id")]):
        return
    res = lookup_hardware_warranty(
        req.data_dir,
        str(body.get("vendor") or "auto"),
        str(body.get("serial") or ""),
        device_id=str(body.get("device_id") or ""),
        hostname=str(body.get("hostname") or ""),
        api_key=str(body.get("api_key") or ""),
        manufacturer=str(body.get("manufacturer") or ""),
    )
    _to_endpoint(req, body, res)
    req.send_result(res)


ROUTES = [
    ("GET", "/api/v60/warranties",        _route_list, "rmm"),
    ("GET", "/api/v60/warranties/config", _route_config, "rmm"),
    ("POST", "/api/v60/warranties/config", _route_config_save, "rmm"),
    ("POST", "/api/v60/warranties/save",   _route_save, "rmm"),
    ("POST", "/api/v60/warranties/lookup", _route_lookup, "rmm"),
]
