/* Z9 Control Center — Which cards the Stats and Audit pages show in this browser: the window to choose them, its card in Settings →
 * Customization, and the header of the Audit page with the number of columns. */
(() => {
  "use strict";

  const { t, esc, ico, toast, newSettingsCard, keepCard, drawCard, escapeCloses } = window.LanMapCore;
  const HIDDEN_KEY = "lanmap_hidden_cards_v1", COLS_KEY = "lanmap_audit_cols_v1", WINDOW = "v59-vis-modal";

  function loadHidden() {
    try {
      const ids = JSON.parse(localStorage.getItem(HIDDEN_KEY) || "[]");
      return new Set(Array.isArray(ids) ? ids : []);
    } catch (_) { return new Set(); }
  }
  function saveHidden(ids) {
    try { localStorage.setItem(HIDDEN_KEY, JSON.stringify([...ids])); } catch (_) {}
    apply();
    mountCard();
  }

  const cardKey = (el) => el.id || el.dataset.statsId || el.dataset.auditId || "";
  const cardsOf = (gridId) => [...(document.getElementById(gridId)?.children || [])]
    .filter((el) => el.classList.contains("stats-chart-card") && cardKey(el))
    .map((el) => ({ key: cardKey(el), title: (el.querySelector("h2, h3, .settings-card-head strong")?.textContent || "").replace(/\s+/g, " ").trim() || cardKey(el) }));

  // One style rule: cards are added and drawn again all the time, by many files.
  function apply() {
    let st = document.getElementById("z9-hidden-cards");
    if (!st) { st = document.createElement("style"); st.id = "z9-hidden-cards"; document.head.appendChild(st); }
    const sel = [...loadHidden()].flatMap((key) => [`#${CSS.escape(key)}`, `[data-stats-id="${CSS.escape(key)}"]`]).map((s) => `:is(#stats-grid, #audit-grid) > ${s}`);
    st.textContent = sel.length ? `${sel.join(", ")} { display: none !important; }` : "";
  }

  function applyColumns(value) {
    const grid = document.getElementById("audit-grid");
    if (grid) grid.style.gridTemplateColumns = { 1: "1fr", 2: "repeat(2, minmax(0, 1fr))", 3: "repeat(3, minmax(0, 1fr))" }[value] || "";
  }

  const PAGES = { stats: ["stats-grid", "v59StatsCardsLbl", "Stats Cards"], audit: ["audit-grid", "v59AuditCardsLbl", "Audit Cards"] };

  function open(...pages) {
    document.getElementById(WINDOW)?.remove();
    const hidden = loadHidden();
    const list = (page) => {
      const [gridId, key, english] = PAGES[page];
      const cards = cardsOf(gridId);
      return `
        <div style="margin-bottom:10px">
          <div style="font-weight:700;font-size:12px;margin-bottom:6px;color:var(--accent)">${esc(t(key, english))} (${cards.length})</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px">
            ${cards.map((c) => `
              <label style="display:flex;align-items:center;gap:7px;padding:6px 9px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px;cursor:pointer">
                <input type="checkbox" data-vis-card="${esc(c.key)}" ${hidden.has(c.key) ? "" : "checked"} />
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(c.title)}">${esc(c.title)}</span>
              </label>`).join("") || `<div class="hint">${esc(t("cardVisNotLoaded", "The cards of this page are not loaded yet. Open the page once."))}</div>`}
          </div>
        </div>`;
    };
    const win = document.createElement("div");
    win.id = WINDOW;
    win.style.cssText = "position:fixed;inset:0;z-index:10020;background:rgba(2,6,23,.72);display:flex;align-items:center;justify-content:center;padding:16px";
    win.innerHTML = `
      <div class="modal-card" role="dialog" aria-modal="true" style="max-width:740px;width:100%;max-height:84vh;display:flex;flex-direction:column;overflow:hidden">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("layers", 15)} ${esc(t("v59CardVisTitle", "Customize Stats & Audit Cards"))}</h3>
          <button type="button" class="btn xs" id="v59-vis-x" aria-label="${esc(t("close", "Close"))}">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto;display:flex;flex-direction:column;gap:10px">
          <div class="hint" style="font-size:12px">${esc(t("v59CardVisDesc", "Toggle which cards are shown in Stats and Audit. This list populates dynamically from all active modules."))}</div>
          <div>${pages.map(list).join("")}</div>
          <div style="display:flex;justify-content:flex-end;gap:8px;padding-top:6px;border-top:1px solid var(--border)">
            <button type="button" class="btn xs" id="v59-vis-showall">${esc(t("v59ShowAllCards", "Show All"))}</button>
            <button type="button" class="btn xs primary" id="v59-vis-done">${esc(t("closeBtn", "Done"))}</button>
          </div>
        </div>
      </div>`;
    document.body.appendChild(win);
    const boxes = [...win.querySelectorAll("[data-vis-card]")];
    const close = () => win.remove();
    win.addEventListener("mousedown", (e) => { if (e.target === win) close(); });
    win.querySelector("#v59-vis-x").addEventListener("click", close);
    win.querySelector("#v59-vis-done").addEventListener("click", close);
    // Only what this window lists: the other page's choice stays.
    win.querySelector("#v59-vis-showall").addEventListener("click", () => { boxes.forEach((b) => { b.checked = true; }); keep(); });
    const keep = () => {
      const ids = loadHidden();
      boxes.forEach((b) => (b.checked ? ids.delete(b.dataset.visCard) : ids.add(b.dataset.visCard)));
      saveHidden(ids);
    };
    boxes.forEach((b) => b.addEventListener("change", keep));
  }

  function mountHeaders() {
    const button = (id) => `<button type="button" class="btn xs" id="${id}" title="${esc(t("v59CardVisTitle", "Customize Stats & Audit Cards"))}">${ico("layers", 12)} ${esc(t("v59CustomizeCards", "Cards"))}</button>`;
    document.getElementById("v59-stats-vis-btn")?.remove();
    document.getElementById("v33-grid-cols")?.insertAdjacentHTML("afterend", button("v59-stats-vis-btn"));
    document.getElementById("v59-stats-vis-btn")?.addEventListener("click", () => open("stats"));

    // Above the grid, so that sorting the cards never moves it
    const grid = document.getElementById("audit-grid");
    if (!grid || !document.getElementById("audit-view")) return;
    document.getElementById("v59-audit-header")?.remove();
    let cols = "auto";
    try { cols = localStorage.getItem(COLS_KEY) || "auto"; } catch (_) {}
    const head = document.createElement("div");
    head.id = "v59-audit-header";
    head.className = "stats-chart-card";
    head.style.cssText = "padding:12px 18px;max-width:1180px;margin:0 auto 14px auto";
    head.innerHTML = `
      <div class="settings-card-head" style="border-bottom:none;padding-bottom:0;margin-bottom:0">
        <h2 style="margin:0;display:inline-flex;align-items:center;gap:7px">${ico("shield", 16)} ${esc(t("v59AuditHeaderTitle", "Security, Compliance & Infrastructure Audit"))}</h2>
        <div id="v59-audit-tools" style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <select id="v59-audit-cols" aria-label="${esc(t("v33ColsUnit", "Columns"))}" style="background:var(--bg,#0b1120);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:6px;padding:3px 7px;font-size:11.5px">
            <option value="auto">${esc(t("v33ColsAuto", "Columns: Auto"))}</option>
            ${[1, 2, 3].map((n) => `<option value="${n}" ${cols === String(n) ? "selected" : ""}>${esc(t("v33ColsUnit", "Columns"))}: ${n}</option>`).join("")}
          </select>
          ${button("v59-audit-vis-btn")}
          <button type="button" class="btn xs" id="v59-audit-reset">${ico("refresh", 12)} ${esc(t("v59ResetLayout", "Reset"))}</button>
        </div>
      </div>`;
    grid.before(head);
    const setColumns = (value) => {
      try { localStorage.setItem(COLS_KEY, value); } catch (_) {}
      applyColumns(value);
    };
    head.querySelector("#v59-audit-cols").addEventListener("change", (ev) => setColumns(ev.target.value));
    head.querySelector("#v59-audit-vis-btn").addEventListener("click", () => open("audit"));
    head.querySelector("#v59-audit-reset").addEventListener("click", () => {
      setColumns("auto");
      head.querySelector("#v59-audit-cols").value = "auto";
      const ids = loadHidden();
      cardsOf("audit-grid").forEach((c) => ids.delete(c.key));
      saveHidden(ids);
      toast(t("v59LayoutReset", "Audit layout reset"), "ok");
    });
    applyColumns(cols);
    window.dispatchEvent(new CustomEvent("lanmap:audit-header", { detail: head.querySelector("#v59-audit-tools") }));
  }

  function mountCard() {
    const card = newSettingsCard("settings-v59-card-vis", "customization");
    if (!card) return;
    drawCard(card, `
      <div class="settings-card-head">
        <h2 style="display:inline-flex;align-items:center;gap:6px">${ico("layers", 15)} ${esc(t("v59CardVisTitle", "Customize Stats & Audit Cards"))}</h2>
        <span class="badge">${esc(t("cardVisCounts", "{stats} Stats · {audit} Audit · {hidden} hidden", { stats: cardsOf("stats-grid").length, audit: cardsOf("audit-grid").length, hidden: loadHidden().size }))}</span>
      </div>
      <p class="hint" style="margin:0">${esc(t("v59CardVisDesc", "Toggle which cards are shown in Stats and Audit. This list populates dynamically from all active modules."))}</p>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn primary xs" id="v59-set-open-vis">${ico("layers", 12)} ${esc(t("v59ManageCardsBtn", "Manage Visible Cards"))}</button>
        <button type="button" class="btn xs" id="v59-set-show-all">${esc(t("v59ShowAllCards", "Show All"))}</button>
      </div>
    `);
    card.querySelector("#v59-set-open-vis").addEventListener("click", () => open("stats", "audit"));
    card.querySelector("#v59-set-show-all").addEventListener("click", () => {
      saveHidden(new Set());
      toast(t("v59AllCardsShown", "All Stats & Audit cards restored"), "ok");
    });
  }

  apply();
  keepCard(mountCard);
  const boot = () => { mountHeaders(); window.addEventListener("lanmap:langchange", mountHeaders); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
  escapeCloses(WINDOW, () => document.getElementById(WINDOW).remove());
})();

/* Z9 Control Center — Blocklist check of the public address, domains and mail servers: the card on Audit, and the one in Settings →
 * Security with the MXToolbox key. */
