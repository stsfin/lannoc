/* Z9 Control Center — The CMDB: the list of all items. The page of one item is z9-cmdb-item.js. */
(() => {
  "use strict";

  const { t, esc, ico, press, fetchJson, subpages, tellSubpage } = window.Z9Core;
  const Kinds = window.Z9CmdbKinds;
  const PER_PAGE = 50;
  let at = ""; // the item that is shown, or "" for the list
  let show = "", words = "", page = 1, sort = { key: "name", dir: 1 };

  let advise = false; // to use an external database
  let there = new Set(["device", "endpoint", "rack", "cable"]); // the kinds that have items

  const names = (others) => others.map((x) => x.name).join(", ");
  const faultText = (f) => ({
    double_id: () => t("cmdbDoubleId", "The ID {id} is also on: {names}", { id: f.value, names: names(f.others) }),
    double_serial: () => t("cmdbDoubleSerial", "The serial number {serial} is also on: {names}", { serial: f.value, names: names(f.others) }),
    serial_differs: () => t("cmdbSerialDiffers", "The map has serial number {a}, and the endpoint reports {b}.", { a: f.map, b: f.endpoint }),
    gone: () => f.need ? t("cmdbNeedGone", "It needs {name}, which is no longer there.", { name: f.name }) : t("cmdbGone", "It refers to {name}, which is no longer on the map.", { name: f.name }),
    off_map: () => t("cmdbOffMap", "It is no longer on the map or in RMM. Set its stage to retired or disposed of, or delete it here."),
  }[f.kind]?.() || f.kind);
  const isOnline = (on) => (on === null || on === undefined ? "" : `<span class="v24-pill ${on ? "ok" : "err"}">${esc(on ? t("commonOnlineLbl", "Online") : t("commonOfflineLbl", "Offline"))}</span>`);

  // Stage and owner have a column once an item has them.
  const COLUMNS = (items) => [["id", "ID"], ["name", t("commonAppsColName", "Name")], ["about", t("probePageDetails", "Details")], ["place", t("epOverLocation", "Location")], ["serial", t("epOverSerial", "Serial number")], ["online", t("devTableColStatus", "Status")],
    ...[["stage", t("cmdbStage", "Lifecycle stage")], ["owner", t("cmdbOwner", "Owner")]].filter(([key]) => items.some((i) => i[key]))];
  const inOrder = (a, b) => String(a[sort.key] ?? "").localeCompare(String(b[sort.key] ?? ""), undefined, { numeric: true, sensitivity: "base" }) * sort.dir;
  const text = (i) => [i.id, ...(i.otherIds || []), i.name, i.about, i.place, i.serial, i.category, i.hostname, i.owner, i.technical, i.team, Kinds.STAGES()[i.stage], Kinds.of(i.kind)[1], ...(i.ips || []), ...(i.macs || [])].join(" ").toLowerCase();
  const FILTERS = { faults: (i) => i.faults.length > 0, auto: (i) => !i.ownId };

  function row(i, columns) {
    const has = (key) => columns.some(([x]) => x === key);
    return `<tr data-item="${esc(i.key)}">
      <td style="white-space:nowrap"><code ${i.ownId ? "" : `style="opacity:.7" title="${esc(t("cmdbAutoId", "Automatic ID"))}"`}>${esc(i.id)}</code></td>
      <td style="min-width:170px"><button type="button" data-open-item data-i18n-skip style="all:unset;cursor:pointer;font-weight:600"><span style="display:inline-flex;gap:6px;align-items:center">${ico(Kinds.of(i.kind)[0], 14)} ${esc(i.name)}</span></button>
        ${i.faults.length ? ` <span title="${esc(i.faults.map(faultText).join("\n"))}" style="color:var(--amber);display:inline-flex;vertical-align:middle">${ico("alert", 14)}</span>` : ""}</td>
      <td data-i18n-skip>${esc(i.about)}</td><td data-i18n-skip>${esc(i.place || "—")}</td><td data-i18n-skip>${i.serial ? `<code>${esc(i.serial)}</code>` : "—"}</td><td>${isOnline(i.online) || "—"}</td>
      ${has("stage") ? `<td>${esc(Kinds.STAGES()[i.stage] || "—")}</td>` : ""}${has("owner") ? `<td data-i18n-skip>${esc(i.owner || "—")}</td>` : ""}</tr>`;
  }

  function list(box, items, again) {
    const kinds = Kinds.all(), columns = COLUMNS(items), q = words.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const fits = (i) => !show || (FILTERS[show] ? FILTERS[show](i) : i.kind === show);
    const rows = items.filter((i) => fits(i) && q.every((w) => text(i).includes(w))).sort(inOrder);
    const pages = Math.max(1, Math.ceil(rows.length / PER_PAGE));
    page = Math.min(page, pages);
    const chip = (id, label, icon) => {
      const n = id ? items.filter(FILTERS[id] || ((i) => i.kind === id)).length : items.length;
      return n || !id ? `<button type="button" class="btn xs ${show === id ? "primary" : ""}" data-show="${id}" aria-pressed="${show === id}">${icon ? `${ico(icon, 13)} ` : ""}${esc(label)} <b>${n}</b></button>` : "";
    };
    box.innerHTML = `<div style="display:flex;flex-direction:column;gap:10px">${advise ? window.Z9DatabaseAdvice.html() : ""}
      <p class="hint" style="margin:0">${esc(t("cmdbHint", "Devices, endpoints, racks and cables that Z9 knows, and the applications, services and other items that you add. Click one to see its owner, what it needs, what depends on it and its history."))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">${chip("", t("epListFltAll", "All"))}${Object.entries(kinds).map(([id, [icon, name]]) => chip(id, name, icon)).join("")}
        <span style="flex:1"></span>${chip("faults", t("cmdbFaults", "To check"), "alert")}${chip("auto", t("cmdbNoOwnId", "Without an ID of their own"), "tag")}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center"><input type="search" data-find value="${esc(words)}" placeholder="${esc(t("cmdbFind", "Search ID, name, serial number, address or port…"))}" style="flex:1;min-width:200px;max-width:460px" />
        <button type="button" class="btn xs primary z9-edit-cmdb" data-new-item>${ico("plus", 13)} ${esc(t("cmdbNew", "New item"))}</button><button type="button" class="btn xs z9-edit-cmdb" data-types>${ico("sliders", 13)} ${esc(t("cmdbTypes", "Types of your own"))}</button></div>
      ${rows.length ? `<div class="table-card" style="overflow-x:auto;margin:0"><table class="inv-table">
        <thead><tr>${columns.map(([key, label]) => `<th aria-sort="${key !== sort.key ? "none" : sort.dir > 0 ? "ascending" : "descending"}"><button type="button" data-sort="${key}" style="all:unset;cursor:pointer;white-space:nowrap">${esc(label)}${key === sort.key ? (sort.dir > 0 ? " ▲" : " ▼") : ""}</button></th>`).join("")}</tr></thead>
        <tbody>${rows.slice((page - 1) * PER_PAGE, page * PER_PAGE).map((i) => row(i, columns)).join("")}</tbody></table></div>` : `<div class="hint">${esc(t("navNothing", "Nothing found."))}</div>`}
      ${pages > 1 ? `<div style="display:flex;gap:8px;align-items:center;justify-content:flex-end"><button type="button" class="btn xs" data-page="-1" ${page === 1 ? "disabled" : ""} aria-label="◀">◀</button>
        <span class="hint" style="margin:0">${esc(t("slogHistPage", "Page {p} of {n}", { p: page, n: pages }))}</span><button type="button" class="btn xs" data-page="1" ${page === pages ? "disabled" : ""} aria-label="▶">▶</button></div>` : ""}
    </div>`;
    const redraw = () => list(box, items, again);
    const on = (sel, run) => box.querySelectorAll(sel).forEach((el) => el.addEventListener("click", () => run(el)));
    window.Z9DatabaseAdvice.bind(box);
    on("[data-show]", (b) => { show = b.dataset.show; page = 1; redraw(); tellSubpage(); });
    press(box.querySelector("[data-new-item]"), () => window.Z9CmdbForms.item({ kind: Kinds.made()[show] ? show : "application" }, (key) => { at = key; return again(); }));
    on("[data-types]", () => window.Z9CmdbForms.types((id) => items.filter((i) => i.kind === id).length, again));
    on("[data-sort]", (b) => { const key = b.dataset.sort; sort = { key, dir: key === sort.key ? -sort.dir : 1 }; redraw(); });
    on("[data-page]", (b) => { page += Number(b.dataset.page); redraw(); });
    on("tr[data-item]", (tr) => { if (!String(getSelection())) { at = tr.dataset.item; again(); } });
    box.querySelector("[data-find]").addEventListener("input", (e) => {
      const caret = e.target.selectionStart;
      words = e.target.value; page = 1;
      redraw();
      const field = box.querySelector("[data-find]");
      field.focus();
      field.setSelectionRange(caret, caret);
    });
  }

  async function render(box, again) {
    const goTo = (ref) => { at = ref; again(); };
    if (at) {
      const wanted = at;
      let d = null;
      try { d = await fetchJson(`/api/cmdb/item?ref=${encodeURIComponent(at)}`); } catch (e) {
        at = ""; // the way back is the list, with the reason above it
        window.Z9Core.toast(window.Z9Core.trMsg(e.message), "err");
      }
      if (d) {
        Kinds.setTypes(d.types);
        if (at === wanted) window.Z9CmdbItem.draw(box, d, goTo, again);
        return;
      }
    }
    const { items, types, adviseDatabase } = await fetchJson("/api/cmdb/items");
    Kinds.setTypes(types);
    there = new Set(items.map((i) => i.kind));
    if (show && !FILTERS[show] && !there.has(show)) show = "";
    advise = adviseDatabase;
    list(box, items, again);
    tellSubpage();
  }

  // The entries below the page in the sidebar.
  subpages.cmdb = {
    list: () => [{ id: "", label: t("cmdbAll", "All items") }, ...Object.entries(Kinds.all()).filter(([id]) => there.has(id)).map(([id, [, label]]) => ({ id, label }))],
    current: () => show,
    open: (id) => { show = id; page = 1; document.getElementById("tab-cmdb").click(); },
  };

  window.Z9CmdbList = { render, openAt: (ref) => { at = ref; }, faultText, isOnline };
})();
