"""The cable book (/api/v45/cable-book*): patch panels and wall jacks, with labels to print."""
from __future__ import annotations

import html as html_lib
import uuid
from pathlib import Path
from typing import Any, Dict

from z9_cable_register import NOT_ON_MAP, all_cables
from z9_cables import cable_link, page_address
from z9_cmdb_history import record_entry
from z9_common import first_node_ip, load_nodes, read_json as _read_json, write_json as _write_json
from z9_page_text import html_lang
from z9_qr_code import qr_svg


def _cable_file(data_dir: Path) -> Path:
    return data_dir / "v45_cable_book.json"


def read_book(data_dir: Path) -> list[dict[str, Any]]:
    return [e for e in _read_json(_cable_file(data_dir), [], list) if isinstance(e, dict)]


def set_entry_id(data_dir: Path, entry_id: str, cable: str) -> None:
    """Gives an entry the ID of its cable, or takes it away."""
    _write_json(_cable_file(data_dir), [{**e, "cableId": cable} if e.get("id") == entry_id else e for e in read_book(data_dir)])


def _printed_id(entry: Dict[str, Any]) -> str:
    return str(entry.get("cableId") or "").strip() or str(entry.get("id") or "").upper()


def list_cable_book(data_dir: Path, topology_path: Path) -> Dict[str, Any]:
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    nodes = load_nodes(topology_path)
    by_id = {n.get("id"): n for n in nodes}
    enriched = []
    for e in entries:
        item = {**e, "cableId": _printed_id(e), "open": cable_link(str(e.get("id") or ""), str(e.get("nodeId") or ""))}
        nd = by_id.get(item.get("nodeId"))
        if nd:
            item["deviceLabel"] = nd.get("label") or nd.get("name") or first_node_ip(nd)
            item["deviceIp"] = first_node_ip(nd)
            item["deviceOnline"] = nd.get("online", True)
        enriched.append(item)
    return {"ok": True, "entries": enriched, "total": len(enriched)}


def save_cable_entry(data_dir: Path, payload: Dict[str, Any], actor: str = "") -> Dict[str, Any]:
    wall_jack = str(payload.get("wallJack") or "").strip()
    patch_port = str(payload.get("patchPort") or "").strip()
    on_map = str(payload.get("linkId") or "") not in ("", NOT_ON_MAP)
    if not wall_jack and not patch_port and not on_map:  # a cable of the map may have only a colour or a note
        return {"ok": False, "error_key": "errFillFields", "error": "Wall jack or patch panel port is required"}
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    cid = str(payload.get("id") or "").strip() or f"cb-{uuid.uuid4().hex[:8]}"
    before = next((e for e in entries if e.get("id") == cid), {})
    entry = {
        "id": cid,
        # Its connection on the map, "none": it has none. Empty: Z9 looks for the one with the same ID or switch port.
        "linkId": str(payload.get("linkId", before.get("linkId")) or "").strip()[:80],
        "cableId": str(payload.get("cableId") or "").strip()[:40],
        "room": str(payload.get("room") or "").strip()[:60],
        "wallJack": wall_jack[:40],
        "patchPanel": str(payload.get("patchPanel") or ("PP-01" if patch_port else "")).strip()[:40],
        "patchPort": patch_port[:40],
        "switchName": str(payload.get("switchName") or "").strip()[:60],
        "switchPort": str(payload.get("switchPort") or "").strip()[:40],
        "nodeId": str(payload.get("nodeId") or "").strip(),
        "deviceLabel": str(payload.get("deviceLabel") or "").strip()[:80],
        "cableType": str(payload.get("cableType") or "").strip()[:30],
        "color": str(payload.get("color") or "").strip()[:24],
        "vlan": str(payload.get("vlan") or "").strip()[:24],
        "note": str(payload.get("note") or "").strip()[:160],
    }
    entries = [e for e in entries if e.get("id") != cid]
    entries.append(entry)
    for e in entries:  # a connection has one entry
        if e is not entry and entry["linkId"] not in ("", NOT_ON_MAP) and e.get("linkId") == entry["linkId"]:
            e["linkId"] = NOT_ON_MAP
    _write_json(_cable_file(data_dir), entries)
    record_entry(data_dir, before, entry, actor)
    return {"ok": True, "entry": entry}


