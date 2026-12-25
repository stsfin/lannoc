"""Load and temperature of the devices on the map (/api/node-metrics): which devices are asked and how, and saving the answers."""
from __future__ import annotations

import concurrent.futures
import re
import time
from typing import Any

from lannoc_client_sync import problem
from lannoc_common import build_base_url as _build_base_url, KeyedError, local_now_iso as _now_iso
from lannoc_integration_settings import node_of_integration, switched_on, windows_logins
from lannoc_node_exporter import _probe_node_exporter
from lannoc_prusa import _probe_prusalink
from lannoc_router import error_answer
from lannoc_truenas_client import _probe_truenas
from lannoc_windows_metrics import _probe_windows_exporter


class OpsNodeNotFoundError(LookupError):
    """Raised when a targeted node ID is missing from topology."""


_PRINTER_WORDS = re.compile(r"\b(printers?|laserjet|officejet|deskjet|jetdirect|brother|epson|canon|kyocera|lexmark|xerox|ricoh|konica|zebra)\b", re.IGNORECASE)


def _is_printer(node: dict[str, Any]) -> bool:
    """By its category, name or maker. A computer that drives a 3D printer is none."""
    text = " ".join(str(node.get(k) or "") for k in ("category", "label", "vendor", "hostname", "dhcpName"))
    return bool(_PRINTER_WORDS.search(text)) and not re.search(r"\b3d\b", text, re.IGNORECASE)


def _is_computer(node: dict[str, Any], ports: set[int]) -> bool:
    """Whether port 9100 may be sent a request. On a printer that port prints whatever comes in, so there has to be a sign of
    a computer: it gave readings before, somebody said that it is one, or SSH is open without the ports of a printer."""
    if (node.get("metrics") or {}).get("cpuLoad1") is not None:
        return True
    if _is_printer(node):
        return False
    return str(node.get("category") or "").lower() in ("server", "nas", "cluster", "pc") or (22 in ports and not ports & {515, 631})


def plan_metrics_targets(
    topo: dict[str, Any],
    integrations_cfg: dict[str, Any],
    node_id: str | None = None,
) -> list[dict[str, Any]]:
    """Select target nodes and probe types from topology snapshot."""
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    target_id = str(node_id).strip() if node_id is not None and str(node_id).strip() else None

    if target_id is not None:
        matched = [n for n in nodes if isinstance(n, dict) and n.get("id") == target_id]
        if not matched:
            raise OpsNodeNotFoundError(f"Node not found: {target_id}")
        candidates = matched
    else:
        candidates = [n for n in nodes if isinstance(n, dict)]

    prusa_url, prusa_host_name = _build_base_url(str(integrations_cfg.get("prusaHost") or "") if switched_on(integrations_cfg, "prusa") else "", "http")
    truenas_url, truenas_host_name = _build_base_url(str(integrations_cfg.get("truenasHost") or "") if switched_on(integrations_cfg, "truenas") else "", "https")
    logins = windows_logins(integrations_cfg)

    prusa_nid = node_of_integration(nodes, prusa_host_name, "prusa")
    truenas_nid = node_of_integration(nodes, truenas_host_name, "truenas")

    jobs: list[dict[str, Any]] = []
    for node in candidates:
        nid = str(node.get("id") or "")
        if not nid:
            continue
        ips = [str(ip).strip() for ip in (node.get("ips") or []) if str(ip).strip()]
        ports: set[int] = set()
        for raw_p in node.get("ports") or []:
            try:
                ports.add(int(raw_p))
            except (TypeError, ValueError):
                continue

        do_exporter = bool(ips) and (9100 in ports) and (target_id is not None or node.get("online") is True)
        # An unsure one is named with the reason. A printer only when it was asked for: it has no readings to miss.
        unsure = do_exporter and not _is_computer(node, ports)
        do_exporter = do_exporter and not unsure
        unsure = unsure and (target_id is not None or not _is_printer(node))
        do_prusa = bool(prusa_url) and (nid == prusa_nid)
        do_truenas = bool(truenas_url) and (nid == truenas_nid)
        matched_win_ip = next((ip for ip in ips if ip.lower() in logins), "")
        login = logins.get(matched_win_ip.lower()) or {"port": 9182, "user": "", "pass": ""}
        do_windows = bool(matched_win_ip) or (bool(ips) and (9182 in ports) and (target_id is not None or node.get("online") is True))

        if do_exporter or do_prusa or do_truenas or do_windows or unsure:
            jobs.append({
                "nodeId": nid,
                "label": str(node.get("label") or nid),
                "ip": ips[0] if ips else "",
                "doExporter": do_exporter,
                "maybePrinter": unsure,
                "doPrusa": do_prusa,
                "prusaUrl": prusa_url,
                "doTruenas": do_truenas,
                "truenasUrl": truenas_url,
                "doWindows": do_windows,
                "windowsHost": matched_win_ip or (ips[0] if ips else ""),
                # The password goes only to the computers named in Settings, not to everything that has port 9182 open.
                "windowsPort": login["port"],
                "windowsUser": login["user"],
                "windowsPass": login["pass"],
            })
    return jobs


