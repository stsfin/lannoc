"""What is kept of a scan: latency, up/down states and the known devices."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from lannoc_common import first_node_ip
from lannoc_device_uptime import record_node_states
from lannoc_latency import flush_latency_history, record_latency_sample
from lannoc_rogue_mac import evaluate_rogue_devices


def _latency(data_dir: Path, nodes: list[dict[str, Any]]) -> None:
    on_map = set()
    for n in nodes:
        ip, online = first_node_ip(n), n.get("online")
        if ip:
            on_map.add(ip)
            if isinstance(online, bool):
                record_latency_sample(data_dir, ip, n.get("pingMs") if online else None, online)
    flush_latency_history(data_dir, on_map)


def save(data_dir: Path, nodes: list[dict[str, Any]], log: Callable[[str], None]) -> None:
    """Each on its own: an error in one does not stop the others, and the log names it."""
    for what, step in (("latency", _latency), ("up/down history", record_node_states), ("known devices", evaluate_rogue_devices)):
        try:
            step(data_dir, nodes)
        except Exception as exc:
            log(f"Scan: the {what} could not be saved: {exc}")
