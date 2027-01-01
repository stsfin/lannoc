"""A synthetic Proxmox VE on 127.0.0.1 for tests: a cluster of three nodes, one of them offline, and a host on its own.

It answers over HTTP, while Z9 always asks Proxmox over HTTPS: through() carries each request to it, with its path and its headers."""
from __future__ import annotations

import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from unittest import mock
from urllib.parse import urlsplit

TOKEN = "z9@pve!syn"
SECRET = "syn-00000000-secret"
WEAK = "z9@pve!weak"  # sees the nodes, and nothing that needs the right Sys.Audit
GB = 1024 ** 3


def _node(name: str, online: bool = True, cpu: float = 0.21) -> dict[str, Any]:
    return {"type": "node", "id": f"node/{name}", "node": name, "status": "online" if online else "offline",
            **({"cpu": cpu, "maxcpu": 16, "mem": 24 * GB, "maxmem": 64 * GB, "uptime": 190800} if online else {})}


def _guest(vmid: int, name: str, node: str, kind: str = "qemu", status: str = "running", **more: Any) -> dict[str, Any]:
    return {"type": kind, "id": f"{kind}/{vmid}", "vmid": vmid, "name": name, "node": node, "status": status, "cpu": 0.05, "maxcpu": 4, "mem": 2 * GB,
            "maxmem": 8 * GB, "disk": 0, "maxdisk": 64 * GB, "uptime": 86400 if status == "running" else 0, "template": 0, **more}


RESOURCES = {
    "cluster": [_node("syn-pve1"), _node("syn-pve2", cpu=0.934), _node("syn-pve3", online=False),
                _guest(100, "syn-web", "syn-pve1"), _guest(101, "syn-dns", "syn-pve1", "lxc"), _guest(102, "syn-old", "syn-pve1", status="stopped"),
                _guest(900, "syn-template", "syn-pve1", status="stopped", template=1), _guest(103, "syn-db", "syn-pve2", lock="backup"),
                {"type": "storage", "id": "storage/syn-pve1/local", "storage": "local", "node": "syn-pve1", "status": "available"}],
    "single": [_node("pve"), *[_guest(200 + i, f"syn-vm-{i:02}", "pve") for i in range(14)]],
}
STATUS = {
    "cluster": [{"type": "cluster", "id": "cluster", "name": "syn-cluster", "nodes": 3, "quorate": 1, "version": 3},
                *[{"type": "node", "id": f"node/syn-pve{i}", "name": f"syn-pve{i}", "ip": f"192.0.2.3{i}", "online": int(i < 3), "local": int(i == 1)} for i in (1, 2, 3)]],
    "single": [{"type": "node", "id": "node/pve", "name": "pve", "ip": "192.0.2.40", "online": 1, "local": 1}],
}


def _node_answer(what: str, part: str) -> Any:
    if part == "status":
        return {"cpu": 0.21, "loadavg": ["0.52", "0.48", "0.40"], "uptime": 190800, "pveversion": "pve-manager/9.1.2/abcdef0123456789", "kversion": "Linux 6.14.8-2-pve",
                "cpuinfo": {"model": "Synthetic CPU 16-Core", "cpus": 16, "cores": 8, "sockets": 1, "flags": "fpu vme svm" if what == "cluster" else "fpu hypervisor"},
                "memory": {"used": 24 * GB, "total": 64 * GB, "free": 40 * GB}, "rootfs": {"used": 12 * GB, "total": 94 * GB, "avail": 82 * GB},
                "boot-info": {"mode": "efi", "secureboot": 0}, "current-kernel": {"release": "6.14.8-2-pve"}}
    if part == "storage":
        return [{"storage": "local", "type": "dir", "content": "iso,vztmpl", "active": 1, "enabled": 1, "shared": 0, "used": 12 * GB, "total": 94 * GB, "avail": 82 * GB},
                {"storage": "tank", "type": "zfspool", "content": "images", "active": 1, "enabled": 1, "shared": 0, "used": 900 * GB, "total": 1000 * GB, "avail": 100 * GB},
                {"storage": "syn-nfs", "type": "nfs", "content": "backup", "active": 0, "enabled": 1, "shared": 1, "used": 0, "total": 0, "avail": 0},
                {"storage": "unused", "type": "dir", "content": "iso", "active": 0, "enabled": 0}]
    if part == "disks/list":
        return [{"devpath": "/dev/nvme0n1", "model": "SynNVMe 1TB", "serial": "SYN-NV-1", "size": 1000204886016, "type": "nvme", "health": "PASSED", "wearout": 7, "used": "ZFS"},
                {"devpath": "/dev/sda", "model": "SynDisk 8TB", "vendor": "ATA     ", "serial": "SYN-SD-1", "size": 8001563222016, "type": "hdd", "health": "FAILED", "wearout": "N/A", "used": "LVM"},
                {"devpath": "/dev/sdb", "model": "SynDisk 8TB", "serial": "unknown", "size": 8001563222016, "type": "hdd", "health": "UNKNOWN", "wearout": "N/A"}]
    if part == "apt/update":
        return [{"Package": "pve-manager", "Title": "Proxmox Virtual Environment Management Tools", "OldVersion": "9.1.2", "Version": "9.1.4", "Origin": "Proxmox", "Priority": "optional"}]
    if part == "tasks":
        return [{"type": "vzdump", "id": "102", "node": "syn-pve1", "user": "root@pam", "status": "job errors", "starttime": 1798761600, "endtime": 1798761700, "upid": "UPID:x"}]
    return None


class SyntheticProxmox:
    """Use it in a with statement. The name of the host that is asked picks the cluster ("cluster.syn.invalid") or the single host."""

    def __enter__(self) -> "SyntheticProxmox":
        self.asked: list[str] = []
        self.down: set[str] = set()
        me = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                pass

            def do_GET(self) -> None:
                what = self.headers.get("X-Syn-Host", "").split(".")[0]
                path = urlsplit(self.path).path.removeprefix("/api2/json")
                me.asked.append(path)
                who, _, secret = self.headers.get("Authorization", "").removeprefix("PVEAPIToken=").rpartition("=")
                if who not in (TOKEN, WEAK) or secret != SECRET:
                    return self.answer(401, None)
                if path == "/cluster/resources":
                    return self.answer(200, RESOURCES[what])
                if who == WEAK:
                    return self.answer(403, None)
                if path == "/cluster/status":
                    return self.answer(200, STATUS[what])
                _, _, node, part = path.split("/", 3)
                known = any(r["type"] == "node" and r["node"] == node and r["status"] == "online" for r in RESOURCES[what])
                self.answer(200 if known else 595, _node_answer(what, part) if known else None)

            def answer(self, status: int, data: Any) -> None:
                body = json.dumps({"data": data}).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        import z9_proxmox
        self._real = z9_proxmox.open_url
        self._patch = mock.patch.object(z9_proxmox, "open_url", self.through)
        self._patch.start()
        return self

    def through(self, req: urllib.request.Request, timeout: float, **kw: Any) -> Any:
        url = urlsplit(req.full_url)
        if url.scheme != "https":
            raise AssertionError("the token must only go over HTTPS")
        if url.hostname in self.down:
            raise OSError("synthetic: no route to host")
        here = urllib.request.Request(f"http://127.0.0.1:{self.server.server_address[1]}{url.path}{'?' + url.query if url.query else ''}",
                                      headers={**dict(req.header_items()), "X-Syn-Host": url.hostname or ""}, method=req.get_method())
        return self._real(here, timeout, **kw)

    def __exit__(self, *exc: Any) -> None:
        self._patch.stop()
        self.server.shutdown()
        self.server.server_close()
