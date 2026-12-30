"""What a question to Ask Z9 asks about endpoints: disk space, memory, waiting restarts, stopped services, encryption and so on.

read_question() works without a model, in the languages of the pages. from_model() reads the answer of the Local AI. Both
give the same filters, and check() says whether an endpoint meets one, does not, or never reported it.
"""
from __future__ import annotations

import re
from typing import Any

# (what, how, number or None): ("disk", "<", 15), ("reboot", "=", True), ("services", "=", True)
Condition = tuple[str, str, Any]

_UNSPACED = r"[\u0900-\u097f\u0e00-\u0e7f\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af<>]"


def lower(text: str) -> str:
    """Small letters. Python makes two characters of the Turkish İ."""
    return text.lower().replace("i\u0307", "i")


def _any(words: str, endings: bool = True) -> str:
    """One of these words, with any ending. _ stands for a space. Languages that write without spaces need no word limits."""
    out = []
    for w in sorted(words.split(), key=len, reverse=True):
        w = w.replace("_", " ")
        out.append(re.escape(w) if re.match(_UNSPACED, w) else rf"(?<!\w){re.escape(w)}" + (r"\w*" if endings else r"(?!\w)"))
    return "(?:" + "|".join(out) + ")"


_NUMBERS = {
    "disk": _any("disk drive storage levy skiv lagring festplatte speicherplatz datentr schijf disque disco almacenamiento armazenamento dysk lemez tárhely "
                 "ketta ketas диск дисков сховищ δίσκ diosca डिस्क ดิสก์ ディスク 디스크 disc 磁盘 磁碟 硬盘 硬碟 قرص القرص ڈسک"),
    "memory": _any("memory ram muisti minne arbeitsspeicher geheugen mémoire memoria memória pamię paměť pamäť hukommelse mälu pomnilnik memorij пам'ят памет "
                   "меморија μνήμη cuimhn minni atmint atmiņ memorja kujtes मेमोरी หน่วยความจำ メモリ 메모리 memorie bellek belleğ memori 内存 記憶體 ذاكرة الذاكرة میموری"),
    "cpu": _any("cpu processor prosessor prozessor processeur procesador processador процес επεξεργαστ procesor protsessor procesad プロセッサ 프로세서 işlemci prosesor 处理器 處理器 معالج المعالج پروسیسر"),
}
_LESS = _any("< under below less_than fewer_than alle vähemmän_kuin mindre_än mindre_enn mindre_end unter weniger_als minder_dan onder moins_de sous menos_de "
             "menos_que debajo_de abaixo_de meno_di sotto poniżej mniej_niż pod méně_než menej_ako alatt kevesebb_mint alla vähem_kui manj_kot manje_od ispod испод "
             "по-малко_от под менше_ніж менше κάτω_από λιγότερο_από faoi_bhun níos_lú_ná undir minna_en mažiau_nei mažiau_kaip žemiau mazāk_par mazāk_nekā zem "
             "inqas_minn taħt nën më_pak_se से_कम น้อยกว่า ต่ำกว่า 未満 以下 미만 이하 "
             "sub mai_puțin_de altında daha_az di_bawah kurang_dari kulang_sa mas_mababa_sa mababa_sa 低于 少于 小于 不到 不足 低於 少於 小於 أقل_من تحت سے_کم", False)
_MORE = _any("> over above more_than yli enemmän_kuin över mer_än mer_enn mere_end über mehr_als boven meer_dan plus_de au-dessus_de más_de mais_de acima_de più_di "
             "oltre powyżej więcej_niż ponad nad více_než viac_ako felett több_mint üle rohkem_kui več_kot više_od preko изнад над повече_от више_од більше_ніж понад "
             "πάνω_από περισσότερο_από os_cionn níos_mó_ná yfir meira_en daugiau_nei daugiau_kaip virš vairāk_par vairāk_nekā aktar_minn fuq mbi më_shumë_se से_अधिक "
             "से_ज़्यादा มากกว่า 以上 超 초과 이상 "
             "peste mai_mult_de iznad üzerinde üstünde daha_fazla di_atas lebih_dari higit_sa mahigit lampas_sa 高于 超过 多于 大于 高於 超過 多於 大於 أكثر_من فوق سے_زیادہ", False)
