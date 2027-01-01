/* Z9 Control Center — The frame of the page of a host without an agent (TrueNAS, Proxmox VE): tiles, cards that can be hidden, long lists in pages, customer, site and notes. */
(() => {
  "use strict";

  const { t, esc, ico, toast } = window.Z9Core;
  const { S, custOptions, hasRmmPerm, probeCustomer, renderRmmTabView } = window.Z9RmmStore;
  const { epBar, pctLvl } = window.Z9RmmFacts;

  const PAGE = 10;
  const hiddenCards = (key) => {
    try { const ids = JSON.parse(localStorage.getItem(key) || "[]"); return new Set(Array.isArray(ids) ? ids : []); } catch (_) { return new Set(); }
  };

  // The long lists of the host that is open: only the list whose page is turned is drawn again.
  let lists = {}, turned = { host: "", at: {} };

  function listHtml(key) {
    const { rows, wrap, none } = lists[key];
    if (!rows.length) return none;
    const pages = Math.ceil(rows.length / PAGE), all = turned.at[key] === 0;
    const at = Math.min(pages, turned.at[key] || 1);
    const pager = pages < 2 ? "" : `<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:8px;font-size:11.5px">
        <div style="display:flex;align-items:center;gap:6px">${all ? "" : `<button type="button" class="btn xs" data-host-turn="${key}:${at - 1}" ${at <= 1 ? "disabled" : ""}>◀</button>
          <span class="hint" style="margin:0">${esc(t("commonSvcPage", "Page"))} ${at} / ${pages} (${rows.length})</span>
          <button type="button" class="btn xs" data-host-turn="${key}:${at + 1}" ${at >= pages ? "disabled" : ""}>▶</button>`}</div>
        <button type="button" class="btn xs" data-host-turn="${key}:${all ? 1 : 0}">${esc(all ? t("commonSvcPaginate", "10 / page") : t("commonSvcShowAll", "Show All"))}</button>
      </div>`;
    return wrap((all ? rows : rows.slice((at - 1) * PAGE, at * PAGE)).join("")) + pager;
  }

  // Before the lists of a page are made.
  function start(hostId) {
    if (turned.host !== hostId) turned = { host: hostId, at: {} };
    lists = {};
  }
  const list = (key, loaded, rows, none, wrap = (x) => x) => {
    lists[key] = { rows, wrap, none: none ? `<div class="hint">${esc(loaded ? none : t("loading", "Loading…"))}</div>` : "" };
    return `<div data-host-list="${key}" style="min-width:0">${listHtml(key)}</div>`;
  };

  const fmtBytes = (b) => {
    const n = Number(b || 0);
    if (!n) return "—";
    const u = ["B", "KB", "MB", "GB", "TB", "PB"];
    let i = 0, v = n;
    while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
    return `${v >= 100 ? v.toFixed(0) : v.toFixed(1)} ${u[i]}`;
  };
  const fmtUptime = (sec) => {
    const s = Number(sec || 0);
    if (!s) return "—";
    const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
    return d > 0 ? `${d}d ${h}h` : `${h}h ${m}m`;
  };
  const time = (v) => (v ? esc(window.Z9I18n?.formatTs?.(v) || String(v)) : "—");

  const row = (lbl, val) => `<div style="display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid var(--border)"><span class="hint" style="margin:0">${esc(lbl)}</span><span style="text-align:end;min-width:0;overflow-wrap:anywhere">${val}</span></div>`;
  const tile = (lbl, val, sub, lvl, pct) => `<div class="ep-tile ${lvl || ""}"><div class="ep-tile-l" title="${esc(lbl)}">${esc(lbl)}</div><div class="ep-tile-v">${val}</div>${pct != null ? epBar(pct) : ""}${sub ? `<div class="ep-tile-s" title="${esc(sub)}">${esc(sub)}</div>` : ""}</div>`;
  const pctTile = (lbl, pct, sub) => tile(lbl, pct != null ? `${Math.round(pct)}%` : "—", sub, pct != null ? pctLvl(pct) : "", pct);

  // A storage pool: its name, how it is, and how full.
  const pool = (name, state, good, usedPct, text, more) => `
      <div style="padding:7px 9px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:6px">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
          <span style="min-width:0;overflow-wrap:anywhere">${name}</span>
          <span class="v24-pill ${good ? "ok" : "err"}">${esc(state)}</span>
        </div>
        <div style="height:6px;background:var(--border);border-radius:999px;overflow:hidden;margin:6px 0">
          <div style="height:100%;width:${Math.min(100, Number(usedPct || 0))}%;background:${usedPct >= 85 ? "var(--red)" : (usedPct >= 75 ? "var(--amber)" : "var(--accent)")}"></div>
        </div>
        <div class="hint" style="margin:0;font-size:11px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap"><span>${text}</span>${more ? `<span>${more}</span>` : ""}</div>
      </div>`;

  // One line that ends in "…" where it is too long: the whole text is in the tooltip.
  const cell = (text, more, tip) => `<td style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(tip || "")}">${text}${more ? `<div class="hint" style="margin:0;font-size:10px;overflow:hidden;text-overflow:ellipsis">${esc(more)}</div>` : ""}</td>`;
  const alertRow = (cls, level, text) => `<div style="padding:5px 0;border-bottom:1px solid var(--border);font-size:12px;display:flex;align-items:flex-start;gap:8px">
        <span class="v24-pill ${cls}" style="font-size:10px;flex-shrink:0">${esc(level)}</span>
        <span style="white-space:pre-line;min-width:0;overflow-wrap:anywhere">${esc(text)}</span>
      </div>`;

  const notesHtml = (h) => (hasRmmPerm("rmm_agent_admin") ? `
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin:8px 0"><span>${esc(t("commonCustomer", "Customer"))}</span><select id="rmm-host-cust">${custOptions(h.customerId || "")}</select></label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("commonSite", "Site"))}</span><select id="rmm-host-site"></select></label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("commonProbeNotes", "Notes"))}</span><textarea id="rmm-host-notes" rows="4" maxlength="4000" placeholder="${esc(t("probePageNotesPh", "e.g. rack position, spare drives, maintenance window"))}" style="resize:vertical">${esc(h.notes || "")}</textarea></label>
            <button type="button" class="btn primary" id="rmm-host-save" style="justify-self:start;align-self:flex-start">${ico("save", 12)} ${esc(t("probePageSave", "Save"))}</button>` : `
            ${row(t("commonCustomer", "Customer"), esc(probeCustomer(h) || "—"))}
            ${row(t("commonSite", "Site"), esc(h.siteName || "—"))}
            <div style="white-space:pre-wrap;margin-top:8px">${esc(h.notes || "")}</div>`);

  // look: { icon, brand, version, group, tiles, cards: [[key, icon, title, count, html]…], seen, error, hiddenKey, editable }
  function pageHtml(h, look) {
    const hidden = hiddenCards(look.hiddenKey);
    const cards = [...look.cards, ["notes", "map", t("probePageCustSiteNotes", "Customer, site and notes"), "", notesHtml(h)]];
    const cardHtml = ([key, icon, title, count, body]) => `<div class="ep-sec" data-host-card="${key}" ${hidden.has(key) ? 'style="display:none"' : ""}>
            <div class="ep-sec-h">${ico(icon, 14)} ${esc(title)} ${count}</div>
            ${body}
          </div>`;
    return `
      <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="rmm-host-back">← ${esc(t("epPageBack", "All endpoints"))}</button>
      </div>
      <div class="settings-card ep-page" style="margin:0;gap:14px">
        <div class="ep-head">
          <div class="ep-osicon" title="${esc(look.brand)}">${ico(look.icon, 28)}</div>
          <div class="ep-id">
            <h2>
              ${esc(h.title)}
              <span class="v24-pill ${h.online ? "ok" : "err"}" style="font-size:11px">${esc(h.online ? t("commonOnlineLbl", "Online") : t("commonOfflineLbl", "Offline"))}</span>
              <span class="badge" style="font-size:10px;border-color:var(--accent);color:var(--accent)">${esc(look.brand)}</span>
              ${look.version ? `<span class="badge" style="font-size:10px">${esc(look.version)}</span>` : ""}
            </h2>
            <div class="hint" style="margin:4px 0 0"><code>${esc(h.host)}</code>${look.group ? ` · ${esc(look.group)}` : ""}${probeCustomer(h) ? ` · ${esc(probeCustomer(h))}` : ""}${h.siteName ? ` · ${esc(h.siteName)}` : ""} · ${esc(t("probePageColSeen", "Last checked"))} ${time(look.seen)}</div>
            ${look.error ? `<div class="hint" style="margin:2px 0 0;color:var(--red)">⚠ ${esc(look.error)}</div>` : ""}
          </div>
          <div class="ep-actions">
            <button type="button" class="btn xs" id="rmm-host-refresh">${ico("refresh", 12)} ${esc(t("commonRefreshBtn", "Refresh"))}</button>
            <details class="ep-more">
              <summary class="btn xs">${ico("layers", 12)} ${esc(t("cardVisCustomizeCards", "Cards"))} ▾</summary>
              <div class="ep-more-menu">
                ${cards.map(([key, , title]) => `<label class="check-row" style="margin:0;padding:3px 4px;font-size:12px"><input type="checkbox" data-host-show="${key}" ${hidden.has(key) ? "" : "checked"} /> ${esc(title)}</label>`).join("")}
                <button type="button" class="btn xs" id="rmm-host-show-all">${esc(t("cardVisShowAllCards", "Show All"))}</button>
              </div>
            </details>
            ${hasRmmPerm("rmm_agent_admin") && look.editable ? `
            <button type="button" class="btn xs" id="rmm-host-edit">${esc(t("commonRoleEdit", "Edit"))}</button>
            <button type="button" class="btn xs danger" id="rmm-host-del">${esc(t("deleteBtn", "Delete"))}</button>` : ""}
          </div>
        </div>

        <div class="ep-health">${look.tiles}</div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:12px;align-items:start">
          ${cards.slice(0, -2).map(cardHtml).join("")}
          <div class="ep-col">${cards.slice(-2).map(cardHtml).join("")}</div>
        </div>
      </div>`;
  }

  // does: { hiddenKey, refresh(), edit(), remove(), save({ customerId, siteName, notes }) }. What fails is shown as a message.
  function wirePage(view, h, does) {
    const on = (id, fn) => view.querySelector(id)?.addEventListener("click", async () => {
      try { await fn(); } catch (e) { toast(e.message, "err"); }
    });
    on("#rmm-host-back", () => { S.truenasId = ""; S.proxmoxId = ""; renderRmmTabView(true); });
    on("#rmm-host-refresh", does.refresh);
    on("#rmm-host-edit", does.edit);
    on("#rmm-host-del", does.remove);
    on("#rmm-host-save", () => does.save({
      customerId: view.querySelector("#rmm-host-cust").value,
      siteName: String(view.querySelector("#rmm-host-site").value || "").trim(),
      notes: view.querySelector("#rmm-host-notes").value,
    }));
    view.querySelectorAll("[data-host-list]").forEach((box) => box.addEventListener("click", (ev) => {
      const to = ev.target.closest("[data-host-turn]")?.dataset.hostTurn.split(":");
      if (!to) return;
      turned.at[to[0]] = Number(to[1]);
      box.innerHTML = listHtml(to[0]);
    }));
    const boxes = [...view.querySelectorAll("[data-host-show]")];
    const keepCards = () => {
      try { localStorage.setItem(does.hiddenKey, JSON.stringify(boxes.filter((b) => !b.checked).map((b) => b.dataset.hostShow))); } catch (_) {}
      boxes.forEach((b) => { view.querySelector(`[data-host-card="${b.dataset.hostShow}"]`).style.display = b.checked ? "" : "none"; });
    };
    boxes.forEach((b) => b.addEventListener("change", keepCards));
    on("#rmm-host-show-all", () => { boxes.forEach((b) => { b.checked = true; }); keepCards(); });
    window.Z9Sites?.mountPicker(view.querySelector("#rmm-host-site"), h.siteName || "", null, [
      ...S.customers.flatMap((c) => c.sites || []),
      ...S.agents.map((a) => a.site),
    ]);
  }

  window.Z9RmmHostPage = { alertRow, cell, fmtBytes, fmtUptime, list, pageHtml, pctTile, pool, row, start, tile, time, wirePage };
})();
