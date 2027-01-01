"""The two switches of the Microsoft Store app (/api/store-app): start with Windows, and let other computers connect.

The Store app listens on 127.0.0.1 and keeps that listener. The second switch opens another one for the network beside it, so nothing
has to be started again. The firewall lets in what packaging/windows/msix/AppxManifest.xml names: these ports, in private and company networks.
"""
from __future__ import annotations

import os
import socket
import threading
from pathlib import Path
from typing import Any

import z9_windows_network
from z9_common import KeyedError, read_json, url_host, write_json
from z9_http_server import OwnPortHTTPServer
from z9_listen import ANYONE
from z9_windows_startup import startup

HERE = "127.0.0.1"
_FILE = "store-app.json"
_LOCK = threading.Lock()
_runtime: dict[str, Any] = {}  # port, handler, tls: how the server of this process is made
_state: dict[str, Any] = {"server": None}


def is_store_app() -> bool:
    return bool(os.environ.get("Z9_STORE_APP"))  # set by packaging/windows/z9_win.py


def start(data_dir: Path, port: int, handler: type, tls: Any) -> None:
    """When the server starts: opens Z9 to the network again if that was chosen."""
    if not is_store_app():
        return
    _runtime.update(port=port, handler=handler, tls=tls)
    if read_json(Path(data_dir) / _FILE, {}, dict).get("network") is True:
        try:
            _set_network(True)
        except KeyedError as exc:  # it still answers on its own computer
            print(f"[store] {exc}", flush=True)


def _set_network(on: bool) -> None:
    with _LOCK:
        if on == (_state["server"] is not None):
            return
        port, tls = _runtime["port"], _runtime["tls"]
        if on:
            try:
                server = OwnPortHTTPServer((ANYONE, port), _runtime["handler"])
            except OSError as exc:
                raise KeyedError("storePortTaken", f"Z9 could not open port {port} for other computers: {exc}", {"port": port, "reason": str(exc)}) from exc
            server.daemon_threads = True
            threading.Thread(target=server.serve_forever, name="z9-store-network", daemon=True).start()
            _state["server"] = server
        else:
            server, _state["server"] = _state["server"], None
            server.shutdown()
            server.server_close()
            server.drop_visitors()
        os.environ["Z9_ONLY_HERE"] = "" if on else "1"  # read by business_mode.py
        os.environ["Z9_STORE_NETWORK"] = "1" if on else ""
        z9_windows_network.ask_again()
        tls.listen_on(ANYONE if on else HERE)


def _addresses(port: int) -> list[str]:
    hosts = [socket.gethostname()]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("192.0.2.1", 9))  # a documentation address: nothing is sent, Windows only says which address it would use
            hosts.append(sock.getsockname()[0])
        except OSError:  # no network
            pass
    return [f"http://{url_host(host)}:{port}/" for host in hosts]


def _answer(state: str) -> dict[str, Any]:
    on = _state["server"] is not None
    return {"ok": True, "storeApp": True, "startup": state, "network": on, "addresses": _addresses(_runtime["port"]) if on else []}


def _route_get(req: Any) -> None:
    req.send(200, _answer(startup()) if is_store_app() else {"ok": True, "storeApp": False})


def _route_save(req: Any) -> None:
    body = req.body()
    if not is_store_app():
        raise ValueError("Only the Microsoft Store version has these settings")
    wants = {k: body[k] for k in ("startup", "network") if k in body}
    if not wants or not all(isinstance(v, bool) for v in wants.values()):
        raise ValueError("startup and network must be true or false")
    state = startup(wants.get("startup"))
    if "network" in wants:
        if wants["network"]:
            _set_network(True)
        write_json(Path(req.data_dir) / _FILE, {"network": wants["network"]})
    res = _answer(state)
    if wants.get("network") is False:
        # Answered first: whoever turns it off from another computer is cut off by it.
        res.update(network=False, addresses=[])
        threading.Timer(0.5, _set_network, (False,)).start()
    req.send(200, res)


def _route_move_export(req: Any) -> None:
    """Export one encrypted move file (.z9bak) with map, accounts, settings, endpoints and keys for a new server's first start."""
    from z9_backup_offsite import build_snapshot_archive
    from z9_common import append_audit
    from z9_msp_fleet_data import customer_scope
    from z9_rmm_endpoint_tools import confirmed_actor
    if customer_scope(req) is not None or not req.is_admin():
        req.send(403, {"ok": False, "error_key": "standbyErrAdmin", "error": "The copy holds everything: only an administrator who sees every customer can take or load it."})
        return
    body = req.body()
    passphrase = str(body.get("passphrase") or "").strip()
    if len(passphrase) < 8:
        raise KeyedError("storeMoveErrPass", "Choose a passphrase of at least 8 characters to protect the move file.", {"n": 8})
    actor = confirmed_actor(req, body)
    if not actor:
        return
    fname, blob = build_snapshot_archive(req.data_dir, req.topology(), passphrase=passphrase)
    stem = fname.removeprefix("z9-backup-").removeprefix("lannoc-backup-").removesuffix(".z9-backup.enc").removesuffix(".enc")
    move_name = f"z9-move-to-server-{stem}.z9bak"
    append_audit(req.data_dir, "server_move_exported", actor=actor, detail=f"{move_name} ({len(blob)} bytes)")
    req.send_bytes(200, "application/octet-stream", blob, {"Content-Disposition": f'attachment; filename="{move_name}"'})


ROUTES = [
    ("GET",  "/api/store-app",             _route_get,         None),
    ("POST", "/api/store-app",             _route_save,        None),
    ("POST", "/api/store-app/move-export", _route_move_export, None),
]
