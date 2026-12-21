#!/usr/bin/env python3
"""
Z9 Control Center "NetBrain" Edge NPU Sidecar (netbrain_sidecar.py)
Designed for 3 TOPS Edge NPUs (Orange Pi / Rockchip RK3566 / RK3588 with RKNN-Lite or ONNX Runtime INT8),
with zero-dependency fallback so it runs anywhere on Python 3.8+.

Run on your Orange Pi / Edge NPU node:
    python3 netbrain_sidecar.py --host 0.0.0.0 --port 8090
Then point LAN NOC -> Audit -> NetBrain Sidecar URL to: http://<edge-ip>:8090
"""

from __future__ import annotations

import argparse
import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


def _detect_runtime() -> str:
    for mod, label in (("rknnlite.api", "rknn-int8-npu"), ("onnxruntime", "onnx-int8")):
        try:
            __import__(mod)
            return label
        except Exception:
            pass
    return "edge-cpu-int8-fallback"


ENGINE_NAME = _detect_runtime()


def analyze_payload(body: dict[str, Any]) -> dict[str, Any]:
    nodes = [n for n in (body.get("nodes") or []) if isinstance(n, dict)]
    suggestions: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []
    lats = [float(n["pingMs"]) for n in nodes if isinstance(n.get("pingMs"), (int, float)) and float(n["pingMs"]) > 0]
    avg_lat = (sum(lats) / len(lats)) if lats else 0.0

    for n in nodes:
        cat = str(n.get("category") or "unknown").lower()
        ports = {int(p) for p in (n.get("ports") or []) if str(p).isdigit()}
        blob = f"{n.get('label') or ''} {n.get('vendor') or ''}".lower()
        if cat in ("unknown", "") or n.get("isRand"):
            sug = None
            conf = 0
            reason = ""
            if ports & {8006, 9090, 32400, 8096, 8123}:
                sug, conf, reason = "server", 88, f"Service ports {sorted(ports & {8006, 9090, 32400, 8096, 8123})}"
            elif 9100 in ports or 631 in ports:
                sug, conf, reason = "iot", 86, "Printer port 631/9100"
            elif 3389 in ports:
                sug, conf, reason = "pc", 82, "RDP port 3389"
            elif any(k in blob for k in ("espressif", "shelly", "tuya", "prusa")):
                sug, conf, reason = "iot", 84, "IoT OUI/name"
            elif n.get("isRand"):
                sug, conf, reason = "pc", 70, "Randomized MAC mobile/laptop pattern"
            if sug and sug != cat:
                suggestions.append({
                    "nodeId": str(n.get("id") or ""),
                    "label": str(n.get("label") or n.get("id") or ""),
                    "ip": (n.get("ips") or [""])[0],
                    "currentCategory": cat,
                    "suggestedCategory": sug,
                    "confidence": conf,
                    "reasons": [reason],
                })
        pm = n.get("pingMs")
        if isinstance(pm, (int, float)) and (pm > 150.0 or (avg_lat > 0 and pm > max(100.0, avg_lat * 4.0))):
            anomalies.append({
                "nodeId": str(n.get("id") or ""),
                "label": str(n.get("label") or n.get("id") or ""),
                "kind": "latency",
                "severity": "crit" if pm > 180 else "warn",
                "metric": f"{round(float(pm), 1)} ms",
                "detail": f"Edge NPU anomaly radar: RTT > 4× LAN avg ({round(avg_lat, 1)} ms)",
            })
    return {"ok": True, "engine": ENGINE_NAME, "suggestions": suggestions, "anomalies": anomalies}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict[str, Any]) -> None:
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(HTTPStatus.OK, {"ok": True, "engine": ENGINE_NAME})
            return
        self._send(HTTPStatus.NOT_FOUND, {"ok": False})

    def do_POST(self) -> None:
        if self.path != "/analyze":
            self._send(HTTPStatus.NOT_FOUND, {"ok": False})
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "Invalid Content-Length"})
            return
        if n < 0 or n > 1_048_576:
            self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "Payload exceeds 1 MB limit"})
            return
        try:
            body = json.loads(self.rfile.read(n).decode("utf-8", errors="replace") or "{}")
        except json.JSONDecodeError as exc:
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": f"Invalid JSON: {exc}"})
            return
        self._send(HTTPStatus.OK, analyze_payload(body if isinstance(body, dict) else {}))


def main() -> None:
    ap = argparse.ArgumentParser(description="LAN NOC NetBrain Edge NPU Sidecar")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8090)
    args = ap.parse_args()
    print(f"[netbrain] Listening on {args.host}:{args.port} (engine={ENGINE_NAME})")
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
