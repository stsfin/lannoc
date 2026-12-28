"""The load of a Linux computer from Prometheus Node Exporter (port 9100)."""
from __future__ import annotations

import re
from typing import Any

from z9_common import add_reason as _note, http_get_text as _http_get_text, to_float as _to_float, url_host

PROM_LINE_RE = re.compile(
    r"^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{([^}]*)\})?\s+"
    r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?|[Nn]a[Nn]|[+-]?[Ii]nf)"
)


def _parse_prom_labels(raw_labels: str | None) -> dict[str, str]:
    labels: dict[str, str] = {}
    if not raw_labels:
        return labels
    for m in re.finditer(r'([a-zA-Z_][a-zA-Z0-9_]*)="((?:[^"\\]|\\.)*)"', raw_labels):
        labels[m.group(1)] = m.group(2)
    return labels


def _probe_node_exporter(ip: str, timeout_sec: float = 1.5, why: list[Exception] | None = None) -> dict[str, Any] | None:
    """`why`, here and in the other probes: a list that gets the reason when there is no answer."""
    try:
        text = _http_get_text(f"http://{url_host(ip)}:9100/metrics", timeout_sec=timeout_sec)
    except Exception as exc:
        _note(why, exc)
        return None

    cpu_load1: float | None = None
    mem_total: float | None = None
    mem_avail: float | None = None
    root_fs_candidates: list[tuple[float, float]] = []
    fs_sizes: dict[str, float] = {}
    fs_avails: dict[str, float] = {}
    temps: list[float] = []

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = PROM_LINE_RE.match(stripped)
        if not m:
            continue
        name, raw_labels, raw_val = m.group(1), m.group(2), m.group(3)
        val = _to_float(raw_val)
        if val is None:
            continue

        if name == "node_load1":
            cpu_load1 = round(val, 2)
        elif name == "node_memory_MemTotal_bytes":
            mem_total = val
        elif name == "node_memory_MemAvailable_bytes":
            mem_avail = val
        elif name in ("node_filesystem_size_bytes", "node_filesystem_avail_bytes"):
            labels = _parse_prom_labels(raw_labels)
            if labels.get("mountpoint") == "/" and labels.get("fstype") != "rootfs":
                key = f"{labels.get('device', '')}|{labels.get('fstype', '')}"
                if name == "node_filesystem_size_bytes":
                    fs_sizes[key] = val
                else:
                    fs_avails[key] = val
        elif name in ("node_hwmon_temp_celsius", "node_thermal_zone_temp"):
            temp_c = val / 1000.0 if 1000.0 <= val <= 150000.0 else val
            if 0.0 < temp_c < 150.0:
                temps.append(round(temp_c, 1))

    for key, sz in fs_sizes.items():
        if key in fs_avails and sz > 0:
            root_fs_candidates.append((sz, fs_avails[key]))

    out: dict[str, Any] = {}
    if cpu_load1 is not None:
        out["cpuLoad1"] = cpu_load1
    if mem_total is not None and mem_avail is not None and mem_total > 0:
        mem_pct = max(0.0, min(100.0, ((mem_total - mem_avail) / mem_total) * 100.0))
        out["memPct"] = round(mem_pct, 1)
    if root_fs_candidates:
        fs_size, fs_avail = max(root_fs_candidates, key=lambda pair: pair[0])
        if fs_size > 0:
            disk_pct = max(0.0, min(100.0, ((fs_size - fs_avail) / fs_size) * 100.0))
            out["diskPct"] = round(disk_pct, 1)
    if temps:
        out["tempC"] = max(temps)
    return out or None