def delete_cable_entry(data_dir: Path, entry_id: str, actor: str = "") -> Dict[str, Any]:
    entries = _read_json(_cable_file(data_dir), [])
    if not isinstance(entries, list):
        entries = []
    before = len(entries)
    gone = next((e for e in entries if e.get("id") == entry_id), None)
    entries = [e for e in entries if e.get("id") != entry_id]
    _write_json(_cable_file(data_dir), entries)
    if gone:
        record_entry(data_dir, gone, {}, actor)
    return {"ok": True, "deleted": before - len(entries)}


_CABLE_LABELS_I18N = {
    "en": ("Z9 Control Center — Patch-Panel & Wall-Jack Cable Labels", "Print", "Back", "No cable book entries yet."),
    "fi": ("Z9 Control Center — Ristikytkentä- & seinärasiakaapelitarrat", "Tulosta", "Takaisin", "Kaapelikirjassa ei ole vielä merkintöjä."),
    "sv": ("Z9 Control Center — Patchpanel- & vägguttagsetiketter", "Skriv ut", "Tillbaka", "Inga kabelposter ännu."),
    "de": ("Z9 Control Center — Patchpanel- & Wanddosen-Etiketten", "Drucken", "Zurück", "Noch keine Kabeleinträge vorhanden."),
    "fr": ("Z9 Control Center — Étiquettes Patch-Panel & Prises", "Imprimer", "Retour", "Aucune entrée de câblage pour le moment."),
    "es": ("Z9 Control Center — Etiquetas de Patch-Panel y Tomas", "Imprimir", "Volver", "Aún no hay registros de cables."),
    "it": ("Z9 Control Center — Etichette Patch-Panel e Prese", "Stampa", "Indietro", "Nessuna voce nel registro cavi."),
    "pt": ("Z9 Control Center — Etiquetas Patch-Panel e Tomadas", "Imprimir", "Voltar", "Nenhum registro de cabo ainda."),
    "nl": ("Z9 Control Center — Patchpanel- & wanddooslabels", "Afdrukken", "Terug", "Nog geen kabelvermeldingen."),
    "pl": ("Z9 Control Center — Etykiety patchpanelu i gniazd", "Drukuj", "Wstecz", "Brak wpisów w książce kabli."),
    "ja": ("Z9 Control Center — パッチパネル & 壁コンセントラベル", "印刷", "戻る", "配線台帳にまだ項目がありません。"),
    "ko": ("Z9 Control Center — 패치 패널 및 벽면 잭 라벨", "인쇄", "뒤로", "케이블 북 항목이 아직 없습니다."),
    "bg": ("Z9 Control Center — Етикети за пач панели и стенни розетки", "Печат", "Назад", "Все още няма записи за кабели."),
    "cs": ("Z9 Control Center — Štítky patch panelů a zásuvek", "Tisk", "Zpět", "Zatím žádné záznamy kabelů."),
    "da": ("Z9 Control Center — Etiketter til patchpaneler og vægstik", "Udskriv", "Tilbage", "Ingen kabler registreret endnu."),
    "el": ("Z9 Control Center — Ετικέτες patch panel και πριζών", "Εκτύπωση", "Πίσω", "Δεν υπάρχουν ακόμη καταχωρίσεις καλωδίων."),
    "et": ("Z9 Control Center — Paneeli- ja seinapesade kaablisildid", "Prindi", "Tagasi", "Kaablikirjeid veel pole."),
    "ga": ("Z9 Control Center — Lipéid cáblaí do phainéil agus soicéid balla", "Priontáil", "Ar ais", "Níl aon iontráil cábla fós ann."),
    "hi": ("Z9 Control Center — पैच पैनल और वॉल जैक केबल लेबल", "प्रिंट करें", "वापस", "अभी कोई केबल प्रविष्टि नहीं है।"),
    "hu": ("Z9 Control Center — Patch panel és fali aljzat kábelcímkék", "Nyomtatás", "Vissza", "Még nincs kábelbejegyzés."),
    "is": ("Z9 Control Center — Merkimiðar fyrir tengibretti og veggtengla", "Prenta", "Til baka", "Engar kapalfærslur enn."),
    "lt": ("Z9 Control Center — Komutacinių skydų ir sieninių lizdų etiketės", "Spausdinti", "Atgal", "Kabelių įrašų dar nėra."),
    "lv": ("Z9 Control Center — Komutācijas paneļu un sienas ligzdu uzlīmes", "Drukāt", "Atpakaļ", "Vēl nav kabeļu ierakstu."),
    "mt": ("Z9 Control Center — Tikketti tal-kejbils għal patch panels u sokits", "Ipprintja", "Lura", "Għad m'hemmx kejbils irreġistrati."),
    "nb": ("Z9 Control Center — Etiketter for patchpaneler og veggkontakter", "Skriv ut", "Tilbake", "Ingen kabler registrert ennå."),
    "sk": ("Z9 Control Center — Štítky patch panelov a zásuviek", "Tlačiť", "Späť", "Zatiaľ žiadne záznamy káblov."),
    "sl": ("Z9 Control Center — Nalepke za priključne plošče in stenske vtičnice", "Natisni", "Nazaj", "Vnosov kablov še ni."),
    "sq": ("Z9 Control Center — Etiketa për patch panele dhe priza muri", "Printo", "Kthehu", "Ende nuk ka kabllo të regjistruara."),
    "sr": ("Z9 Control Center — Nalepnice za peč panele i zidne utičnice", "Štampaj", "Nazad", "Još nema unosa kablova."),
    "th": ("Z9 Control Center — ป้ายสายสำหรับแผงพักสายและเต้ารับผนัง", "พิมพ์", "กลับ", "ยังไม่มีรายการสายเคเบิล"),
    "uk": ("Z9 Control Center — Етикетки для патч-панелей і настінних розеток", "Друк", "Назад", "Записів про кабелі ще немає."),
    "ro": ("Z9 Control Center — Etichete de cablu pentru patch panel și prize de perete", "Tipărește", "Înapoi", "Nu există încă nicio înregistrare de cablu."),
    "hr": ("Z9 Control Center — Naljepnice kabela za patch panele i zidne utičnice", "Ispiši", "Natrag", "Još nema unosa kabela."),
    "tr": ("Z9 Control Center — Patch panel ve duvar prizi kablo etiketleri", "Yazdır", "Geri", "Henüz kablo kaydı yok."),
    "pt-br": ("Z9 Control Center — Etiquetas de cabo para patch panel e tomadas de parede", "Imprimir", "Voltar", "Ainda não há registros de cabos."),
    "id": ("Z9 Control Center — Label kabel patch panel dan soket dinding", "Cetak", "Kembali", "Belum ada entri kabel."),
    "fil": ("Z9 Control Center — Mga label ng kable para sa patch panel at saksakan sa dingding", "I-print", "Bumalik", "Wala pang nakatalang kable."),
    "zh-cn": ("Z9 Control Center — 配线架和墙面插座线缆标签", "打印", "返回", "还没有线缆记录。"),
    "zh-tw": ("Z9 Control Center — 配線架與牆面插座線纜標籤", "列印", "返回", "尚無線纜記錄。"),
    "ar": ("Z9 Control Center — ملصقات الكابلات للوحات التوصيل ومقابس الحائط", "طباعة", "رجوع", "لا توجد كابلات مسجّلة بعد."),
    "ur": ("Z9 Control Center — پیچ پینل اور دیوار کے ساکٹ کے کیبل لیبل", "پرنٹ کریں", "واپس", "ابھی کوئی کیبل درج نہیں ہے۔"),
}