(() => {
  "use strict";

  const { t, esc, ico, toast, postJson, statsCard, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;
  const URL = "/api/v59/dnsbl-audit";

  // No answer is neither listed nor clean.
  const dnsblOpen = (r) => !r.resolved_ip || (r.unchecked_zones || []).length > 0;
  const dnsblColor = (r) => (r.listed ? "#ef4444" : dnsblOpen(r) ? "#f59e0b" : "#22c55e");
  const dnsblKind = (kind) => (kind === "domain" ? t("expDomain", "Domain") : kind === "mail" ? t("dnsblMail", "Mail server") : "WAN IP");
  const dnsblText = (r) => {
    if (r.listed) return t("dnsblListed", "Listed: {zones}", { zones: (r.listed_zones || []).join(", ") });
    if (!r.resolved_ip) return t("dnsblNoAddress", "The name has no address");
    const parts = [];
    if (r.dnsbl_checked) parts.push(t("dnsblClean", "Not listed ({n} blocklists)", { n: r.dnsbl_checked }) + (r.mxtoolbox?.ok ? " + MXToolbox" : ""));
    if ((r.unchecked_zones || []).length) parts.push(t("dnsblUnchecked", "No answer from: {zones}", { zones: r.unchecked_zones.join(", ") }));
    return parts.join(" · ");
  };

  // Runs the work of a button of one card, then draws both: they show the same settings.
  const work = (card, sel, mount, fn, done) => press(card.querySelector(sel), async () => {
    await fn();
    toast(done(), "ok");
    await mount(true);
    await (mount === mountAuditCard ? mountSettingsCard : mountAuditCard)();
  });
  const saved = () => t("saved", "Saved");
  const checked = () => t("v59DnsblDone", "DNSBL & Mailhost audit complete");

  async function mountAuditCard(fresh) {
    const card = statsCard("audit-grid", "v59-dnsbl-audit-card");
    if (!card) return;
    card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
    const title = `${ico("shield", 15)} ${esc(t("v59DnsblTitle", "BGP / ASN, DNSBL & Mailhost Blacklist Audit"))}`;
    const d = await loadOrSay(card, title, URL, mountAuditCard);
    if (!d) return;
      const cfg = d.config || {};
      const domStr = (cfg.domains || []).join(", ");
      const open = (d.results || []).some((r) => dnsblOpen(r));
      const badgeCol = (d.total_listed || 0) > 0 ? "#ef4444" : open || !(d.results || []).length ? "#f59e0b" : "#22c55e";
      const rows = (d.results || []).map((r) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:5px 0;border-bottom:1px solid var(--border);font-size:12px">
          <span><b>${esc(r.target)}</b> ${r.resolved_ip && r.resolved_ip !== r.target ? `<span class="hint">(${esc(r.resolved_ip)})</span>` : ""} <span class="badge" style="font-size:10px">${esc(dnsblKind(r.kind))}</span></span>
          <span style="color:${dnsblColor(r)};font-weight:700">${esc(dnsblText(r))}</span>
        </div>
      `).join("") || `<div class="hint" style="font-size:12px">${esc(t("v59DnsblEmpty", "Add domains or mailhosts below and click Run Audit to check Spamhaus, SpamCop, Barracuda, and MXToolbox."))}</div>`;
    drawCard(card, `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${title}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${esc(t("dnsblListedCount", "{n} listed", { n: d.total_listed || 0 }))}</span>
            ${d.asn_changed ? `<span class="badge warn">${esc(t("dnsblAsnChanged", "The provider (ASN) changed"))}</span>` : ""}
          </div>
          <button type="button" class="btn xs primary" id="v59-dnsbl-run">${ico("search", 12)} ${esc(t("v59RunAuditBtn", "Run Audit"))}</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">
          ${d.wan_ip ? `WAN IP: <b>${esc(d.wan_ip)}</b> · ASN: <b>${esc(d.wan_asn || "—")}</b> · ` : ""}
          MXToolbox API: <b>${esc(cfg.mxtoolbox_configured ? t("configured", "Configured") : t("optionalLabel", "optional"))}</b>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:6px;margin-bottom:6px">
          <input id="v59-dnsbl-doms" type="text" value="${esc(domStr)}" placeholder="${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}" />
          <input id="v59-dnsbl-mxt" type="password" autocomplete="new-password" value="${cfg.mxtoolbox_configured ? "__KEEP__" : ""}" placeholder="${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}" />
          <button type="button" class="btn xs" id="v59-dnsbl-save">${esc(t("saveBtn", "Save"))}</button>
        </div>
        <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;font-size:12px">
          <label style="display:inline-flex;align-items:center;gap:6px">
            <span class="hint">${esc(t("dnsblSchedLabel", "Auto-check:"))}</span>
            <select id="v59-dnsbl-sched" style="width:auto;padding:2px 6px;font-size:12px">
              <option value="0" ${Number(cfg.schedule_hours || 0) === 0 ? "selected" : ""}>${esc(t("dnsblSchedManual", "Manual only"))}</option>
              <option value="1" ${Number(cfg.schedule_hours) === 1 ? "selected" : ""}>${esc(t("dnsblSched1h", "Every 1 hour"))}</option>
              <option value="6" ${Number(cfg.schedule_hours) === 6 ? "selected" : ""}>${esc(t("dnsblSched6h", "Every 6 hours"))}</option>
              <option value="12" ${Number(cfg.schedule_hours) === 12 ? "selected" : ""}>${esc(t("dnsblSched12h", "Every 12 hours"))}</option>
              <option value="24" ${Number(cfg.schedule_hours) === 24 ? "selected" : ""}>${esc(t("dnsblSched24h", "Every 24 hours"))}</option>
            </select>
          </label>
          <label style="display:inline-flex;align-items:center;gap:6px;cursor:pointer">
            <input id="v59-dnsbl-alert" type="checkbox" ${cfg.alert_on_listed !== false ? "checked" : ""} />
            <span>${esc(t("dnsblAlertOnListed", "Alert when listed"))}</span>
          </label>
        </div>
        <div>${rows}</div>
    `, fresh);
    const val = (id) => card.querySelector(`#v59-dnsbl-${id}`).value;
    const save = () => postJson(`${URL}/config`, { domains: val("doms"), mxtoolbox_api_key: val("mxt"), schedule_hours: Number(val("sched")), alert_on_listed: card.querySelector("#v59-dnsbl-alert").checked });
    work(card, "#v59-dnsbl-save", mountAuditCard, save, saved);
    work(card, "#v59-dnsbl-run", mountAuditCard, async () => { await save(); await postJson(`${URL}/run`, {}); }, checked);
  }

  async function mountSettingsCard(fresh) {
    const card = newSettingsCard("settings-v59-mxtoolbox-card", "security");
    if (!card) return;
    const title = `${ico("shield", 16)} ${esc(t("v59DnsblTitle", "DNSBL, Custom Domain & MXToolbox API"))}`;
    const cfg = (await loadOrSay(card, title, URL, mountSettingsCard))?.config;
    if (!cfg) return;
    const domStr = (cfg.domains || []).join(", ");
    drawCard(card, `
        <div class="settings-card-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${title}</h3>
          <span class="badge ${cfg.mxtoolbox_configured ? "ok" : ""}">MXToolbox: ${esc(cfg.mxtoolbox_configured ? t("configured", "Configured") : t("optionalLabel", "optional"))}</span>
        </div>
        <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v59DnsblEmpty", "Add domains or mailhosts below and click Run Audit to check Spamhaus, SpamCop, Barracuda, and MXToolbox."))}</div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}</span>
            <input id="v59-set-mxt-key" type="password" autocomplete="new-password" value="${cfg.mxtoolbox_configured ? "__KEEP__" : ""}" placeholder="${esc(t("v59DnsblMxtPh", "MXToolbox API Key (optional)"))}" />
          </label>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span>${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}</span>
            <input id="v59-set-mxt-doms" type="text" value="${esc(domStr)}" placeholder="${esc(t("v59DnsblDomPh", "Domains / mailhosts (e.g. mail.example.com, example.org)"))}" />
          </label>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn xs primary" id="v59-set-mxt-save">${esc(t("saveBtn", "Save"))}</button>
          <button type="button" class="btn xs" id="v59-set-mxt-run">${ico("search", 12)} ${esc(t("v59RunAuditBtn", "Run Audit"))}</button>
          <button type="button" class="btn xs" id="v59-set-mxt-audit">${esc(t("v46OpenAuditBtn", "Open in Audit ↗"))}</button>
        </div>
    `, fresh);
    const save = () => postJson(`${URL}/config`, { domains: card.querySelector("#v59-set-mxt-doms").value, mxtoolbox_api_key: card.querySelector("#v59-set-mxt-key").value });
    work(card, "#v59-set-mxt-save", mountSettingsCard, save, saved);
    work(card, "#v59-set-mxt-run", mountSettingsCard, async () => { await save(); await postJson(`${URL}/run`, {}); }, checked);
    card.querySelector("#v59-set-mxt-audit").addEventListener("click", () => {
      document.getElementById("tab-audit")?.click();
      setTimeout(() => document.getElementById("v59-dnsbl-audit-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 220);
    });
  }

  keepCard(mountAuditCard, "tab-audit");
  keepCard(mountSettingsCard);
})();

/* Z9 Control Center — The card "Network Intelligence" on Audit: address pools and the gateway's MAC, SNMP traps, top talkers, and
 * VLAN mismatches with ports that nobody uses. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, serverText, statsCard, keepCard, drawCard, press, moreRows } = window.LanMapCore;

  async function mountNetIntelCard() {
    const card = statsCard("audit-grid", "v59-net-intel-audit-card");
    if (!card) return;
    card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
    // Each part says by itself when it could not be read.
    const [dhcp, traps, nf, vlan] = await Promise.all(["/api/v59/dhcp-arp", "/api/v59/traps", "/api/v59/netflow/top-talkers?limit=8", "/api/v59/vlan-audit?stale_days=30"]
      .map((url) => fetchJson(url).catch((e) => ({ failed: e.message }))));
    const alertCnt = (dhcp.alert_count || 0) + (vlan.mismatch_count || 0);
    const failed = (o) => (o.failed ? `<div style="color:#f87171;margin-top:4px">⚠ ${esc(o.failed)}</div>` : "");
    const badgeCol = alertCnt > 0 || dhcp.failed || vlan.failed ? "#f59e0b" : "#22c55e";
    drawCard(card, `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("activity", 15)} ${esc(t("v59NetIntelTitle", "Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${alertCnt} ${esc(t("v59NiAlerts", "alerts"))} · ${vlan.unused_count || 0} ${esc(t("v59NiUnusedPorts", "unused ports"))}</span>
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="v59-trap-toggle" ${traps.failed ? "disabled" : ""}>${traps.running ? esc(t("v59StopTraps", "Stop Traps")) : esc(t("v59StartTraps", "Start Traps :1162").replace("1162", traps.port || 1162))}</button>
            <button type="button" class="btn xs" id="v59-nf-toggle" ${nf.failed ? "disabled" : ""}>${nf.running ? esc(t("v59StopNetflow", "Stop NetFlow")) : esc(t("v59StartNetflow", "Start NetFlow :2055"))}</button>
            <button type="button" class="btn xs primary" id="v59-ni-refresh">${ico("refresh", 12)} ${esc(t("v61Refresh", "Refresh"))}</button>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;font-size:11.5px">
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiDhcpTitle", "DHCP Pools & ARP Guard"))}</b>
            ${failed(dhcp)}
            <div class="hint" style="margin-top:4px">${(dhcp.pools || []).slice(0, 4).map((p) => `${esc(p.cidr)}: ${p.used}/${p.pool_size} (${p.utilization_pct}%)`).join("<br>") || (dhcp.failed ? "" : esc(t("v59NiNoSubnets", "No subnets detected")))}</div>${moreRows((dhcp.pools || []).length, 4)}
            ${dhcp.from_map && (dhcp.pools || []).length ? `<div class="hint" style="margin-top:3px">${esc(t("netPoolsFromMap", "Counted from the addresses on the map."))}</div>` : ""}
            ${(dhcp.alerts || []).slice(0, 3).map((a) => `<div style="color:#f87171;margin-top:3px">⚠ ${esc(serverText(a.detail_key, a.detail, a.detail_params))}${a.type === "arp_spoof_gateway"
              ? ` <button type="button" class="btn xs" data-gw-ip="${esc(a.detail_params.ip)}" data-gw-mac="${esc(a.detail_params.new)}">${esc(t("netGwAccept", "Accept the new address"))}</button>` : ""}</div>`).join("")}${moreRows((dhcp.alerts || []).length, 3)}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiTrapsTitle", "SNMP Traps → Flows"))}</b>
            ${failed(traps)}
            <div class="hint" style="margin-top:4px" ${traps.failed ? "hidden" : ""}>${esc(t("v59NiListener", "Listener"))}: <b>${esc(traps.running ? t("v59NiRunningOn", "Running (:{port})").replace("{port}", traps.port) : t("v59NiStopped", "Stopped"))}</b> · ${esc(t("v59NiTrapCount", "{n} traps").replace("{n}", traps.count || 0))}</div>
            ${(traps.traps || []).slice(0, 3).map((tr) => `<div style="margin-top:3px"><code>${esc(tr.source_ip)}</code> ${esc(tr.summary)}</div>`).join("")}${moreRows((traps.traps || []).length, 3)}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiNfTitle", "NetFlow / sFlow / IPFIX Top Talkers"))}</b>
            ${failed(nf)}
            <div class="hint" style="margin-top:4px" ${nf.failed ? "hidden" : ""}>${esc(t("v59NiCollector", "Collector"))}: <b>${esc(nf.running ? t("v59NiRunningOn", "Running (:{port})").replace("{port}", nf.port) : t("v59NiStopped", "Stopped"))}</b> · ${esc(t("v59NiFlowCount", "{n} flows").replace("{n}", nf.total_flows || 0))}</div>
            ${(nf.talkers || []).slice(0, 3).map((tk) => `<div style="margin-top:3px"><code>${esc(tk.src_ip)} → ${esc(tk.dst_ip)}:${tk.dst_port}</code> (${(tk.bytes / 1048576).toFixed(2)} MB)</div>`).join("")}${moreRows((nf.talkers || []).length, 3)}
          </div>
          <div style="padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
            <b>${esc(t("v59NiVlanTitle", "VLAN & Unused Ports >30d"))}</b>
            ${failed(vlan)}
            <div class="hint" style="margin-top:4px" ${vlan.failed ? "hidden" : ""}>${esc(t("v59NiUnusedLbl", "Unused ports"))}: <b>${vlan.unused_count || 0}</b> · ${esc(t("v59NiMismatchLbl", "VLAN mismatches"))}: <b>${vlan.mismatch_count || 0}</b></div>
            ${vlan.down_count ? `<div class="hint" style="margin-top:3px">${esc(t("netPortsDownNow", "{n} more ports are down, but for less than {days} days since Z9 first saw it.", { n: vlan.down_count, days: vlan.stale_days }))}</div>` : ""}
            ${(vlan.vlan_mismatches || []).slice(0, 2).map((m) => `<div style="color:#f59e0b;margin-top:3px">⚠ ${esc(m.source)} (VLAN ${esc(m.source_vlan)}) ↔ ${esc(m.target)} (VLAN ${esc(m.target_vlan)})</div>`).join("")}${moreRows((vlan.vlan_mismatches || []).length, 2)}
          </div>
        </div>
    `);
    const work = (el, fn) => press(el, async () => { await fn(); await mountNetIntelCard(); });
    work(card.querySelector("#v59-ni-refresh"), () => {});
    card.querySelectorAll("[data-gw-ip]").forEach((b) => work(b, () => postJson("/api/v59/dhcp-arp/config", { accept_gateway_macs: { [b.dataset.gwIp]: b.dataset.gwMac } })));
    work(card.querySelector("#v59-trap-toggle"), () => postJson("/api/v59/traps/control", { action: traps.running ? "stop" : "start", port: traps.port }));
    work(card.querySelector("#v59-nf-toggle"), () => postJson("/api/v59/netflow/control", { action: nf.running ? "stop" : "start", port: nf.port || 2055 }));
  }

  keepCard(mountNetIntelCard, "tab-audit");
})();

/* Z9 Control Center — The window "Deep Control" for one endpoint or many: its tabs come from the files of their features (addTab).
 * Here are what they share (the lists of endpoints and groups, sending a command and waiting for it), the file browser and the
 * guide to probes. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, fetchJson, postConfirmed, saveFile, tabWindow, escapeCloses, press, drawCard, trMsg } = window.LanMapCore;
  const WINDOW = "v59-rmm-deep-modal";
  const ORDER = ["files", "config", "apps", "usb", "macos", "probe"];
  const tabs = {};

  let lists = null;            // the request for the endpoints and groups, while the window is open
  let agents = [], groups = [];
  let groupsFault = "";
  let chosen = "";             // the endpoint, the same on every tab
  let target = "__all__";      // of the app store: also a group or all endpoints
  let agentFilterQ = "";

  const idOf = (a) => a.agent_id || a.id;
  const agentOf = (id) => agents.find((a) => idOf(a) === id);

  async function load() {
    const [ar, gr] = await Promise.all([
      fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() }),
      fetchJson("/api/v56/rmm-agent/groups", { headers: rmmHeaders() }).catch((e) => ({ fault: e.message })),
    ]);
    agents = (ar.agents || []).filter((a) => !a.revoked);
    groups = gr.groups || [];
    groupsFault = gr.fault || "";
    if (!agentOf(chosen)) chosen = agents.length ? idOf(agents[0]) : "";
    if (target !== "__all__" && !agentOf(target)) target = "";
  }

  const addTab = (id, name, render) => {
    tabs[id] = {
      id, name,
      render: async (box, again, fresh) => {
        lists ||= load();
        try { await lists; } catch (e) { lists = null; throw e; }
        await render(box, again, fresh);
      },
    };
  };

  const filteredAgents = () => {
    const q = agentFilterQ.trim().toLowerCase();
    if (!q) return agents;
    return agents.filter((a) => `${a.hostname || ""} ${a.agent_id || ""} ${a.os || ""} ${a.device_role || ""} ${a.ip || ""}`.toLowerCase().includes(q));
  };
  const roleName = (r) => (r === "server" ? t("v75RoleServer", "Server") : t("v75RoleWorkstation", "Workstation"));
  const agentOpt = (a, sel) => { const id = a.agent_id || a.id; return `<option value="${esc(id)}" ${id === sel ? "selected" : ""}>${esc(a.hostname || id)} (${esc(a.os || "OS")} · ${esc(roleName(a.device_role))})</option>`; };
  // The search leaves the chosen endpoint in the list: a click must not go to another one.
  const withChosen = (sel) => { const rows = filteredAgents(); const own = agentOf(sel); return own && !rows.includes(own) ? [own, ...rows] : rows; };
  const buildAgentOpts = () => withChosen(chosen).map((a) => agentOpt(a, chosen)).join("") || `<option value="">${esc(t("v74DcNoAgents", "No agents"))}</option>`;
  const buildGroupTargetOpts = () => {
    const q = agentFilterQ.trim().toLowerCase();
    const fa = withChosen(target);
    const builtinGrps = [
      ["os:windows", t("v74DcGrpAllWindows", "Group: All Windows")],
      ["os:linux", t("v74DcGrpAllLinux", "Group: All Linux")],
      ["os:macos", t("dcGrpAllMacs", "Group: All macOS")],
      ["role:server", t("v74DcGrpAllServers", "Group: All Servers")],
      ["role:workstation", t("v74DcGrpAllWorkstations", "Group: All Workstations")],
    ].filter(([v, lbl]) => !q || v === target || lbl.toLowerCase().includes(q));
    const customGrps = groups.filter((g) => !q || target === `grp:${g.group_id || g.id}` || String(g.name || g.group_id || "").toLowerCase().includes(q));
    return [
      (!q || target === "__all__" ? `<option value="__all__">${esc(t("v74DcAllEnrolled", "All Enrolled Endpoints ({n})").replace("{n}", agents.length))}</option>` : ""),
      (builtinGrps.length || customGrps.length) ? `<optgroup label="${esc(t("v74DcGroupsOsFilters", "Groups & OS Filters"))}">${
        builtinGrps.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("") +
        customGrps.map((g) => `<option value="grp:${esc(g.group_id || g.id)}">${esc(t("v74DcGroupPrefix", "Group:"))} ${esc(g.name || g.group_id)}</option>`).join("")
      }</optgroup>` : "",
      fa.length ? `<optgroup label="${esc(t("v74DcSpecificEndpoint", "Specific Endpoint ({n})").replace("{n}", fa.length))}">${fa.map((a) => agentOpt(a, target)).join("")}</optgroup>` : "",
      groupsFault ? `<option value="" disabled>⚠️ ${esc(trMsg(groupsFault))}</option>` : "",
    ].filter(Boolean).join("") || `<option value="">${esc(t("v74DcNoMatchEndpoints", "No matching endpoints or groups"))}</option>`;
  };

  const agentSelect = (id) => `<select id="${id}" data-dc-agent aria-label="${esc(t("v74RmmColEndpoint", "Endpoint"))}" style="min-width:220px">${buildAgentOpts()}</select>`;
  const targetSelect = (id) => `<select id="${id}" data-dc-target aria-label="${esc(t("v41CfgTarget", "Target"))}" style="min-width:240px">${buildGroupTargetOpts()}</select>`;
  const statusLine = '<div class="hint" data-dc-status role="status" aria-live="polite" style="margin:0;font-size:12px;overflow-wrap:anywhere"></div>';

  // Only the lists follow the search and a changed role: what is typed in the tab stays.
  function refreshSelects() {
    const win = document.getElementById(WINDOW);
    win?.querySelectorAll("[data-dc-agent]").forEach((sel) => { sel.innerHTML = buildAgentOpts(); });
    win?.querySelectorAll("[data-dc-target]").forEach((sel) => { sel.innerHTML = buildGroupTargetOpts(); sel.value = target; });
  }

  // Sends a command to the chosen endpoint and waits until it has done it. Resolves to { output, sent }, else to null.
  const runOnAgent = async (box, url, body, label) => {
    const line = box.querySelector("[data-dc-status]");
    const say = (msg, bad) => {
      if (line) { line.textContent = msg; line.style.color = bad ? "var(--danger,#ef4444)" : ""; }
      if (bad && !line?.isConnected) toast(msg, "err"); // another tab is open by now
    };
    const EP = window.LanNocEpTools;
    const busy = [...box.querySelectorAll("button")].filter((b) => !b.disabled);
    busy.forEach((b) => { b.disabled = true; });
    try {
      const sent = await postConfirmed(url, body, label);
      if (!sent) return null;
      say(EP.stageText("queued"));
      const res = await EP.follow(sent.command?.agent_id || body.agent_id, sent.command_id, (s) => say(EP.stageText(s)));
      if (!res || !res.ok) { say(EP.failText(res), true); return null; }
      say(t("v87Done", "Done."));
      return { output: res.output, sent };
    } catch (e) {
      say(trMsg(e.message), true);
      return null;
    } finally {
      busy.forEach((b) => { b.disabled = false; });
    }
  };

  function open(tab = "files", agentId = "") {
    lists = null;
    agentFilterQ = "";
    chosen = agentId;
    target = agentId || "__all__";
    const win = tabWindow(WINDOW, `${ico("shield", 16)} ${esc(t("v59DeepControlTitle", "RMM Deep Endpoint Control & Fleet App Store"))}`, ORDER.filter((id) => tabs[id]).map((id) => tabs[id]), tab, {
      width: 880,
      above: `<div style="padding:8px 14px 0"><input id="v59-dc-search" type="search" placeholder="${esc(t("v68MgSearchAgents", "Search endpoints…"))}" aria-label="${esc(t("v68MgSearchAgents", "Search endpoints…"))}" style="width:100%;max-width:300px;font-size:11.5px;padding:3px 8px" /></div>`,
    });
    win.querySelector("#v59-dc-search").addEventListener("input", (ev) => { agentFilterQ = ev.target.value; refreshSelects(); });
    win.addEventListener("change", (e) => {
      if (e.target.matches("[data-dc-target]")) target = e.target.value;
      if (!e.target.matches("[data-dc-agent]")) return;
      chosen = e.target.value;
      win.querySelector("[data-win-body]").firstElementChild.agentChanged?.();
    });
  }

  addTab("files", () => t("v74DcTabFiles", "File Browser"), (box) => {
    const label = t("v59FilesTitle", "Remote File Browser & Transfer");
    const startPath = () => (/^win/i.test(agentOf(chosen)?.os || "") ? "C:\\" : "/var/log");
    drawCard(box, `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("folder", 14)} ${esc(t("v59FilesTitle", "Remote File Browser & Transfer"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              ${agentSelect("v59-fl-agent")}
              <input id="v59-fl-path" type="text" value="${esc(startPath())}" placeholder="${esc(t("v74DcRemotePathPh", "Remote path (e.g. C:\\Logs or /var/log)"))}" style="flex:1;min-width:200px" />
              <button type="button" class="btn xs primary" id="v59-fl-ls">${esc(t("v74DcListDir", "List Directory"))}</button>
              <button type="button" class="btn xs" id="v59-fl-dl">${esc(t("v74DcDownloadFile", "Download File"))}</button>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input id="v59-fl-up-file" type="file" style="font-size:12px" />
              <button type="button" class="btn xs" id="v59-fl-up">${esc(t("v74DcUploadRemote", "Upload to Remote Path"))}</button>
            </div>
            ${statusLine}
            <pre id="v59-fl-out" style="display:none;margin:0;max-height:300px;overflow:auto;font-size:11.5px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)"></pre>
            <div class="hint" style="font-size:12px">${esc(t("dcFilesHint", "The list or the file appears here once the endpoint has answered. Every step is also in its command history."))}</div>
          </div>
    `);
    const $ = (id) => box.querySelector(`#v59-fl-${id}`);
    let typed = false;
    $("path").addEventListener("input", () => { typed = true; });
    box.agentChanged = () => { if (!typed) $("path").value = startPath(); };
    const fileOp = (op, body) => { $("out").style.display = "none"; return runOnAgent(box, `/api/v59/files/${op}`, { agent_id: chosen, ...body }, label); };
    $("ls").addEventListener("click", async () => {
      const r = await fileOp("list", { path: $("path").value });
      if (!r) return;
      $("out").textContent = r.output || t("dcFolderEmpty", "The folder is empty.");
      $("out").style.display = "";
    });
    $("dl").addEventListener("click", async () => {
      const path = $("path").value;
      const r = await fileOp("download", { path });
      if (r) saveFile(path.split(/[\\/]/).pop() || "file", new Blob([Uint8Array.from(atob(r.output.replace(/\s+/g, "")), (c) => c.charCodeAt(0))]));
    });
    $("up").addEventListener("click", () => {
      const file = $("up-file").files[0];
      if (!file) { toast(t("v74DcToastSelectFile", "Select a file first"), "warn"); return; }
      const reader = new FileReader();
      reader.onerror = () => toast(reader.error.message, "err");
      reader.onload = () => fileOp("upload", { dest_path: $("path").value, file_name: file.name, content_b64: reader.result.split(",")[1] || "" });
      reader.readAsDataURL(file);
    });
  });

  addTab("probe", () => t("v74DcProbeGuideTitle", "Probe vs. Server Agent Guide"), (box) => {
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px;font-size:12.5px">
            <h4 style="margin:0">${ico("radio", 14)} ${esc(t("v74DcProbeGuideTitle", "Probe vs. Server Agent Guide"))}</h4>
            <p style="margin:0">${esc(t("dcProbeNote", "The agent does not scan the network around it yet. To see the devices of another network, install a network probe there. One per network is enough."))}</p>
            <div><button type="button" class="btn xs primary" id="v59-pr-open">${esc(t("v58RmmOpenProbes", "Standalone Remote Probes ↗"))}</button></div>
          </div>
    `;
    box.querySelector("#v59-pr-open").addEventListener("click", () => {
      document.getElementById(WINDOW).remove();
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        window._openSettingsCategory?.("discovery");
        setTimeout(() => document.getElementById("v54-remote-probes-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 120);
      }, 80);
    });
  });

  // The two buttons in the bar of the RMM page (modules/rmm/lannoc-rmm-console.js), which is drawn again all the time.
  document.addEventListener("click", (ev) => {
    const btn = ev.target.closest?.("#v59-rmm-apps-btn, #v59-rmm-deep-btn");
    if (btn) open(btn.id === "v59-rmm-apps-btn" ? "apps" : "files");
  });

  escapeCloses(WINDOW, () => document.getElementById(WINDOW).remove());
  window.LanMapDeepControl = { open, addTab, agentOf, chosen: () => chosen, target: () => target, agentSelect, targetSelect, statusLine, refreshSelects, runOnAgent, roleName };
})();

/* Z9 Control Center — A tab of the window "Deep Control": reads and writes one registry value, sysctl or /etc/ file of an endpoint, with
 * a snapshot of each change to go back to. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, fetchJson, drawCard, moreRows } = window.LanMapCore;
  const { addTab, agentOf, chosen, agentSelect, statusLine, runOnAgent } = window.LanMapDeepControl;

  async function render(box, again, fresh) {
    const snaps = await fetchJson("/api/v59/config-snapshots", { headers: rmmHeaders() });
    const label = t("v59CfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor");
    const snapState = (s) => (s.rolled_back ? t("v47StRolledBack", "Rolled Back") : s.state === "failed" ? t("v87StFailed", "Failed") : s.state === "queued" ? t("v68OpWaiting", "Queued: waiting for the endpoint to pick it up…") : "");
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("wrench", 14)} ${esc(t("v59CfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor"))}</h4>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px">
              ${agentSelect("v59-cf-agent")}
              <select id="v59-cf-kind">
                <option value="registry">${esc(t("v74DcKindRegistry", "Windows Registry (HKLM:\\...)"))}</option>
                <option value="sysctl">Linux/macOS sysctl</option>
                <option value="etc_file">${esc(t("v74DcKindEtcFile", "Linux/macOS /etc/ File"))}</option>
              </select>
              <input id="v59-cf-key" type="text" placeholder="${esc(t("v74DcKeyPathPh", "Key or /etc/ path"))}" />
              <input id="v59-cf-valname" type="text" placeholder="${esc(t("v74DcValNamePh", "Registry Value Name (optional)"))}" />
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
              <textarea id="v59-cf-old" rows="2" placeholder="${esc(t("v74DcOldValPh", "Previous value (for diff & rollback)"))}"></textarea>
              <textarea id="v59-cf-new" rows="2" placeholder="${esc(t("v74DcNewValPh", "New value to apply"))}"></textarea>
            </div>
            <div style="display:flex;gap:8px">
              <button type="button" class="btn xs" id="v59-cf-read">${esc(t("v74DcReadCurrent", "Read Current"))}</button>
              <button type="button" class="btn xs primary" id="v59-cf-write">${esc(t("v74DcApplySnapshot", "Apply + Save Snapshot"))}</button>
            </div>
            ${statusLine}
            <div class="hint" style="font-size:12px">${esc(t("dcCfgHint", "A sysctl value lasts until the endpoint restarts. A file is first copied next to itself as .lannoc.bak."))}</div>
          </div>
          <div class="settings-card" style="margin:0;gap:6px">
            <h4 style="margin:0">${esc(t("v74DcSnapshotsTitle", "Recent Before/After Snapshots & 1-Click Rollback"))}</h4>
            ${(snaps.snapshots || []).slice(0, 8).map((s) => `
              <div style="padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:11.5px;display:flex;justify-content:space-between;align-items:center;gap:8px">
                <div style="min-width:0;overflow-wrap:anywhere"><b>${esc(agentOf(s.agent_id)?.hostname || s.agent_id)}</b> <code>${esc(s.key_or_path)}</code> ${s.value_name ? `[${esc(s.value_name)}]` : ""} · <span class="hint">${esc(window.LanNocEpTools.when(s.created_at))}${snapState(s) ? ` · ${esc(snapState(s))}` : ""}</span></div>
                ${snapState(s) ? "" : `<button type="button" class="btn xs" data-v59-rb="${esc(s.id)}" data-aid="${esc(s.agent_id)}">${esc(t("v74DcRollback", "Rollback"))}</button>`}
              </div>
            `).join("") || `<div class="hint">${esc(t("v74DcNoSnapshots", "No config change snapshots yet."))}</div>`}${moreRows((snaps.snapshots || []).length, 8)}
          </div>
    `, fresh);
    const $ = (id) => box.querySelector(`#v59-cf-${id}`);
    const fitKind = () => {
      const kind = $("kind"), win = /^win/i.test(agentOf(chosen())?.os || "");
      [...kind.options].forEach((o) => { o.disabled = (o.value === "registry") !== win; });
      if (kind.selectedOptions[0]?.disabled) kind.value = win ? "registry" : "etc_file";
    };
    fitKind();
    box.agentChanged = fitKind;
    const what = () => ({ agent_id: chosen(), target_kind: $("kind").value, key_or_path: $("key").value, value_name: $("valname").value });
    const change = async (path, body, name) => {
      if (!(await runOnAgent(box, path, body, name))) return;
      toast(t("v87Done", "Done."), "ok");
      await again(path.endsWith("write"));
    };
    $("read").addEventListener("click", async () => {
      const r = await runOnAgent(box, "/api/v59/config/read", what(), label);
      if (r) $("old").value = r.output;
    });
    $("write").addEventListener("click", () => change("/api/v59/config/write", { ...what(), old_value: $("old").value, new_value: $("new").value }, label));
    box.querySelectorAll("[data-v59-rb]").forEach((b) => b.addEventListener("click", () => change("/api/v59/config/rollback", { snapshot_id: b.dataset.v59Rb, agent_id: b.dataset.aid }, t("v74DcRollback", "Rollback"))));
  }

  addTab("config", () => t("v74DcTabConfig", "Registry / Config"), render);
})();

/* Z9 Control Center — A tab of the window "Deep Control": USB drives allowed or blocked on an endpoint, and its role as server or workstation. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, rmmHeaders, fetchJson, postJson, press } = window.LanMapCore;
  const { addTab, agentOf, chosen, agentSelect, statusLine, refreshSelects, runOnAgent, roleName } = window.LanMapDeepControl;

  const usbText = (mode, until) => (mode === "removable_blocked" ? t("dcUsbBlocked", "blocked")
          : mode === "all_usb_disabled_server" ? t("dcUsbAllOff", "all USB ports are off")
            : mode === "temp_30m_grant" && until ? t("dcUsbUntil", "allowed until {time}", { time: window.LanNocEpTools.when(until) })
              : t("dcUsbAllow", "allowed"));

  function render(box) {
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("shield", 14)} ${esc(t("v59UsbTitle", "USB & Removable Media Guard + Server Role Control"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              ${agentSelect("v59-usb-agent")}
              <select id="v59-usb-role">
                <option value="server">${esc(t("v74DcRoleSetServer", "Set Role: Server (Manual Lock)"))}</option>
                <option value="workstation">${esc(t("v74DcRoleSetWorkstation", "Set Role: Workstation (Manual Lock)"))}</option>
                <option value="auto">${esc(t("v74DcRoleAuto", "Role: Auto-Detect"))}</option>
              </select>
              <button type="button" class="btn xs" id="v59-usb-setrole">${esc(t("v74DcApplyRole", "Apply Role"))}</button>
            </div>
            <div id="v59-usb-now" style="font-size:12.5px;font-weight:600"></div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn xs primary" data-usb-act="disable_removable">${esc(t("v74DcUsbDisableRemovable", "Disable USB Removable Storage"))}</button>
              <button type="button" class="btn xs" data-usb-act="grant_temp_30m">${esc(t("v74DcUsbGrantTemp", "Grant Temp USB Access (30 min)"))}</button>
              <button type="button" class="btn xs" data-usb-act="enable_removable">${esc(t("v74DcUsbReEnable", "Re-Enable USB Storage"))}</button>
            </div>
            <div style="padding:10px;border:1px solid rgba(239,68,68,.5);border-radius:8px;background:rgba(239,68,68,.07);display:flex;flex-direction:column;gap:6px">
              <strong style="font-size:12px;color:#f87171">${esc(t("v74DcUsbFullTitle", "Server-Only Full USB Port Disable (Includes HID)"))}</strong>
              <label style="display:flex;align-items:center;gap:6px;font-size:11.5px;cursor:pointer">
                <input type="checkbox" id="v59-usb-hid-chk" />
                <span>${esc(t("v74DcUsbHidConfirm", "I confirm this endpoint is a Server and disabling all USB ports will lock out local USB keyboards/mice."))}</span>
              </label>
              <div><button type="button" class="btn xs" id="v59-usb-full-off" style="color:#f87171;border-color:#ef4444">${esc(t("v74DcUsbDisableAll", "Disable ALL USB Ports (Server Only)"))}</button></div>
            </div>
            ${statusLine}
          </div>
    `;
    const showUsb = async () => {
      const line = box.querySelector("#v59-usb-now"), id = chosen();
      line.textContent = "";
      if (!id) return;
      box.querySelector("#v59-usb-role").value = agentOf(id)?.device_role === "server" ? "server" : "workstation";
      let text;
      try {
        const d = await fetchJson(`/api/v59/usb/policy?agent_id=${encodeURIComponent(id)}`, { headers: rmmHeaders() });
        text = t("dcUsbNow", "USB drives now: {state}", { state: usbText(d.policy?.mode, d.policy?.temp_grant_expires_at) })
          + (d.pending ? ` · ${t("v68OpWaiting", "Queued: waiting for the endpoint to pick it up…")}` : "");
      } catch (e) { text = `⚠️ ${trMsg(e.message)}`; }
      if (id === chosen()) line.textContent = text;
    };
    showUsb();
    // The confirmation for all USB ports holds for one endpoint only.
    box.agentChanged = () => { box.querySelector("#v59-usb-hid-chk").checked = false; showUsb(); };
    press(box.querySelector("#v59-usb-setrole"), async () => {
      const id = chosen();
      const r = await postJson("/api/v59/agent/role", { agent_id: id, role: box.querySelector("#v59-usb-role").value, locked: true });
      const own = agentOf(id);
      if (own) own.device_role = r.device_role;
      refreshSelects();
      showUsb();
      toast(`${t("v87Done", "Done.")} ${roleName(r.device_role)}`, "ok");
    });
    const act = async (btn, body) => {
      await runOnAgent(box, "/api/v59/usb/policy", { agent_id: chosen(), ...body }, btn.textContent.trim());
      showUsb();
    };
    box.querySelectorAll("[data-usb-act]").forEach((b) => b.addEventListener("click", () => act(b, { action: b.dataset.usbAct })));
    box.querySelector("#v59-usb-full-off").addEventListener("click", (ev) => act(ev.currentTarget, { action: "disable_all_usb_server", confirm_hid_lockout: box.querySelector("#v59-usb-hid-chk").checked }));
  }

  addTab("usb", () => t("v74DcTabUsb", "USB Guard"), render);
})();

/* Z9 Control Center — A tab of the window "Deep Control": FileVault, SIP, Gatekeeper, firewall and MDM of the Macs, and their recovery keys. */
(() => {
  "use strict";

  const { t, esc, ico, rmmHeaders, fetchJson, postConfirmed, press } = window.LanMapCore;
  const { addTab, agentOf } = window.LanMapDeepControl;

  // Not reported is neither on nor off.
  const flag = (name, on, off = "warn") => `<span class="badge ${on === true ? "ok" : on === false ? off : ""}">${esc(name)} ${esc(on === true ? t("v74DcOn", "ON") : on === false ? t("v74DcOff", "OFF") : t("unknown", "Unknown"))}</span>`;

  async function render(box) {
    const post = await fetchJson("/api/v59/macos/posture", { headers: rmmHeaders() });
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("key", 14)} ${esc(t("v59MacTitle", "macOS FileVault Escrow & SIP / Gatekeeper / MDM Posture"))}</h4>
            ${(post.items || []).map((m) => `
              <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px">
                <div>
                  <b>${esc(m.hostname || m.agent_id)}</b> ·
                  ${flag("FileVault:", m.filevault_enabled, "err")}
                  ${flag("SIP:", m.sip_enabled)}
                  ${flag("Gatekeeper:", m.gatekeeper_enabled)}
                  ${flag(t("v74DcFirewall", "Firewall:"), m.firewall_enabled)}
                  ${m.mdm_enrolled && m.mdm_vendor ? `<span class="badge ok">MDM: ${esc(m.mdm_vendor)}</span>` : flag("MDM:", m.mdm_enrolled, "")}
                </div>
                ${m.has_escrow_key ? `<button type="button" class="btn xs" data-fv-rev="${esc(m.agent_id)}">${esc(t("v74DcRevealPrk", "Reveal PRK ({hint})").replace("{hint}", m.key_hint ?? ""))}</button>` : ""}
              </div>
            `).join("") || `<div class="hint">${esc(t("dcNoMacs", "No Mac has the agent yet."))}</div>`}
          </div>
    `;
    box.querySelectorAll("[data-fv-rev]").forEach((b) => press(b, async () => {
      const r = await postConfirmed("/api/v59/macos/filevault/reveal", { agent_id: b.dataset.fvRev, reason: "RMM Console Reveal" }, "FileVault");
      if (r) window.LanMapUI.alert(`FileVault PRK (${agentOf(r.agent_id)?.hostname || r.agent_id}):\n${r.recovery_key}`);
    }));
  }

  addTab("macos", () => "macOS FileVault", render);
})();

/* Z9 Control Center — The app store, a tab of the window "Deep Control": installs or removes an app on one endpoint, a group or all of them. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, rmmHeaders, fetchJson, postJson, postConfirmed, drawCard, press, askDelete } = window.LanMapCore;
  const { addTab, target, targetSelect } = window.LanMapDeepControl;
  const MANAGERS = ["winget", "choco", "apt", "dnf", "pacman", "zypper", "apk", "flatpak", "snap", "brew"];

  const parseTarget = (val) => {
          if (!val) return null;
          if (val === "__all__") return {};
          if (val.startsWith("os:")) return { os_filter: val.slice(3) };
          if (val.startsWith("role:")) return { role_filter: val.slice(5) };
          if (val.startsWith("grp:")) return { group_id: val.slice(4) };
          return { agent_ids: [val] };
        };

  async function render(box, again, fresh) {
    const cat = await fetchJson("/api/v59/software-catalog", { headers: rmmHeaders() });
    drawCard(box, `
          <div class="settings-card" style="margin:0;gap:10px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <h4 style="margin:0">${ico("box", 14)} ${esc(t("v59AppsTitle", "Zero-Touch Software Deployment Catalog"))}</h4>
              ${targetSelect("v59-app-agent")}
            </div>
            <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-wrap:wrap;gap:6px;align-items:center">
              <select id="v59-cust-mgr" aria-label="${esc(t("v78ColPkgMgrs", "Package managers"))}" style="width:120px">${MANAGERS.map((m) => `<option value="${m}">${m}</option>`).join("")}</select>
              <input id="v59-cust-pkg" type="text" placeholder="${esc(t("v74DcPkgIdPh", "Package ID (e.g. sysinternals, VideoLAN.VLC, htop)"))}" style="flex:1.4;min-width:190px" />
              <input id="v59-cust-name" type="text" placeholder="${esc(t("v74DcDisplayNamePh", "Display Name (optional)"))}" style="flex:1;min-width:140px" />
              <button type="button" class="btn xs primary" id="v59-cust-install">${esc(t("v74DcInstallNow", "Install Now"))}</button>
              <button type="button" class="btn xs" id="v59-cust-add">${esc(t("v74DcAddToCatalog", "+ Add to Catalog"))}</button>
            </div>
            <div id="v78-appstore-status" role="status" style="display:none;padding:7px 10px;border-radius:8px;font-size:12px;font-weight:600"></div>
            <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:8px">
              ${(cat.catalog || []).map((a) => `
                <div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:6px">
                  <div style="font-weight:700;font-size:12.5px">${esc(a.name)} <span class="badge" style="font-size:10px">${esc(a.category)}</span></div>
                  <div class="hint" style="font-size:10.5px">${MANAGERS.map((k) => a[k] && `${k}:${a[k]}`).filter(Boolean).join(" · ")}</div>
                  <div style="display:flex;gap:6px;margin-top:auto">
                    <button type="button" class="btn xs primary" data-app-act="install" data-app-id="${esc(a.id)}">${esc(t("v74DcInstall", "Install"))}</button>
                    <button type="button" class="btn xs" data-app-act="uninstall" data-app-id="${esc(a.id)}">${esc(t("v74DcUninstall", "Uninstall"))}</button>
                    ${a.own ? `<button type="button" class="btn xs" data-app-del="${esc(a.id)}" title="${esc(t("v24DelBtn", "Delete"))}" aria-label="${esc(t("v24DelBtn", "Delete"))}" style="margin-left:auto">${ico("trash", 12)}</button>` : ""}
                  </div>
                </div>
              `).join("")}
            </div>
          </div>
    `, fresh);
    const $ = (id) => box.querySelector(`#v59-${id}`);
    $("app-agent").value = target(); // an endpoint that is gone: nothing is chosen
    const say = (msg, ok = true) => {
      const el = box.querySelector("#v78-appstore-status");
      el.style.display = "block";
      el.style.background = ok ? "rgba(34,197,94,0.12)" : "rgba(239,68,68,0.12)";
      el.style.border = ok ? "1px solid rgba(34,197,94,0.45)" : "1px solid rgba(239,68,68,0.45)";
      el.style.color = ok ? "#4ade80" : "#f87171";
      el.textContent = (ok ? "✓ " : "✕ ") + msg;
      if (!box.isConnected) toast(msg, ok ? "ok" : "err");  // another tab is open by now
    };
    const nameOf = (id) => (cat.catalog || []).find((a) => a.id === id)?.name || id;
    const deploy = async (btn, body, app, done) => {
      const sel = $("app-agent");
      const tgt = parseTarget(sel.value);
      if (!tgt) { say(t("epErrNoTargets", "Pick at least one endpoint."), false); return; }
      if (!tgt.agent_ids && !(await window.LanMapUI.confirm(t("dcAppConfirm", "{act}: {app} → {target}. Continue?", { act: btn.textContent.trim(), app, target: sel.selectedOptions[0].textContent }), { danger: body.action === "uninstall" }))) return;
      try {
        const r = await postConfirmed("/api/v59/software/deploy", { ...body, ...tgt }, t("v59AppsTitle", "Zero-Touch Software Deployment Catalog"));
        if (!r) return;
        const rows = r.deployment?.results || [];
        const n = rows.filter((x) => x.status === "queued").length;
        const skipped = rows.filter((x) => x.status === "skipped").length;
        say(done(n) + (skipped ? ` · ${t("dcAppSkipped", "{n} skipped: the app has no package for their system.", { n: skipped })}` : ""), n > 0);
      } catch (e) { say(trMsg(e.message), false); }
    };
    const typedApp = () => {
      const pkg = $("cust-pkg").value.trim();
      if (!pkg) say(t("v74DcToastEnterPkg", "Enter a package ID first"), false);
      return { mgr: $("cust-mgr").value, pkg };
    };
    press($("cust-install"), async (ev) => {
      const { mgr, pkg } = typedApp();
      if (pkg) await deploy(ev.currentTarget || $("cust-install"), { action: "install", custom_pkg: pkg, pkg_manager: mgr }, pkg, (n) => t("v74DcToastQueuedPkgInstall", "Queued {mgr} install {pkg} on {n} endpoint(s)", { mgr, pkg, n }));
    });
    press($("cust-add"), async () => {
      const { mgr, pkg } = typedApp();
      if (!pkg) return;
      const name = $("cust-name").value.trim() || pkg;
      await postJson("/api/v59/software/save", { name, category: "Custom", [mgr]: pkg });
      toast(t("v74DcToastAddedCatalog", "Added {name} ({mgr}:{pkg}) to catalog", { name, mgr, pkg }), "ok");
      await again(true);
    });
    box.querySelectorAll("[data-app-act]").forEach((b) => press(b, () => deploy(b, { app_id: b.dataset.appId, action: b.dataset.appAct }, nameOf(b.dataset.appId),
      (n) => t("v74DcToastQueuedAct", "Queued {act} on {n} endpoint(s)", { act: b.textContent.trim(), n }))));
    box.querySelectorAll("[data-app-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(nameOf(b.dataset.appDel)))) return;
      await postJson("/api/v59/software/remove", { id: b.dataset.appDel });
      await again();
    }));
  }

  addTab("apps", () => t("v74DcTabApps", "App Store"), render);
})();

/* Z9 Control Center — The settings card for the private CA: its root certificate and key backup, and the certificates signed with it. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, postConfirmed, saveFile, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;

  const cardTitle = () => t("v71CaTitle", "Private CA for Your LAN");
  const savePem = (name, text) => saveFile(name, new Blob([text], { type: "application/x-pem-file" }));
  const askPassphrase = (text) => window.LanMapUI.prompt(text, "", { title: cardTitle(), type: "password" });

  async function mountCaCard(fresh) {
    const card = newSettingsCard("settings-v62-ca-card", "security");
    if (!card) return;
    const st = await loadOrSay(card, `${ico("lock", 16)} ${esc(cardTitle())}`, "/api/v62/ca/status", mountCaCard);
    if (!st) return;
    const until = (iso) => esc(t("caUntil", "valid until {date}", { date: String(iso || "").slice(0, 10) }));
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${ico("lock", 16)} ${esc(cardTitle())}</h3>
        <span class="badge ${st.expired ? "err" : st.initialized ? "ok" : ""}">${esc(st.expired ? t("v83SevExpired", "expired") : st.initialized ? t("v43WhActive", "Active") : t("caNotSet", "Not set up"))}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v71CaDesc", "Create your own root certificate and sign HTTPS certificates for switches, NAS and printers with it. Computers that have the root certificate installed trust them."))}</div>
      ${!st.initialized || st.expired ? `
        ${st.expired ? `<div class="hint" style="margin-bottom:8px;color:var(--warn,#f59e0b)">${esc(t("caErrExpired", "The root certificate has expired. Set up a new root CA."))}</div>` : ""}
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="v62-ca-cn" type="text" value="Z9 Control Center Internal Root CA" maxlength="64" style="flex:1;min-width:200px" />
          <button type="button" class="btn xs primary" id="v62-ca-init">${esc(t("v71CaInit", "Initialize Root CA"))}</button>
          <button type="button" class="btn xs" id="v62-ca-import-key">${esc(t("caKeyImportBtn", "Restore Root Key"))}</button>
          <input id="v62-ca-import-file" type="file" accept=".enc" style="display:none" />
        </div>
      ` : `
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:11.5px">
          <span class="hint" style="flex:1;min-width:200px;margin:0"><strong>${esc(st.root_cn)}</strong> · ${until(st.expires_at)}<br><code style="font-size:10px;word-break:break-all">SHA-256 ${esc(st.fingerprint_sha256)}</code></span>
          <button type="button" class="btn xs" id="v62-ca-root">${ico("download", 12)} ${esc(t("caRootDl", "Download root certificate"))}</button>
          <a class="btn xs" href="/api/v62/ca/crl.pem" target="_blank" rel="noopener">${ico("download", 12)} ${esc(t("caCrlDl", "CRL (.pem)"))}</a>
          <button type="button" class="btn xs" id="v62-ca-export-key">${ico("key", 12)} ${esc(t("caKeyExportBtn", "Backup Root Key"))}</button>
          <button type="button" class="btn xs" id="v62-ca-import-key">${esc(t("caKeyImportBtn", "Restore Root Key"))}</button>
          <input id="v62-ca-import-file" type="file" accept=".enc" style="display:none" />
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <input id="v62-crt-cn" type="text" placeholder="${esc(t("caNamePh", "Name or IP address"))}" aria-label="${esc(t("caNamePh", "Name or IP address"))}" style="flex:1;min-width:170px" />
          <input id="v62-crt-sans" type="text" placeholder="${esc(t("caSansPh", "More names or IP addresses, separated by commas"))}" aria-label="${esc(t("caSansPh", "More names or IP addresses, separated by commas"))}" style="flex:1;min-width:170px" />
          <button type="button" class="btn xs primary" id="v62-crt-issue">${esc(t("v71CaIssue", "Issue Cert"))}</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px;max-height:280px;overflow:auto">
          ${(st.certs || []).map((c) => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
              <div><strong>${esc(c.common_name)}</strong> <span class="badge ${c.status === "active" && c.days_left >= 0 ? "ok" : "err"}">${esc(c.status !== "active" ? t("caRevoked", "revoked") : c.days_left < 0 ? t("v83SevExpired", "expired") : t("v43WhActive", "Active"))}</span> <span class="hint">${until(c.expires_at)}</span>${c.status === "active" && c.days_left >= 0 && c.days_left < 30 ? ` <span class="badge warn">${esc(t("ipamDays", "{n} days", { n: c.days_left }))}</span>` : ""}</div>
              ${c.status === "active" ? `<button type="button" class="btn xs v62-crt-rev" data-cid="${esc(c.cert_id)}" data-name="${esc(c.common_name)}">${esc(t("caRevokeBtn", "Mark as revoked"))}</button>` : ""}
            </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v71CaNone", "No internal certificates issued yet."))}</div>`}
        </div>
      `}
    `, fresh);

    const val = (id) => card.querySelector(`#v62-${id}`).value;
    const work = (id, fn) => press(card.querySelector(`#v62-${id}`), fn);
    work("ca-init", async () => {
      if (await postConfirmed("/api/v62/ca/init", { root_cn: val("ca-cn") }, cardTitle())) await mountCaCard(true);
    });
    work("ca-root", () => savePem("z9-root-ca.crt", st.root_pem));
    work("ca-export-key", async () => {
      const passphrase = await askPassphrase(t("caKeyPassPrompt", "Enter a passphrase (at least 8 characters) to encrypt the root key backup:"));
      if (!passphrase) return;
      const r = await postConfirmed("/api/v62/ca/export-key", { passphrase }, cardTitle());
      if (r) saveFile(r.filename || "z9-private-ca-root.enc", new Blob([Uint8Array.from(atob(r.data_b64), (ch) => ch.charCodeAt(0))]));
    });
    const file = card.querySelector("#v62-ca-import-file");
    card.querySelector("#v62-ca-import-key").addEventListener("click", () => file.click());
    file.addEventListener("change", async () => {
      const f = file.files[0];
      if (!f) return;
      const data = new Uint8Array(await f.arrayBuffer());
      file.value = "";
      if (st.initialized && !(await window.LanMapUI.confirm(t("caErrReplace", "This server already has a root certificate. If the backup holds another one, it replaces this one, and the key of this one is gone for good."), { danger: true }))) return;
      const passphrase = await askPassphrase(t("caKeyPassRestore", "Enter the passphrase of this root key backup:"));
      if (!passphrase) return;
      try {
        if (await postConfirmed("/api/v62/ca/import-key", { data_b64: btoa([...data].map((b) => String.fromCharCode(b)).join("")), passphrase, replace: Boolean(st.initialized) }, cardTitle())) await mountCaCard(true);
      } catch (e) { toast(trMsg(e.message), "err"); }
    });
    work("crt-issue", async () => {
      const r = await postConfirmed("/api/v62/ca/issue", { common_name: val("crt-cn"), sans: val("crt-sans") }, cardTitle());
      if (!r) return;
      const name = r.cert.common_name.replace(/^\*/, "wildcard").replace(/[^\w.-]/g, "_");
      savePem(`${name}.crt`, r.cert_pem);
      savePem(`${name}.key`, r.key_pem);
      toast(t("caIssued", "Certificate and key downloaded. The key is not stored here, so keep it safe."), "ok");
      await mountCaCard(true);
    });
    card.querySelectorAll(".v62-crt-rev").forEach((b) => press(b, async () => {
      if (!(await window.LanMapUI.confirm(t("caRevokeQ", "Mark {name} as revoked? This is only a note in this list: devices accept the certificate until it expires.", { name: b.dataset.name }), { danger: true }))) return;
      if (await postConfirmed("/api/v62/ca/revoke", { cert_id: b.dataset.cid }, cardTitle())) await mountCaCard();
    }));
  }

  keepCard(mountCaCard);
  window.LanMapHelp.registerTopic("private_ca", "v90HelpTPrivateCa", "Private CA", [
      ["v90HelpPrivateCa1", "Cloud backups do not include the Private CA root key by default. Use Encrypted Key Backup (Step-Up required) to export a passphrase-protected copy of private_ca/root.key.pem so you can restore the CA without reinstalling a new root on every device."],
      ["v90HelpPrivateCa2", "Revoked certificates are published in the signed X.509 v2 Certificate Revocation List at /api/v62/ca/crl.pem and /api/v62/ca/crl.der so clients and proxies checking the CRL reject revoked certificates immediately."],
  ], () => {
      const card = document.getElementById("settings-v62-ca-card");
      return Boolean(card && !card.classList.contains("hidden") && card.offsetParent && document.activeElement && card.contains(document.activeElement));
  });
})();

