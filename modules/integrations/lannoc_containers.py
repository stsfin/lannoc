"""The containers card (/api/v24/containers): Docker, Kubernetes and TrueNAS apps, and which ports they open."""
from __future__ import annotations

import re
from typing import Any

from lannoc_docker import fetch_docker_containers
from lannoc_integration_settings import switched_on
from lannoc_kubernetes_pods import fetch_k8s_pods
from lannoc_truenas_apps import fetch_truenas_apps


def build_port_map(containers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The ports open to the network on every host, and who has them. Two names on one port cannot run at the same time."""
    ports: dict[tuple[str, int, str], list[str]] = {}
    for c in containers:
        host = str(c.get("host") or "local")
        host = host.rsplit(":", 1)[0] if re.fullmatch(r"[^:]+:\d+", host) else host
        for p in c.get("ports") or []:
            m = re.fullmatch(r"(\d+)->\d*/(\w+)", str(p))
            if m:
                names = ports.setdefault((host, int(m.group(1)), m.group(2)), [])
                if c.get("name") not in names:
                    names.append(c.get("name"))
    return [{"host": h, "port": p, "proto": proto, "names": names} for (h, p, proto), names in sorted(ports.items())]


def _route_containers(req: Any) -> None:
    saved = req.settings()
    cc = saved.get("containers") if isinstance(saved.get("containers"), dict) else {}
    docker_res = fetch_docker_containers(str(cc.get("dockerUrl") or "")) if cc.get("dockerEnabled", True) else {"ok": False, "source": "docker", "containers": [], "disabled": True}
    k8s_res = fetch_k8s_pods(
        api_url=str(cc.get("k8sUrl") or ""),
        token=str(cc.get("k8sToken") or ""),
        namespace=str(cc.get("k8sNamespace") or ""),
        verify_ssl=bool(cc.get("k8sVerifySsl")),
    ) if cc.get("k8sEnabled", True) else {"ok": False, "source": "kubernetes", "pods": [], "disabled": True}
    raw_int = req.service("raw_integrations") or {}
    tn_host = str(cc.get("truenasHost") or raw_int.get("truenasHost") or "").strip() if switched_on(raw_int, "truenas") else ""
    tn_key = str(raw_int.get("truenasApiKey") or "").strip()
    tn_res = fetch_truenas_apps(tn_host, tn_key) if (cc.get("truenasEnabled", True) and tn_host and tn_key) else {"ok": False, "source": "truenas", "apps": [], "disabled": not (tn_host and tn_key)}
    req.send(200, {
        "ok": True,
        "config": {
            "dockerEnabled": cc.get("dockerEnabled", True),
            "dockerUrl": str(cc.get("dockerUrl") or ""),
            "k8sEnabled": cc.get("k8sEnabled", True),
            "k8sUrl": str(cc.get("k8sUrl") or ""),
            "k8sNamespace": str(cc.get("k8sNamespace") or ""),
            "k8sVerifySsl": bool(cc.get("k8sVerifySsl")),
            "hasK8sToken": bool(cc.get("k8sToken")),
            "truenasEnabled": cc.get("truenasEnabled", True),
            "truenasConfigured": bool(tn_host and tn_key),
            "truenasHost": tn_host,
        },
        "docker": docker_res,
        "kubernetes": k8s_res,
        "truenas": tn_res,
        "portMap": build_port_map((docker_res.get("containers") or []) + (tn_res.get("apps") or [])),
    })


def _route_containers_config(req: Any) -> None:
    body = req.body(allow_empty=True)

    def _mut(saved: dict[str, Any]) -> None:
        cc = dict(saved.get("containers") or {}) if isinstance(saved.get("containers"), dict) else {}
        cc["dockerEnabled"] = bool(body.get("dockerEnabled", True))
        cc["dockerUrl"] = str(body.get("dockerUrl") or "").strip()
        cc["k8sEnabled"] = bool(body.get("k8sEnabled", True))
        url = str(body.get("k8sUrl") or "").strip()
        if url != str(cc.get("k8sUrl") or ""):
            cc.pop("k8sToken", None)  # a token belongs to one cluster: never send it to another address
        cc["k8sUrl"] = url
        if "k8sVerifySsl" in body:
            cc["k8sVerifySsl"] = body["k8sVerifySsl"] is True
        cc["k8sNamespace"] = str(body.get("k8sNamespace") or "").strip()
        cc["truenasEnabled"] = bool(body.get("truenasEnabled", True))
        if str(body.get("k8sToken") or "").strip():
            cc["k8sToken"] = str(body["k8sToken"]).strip()
        saved["containers"] = cc
    req.update_settings(_mut)
    req.send(200, {"ok": True})


# HTTP routes (modules/core/lannoc_router.py)
ROUTES = [
    ("GET",  "/api/v24/containers",         _route_containers,         None),
    ("POST", "/api/v24/containers/config",  _route_containers_config,  None),
]
