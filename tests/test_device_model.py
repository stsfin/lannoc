"""The small trained model of the NetBrain sidecar: types of synthetic devices, learning from a map, and the ONNX file. With ONNX
Runtime installed (the CI has it) the exported file must also answer like the plain Python."""
import _paths  # noqa: F401
import importlib.util
import json
import random
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import z9_netbrain

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "netbrain"))
import netbrain_sidecar as sidecar  # noqa: E402
import z9_device_model as zm  # noqa: E402

# Written apart from the examples the model learned, and never used to improve it: (name, maker, ports, type; None: nobody can know)
DEVICES = [
    ("Matti-Galaxy-S22", "Samsung Electronics Co.,Ltd", [], "pc"),
    ("LAPTOP-Q8N2", "AzureWave Technology Inc.", [], "pc"),
    ("BRW-MFC-L2750", "Brother Industries, LTD.", [80, 515, 631, 9100], "iot"),
    ("vcenter", "VMware, Inc.", [80, 443], "server"),
    ("tasmota-4F2", "Espressif Inc.", [80], "smarthome"),
    ("BRAVIA-4K", "Sony Corporation", [8008, 8009], "media"),
    ("sw-rack-b", "Juniper Networks", [22, 161], "switch"),
    ("GS1920-24HPv2", "Zyxel Communications Corporation", [22, 80, 443], "switch"),
    ("wifi-kitchen", "TP-Link Corporation Limited", [22, 80], "ap"),
    ("opnsense", "Deciso B.V.", [53, 443], "router"),
    ("frontdoor-camera", "Zhejiang Dahua Technology Co., Ltd.", [80, 554], "iot"),
    ("backup-nas", "QNAP Systems, Inc.", [22, 445, 8080], "server"),
    ("Living-Room", "Roku, Inc", [], "media"),
    ("pihole", "Raspberry Pi Trading Ltd", [22, 53, 80], "server"),
    ("Eaton-5PX", "Eaton Corporation", [80, 161], "ups"),
    ("tado-bridge", "tado GmbH", [], "smarthome"),
    ("Nintendo-Switch", "Nintendo Co.,Ltd", [], "media"),
    ("MacBook-Air-Liisa", "Apple, Inc.", [], "pc"),
    ("k8s-worker-3", "", [22, 6443], "server"),
    ("Bambu-X1C", "Bambu Lab", [], "iot"),
    ("IKEA-gateway", "IKEA of Sweden AB", [443], "smarthome"),
    ("Echo-Dot", "Amazon Technologies Inc.", [], "smarthome"),
    ("HAP-ax3", "Routerboard.com", [22, 53, 80, 8291], "router"),
    ("Aruba-2930F", "Hewlett Packard Enterprise", [22, 443], "switch"),
    ("", "Intel Corporate", [], None),
    ("", "Google, Inc.", [], None),
    ("zorvik", "Lumex Technology", [80], None),
    ("dev-17", "", [], None),
]


def told(node):
    p = zm.Model.load().probabilities(zm.inputs(node))
    k = max(range(len(p)), key=p.__getitem__)
    return (zm.CLASSES[k] if k and p[k] >= 0.6 else None), k


class DeviceModelTests(unittest.TestCase):
    def test_devices_it_has_not_seen(self):
        answers = [(d, told({"label": d[0], "vendor": d[1], "ports": d[2]})[0]) for d in DEVICES]
        self.assertGreaterEqual(sum(a == d[3] for d, a in answers), 22, answers)
        self.assertLessEqual(sum(a not in (None, d[3]) for d, a in answers), 2, answers)

    def test_types_are_types_of_the_map(self):
        self.assertLessEqual(set(zm.CLASSES), set(z9_netbrain.CATEGORIES))
        self.assertLessEqual({f[0] for f in zm.FAMILIES}, set(zm.CLASSES))

    def test_it_learns_the_devices_of_a_map(self):
        node = {"label": "Zorbit panel", "vendor": "Quaxil", "category": "switch"}
        own = zm.map_examples({"nodes": [node, {"label": "x1", "category": "unknown"}, {"label": "rack", "category": "patch_panel"}, {"category": "pc"}, 7]})
        self.assertEqual(own, [(node, "switch")])
        model = zm.train(own, count=600, rounds=4)
        p = model.probabilities(zm.inputs({"label": "Zorbit lobby", "vendor": "Quaxil"}))
        self.assertEqual(zm.CLASSES[p.index(max(p))], "switch")
        with tempfile.TemporaryDirectory() as tmp:
            model.save(Path(tmp, "m.json"), "test")
            again = zm.Model.load(Path(tmp, "m.json")).probabilities(zm.inputs(node))
        for a, b in zip(again, model.probabilities(zm.inputs(node))):
            self.assertAlmostEqual(a, b, places=2)

    def test_the_sidecar_answers_z9(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), sidecar.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{srv.server_address[1]}"
            res = z9_netbrain.run_netbrain_analysis({"v52NetBrain": {"sidecarUrl": url}}, {"nodes": [
                {"id": "cam", "label": "yard", "macInfo": {"company": "Hikvision"}, "ports": [{"port": 554}]}, {"id": "mine", "label": "camera", "category": "pc"},
                {"id": "odd", "label": "zorvik"}]})
            with urllib.request.urlopen(f"{url}/health", timeout=5) as r:
                self.assertEqual(json.load(r)["engine"], "z9-device-types (Python)")
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual([(s["nodeId"], s["suggestedCategory"]) for s in res["suggestions"]], [("cam", "iot")])
        self.assertEqual([r["key"] for r in res["suggestions"][0]["reasons"]], ["nbWhyPorts", "nbWhyName"])
        self.assertEqual(res["engine"], "z9-device-types (Python)")

    @unittest.skipUnless(importlib.util.find_spec("onnxruntime") and importlib.util.find_spec("numpy"), "needs onnxruntime")
    def test_the_onnx_file_answers_the_same(self):
        model = zm.Model.load()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "m.onnx")
            path.write_bytes(zm.onnx_bytes(model))
            name, ask = sidecar.load_engine(path)
            for node, _ in zm.examples(random.Random(5), 60):
                for a, b in zip(ask(zm.inputs(node)), model.probabilities(zm.inputs(node))):
                    self.assertAlmostEqual(a, b, places=4)
            del ask
        self.assertIn("ONNX Runtime", name)


if __name__ == "__main__":
    unittest.main()
