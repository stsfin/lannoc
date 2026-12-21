#!/usr/bin/env python3
"""
Auxiliary backend services for Z9 Control Center (zero-dependency Python 3.12 stdlib):
- BackupManager: automatic/manual topology snapshots with strict validation & rotation
- HistoryStore: persistent event log + per-node RSSI trends + in-memory live telemetry ring
- probe_topology_services: parallel TCP/HTTP/HTTPS homelab service health probes
- AlertDispatcher: cooldown-aware Discord/Telegram/Home Assistant/Generic webhook alerts
- MacLookupClient: MACLookup.app API v2 client with prefix/exact cache & OUI fallback
"""

from __future__ import annotations

import collections
import concurrent.futures
import datetime
import email.utils
import http.client
import json
import os
import re
import socket
import ssl
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

BACKUP_NAME_RE = re.compile(r"^topology-v\d+-[0-9T-]+\.json$")
BACKUP_VER_RE = re.compile(r"^topology-v(\d+)-")
ALERT_PROVIDERS = ("discord", "slack", "pushover", "telegram", "homeassistant", "generic")

SERVICE_PRIORITY: tuple[tuple[int, str, str], ...] = (
    (8123, "Home Assistant", "http"),
    (32400, "Plex", "http"),
    (80, "HTTP", "http"),
    (443, "HTTPS", "https"),
    (8443, "HTTPS", "https"),
    (9100, "Metrics", "http"),
    (22, "SSH", "tcp"),
    (3389, "RDP", "tcp"),
)
SERVICE_BY_PORT: dict[int, tuple[str, str]] = {
    port: (name, proto) for port, name, proto in SERVICE_PRIORITY
}

DEEP_SCAN_PORTS: tuple[tuple[int, str, str], ...] = (
    # Web, Admin & Reverse Proxies
    (80, "HTTP", "http"),
    (443, "HTTPS", "https"),
    (81, "Nginx Proxy Manager", "http"),
    (8000, "HTTP Alt", "http"),
    (8006, "Proxmox VE", "https"),
    (8080, "HTTP Proxy / Web UI", "http"),
    (8081, "Web UI", "http"),
    (8090, "Web UI", "http"),
    (8181, "Tautulli / Web UI", "http"),
    (8443, "HTTPS Alt", "https"),
    (8765, "LAN NOC", "http"),
    (8888, "Web UI", "http"),
    (9000, "Portainer / Web UI", "http"),
    (9090, "Cockpit / Prometheus", "http"),
    (9091, "Transmission", "http"),
    (9443, "Portainer HTTPS", "https"),
    (3000, "Grafana / AdGuard", "http"),
    (3001, "Uptime Kuma", "http"),
    (5000, "Synology / Registry", "http"),
    (5001, "Synology HTTPS", "https"),
    # Smart Home & Media
    (8123, "Home Assistant", "http"),
    (32400, "Plex", "http"),
    (8096, "Jellyfin", "http"),
    (8920, "Jellyfin HTTPS", "https"),
    (7878, "Radarr", "http"),
    (8989, "Sonarr", "http"),
    (9696, "Prowlarr", "http"),
    (5055, "Overseerr", "http"),
    (2283, "Immich", "http"),
    (1883, "MQTT", "tcp"),
    (8883, "MQTTS", "tcp"),
    (554, "RTSP", "tcp"),
    (1400, "Sonos", "http"),
    (8008, "Chromecast", "http"),
    # Remote Access, File Sharing & Network Infra
    (21, "FTP", "tcp"),
    (22, "SSH", "tcp"),
    (23, "Telnet", "tcp"),
    (25, "SMTP", "tcp"),
    (53, "DNS", "tcp"),
    (110, "POP3", "tcp"),
    (143, "IMAP", "tcp"),
    (389, "LDAP", "tcp"),
    (445, "SMB", "tcp"),
    (548, "AFP", "tcp"),
    (631, "IPP / CUPS", "http"),
    (636, "LDAPS", "tcp"),
    (2049, "NFS", "tcp"),
    (3389, "RDP", "tcp"),
    (5900, "VNC", "tcp"),
    (8291, "MikroTik WinBox", "tcp"),
    (8728, "MikroTik API", "tcp"),
    (8729, "MikroTik API-SSL", "tcp"),
    # Containers, Monitoring, Databases & Homelab
    (2375, "Docker API", "http"),
    (2376, "Docker TLS", "https"),
    (6443, "Kubernetes API", "https"),
    (9100, "Node Exporter", "http"),
    (9182, "Windows Exporter", "http"),
    (3306, "MySQL / MariaDB", "tcp"),
    (5432, "PostgreSQL", "tcp"),
    (6379, "Redis", "tcp"),
    (27017, "MongoDB", "tcp"),
    (9200, "Elasticsearch", "http"),
    (3493, "NUT UPS", "tcp"),
    (5201, "iPerf3", "tcp"),
    (7125, "Moonraker / Klipper", "http"),
)
DEEP_SCAN_BY_PORT: dict[int, tuple[str, str]] = {
    port: (name, proto) for port, name, proto in DEEP_SCAN_PORTS
}

ALERT_KIND_TO_FLAG: dict[str, str] = {
    "new_mac": "onNewMac",
    "critical_offline": "onCriticalOffline",
    "wan_down": "onWanDown",
    "roam": "onRoam",
    "service_down": "onServiceDown",
    "tls_expiring": "onServiceDown",
    "baseline_drift": "onBaselineDrift",
}


class BackupValidationError(ValueError):
    """Raised when a backup filename or snapshot payload fails validation."""


def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _atomic_write_json(target: Path, data: Any, *, mode: int | None = None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_name = ""
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=str(target.parent),
        prefix=f".{target.name}.",
        suffix=".tmp",
        delete=False,
    ) as tmp:
        tmp_name = tmp.name
        json.dump(data, tmp, indent=2, ensure_ascii=False)
        tmp.write("\n")
    try:
        if mode is not None and os.name == "posix":
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, target)
        if mode is not None and os.name == "posix":
            os.chmod(target, mode)
    except Exception:
        if tmp_name and os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise


