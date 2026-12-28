"""Synthetic tests for Kubernetes pod status classification (finished Succeeded jobs excluded from active count)."""
from __future__ import annotations

import _paths  # noqa: F401
import io
import json
import unittest
from unittest import mock

import z9_kubernetes_pods as k8s


class _FakeResponse:
    def __init__(self, payload: dict):
        self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class KubernetesPodsTests(unittest.TestCase):
    def test_succeeded_jobs_excluded_from_active_total(self) -> None:
        payload = {
            "items": [
                {
                    "metadata": {"name": "coredns-1", "namespace": "kube-system"},
                    "spec": {"nodeName": "k3s-node-1"},
                    "status": {
                        "phase": "Running",
                        "podIP": "192.0.2.10",
                        "hostIP": "192.0.2.1",
                        "containerStatuses": [{"ready": True, "restartCount": 0}],
                    },
                },
                {
                    "metadata": {"name": "helm-install-traefik-abc", "namespace": "kube-system"},
                    "spec": {"nodeName": "k3s-node-1"},
                    "status": {
                        "phase": "Succeeded",
                        "podIP": "192.0.2.11",
                        "hostIP": "192.0.2.1",
                        "containerStatuses": [{"ready": False, "restartCount": 0}],
                    },
                },
                {
                    "metadata": {"name": "helm-install-metrics-xyz", "namespace": "kube-system"},
                    "spec": {"nodeName": "k3s-node-1"},
                    "status": {
                        "phase": "Succeeded",
                        "podIP": "192.0.2.12",
                        "hostIP": "192.0.2.1",
                        "containerStatuses": [{"ready": False, "restartCount": 0}],
                    },
                },
            ]
        }
        with mock.patch("urllib.request.urlopen", return_value=_FakeResponse(payload)):
            res = k8s.fetch_k8s_pods(api_url="https://192.0.2.1:6443", token="syn-tok")
        self.assertTrue(res["ok"])
        self.assertEqual(res["running"], 1)
        self.assertEqual(res["total"], 1, "Succeeded pods must not inflate the active total")
        self.assertEqual(res["succeeded"], 2)
        by_name = {p["name"]: p for p in res["pods"]}
        self.assertTrue(by_name["coredns-1"]["running"])
        self.assertFalse(by_name["coredns-1"]["succeeded"])
        self.assertFalse(by_name["helm-install-traefik-abc"]["running"])
        self.assertTrue(by_name["helm-install-traefik-abc"]["succeeded"])

    def test_failed_and_pending_pods_remain_in_active_total(self) -> None:
        payload = {
            "items": [
                {
                    "metadata": {"name": "web-1", "namespace": "default"},
                    "spec": {"nodeName": "k3s-node-1"},
                    "status": {"phase": "Running", "containerStatuses": [{"ready": True, "restartCount": 0}]},
                },
                {
                    "metadata": {"name": "broken-1", "namespace": "default"},
                    "spec": {"nodeName": "k3s-node-1"},
                    "status": {"phase": "Failed", "containerStatuses": [{"ready": False, "restartCount": 3}]},
                },
                {
                    "metadata": {"name": "job-done", "namespace": "default"},
                    "spec": {"nodeName": "k3s-node-1"},
                    "status": {"phase": "Succeeded", "containerStatuses": [{"ready": False, "restartCount": 0}]},
                },
            ]
        }
        with mock.patch("urllib.request.urlopen", return_value=_FakeResponse(payload)):
            res = k8s.fetch_k8s_pods(api_url="https://192.0.2.1:6443", token="syn-tok")
        self.assertTrue(res["ok"])
        self.assertEqual((res["running"], res["total"], res["succeeded"]), (1, 2, 1))


if __name__ == "__main__":
    unittest.main()
