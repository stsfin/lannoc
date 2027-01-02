/* Z9 Control Center — The window with what is written down about one cable: ID, wall jack, patch panel, room and type. */
(() => {
  "use strict";

  const { t, esc, press, postJson, openModal, toast } = window.Z9Core;
  const ID = "z9-cable-window";
  const TYPES = ["Cat5e", "Cat6", "Cat6A", "Cat7", "Cat8", "SFP+ DAC", "OM3", "OM4", "OS2"];
  const port = (v) => (!v || v === "—" ? "" : v);
  const ends = (r) => `${r.srcName} ${port(r.srcPort)} ↔ ${r.dstName} ${port(r.dstPort)}`.replace(/\s+/g, " ").trim();

  // row: a cable of /api/v39/port-matrix, or null for a new one. rows: all of them. done: after it was saved.
  function open(row, rows, done) {
    const r = row || { cableId: "", ownId: false, linkId: "", bookId: "", patchPanel: "PP-01" };
    const onMap = Boolean(r.linkId);
    const nodes = (window.Z9App?.getData?.().nodes || []).slice().sort((a, b) => String(a.label || a.id).localeCompare(String(b.label || b.id)));
    const field = (key, label, value, more = "") => `<div class="field" style="margin:0"><label for="cable-${key}">${esc(label)}</label><input id="cable-${key}" data-cable="${key}" type="text" maxlength="40" value="${esc(value || "")}" ${more} /></div>`;
    const grid = (html) => `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px">${html}</div>`;
    const free = rows.filter((x) => x.linkId && (!x.bookId || x.bookId === r.bookId));
    const win = openModal(ID, `🔌 ${esc(row ? t("devRunbookCableTypeLbl", "Cable") : t("cableAdd", "New cable"))}`, `
      ${onMap ? `<p class="hint" style="margin:0" data-i18n-skip>${esc(ends(r))}</p>` : ""}
      ${grid(field("cableId", t("cableIdLbl", "Cable ID"), r.ownId ? r.cableId : "", `placeholder="${esc(r.cableId)}"`)
        + `<div class="field" style="margin:0"><label for="cable-linkId">${esc(t("cableOnMap", "Cable on the map"))}</label><select id="cable-linkId" data-cable="linkId" ${onMap && !r.bookId ? "disabled" : ""} data-i18n-skip>
          <option value="">${esc(t("cableFindAuto", "Found by itself, by ID or switch port"))}</option><option value="none" ${r.apart ? "selected" : ""}>${esc(t("fzNotOnMap", "Not on the map"))}</option>
          ${free.map((x) => `<option value="${esc(x.linkId)}" ${x.linkId === r.linkId ? "selected" : ""}>${esc(`${ends(x)} (${x.cableId})`)}</option>`).join("")}</select></div>`)}
      ${onMap ? "" : grid(field("switchName", t("clientNetSwitch", "Switch"), r.srcName, 'list="cable-nodes"') + field("switchPort", t("cableSwitchPortLbl", "Switch Port"), port(r.srcPort)) + field("device", t("cableDeviceLbl", "Device"), r.dstName, 'list="cable-nodes"'))}
      <datalist id="cable-nodes">${nodes.map((n) => `<option value="${esc(n.label || n.id)}"></option>`).join("")}</datalist>
      ${grid(field("wallJack", t("cableWallJackLbl", "Wall Jack"), r.wallJack) + field("room", t("devTableColRoom", "Room"), r.room) + field("patchPanel", t("cablePatchPanelLbl", "Patch Panel"), r.patchPanel) + field("patchPort", t("devRunbookPatchPortLbl", "Patch Port"), r.patchPort))}
      ${grid(field("cableType", t("epOverUpcColType", "Type"), r.cableType, 'list="cable-types"') + field("color", t("cpColor", "Color"), r.color) + (onMap ? "" : field("vlan", "VLAN", r.vlan)) + field("note", t("commonProbeNotes", "Notes"), r.note, 'maxlength="160"'))}
      <datalist id="cable-types">${TYPES.map((x) => `<option value="${x}"></option>`).join("")}</datalist>
      <div><button type="button" class="btn primary" data-save>${esc(t("commonSave", "Save"))}</button></div>`);
    win.style.zIndex = 10020; // also above the window of the CMDB
    const value = (key) => win.querySelector(`[data-cable="${key}"]`)?.value.trim();

    press(win.querySelector("[data-save]"), async () => {
      const told = Object.fromEntries(["wallJack", "room", "patchPanel", "patchPort", "cableType", "color", "note"].map((k) => [k, value(k)]));
      const changed = Object.entries(told).some(([k, v]) => v !== (r[k] || "")) || (!onMap || value("linkId") !== r.linkId);
      let key = `cable:${r.linkId || r.bookId}`;
      if (changed) {
        const dst = value("device"), same = nodes.filter((n) => (n.label || n.id) === dst);
        const keeps = r.ownId && r.bookId && !(r.mapId && value("linkId") !== r.linkId); // taken off a cable of the map, its ID stays there
        const { entry } = await postJson("/api/v45/cable-book", {
          ...told, id: r.bookId, cableId: keeps ? r.cableId : "", linkId: value("linkId"), vlan: value("vlan") ?? r.vlan,
          // A cable of the map has its ends there. They are written down too, for the day it is taken off the map.
          switchName: onMap ? r.srcName : value("switchName"), switchPort: onMap ? port(r.srcPort) : value("switchPort"),
          nodeId: onMap ? r.dstId : same.length === 1 ? same[0].id : dst && dst === r.dstName ? r.dstId : "", deviceLabel: onMap ? r.dstName : dst,
        });
        key = `cable:${entry.id}`;
        r.bookId = entry.id; // a second try, after an ID that is taken, changes this entry and makes no other
      }
      if (value("cableId") !== (r.ownId ? r.cableId : "")) await postJson("/api/cmdb/item/id", { key, id: value("cableId") });
      win.classList.remove("open");
      toast(t("commonSaved", "Saved"), "ok");
      await done();
    });
  }

  window.Z9CableForm = { open };
})();
