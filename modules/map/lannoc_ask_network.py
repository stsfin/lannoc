"""Ask My Network: multilingual keyword search over the map and the RMM endpoints."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_common import node_ips, node_macs
from lannoc_rmm_endpoint_tools import _agent_os_kind, _load_agents, last_check_in, scoped_agent_ids

# Words that say nothing about what to look for (English + major European UI languages).
_FILLER = frozenset((
    # English
    "a all and any are critical find for has have in is list me my of on or pending show that the which with without waiting "
    # Finnish / Estonian
    "näytä kaikki ja tai on ovat joilla ilman odottavat kriittinen listaa etsi minulle jotka missä näita kõik kes ilma "
    # Swedish / Norwegian / Danish
    "visa alla och eller är har som med utan väntande lista hitta vis alle og er som har med uten "
    # German / Dutch
    "zeige alle und oder ist sind mit ohne ausstehend finde liste mir die der das toon en of zijn met zonder "
    # French / Spanish / Italian / Portuguese
    "affiche afficher tous toutes et ou est sont avec sans en attente trouve liste les des "
    "muestra mostrar todos todas y o es son con sin pendientes busca lista los las "
    "mostra tutti tutte e o è sono con senza in attesa cerca lista gli "
    "mostrar todos todas e ou é são com sem pendentes buscar lista os as "
    # Polish / Czech / Slovak / Hungarian / Serbian / Ukrainian
    "pokaż wszystkie oraz lub jest są z bez oczekujące znajdź lista "
    "zobrazit všechny nebo jsou bez čekající najdi seznam "
    "mutasd összes és vagy van vannak nélkül várakozó "
    "prikaži sve ili su bez покажи всі або є без"
).split())

# Canonical English token <- localized variants (lowercase)
_SYNONYMS: dict[str, tuple[str, ...]] = {
    "offline": (
        "offline", "poissa", "katki", "yhteydetön", "nedkopplad", "frånkopplad", "ausgefallen", "getrennt",
        "hors-ligne", "déconnecté", "desconectado", "spento", "disconnesso", "wyłączony", "niedostępny",
        "frakoblet", "odpojeno", "odpojený", "ühenduseta", "офлайн", "оффлайн", "недоступний", "オフライン", "오프라인",
    ),
    "online": (
        "online", "verkossa", "käynnissä", "ansluten", "uppkopplad", "verbunden", "erreichbar",
        "connecté", "conectado", "acceso", "connesso", "dostępny", "tilkoblet", "připojeno", "online",
        "онлайн", "доступний", "オンライン", "온라인",
    ),
    "patch": (
        "patch", "patches", "update", "updates", "päivitys", "päivitykset", "päivityksiä", "päivitystä",
        "uppdatering", "uppdateringar", "aktualisierung", "aktualisierungen", "mise", "mises",
        "actualización", "actualizaciones", "aggiornamento", "aggiornamenti", "aktualizacja", "aktualizacje",
        "oppdatering", "oppdateringer", "opdatering", "opdateringer", "aktualizace", "frissítés", "frissítések",
        "uuendus", "uuendused", "оновлення", "актуализация", "アップデート", "업데이트",
    ),
    "device": (
        "device", "devices", "laite", "laitteet", "laitteita", "enhet", "enheter", "gerät", "geräte",
        "apparaat", "apparaten", "appareil", "appareils", "dispositivo", "dispositivos", "dispositivi",
        "urządzenie", "urządzenia", "zařízení", "eszköz", "eszközök", "seade", "seadmed", "uređaj", "uređaji",
        "пристрій", "пристрої", "устройство", "устройства", "デバイス", "장치",
    ),
    "agent": (
        "agent", "agents", "endpoint", "endpoints", "päätelaite", "päätelaitteet", "työasema", "työasemat",
        "endgerät", "endgeräte", "poste", "postes", "końcówka", "koncový", "végpont", "агент", "агенти",
    ),
    "router": (
        "router", "routers", "reititin", "reitittimet", "ruter", "rutere", "routeur", "routeurs",
        "enrutador", "enrutadores", "ruuter", "маршрутизатор", "рутер", "ルーター", "라우터",
    ),
    "switch": (
        "switch", "switches", "kytkin", "kytkimet", "switche", "commutateur", "commutateurs",
        "conmutador", "conmutadores", "przełącznik", "přepínač", "kommutaator", "комутатор", "スイッチ", "스위치",
    ),
    "server": (
        "server", "servers", "palvelin", "palvelimet", "serveur", "serveurs", "servidor", "servidores",
        "serwer", "serwery", "szerver", "szerverek", "сервер", "сервери", "サーバー", "서버",
    ),
    "printer": (
        "printer", "printers", "tulostin", "tulostimet", "skrivare", "drucker", "imprimante", "imprimantes",
        "impresora", "impresoras", "stampante", "stampanti", "drukarka", "tiskárna", "nyomtató", "принтер", "プリンター", "프린터",
    ),
    "camera": (
        "camera", "cameras", "kamera", "kamerat", "kameror", "caméra", "caméras", "cámara", "cámaras",
        "telecamera", "камера", "カメラ", "카메라",
    ),
    "firewall": (
        "firewall", "firewalls", "palomuuri", "palomuurit", "brandvägg", "brannmur", "pare-feu",
        "cortafuegos", "zapora", "tűzfal", "tulemüür", "брандмауер", "ファイアウォール", "방화벽",
    ),
    "bitlocker": ("bitlocker", "encryption", "salaus", "kryptering", "verschlüsselung", "chiffrement", "cifrado", "szyfrowanie", "šifrování", "titkosítás", "шифрування"),
    "av": ("av", "antivirus", "virustorjunta", "virusskydd", "virenschutz", "antivírus", "антивірус"),
    "off": ("off", "pois", "avstängd", "aus", "uit", "désactivé", "desactivado", "disattivato", "wyłączone", "vypnuto", "ki", "väljas", "вимк", "изкл"),
    "on": ("on", "päällä", "på", "ein", "an", "aan", "activé", "activado", "attivo", "włączony", "zapnuto", "be", "sees", "увімк", "вкл"),
}

_WORD_TO_CANON: dict[str, str] = {
    alias: canon
    for canon, aliases in _SYNONYMS.items()
    for alias in aliases
}

_PHRASE_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("ei yhteyttä", "offline"),
    ("hors ligne", "offline"),
    ("sin conexión", "offline"),
    ("en ligne", "online"),
    ("pois päältä", "off"),
    ("ei päällä", "off"),
)


def _normalize_query(ql: str) -> str:
    for phrase, canon in _PHRASE_REPLACEMENTS:
        ql = ql.replace(phrase, f" {canon} ")
    return ql


def _canonical(word: str) -> str:
    return _WORD_TO_CANON.get(word, word)


_CONDITIONS = {
    "bitlocker_active": r"\b(?:bitlocker)\s+(off|on)\b",
    "av_active": r"\b(?:av)\s+(off|on)\b",
}


def _has(word: str, text: str) -> bool:
    """The word, or its singular: switches, routers."""
    return word in text or (len(word) > 4 and word.endswith("es") and word[:-2] in text) or (len(word) > 3 and word.endswith("s") and word[:-1] in text)


def ask_my_network(data_dir: Path, topology: dict[str, Any], query: str, agent_ids: set[str] | None = None) -> dict[str, Any]:
    """Devices and endpoints for which every word of the query is true (understands localized keywords)."""
    q = str(query or "").strip()[:300]
    ql = _normalize_query(q.lower())
    # Canonicalize individual words so localized condition/patch phrases match uniformly
    tokens = [_canonical(x.strip("?!,;\"'")) for x in ql.split()]
    canon_str = " ".join(t for t in tokens if t)
    wanted: dict[str, bool] = {}
    for field, pattern in _CONDITIONS.items():
        if m := re.search(pattern, canon_str):
            wanted[field] = m[1] == "on"
            canon_str = canon_str.replace(m[0], " ")
    more_than = None
    if m := re.search(r">\s*(\d+)\s*(?:critical\s+)?patch\w*", canon_str):
        more_than = int(m[1])
        canon_str = canon_str.replace(m[0], " ")
    words = [w for w in canon_str.split() if w and w not in _FILLER]
    if any(w == "patch" for w in words) and more_than is None:
        more_than = 0
    only_agents = bool(wanted) or more_than is not None or any(w == "agent" for w in words)
    only_nodes = any(w == "device" for w in words)
    state = False if "offline" in words else True if "online" in words else None
    rest = [w for w in words if w not in ("agent", "device", "patch", "offline", "online")]
    asked = bool(words or wanted or more_than is not None)

    matched_agents = []
    for aid, a in (_load_agents(data_dir).get("agents") or {}).items() if asked and not only_nodes else ():
        if not isinstance(a, dict) or a.get("revoked") or (agent_ids is not None and aid not in agent_ids):
            continue
        now, role = last_check_in(a), str(a.get("device_role") or "").lower()
        text = " ".join(str(a.get(k) or "") for k in ("agent_id", "hostname", "ip", "os", "device_role", "manufacturer", "model")).lower() + " " + _agent_os_kind(a)
        if (all(_has(w, text) for w in rest) and (state is None or now["online"] is state) and all(now[k] is v for k, v in wanted.items())
                and (more_than is None or now["pending_updates"] > more_than)):
            matched_agents.append({"agent_id": aid, "hostname": a.get("hostname"), "os": a.get("os"), "role": role, "online": now["online"],
                                   "pending_updates": now["pending_updates"], "bitlocker_active": now["bitlocker_active"]})

    matched_nodes = []
    for n in ((topology.get("nodes") or []) if isinstance(topology, dict) else []) if asked and not only_agents else ():
        if not isinstance(n, dict):
            continue
        cat = str(n.get("category") or n.get("type") or "").lower()
        status = str(n.get("status") or "").lower()
        online = n["online"] if isinstance(n.get("online"), bool) else {"online": True, "offline": False}.get(status)  # None: never checked
        text = " ".join([*(str(n.get(k) or "") for k in ("id", "label", "hostname", "vendor", "category", "type")), *node_ips(n), *node_macs(n)]).lower()
        if all(_has(w, text) for w in rest) and (state is None or online is state):
            matched_nodes.append({"id": n.get("id"), "label": n.get("label") or n.get("id"), "category": cat, "online": online})

    return {
        "ok": True,
        "query": q,
        "parser_mode": "heuristic_multilingual",
        "language_notice": "Multilingual keyword search; Local AI is not used here.",
        "matched_nodes": matched_nodes[:50],
        "matched_agents": matched_agents[:50],
        "total_matches": len(matched_nodes) + len(matched_agents),
    }


def _route_ask(req: Any) -> None:
    req.send(200, ask_my_network(req.data_dir, req.topology(), req.query("q"), agent_ids=scoped_agent_ids(req)))


ROUTES = [
    ("GET", "/api/v60/ask", _route_ask, "map"),
]