_FREE = _any("free vapaa ledig frei vrij libre livre liber wolne voľn voln szabad vaba prost slobod слобод свобод вільн ελεύθερ saor laus laisv brīv ħiel lirë ว่าง 空き 여유 boş kosong bakante 剩余 剩餘 可用 空闲 فارغ متاح خالی")
_USED = _any("used full käytet täyn använd belegt voll gebruikt utilisé plein usado lleno cheio pieno usato zajęt pełn obsazen plný obsaden használt tele kasut täis "
             "заето пълн зайнят повн γεμάτ χρησιμοποι "
             "folosit ocupat zauzet popunjen dolu kullanıl terpakai penuh puno nagamit 已用 已使用 占用 مستخدم ممتلئ استعمال بھر")
_REBOOT = _any("reboot restart uudelleenkäynnist omstart neustart genstart herstart redémarr reinici riavvi ponownego_uruchom újraindít taaskäivit перезаван рестарт "
               "επανεκκίν atosaigh endurræs perkrov perkrau pārstart reštart starta_om käynnistä_uudelleen neu_starten starte_neu opnieuw_start opnieuw_opstart ponovni_zagon ponovno_pokret поново_покрет rindez रीस्टार्ट रीबूट รีสตาร์ท รีบูต 再起動 재시작 재부팅 "
               "reporn ponovno_pokren yeniden_başlat mulai_ulang memulai_ulang i-restart mag-restart ma-restart 重启 重新启动 重啟 重新啟動 重新開機 "
               "إعادة_تشغيل إعادة_التشغيل أعد_تشغيل ری_اسٹارٹ دوبارہ_شروع")
_SERVICE = "(?:服务(?!器)|" + _any("service palvelu tjänst tjenest dienst servicio serviço servizi usług služb szolgáltatás teenus storit uslug услуг служб υπηρεσί seirbh þjónust "
                "paslaug tarnyb pakalpoj servizz shërbim सेवा บริการ サービス 서비스 servici hizmet servis layanan serbisyo 服務 خدم الخدم سروس") + ")"
_STOPPED = _any("stopped down pysähty pysäytet stoppad stoppet gestoppt angehalten gestopt arrêté detenid parado fermat arrestat zatrzyman zastaven leállít leállt "
                "peatatud peatunud ustavljen zaustavljen спрян зупинен заустављен σταματημέν stoptha stöðv sustabdy apturēt wieqf waqfin ndalur रुक หยุด 停止 중지 oprit durdur durmuş berhenti dihentikan tumigil huminto nakahinto متوقف المتوقف رکی رکا بند")
_WITHOUT = _any("without no not lacking ilman utan uden uten ohne zonder sans sin sem senza bez ilma nélkül brez без χωρίς gan án be mingħajr pa बिना ไม่มี なし 없는 없이 fără olmayan tanpa wala walang 没有 沒有 无 無 بدون بلا کے_بغیر بغیر", False)
_CIPHER = _any("bitlocker filevault encrypt salau krypter verschlüssel chiffre cifrad cifrat szyfrow šifrov titkosít шифр κρυπτογρ cripta şifrele enkripsi 加密 تشفير التشفير انکرپشن")
_GUARD = _any("antivirus antivírus virustorjun virusskydd virenschutz antywirus vírusirtó антивір антивир antivirüs 防病毒 杀毒 防毒 مضاد_الفيروسات اینٹی_وائرس")
_OR = re.compile(r"\s(?:or|tai|eller|oder|ou|o|oppure|lub|nebo|alebo|vagy|või|ali|ili|или|або|ή|nó|eða|arba|vai|jew|ose|या|sau|veya|ya da|atau|أو|یا)\s|或者|或|หรือ|または|か、|또는")
_NUMBER = r"%?\s?(\d+(?:[.,]\d+)?)\s*(?:%|(?:per|pro|por|на)\s?[cszs]\w*|процент\w*|パーセント|퍼센트)?(?:['’]\w{1,4})?"
_COMPARED = re.compile(rf"(?P<less>{_LESS})\s*{_NUMBER}|(?P<more>{_MORE})\s*{_NUMBER}|{_NUMBER}\s*(?P<less2>{_LESS})|{_NUMBER}\s*(?P<more2>{_MORE})")
_PROTECTED = {"encrypted": _CIPHER, "antivirus": _GUARD}
_BETWEEN = r"(?:\s*[\w-]+)?\s*"  # "without disk encryption"


