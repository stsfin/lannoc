"""The pods of a Kubernetes cluster."""
from __future__ import annotations

import json
import os
import ssl
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from z9_common import plain_reason as _why, url_host


def fetch_k8s_pods(api_url: str = "", token: str = "", namespace: str = "", verify_ssl: bool = False, timeout: float = 5.0) -> dict[str, Any]:
    """Query Kubernetes API (in-cluster ServiceAccount or explicit URL + Bearer token)."""
    base = (api_url or "").strip().rstrip("/")
    tok = (token or "").strip()
    ca_file = None
    if not base and os.environ.get("KUBERNETES_SERVICE_HOST"):
        kh = os.environ["KUBERNETES_SERVICE_HOST"]
        kp = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
        base = f"https://{url_host(kh)}:{kp}"
        sa_tok = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
        if not tok and sa_tok.is_file():
            tok = sa_tok.read_text(encoding="utf-8").strip()
        ca = sa_tok.with_name("ca.crt")  # the cluster gives every pod its own certificate authority
        ca_file = str(ca) if ca.is_file() else None
    if not base:
        return {"ok": False, "source": "kubernetes", "error": "Kubernetes API URL not configured", "pods": []}

    ns = (namespace or "").strip()
    path = f"/api/v1/namespaces/{urllib.parse.quote(ns)}/pods" if ns else "/api/v1/pods"
    url = f"{base}{path}"
    hdrs = {"Accept": "application/json"}
    if tok:
        hdrs["Authorization"] = f"Bearer {tok}"
    ctx = ssl.create_default_context(cafile=ca_file)
    if not verify_ssl and not ca_file:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx if url.startswith("https://") else None) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return {"ok": False, "source": "kubernetes", "error": _why(exc), "pods": []}

    pods: list[dict[str, Any]] = []
    for item in (data.get("items") or []):
        meta = item.get("metadata") or {}
        spec = item.get("spec") or {}
        st = item.get("status") or {}
        c_statuses = st.get("containerStatuses") or []
        restarts = sum(int(cs.get("restartCount") or 0) for cs in c_statuses)
        ready = sum(1 for cs in c_statuses if cs.get("ready"))
        phase = str(st.get("phase") or "Unknown")
        phase_l = phase.lower()
        pods.append({
            "name": str(meta.get("name") or ""),
            "namespace": str(meta.get("namespace") or "default"),
            "nodeName": str(spec.get("nodeName") or ""),
            "podIP": str(st.get("podIP") or ""),
            "hostIP": str(st.get("hostIP") or ""),
            "phase": phase,
            "running": phase_l == "running",
            "succeeded": phase_l == "succeeded",
            "ready": f"{ready}/{len(c_statuses)}" if c_statuses else phase,
            "restarts": restarts,
            "kind": "k8s",
        })
    succeeded_count = sum(1 for p in pods if p["succeeded"])
    active_total = len(pods) - succeeded_count
    return {
        "ok": True,
        "source": "kubernetes",
        "total": active_total,
        "succeeded": succeeded_count,
        "running": sum(1 for p in pods if p["running"]),
        "pods": pods,
    }
