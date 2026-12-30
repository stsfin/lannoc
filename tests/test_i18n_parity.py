"""The i18n parity validator (zero external dependencies, runs on Windows & Linux)."""
from __future__ import annotations

import _paths  # noqa: F401
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
_KEY_RE = re.compile(r'^\s*(?:"([A-Za-z0-9_.-]+)"|([A-Za-z_][A-Za-z0-9_]*))\s*:', re.MULTILINE)


def _extract_brace_at(text: str, open_idx: int) -> str:
    i = open_idx
    depth = 0
    in_str = ""
    esc = False
    start = i + 1
    while i < len(text):
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = ""
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[start:i]
        i += 1
    return ""


def _extract_section_keys(text: str, section: str) -> set[str]:
    keys: set[str] = set()
    for pat in (rf"\b{section}\s*:\s*\{{", rf"Object\.assign\([^,\n]*\.{section}(?:\)\s*\|\|\s*\{{\}})?\s*,\s*\{{"):
        for m in re.finditer(pat, text):
            for a, b in _KEY_RE.findall(_extract_brace_at(text, m.end() - 1)):
                keys.add(a or b)
    return keys

_TEXT_RE = re.compile(r'^\s*"?([A-Za-z0-9_.-]+)"?\s*:\s*"((?:[^"\\]|\\.)*)"', re.MULTILINE)
# Names, abbreviations and network terms that are the same word in most languages. A new entry here needs that reason.
_SAME_IN_MOST = {
    "zigbee mac", "{n} fps", "admin", "ansible", "ansible & ad-hoc", "ansible ad-hoc", "auto", "azure arc", "broadcast", "business mode (sql)", "business mode — sql backend", "checkmk rest api v1", "client id / entity id", "cpu", "cpu / ram",
    "cron", "dict: id, name, version, author, description", "dns", "dns ms", "docker", "english", "fwd", "google / nest", "google drive", "hp ilo (redfish)",
    "internet", "iot", "iot / zigbee", "ipam", "jitter", "json", "lan/zigbee/matter", "linux (debian/ubuntu/raspberry pi)", "lldp/cdp", "mac",
    "microsoft intune & omnissa workspace one uem", "microsoft sql server (mssql)", "msp", "noc", "pdf", "a4 pdf", "pdu-a (ups 1)", "pdu-b (ups 2)",
    "philips hue bridge", "ping", "ping 5x", "playbook", "pod", "powershell", "ram:", "ram", "rmm", "semaphore / awx", "snmp oid", "ssdp / upnp", "suomi", "swap", "temp.",
    "traceroute", "truenas", "trunk", "ttl", "url", "vmid", "vms", "vnets", "vpn / expressroute", "wake-on-lan", "wan (1.1.1.1 ms)", "wan 1.1.1.1 ms", "wan sla",
    "wildcard", "windows server / desktop / gpo", "z9 control center plugin sdk (/data/plugins/)", "{n} min", "3d iso",
}


def _texts(path: pathlib.Path) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for key, value in _TEXT_RE.findall(path.read_text(encoding="utf-8")):
        out.setdefault(key, set()).add(value)
    return out


def _left_in_english(en: dict[str, set[str]], others: list[dict[str, set[str]]]) -> list[str]:
    """Texts that half of the packs or more show exactly as the English one does, or all the same way (an older English text)."""
    left = []
    for key, values in en.items():
        for value in values.union(*(o.get(key, ()) for o in others)):
            plain = re.sub(r"^[^A-Za-z{]+", "", value) if not value.startswith("3D") else value
            if re.search(r"[A-Za-z]{3}", value) and plain.lower() not in _SAME_IN_MOST and sum(value in o.get(key, ()) for o in others) * 2 >= len(others):
                left.append(f"{key}: {value}")
    return left


def _ui_texts(text: str) -> dict[str, str]:
    """The `ui` texts of a pack; of a key that is there twice the last one counts, as in the browser."""
    out: dict[str, str] = {}
    for pat in (r"\bui\s*:\s*\{", r"Object\.assign\([^,\n]*\.ui(?:\)\s*\|\|\s*\{\})?\s*,\s*\{"):
        for m in re.finditer(pat, text):
            out.update(_TEXT_RE.findall(_extract_brace_at(text, m.end() - 1)))
    return out