def _compared(text: str) -> tuple[str, float, str] | None:
    """('<', 15, what is left of the text) for "under 15 %"."""
    m = _COMPARED.search(text)
    if not m:
        return None
    sign = "<" if m["less"] or m["less2"] else ">"
    number = next(g for g in m.groups() if g and re.fullmatch(r"\d+(?:[.,]\d+)?", g))
    return sign, float(number.replace(",", ".")), text[:m.start()] + " " + text[m.end():]


def _free_space(sign: str, number: float, text: str) -> tuple[str, float]:
    """Disks are always compared by what is free: "over 90 % full" is less than 10 % free."""
    used = re.search(_USED, text) or (sign == ">" and not re.search(_FREE, text))
    return ({"<": ">", ">": "<"}[sign], 100 - number) if used else (sign, number)


def _read_part(text: str, lacks: bool) -> tuple[list[Condition], str, bool]:
    """The conditions in one part of the question, what is left of it, and whether it ended in "without"."""
    found: list[Condition] = []
    for what, name in _PROTECTED.items():
        m = re.search(rf"{_WITHOUT}{_BETWEEN}{name}|{name}\s*{_WITHOUT}", text)
        if not m and lacks:
            m = re.match(rf"\s*{name}\s*$", text)  # "without antivirus or BitLocker"
        if m:
            found.append((what, "=", False))
            text = text[:m.start()] + " " + text[m.end():]
    for what, name in _NUMBERS.items():
        m, compared = re.search(name, text), _compared(text)
        if m and compared:
            sign, number, left = compared
            if what == "disk":
                sign, number = _free_space(sign, number, left)
                left = re.sub(f"{_FREE}|{_USED}", " ", left)
            found.append((what, sign, number))
            text = re.sub(name, " ", left, count=1)
    if m := re.search(_REBOOT, text):
        found.append(("reboot", "=", True))
        text = text[:m.start()] + " " + text[m.end():]
    if re.search(_SERVICE, text) and re.search(_STOPPED, text):
        found.append(("services", "=", True))
        text = re.sub(f"{_SERVICE}|{_STOPPED}", " ", text)
    if not found and (compared := _compared(text)):  # "more than 5 updates": the search for updates knows ">5"
        text = f"{compared[2]} >{compared[1]:g} " if compared[0] == ">" else text
        text = re.sub(r"(.*?)\s*>(\d+)\s*$", r">\2 \1", text.strip())
    return found, text, any(c == (w, "=", False) for c in found for w in _PROTECTED)


def read_question(question: str) -> list[tuple[list[Condition], str]]:
    """The parts of the question, which "or" divides, each with its conditions and the words that are left."""
    parts, lacks = [], False
    for text in _OR.split(f" {lower(question)} "):
        found, left, lacks = _read_part(text, lacks)
        parts.append((found, left))
    return parts


def from_model(answer: dict[str, Any]) -> list[Condition]:
    """The conditions in the model's answer. Anything that is not a known field with a sensible value is left out."""
    out: list[Condition] = []
    for field, what, sign in (("disk_free_below", "disk", "<"), ("memory_above", "memory", ">"), ("cpu_above", "cpu", ">")):
        n = answer.get(field)
        if isinstance(n, (int, float)) and not isinstance(n, bool) and 0 < n <= 100:
            out.append((what, sign, float(n)))
    n = answer.get("min_pending_updates")
    if isinstance(n, (int, float)) and not isinstance(n, bool) and n >= 1:
        out.append(("updates", ">", int(n) - 1))  # "at least"
    for field, what in (("bitlocker_active", "encrypted"), ("av_active", "antivirus"), ("reboot_pending", "reboot")):
        if isinstance(answer.get(field), bool):
            out.append((what, "=", answer[field]))
    if answer.get("stopped_services") is True:
        out.append(("services", "=", True))
    return out