def mask_webhook_url(url: str) -> str:
    """Mask secret tokens in webhook URLs while preserving host and safe prefix."""
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urllib.parse.urlsplit(raw)
        if parsed.scheme and parsed.netloc:
            parts = [seg for seg in parsed.path.split("/") if seg]
            if len(parts) >= 2:
                safe: list[str] = []
                max_seg = 2 if parts[0].lower() == "api" else 1
                for seg in parts[:max_seg]:
                    if seg.lower().startswith("bot") and ":" in seg:
                        break
                    safe.append(seg)
                prefix = "/" + "/".join(safe) if safe else ""
                return f"{parsed.scheme}://{parsed.netloc}{prefix}/•••"
            return f"{parsed.scheme}://{parsed.netloc}/•••"
    except Exception:
        pass
    return "•••"


def sanitize_alert_error(text: str, secrets: tuple[str, ...] = ()) -> str:
    """Strip webhook URLs, bot tokens, and bearer tokens from logs and error strings."""
    cleaned = str(text or "")
    for secret in secrets:
        if secret and len(secret) >= 4:
            cleaned = cleaned.replace(secret, mask_webhook_url(secret) if "://" in secret else "***")
    cleaned = re.sub(r"bot[0-9A-Za-z:_-]+", "bot***", cleaned)
    cleaned = re.sub(r"(Bearer\s+)\S+", r"\1***", cleaned, flags=re.IGNORECASE)
    return cleaned


