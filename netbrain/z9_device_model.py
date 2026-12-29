#!/usr/bin/env python3
"""
The small model of the NetBrain sidecar: tells the type of a device from its name, its maker, its open ports and a random MAC address.
One hidden layer; needs only Python 3.8+. Its weights are in z9-device-types.json.

    python3 z9_device_model.py train                          # makes z9-device-types.json again from the examples below
    python3 z9_device_model.py train --map topology.json      # the same, and learns the devices of your own map (Export -> Download JSON)
    python3 z9_device_model.py export                         # writes z9-device-types.onnx for ONNX Runtime
    python3 z9_device_model.py rknn --target rk3588           # writes z9-device-types.rknn for a Rockchip NPU (needs rknn-toolkit2)
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import struct
import zlib
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
WEIGHTS = HERE / "z9-device-types.json"
CLASSES = ("unknown", "router", "ap", "switch", "server", "ups", "pc", "smarthome", "iot", "media")
PORTS = (21, 22, 23, 53, 80, 139, 161, 443, 445, 515, 548, 554, 631, 1400, 1883, 2049, 3000, 3306, 3389, 5000, 5001, 5353, 5432, 5900, 6443,
         7000, 8006, 8008, 8009, 8080, 8096, 8123, 8291, 8443, 8554, 8728, 9000, 9090, 9100, 32400, 62078)
RANDOM_MAC, NO_PORTS, OTHER_PORT, FIRST_WORD = 60, 61, 62, 64
INPUTS, HIDDEN = 1024, 24

# What the examples are made of: (type, makers, names, ports often open). A maker of several kinds of devices stands in several lines,
# so its name alone gives no certain answer.
FAMILIES: tuple[tuple[str, str, str, tuple[int, ...]], ...] = (
    ("router", "MikroTik|Routerboard.com", "mikrotik|rb5009|hex s|ccr2004|router|gateway|gw", (22, 53, 80, 8291, 8728)),
    ("router", "Ubiquiti Inc|Ubiquiti Networks", "udm pro|dream machine|usg|edgerouter|cloud gateway", (22, 53, 80, 443, 8443)),
    ("router", "Netgate|Protectli|Deciso|Fortinet|SonicWall|Sophos|WatchGuard|Juniper Networks|Cisco Systems", "pfsense|opnsense|firewall|fw|fortigate|router|isr", (22, 53, 80, 443)),
    ("router", "AVM GmbH|ASUSTek|TP-Link|NETGEAR|Zyxel|Huawei|Technicolor|Sagemcom|Linksys", "fritz box|router|gateway|archer|nighthawk|speedport|livebox", (53, 80, 443)),
    ("ap", "Ubiquiti Inc|Ubiquiti Networks", "uap|u6 pro|u6 lite|u7|unifi ap|access point|nanohd|wifi", (22,)),
    ("ap", "Aruba Networks|Ruckus Wireless|Cisco Meraki|Cambium Networks|TP-Link|Zyxel|EnGenius|MikroTik|Extreme Networks", "ap|access point|eap245|wap|nwa|cap ax|mr46|r650|wifi|repeater|mesh", (22, 80, 443)),
    ("ap", "Amazon Eero|AVM GmbH|Netgear", "eero|orbi|fritz repeater|wlan|extender", (80, 443)),
    ("switch", "Ubiquiti Inc|Ubiquiti Networks", "usw|unifi switch|us 24|usw flex|edgeswitch", (22,)),
    ("switch", "Cisco Systems|Hewlett Packard Enterprise|Aruba Networks|Juniper Networks|Arista Networks|Extreme Networks|Brocade|Dell", "switch|sw|catalyst|c9300|procurve|2930f|ex2300|core sw|access sw", (22, 23, 80, 161, 443)),
    ("switch", "Zyxel|TP-Link|NETGEAR|D-Link|MikroTik|Allied Telesis", "switch|sw|gs1920|gs1900|sg2008|gs308|crs326|css610|jetstream", (22, 80, 161, 443)),
    ("server", "Super Micro Computer|Dell|Hewlett Packard Enterprise|Lenovo|Intel Corporate|ASRock|VMware|Proxmox Server Solutions|Red Hat", "server|srv|esxi|proxmox|pve|vm|docker|db|web|mail|dc|backup|k8s|node|host", (22, 80, 443, 445, 3306, 5432, 6443, 8006, 9090)),
    ("server", "Synology|QNAP Systems|iXsystems|Western Digital|Asustor|Buffalo", "nas|diskstation|truenas|storage|backup|files|mycloud", (22, 80, 139, 443, 445, 548, 2049, 5000, 5001, 32400)),
    ("server", "Raspberry Pi Trading|Raspberry Pi Foundation|FriendlyElec|Xunlong Software", "raspberrypi|pihole|homeassistant|octopi|rpi|orangepi|armbian|docker", (22, 53, 80, 1883, 8123, 9000)),
    ("server", "", "plex|jellyfin|grafana|gitlab|nextcloud|postgres|mysql|redis|nginx|idrac|ilo|bmc", (22, 80, 443, 3000, 3306, 5432, 8080, 8096, 32400)),
    ("ups", "American Power Conversion|APC by Schneider|Eaton|CyberPower|Riello|Vertiv|Schneider Electric", "ups|smart ups|apc|eaton 5p|back ups|pdu|power", (22, 23, 80, 161, 443)),
    ("pc", "Dell|Hewlett Packard|HP Inc|Lenovo|LCFC|Intel Corporate|ASUSTek|Micro-Star|Gigabyte|Microsoft|Acer|Liteon|AzureWave", "desktop|laptop|pc|win11|workstation|notebook|thinkpad|surface|nb|reception|office", (139, 445, 3389, 5900)),
    ("pc", "Apple", "macbook|imac|mac mini|iphone|ipad|mbp", (548, 5900, 7000, 62078)),
    ("pc", "Samsung Electronics|Xiaomi|OnePlus|Google|Motorola|Huawei|OPPO|Fairphone", "phone|galaxy s23|pixel|android|tablet|redmi|oneplus", ()),
    ("smarthome", "Espressif|Tuya Smart|Shelly|Allterco|Sonoff|ITEAD|Philips Lighting|Signify|IKEA of Sweden|Nanoleaf|tado|Aqara|Lumi|Yeelight|Bosch Smart Home", "shelly|tasmota|esp|sonoff|hue bridge|dirigera|tradfri|plug|bulb|light|lamp|thermostat|wled|zigbee|blinds", (80, 443, 1883)),
    ("smarthome", "Google|Nest Labs|Amazon Technologies|Ring|TP-Link", "nest|thermostat|doorbell|echo|tapo|kasa|plug", (80, 443)),
    ("iot", "Hikvision|Dahua|Axis Communications|Reolink|Amcrest|Hanwha|Vivotek|Ubiquiti Inc", "camera|cam|ipc|nvr|ds 2cd|g4 bullet|doorbell|cctv", (80, 443, 554, 8554)),
    ("iot", "Brother Industries|Canon|Seiko Epson|Kyocera|Xerox|Lexmark|Ricoh|HP Inc|Zebra Technologies|Konica Minolta", "printer|laserjet|officejet|mfc|hl|ecotank|workforce|ecosys|label printer|npi", (80, 443, 515, 631, 9100)),
    ("iot", "Prusa Research|Bambu Lab|Creality|Siemens|Wago|Beckhoff|Moxa|iRobot|Roborock|Dyson|SMA Solar|Fronius|Yealink|Snom|Polycom", "prusa|bambu|plc|roomba|vacuum|inverter|phone|voip|sensor|meter", (80, 443)),
    ("media", "Sonos|Roku|Sony|LG Electronics|Samsung Electronics|Bose|Denon|Yamaha|Nvidia|Philips TV|TCL|Hisense|Vizio|Bang Olufsen", "sonos|roku|tv|bravia|webos|soundbar|shield|receiver|speaker|living room tv", (1400, 7000, 8008, 8009, 8080)),
    ("media", "Apple|Google|Amazon Technologies", "apple tv|homepod|chromecast|fire tv|google home|nest hub", (7000, 8008, 8009)),
    ("media", "Nintendo|Sony Interactive Entertainment|Microsoft|Valve", "nintendo switch|playstation|ps5|xbox|steam deck", ()),
)
_IN_MAKERS = "Inc|Inc.|Co., Ltd|Corporation|Corp|GmbH|AB|BV|Technology|Technologies|Electronics|Digital|Communications|Systems|International|Group|Networks".split("|")
_SYLLABLES = "ba ko ti ra ne lo mi su da ve po gi za re ly on ar ex qu um".split()


def words(node: dict[str, Any]) -> list[str]:
    text = f"{node.get('label') or ''} {node.get('vendor') or ''}".lower()
    return [w for w in dict.fromkeys(re.findall(r"[a-z]+|[0-9]+", text)) if len(w) > 1]


def _word_slots(word: str) -> set[int]:
    parts = {f"w:{word}"} | ({f"p:{word[:5]}"} if len(word) > 5 else set())
    return {FIRST_WORD + zlib.crc32(p.encode()) % (INPUTS - FIRST_WORD) for p in parts}


def _ports(node: dict[str, Any]) -> list[int]:
    raw = node.get("ports") if isinstance(node.get("ports"), list) else []
    found = {str(p.get("port") if isinstance(p, dict) else p) for p in raw}
    return sorted(int(p) for p in found if re.fullmatch(r"[0-9]{1,5}", p))


def inputs(node: dict[str, Any], use: Any = lambda x: True) -> list[int]:
    """The inputs that are 1; all others are 0. use(word or port) says what to look at."""
    on: set[int] = set()
    for w in words(node):
        if use(w):
            on |= _word_slots(w)
    ports = [p for p in _ports(node) if use(p)]
    on |= {PORTS.index(p) if p in PORTS else OTHER_PORT for p in ports} or {NO_PORTS}
    info = node.get("macInfo") if isinstance(node.get("macInfo"), dict) else {}
    if node.get("isRand") or info.get("isRand"):
        on.add(RANDOM_MAC)
    return sorted(on)


class Model:
    def __init__(self, w1: list[list[float]], b1: list[float], w2: list[list[float]], b2: list[float], classes: tuple[str, ...] = CLASSES) -> None:
        self.w1, self.b1, self.w2, self.b2, self.classes = w1, b1, w2, b2, classes

    @classmethod
    def load(cls, path: Path = WEIGHTS) -> "Model":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(d["w1"], d["b1"], d["w2"], d["b2"], tuple(d["classes"]))

    def save(self, path: Path, about: str) -> None:
        def short(v: Any) -> Any:
            return [short(x) for x in v] if isinstance(v, list) else round(v, 4)
        d = {"about": about, "classes": list(self.classes), **{k: short(getattr(self, k)) for k in ("w1", "b1", "w2", "b2")}}
        Path(path).write_text(json.dumps(d, separators=(",", ":")).replace("],[", "],\n[") + "\n", encoding="utf-8")

    def _run(self, on: list[int]) -> tuple[list[float], list[float]]:
        rows = [self.w1[i] for i in on]
        hidden = [max(0.0, b + sum(col)) for b, col in zip(self.b1, zip(*rows))] if rows else [max(0.0, b) for b in self.b1]
        out = [b + sum(h * self.w2[j][k] for j, h in enumerate(hidden) if h) for k, b in enumerate(self.b2)]
        top = max(out)
        e = [math.exp(x - top) for x in out]
        s = sum(e)
        return hidden, [x / s for x in e]

    def probabilities(self, on: list[int]) -> list[float]:
        return self._run(on)[1]

    def learn(self, on: list[int], right: int, rate: float) -> None:
        hidden, p = self._run(on)
        # Right means 95 %, not 100 %: the model stays less sure of what it has not seen.
        err = [x - (0.95 * (k == right) + 0.05 / len(p)) for k, x in enumerate(p)]
        back = [sum(e * w for e, w in zip(err, self.w2[j])) if h else 0.0 for j, h in enumerate(hidden)]
        for j, h in enumerate(hidden):
            if h:
                self.w2[j] = [w - rate * h * e for w, e in zip(self.w2[j], err)]
        self.b2 = [b - rate * e for b, e in zip(self.b2, err)]
        for i in on:
            self.w1[i] = [w - rate * b for w, b in zip(self.w1[i], back)]
        self.b1 = [b - rate * g for b, g in zip(self.b1, back)]


def examples(rng: random.Random, count: int) -> list[tuple[dict[str, Any], str]]:
    out: list[tuple[dict[str, Any], str]] = []

    def made_up() -> str:
        return "".join(rng.choice(_SYLLABLES) for _ in range(rng.randint(2, 4)))

    for _ in range(count):
        if rng.random() < 0.14:  # says nothing: a made-up name, sometimes with a web page
            name = made_up()
            out.append(({"label": rng.choice(("", name, f"host {rng.randint(2, 254)}", "unknown")), "vendor": rng.choice(("", "", "Unknown", f"{name} {rng.choice(_IN_MAKERS)}")),
                         "ports": rng.choice(([], [80], [443], [80, 443]))}, "unknown"))
            continue
        cat, makers, names, often = rng.choice(FAMILIES)
        maker = rng.choice(makers.split("|")) if rng.random() < 0.75 else ""
        named = rng.random() < 0.7 or not maker
        label = rng.choice(names.split("|")) if named else rng.choice(("", f"host {rng.randint(2, 254)}"))
        if named and rng.random() < 0.4:
            label += f" {rng.choice(('01', '02', '3', 'office', 'kitchen', 'hall', 'lab', 'floor 2'))}"
        if named and rng.random() < 0.35:  # whose it is, or a model name
            label = rng.choice((f"{made_up()} {label}", f"{label} {made_up()}", f"{label} {rng.choice('abcdefgh')}{rng.randint(1, 9999)}"))
        if maker:
            maker += "".join(f" {w}" for w in rng.sample(_IN_MAKERS, rng.choice((0, 1, 1, 2))))
        ports = [p for p in often if rng.random() < 0.5] + ([rng.choice(PORTS)] if rng.random() < 0.05 else [])
        out.append(({"label": label, "vendor": maker, "ports": ports}, cat))
    for _ in range(count // 25):  # phones and laptops that hide their address
        out.append(({"label": rng.choice(("", "android", "iphone", "laptop", f"host {rng.randint(2, 254)}")), "ports": [], "isRand": True}, "pc"))
    return out


def map_examples(topology: dict[str, Any]) -> list[tuple[dict[str, Any], str]]:
    """The devices of a map whose type is known to be one of the model's."""
    nodes = [n for n in (topology.get("nodes") or []) if isinstance(n, dict)]
    return [(n, str(n["category"]).lower()) for n in nodes if str(n.get("category") or "").lower() in CLASSES[1:] and (words(n) or _ports(n))]


