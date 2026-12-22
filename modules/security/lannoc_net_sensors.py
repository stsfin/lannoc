"""The old names of the NetFlow collector, kept for imports. The collector is modules/map/lannoc_netflow.py.

The sensors that were here have their own files: lannoc_dnsbl_audit.py, lannoc_dhcp_arp_guard.py, lannoc_snmp_trap_receiver.py
and lannoc_port_vlan_audit.py.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def ingest_netflow_records(data_dir: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    import lannoc_netflow
    return lannoc_netflow.ingest_records(data_dir, records)


def get_netflow_top_talkers(data_dir: Path, limit: int = 25) -> dict[str, Any]:
    import lannoc_netflow
    return lannoc_netflow.flows_view(data_dir, limit=limit)


def start_netflow_collector(data_dir: Path, port: int = 2055) -> dict[str, Any]:
    import lannoc_netflow
    res = lannoc_netflow.start(netflow_port=max(1, min(65535, int(port or 2055))), data_dir=data_dir)
    if not res["ok"]:
        return {"ok": False, "error": f"Failed to bind UDP :{res['netflowPort']}: {res['error']}"}
    return {"ok": True, "running": True, "port": res["netflowPort"]}


def stop_netflow_collector() -> dict[str, Any]:
    import lannoc_netflow
    lannoc_netflow.stop()
    return {"ok": True, "running": False}
