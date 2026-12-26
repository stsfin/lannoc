"""Ask My Network: a keyword search over the map and the RMM endpoints, in the languages of the pages."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from lannoc_common import node_ips, node_macs
from lannoc_rmm_endpoint_tools import _agent_os_kind, _load_agents, last_check_in, scoped_agent_ids

# Words that say nothing about what to look for.
_FILLER = frozenset((
    "a all and any are av critical find for has have in is list me my of on or pending show that the which with without waiting "
    "näytä kaikki ja tai ovat joilla ilman odottavat odottavaa kriittinen kriittistä listaa etsi minulle jotka missä näita kõik kes ilma "
    "visa alla och eller är har som med utan väntande lista hitta vis alle og er uten uden "
    "zeige und oder ist sind mit ohne ausstehende finde liste mir die der das toon en zijn met zonder "
    "affiche afficher tous toutes et ou est sont avec sans attente trouve les des "
    "muestra mostrar todos todas y o es son con sin pendientes busca los las mostra tutti tutte e è sono senza cerca gli i é são com sem os as "
    "pokaż wszystkie oraz lub jest są z bez oczekujące znajdź zobraz zobrazit všechny všetky nebo alebo jsou sú čekající najdi seznam "
    "mutasd összes és vagy van vannak nélkül várakozó prikaži sve vse ili ali su so покажи покажіть всі всички або или є са без "
    "δείξε όλα όλες όλοι τα τις και ή sýna öll allar allir og eða rodyti rodyk visi visus visas ir arba rādīt visi un vai "
    "taispeáin gach na agus nó uri kollha u jew shfaq të gjitha dhe ose दिखाओ सभी और या แสดง ทั้งหมด ที่ และ 모든 보여줘 の を は が な すべて 表示"
).split())

# What a word means, in the languages of the pages. In a phrase, _ stands for the space.
_WORDS: dict[str, tuple[str, ...]] = {kind: tuple(w.replace("_", " ") for w in words.split()) for kind, words in {
    "offline": "offline poissa poissa_verkosta ei_verkossa ei_yhteyttä yhteydetön ühenduseta nedkopplad nedkopplade frånkopplad frånkopplade "
               "ausgefallen ausgefallene getrennt getrennte nicht_erreichbar nicht_verbunden hors-ligne hors_ligne déconnecté déconnectés sin_conexión "
               "desconectado desconectados desconectada sem_ligação sem_conexão non_in_linea disconnesso disconnessi spento spenti niedostępny "
               "niedostępne wyłączony wyłączone frakoblet frakoblede frakoblede_enheder odpojeno odpojený odpojené nem_elérhető van_mreže nedostupan "
               "nedostupni brez_povezave jashtë_linje офлайн оффлайн извън_линия поза_мережею недоступний недоступні εκτός_σύνδεσης as_líne "
               "án_tengingar ótengt neprisijungę neprisijungęs bezsaistē maqtugħ maqtugħin ऑफ़लाइन ऑफलाइन ออฟไลน์ オフライン 오프라인",
    "online": "online verkossa käynnissä ühendatud ansluten anslutna uppkopplad uppkopplade verbunden verbundene erreichbar en_ligne connecté connectés "
              "conectado conectados en_línea ligado ligados in_linea connesso connessi acceso accesi dostępny dostępne tilkoblet tilsluttet připojeno "
              "připojený připojené pripojené elérhető na_mreži dostupan dostupni povezane në_linje онлайн на_линия доступний доступні σε_σύνδεση "
              "συνδεδεμένα ar_líne tengt prisijungę tiešsaistē konness konnessi ऑनलाइन ออนไลน์ オンライン 온라인",
    "patch": "patch patches update updates päivitys päivitykset päivityksiä päivitystä uppdatering uppdateringar aktualisierung aktualisierungen "
             "bijwerking bijwerkingen mise_à_jour mises_à_jour actualización actualizaciones atualização atualizações aggiornamento aggiornamenti "
             "aktualizacja aktualizacje aktualizacji oppdatering oppdateringer opdatering opdateringer aktualizace aktualizací aktualizácia aktualizácie "
             "aktualizácií frissítés frissítések uuendus uuendused uuendust posodobitev posodobitve posodobitev ažuriranje ažuriranja përditësim "
             "përditësime оновлення оновлень актуализация актуализации ενημέρωση ενημερώσεις nuashonrú nuashonruithe uppfærsla uppfærslur naujinimas "
             "naujinimai naujinimų atjauninājums atjauninājumi aġġornament aġġornamenti अपडेट อัปเดต アップデート 更新 업데이트",
    "device": "device devices laite laitteet laitteita enhet enheter enhed enheder gerät geräte apparaat apparaten appareil appareils dispositivo "
              "dispositivos dispositivi urządzenie urządzenia zařízení zariadenie zariadenia eszköz eszközök seade seadmed seadmeid uređaj uređaji uređaje "
              "naprava naprave pajisje pajisjet пристрій пристрої устройство устройства συσκευή συσκευές gléas gléasanna tæki įrenginys įrenginiai "
              "įrenginius ierīce ierīces apparat डिवाइस อุปกรณ์ デバイス 機器 장치 기기",
    "agent": "agent agents endpoint endpoints päätelaite päätelaitteet päätelaitteita työasema työasemat työasemia endgerät endgeräte poste postes "
             "końcówka koncový végpont végpontok агент агенти",
    "router": "router routers reititin reitittimet reitittimiä ruter rutere routrar routere routery routeur routeurs enrutador enrutadores roteador "
              "roteadores ruuter ruuterid směrovač směrovače smerovač smerovače usmerjevalnik usmerjevalniki ruteri маршрутизатор маршрутизатори "
              "рутер рутери δρομολογητής δρομολογητές ródaire ródairí beinir beinar maršrutizatorius maršrutizatoriai maršrutētājs maršrutētāji "
              "राउटर เราเตอร์ ルーター 라우터",
    "switch": "switch switches kytkin kytkimet kytkimiä switche switchar switcher commutateur commutateurs conmutador conmutadores comutador "
              "comutadores przełącznik przełączniki přepínač přepínače prepínač prepínače kapcsoló kapcsolók kommutaator kommutaatorid lüliti lülitid "
              "stikalo stikala svič svičevi комутатор комутатори суич суичове μεταγωγέας μεταγωγείς lasc lasca netskiptir netskiptar komutatorius "
              "komutatoriai komutators komutatori स्विच สวิตช์ スイッチ 스위치",
    "server": "server servers palvelin palvelimet palvelimia servrar servere servery serveur serveurs servidor servidores serwer serwery szerver "
              "szerverek strežnik strežniki serveri serverid сервер сервери сървър сървъри διακομιστής διακομιστές freastalaí freastalaithe þjónn "
              "þjónar netþjónn netþjónar serveris serveriai serverë सर्वर เซิร์ฟเวอร์ サーバー 서버",
    "printer": "printer printers tulostin tulostimet tulostimia skrivare skriver skrivere printere drucker imprimante imprimantes impresora impresoras "
               "impressora impressoras stampante stampanti drukarka drukarki tiskárna tiskárny tlačiareň tlačiarne nyomtató nyomtatók printerid "
               "tiskalnik tiskalniki štampač štampači принтер принтери εκτυπωτής εκτυπωτές printéir printéirí prentari prentarar spausdintuvas "
               "spausdintuvai printeris printeri प्रिंटर เครื่องพิมพ์ プリンター 프린터",
    "camera": "camera cameras kamera kamerat kameroita kameror kameras kameraer caméra caméras cámara cámaras câmera câmeras telecamera telecamere "
              "kamery kamerák kaamera kaamerad kamere камера камери κάμερα κάμερες ceamara ceamaraí myndavél myndavélar kameros कैमरा กล้อง カメラ 카메라",
    "firewall": "firewall firewalls palomuuri palomuurit palomuureja brandvägg brandväggar brannmur pare-feu cortafuegos zapora zapory tűzfal tűzfalak "
                "tulemüür tulemüürid požarni_zid zaštitni_zid брандмауер защитна_стена τείχος_προστασίας balla_dóiteáin eldveggur užkarda ugunsmūris "
                "फ़ायरवॉल ไฟร์วอลล์ ファイアウォール 방화벽",
}.items()}

_BITLOCKER = tuple("bitlocker encryption salaus kryptering verschlüsselung chiffrement cifrado szyfrowanie šifrování titkosítás шифрування".split())
_ANTIVIRUS = tuple("av antivirus virustorjunta virusskydd virenschutz antivírus antywirus vírusirtó антивірус антивирус".split())
_OFF = tuple(w.replace("_", " ") for w in (
    "off disabled pois pois_päältä ei_päällä ei_käytössä väljas avstängt aus deaktiviert uit uitgeschakeld désactivé desactivado apagado desativado desligado "
    "disattivato spento wyłączony wyłączone vypnuto vypnutý vypnuté slået_fra slukket slått_av ki kikapcsolva izklopljen isključen fikur joaktiv "
    "изключен изкл вимкнено вимк ανενεργό múchta slökkt išjungta išjungtas izslēgts mitfi बंद ปิด オフ 無効 꺼짐").split())
_ON = tuple("on enabled päällä käytössä sees på ein an aktiv aktiviert aan activé activado attivo włączony zapnuto zapnutý zapnuté til be bekapcsolva "
            "vklopljen uključen aktiv включен вкл увімкнено увімк ενεργό kveikt įjungta ieslēgts mixgħul चालू เปิด オン 有効 켜짐".split())
_LINK = frozenset("is are on ovat är er ist sind est es è jest je van".split())  # "BitLocker on pois päältä", "BitLocker ist aus"

_MEANS = {w: kind for kind, words in _WORDS.items() for w in words}
_PHRASES = re.compile("|".join(rf"(?<!\w){re.escape(w)}(?!\w)" for w in sorted((w for w in (*_MEANS, *_OFF) if " " in w), key=len, reverse=True)))
# Languages that write without spaces between the words, or attach endings to them.
_NO_SPACES = re.compile("|".join(re.escape(w) for w in sorted((w for w in (*_MEANS, *_OFF, *_ON) if re.match(r"[\u0e00-\u0e7f\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]", w)), key=len, reverse=True)))


def _tokens(query: str) -> list[str]:
    """The words of the query. A phrase of the lists stays one word."""
    text = _NO_SPACES.sub(lambda m: f" {m[0]} ", re.sub("[、。，]", " ", query.lower()))
    text = _PHRASES.sub(lambda m: m[0].replace(" ", "\0"), text)
    return [w for w in (x.strip("?!,;\"'").replace("\0", " ") for x in text.split()) if w]


def _take_conditions(words: list[str]) -> tuple[dict[str, bool], list[str]]:
    """'BitLocker off' and the like, and the words that are left."""
    wanted: dict[str, bool] = {}
    rest: list[str] = []
    i = 0
    while i < len(words):
        field = "bitlocker_active" if words[i] in _BITLOCKER else "av_active" if words[i] in _ANTIVIRUS else ""
        end, state = i + 1, None
        while field and end < len(words) and (words[end] in _OFF or words[end] in _ON or words[end] in _LINK or words[end] == "av"):
            after = words[end + 1] if end + 1 < len(words) else ""
            if words[end] == "av" and (after in _OFF or after in _ON):
                break  # the antivirus. Otherwise it is the Swedish and Norwegian word for off
            if words[end] in _OFF or words[end] == "av":
                state = False
            elif words[end] in _ON and state is None:
                state = True
            end += 1
        if state is None:
            rest.append(words[i])
            i += 1
        else:
            wanted[field] = state
            i = end
    return wanted, rest


def _has(word: str, text: str) -> bool:
    """The word, or its singular: switches, routers."""
    return word in text or (len(word) > 4 and word.endswith("es") and word[:-2] in text) or (len(word) > 3 and word.endswith("s") and word[:-1] in text)


def _ai_parse_query(saved: dict[str, Any] | None, query: str) -> tuple[dict[str, Any] | None, str]:
    """Use the configured Local AI (JSON mode) to turn a plain-language question into structured filter criteria."""
    if not saved or not query:
        return None, ""
    from lannoc_local_ai import _call_local_llm
    sys_p = (
        "Turn the user's network/endpoint question into strict JSON ONLY with keys: "
        '{"scope":"all"|"nodes"|"agents","online":true|false|null,"keywords":[string],"bitlocker_active":true|false|null,'
        '"av_active":true|false|null,"min_pending_updates":integer|null}. '
        "Use English category words (router, switch, server, printer, camera, firewall, windows, linux, macos) in keywords when implied. "
        "Leave unknown filters null or empty."
    )
    ans, src = _call_local_llm(saved, sys_p, query, timeout=30, json_only=True, at_most=45)
    if not ans:
        return None, ""
    import json as _json
    m = re.search(r"\{.*\}", ans, re.S)
    try:
        parsed = _json.loads(m.group(0)) if m else None
    except ValueError:
        return None, ""
    if not isinstance(parsed, dict):
        return None, ""
    return parsed, str(src)


def ask_my_network(data_dir: Path, topology: dict[str, Any], query: str, agent_ids: set[str] | None = None, saved: dict[str, Any] | None = None) -> dict[str, Any]:
    """Devices and endpoints matching the query (uses Local AI JSON query parsing when enabled, else multilingual keywords)."""
    q = str(query or "").strip()[:300]
    ai_spec, ai_src = _ai_parse_query(saved, q)
    if ai_spec is not None:
        scope = str(ai_spec.get("scope") or "all").lower()
        only_agents = scope == "agents"
        only_nodes = scope == "nodes"
        state = ai_spec.get("online") if isinstance(ai_spec.get("online"), bool) else None
        wanted: dict[str, bool] = {}
        for k in ("bitlocker_active", "av_active"):
            if isinstance(ai_spec.get(k), bool):
                wanted[k] = ai_spec[k]
                only_agents = True
        mp = ai_spec.get("min_pending_updates")
        more_than = int(mp) - 1 if isinstance(mp, (int, float)) and not isinstance(mp, bool) and mp >= 1 else None  # "at least"
        if more_than is not None:
            only_agents = True
        raw_kw = [str(w).strip().lower() for w in (ai_spec.get("keywords") or []) if str(w).strip()]
        rest = [(w, _MEANS.get(w, w)) for w in raw_kw if w not in _FILLER]
        asked = bool(rest or wanted or more_than is not None or state is not None)
        parser_mode = "local_ai"
        lang_notice = f"Parsed with Local AI ({ai_src})."
    else:
        wanted, words = _take_conditions(_tokens(q))
        words = [w for w in words if w not in _FILLER]
        more_than = None
        text = " ".join("patch" if _MEANS.get(w) == "patch" else w for w in words)
        if m := re.search(r">\s*(\d+)\s*(?:patch|update)\w*", text):
            more_than = int(m[1])
            words = _tokens(text.replace(m[0], " "))
        kinds = {_MEANS.get(w) for w in words}
        if "patch" in kinds and more_than is None:
            more_than = 0
        only_agents = bool(wanted) or more_than is not None or "agent" in kinds
        only_nodes = "device" in kinds
        state = False if "offline" in kinds else True if "online" in kinds else None
        # A device may be named with the word itself: "kytkin" finds the switches and also a device called "Kytkin 2".
        rest = [(w, _MEANS.get(w, w)) for w in words if _MEANS.get(w) not in ("agent", "device", "patch", "offline", "online")]
        asked = bool(words or wanted or more_than is not None)
        parser_mode = "heuristic_multilingual"
        lang_notice = "Keyword search in English and the languages of the pages; Local AI is not used here."

    matched_agents = []
    for aid, a in (_load_agents(data_dir).get("agents") or {}).items() if asked and not only_nodes else ():
        if not isinstance(a, dict) or a.get("revoked") or (agent_ids is not None and aid not in agent_ids):
            continue
        now, role = last_check_in(a), str(a.get("device_role") or "").lower()
        text = " ".join(str(a.get(k) or "") for k in ("agent_id", "hostname", "ip", "os", "device_role", "manufacturer", "model")).lower() + " " + _agent_os_kind(a)
        if (all(_has(w, text) or _has(kind, text) for w, kind in rest) and (state is None or now["online"] is state) and all(now[k] is v for k, v in wanted.items())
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
        if all(_has(w, text) or _has(kind, text) for w, kind in rest) and (state is None or online is state):
            matched_nodes.append({"id": n.get("id"), "label": n.get("label") or n.get("id"), "category": cat, "online": online})

    if ai_spec is not None and not (matched_nodes or matched_agents):  # the model may have misread the question
        return ask_my_network(data_dir, topology, query, agent_ids)
    return {
        "ok": True,
        "query": q,
        "parser_mode": parser_mode,
        "language_notice": lang_notice,
        "matched_nodes": matched_nodes[:50],
        "matched_agents": matched_agents[:50],
        "total_matches": len(matched_nodes) + len(matched_agents),
    }


def _route_ask(req: Any) -> None:
    from lannoc_local_ai import set_v51_data_dir
    set_v51_data_dir(req.data_dir)
    req.send(200, ask_my_network(req.data_dir, req.topology(), req.query("q"), agent_ids=scoped_agent_ids(req), saved=req.settings()))


ROUTES = [
    ("GET", "/api/v60/ask", _route_ask, "map"),
]