def train(own: list[tuple[dict[str, Any], str]] = (), count: int = 9000, rounds: int = 10, seed: int = 9) -> Model:
    rng = random.Random(seed)
    model = Model([[rng.gauss(0, 0.12) for _ in range(HIDDEN)] for _ in range(INPUTS)], [0.05] * HIDDEN,
                  [[rng.gauss(0, 0.25) for _ in CLASSES] for _ in range(HIDDEN)], [0.0] * len(CLASSES))
    # Your own devices count for up to a third of all, and each of them at most 40 times.
    data = [(inputs(n), CLASSES.index(c)) for n, c in examples(rng, count) + list(own) * min(40, count // 2 // max(1, len(own)))]
    for r in range(rounds):
        rng.shuffle(data)
        for on, right in data:
            model.learn(on, right, 0.05 * (1 - r / rounds) + 0.002)
    return model


def why(node: dict[str, Any], probabilities: Any, k: int) -> list[dict[str, Any]]:
    """What spoke for the answer: the ports and the word that point to it alone, or without which the model would be less sure.
    Z9 shows it in the user's language."""
    base = probabilities(inputs(node))[k]
    weight = {x: max(base - probabilities(inputs(node, lambda y: y != x))[k], probabilities(inputs(node, lambda y: y == x))[k] - 0.25)
              for x in [*_ports(node), *words(node)]}
    ports = ", ".join(str(p) for p in _ports(node) if weight[p] > 0.05)
    word = max(words(node), key=lambda w: weight[w], default="")
    out = [{"key": "nbWhyPorts", "text": f"Open ports: {ports}", "params": {"ports": ports}}] if ports else []
    if word and weight[word] > 0.05:
        out.append({"key": "nbWhyName", "text": f"Name or maker: {word}", "params": {"word": word}})
    if RANDOM_MAC in inputs(node) and not ports:
        out.append({"key": "nbWhyRandom", "text": "Random MAC address, as phones and laptops use", "params": {}})
    return out


# --- ONNX file, written by hand (protobuf), so that no package is needed ---

def _field(number: int, value: Any) -> bytes:
    def varint(n: int) -> bytes:
        out = b""
        while n > 127:
            out, n = out + bytes([n & 127 | 128]), n >> 7
        return out + bytes([n])
    if isinstance(value, int):
        return varint(number << 3) + varint(value)
    raw = value.encode() if isinstance(value, str) else value
    return varint(number << 3 | 2) + varint(len(raw)) + raw


def onnx_bytes(model: Model) -> bytes:
    def tensor(name: str, dims: tuple[int, ...], values: list[float]) -> bytes:
        return _field(5, b"".join(_field(1, d) for d in dims) + _field(2, 1) + _field(8, name) + _field(9, struct.pack(f"<{len(values)}f", *values)))

    def node(op: str, ins: tuple[str, ...], out: str) -> bytes:
        return _field(1, b"".join(_field(1, i) for i in ins) + _field(2, out) + _field(3, out) + _field(4, op))

    def value(number: int, name: str, size: int) -> bytes:
        shape = b"".join(_field(1, _field(1, d)) for d in (1, size))
        return _field(number, _field(1, name) + _field(2, _field(1, _field(1, 1) + _field(2, shape))))

    n, h, c = len(model.w1), len(model.b1), len(model.b2)
    graph = (node("Gemm", ("device", "w1", "b1"), "sum") + node("Relu", ("sum",), "hidden") + node("Gemm", ("hidden", "w2", "b2"), "score")
             + node("Softmax", ("score",), "types") + _field(2, "z9-device-types")
             + tensor("w1", (n, h), [x for r in model.w1 for x in r]) + tensor("b1", (h,), model.b1)
             + tensor("w2", (h, c), [x for r in model.w2 for x in r]) + tensor("b2", (c,), model.b2)
             + value(11, "device", n) + value(12, "types", c))
    return _field(1, 8) + _field(2, "z9") + _field(7, graph) + _field(8, _field(1, "") + _field(2, 13))


def main() -> None:
    ap = argparse.ArgumentParser(description="The device type model of the NetBrain sidecar")
    ap.add_argument("what", choices=("train", "export", "rknn"))
    ap.add_argument("--map", type=Path, help="topology.json of your own map, to learn from")
    ap.add_argument("--weights", type=Path, default=WEIGHTS, help="the weights to write (train) or to read")
    ap.add_argument("--target", default="rk3588", help="the Rockchip chip for rknn")
    args = ap.parse_args()
    onnx = args.weights.with_suffix(".onnx")
    if args.what == "train":
        own = map_examples(json.loads(args.map.read_text(encoding="utf-8"))) if args.map else []
        model = train(own)
        model.save(args.weights, "Weights of z9_device_model.py. Made by: python3 z9_device_model.py train" + (" --map" if args.map else ""))
        for what, test in (("new examples", examples(random.Random(77), 2000)), ("your own map", own)):
            if test:
                hits = sum(max(range(len(CLASSES)), key=model.probabilities(inputs(n)).__getitem__) == CLASSES.index(c) for n, c in test)
                print(f"{what}: {hits} of {len(test)} right")
        print(f"Wrote {args.weights}")
        return
    onnx.write_bytes(onnx_bytes(Model.load(args.weights)))
    print(f"Wrote {onnx}")
    if args.what == "rknn":
        from rknn.api import RKNN
        rknn = RKNN()
        rknn.config(target_platform=args.target)
        out = args.weights.with_suffix(".rknn")
        for step in (lambda: rknn.load_onnx(model=str(onnx)), lambda: rknn.build(do_quantization=False), lambda: rknn.export_rknn(str(out))):
            if step() != 0:
                raise SystemExit("rknn-toolkit2 could not convert the model")
        rknn.release()
        print(f"Wrote {out}")


if __name__ == "__main__":
    main()