def probe_metrics_targets(
    jobs: list[dict[str, Any]],
    integrations_cfg: dict[str, Any],
    silent: list[dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """Run Node Exporter, PrusaLink, and TrueNAS metric probes in parallel. silent gets the devices that gave nothing, with the reason."""
    if not jobs:
        return {}

    prusa_key = str(integrations_cfg.get("prusaApiKey") or "")
    truenas_key = str(integrations_cfg.get("truenasApiKey") or "")
    now_iso = _now_iso()

    def _run_job(job: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        nid = job["nodeId"]
        merged: dict[str, Any] = {}
        why: list[Exception] = []
        if job.get("doExporter") and job.get("ip"):
            exp_res = _probe_node_exporter(job["ip"], timeout_sec=1.5, why=why)
            if exp_res:
                merged.update(exp_res)
        if job.get("maybePrinter"):
            why.append(KeyedError("metricsErrPrinter", "Not asked: port 9100 may belong to a printer, which would print the request. If this is a computer, set its category to server or PC."))
        if job.get("doPrusa") and job.get("prusaUrl"):
            prusa_res = _probe_prusalink(job["prusaUrl"], prusa_key, why=why)
            if prusa_res:
                merged.update(prusa_res)
        if job.get("doTruenas") and job.get("truenasUrl"):
            tn_res = _probe_truenas(job["truenasUrl"], truenas_key, why=why)
            if tn_res:
                merged.update(tn_res)
        if job.get("doWindows") and job.get("windowsHost"):
            win_res = _probe_windows_exporter(
                job["windowsHost"],
                int(job.get("windowsPort") or 22),
                user=str(job.get("windowsUser") or ""),
                password=str(job.get("windowsPass") or ""),
                why=why,
            )
            if win_res:
                merged.update(win_res)
        if not merged:
            if silent is not None:
                silent.append(problem(why[0] if why else KeyedError("metricsErrNothing", "It answered, but gave no readings."), str(job.get("label") or nid)))
            return nid, None
        merged["updatedAt"] = now_iso
        return nid, merged

    results: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
        futures = [pool.submit(_run_job, job) for job in jobs]
        for fut in concurrent.futures.as_completed(futures):
            try:
                nid, metrics = fut.result()
                if metrics is not None:
                    results[nid] = metrics
            except Exception:
                pass
    return results


def apply_metrics_results(topo: dict[str, Any], results: dict[str, dict[str, Any]]) -> int:
    """Attach probed metrics onto topology nodes and return count of updated nodes."""
    if not results:
        return 0
    updated = 0
    for node in topo.get("nodes") or []:
        if not isinstance(node, dict):
            continue
        nid = str(node.get("id") or "")
        if nid in results:
            node["metrics"] = results[nid]
            updated += 1
    return updated


def _route_node_metrics(req: Any) -> None:
    log = req.service("log")
    try:
        t0 = time.monotonic()
        body = req.http._read_json_body(allow_empty=True)
        if not isinstance(body, dict):
            req.send(400, {"ok": False, "error": "Invalid JSON body"})
            return
        node_id = str(body.get("nodeId") if body.get("nodeId") is not None else "").strip() or None
        cfg = req.service("raw_integrations")
        with req.service("scan_lock"):
            jobs = plan_metrics_targets(req.topology(), cfg, node_id=node_id)
        silent: list[dict[str, Any]] = []
        results = probe_metrics_targets(jobs, cfg, silent)  # without the lock: this waits for the devices
        with req.service("scan_lock"):
            topo = req.topology()
            updated = apply_metrics_results(topo, results)
            if updated > 0:
                req.service("save_topology")(topo)
        duration_ms = int((time.monotonic() - t0) * 1000)
        log(f"Node metrics probe done in {duration_ms}ms: {updated}/{len(jobs)} updated")
        req.send(200, {"ok": True, "updated": updated, "durationMs": duration_ms, "targets": len(jobs), "silent": silent, "topology": topo})
    except OpsNodeNotFoundError as exc:
        req.send(404, {"ok": False, "error": str(exc)})
    except ValueError as exc:  # a malformed JSON body too
        req.send(400, error_answer(exc, "node-metrics"))
    except Exception as exc:
        log(f"Node metrics error: {exc}")
        req.send(500, error_answer(exc, "node-metrics"))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("POST", "/api/node-metrics", _route_node_metrics, None),
]