/* Z9 Control Center — The settings card for Remote Desktop over WebRTC, off by default. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;
  const URL = "/api/v56/rmm-agent/rd/webrtc-config";

  async function mountWebrtcCard(fresh) {
    const card = newSettingsCard("settings-v88-rdwebrtc-card", "rmm");
    if (!card) return;
    const title = `${ico("monitor", 16)} ${esc(t("v88RdRtcTitle", "Remote Desktop: WebRTC"))}`;
    const cfg = await loadOrSay(card, title, URL, mountWebrtcCard, rmmHeaders());
    if (!cfg) return;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v88-rtc-en" ${cfg.enabled ? "checked" : ""} /> ${esc(t("v88RdRtcEnable", "Try WebRTC first"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:6px">${esc(t("v88RdRtcDesc", "Off by default. When on, each Remote Desktop session first tries a direct WebRTC connection between your browser and the endpoint before using the normal connection through this server."))}</div>
      <div class="hint" style="font-size:11.5px;margin-bottom:6px">${esc(t("v88RdRtcPrivacy", "To find a direct path, your browser contacts STUN servers (Cloudflare and Google unless you set your own), which see your public IP address. A direct connection can also reveal your IP address to the endpoint's network."))}</div>
      <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v88RdRtcAgentNote", "Only agents that report WebRTC support can answer. With other agents, or when no direct connection is made within about 4 seconds, the session uses the normal connection."))}</div>
      <button type="button" class="btn xs primary" id="v88-rtc-save">${esc(t("v82SaveBtn", "Save"))}</button>
    `, fresh);
    press(card.querySelector("#v88-rtc-save"), async () => {
      await postJson(URL, { enabled: card.querySelector("#v88-rtc-en").checked });
      toast(t("v88RdRtcSaved", "Remote Desktop WebRTC setting saved."), "ok");
      await mountWebrtcCard(true);
    });
  }

  keepCard(mountWebrtcCard);
})();

/* Z9 Control Center — The settings card for updates of common apps on the endpoints: a rule for each app, the schedule, a preview and a run now. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, postJson, postConfirmed, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.LanMapCore;

  async function mountAppPatchingCard(fresh) {
    const card = newSettingsCard("settings-v62-apppatch-card", "rmm");
    if (!card) return;
    const title = `${ico("download", 16)} ${esc(t("v71ApTitle", "Third-Party App Auto-Patching (winget / apt / brew)"))}`;
    const pol = await loadOrSay(card, title, "/api/v62/app-patching/policy", mountAppPatchingCard, rmmHeaders());
    if (!pol) return;
    const [, day = "Sun", time = "03:00"] = /^(?:([A-Za-z]{3})[a-z]*\s+)?(\d{1,2}:\d{2})$/.exec(String(pol.maintenance_window || "").trim()) || [];
    const dayName = (i) => new Intl.DateTimeFormat(window.LanMapI18n?.getLang?.() || "en", { weekday: "long", timeZone: "UTC" }).format(new Date(Date.UTC(2024, 0, 1 + i)));
    const shown = card.querySelector("#v62-ap-out")?.textContent || "";  // the preview stays when the card is drawn again
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v62-ap-en" ${pol.enabled ? "checked" : ""} /> ${esc(t("v74ApEnabled", "Run on schedule"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v71ApDesc", "Keep common third-party apps up to date on the endpoints, with a rule for each app."))}</div>
      <div class="hint" style="font-size:11.5px;margin:0 0 6px">${esc(t("v74ApPerAppHint", "Per app: ticked = updated automatically, unticked = never updated by Z9 Control Center. A single endpoint can also be left out from its endpoint page (Installed apps)."))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px;margin-bottom:8px">
        ${(pol.apps || []).map((a) => `
          <label class="check-row" style="padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px;justify-content:space-between;${a.rule === "block" ? "opacity:.7" : ""}">
            <span><input type="checkbox" class="v62-ap-cb" id="v62-ap-app-${esc(a.id)}" data-aid="${esc(a.id)}" ${a.rule !== "block" ? "checked" : ""} /> ${esc(a.name)}</span>
            <span style="display:flex;gap:4px;align-items:center">
              <span class="badge" style="font-size:9.5px">${esc(a.rule === "block" ? t("v74ApNever", "never update") : t("v74ApAuto", "auto-update"))}</span>
            </span>
          </label>`).join("")}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:12px">
        <label style="display:flex;align-items:center;gap:6px">${esc(t("v74ApCadence", "Schedule"))}
          <select id="v62-ap-cad"><option value="weekly" ${pol.cadence !== "daily" ? "selected" : ""}>${esc(t("v56RmmInt10080", "Weekly"))}</option><option value="daily" ${pol.cadence === "daily" ? "selected" : ""}>${esc(t("v56RmmInt1440", "Daily"))}</option></select>
        </label>
        <label style="display:flex;align-items:center;gap:6px">${esc(t("v74ApWindow", "Maintenance window (server time)"))}
          <select id="v62-ap-day" aria-label="${esc(t("v74ApWindow", "Maintenance window (server time)"))}" ${pol.cadence === "daily" ? "hidden" : ""}>${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d, i) => `<option value="${d}" ${d.toLowerCase() === day.toLowerCase() ? "selected" : ""}>${esc(dayName(i))}</option>`).join("")}</select>
          <input id="v62-ap-win" type="time" value="${esc(time.padStart(5, "0"))}" required />
        </label>
      </div>
      <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v74ApHow", "Ticked apps are updated where they are installed (winget on Windows, Homebrew on macOS, apt on Linux), on every online endpoint that allows remote execution. Apps that are not installed are never added."))}
        ${pol.last_run_at ? `<br>${esc(t("v74ApLast", "Last run"))}: ${esc(window.LanMapI18n?.formatTs?.(pol.last_run_at) || pol.last_run_at)}${pol.last_run_result && pol.last_run_result.sent != null ? ` · ${esc(t("v74ApSentTo", "sent to {n} endpoint(s)").replace("{n}", pol.last_run_result.sent))}` : ""}` : ""}</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v62-ap-save">${esc(t("v71ApSave", "Save App Policy"))}</button>
        <button type="button" class="btn xs" id="v62-ap-dry">${esc(t("v74ApPreview", "Preview scripts"))}</button>
        <button type="button" class="btn xs" id="v62-ap-run">${ico("play", 12)} ${esc(t("v74ApRunNow", "Update now"))}</button>
      </div>
      <pre id="v62-ap-out" style="display:none;margin:8px 0 0;max-height:260px;overflow:auto;padding:8px;border-radius:8px;background:var(--panel2);border:1px solid var(--border);font-size:11px;white-space:pre-wrap"></pre>
    `, fresh);

    const $ = (id) => card.querySelector(`#v62-ap-${id}`);
    const showOut = (text) => { $("out").textContent = text; $("out").style.display = text ? "block" : "none"; };
    const showDay = () => { $("day").hidden = $("cad").value === "daily"; };
    if (fresh !== true) showOut(shown);
    showDay();
    $("cad").addEventListener("change", showDay);
    // The preview and the run follow the ticks on the screen, saved or not.
    const ticked = () => Object.fromEntries([...card.querySelectorAll(".v62-ap-cb")].map((cb) => [cb.dataset.aid, cb.checked ? "allow" : "block"]));
    press($("save"), async () => {
      await postJson("/api/v62/app-patching/policy", { enabled: $("en").checked, rules: ticked(), cadence: $("cad").value, maintenance_window: `${$("day").value} ${$("win").value}` });
      toast(t("v74ApSaved", "App patching policy saved."), "ok");
      await mountAppPatchingCard(true);
    });
    press($("dry"), async () => {
      const scripts = (await postJson("/api/v62/app-patching/run", { dry_run: true, rules: ticked() })).scripts || {};
      showOut(["windows", "macos", "linux"].map((k) => `# ${k}\n${scripts[k] || "–"}`).join("\n\n"));
    });
    press($("run"), async () => {
      if (!(await window.LanMapUI.confirm(t("v74ApRunQ", "Update the ticked apps now on every online endpoint that allows remote execution?")))) return;
      const r = await postConfirmed("/api/v62/app-patching/run", { dry_run: false, rules: ticked() }, t("v74ApRunNow", "Update now"));
      if (r) toast(t("v90SchedSent", "Sent to {n} endpoint(s), skipped {s}", { n: r.sent ?? 0, s: r.skipped ?? 0 }), "ok");
    });
  }

  keepCard(mountAppPatchingCard);
})();

/* Z9 Control Center — Address tools on the IPAM page: a subnet calculator, addresses that have been offline for long, and the DNS export. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, fetchJson, errorFrom, saveFile, drawCard, press } = window.LanMapCore;

  function mountIpamTools() {
    const view = document.getElementById("ipam-view");
    if (!view) return;
    let box = document.getElementById("v62-ipam-tools");
    if (!box) {
      box = document.createElement("div");
      box.id = "v62-ipam-tools";
      box.className = "ipam-card";
      box.style.cssText = "margin-bottom:14px";
      view.prepend(box);
    }
    const gateway = String(window.LanMapApp?.getData?.()?.meta?.gateway || "");
    const network = /^\d+\.\d+\.\d+\.\d+$/.test(gateway) ? gateway.replace(/\d+$/, "0/24") : "";
    drawCard(box, `
      <div class="settings-card-head" style="margin-bottom:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("network", 15)} ${esc(t("v62IpamTitle", "CIDR Subnet Calculator, Stale-IP Reclamation & DNS Zone Export"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <input id="v62-dns-dom" type="text" value="lan.local" aria-label="${esc(t("ipamDomain", "DNS domain"))}" title="${esc(t("ipamDomain", "DNS domain"))}" style="width:110px;font-family:monospace;font-size:11.5px" />
          <input id="v62-dns-ns" type="text" value="${esc(gateway)}" placeholder="ns1" aria-label="${esc(t("ipamNsIp", "IP address of the name server"))}" title="${esc(t("ipamNsIp", "IP address of the name server"))}" style="width:96px;font-family:monospace;font-size:11.5px" />
          <button type="button" class="btn xs" data-dns="bind" data-file="lan.zone">BIND</button>
          <button type="button" class="btn xs" data-dns="pihole" data-file="pihole-dnsmasq.conf">Pi-hole / dnsmasq</button>
          <button type="button" class="btn xs" data-dns="adguard" data-file="adguard-rewrites.txt">AdGuard</button>
          <button type="button" class="btn xs" data-dns="csv" data-file="dhcp-dns-export.csv">CSV</button>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <input id="v62-cidr-in" type="text" value="${esc(network)}" placeholder="10.0.0.0/24" aria-label="CIDR" style="width:170px;font-family:monospace" />
        <input id="v62-cidr-split" type="number" min="1" max="128" placeholder="${esc(t("v62IpamSplitPh", "Split /prefix (e.g. 26)"))}" style="width:160px" />
        <button type="button" class="btn xs primary" id="v62-cidr-go">${esc(t("v62IpamCalcBtn", "Calculate"))}</button>
        <button type="button" class="btn xs" id="v62-stale-go">${esc(t("v62IpamStaleBtn", "Find Stale IPs (>60d)"))}</button>
      </div>
      <div id="v62-ipam-out" class="hint" role="status" style="margin-top:8px;font-size:12px"></div>
    `);
    const val = (id) => box.querySelector(`#v62-${id}`).value.trim();
    // Runs a button's work and shows its answer, HTML, or what went wrong.
    const work = (el, fn) => press(el, async () => {
      const out = box.querySelector("#v62-ipam-out");
      try { out.innerHTML = await fn(); } catch (e) { out.textContent = `❌ ${trMsg(e.message)}`; }
    });
    box.querySelectorAll("[data-dns]").forEach((b) => work(b, async () => {
      const q = new URLSearchParams({ format: b.dataset.dns, domain: val("dns-dom") || "lan.local", ns: val("dns-ns") });
      const r = await fetch(`/api/v62/ipam/export-dns?${q}`, { headers: authHeaders() });
      if (!r.ok) throw errorFrom(await r.json().catch(() => ({})), r.status);
      saveFile(b.dataset.file, await r.blob());
      return "";
    }));
    work(box.querySelector("#v62-cidr-go"), async () => {
      const r = await fetchJson(`/api/v62/ipam/calc?cidr=${encodeURIComponent(val("cidr-in"))}&split=${encodeURIComponent(val("cidr-split"))}`, { headers: authHeaders() });
      const splitErr = r.split_error ? window.LanMapCore.serverText(r.split_error_key, r.split_error, r.split_error_params) : "";
      return `<strong>${esc(r.cidr)}</strong> · ${esc(t("ipamRange", "Mask {mask} · usable {first} – {last} · {n} hosts", { mask: r.netmask, first: r.first_usable, last: r.last_usable, n: r.usable_text }))}${splitErr ? `<div style="margin-top:4px;color:var(--warn,#f59e0b)">${esc(splitErr)}</div>` : ""}${r.subnets?.length ? `<div style="margin-top:4px">${esc(t("ipamNets", "Subnets: {n}", { n: r.subnet_total }))} · <code>${esc(r.subnets.slice(0, 16).join(", "))}${r.subnet_total > 16 ? ", …" : ""}</code></div>` : ""}`;
    });
    work(box.querySelector("#v62-stale-go"), async () => {
      const r = await fetchJson("/api/v62/ipam/stale?days=60", { headers: authHeaders() });
      return r.count
          ? `${esc(t("ipamStale", "Offline for more than 60 days: {n}", { n: r.count }))} · ${r.items.slice(0, 10).map((x) => `<code>${esc(x.ip)}</code> (${esc(x.label)}, ${esc(t("ipamDays", "{n} days", { n: x.days_offline }))})`).join(", ")}${r.count > 10 ? ", …" : ""}`
          : esc(t("ipamNoStale", "No address has been offline for more than 60 days."));
    });
  }

  document.getElementById("tab-ipam")?.addEventListener("click", () => setTimeout(mountIpamTools, 150));
  window.addEventListener("lanmap:langchange", () => { if (document.getElementById("v62-ipam-tools")) mountIpamTools(); });
})();

/* Z9 Control Center — The window for WAN traceroute and packet capture (Tools): the route to a target, a capture on an endpoint, and a
 * capture file read in the browser. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, rmmHeaders, fetchJson, postJson, postConfirmed, errorFrom, serverText, moreRows, press } = window.LanMapCore;
  const SEGMENTS = { timeout: ["v88ProbeNoAnswer", "no answer"], Destination: ["v41CfgTarget", "Target"], "ISP First Hop": ["traceIsp", "Provider"], "IXP / Transit": ["traceTransit", "Internet"] };
  const STATES = { queued: ["v56CmdStQueued", "queued"], running: ["v56CmdStRunning", "running"], done: ["v56CmdStCompleted", "completed"], failed: ["v56CmdStFailed", "failed"], cancelled: ["v64CmdStCancelled", "cancelled"], unknown: ["v69StUnknown", "Unknown"] };

  function open() {
    const wrap = document.createElement("div");
    wrap.style.cssText = "width:100%;max-width:100%;box-sizing:border-box;display:flex;flex-direction:column;gap:14px";
    const secs = t("pcapSecs", "Seconds (10–60)");
    const flt = t("pcapFilter", "Filter, for example tcp port 443");
    wrap.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:8px">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <input id="v62-tr-tgt" type="text" value="1.1.1.1" aria-label="${esc(t("v41CfgTarget", "Target"))}" style="flex:1;min-width:160px;font-family:monospace" />
          <button type="button" class="btn xs primary" id="v62-tr-run" style="white-space:nowrap">${esc(t("traceRun", "Run traceroute"))}</button>
        </div>
        <div id="v62-tr-out" class="hint" role="status" style="font-size:11.5px;margin:0">${esc(t("v62WanTracePcapDesc", "Pinpoint ISP hop latency spikes with visual WAN traceroute and trigger time-boxed BPF packet captures on any RMM agent."))}</div>
      </div>
      <div style="border-top:1px solid var(--border);padding-top:12px;display:flex;flex-direction:column;gap:8px">
        <div style="font-size:12.5px;font-weight:700">${esc(t("v71PcapTitle", "Live Packet Capture (PCAP)"))}</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px">
          <select id="v62-pcap-aid" aria-label="${esc(t("v74RmmColEndpoint", "Endpoint"))}"></select>
          <input id="v62-pcap-bpf" type="text" placeholder="${esc(flt)}" aria-label="${esc(flt)}" title="${esc(flt)}" style="font-family:monospace" />
          <input id="v62-pcap-dur" type="number" value="20" min="10" max="60" title="${esc(secs)}" aria-label="${esc(secs)}" />
        </div>
        <div>
          <button type="button" class="btn xs primary" id="v62-pcap-go">${esc(t("v71PcapGo", "Queue PCAP Capture"))}</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin:0">${esc(t("pcapHint", "The file stays on the endpoint. Fetch it with the endpoint's file manager. Linux and macOS need tcpdump."))}</div>
        <div id="v62-pcap-err" class="hint" role="alert" style="font-size:11.5px;margin:0;color:var(--warn,#f59e0b)"></div>
        <div id="v62-pcap-out" style="display:flex;flex-direction:column;gap:4px;font-size:11.5px"></div>
      </div>
      <div style="padding-top:10px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:6px">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <strong style="font-size:12px;display:inline-flex;align-items:center;gap:5px">${ico("search", 13)} ${esc(t("pcapInspectTitle", "Inspect Capture in Browser (HTTP / DNS / TLS)"))}</strong>
        <label class="btn xs" style="cursor:pointer">
          <input type="file" id="v62-pcap-file" accept=".pcap,.pcapng,.cap" style="display:none" />
          ${esc(t("pcapInspectPick", "Open .pcap / .pcapng"))}
        </label>
      </div>
      <div id="v62-pcap-insp-out" class="hint" style="font-size:11.5px">${esc(t("pcapInspectHint", "Select a .pcap or .pcapng file to inspect HTTP requests, DNS queries, and TLS SNI handshakes without external tools."))}</div>
      </div>
    `;
    const modal = window.LanMapUI.openModal({ title: t("v62WanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"), icon: "activity", maxWidth: "620px", content: wrap });
    const $ = (id) => wrap.querySelector(`#v62-${id}`);
    wireTrace($);
    wireCapture(wrap, $, () => window.LanMapUI.closeModal(modal));
    wireInspector($);
  }

  function wireTrace($) {
    const segment = (s) => (SEGMENTS[s] ? t(...SEGMENTS[s]) : s === "ISP-CGNAT" ? "CGNAT" : s);
    press($("tr-run"), async () => {
      const out = $("tr-out");
      out.textContent = `${t("v41ConRunning", "Running…")} ${t("traceSlow", "This can take up to 45 seconds.")}`;
      try {
        const r = await fetchJson("/api/v62/wan-trace/run", { method: "POST", headers: authHeaders(), timeoutMs: 60000, body: JSON.stringify({ target: $("tr-tgt").value }) });
        out.innerHTML = r.hops.map((h) => `<div>#${h.hop} <code>${esc(h.ip)}</code> · <span class="badge">${esc(segment(h.segment))}</span>${h.ip === "*" ? "" : ` · ${esc(h.rtt_ms)} ms`}${h.loss_pct > 0 && h.loss_pct < 100 ? ` · ${esc(t("traceLoss", "{n}% loss", { n: h.loss_pct }))}` : ""} ${h.spike ? `<span class="badge err">${esc(t("traceSpike", "delay jumps here"))}</span>` : ""}</div>`).join("")
            + (r.reached ? "" : `<div style="margin-top:4px">${esc(t("traceNoReach", "The target did not answer. The last hops may simply ignore the test."))}</div>`);
      } catch (e) { out.textContent = `❌ ${trMsg(e.message)}`; }
    });
  }

  function wireCapture(wrap, $, close) {
    let agents = [], timer = 0, all = false;
    const fail = (e) => { $("pcap-err").textContent = e ? `⚠️ ${trMsg(e.message)}` : ""; };
    $("pcap-go").disabled = true;
    (async () => {
      const pick = $("pcap-aid");
      pick.innerHTML = `<option value="">${esc(t("v24Loading", "Loading…"))}</option>`;
      try {
        agents = ((await fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() })).agents || []).filter((a) => !a.revoked)
          .sort((a, b) => Number(Boolean(b.online)) - Number(Boolean(a.online)) || String(a.hostname).localeCompare(String(b.hostname)));
      } catch (e) { pick.innerHTML = ""; fail(e); return; }
      pick.innerHTML = agents.map((a) => `<option value="${esc(a.agent_id)}">${esc(a.hostname || a.agent_id)}${a.online ? "" : ` (${esc(t("v61Offline", "offline"))})`}</option>`).join("") || `<option value="">${esc(t("pcapNone", "No endpoints yet."))}</option>`;
      $("pcap-go").disabled = !agents.length;
    })();

    const showCaptures = async () => {
      clearTimeout(timer);
      const out = $("pcap-out");
      let caps;
      try { caps = (await fetchJson("/api/v62/pcap/list", { headers: rmmHeaders() })).captures || []; } catch (e) {
        if (!out.children.length) out.innerHTML = `<div class="hint">⚠️ ${esc(trMsg(e.message))}</div>`;
        return;
      }
      const shown = all ? caps : caps.slice(0, 5);
      out.innerHTML = shown.map((c) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px">
          <div style="min-width:0"><strong>${esc(c.hostname)}</strong> <span class="badge ${c.status === "done" ? "ok" : c.status === "failed" ? "err" : ""}">${esc(t(...(STATES[c.status] || STATES.running)))}</span> <span class="hint">${esc(window.LanMapI18n?.formatTs?.(c.created_at) || c.created_at)}${c.size_bytes == null ? "" : ` · ${(c.size_bytes / 1024).toFixed(1)} KB`}</span>
            ${c.status === "done" ? `<div><code style="word-break:break-all">${esc(c.path)}</code></div>` : c.error ? `<div class="hint" style="word-break:break-word">${esc(serverText(c.error_key, c.error, c.error_params))}</div>` : ""}</div>
          ${c.status === "done" ? `<button type="button" class="btn xs v62-pcap-open" data-aid="${esc(c.agent_id)}" data-dir="${esc(c.path.replace(/[\\/][^\\/]*$/, ""))}" style="white-space:nowrap">${ico("folder", 12)} ${esc(t("v69FmTitle", "Files"))}</button>` : ""}
        </div>`).join("")
        + (caps.length > shown.length ? `<button type="button" class="btn xs" id="v62-pcap-more" style="align-self:flex-start">${esc(serverText("listMore", "+{n} more", { n: caps.length - shown.length }))}</button>` : "");
      $("pcap-more")?.addEventListener("click", () => { all = true; showCaptures(); });
      out.querySelectorAll(".v62-pcap-open").forEach((b) => b.addEventListener("click", () => {
        close();
        window.LanMapV55?.openRemoteFileManager(agents.find((a) => a.agent_id === b.dataset.aid) || { agent_id: b.dataset.aid }, [], b.dataset.dir);
      }));
      if (caps.some((c) => ["queued", "running"].includes(c.status) || !STATES[c.status])) timer = setTimeout(() => { if (wrap.isConnected) showCaptures(); }, 4000);
    };
    showCaptures();
    press($("pcap-go"), async () => {
      fail();
      try {
        if (await postConfirmed("/api/v62/pcap/start", { agent_id: $("pcap-aid").value, bpf_filter: $("pcap-bpf").value, duration_sec: Number($("pcap-dur").value || 20) }, t("v71PcapTitle", "Live Packet Capture (PCAP)"))) await showCaptures();
      } catch (e) { fail(e); }
    });
  }

  // HTTP requests, DNS queries and TLS handshakes of a capture file, read by the server
  function wireInspector($) {
    const MAX_MB = 11, ROWS = 80;
    const section = (title, rows, line) => `
      <div style="margin-top:6px"><strong>${title} (${rows.length})</strong>
        <div style="max-height:140px;overflow:auto;border:1px solid var(--border);border-radius:6px;padding:4px 6px;margin-top:3px;font-family:monospace;font-size:11px">
          ${rows.slice(0, ROWS).map((r) => `<div>${esc(r.src)} → ${esc(r.dst)} · ${line(r)}</div>`).join("") || `<div class="hint">—</div>`}${moreRows(rows.length, ROWS)}
        </div>
      </div>`;
    $("pcap-file").addEventListener("change", async (ev) => {
      const file = ev.target.files[0], out = $("pcap-insp-out");
      if (!file) return;
      out.textContent = t("v24Loading", "Loading…");
      try {
        if (file.size > MAX_MB * 1048576) throw errorFrom({ error_key: "pcapErrFile", error: "This file can't be read. Choose a .pcap or .pcapng file of up to {mb} MB.", error_params: { mb: MAX_MB } }, 400);
        const bytes = new Uint8Array(await file.arrayBuffer());
        ev.target.value = "";  // the same file can be opened again
        let bin = "";
        for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
        const res = await postJson("/api/v62/pcap/inspect", { pcap_b64: btoa(bin) });
        out.innerHTML = `<div class="hint">${esc(file.name)} · ${esc(String(res.format || "").toUpperCase())} · ${Number(res.total_packets || 0)} ${esc(t("pcapPacketsWord", "packets"))}</div>`
          + section("HTTP", res.http || [], (r) => `<b>${esc(r.summary || "")}</b> ${r.host ? `(${esc(r.host)})` : ""}`)
          + section("DNS", res.dns || [], (r) => `${esc(r.kind)} <b>${esc(r.name)}</b> [${esc(r.qtype)}] ${esc(r.rcode || "")}`)
          + section("TLS", res.tls || [], (r) => `${esc(r.kind)} (${esc(r.version)}) ${r.sni ? `SNI: <b>${esc(r.sni)}</b>` : ""}`);
      } catch (e) { out.textContent = `❌ ${trMsg(e.message)}`; }
      ev.target.value = "";
    });
  }

  window.LanMapWanTrace = { open };
})();
