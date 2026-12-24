#!/usr/bin/env python3
"""
Persistent event log, RSSI trend store, service latency history, and live telemetry ring
for Z9 Control Center.
Extracted from modules/map/lannoc_services.py (zero-dependency Python 3.12 stdlib).
"""

from __future__ import annotations

import collections
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from lannoc_backup import _atomic_write_json, _now_iso
from lannoc_common import KeyedError, load_json


class HistoryStore:
    """Thread-safe persistent events + RSSI trend store and in-memory telemetry ring."""

    def __init__(
        self,
        history_path: Path,
        max_events: int = 250,
        max_rssi_per_node: int = 48,
        max_telemetry: int = 120,
    ) -> None:
        self.history_path = history_path
        self.max_events = max(1, int(max_events))
        self.max_rssi_per_node = max(1, int(max_rssi_per_node))
        self.max_telemetry = max(1, int(max_telemetry))
        self._lock = threading.Lock()
        self._events: list[dict[str, Any]] = []
        self._rssi: dict[str, list[dict[str, Any]]] = {}
        self._service_history: dict[str, list[dict[str, Any]]] = {}
        self._alerts: list[dict[str, Any]] = []
        self._telemetry: collections.deque[dict[str, Any]] = collections.deque(maxlen=self.max_telemetry)
        self._unread = False  # the file is there, but could not be opened
        self._load()

    def _load(self) -> None:
        self._unread = False
        try:
            raw = load_json(self.history_path, {}, dict)
        except KeyedError:
            self._unread = True
            return
        try:
            events = raw.get("events")
            if isinstance(events, list):
                self._events = [e for e in events if isinstance(e, dict)][: self.max_events]
            rssi = raw.get("rssi")
            if isinstance(rssi, dict):
                loaded_rssi: dict[str, list[dict[str, Any]]] = {}
                for nid, samples in rssi.items():
                    if isinstance(nid, str) and isinstance(samples, list):
                        clean = [s for s in samples if isinstance(s, dict)][-self.max_rssi_per_node :]
                        if clean:
                            loaded_rssi[nid] = clean
                self._rssi = loaded_rssi
            svc_hist = raw.get("serviceHistory")
            if isinstance(svc_hist, dict):
                loaded_svc: dict[str, list[dict[str, Any]]] = {}
                for skey, samples in svc_hist.items():
                    if isinstance(skey, str) and isinstance(samples, list):
                        clean = [s for s in samples if isinstance(s, dict)][-48:]
                        if clean:
                            loaded_svc[skey] = clean
                self._service_history = loaded_svc
            alerts = raw.get("alerts")
            if isinstance(alerts, list):
                self._alerts = [a for a in alerts if isinstance(a, dict)][:150]
        except Exception:
            pass

    def replace(self, data: dict[str, Any]) -> None:
        """Puts the history of a map bundle in the place of this one."""
        with self._lock:
            _atomic_write_json(self.history_path, data)
            self._events, self._rssi, self._service_history, self._alerts = [], {}, {}, []
            self._load()

    def _save_locked(self) -> None:
        if self._unread:  # what is in memory began without the file: read it first, and put the new entries on top
            events, alerts = self._events, self._alerts
            self._load()
            if self._unread:
                return
            self._events = [*events, *self._events][: self.max_events]
            self._alerts = [*alerts, *self._alerts][:150]
        payload = {
            "events": self._events,
            "rssi": self._rssi,
            "serviceHistory": self._service_history,
            "alerts": self._alerts,
        }
        _atomic_write_json(self.history_path, payload)

    def record_service_latency(self, topo: dict[str, Any], ts: str | None = None) -> None:
        stamp = ts or _now_iso()
        with self._lock:
            changed = False
            for n in (topo.get("nodes") or []):
                if not isinstance(n, dict) or not n.get("id"):
                    continue
                nid = str(n["id"])
                lbl = str(n.get("label") or nid)
                for svc in (n.get("services") or []):
                    if not isinstance(svc, dict) or not svc.get("port"):
                        continue
                    skey = f"{nid}:{int(svc['port'])}"
                    bucket = self._service_history.setdefault(skey, [])
                    entry: dict[str, Any] = {
                        "ts": stamp,
                        "nodeId": nid,
                        "label": lbl,
                        "name": str(svc.get("name") or svc["port"]),
                        "port": int(svc["port"]),
                        "ok": bool(svc.get("ok")),
                        "ms": int(svc.get("latencyMs") or 0),
                    }
                    if svc.get("certDaysLeft") is not None:
                        entry["tlsDaysLeft"] = int(svc["certDaysLeft"])
                    bucket.append(entry)
                    if len(bucket) > 48:
                        del bucket[:-48]
                    changed = True
            if changed:
                self._save_locked()

    def get_service_history(self) -> dict[str, list[dict[str, Any]]]:
        with self._lock:
            return {k: [dict(x) for x in v] for k, v in self._service_history.items()}

    def record_alert(self, entry: dict[str, Any]) -> str:
        """Adds an alert to the history. Returns its id."""
        with self._lock:
            item = dict(entry)
            item.setdefault("id", f"al-{int(time.time() * 1000)}-{secrets.token_hex(3)}")
            item.setdefault("ts", _now_iso())
            item.setdefault("acked", False)
            self._alerts.insert(0, item)
            if len(self._alerts) > 150:
                del self._alerts[150:]
            self._save_locked()
            return str(item["id"])

    def update_alert(self, alert_id: str, changes: dict[str, Any]) -> None:
        with self._lock:
            for item in self._alerts:
                if item.get("id") == alert_id:
                    item.update(changes)
                    self._save_locked()
                    return

    def acknowledge_alert(self, alert_id: str) -> bool:
        with self._lock:
            for item in self._alerts:
                if item.get("id") == alert_id:
                    item["acked"] = True
                    item["ackedAt"] = _now_iso()
                    self._save_locked()
                    return True
            return False

    def get_alerts(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(a) for a in self._alerts[:limit]]

    def flush(self) -> None:
        with self._lock:
            self._save_locked()

    def add_event(
        self,
        kind: str,
        node_id: str,
        label: str,
        detail: str = "",
        ts: str | None = None,
        *,
        persist: bool = True,
    ) -> dict[str, Any]:
        entry = {
            "ts": ts or _now_iso(),
            "kind": str(kind),
            "nodeId": str(node_id or ""),
            "label": str(label or ""),
            "detail": str(detail or ""),
        }
        with self._lock:
            self._events.insert(0, entry)
            if len(self._events) > self.max_events:
                del self._events[self.max_events :]
            if persist:
                self._save_locked()
        return entry

    def record_rssi(
        self,
        node_id: str,
        ts: str,
        rssi: int | float,
        band: str = "",
        ap_label: str = "",
        *,
        persist: bool = True,
    ) -> None:
        if not node_id or rssi is None:
            return
        try:
            rssi_val = int(round(float(rssi)))
        except (TypeError, ValueError):
            return

        sample = {
            "ts": str(ts or _now_iso()),
            "rssi": rssi_val,
            "band": str(band or ""),
            "apLabel": str(ap_label or ""),
        }
        with self._lock:
            series = self._rssi.setdefault(str(node_id), [])
            if series and series[-1].get("ts") == sample["ts"]:
                series[-1] = sample
            else:
                series.append(sample)
            if len(series) > self.max_rssi_per_node:
                del series[: len(series) - self.max_rssi_per_node]
            if persist:
                self._save_locked()

    def record_telemetry(self, sample: dict[str, Any]) -> None:
        if not isinstance(sample, dict):
            return
        with self._lock:
            self._telemetry.append(dict(sample))

    def get_telemetry(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(item) for item in self._telemetry]

    def get_payload(self) -> dict[str, Any]:
        with self._lock:
            return {
                "ok": True,
                "events": [dict(ev) for ev in self._events],
                "rssi": {nid: [dict(pt) for pt in pts] for nid, pts in self._rssi.items()},
                "telemetry": [dict(item) for item in self._telemetry],
            }


def _route_history(req: Any) -> None:
    req.send(200, req.service("history").get_payload())


ROUTES = [
    ("GET", "/api/history", _route_history, None),
]
