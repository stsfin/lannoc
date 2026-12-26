"""Z9 Control Center: what the Test and Sync routes of the network clients share.

The Sagemcom, SNMP, HP iLO, MikroTik SwOS and RouterOS, Zyxel Nebula, HP Aruba and Aruba Central clients each list their own
routes in their client file. A sync reads the device and then, under the scan lock, merges the answer into the map, bumps the
map version and saves; sync_one() does that for one device or cloud account, sync_list() for a list of saved devices. The
status scan does the same in lannoc_client_scan.py.

The client objects, the saved device lists and the last-known status stay in serve_map, because Settings and the scan loop
use them too. The "network_clients" service hands them over: {name: {"client", "status", "devices"}}.
"""
from __future__ import annotations

import datetime
import json
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Iterable

from lannoc_common import KeyedError, NumberError, node_ips, node_macs, open_url, secret_for, service_refused


class NoneAnswered(RuntimeError):
    """None of the devices of a sync answered; the text is their errors, errors their problem()s with a name."""

    def __init__(self, errors: list[dict[str, Any]]) -> None:
        self.errors = errors
        super().__init__("; ".join(map(error_line, errors[:3])) + (f" (+{len(errors) - 3})" if len(errors) > 3 else ""))


def problem(exc: Exception, name: str = "") -> dict[str, Any]:
    """An error as the page can show it in the user's language: {"error", "error_key", "error_params"}, with the device's name."""
    out = exc.refusal() if isinstance(exc, (KeyedError, NumberError)) else {"error": str(exc) or type(exc).__name__}
    out.pop("ok", None)
    return {"name": name, **out} if name else out


def error_line(err: dict[str, Any]) -> str:
    return f"{err['name']}: {err['error']}" if err.get("name") else str(err["error"])


def refusal(exc: Exception) -> dict[str, Any]:
    """The answer of a sync that failed."""
    if isinstance(exc, NoneAnswered):
        return {"ok": False, "error": str(exc), "errorList": exc.errors}
    return {"ok": False, **problem(exc)}


def failed(status: dict[str, Any], exc: Exception) -> None:
    status.update({"connected": False, "lastError": str(exc), "lastProblems": exc.errors if isinstance(exc, NoneAnswered) else [problem(exc)]})


# --- asking a device ---------------------------------------------------------------------------------------------------

def login_refused() -> KeyedError:
    return KeyedError("vndErrLogin", "The device refused the sign-in. Check the user name and the password.")


def not_this_service(service: str) -> KeyedError:
    return KeyedError("errNotThisService", f"Something answers at this address, but not as {service} does. Check the address and the port.", {"service": service})


def device_said(service: str, text: Any) -> KeyedError:
    text = " ".join(str(text or "").split())[:220]
    return KeyedError("errDeviceSaid", f"{service} answered: {text}", {"service": service, "detail": text})


def ask_device(service: str, req: Any, timeout: float, *, verify_ssl: bool = False, handlers: tuple[Any, ...] = (),
               refused: Callable[[], KeyedError] = login_refused) -> tuple[str, Any]:
    """(text, headers) of a device's answer. Never follows a redirect, which would carry the password along. refused() is
    raised for a refused sign-in, and any other fault as a KeyedError with the HTTP status in .params."""
    try:
        with open_url(req, timeout, insecure=not verify_ssl, handlers=handlers) as resp:
            return resp.read().decode("utf-8", errors="replace"), resp.headers
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise refused() from exc
        try:
            detail = exc.read(2000).decode("utf-8", errors="replace").strip()
        except OSError:
            detail = ""
        raise service_refused(service, exc.code, exc.reason if not detail or detail.startswith("<") else detail) from exc
    except OSError as exc:  # it stopped in the middle of its answer
        raise KeyedError("v60WrFailed", f"{service} did not answer: {exc}", {"vendor": service, "detail": str(exc)}) from exc


def ask_device_json(service: str, req: Any, timeout: float, **kw: Any) -> Any:
    text, _ = ask_device(service, req, timeout, **kw)
    if not text.strip():
        return {}
    try:
        return json.loads(text)
    except ValueError as exc:
        raise not_this_service(service) from exc


def http_status(exc: Exception) -> int:
    """The HTTP status behind an error of ask_device(), or 0."""
    return int(exc.params.get("status") or 0) if isinstance(exc, KeyedError) else 0


