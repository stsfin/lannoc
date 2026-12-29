#!/usr/bin/env python3
"""
Z9 Control Center "NetBrain" Edge NPU Sidecar (netbrain_sidecar.py)
The small server NetBrain can ask instead of the local AI. It tells the types of devices with the small trained model of
z9_device_model.py, which must be in the same folder. Needs only Python 3.8+; for an NPU also ONNX Runtime or RKNN-Toolkit-Lite2.

    python3 netbrain_sidecar.py --host 0.0.0.0 --port 8090
    python3 netbrain_sidecar.py --model z9-device-types.onnx     # with ONNX Runtime
    python3 netbrain_sidecar.py --model z9-device-types.rknn     # on the NPU of a Rockchip board
Then enter http://<its address>:8090 in Z9: Settings -> Local AI & Copilot -> NetBrain.
"""

from __future__ import annotations

import argparse
import json
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

import z9_device_model as zm


def load_engine(path: Path) -> tuple[str, Callable[[list[int]], list[float]]]:
    """What runs the model, and its name for the NetBrain card: plain Python for the .json weights, or a runtime for .onnx and .rknn."""
    if path.suffix not in (".onnx", ".rknn"):
        return "z9-device-types (Python)", zm.Model.load(path).probabilities
    import numpy as np
    lock = threading.Lock()  # one request at a time on the NPU

    def dense(on: list[int]) -> Any:
        x = np.zeros((1, zm.INPUTS), dtype=np.float32)
        x[0, on] = 1.0
        return x

    if path.suffix == ".onnx":
        import onnxruntime as ort
        session = ort.InferenceSession(str(path), providers=ort.get_available_providers())
        name, out = session.get_inputs()[0].name, session.get_outputs()[0].name

        def ask(on: list[int]) -> list[float]:
            with lock:
                return [float(v) for v in session.run([out], {name: dense(on)})[0].ravel()]
        return f"z9-device-types (ONNX Runtime, {session.get_providers()[0]})", ask

    from rknnlite.api import RKNNLite
    npu = RKNNLite()
    if npu.load_rknn(str(path)) != 0 or npu.init_runtime() != 0:
        raise SystemExit(f"The NPU did not take {path}")

    def ask_npu(on: list[int]) -> list[float]:
        with lock:
            answer = npu.inference(inputs=[dense(on)])
        if not answer:
            raise RuntimeError("The NPU gave no answer")
        return [float(v) for v in np.asarray(answer[0]).ravel()]
    return "z9-device-types (RKNN)", ask_npu


ENGINE_NAME, probabilities = load_engine(zm.WEIGHTS)


def analyze_payload(body: dict[str, Any]) -> dict[str, Any]:
    nodes = [n for n in (body.get("nodes") or []) if isinstance(n, dict)]
    suggestions: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []
    lats = [float(n["pingMs"]) for n in nodes if isinstance(n.get("pingMs"), (int, float)) and float(n["pingMs"]) > 0]
    avg_lat = (sum(lats) / len(lats)) if lats else 0.0

    for n in nodes:
        if str(n.get("category") or "unknown").lower() == "unknown":
            p = probabilities(zm.inputs(n))
            k = max(range(len(p)), key=p.__getitem__)
            if zm.CLASSES[k] != "unknown":
                suggestions.append({
                    "nodeId": str(n.get("id") or ""),
                    "label": str(n.get("label") or n.get("id") or ""),
                    "ip": (n.get("ips") or [""])[0],
                    "currentCategory": "unknown",
                    "suggestedCategory": zm.CLASSES[k],
                    "confidence": int(p[k] * 100),
                    "reasons": zm.why(n, probabilities, k),
                })
        pm = n.get("pingMs")
        if isinstance(pm, (int, float)) and (pm > 150.0 or (avg_lat > 0 and pm > max(100.0, avg_lat * 4.0))):
            anomalies.append({
                "nodeId": str(n.get("id") or ""),
                "label": str(n.get("label") or n.get("id") or ""),
                "kind": "latency",
                "severity": "crit" if pm > 180 else "warn",
                "metric": f"{round(float(pm), 1)} ms",
                "detail": f"RTT > 4× LAN avg ({round(avg_lat, 1)} ms)",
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
    ap = argparse.ArgumentParser(description="Z9 NetBrain sidecar")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8090)
    ap.add_argument("--model", type=Path, default=zm.WEIGHTS, help="the .json, .onnx or .rknn file of z9_device_model.py")
    args = ap.parse_args()
    global ENGINE_NAME, probabilities
    ENGINE_NAME, probabilities = load_engine(args.model)
    print(f"[netbrain] Listening on {args.host}:{args.port} (engine={ENGINE_NAME})")
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