class BackupManager:
    """Thread-safe topology snapshot backup & restore manager."""

    def __init__(self, backups_dir: Path, max_keep: int = 10) -> None:
        self.backups_dir = backups_dir
        self.max_keep = max(1, int(max_keep))
        self._lock = threading.Lock()

    def _validate_name(self, name: str) -> Path:
        if not isinstance(name, str) or not BACKUP_NAME_RE.match(name):
            raise BackupValidationError("Invalid backup filename")
        base_resolved = self.backups_dir.resolve()
        candidate = self.backups_dir / name
        if candidate.is_symlink():
            raise BackupValidationError("Backup path cannot be a symlink")
        if candidate.resolve().parent != base_resolved:
            raise BackupValidationError("Invalid backup path")
        return candidate

    def _read_backup_summary(self, path: Path) -> dict[str, Any] | None:
        if not BACKUP_NAME_RE.match(path.name) or not path.is_file() or path.is_symlink():
            return None
        try:
            st = path.stat()
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                return None
            meta = raw.get("meta") if isinstance(raw.get("meta"), dict) else {}
            nodes = raw.get("nodes") if isinstance(raw.get("nodes"), list) else []
            links = raw.get("links") if isinstance(raw.get("links"), list) else []
            ver_match = BACKUP_VER_RE.match(path.name)
            fallback_ver = int(ver_match.group(1)) if ver_match else 1
            version = int(meta.get("version") or fallback_ver)
            saved_at = datetime.datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec="seconds")
            return {
                "name": path.name,
                "version": version,
                "savedAt": saved_at,
                "sizeBytes": st.st_size,
                "nodeCount": len(nodes),
                "linkCount": len(links),
                "_mtimeNs": st.st_mtime_ns,
            }
        except Exception:
            return None

    def _list_backups_locked(self) -> list[dict[str, Any]]:
        if not self.backups_dir.exists():
            return []
        entries: list[dict[str, Any]] = []
        for entry in self.backups_dir.iterdir():
            summary = self._read_backup_summary(entry)
            if summary is not None:
                entries.append(summary)
        entries.sort(key=lambda item: (item["_mtimeNs"], item["name"]), reverse=True)
        for item in entries:
            item.pop("_mtimeNs", None)
        return entries

    def _create_backup_locked(self, topo: dict[str, Any], label: str = "auto") -> dict[str, Any]:
        del label  # Filename must strictly conform to ^topology-v\d+-[0-9T-]+\.json$
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        meta = topo.get("meta") if isinstance(topo.get("meta"), dict) else {}
        try:
            version = max(0, int(meta.get("version") or 1))
        except (TypeError, ValueError):
            version = 1

        stamp = datetime.datetime.now().astimezone().strftime("%Y%m%dT%H%M%S")
        name = f"topology-v{version}-{stamp}.json"
        dest = self.backups_dir / name
        suffix = 1
        while dest.exists():
            name = f"topology-v{version}-{stamp}-{suffix}.json"
            dest = self.backups_dir / name
            suffix += 1

        _atomic_write_json(dest, topo)

        # Prune oldest backups beyond max_keep
        all_items = self._list_backups_locked()
        for stale in all_items[self.max_keep:]:
            stale_path = self.backups_dir / stale["name"]
            try:
                if stale_path.is_file() and not stale_path.is_symlink():
                    stale_path.unlink()
            except OSError:
                pass

        summary = self._read_backup_summary(dest)
        if summary is None:
            nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
            links = topo.get("links") if isinstance(topo.get("links"), list) else []
            return {
                "name": name,
                "version": version,
                "savedAt": _now_iso(),
                "sizeBytes": dest.stat().st_size if dest.exists() else 0,
                "nodeCount": len(nodes),
                "linkCount": len(links),
            }
        summary.pop("_mtimeNs", None)
        return summary

    def list_backups(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._list_backups_locked()

    def create_backup(self, topo: dict[str, Any], label: str = "auto") -> dict[str, Any]:
        with self._lock:
            return self._create_backup_locked(topo, label=label)

    def restore_backup(self, name: str, current_topo: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            target = self._validate_name(name)
            if not target.exists() or not target.is_file():
                raise FileNotFoundError(f"Backup not found: {name}")

            try:
                restored = json.loads(target.read_text(encoding="utf-8-sig"))
            except json.JSONDecodeError as exc:
                raise BackupValidationError(f"Corrupt backup JSON: {exc}") from exc

            if (
                not isinstance(restored, dict)
                or not isinstance(restored.get("nodes"), list)
                or not isinstance(restored.get("links"), list)
            ):
                raise BackupValidationError("Backup file does not contain valid topology nodes and links")

            if (
                isinstance(current_topo, dict)
                and isinstance(current_topo.get("nodes"), list)
                and isinstance(current_topo.get("links"), list)
            ):
                self._create_backup_locked(current_topo, label="pre-restore")

            cur_meta = current_topo.get("meta") if isinstance(current_topo.get("meta"), dict) else {}
            res_meta = restored.setdefault("meta", {})
            if not isinstance(res_meta, dict):
                res_meta = {}
                restored["meta"] = res_meta

            try:
                cur_ver = int(cur_meta.get("version") or 1)
            except (TypeError, ValueError):
                cur_ver = 1
            try:
                res_ver = int(res_meta.get("version") or 1)
            except (TypeError, ValueError):
                res_ver = 1

            res_meta["version"] = max(cur_ver, res_ver) + 1
            return restored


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
        self._load()

    def _load(self) -> None:
        if not self.history_path.exists():
            return
        try:
            raw = json.loads(self.history_path.read_text(encoding="utf-8-sig"))
            if not isinstance(raw, dict):
                return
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

    def _save_locked(self) -> None:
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
                        "ms": int(svc.get("ms") or 0),
                    }
                    if svc.get("tlsDaysLeft") is not None:
                        entry["tlsDaysLeft"] = int(svc["tlsDaysLeft"])
                    bucket.append(entry)
                    if len(bucket) > 48:
                        del bucket[:-48]
                    changed = True
            if changed:
                self._save_locked()

    def get_service_history(self) -> dict[str, list[dict[str, Any]]]:
        with self._lock:
            return {k: [dict(x) for x in v] for k, v in self._service_history.items()}

    def record_alert(self, entry: dict[str, Any]) -> None:
        with self._lock:
            item = dict(entry)
            item.setdefault("id", f"al-{int(time.time() * 1000)}-{len(self._alerts)}")
            item.setdefault("ts", _now_iso())
            item.setdefault("acked", False)
            self._alerts.insert(0, item)
            if len(self._alerts) > 150:
                del self._alerts[150:]
            self._save_locked()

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


def _probe_single_service(
    node_id: str,
    ip: str,
    port: int,
    name: str,
    proto: str,
    timeout_sec: float,
    checked_at: str,
) -> tuple[str, dict[str, Any]]:
    t0 = time.monotonic()
    ok = False
    status_code: int | None = None
    latency_ms: int | None = None
    cert_days_left: int | None = None

    if proto in ("http", "https"):
        conn: http.client.HTTPConnection | None = None
        try:
            if proto == "https":
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                conn = http.client.HTTPSConnection(ip, port, timeout=timeout_sec, context=ctx)
            else:
                conn = http.client.HTTPConnection(ip, port, timeout=timeout_sec)
            conn.request(
                "GET",
                "/",
                headers={"User-Agent": "LanMap-Probe/1.0", "Connection": "close"},
            )
            resp = conn.getresponse()
            status_code = int(resp.status)
            latency_ms = max(1, int(round((time.monotonic() - t0) * 1000)))
            ok = status_code < 500
            if proto == "https" and getattr(conn, "sock", None) is not None:
                try:
                    cert = conn.sock.getpeercert()
                    if isinstance(cert, dict) and cert.get("notAfter"):
                        exp_ts = ssl.cert_time_to_seconds(cert["notAfter"])
                        cert_days_left = int((exp_ts - time.time()) // 86400)
                except Exception:
                    pass
        except (OSError, TimeoutError, http.client.HTTPException, ssl.SSLError, ValueError):
            ok = False
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass
    else:
        try:
            with socket.create_connection((ip, port), timeout=timeout_sec):
                latency_ms = max(1, int(round((time.monotonic() - t0) * 1000)))
                ok = True
        except (OSError, TimeoutError, ValueError):
            ok = False

    return node_id, {
        "name": name,
        "port": port,
        "proto": proto,
        "ok": ok,
        "statusCode": status_code,
        "latencyMs": latency_ms,
        "certDaysLeft": cert_days_left,
        "checkedAt": checked_at,
    }


def _tcp_port_open(ip: str, port: int, timeout_sec: float = 0.45) -> bool:
    try:
        with socket.create_connection((ip, port), timeout=timeout_sec):
            return True
    except (OSError, TimeoutError, ValueError):
        return False


def probe_topology_services(
    topo: dict[str, Any],
    timeout_sec: float = 1.2,
    deep: bool = False,
    node_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Probe priority HTTP/HTTPS/TCP services on online nodes in parallel.

    When deep=True, performs a parallel TCP sweep across DEEP_SCAN_PORTS (65+ common
    homelab/network ports) on every online node, merges newly found open ports into
    node['ports'], and probes all open services.
    """
    t0 = time.monotonic()
    checked_at = _now_iso()
    nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
    if node_ids:
        # The side panel probes one device only, not the whole map.
        wanted = {str(x) for x in node_ids}
        nodes = [n for n in nodes if isinstance(n, dict) and str(n.get("id") or "") in wanted]

    prev_state: dict[tuple[str, int], bool] = {}
    node_by_id: dict[str, dict[str, Any]] = {}
    tasks: list[tuple[str, str, int, str, str]] = []

    if deep:
        # Step 1: fast parallel TCP sweep across all DEEP_SCAN_PORTS on online nodes
        sweep_jobs: list[tuple[str, str, int]] = []
        known_ports_by_node: dict[str, set[int]] = {}
        online_primary_ip: dict[str, str] = {}
        for node in nodes:
            if not isinstance(node, dict):
                continue
            nid = str(node.get("id") or "")
            if not nid:
                continue
            node_by_id[nid] = node
            for prev_svc in node.get("services") or []:
                if isinstance(prev_svc, dict) and isinstance(prev_svc.get("port"), int) and isinstance(prev_svc.get("ok"), bool):
                    prev_state[(nid, prev_svc["port"])] = prev_svc["ok"]
            if node.get("online") is not True:
                continue
            ips = [str(ip).strip() for ip in (node.get("ips") or []) if str(ip).strip()]
            if not ips:
                continue
            primary_ip = ips[0]
            online_primary_ip[nid] = primary_ip
            p_set: set[int] = set()
            for raw_p in node.get("ports") or []:
                try:
                    p_set.add(int(raw_p))
                except (TypeError, ValueError):
                    continue
            known_ports_by_node[nid] = p_set
            candidate_ports = sorted(set(DEEP_SCAN_BY_PORT.keys()) | p_set)
            for p in candidate_ports:
                sweep_jobs.append((nid, primary_ip, p))

        open_by_node: dict[str, set[int]] = {}
        if sweep_jobs:
            sweep_workers = min(64, max(1, len(sweep_jobs)))
            with concurrent.futures.ThreadPoolExecutor(max_workers=sweep_workers) as pool:
                fut_map = {
                    pool.submit(_tcp_port_open, ip, p, 0.45): (nid, p)
                    for nid, ip, p in sweep_jobs
                }
                for fut in concurrent.futures.as_completed(fut_map):
                    nid, p = fut_map[fut]
                    try:
                        if fut.result():
                            open_by_node.setdefault(nid, set()).add(p)
                    except Exception:
                        pass

        # Step 2: update node['ports'] with newly discovered open ports & queue HTTP/HTTPS/TCP probes
        for nid, primary_ip in online_primary_ip.items():
            node = node_by_id[nid]
            found_open = open_by_node.get(nid, set())
            if found_open:
                merged_ports = sorted(known_ports_by_node.get(nid, set()) | found_open)
                node["ports"] = merged_ports
            # Probe every open port (plus any previously-up priority port so down transitions still trigger)
            prev_up_ports = {p for (n_id, p), was_ok in prev_state.items() if n_id == nid and was_ok}
            probe_ports = sorted(found_open | prev_up_ports)
            if not probe_ports:
                node.pop("services", None)
                continue
            for p in probe_ports:
                name, proto = DEEP_SCAN_BY_PORT.get(p) or SERVICE_BY_PORT.get(p) or (f"TCP :{p}", "tcp")
                tasks.append((nid, primary_ip, p, name, proto))
    else:
        for node in nodes:
            if not isinstance(node, dict):
                continue
            nid = str(node.get("id") or "")
            if not nid:
                continue
            node_by_id[nid] = node

            for prev_svc in node.get("services") or []:
                if isinstance(prev_svc, dict) and isinstance(prev_svc.get("port"), int) and isinstance(prev_svc.get("ok"), bool):
                    prev_state[(nid, prev_svc["port"])] = prev_svc["ok"]

            if node.get("online") is not True:
                continue

            ips = [str(ip).strip() for ip in (node.get("ips") or []) if str(ip).strip()]
            if not ips:
                continue

            raw_ports = node.get("ports") or []
            port_set: set[int] = set()
            for raw_p in raw_ports:
                try:
                    port_set.add(int(raw_p))
                except (TypeError, ValueError):
                    continue

            selected = [p for p, _, _ in SERVICE_PRIORITY if p in port_set][:3]
            if not selected:
                node.pop("services", None)
                continue

            primary_ip = ips[0]
            for port in selected:
                name, proto = SERVICE_BY_PORT[port]
                tasks.append((nid, primary_ip, port, name, proto))

    results_by_node: dict[str, list[dict[str, Any]]] = {}
    if tasks:
        max_workers = min(24, max(1, len(tasks)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures = [
                pool.submit(_probe_single_service, nid, ip, port, name, proto, timeout_sec, checked_at)
                for nid, ip, port, name, proto in tasks
            ]
            for fut in concurrent.futures.as_completed(futures):
                try:
                    nid, svc_entry = fut.result()
                    results_by_node.setdefault(nid, []).append(svc_entry)
                except Exception:
                    pass

    priority_rank = {port: idx for idx, (port, _, _) in enumerate(SERVICE_PRIORITY)}
    checked = 0
    up = 0
    down = 0
    down_transitions: list[dict[str, Any]] = []

    for nid, svc_list in results_by_node.items():
        svc_list.sort(key=lambda s: priority_rank.get(int(s["port"]), 999))
        node = node_by_id[nid]
        node["services"] = svc_list
        for svc in svc_list:
            checked += 1
            if svc["ok"]:
                up += 1
            else:
                down += 1
                if prev_state.get((nid, int(svc["port"]))) is True:
                    down_transitions.append({
                        "nodeId": nid,
                        "label": str(node.get("label") or nid),
                        "name": svc["name"],
                        "port": svc["port"],
                    })

    expiring_tls: list[dict[str, Any]] = []
    for nid, node in node_by_id.items():
        for svc in (node.get("services") or []):
            days = svc.get("tlsDaysLeft")
            if isinstance(days, int) and days < 14:
                expiring_tls.append({
                    "nodeId": nid,
                    "label": str(node.get("label") or nid),
                    "name": str(svc.get("name") or svc.get("port")),
                    "port": int(svc.get("port") or 443),
                    "tlsDaysLeft": days,
                })

    duration_ms = int((time.monotonic() - t0) * 1000)
    return {
        "checked": checked,
        "up": up,
        "down": down,
        "durationMs": duration_ms,
        "downTransitions": down_transitions,
        "expiringTls": expiring_tls,
    }


class AlertDispatcher:
    """Cooldown-aware asynchronous webhook dispatcher for Discord, Telegram, Home Assistant, and Generic HTTP."""

    def __init__(
        self,
        settings_getter: Callable[[], dict[str, Any]],
        history_store: HistoryStore | None = None,
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self._settings_getter = settings_getter
        self._history = history_store
        self._logger = logger
        self._lock = threading.Lock()
        self._cooldowns: dict[tuple[str, str], float] = {}

    def _log(self, msg: str) -> None:
        if self._logger is not None:
            self._logger(msg)

    def _build_request(
        self,
        cfg: dict[str, Any],
        kind: str,
        node_id: str,
        label: str,
        title: str,
        message: str,
        ts: str,
    ) -> tuple[str, dict[str, str], dict[str, Any], tuple[str, ...]]:
        provider = str(cfg.get("provider") or "discord").strip().lower()
        if provider not in ALERT_PROVIDERS:
            raise ValueError(f"Unsupported alert provider: {provider}")

        raw_url = str(cfg.get("webhookUrl") or "").strip()
        auth_token = str(cfg.get("authToken") or "").strip()
        chat_id = str(cfg.get("telegramChatId") or "").strip()
        secrets = (raw_url, auth_token)
        headers: dict[str, str] = {
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "LanMap-Alerts/1.0",
        }

        if provider == "discord":
            if not raw_url.startswith(("http://", "https://")):
                raise ValueError("Discord webhook URL must start with http:// or https://")
            payload: dict[str, Any] = {"content": f"**{title}**\n{message}"}
            return raw_url, headers, payload, secrets

        if provider == "slack":
            if not raw_url.startswith(("http://", "https://")):
                raise ValueError("Slack webhook URL must start with http:// or https://")
            payload = {"text": f"*{title}*\n{message}"}
            return raw_url, headers, payload, secrets

        if provider == "pushover":
            app_tok = auth_token or raw_url
            user_key = chat_id
            if not app_tok or not user_key:
                raise ValueError("Pushover App Token (Auth Token) and User Key (Chat/User ID) are required")
            payload = {"token": app_tok, "user": user_key, "title": title[:250], "message": message[:1024]}
            return "https://api.pushover.net/1/messages.json", headers, payload, secrets

        if provider == "telegram":
            target_url = ""
            if raw_url.startswith(("http://", "https://")):
                target_url = raw_url
                if "api.telegram.org/bot" in target_url and not target_url.rstrip("/").endswith("/sendMessage"):
                    target_url = target_url.rstrip("/") + "/sendMessage"
            else:
                token_src = auth_token or raw_url
                if not token_src:
                    raise ValueError("Telegram bot token or webhook URL is required")
                clean_tok = token_src[3:] if token_src.startswith("bot") and ":" in token_src else token_src
                target_url = f"https://api.telegram.org/bot{clean_tok}/sendMessage"
            if not chat_id:
                raise ValueError("Telegram Chat ID is required")
            payload = {"chat_id": chat_id, "text": f"{title}\n{message}"}
            return target_url, headers, payload, secrets

        if provider == "homeassistant":
            if not raw_url.startswith(("http://", "https://")):
                raise ValueError("Home Assistant URL must start with http:// or https://")
            if auth_token:
                headers["Authorization"] = f"Bearer {auth_token}"
            payload = {"title": title, "message": message}
            return raw_url, headers, payload, secrets

        # Generic HTTP JSON webhook
        if not raw_url.startswith(("http://", "https://")):
            raise ValueError("Webhook URL must start with http:// or https://")
        if auth_token:
            headers["Authorization"] = f"Bearer {auth_token}"
        payload = {
            "source": "lanmap",
            "event": kind,
            "nodeId": node_id,
            "label": label,
            "title": title,
            "message": message,
            "ts": ts,
        }
        return raw_url, headers, payload, secrets

    def _deliver(
        self,
        cfg: dict[str, Any],
        kind: str,
        node_id: str,
        label: str,
        title: str,
        message: str,
        ts: str,
    ) -> tuple[bool, str]:
        secrets: tuple[str, ...] = (
            str(cfg.get("webhookUrl") or "").strip(),
            str(cfg.get("authToken") or "").strip(),
        )
        try:
            url, headers, payload, secrets = self._build_request(cfg, kind, node_id, label, title, message, ts)
            parsed = urllib.parse.urlsplit(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError("Invalid webhook URL")

            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=6.0) as resp:
                status = getattr(resp, "status", 200)
                provider = str(cfg.get("provider") or "generic").strip().lower()
                return True, f"Sent via {provider} (HTTP {status})"
        except urllib.error.HTTPError as err:
            err_body = ""
            try:
                err_body = err.read(200).decode("utf-8", errors="replace").strip()
            except Exception:
                pass
            detail = f"Webhook HTTP {err.code}" + (f": {err_body}" if err_body else "")
            return False, sanitize_alert_error(detail, secrets)
        except Exception as exc:
            return False, sanitize_alert_error(str(exc), secrets)

    def _dispatch_worker(
        self,
        cfg: dict[str, Any],
        kind: str,
        node_id: str,
        label: str,
        detail: str,
        ts: str,
    ) -> None:
        title = f"[LanMap] {kind.replace('_', ' ').title()}: {label}"
        ok, info = self._deliver(cfg, kind, node_id, label, title, detail or label, ts)
        provider = str(cfg.get("provider") or "discord")
        if self._history is not None:
            try:
                self._history.record_alert({
                    "ts": ts,
                    "kind": kind,
                    "nodeId": node_id,
                    "label": label,
                    "title": title,
                    "message": detail or label,
                    "provider": provider,
                    "ok": ok,
                    "info": info,
                })
            except Exception:
                pass
        if ok:
            self._log(f"Alert sent ({provider}, {kind}, {label}): {info}")
        else:
            self._log(f"Alert delivery failed ({provider}, {kind}, {label}): {info}")

    def notify(self, kind: str, node_id: str, label: str, detail: str = "", ts: str | None = None) -> bool:
        cfg = self._settings_getter()
        if not isinstance(cfg, dict) or not cfg.get("enabled"):
            return False
        flag = ALERT_KIND_TO_FLAG.get(kind)
        if flag and not cfg.get(flag):
            return False

        try:
            cooldown_sec = max(0, int(cfg.get("cooldownMinutes", 15))) * 60
        except (TypeError, ValueError):
            cooldown_sec = 900

        key = (kind, str(node_id or label or ""))
        now_mono = time.monotonic()
        with self._lock:
            last = self._cooldowns.get(key)
            if last is not None and (now_mono - last) < cooldown_sec:
                return False
            self._cooldowns[key] = now_mono

        ts_val = ts or _now_iso()
        threading.Thread(
            target=self._dispatch_worker,
            args=(dict(cfg), kind, str(node_id or ""), str(label or ""), str(detail or ""), ts_val),
            daemon=True,
        ).start()
        return True

    def send_test_alert(self, cfg_override: dict[str, Any] | None = None) -> tuple[bool, str]:
        base = dict(self._settings_getter() or {})
        if isinstance(cfg_override, dict):
            if "provider" in cfg_override:
                base["provider"] = str(cfg_override["provider"] or "discord").strip().lower()
            if "telegramChatId" in cfg_override:
                base["telegramChatId"] = str(cfg_override["telegramChatId"] or "").strip()
            if cfg_override.get("clearWebhookUrl") is True:
                base["webhookUrl"] = ""
            elif (
                "webhookUrl" in cfg_override
                and cfg_override["webhookUrl"] is not None
                and str(cfg_override["webhookUrl"]).strip() != ""
            ):
                base["webhookUrl"] = str(cfg_override["webhookUrl"]).strip()
            if cfg_override.get("clearAuthToken") is True:
                base["authToken"] = ""
            elif (
                "authToken" in cfg_override
                and cfg_override["authToken"] is not None
                and str(cfg_override["authToken"]).strip() != ""
            ):
                base["authToken"] = str(cfg_override["authToken"]).strip()

        now_iso = _now_iso()
        ok, info = self._deliver(
            base,
            "test",
            "test",
            "LanMap Test",
            "[LanMap] Test Alert",
            f"Test notification from LAN Map at {now_iso}.",
            now_iso,
        )
        if ok:
            self._log(f"Test alert succeeded: {info}")
        else:
            self._log(f"Test alert failed: {info}")
        return ok, info


MAC_HEX_RE = re.compile(r"^[0-9A-F]{6,12}$")
MAC_FULL_HEX_RE = re.compile(r"^[0-9A-F]{12}$")
GENERIC_VENDORS = frozenset({"Unknown", "Unknown Vendor", "Private / Randomized MAC"})


class NodeNotFoundError(LookupError):
    """Raised when a targeted node ID does not exist in topology."""


def _strip_mac_hex(raw: str | None) -> str:
    if not isinstance(raw, str):
        raise ValueError("MAC address must be a string")
    cleaned = re.sub(r"[:\-.\s]+", "", raw.strip()).upper()
    if not MAC_HEX_RE.match(cleaned):
        raise ValueError("Invalid MAC address (expected 6-12 hex characters)")
    return cleaned


def _format_mac_hex(hex_clean: str) -> str:
    return ":".join(hex_clean[i : i + 2] for i in range(0, len(hex_clean), 2))


def _is_rand_hex(hex_clean: str) -> bool:
    return len(hex_clean) >= 2 and hex_clean[1] in ("2", "6", "A", "E")


def _parse_iso_datetime(raw_ts: str) -> datetime.datetime | None:
    text = (raw_ts or "").strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    text = re.sub(r"(\.\d{6})\d+", r"\1", text)
    try:
        return datetime.datetime.fromisoformat(text)
    except ValueError:
        return None


def _parse_retry_after(headers: Any, default_sec: float = 60.0) -> float:
    raw = ""
    if headers is not None:
        try:
            raw = str(headers.get("Retry-After") or "").strip()
        except Exception:
            raw = ""
    if not raw:
        return default_sec
    try:
        return max(5.0, min(3600.0, float(raw)))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        delta = (dt - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
        return max(5.0, min(3600.0, delta))
    except Exception:
        return default_sec


def _redact_api_key(text: str, api_key: str = "") -> str:
    cleaned = sanitize_alert_error(text, (api_key,) if api_key else ())
    if api_key:
        cleaned = cleaned.replace(api_key, "***")
        encoded = urllib.parse.quote(api_key, safe="")
        if encoded:
            cleaned = cleaned.replace(encoded, "***")
    cleaned = re.sub(r"([?&]apiKey=)[^&\s'\"]+", r"\1***", cleaned, flags=re.IGNORECASE)
    return cleaned


def _extract_node_macs(node: dict[str, Any]) -> list[str]:
    found: list[str] = []
    candidates: list[Any] = []
    raw_macs = node.get("macs")
    if isinstance(raw_macs, list):
        candidates.extend(raw_macs)
    raw_mac = node.get("mac")
    if isinstance(raw_mac, str) and raw_mac.strip():
        candidates.extend(re.split(r"[/,;\s]+", raw_mac.strip()))
    for item in candidates:
        if not isinstance(item, str):
            continue
        hex_clean = re.sub(r"[:\-.\s]+", "", item.strip()).upper()
        if not MAC_FULL_HEX_RE.match(hex_clean):
            continue
        if hex_clean in ("000000000000", "FFFFFFFFFFFF"):
            continue
        formatted = _format_mac_hex(hex_clean)
        if formatted not in found:
            found.append(formatted)
    return found


class MacLookupClient:
    """MACLookup.app API v2 client with persistent exact/prefix cache, backoff, and OUI fallback."""

    API_BASE = "https://api.maclookup.app/v2/macs/"
    BACKUP_API_BASE = "https://www.macvendorlookup.com/api/v2/"
    MIN_API_GAP_SEC = 0.12

    def __init__(
        self,
        cache_path: Path,
        settings_getter: Callable[[], dict[str, Any]],
        oui_map: dict[str, str],
        logger: Callable[[str], None] | None = None,
    ) -> None:
        self.cache_path = cache_path
        self._settings_getter = settings_getter
        self._oui_map = {str(k).upper(): str(v) for k, v in (oui_map or {}).items()}
        self._logger = logger
        self._cache_lock = threading.Lock()
        self._net_lock = threading.Lock()
        self._cache: dict[str, dict[str, dict[str, Any]]] | None = None
        self._cache_stat: tuple[int, int] | None = None
        self._cache_generation = 0
        self._cooldown_until_mono = 0.0
        self._last_api_call_mono = 0.0

    def _log(self, msg: str) -> None:
        if self._logger is not None:
            self._logger(msg)

    def _read_settings(self) -> tuple[bool, int, str]:
        raw = self._settings_getter() if self._settings_getter else {}
        cfg = raw if isinstance(raw, dict) else {}
        enabled = bool(cfg.get("enabled", True))
        try:
            ttl_days = max(1, min(365, int(cfg.get("cacheTtlDays", 30))))
        except (TypeError, ValueError):
            ttl_days = 30
        raw_key = cfg.get("apiKey")
        api_key = str(raw_key).strip() if raw_key is not None else ""
        return enabled, ttl_days, api_key

    def _ensure_cache_loaded_locked(self) -> dict[str, dict[str, dict[str, Any]]]:
        if not self.cache_path.exists():
            self._cache = {"macs": {}, "prefixes": {}}
            self._cache_stat = None
            return self._cache
        try:
            st = self.cache_path.stat()
            sig = (st.st_mtime_ns, st.st_size)
            if self._cache is not None and self._cache_stat == sig:
                return self._cache
            raw = json.loads(self.cache_path.read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                macs_raw = raw.get("macs") if isinstance(raw.get("macs"), dict) else {}
                prefixes_raw = raw.get("prefixes") if isinstance(raw.get("prefixes"), dict) else {}
                self._cache = {
                    "macs": {str(k).upper(): dict(v) for k, v in macs_raw.items() if isinstance(v, dict)},
                    "prefixes": {str(k).upper(): dict(v) for k, v in prefixes_raw.items() if isinstance(v, dict)},
                }
                self._cache_stat = sig
                return self._cache
        except Exception:
            pass
        self._cache = {"macs": {}, "prefixes": {}}
        self._cache_stat = None
        return self._cache

    def _save_cache_locked(self) -> None:
        if self._cache is None:
            self._cache = {"macs": {}, "prefixes": {}}
        _atomic_write_json(self.cache_path, self._cache)
        try:
            st = self.cache_path.stat()
            self._cache_stat = (st.st_mtime_ns, st.st_size)
        except OSError:
            self._cache_stat = None

    def cache_count(self) -> int:
        with self._cache_lock:
            cache = self._ensure_cache_loaded_locked()
            return len(cache["macs"])

    def clear_cache(self) -> int:
        with self._cache_lock:
            self._cache_generation += 1
            self._cache = {"macs": {}, "prefixes": {}}
            self._save_cache_locked()
            return 0

    @staticmethod
    def _is_entry_fresh(entry: dict[str, Any], ttl_days: int) -> bool:
        dt = _parse_iso_datetime(str(entry.get("fetchedAt") or ""))
        if dt is None:
            return False
        now = datetime.datetime.now(dt.tzinfo) if dt.tzinfo is not None else datetime.datetime.now()
        days = ttl_days if entry.get("found") else min(7, ttl_days)
        age_sec = (now - dt).total_seconds()
        return age_sec < max(1, days) * 86400

    def _get_cached(self, hex_clean: str, formatted_mac: str, ttl_days: int) -> dict[str, Any] | None:
        with self._cache_lock:
            cache = self._ensure_cache_loaded_locked()
            entry = cache["macs"].get(hex_clean)
            if isinstance(entry, dict) and self._is_entry_fresh(entry, ttl_days):
                out = dict(entry)
                out["mac"] = formatted_mac
                return out
            for plen in (9, 7, 6):
                if len(hex_clean) >= plen:
                    p_entry = cache["prefixes"].get(hex_clean[:plen])
                    if isinstance(p_entry, dict) and self._is_entry_fresh(p_entry, ttl_days):
                        out = dict(p_entry)
                        out["mac"] = formatted_mac
                        return out
        return None

    def _store_cached(self, hex_clean: str, info: dict[str, Any], gen_before: int) -> None:
        with self._cache_lock:
            if self._cache_generation != gen_before:
                return
            cache = self._ensure_cache_loaded_locked()
            stored = dict(info)
            cache["macs"][hex_clean] = stored
            prefix = re.sub(r"[^0-9A-F]", "", str(stored.get("macPrefix") or "").upper())
            if stored.get("found") and MAC_HEX_RE.match(prefix):
                cache["prefixes"][prefix] = dict(stored)
            self._save_cache_locked()

    @staticmethod
    def _make_rand_info(formatted_mac: str) -> dict[str, Any]:
        return {
            "mac": formatted_mac,
            "found": False,
            "company": "",
            "country": "",
            "address": "",
            "macPrefix": "",
            "blockType": "",
            "blockStart": "",
            "blockEnd": "",
            "blockSize": 0,
            "updated": "",
            "isRand": True,
            "isPrivate": False,
            "source": "local-rand",
            "fetchedAt": _now_iso(),
        }

    def _make_oui_fallback(self, hex_clean: str, formatted_mac: str) -> dict[str, Any]:
        prefix6 = hex_clean[:6]
        oui_colon = f"{prefix6[0:2]}:{prefix6[2:4]}:{prefix6[4:6]}"
        company = str(self._oui_map.get(oui_colon) or "").strip()
        found = bool(company)
        return {
            "mac": formatted_mac,
            "found": found,
            "company": company,
            "country": "",
            "address": "",
            "macPrefix": prefix6 if found else "",
            "blockType": "MA-L" if found else "",
            "blockStart": f"{prefix6}000000" if found else "",
            "blockEnd": f"{prefix6}FFFFFF" if found else "",
            "blockSize": 16777215 if found else 0,
            "updated": "",
            "isRand": False,
            "isPrivate": False,
            "source": "local-oui",
            "fetchedAt": _now_iso(),
        }

    @staticmethod
    def _normalize_api_payload(payload: dict[str, Any], formatted_mac: str) -> dict[str, Any]:
        found = bool(payload.get("found"))
        mac_prefix = re.sub(r"[^0-9A-F]", "", str(payload.get("macPrefix") or "").upper())
        try:
            block_size = max(0, int(payload.get("blockSize") or 0))
        except (TypeError, ValueError):
            block_size = 0
        return {
            "mac": formatted_mac,
            "found": found,
            "company": str(payload.get("company") or "").strip(),
            "country": str(payload.get("country") or "").strip(),
            "address": str(payload.get("address") or "").strip(),
            "macPrefix": mac_prefix,
            "blockType": str(payload.get("blockType") or "").strip(),
            "blockStart": str(payload.get("blockStart") or "").strip().upper(),
            "blockEnd": str(payload.get("blockEnd") or "").strip().upper(),
            "blockSize": block_size,
            "updated": str(payload.get("updated") or "").strip(),
            "isRand": bool(payload.get("isRand", False)),
            "isPrivate": bool(payload.get("isPrivate", False)),
            "source": "maclookup.app",
            "fetchedAt": _now_iso(),
        }

    def _fetch_from_api(self, hex_clean: str, formatted_mac: str, api_key: str) -> dict[str, Any]:
        if not MAC_HEX_RE.match(hex_clean):
            raise ValueError("Invalid MAC address")
        # Only the 24-bit OUI leaves the network: the vendor is fully determined by it for MA-L
        # blocks, and the device-specific half of the MAC is nobody else's business.
        url = f"{self.API_BASE}{hex_clean[:6]}"
        if api_key:
            url += "?" + urllib.parse.urlencode({"apiKey": api_key})

        with self._net_lock:
            now_mono = time.monotonic()
            if now_mono < self._cooldown_until_mono:
                rem = int(round(self._cooldown_until_mono - now_mono))
                raise RuntimeError(f"Rate-limit cooldown active ({rem}s remaining)")

            elapsed = now_mono - self._last_api_call_mono
            if elapsed < self.MIN_API_GAP_SEC:
                time.sleep(self.MIN_API_GAP_SEC - elapsed)

            self._last_api_call_mono = time.monotonic()
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "LanMap-MacLookup/1.0", "Accept": "application/json"},
                method="GET",
            )
            try:
                with urllib.request.urlopen(req, timeout=4.0) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as err:
                if err.code == 429:
                    retry_sec = _parse_retry_after(err.headers, default_sec=60.0)
                    self._cooldown_until_mono = time.monotonic() + retry_sec
                    raise RuntimeError(f"MACLookup HTTP 429 rate limited; backing off {int(retry_sec)}s") from err
                err_body = ""
                try:
                    err_body = err.read(200).decode("utf-8", errors="replace").strip()
                except Exception:
                    pass
                detail = f"MACLookup HTTP {err.code}" + (f": {err_body}" if err_body else "")
                raise RuntimeError(_redact_api_key(detail, api_key)) from err
            except Exception as exc:
                raise RuntimeError(_redact_api_key(str(exc), api_key)) from exc

        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Unexpected MACLookup API response format")
        if data.get("success") is False:
            err_msg = str(data.get("error") or "MACLookup API returned success=false")
            raise RuntimeError(_redact_api_key(err_msg, api_key))
        return self._normalize_api_payload(data, formatted_mac)

    def _fetch_from_macvendorlookup(self, hex_clean: str, formatted_mac: str) -> dict[str, Any] | None:
        """Secondary OUI lookup via https://www.macvendorlookup.com/api/v2/<mac>."""
        url = f"{self.BACKUP_API_BASE}{urllib.parse.quote(hex_clean[:6], safe='')}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "LanMap-MacLookup/1.0", "Accept": "application/json"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            if getattr(resp, "status", 200) == 204:
                return None
            raw = resp.read().decode("utf-8", errors="replace").strip()
        if not raw:
            return None
        parsed = json.loads(raw)
        item = parsed[0] if isinstance(parsed, list) and parsed else (parsed if isinstance(parsed, dict) else None)
        if not isinstance(item, dict):
            return None
        company = str(item.get("company") or "").strip()
        if not company:
            return None
        addr_parts = [str(item.get(k) or "").strip() for k in ("addressL1", "addressL2", "addressL3")]
        address = ", ".join(p for p in addr_parts if p)
        country = str(item.get("country") or "").strip().upper()
        prefix = formatted_mac[:8] if len(formatted_mac) >= 8 else formatted_mac
        now_iso = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        return {
            "found": True,
            "macPrefix": prefix,
            "company": company,
            "address": address,
            "country": country,
            "blockType": str(item.get("type") or "").strip(),
            "isPrivate": False,
            "isRand": False,
            "source": "macvendorlookup.com",
            "fetchedAt": now_iso,
        }

    def _lookup_internal(
        self,
        mac: str,
        *,
        force_refresh: bool = False,
        allow_api: bool = True,
    ) -> tuple[dict[str, Any], bool, dict[str, bool]]:
        hex_clean = _strip_mac_hex(mac)
        formatted_mac = _format_mac_hex(hex_clean)

        if _is_rand_hex(hex_clean):
            return self._make_rand_info(formatted_mac), False, {"api_called": False, "api_error": False}

        enabled, ttl_days, api_key = self._read_settings()

        if not force_refresh:
            cached = self._get_cached(hex_clean, formatted_mac, ttl_days)
            if cached is not None:
                return cached, True, {"api_called": False, "api_error": False}

        if not enabled or not allow_api:
            return self._make_oui_fallback(hex_clean, formatted_mac), False, {"api_called": False, "api_error": False}

        with self._net_lock:
            in_cooldown = time.monotonic() < self._cooldown_until_mono

        with self._cache_lock:
            gen_before = self._cache_generation

        primary_err: Exception | None = None
        if not in_cooldown:
            try:
                info = self._fetch_from_api(hex_clean, formatted_mac, api_key)
                if info.get("found") and info.get("company"):
                    self._store_cached(hex_clean, info, gen_before)
                    return info, False, {"api_called": True, "api_error": False}
            except Exception as exc:
                primary_err = exc

        # Secondary backup API: https://www.macvendorlookup.com/api/v2/
        try:
            backup_info = self._fetch_from_macvendorlookup(hex_clean, formatted_mac)
            if backup_info and backup_info.get("company"):
                self._store_cached(hex_clean, backup_info, gen_before)
                return backup_info, False, {"api_called": True, "api_error": False}
        except Exception as b_exc:
            if primary_err is None:
                primary_err = b_exc

        if primary_err is not None:
            self._log(f"MACLookup fallback to local OUI for {formatted_mac}: {_redact_api_key(str(primary_err), api_key)}")
            return self._make_oui_fallback(hex_clean, formatted_mac), False, {"api_called": True, "api_error": True}
        return self._make_oui_fallback(hex_clean, formatted_mac), False, {"api_called": True, "api_error": False}

    def lookup(self, mac: str, force_refresh: bool = False) -> tuple[dict[str, Any], bool]:
        info, cached, _meta = self._lookup_internal(mac, force_refresh=force_refresh, allow_api=True)
        return info, cached

    def enrich_topology(
        self,
        topo: dict[str, Any],
        node_id: str | None = None,
        force: bool = False,
        *,
        only_missing: bool = False,
        max_api_calls: int | None = None,
        stop_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        nodes = topo.get("nodes") if isinstance(topo.get("nodes"), list) else []
        target_id = str(node_id).strip() if node_id is not None and str(node_id).strip() else None

        if target_id is not None:
            candidates = [n for n in nodes if isinstance(n, dict) and n.get("id") == target_id]
            if not candidates:
                raise NodeNotFoundError(f"Node not found: {target_id}")
        else:
            candidates = [n for n in nodes if isinstance(n, dict)]

        mac_nodes: list[tuple[dict[str, Any], list[str]]] = []
        for node in candidates:
            macs = _extract_node_macs(node)
            if macs:
                mac_nodes.append((node, macs))

        enriched = 0
        from_cache = 0
        api_calls = 0
        errors = 0

        for node, macs in mac_nodes:
            if stop_event is not None and stop_event.is_set():
                break

            if only_missing and not force:
                existing = node.get("macInfo")
                if isinstance(existing, dict) and existing.get("mac"):
                    continue

            chosen_mac = macs[0]
            for cand in macs:
                if not _is_rand_hex(re.sub(r"[:\-.\s]+", "", cand)):
                    chosen_mac = cand
                    break

            allow_api = max_api_calls is None or api_calls < max_api_calls
            if not allow_api and only_missing:
                hex_clean = re.sub(r"[:\-.\s]+", "", chosen_mac).upper()
                if not _is_rand_hex(hex_clean):
                    _en, ttl_days, _key = self._read_settings()
                    if self._get_cached(hex_clean, chosen_mac, ttl_days) is None:
                        continue

            info, cached, meta = self._lookup_internal(
                chosen_mac,
                force_refresh=force,
                allow_api=allow_api,
            )
            node["macInfo"] = info
            enriched += 1
            if cached:
                from_cache += 1
            if meta.get("api_called"):
                api_calls += 1
            if meta.get("api_error"):
                errors += 1

            cur_vendor = str(node.get("vendor") or "").strip()
            if info.get("found") and info.get("company") and (not cur_vendor or cur_vendor in GENERIC_VENDORS):
                node["vendor"] = info["company"]

        return {
            "totalNodes": len(mac_nodes),
            "enriched": enriched,
            "fromCache": from_cache,
            "apiCalls": api_calls,
            "errors": errors,
            "cacheCount": self.cache_count(),
        }
