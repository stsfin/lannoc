"""Z9 Control Center: the switches, routers, modems and servers of lannoc_client_sync.py in the status scan.

Reads every client that is switched on and merges the answers into the map of the scan. Nebula, Aruba Central, iLO and SNMP have
a box for it on their card ("auto-sync during status scans"); a device in the Network devices list is paused there instead. All devices are read side by side, so the scan waits for the slowest one and not for all of them in turn.
"""
from __future__ import annotations

from typing import Any, Callable

import aruba_central_client
import aruba_client
import ilo_client
import nebula_client
import routeros_client
import sagemcom_client
import snmp_client
import swos_client
from lannoc_client_sync import NoneAnswered, device_name, error_line, failed, problem, read_all, synced, targets

_ONE: dict[str, tuple[Callable[..., Any], Callable[[dict[str, Any]], dict[str, Any]] | None, bool]] = {  # (merge, status fields, by its address)
    "sagemcom": (sagemcom_client.apply_sagemcom_snapshot, None, True),
    "ilo": (ilo_client.apply_ilo_snapshot, ilo_client.status_fields, True),
    "nebula": (nebula_client.apply_nebula_snapshot, nebula_client.status_fields, False),
    "aruba_central": (aruba_central_client.apply_aruba_central_snapshot, aruba_central_client.status_fields, False),
}
_LISTS: dict[str, tuple[Callable[..., Any], Callable[..., Any], bool]] = {  # (read, merge, needs a password)
    "swos": (swos_client.read_saved, swos_client.apply_swos_snapshot, False),
    "routeros": (routeros_client.read_saved, routeros_client.apply_routeros_snapshot, False),
    "aruba": (aruba_client.read_saved, aruba_client.apply_aruba_snapshot, True),
}
_ALWAYS = ("sagemcom", "swos", "routeros", "aruba")  # an old "off" from their former cards has no box any more
_SECTIONS = ("sagemcom", "ilo", "swos", "routeros", "nebula", "aruba", "arubaCentral", "snmp")


def sync_on_scan(clients: dict[str, dict[str, Any]], topo: dict[str, Any], now_iso: str, log: Callable[[str], None],
                 tell: Callable[[str, dict[str, Any] | None, Any, Exception | None], None] = lambda *a: None) -> set[str]:
    """Returns the ids of the map devices that were found online. tell() gets every answer: (client, device of a list, answer, error)."""
    jobs: list[tuple[str, dict[str, Any] | None, Callable[[], Any]]] = []
    for name, state in clients.items():
        client = state["client"]
        cfg = client if name == "snmp" else client.cfg
        if not (cfg.enabled and (cfg.auto_sync_on_scan or name in _ALWAYS)):
            continue
        if name == "snmp":
            jobs.append((name, None, lambda c=cfg: snmp_client.read_targets(c, topo.get("nodes") or [])))
        elif name in _LISTS:
            read, _, needs_password = _LISTS[name]
            for d in targets(state, needs_password, swos_client.env_switch if name == "swos" else lambda c: []):
                jobs.append((name, d, lambda r=read, c=client, d=d: r(c, d)))
        elif client.is_configured:
            jobs.append((name, None, client.fetch_snapshot))

    good: dict[str, list[tuple[dict[str, Any] | None, Any]]] = {}
    bad: dict[str, list[dict[str, Any]]] = {}
    for (name, d, _), answer, exc in read_all(jobs, lambda job: job[2]()):
        if exc is None and name == "snmp":
            good[name] = [(n, snap) for n, snap, fault in answer if fault is None]
            bad[name] = snmp_client.problems(answer)
        elif exc is None:
            good.setdefault(name, []).append((d, answer))
        else:
            bad.setdefault(name, []).append(problem(exc, device_name(d) if d else ""))
        tell(name, d, answer, exc)

    for name in {j[0]: None for j in jobs}:
        state, answers, errors = clients[name], good.get(name) or [], list(bad.get(name) or [])
        for d, snap in answers:
            try:
                if name == "snmp":
                    snmp_client.apply_snmp_snapshot(d, snap, now_iso)
                elif name in _LISTS:
                    _LISTS[name][1](topo, snap, now_iso, host=d["host"])
                else:
                    apply, _, by_host = _ONE[name]
                    apply(topo, snap, now_iso, **({"host": state["client"].cfg.host} if by_host else {}))
            except Exception as exc:  # one odd answer must not stop the scan
                errors.append(problem(exc, device_name(d) if d and "host" in d else ""))
        if answers:
            last = answers[-1][1]
            if name == "snmp":
                fields = {"enabled": True, "polledDevices": len(answers)}
            elif name in _LISTS:
                fields = swos_client.status_fields(last) if name == "swos" else {"syncedCount": len(answers)}
            else:
                fields = (_ONE[name][1] or state["status_fields"])(last)
            synced(state["status"], now_iso, fields)
        elif errors:
            failed(state["status"], NoneAnswered(errors))
        for e in errors:
            log(f"{name} skipped in the status scan: {error_line(e)}")
    return {str(n["id"]) for n in topo.get("nodes") or [] if isinstance(n, dict) and n.get("id") and n.get("online") is True
            and any(isinstance(n.get(k), dict) and n[k].get("syncedAt") == now_iso for k in _SECTIONS)}
