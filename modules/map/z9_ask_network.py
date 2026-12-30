"""Ask My Network: a keyword search over the map and the RMM endpoints, in the languages of the pages."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from z9_ask_words import Condition, check, from_model, lower, read_question, say
from z9_common import node_ips, node_ipv6, node_macs
from z9_rmm_endpoint_tools import _agent_os_kind, _load_agents, last_check_in, scoped_agent_ids

# Words that say nothing about what to look for.
_FILLER = frozenset((
    "a all and any are av critical find for has have in is list me my of on or pending show that the which with without waiting "
    "joiden joissa odottaa need needs näytä kaikki ja tai ovat joilla ilman odottavat odottavaa kriittinen kriittistä listaa etsi minulle jotka missä näita kõik kes ilma "
    "visa alla och eller är har som med utan väntande lista hitta vis alle og er uten uden "
    "zeige und oder ist sind mit ohne ausstehende finde liste mir die der das toon en zijn met zonder "
    "affiche afficher tous toutes et ou est sont avec sans attente trouve les des "
    "muestra mostrar todos todas y o es son con sin pendientes busca los las mostra tutti tutte e è sono senza cerca gli i é são com sem os as "
    "pokaż wszystkie oraz lub jest są z bez oczekujące znajdź zobraz zobrazit všechny všetky nebo alebo jsou sú čekající najdi seznam "
    "mutasd összes és vagy van vannak nélkül várakozó prikaži sve vse ili ali su so покажи покажіть всі всички або или є са без "
    "δείξε όλα όλες όλοι τα τις και ή sýna öll allar allir og eða rodyti rodyk visi visus visas ir arba rādīt visi un vai "
    "taispeáin gach na agus nó uri kollha u jew shfaq të gjitha dhe ose दिखाओ सभी और या แสดง ทั้งหมด ที่ และ 모든 보여줘 の を は が な すべて 表示 "
    "arată toate toți și sau cu fără care așteaptă spațiu pe disponibil prikaži svi s sa koji koje koja čekaju prostora göster tüm tümü ve veya olan bekleyen boş alanı "
    "menos aguardando para tampilkan semua dan atau dengan tanpa yang menunggu ruang ipakita lahat ng mga at may walang wala ang sa naghihintay "
    "显示 显示所有 所有 全部 和 或 的 有 没有 等待 顯示 顯示所有 沒有 與 أظهر اعرض كل جميع أو مع بدون التي على في تنتظر مساحة دکھائیں تمام سب اور یا کے کی کا کو میں پر جن ساتھ بغیر والے منتظر"
).split())

# What a word means, in the languages of the pages. In a phrase, _ stands for the space.
_WORDS: dict[str, tuple[str, ...]] = {kind: tuple(w.replace("_", " ") for w in words.split()) for kind, words in {
    "offline": "offline poissa poissa_verkosta ei_verkossa ei_yhteyttä yhteydetön ühenduseta nedkopplad nedkopplade frånkopplad frånkopplade "
               "ausgefallen ausgefallene getrennt getrennte nicht_erreichbar nicht_verbunden hors-ligne hors_ligne déconnecté déconnectés sin_conexión "
               "desconectado desconectados desconectada sem_ligação sem_conexão non_in_linea disconnesso disconnessi spento spenti niedostępny "
               "niedostępne wyłączony wyłączone frakoblet frakoblede frakoblede_enheder odpojeno odpojený odpojené nem_elérhető van_mreže nedostupan "
               "nedostupni brez_povezave jashtë_linje офлайн оффлайн извън_линия поза_мережею недоступний недоступні εκτός_σύνδεσης as_líne "
               "án_tengingar ótengt neprisijungę neprisijungęs bezsaistē maqtugħ maqtugħin ऑफ़लाइन ऑफलाइन ออฟไลน์ オフライン 오프라인 "
               "deconectat deconectate deconectați izvan_mreže çevrimdışı luring terputus 离线 離線 غير_متصل غير_متصلة آف_لائن",
    "online": "online verkossa käynnissä ühendatud ansluten anslutna uppkopplad uppkopplade verbunden verbundene erreichbar en_ligne connecté connectés "
              "conectado conectados en_línea ligado ligados in_linea connesso connessi acceso accesi dostępny dostępne tilkoblet tilsluttet připojeno "
              "připojený připojené pripojené elérhető na_mreži dostupan dostupni povezane në_linje онлайн на_линия доступний доступні σε_σύνδεση "
              "συνδεδεμένα ar_líne tengt prisijungę tiešsaistē konness konnessi ऑनलाइन ออนไลน์ オンライン 온라인 "
               "conectat conectate conectați çevrimiçi daring 在线 線上 متصل متصلة آن_لائن",
    "patch": "patch patches update updates päivitys päivitykset päivityksiä päivitystä uppdatering uppdateringar aktualisierung aktualisierungen "
             "bijwerking bijwerkingen mise_à_jour mises_à_jour actualización actualizaciones atualização atualizações aggiornamento aggiornamenti "
             "aktualizacja aktualizacje aktualizacji oppdatering oppdateringer opdatering opdateringer aktualizace aktualizací aktualizácia aktualizácie "
             "aktualizácií frissítés frissítések uuendus uuendused uuendust posodobitev posodobitve posodobitev ažuriranje ažuriranja përditësim "
             "përditësime оновлення оновлень актуализация актуализации ενημέρωση ενημερώσεις nuashonrú nuashonruithe uppfærsla uppfærslur naujinimas "
             "naujinimai naujinimų atjauninājums atjauninājumi aġġornament aġġornamenti अपडेट อัปเดต アップデート 更新 업데이트 "
               "actualizare actualizări actualizările güncelleme güncellemeler güncellemesi pembaruan تحديث تحديثات التحديثات اپڈیٹ اپڈیٹس اپ_ڈیٹ اپ_ڈیٹس",
    "device": "device devices laite laitteet laitteita enhet enheter enhed enheder gerät geräte apparaat apparaten appareil appareils dispositivo "
              "dispositivos dispositivi urządzenie urządzenia zařízení zariadenie zariadenia eszköz eszközök seade seadmed seadmeid uređaj uređaji uređaje "
              "naprava naprave pajisje pajisjet пристрій пристрої устройство устройства συσκευή συσκευές gléas gléasanna tæki įrenginys įrenginiai "
              "įrenginius ierīce ierīces apparat डिवाइस อุปกรณ์ デバイス 機器 장치 기기 "
               "dispozitiv dispozitive cihaz cihazlar perangkat 设备 設備 裝置 جهاز أجهزة الأجهزة ڈیوائس ڈیوائسز",
    "agent": "agent agents endpoint endpoints päätelaite päätelaitteet päätelaitteita työasema työasemat työasemia endgerät endgeräte poste postes "
             "końcówka koncový végpont végpontok агент агенти "
               "punct_final puncte_finale krajnja_točka krajnje_točke uç_nokta uç_noktalar 端点 端點 终端 終端 نقطة_نهاية نقاط_نهاية نقاط_النهاية اینڈ_پوائنٹ "
               "اینڈ_پوائنٹس",
    "router": "router routers reititin reitittimet reitittimiä ruter rutere routrar routere routery routeur routeurs enrutador enrutadores roteador "
              "roteadores ruuter ruuterid směrovač směrovače smerovač smerovače usmerjevalnik usmerjevalniki ruteri маршрутизатор маршрутизатори "
              "рутер рутери δρομολογητής δρομολογητές ródaire ródairí beinir beinar maršrutizatorius maršrutizatoriai maršrutētājs maršrutētāji "
              "राउटर เราเตอร์ ルーター 라우터 "
               "usmjerivač usmjerivači yönlendirici yönlendiriciler perute 路由器 موجه موجهات موجّه موجّهات راوتر راؤٹر راؤٹرز",
    "switch": "switch switches kytkin kytkimet kytkimiä switche switchar switcher commutateur commutateurs conmutador conmutadores comutador "
              "comutadores przełącznik przełączniki přepínač přepínače prepínač prepínače kapcsoló kapcsolók kommutaator kommutaatorid lüliti lülitid "
              "stikalo stikala svič svičevi комутатор комутатори суич суичове μεταγωγέας μεταγωγείς lasc lasca netskiptir netskiptar komutatorius "
              "komutatoriai komutators komutatori स्विच สวิตช์ スイッチ 스위치 "
               "comutator comutatoare preklopnik preklopnici anahtar anahtarlar sakelar 交换机 交換器 交換機 محول محولات محوّل محوّلات مبدّل مبدّلات سويتش سوئچ سوئچز",
    "server": "server servers palvelin palvelimet palvelimia servrar servere servery serveur serveurs servidor servidores serwer serwery szerver "
              "szerverek strežnik strežniki serveri serverid сервер сервери сървър сървъри διακομιστής διακομιστές freastalaí freastalaithe þjónn "
              "þjónar netþjónn netþjónar serveris serveriai serverë सर्वर เซิร์ฟเวอร์ サーバー 서버 "
               "poslužitelj poslužitelji sunucu sunucular sunucuları peladen 服务器 伺服器 خادم خوادم الخوادم سرور سرورز",
    "printer": "printer printers tulostin tulostimet tulostimia skrivare skriver skrivere printere drucker imprimante imprimantes impresora impresoras "
               "impressora impressoras stampante stampanti drukarka drukarki tiskárna tiskárny tlačiareň tlačiarne nyomtató nyomtatók printerid "
               "tiskalnik tiskalniki štampač štampači принтер принтери εκτυπωτής εκτυπωτές printéir printéirí prentari prentarar spausdintuvas "
               "spausdintuvai printeris printeri प्रिंटर เครื่องพิมพ์ プリンター 프린터 "
               "imprimantă pisač pisači yazıcı yazıcılar pencetak 打印机 印表機 طابعة طابعات الطابعات پرنٹر پرنٹرز",
    "camera": "camera cameras kamera kamerat kameroita kameror kameras kameraer caméra caméras cámara cámaras câmera câmeras telecamera telecamere "
              "kamery kamerák kaamera kaamerad kamere камера камери κάμερα κάμερες ceamara ceamaraí myndavél myndavélar kameros कैमरा กล้อง カメラ 카메라 "
               "cameră camere kameralar 摄像头 摄像机 攝影機 كاميرا كاميرات کیمرا کیمرہ کیمرے",
    "firewall": "firewall firewalls palomuuri palomuurit palomuureja brandvägg brandväggar brannmur pare-feu cortafuegos zapora zapory tűzfal tűzfalak "
                "tulemüür tulemüürid požarni_zid zaštitni_zid брандмауер защитна_стена τείχος_προστασίας balla_dóiteáin eldveggur užkarda ugunsmūris "
                "फ़ायरवॉल ไฟร์วอลล์ ファイアウォール 방화벽 "
               "vatrozid vatrozidi güvenlik_duvarı güvenlik_duvarları 防火墙 防火牆 جدار_حماية جدار_الحماية جدران_حماية فائر_وال",
}.items()}

_BITLOCKER = tuple("bitlocker encryption salaus kryptering verschlüsselung chiffrement cifrado szyfrowanie šifrování titkosítás шифрування criptare şifreleme enkripsi 加密 تشفير التشفير انکرپشن".split())
_ANTIVIRUS = tuple(w.replace("_", " ") for w in "av antivirus virustorjunta virusskydd virenschutz antivírus antywirus vírusirtó антивірус антивирус antivirüs 防病毒 杀毒软件 防毒 防毒軟體 مضاد_الفيروسات اینٹی_وائرس".split())
_OFF = tuple(w.replace("_", " ") for w in (
    "off disabled pois pois_päältä ei_päällä ei_käytössä väljas avstängt aus deaktiviert uit uitgeschakeld désactivé desactivado apagado desativado desligado "
    "disattivato spento wyłączony wyłączone vypnuto vypnutý vypnuté slået_fra slukket slått_av ki kikapcsolva izklopljen isključen fikur joaktiv "
    "изключен изкл вимкнено вимк ανενεργό múchta slökkt išjungta išjungtas izslēgts mitfi बंद ปิด オフ 無効 꺼짐 "
    "dezactivat oprit kapalı devre_dışı nonaktif mati naka-off 关闭 已关闭 未启用 關閉 已關閉 未啟用 معطل معطّل متوقف غير_مفعّل بند غیر_فعال").split())
_ON = tuple("on enabled päällä käytössä sees på ein an aktiv aktiviert aan activé activado attivo włączony zapnuto zapnutý zapnuté til be bekapcsolva "
            "vklopljen uključen aktiv включен вкл увімкнено увімк ενεργό kveikt įjungta ieslēgts mixgħul चालू เปิด オン 有効 켜짐 "
            "activat pornit açık etkin aktif nyala naka-on 开启 已开启 启用 已启用 開啟 已開啟 啟用 已啟用 مفعل مفعّل فعال آن".split())
_LINK = frozenset("is are on ovat är er ist sind est es è jest je van este adalah ہے هو".split())  # "BitLocker on pois päältä", "BitLocker ist aus"

_MEANS = {w: kind for kind, words in _WORDS.items() for w in words}
_PHRASES = re.compile("|".join(rf"(?<!\w){re.escape(w)}(?!\w)" for w in sorted((w for w in (*_MEANS, *_OFF, *_ANTIVIRUS) if " " in w), key=len, reverse=True)))
# Languages that write without spaces between the words, or attach endings to them.
_NO_SPACES = re.compile("|".join(re.escape(w) for w in sorted((w for w in (*_MEANS, *_OFF, *_ON, *_BITLOCKER, *_ANTIVIRUS) if re.match(r"[\u0e00-\u0e7f\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]", w)), key=len, reverse=True)))


def _tokens(query: str) -> list[str]:
    """The words of the query. A phrase of the lists stays one word."""
    text = _NO_SPACES.sub(lambda m: f" {m[0]} ", re.sub("[、。，،۔؟？]", " ", lower(query)))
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
    from z9_local_ai import _call_local_llm
    sys_p = (
        "Turn the user's network/endpoint question into strict JSON ONLY with keys: "
        '{"scope":"all"|"nodes"|"agents","online":true|false|null,"keywords":[string],"bitlocker_active":true|false|null,'
        '"av_active":true|false|null,"min_pending_updates":integer|null,"disk_free_below":percent|null,"memory_above":percent|null,'
        '"cpu_above":percent|null,"reboot_pending":true|false|null,"stopped_services":true|null,"join":"all"|"any",'
        '"action":{"kind":"restart_service"|"isolate"|"maintenance"|"ticket","service":string|null}|null}. '
        "Use English category words (router, switch, server, printer, camera, firewall, windows, linux, macos) in keywords when implied. "
        'A disk that is more than 90 % full has less than 10 % free. "join" is "any" when the question lists its conditions with "or". '
        '"action" is null unless the user tells you to do one of these four things now. '
        "Leave unknown filters null or empty."
    )
    ans, src = _call_local_llm(saved, sys_p, query, timeout=30, json_only=True, at_most=45)
    if not ans:
        return None, ""
    m = re.search(r"\{.*\}", ans, re.S)
    try:
        parsed = json.loads(m.group(0)) if m else None
    except ValueError:
        return None, ""
    if not isinstance(parsed, dict):
        return None, ""
    return parsed, str(src)


class _Filters:
    """What to look for. ways: one of these lists of conditions must hold. names: one of these lists of (word, kind) must fit."""
    def __init__(self) -> None:
        self.ways: list[list[Condition]] = []
        self.names: list[list[tuple[str, str]]] = []
        self.online: bool | None = None
        self.only_agents = self.only_nodes = self.asked = False

    def understood(self) -> dict[str, Any]:
        """The filters as texts of the pages, so that the reader sees what was searched."""
        state = [] if self.online is None else [say("online", "=", self.online)]
        return {"words": [[w for w, _ in row] for row in self.names if row], "all": state, "any": [[say(*c) for c in way] for way in self.ways]}


def _from_model(answer: dict[str, Any]) -> _Filters:
    f = _Filters()
    scope = str(answer.get("scope") or "all").lower()
    found = from_model(answer)
    f.ways = ([[c] for c in found] if str(answer.get("join") or "").lower() == "any" else [found]) if found else []
    f.only_agents, f.only_nodes = scope == "agents" or bool(found), scope == "nodes" and not found
    f.online = answer["online"] if isinstance(answer.get("online"), bool) else None
    words = answer.get("keywords") if isinstance(answer.get("keywords"), list) else []
    rest = [(w, _MEANS.get(w, w)) for w in (str(x).strip().lower() for x in words) if w and w not in _FILLER]
    f.names = [rest]
    f.asked = bool(rest or found or f.online is not None)
    return f


def _from_words(query: str) -> _Filters:
    f = _Filters()
    parts = []
    for found, left in read_question(query):
        # "Windows-palvelimet" is two words, and "srv-01" is a name.
        wanted, words = _take_conditions([p for w in _tokens(left) for p in (w.split("-") if _MEANS.get(w.rpartition("-")[2]) else [w])])
        words = [w for w in words if w not in _FILLER]
        found = found + [({"bitlocker_active": "encrypted", "av_active": "antivirus"}[k], "=", v) for k, v in wanted.items()]
        text = " ".join("patch" if _MEANS.get(w) == "patch" else w for w in words)
        if m := re.search(r">\s*(\d+)\s*(?:patch|update)\w*", text):
            found.append(("updates", ">", int(m[1])))
            words = _tokens(text.replace(m[0], " "))
        elif "patch" in {_MEANS.get(w) for w in words}:
            found.append(("updates", ">", 0))
        parts.append((found, words))
    several = len(parts) > 1 and any(found for found, _ in parts)
    for found, words in parts:
        kinds = {_MEANS.get(w) for w in words}
        f.asked = f.asked or bool(words or found)
        f.only_agents, f.only_nodes = f.only_agents or "agent" in kinds, f.only_nodes or "device" in kinds
        state = False if "offline" in kinds else True if "online" in kinds else None
        # A device may be named with the word itself: "kytkin" finds the switches and also a device called "Kytkin 2".
        rest = [(w, _MEANS.get(w, w)) for w in words if _MEANS.get(w) not in ("agent", "device", "patch", "offline", "online")]
        if state is not None and several and not rest and not found:
            found.append(("online", "=", state))  # "offline or waiting for a restart"
        elif state is not None:
            f.online = state
        if found:
            f.ways.append(found)
        f.names.append(rest)
    f.only_agents, f.only_nodes = f.only_agents or bool(f.ways), f.only_nodes and not f.ways
    if several:  # "Windows servers under 15 % disk or waiting for a restart": the names count for every part
        f.names = [[x for row in f.names for x in row]]
    else:
        f.names = [row for row in f.names if row] or [[]]
    return f


def _fits(names: list[list[tuple[str, str]]], text: str) -> bool:
    return any(all(_has(w, text) or _has(kind, text) for w, kind in row) for row in names)


def _meets(agent: dict[str, Any], now: dict[str, Any], ways: list[list[Condition]]) -> tuple[bool | None, list[dict[str, Any]]]:
    """(whether one of the ways holds, None when that hangs on something never reported; what the endpoint reported)."""
    unknown, why = False, []
    for way in ways:
        answers = [check(agent, now, c) for c in way]
        if all(yes for yes, _ in answers):
            why += [said for _, said in answers if said]
        unknown = unknown or (any(yes is None for yes, _ in answers) and not any(yes is False for yes, _ in answers))
    return (True if why or not ways else None if unknown else False), why


def _row(aid: str, a: dict[str, Any], now: dict[str, Any], why: list[dict[str, Any]]) -> dict[str, Any]:
    return {"agent_id": aid, "hostname": a.get("hostname"), "os": a.get("os"), "role": str(a.get("device_role") or "").lower(), "online": now["online"],
            "pending_updates": now["pending_updates"], "bitlocker_active": now["bitlocker_active"], "why": why}


def named_agents(agents: dict[str, Any], query: str) -> list[str]:
    """The endpoints whose whole name stands in the question."""
    text, out = query.lower(), []
    for aid, a in sorted(agents.items(), key=lambda x: -len(str(x[1].get("hostname") or ""))):
        host = str(a.get("hostname") or "").lower()
        if len(host) > 1 and (m := re.search(rf"(?<![\w-]){re.escape(host)}(?![\w-])", text)):
            out.append(aid)
            text = text[:m.start()] + " " + text[m.end():] if sum(str(x.get("hostname") or "").lower() == host for x in agents.values()) == 1 else text
    return out


def ask_my_network(data_dir: Path, topology: dict[str, Any], query: str, agent_ids: set[str] | None = None, saved: dict[str, Any] | None = None) -> dict[str, Any]:
    """Devices and endpoints matching the query (uses Local AI JSON query parsing when enabled, else multilingual keywords)."""
    q = str(query or "").strip()[:300]
    ai_spec, ai_src = _ai_parse_query(saved, q)
    f = _from_words(q) if ai_spec is None else _from_model(ai_spec)
    agents = {aid: a for aid, a in (_load_agents(data_dir).get("agents") or {}).items()
              if isinstance(a, dict) and not a.get("revoked") and (agent_ids is None or aid in agent_ids)}

    texts = {aid: " ".join(str(a.get(k) or "") for k in ("agent_id", "hostname", "ip", "os", "device_role", "manufacturer", "model")).lower() + " " + _agent_os_kind(a)
             for aid, a in agents.items()}
    ignored: list[str] = []
    if f.ways and ai_spec is None:  # "endpoints that need a restart": a word that no endpoint has is told, and not searched
        ignored = [w for w, kind in f.names[0] if w not in _MEANS and not any(_has(w, x) for x in texts.values())]
        f.names = [[x for x in f.names[0] if x[0] not in ignored]]

    matched_agents, unknown = [], 0
    for aid, a in agents.items() if f.asked and not f.only_nodes else ():
        now = last_check_in(a)
        if not _fits(f.names, texts[aid]) or (f.online is not None and now["online"] is not f.online):
            continue
        yes, why = _meets(a, now, f.ways)
        unknown += yes is None
        if yes:
            matched_agents.append(_row(aid, a, now, why))

    matched_nodes = []
    for n in ((topology.get("nodes") or []) if isinstance(topology, dict) else []) if f.asked and not f.only_agents else ():
        if not isinstance(n, dict):
            continue
        cat = str(n.get("category") or n.get("type") or "").lower()
        status = str(n.get("status") or "").lower()
        online = n["online"] if isinstance(n.get("online"), bool) else {"online": True, "offline": False}.get(status)  # None: never checked
        text = " ".join([*(str(n.get(k) or "") for k in ("id", "label", "hostname", "vendor", "category", "type")), *node_ips(n), *node_ipv6(n), *node_macs(n)]).lower()
        if _fits(f.names, text) and (f.online is None or online is f.online):
            matched_nodes.append({"id": n.get("id"), "label": n.get("label") or n.get("id"), "category": cat, "online": online})

    if ai_spec is not None and not (matched_nodes or matched_agents):  # the model may have misread the question
        return {**ask_my_network(data_dir, topology, query, agent_ids), "model_action": ai_spec.get("action")}
    named = named_agents(agents, q)
    if named and not (matched_nodes or matched_agents or f.ways):  # "what is wrong with srv-01?"
        f.names = [[(str(agents[aid].get("hostname") or ""), "")] for aid in named]
        matched_agents = [_row(aid, agents[aid], last_check_in(agents[aid]), []) for aid in named]
    return {
        "ok": True,
        "query": q,
        "parser_mode": "heuristic_multilingual" if ai_spec is None else "local_ai",
        "language_notice": "Keyword search in English and the languages of the pages; Local AI is not used here." if ai_spec is None else f"Parsed with Local AI ({ai_src}).",
        "understood": {**f.understood(), "ignored": ignored},
        "matched_nodes": matched_nodes[:50],
        "matched_agents": matched_agents[:50],
        "total_matches": len(matched_nodes) + len(matched_agents),
        "not_reported": unknown,
        "model_action": (ai_spec or {}).get("action"),
        "named_agents": [{"agent_id": aid, "hostname": agents[aid].get("hostname")} for aid in named[:5]],
    }


def _route_ask(req: Any) -> None:
    from z9_ask_actions import propose
    from z9_local_ai import set_v51_data_dir
    from z9_modules import is_module_enabled
    from z9_rmm_agent import check_rmm_permission
    set_v51_data_dir(req.data_dir)
    # Endpoints only for who may see them, and not while the RMM module is off.
    sees = is_module_enabled(req.data_dir, "rmm") and check_rmm_permission(req.data_dir, req.group(), "rmm_view")[0]
    ids = scoped_agent_ids(req) if sees else set()
    res = ask_my_network(req.data_dir, req.topology(), req.query("q"), agent_ids=ids, saved=req.settings())
    hint = res.pop("model_action")
    req.send(200, {**res, "action": propose(req.data_dir, res["query"], ids, hint) if sees else None})


ROUTES = [
    ("GET", "/api/v60/ask", _route_ask, "map"),
]