def _is_wording(value: str) -> bool:
    return bool(re.search(r"[A-Za-z]{3,}[^A-Za-z]+[A-Za-z]{3,}", value)) and not re.match(r"(https?:|/|[A-Z0-9_.:/ -]+$)", value)


class I18nParityTests(unittest.TestCase):
    def test_no_pack_holds_a_copy_of_the_english_text(self) -> None:
        """The same check as tests/i18n_english_copies.js, which only runs on GitHub (it needs Node)."""
        allowed = json.loads((ROOT / "tests" / "i18n_english_copies_allowed.json").read_text(encoding="utf-8"))
        en = _ui_texts((ROOT / "lang" / "z9-i18n-en.js").read_text(encoding="utf-8"))
        self.assertGreater(len(en), 5000)
        copies = []
        for p in sorted((ROOT / "lang").glob("z9-i18n-*.js")):
            code = p.stem.removeprefix("z9-i18n-")
            if code != "en":
                ui = _ui_texts(p.read_text(encoding="utf-8"))
                copies += [f"{code}: {k}" for k, v in en.items() if _is_wording(v) and ui.get(k) == v and k not in allowed.get(code, [])]
        self.assertEqual(copies, [], "translate these, or list a name that stays English in tests/i18n_english_copies_allowed.json")

    def test_no_text_is_left_in_english(self) -> None:
        packs = {p.stem.removeprefix("z9-i18n-"): _texts(p) for p in (ROOT / "lang").glob("z9-i18n-*.js")}
        en = packs.pop("en")
        self.assertGreater(len(en), 5000)
        self.assertEqual(_left_in_english(en, list(packs.values())), [], "translate these in the language packs")
        found = _left_in_english({"a": {"Save the map"}, "b": {"DNS"}, "c": {"Open"}}, [{"a": {"Save the map"}, "b": {"DNS"}, "c": {w}} for w in ("Avaa", "Öppna", "Otevřít")])
        self.assertEqual(found, ["a: Save the map"])
        self.assertEqual(_left_in_english({"a": {"Save the map now"}}, [{"a": {"Save the map"}}, {"a": {"Save the map"}}]), ["a: Save the map"])

    def test_every_text_the_page_asks_for_is_in_the_packs(self) -> None:
        """A name that no pack has shows its English text in every language, and nothing says so."""
        text = (ROOT / "lang" / "z9-i18n-en.js").read_text(encoding="utf-8")
        known, asked = _extract_section_keys(text, "ui"), {}
        for p in [*(ROOT / "modules").glob("*/z9-*.js"), *ROOT.glob("*.html")]:
            for key in re.findall(r"""(?<![\w.$])t\(\s*["'](?:ui\.)?([A-Za-z]\w+)["']\s*[,)]|I18n\??\.t\??\.?\(\s*["']ui\.(\w+)["']|\{ key: "(\w+)", label: "[^"]*", (?:cat|tab|scroll):""", p.read_text(encoding="utf-8")):
                asked.setdefault("".join(key), p.name)
        self.assertGreater(len(asked), 4000)
        self.assertEqual({k: f for k, f in asked.items() if k not in known}, {}, "add these to the language packs, or use the name of a text that is there")

    def test_all_packs_have_zero_missing_ui_and_id_keys(self) -> None:
        packs = sorted((ROOT / "lang").glob("z9-i18n-*.js"))
        self.assertEqual(len(packs), 41, f"Expected 41 language packs, found {len(packs)}")
        en_txt = (ROOT / "lang" / "z9-i18n-en.js").read_text(encoding="utf-8")
        en_ui = _extract_section_keys(en_txt, "ui")
        en_ids = _extract_section_keys(en_txt, "ids")
        self.assertGreater(len(en_ui), 1500)
        for p in packs:
            if p.name == "z9-i18n-en.js":
                continue
            txt = p.read_text(encoding="utf-8")
            miss_ui = en_ui - _extract_section_keys(txt, "ui")
            miss_ids = en_ids - _extract_section_keys(txt, "ids")
            self.assertFalse(miss_ui, f"{p.name} missing ui keys: {sorted(miss_ui)[:10]}")
            self.assertFalse(miss_ids, f"{p.name} missing ids keys: {sorted(miss_ids)[:10]}")


if __name__ == "__main__":
    unittest.main()