def find_node(nodes: Iterable[Any], section: str, *, serial: Any = "", host: str = "", macs: Iterable[str] = (), name: str = "") -> dict[str, Any] | None:
    """The map device behind an answer: by the serial number of an earlier sync, the address, a MAC address, or exactly its
    name when just one device has it. A name inside a longer one is no match: it would take over another device."""
    all_nodes = [n for n in nodes if isinstance(n, dict)]
    sn, wanted, nm = str(serial or "").strip().upper(), {str(m).upper() for m in macs if m}, str(name or "").strip().lower()
    for match in (lambda n: sn and str((n.get(section) or {}).get("serial") or (n.get(section) or {}).get("serialNumber") or "").strip().upper() == sn,
                  lambda n: host and host in node_ips(n), lambda n: wanted & set(node_macs(n))):
        hit = next((n for n in all_nodes if match(n)), None)
        if hit is not None:
            return hit
    same = [n for n in all_nodes if nm and str(n.get("label") or "").strip().lower() == nm]
    return same[0] if len(same) == 1 else None


def now_at(node: dict[str, Any], section: str, host: str) -> None:
    """The device answered at this address: it takes the place of the one it had at the sync before."""
    old = (node.get(section) or {}).get("host")
    if host and host not in (node.get("ips") or []):
        node["ips"] = [ip for ip in node.get("ips") or [] if ip != old] + [host]


def only_one(nodes: Iterable[Any], test: Callable[[dict[str, Any]], Any]) -> dict[str, Any] | None:
    hits = [n for n in nodes if isinstance(n, dict) and test(n)]
    return hits[0] if len(hits) == 1 else None


# --- the routes --------------------------------------------------------------------------------------------------------


def client_state(req: Any, name: str) -> dict[str, Any]:
    return req.service("network_clients")[name]


def form(req: Any, key: str) -> dict[str, Any] | None:
    """What the operator typed (the body, or its part under key), or None after answering 400 to a body that is no object."""
    body = req.http._read_json_body(allow_empty=True)
    if not isinstance(body, dict):
        req.send(400, {"ok": False, "error": "Invalid JSON body"})
        return None
    return body[key] if isinstance(body.get(key), dict) else body


def typed(inc: dict[str, Any], key: str, saved: Any) -> Any:
    """The typed value, or the saved one when the field is missing or empty."""
    return inc[key] if inc.get(key) not in (None, "") else saved


def test_secret(inc: dict[str, Any], key: str, saved: Any, new: tuple[bool, Any, Any], old: tuple[bool, Any, Any]) -> str:
    """The password for a test: the typed one, or the saved one if (https, host, port) are still those it was saved for."""
    if inc.get(key) not in (None, ""):
        return str(inc[key])
    url = lambda a: f"{'https' if a[0] else 'http'}://{a[1]}:{a[2]}"
    return secret_for("", saved, url(new), url(old))


def saved_device(state: dict[str, Any], device_id: str) -> dict[str, Any] | None:
    return next((d for d in state["devices"] if d.get("id") == device_id), None) if device_id else None


def _now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _bump_and_save(req: Any, topo: dict[str, Any]) -> int:
    meta = topo.setdefault("meta", {})
    meta["version"] = int(meta.get("version") or 1) + 1
    req.service("save_topology")(topo)
    return meta["version"]


def _counts(res: dict[str, Any]) -> dict[str, Any]:
    return {"matched": res.get("matched", 0), "imported": res.get("imported", 0), "unmatched": res.get("unmatched", 0),
            "unmatchedSample": res.get("unmatchedSample") or []}


def synced(status: dict[str, Any], now_iso: str, fields: dict[str, Any]) -> None:
    status.update({"configured": True, "connected": True, "lastSyncAt": now_iso, "lastError": None, "lastProblems": [], **fields})


def read_all(devices: list[Any], read: Callable[[Any], Any]) -> list[tuple[Any, Any, Exception | None]]:
    """Reads devices side by side: [(device, answer or None, error or None)] in their order."""
    def one(d: Any) -> tuple[Any, Any, Exception | None]:
        try:
            return d, read(d), None
        except Exception as exc:
            return d, None, exc
    if not devices:
        return []
    with ThreadPoolExecutor(max_workers=min(16, len(devices)), thread_name_prefix="client-read") as pool:
        return list(pool.map(one, devices))


def not_set_up(name: str) -> dict[str, Any]:
    return KeyedError("shErrSetup", f"{name} is not set up yet. Add its address and key in Settings.", {"name": name}).refusal()


