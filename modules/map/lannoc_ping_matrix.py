"""The ping matrix (/api/v38/ping-matrix): response time and jitter of the most important devices."""
from __future__ import annotations

import concurrent.futures
import datetime
import platform
import re
import socket
import subprocess
import time
from typing import Any

_PING_HISTORY: dict[str, list[float | None]] = {}


def _probe_target(ip_s: str, timeout: float = 1.5) -> float | None:
    is_win = platform.system().lower().startswith("win")
    cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), ip_s] if is_win else ["ping", "-c", "1", "-W", str(max(1, int(timeout))), ip_s]
    try:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 1.0)
        # Windows also returns 0 when a router answers "destination unreachable"; only a real answer has a TTL (IPv4).
        if proc.returncode == 0 and (not is_win or ":" in ip_s or "TTL=" in proc.stdout.upper()):
            m = re.search(r"[=<]\s*([\d.]+)\s*ms", proc.stdout, re.I)  # the word before it is translated on Windows
            return round(float(m.group(1)), 1) if m else round((time.perf_counter() - t0) * 1000.0, 1)
    except Exception:
        pass
    # TCP fallback on 443/80/53
    for port in (443, 80, 53):
        try:
            t0 = time.perf_counter()
            with socket.create_connection((ip_s, port), timeout=timeout):
                return round((time.perf_counter() - t0) * 1000.0, 1)
        except Exception:
            continue
    return None


def run_ping_matrix(saved: dict[str, Any], topology: dict[str, Any]) -> dict[str, Any]:
    custom = ((saved or {}).get("pingMatrix") or {}).get("targets") or []
    targets: list[tuple[str, str]] = []
    seen: set[str] = set()
    for t_item in custom:
        if isinstance(t_item, dict) and t_item.get("ip"):
            ip_s = str(t_item["ip"]).strip()
            if ip_s not in seen:
                seen.add(ip_s)
                targets.append((str(t_item.get("label") or ip_s), ip_s))
    # Auto-seed from critical/router/switch nodes + 1.1.1.1 & 8.8.8.8
    for n in (topology or {}).get("nodes") or []:
        if len(targets) >= 10:
            break
        if n.get("critical") or n.get("category") in ("router", "modem", "switch"):
            ip_s = str(n.get("ip") or ((n.get("ips") or [""])[0])).strip()
            if ip_s and ip_s not in seen:
                seen.add(ip_s)
                targets.append((str(n.get("label") or n.get("name") or ip_s), ip_s))
    for lbl, ip_s in (("Cloudflare DNS", "1.1.1.1"), ("Google DNS", "8.8.8.8")):
        if ip_s not in seen and len(targets) < 12:
            seen.add(ip_s)
            targets.append((lbl, ip_s))

    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, max(1, len(targets)))) as ex:
        futs = {ex.submit(_probe_target, ip_s): (lbl, ip_s) for lbl, ip_s in targets}
        for fut in concurrent.futures.as_completed(futs):
            lbl, ip_s = futs[fut]
            ms = fut.result()
            hist = _PING_HISTORY.setdefault(ip_s, [])
            hist.append(ms)
            if len(hist) > 12:
                del hist[:-12]
            ok_vals = [v for v in hist if v is not None]
            loss_pct = round(100.0 * (len(hist) - len(ok_vals)) / max(1, len(hist)), 1)
            avg_ms = round(sum(ok_vals) / len(ok_vals), 1) if ok_vals else None
            jitter = round(sum(abs(ok_vals[i] - ok_vals[i - 1]) for i in range(1, len(ok_vals))) / max(1, len(ok_vals) - 1), 1) if len(ok_vals) >= 2 else 0.0
            rows.append({
                "label": lbl,
                "ip": ip_s,
                "ms": ms,
                "avgMs": avg_ms,
                "jitterMs": jitter,
                "lossPct": loss_pct,
                "history": list(hist),
            })
    rows.sort(key=lambda r: (r["ms"] is None, r["label"].lower()))
    return {"ok": True, "targets": rows, "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S")}


def _route_ping_matrix(req: Any) -> None:
    req.send(200, run_ping_matrix(req.settings(), req.topology()))


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v38/ping-matrix",     _route_ping_matrix,     None),
]
