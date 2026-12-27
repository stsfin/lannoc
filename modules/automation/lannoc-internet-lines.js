/* Z9 Control Center — Several internet lines: the card with the lines that are checked each minute, and their state on Stats. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, fetchJson, postJson, authHeaders, newSettingsCard, ensureCardStyles, drawCard, loadOrSay, keepCard } = window.LanMapCore;

  const URL_LINES = "/api/v55/multi-wan";
  const MAX_LINES = 12;  // like the server
  const mwRole = (role) => ({ primary: t("mwPrimary", "Primary"), backup: t("mwBackup", "Backup line"), "active-active": t("mwActive", "Active-active"), "lte-5g": "LTE / 5G" }[role] || role);

  // One line in the settings card. The server gives a new one its id.
  function lineRow(isp) {
    const row = document.createElement("div");
    row.className = "v55-isp-row";
    row.dataset.id = isp.id || "";
    row.dataset.port = isp.probePort || 443;
    row.dataset.bandwidth = isp.bandwidth || "";
    row.style.cssText = "display:grid;grid-template-columns:1.1fr .9fr .8fr .9fr .9fr .6fr auto;gap:6px;align-items:center;padding:6px;border:1px solid var(--border);border-radius:8px;background:var(--surface)";
    row.innerHTML = `
      <input type="text" maxlength="80" class="v55-isp-name" value="${esc(isp.name || "")}" placeholder="${esc(t("colName", "Name"))}" />
      <input type="text" maxlength="80" class="v55-isp-carrier" value="${esc(isp.carrier || "")}" placeholder="${esc(t("mwCarrier", "Provider"))}" />
      <select class="v55-isp-role">${["primary", "backup", "active-active", "lte-5g"].map((r) => `<option value="${r}" ${isp.role === r ? "selected" : ""}>${esc(mwRole(r))}</option>`).join("")}</select>
      <input type="text" maxlength="80" class="v55-isp-host" value="${esc(isp.probeHost || "")}" placeholder="${esc(t("mwHost", "Address to check"))}" />
      <input type="text" maxlength="80" class="v55-isp-bind" value="${esc(isp.sourceBind || "")}" placeholder="${esc(t("mwBindPh", "Source IP / iface"))}" />
      <input type="text" maxlength="80" class="v55-isp-site" value="${esc(isp.site || "")}" placeholder="${esc(t("siteLabel", "Site"))}" />
      <button type="button" class="btn xs danger v55-isp-del" title="${esc(t("deleteBtn", "Delete"))}">✕</button>
    `;
    return row;
  }

  const readRow = (row) => {
    const val = (name) => row.querySelector(`.v55-isp-${name}`).value.trim();
    return {
      id: row.dataset.id, name: val("name"), carrier: val("carrier"), role: val("role"), probeHost: val("host"),
      probePort: Number(row.dataset.port), sourceBind: val("bind"), site: val("site"), bandwidth: row.dataset.bandwidth,
    };
  };

  async function mountCard(fresh) {
    const card = newSettingsCard("v55-multiwan-card", "network");
    if (!card) return;
    const title = `${ico("globe", 16)}${esc(t("v55MwTitle", "Dual / Multi-ISP Redundant WAN"))}`;
    const cfg = (await loadOrSay(card, title, URL_LINES, mountCard))?.config;
    if (!cfg) return;
    const rows = () => [...card.querySelectorAll(".v55-isp-row")];
    const lines = fresh !== true && card.dataset.edited ? rows().map(readRow) : cfg.isps;  // what is typed and not saved stays

    drawCard(card, `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px">
          <h3 style="margin:0;display:inline-flex;align-items:center">${title}</h3>
          ${cfg.failoverActive ? `<span class="badge" style="background:#ef4444;color:#fff">${esc(t("mwFailover", "Failover active"))}</span>` : `<span class="badge">${cfg.isps.length} ISP</span>`}
        </div>
        <label class="check-row"><input type="checkbox" id="v55-mw-en" ${cfg.enabled ? "checked" : ""}/> ${esc(t("v53PlugEnable", "Enable"))}</label>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v55MwHint", "Monitor 2+ WAN/ISP uplinks independently (Primary, Backup, Active-Active, or LTE/5G failover) with per-carrier latency, jitter, packet loss, and SLA tracking."))}</p>
      <p class="hint" style="margin-bottom:8px">${esc(t("mwSourceHint", "Checked once a minute while this is on. To send the checks of a line through that line, enter the IP address that this server has on it, or on Linux the name of the network interface. Without a source they leave by the current route of this server, so use an address that only answers through that line, such as the provider's gateway."))}</p>
      <div id="v55-isp-list" style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px"></div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <label class="check-row" style="flex-basis:100%"><input type="checkbox" id="v55-mw-alert" ${cfg.failoverAlert !== false ? "checked" : ""}/> ${esc(t("mwAlert", "Alert when a line goes down or comes back"))}</label>
        <button type="button" class="btn xs" id="v55-mw-add">+ ${esc(t("v55MwAddBtn", "Add ISP"))}</button>
        <button type="button" class="btn xs primary" id="v55-mw-save">${ico("save", 13)}${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn xs" id="v55-mw-probe">${ico("activity", 13)}${esc(t("v55MwProbeBtn", "Probe ISPs Now"))}</button>
        <span id="v55-mw-msg" class="hint" style="font-size:11.5px"></span>
      </div>
    `, fresh);

    const list = card.querySelector("#v55-isp-list");
    const add = card.querySelector("#v55-mw-add");
    const countLines = () => {
      const n = rows().length;
      list.querySelector(".hint")?.remove();
      if (!n) list.innerHTML = `<div class="hint">${esc(t("v55MwEmpty", "No ISP uplinks configured yet. Click + Add ISP to add Primary & Backup carriers."))}</div>`;
      add.disabled = n >= MAX_LINES;
    };
    lines.forEach((isp) => list.appendChild(lineRow(isp)));
    countLines();
    if (fresh === true) delete card.dataset.edited;
    list.addEventListener("input", () => { card.dataset.edited = "1"; });
    list.addEventListener("click", (e) => {
      const del = e.target.closest(".v55-isp-del");
      if (!del) return;
      del.closest(".v55-isp-row").remove();
      card.dataset.edited = "1";
      countLines();
    });
    add.addEventListener("click", () => {
      const n = rows().length;
      list.appendChild(lineRow({ role: n ? "backup" : "primary", probeHost: n ? "8.8.8.8" : "1.1.1.1" }));
      card.dataset.edited = "1";
      countLines();
    });

    const msg = (text) => { const el = card.querySelector("#v55-mw-msg"); if (el) el.textContent = text; };
    const save = () => postJson(`${URL_LINES}/config`, {
      enabled: card.querySelector("#v55-mw-en").checked,
      failoverAlert: card.querySelector("#v55-mw-alert").checked,
      isps: rows().map(readRow),
    }, authHeaders());
    // work() after saving; then the card is drawn anew, because new lines have their ids now
    const run = (sel, work) => card.querySelector(sel).addEventListener("click", async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      msg(t("v24Loading", "Loading…"));
      try {
        await save();
        const done = await work();
        await mountCard(true);
        mountStats();
        msg(done);
      } catch (e) { msg(`✕ ${trMsg(e.message)}`); } finally { btn.disabled = false; }
    });
    run("#v55-mw-save", async () => t("v24SavedOk", "✓ Saved."));
    run("#v55-mw-probe", async () => {
      const r = await postJson(`${URL_LINES}/probe`, {}, authHeaders());
      return `✓ ${r.isps.filter((x) => x.online).length}/${r.isps.length} ${t("onlineWord", "online")}${r.failoverActive ? ` · ${t("mwFailover", "Failover active")}` : ""}`;
    });
  }

  async function mountStats() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let cfg;
    try { cfg = (await fetchJson(URL_LINES, { headers: authHeaders() })).config; } catch (_) { return; }
    let card = document.getElementById("v55-multiwan-stats-card");
    if (!cfg.enabled || !cfg.isps.length) {
      if (card) card.remove();
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.id = "v55-multiwan-stats-card";
      card.className = "stats-chart-card full-span";
      grid.prepend(card);
    }
    ensureCardStyles();
    const items = cfg.isps.map((isp) => {
      const col = isp.online == null ? "148,163,184" : isp.online ? "34,197,94" : "239,68,68";  // null: not checked yet
      const state = isp.online == null ? t("notCheckedYet", "Not checked yet") : isp.online ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline");
      const num = (v, unit) => (v == null ? "—" : `${v}${unit}`);
      return `
        <div style="padding:10px 12px;border:1px solid rgba(${col},.55);border-radius:10px;background:var(--surface)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:4px">
            <strong style="font-size:12.5px">${esc(isp.name)}</strong>
            <span class="badge" style="background:rgba(${col},.2);color:rgb(${col})">${esc(state)}</span>
          </div>
          <div class="hint" style="font-size:11px;margin-bottom:6px">${esc(isp.carrier || isp.probeHost)} · ${esc(mwRole(isp.role))}${isp.site ? ` · ${esc(isp.site)}` : ""}</div>
          <div style="display:flex;gap:12px;font-size:11.5px;flex-wrap:wrap">
            <span>RTT: <b>${num(isp.latencyMs, " ms")}</b></span>
            <span>${esc(t("v24ColJitter", "Jitter"))}: <b>${num(isp.jitterMs, " ms")}</b></span>
            <span>${esc(t("v24ColLoss", "Loss"))}: <b>${num(isp.lossPct, "%")}</b></span>
            <span>SLA: <b>${num(isp.slaPct, "%")}</b></span>
          </div>
        </div>
      `;
    }).join("");
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center">${ico("globe", 15)}${esc(t("v55MwTitle", "Dual / Multi-ISP Redundant WAN"))}</h3>
        ${cfg.failoverActive ? `<span class="badge" style="background:#ef4444;color:#fff">⚠ ${esc(t("mwFailover", "Failover active"))}</span>` : ""}
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:10px">${items}</div>
    `;
  }

  keepCard(mountCard);
  keepCard(mountStats, "tab-stats");
})();