# The text of each condition. {op} is "<" or ">" in what was understood, and empty in what an endpoint reported.
_TEXT = {"disk": "Free disk space {op} {n} %", "memory": "Memory in use {op} {n} %", "cpu": "CPU in use {op} {n} %", "updates": "Updates waiting {op} {n}"}
_STATES = {("reboot", True): ("askReboot", "Waiting for a restart"), ("reboot", False): ("askNoReboot", "Not waiting for a restart"),
           ("services", True): ("askServices", "Stopped services"),
           ("encrypted", False): ("askEncOff", "Disk encryption off"), ("encrypted", True): ("askEncOn", "Disk encryption on"),
           ("antivirus", False): ("askAvOff", "Antivirus off"), ("antivirus", True): ("askAvOn", "Antivirus on"),
           ("online", True): ("askOnline", "Online"), ("online", False): ("askAskOffline", "Offline")}


def say(what: str, sign: str, value: Any) -> dict[str, Any]:
    """The condition as a text of the pages: {"key", "params", "text"}."""
    if what in _TEXT:
        return {"key": "ask" + what.capitalize(), "text": _TEXT[what], "params": {"op": "" if sign == "=" else sign, "n": f"{float(value):g}"}}
    key, text = _STATES[(what, bool(value))]
    return {"key": key, "text": text, "params": {}}


def stopped_services(agent: dict[str, Any]) -> list[str] | None:
    """The names of the services that should run and do not, watched ones first; None when the endpoint never said."""
    tel = agent.get("telemetry") if isinstance(agent.get("telemetry"), dict) else {}
    if not isinstance(tel.get("services"), list) and "watched_services_down" not in agent:
        return None
    names = [str(d.get("service") or "") for d in agent.get("watched_services_down") or [] if isinstance(d, dict)]
    names += [str(s.get("name") or "") for s in tel.get("services") or [] if isinstance(s, dict) and str(s.get("status") or "stopped").lower() not in ("running", "active")]
    return list(dict.fromkeys(n for n in names if n))


def least_free_disk(agent: dict[str, Any]) -> tuple[str, float] | None:
    """(name, % free) of the endpoint's fullest disk."""
    tel = agent.get("telemetry") if isinstance(agent.get("telemetry"), dict) else {}
    disks = [(str(d.get("mount") or ""), 100 - float(d["used_pct"])) for d in tel.get("disks") or []
             if isinstance(d, dict) and isinstance(d.get("used_pct"), (int, float))]
    return min(disks, key=lambda d: d[1]) if disks else None


def check(agent: dict[str, Any], now: dict[str, Any], condition: Condition) -> tuple[bool | None, dict[str, Any] | None]:
    """(whether the endpoint meets the condition or None when it never reported it, what it reported). now: last_check_in()."""
    what, sign, wanted = condition
    tel = agent.get("telemetry") if isinstance(agent.get("telemetry"), dict) else {}
    if what in _TEXT:
        disk = least_free_disk(agent) if what == "disk" else None
        value = {"disk": disk[1] if disk else None, "memory": tel.get("mem_pct"), "cpu": tel.get("cpu_pct"), "updates": now["pending_updates"]}[what]
        if not isinstance(value, (int, float)):
            return None, None
        said = say(what, "=", round(value))
        if disk and disk[0]:
            said["detail"] = disk[0]
        return (value < wanted if sign == "<" else value > wanted), said
    if what == "services":
        names = stopped_services(agent)
        return (None, None) if names is None else (bool(names), {**say("services", "=", True), "detail": ", ".join(names[:5])})
    encrypted = now["bitlocker_active"]
    if what == "encrypted" and not isinstance(encrypted, bool):  # a Mac or Linux says it elsewhere
        from z9_fleet_scorecard import _disk_encrypted
        encrypted = _disk_encrypted(agent)
    state = {"reboot": tel.get("reboot_pending"), "encrypted": encrypted, "antivirus": now["av_active"], "online": now["online"]}[what]
    return (state is wanted, say(what, "=", state)) if isinstance(state, bool) else (None, None)