def build_cable_book_labels_html(data_dir: Path, lang: str = "en", base_url: str = "http://localhost:8080", topology: dict[str, Any] | None = None) -> str:
    # A cable that is on the map too has the ID, the code and the ends from there.
    cables = [r for r in all_cables(topology or {}, read_book(data_dir)) if r["bookId"]]
    use_lang = (lang or "en").strip().lower()
    title_txt, print_txt, back_txt, empty_txt = _CABLE_LABELS_I18N.get(use_lang, _CABLE_LABELS_I18N["en"])
    cards = []
    for e in cables:
        cards.append(
            f"<div class='lbl'><div class='qr'>{qr_svg(base_url + e['open'], 72)}</div><div class='txt'><div class='id'>{html_lib.escape(e['cableId'])}</div>"
            f"<div class='top'><b>{html_lib.escape(e.get('wallJack') or '—')}</b>"
            f"<span>{html_lib.escape(e.get('cableType') or '')} {html_lib.escape(e.get('vlan') or '')}</span></div>"
            f"<div class='mid'>{html_lib.escape(e.get('patchPanel') or '')} / {html_lib.escape(e.get('patchPort') or '')}"
            f" → {html_lib.escape(e['srcName'])} {html_lib.escape(e['srcPort'].replace('—', ''))}</div>"
            f"<div class='bot'>{html_lib.escape(e.get('room') or '')} · {html_lib.escape(e['dstName'])}</div>"
            f"</div></div>"
        )
    body = "".join(cards) or f"<p>{html_lib.escape(empty_txt)}</p>"
    return f"""<!doctype html>
<html {html_lang(use_lang)}><head><meta charset="utf-8"><title>{html_lib.escape(title_txt)}</title>
<style>
body{{font-family:system-ui,Segoe UI,sans-serif;margin:18px;color:#0f172a}}
.head{{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:14px;flex-wrap:wrap}}
.acts{{display:flex;gap:8px}}
.btn{{padding:6px 14px;cursor:pointer;border:1px solid #cbd5e1;border-radius:7px;background:#f8fafc;color:#0f172a;font-weight:600;text-decoration:none;font-size:13px}}
.btn.pri{{background:#0284c7;border-color:#0284c7;color:#fff}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}
.lbl{{border:1.5px dashed #334155;border-radius:6px;padding:8px 10px;page-break-inside:avoid;display:flex;gap:8px;align-items:center}}
.qr{{flex-shrink:0;line-height:0}}
.txt{{min-width:0;flex:1;overflow-wrap:anywhere}}
.id{{font-weight:800;font-size:12px;color:#0284c7}}
.top{{display:flex;justify-content:space-between;font-size:13px;margin-bottom:3px}}
.mid{{font-family:ui-monospace,Consolas,monospace;font-size:11px;color:#1e293b}}
.bot{{font-size:10.5px;color:#475569;margin-top:3px}}
@media print{{.no-print{{display:none}}}}
</style></head><body>
<div class="head"><h2 style="margin:0">🔌 {html_lib.escape(title_txt)}</h2>
<div class="acts no-print">
  <button class="btn" onclick="if(window.opener){{window.close();}}else if(history.length>1){{history.back();}}else{{location.href='/';}}">← {html_lib.escape(back_txt)}</button>
  <button class="btn pri" onclick="window.print()">🖨️ {html_lib.escape(print_txt)}</button>
</div></div>
<div class="grid">{body}</div>
</body></html>"""


def route_v45_cable_list(req: Any) -> None:
    req.send(200, list_cable_book(req.data_dir, req.topology_path()))


def route_v45_cable_labels(req: Any) -> None:
    clang = req.query("lang", "").strip()[:8]
    raw_html = build_cable_book_labels_html(req.data_dir, lang=clang, base_url=page_address(req), topology=req.topology()).encode("utf-8")
    req.send_bytes(200, "text/html; charset=utf-8", raw_html)


def route_v45_cable_save(req: Any) -> None:
    req.send(200, save_cable_entry(req.data_dir, req.body(), req.actor()))


def route_v45_cable_delete(req: Any) -> None:
    req.send(200, delete_cable_entry(req.data_dir, str(req.body().get("id") or ""), req.actor()))


# HTTP routes (modules/core/z9_router.py)
ROUTES = [
    ("GET", "/api/v45/cable-book", route_v45_cable_list, None),
    ("GET", "/api/v45/cable-book/labels", route_v45_cable_labels, None),
    ("POST", "/api/v45/cable-book", route_v45_cable_save, None),
    ("POST", "/api/v45/cable-book/delete", route_v45_cable_delete, None),
]