def switched_off(name: str) -> dict[str, Any]:
    return KeyedError("cliErrOff", f"{name} is switched off in Settings.", {"name": name}).refusal()


def device_name(d: dict[str, Any]) -> str:
    return str(d.get("name") or d["host"])


def targets(state: dict[str, Any], needs_password: bool = True, fallback: Callable[[Any], list[dict[str, Any]]] = lambda client: []) -> list[dict[str, Any]]:
    """The saved devices that can be read. fallback(client) gives those to use when none is saved."""
    return [d for d in state["devices"] if d.get("host") and (d.get("password") or not needs_password)] or fallback(state["client"])


def sync_one(req: Any, name: str, apply: Callable[..., dict[str, Any]], *, not_configured: dict[str, Any], status: Callable[[dict[str, Any]], dict[str, Any]],
             extra: Callable[[dict[str, Any]], dict[str, Any]] = lambda res: {}, with_host: bool = True) -> dict[str, Any] | None:
    """Syncs one device or cloud account and answers. status(snapshot) gives the status fields of this client, extra(result)
    more answer fields. Returns the answer, or None when it was refused or failed."""
    state = client_state(req, name)
    client, last = state["client"], state["status"]
    if not client.is_configured:
        req.send(400, {"ok": False, **not_configured})
        return None
    try:
        import_unmatched = bool(req.body(allow_empty=True).get("importUnmatched"))
        now_iso, t0 = _now_iso(), time.monotonic()
        snap = client.fetch_snapshot()  # before the lock: a slow device must not hold up the scan and the editor
        with req.service("scan_lock"):
            topo = req.topology()
            res = apply(topo, snap, now_iso, import_unmatched=import_unmatched, **({"host": client.cfg.host} if with_host else {}))
            version = _bump_and_save(req, topo)
            synced(last, now_iso, status(snap))
    except Exception as exc:
        failed(last, exc)
        req.send(400, refusal(exc))
        return None
    out = {"ok": True, "durationMs": int((time.monotonic() - t0) * 1000), "version": version, "snapshot": snap,
           **_counts(res), **extra(res), "topology": topo}
    req.send(200, out)
    return out


def sync_list(req: Any, name: str, id_field: str, fetch: Callable[[Any, dict[str, Any]], dict[str, Any]], apply: Callable[..., dict[str, Any]], *,
              disabled: dict[str, Any], none_configured: dict[str, Any], on_synced: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
              needs_password: bool = True, fallback: Callable[[Any], list[dict[str, Any]]] = lambda client: []) -> None:
    """Syncs the saved devices (or the one named by id_field in the body) and answers. on_synced(last snapshot) gives the
    status fields of this client."""
    state = client_state(req, name)
    client, last = state["client"], state["status"]
    try:
        body = req.body(allow_empty=True)
        only = str(body.get(id_field) or "").strip()
        import_unmatched = bool(body.get("importUnmatched"))
        if not client.cfg.enabled:
            req.send(400, {"ok": False, **disabled})
            return
        picked = [d for d in targets(state, needs_password, fallback) if not only or d.get("id") == only]
        if not picked:
            req.send(400, {"ok": False, **none_configured})
            return
        now_iso, t0 = _now_iso(), time.monotonic()
        total = {"matched": 0, "imported": 0, "unmatched": 0}
        sample: list[dict[str, Any]] = []
        read = read_all(picked, lambda d: fetch(client, d))
        good = [(d, snap) for d, snap, exc in read if exc is None]
        errors = [problem(exc, device_name(d)) for d, _, exc in read if exc is not None]
        if not good:  # nothing answered: say so and leave the map as it is
            raise NoneAnswered(errors)
        with req.service("scan_lock"):
            topo = req.topology()
            for d, snap in good:
                res = apply(topo, snap, now_iso, host=d["host"], import_unmatched=import_unmatched)
                for k in total:
                    total[k] += int(res.get(k) or 0)
                sample.extend(res.get("unmatchedSample") or [])
            version = _bump_and_save(req, topo)
            synced(last, now_iso, on_synced(good[-1][1]) if on_synced else {"syncedCount": len(good)})
        req.send(200, {"ok": True, "synced": len(good), **total, "unmatchedSample": sample[:6], "errors": [error_line(e) for e in errors], "errorList": errors,
                       "durationMs": int((time.monotonic() - t0) * 1000), "version": version, "snapshot": good[-1][1], "topology": topo})
    except Exception as exc:
        failed(last, exc)
        req.send(400, refusal(exc))
