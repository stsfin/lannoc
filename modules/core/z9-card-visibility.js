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

  async function open(...pages) {
    try { await Promise.all(pages.map((page) => window.LanMapFeatures.load(page))); } catch (e) { return toast(e.message, "err"); }
    document.getElementById(WINDOW)?.remove();
    let hidden = loadHidden();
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
          <div id="v59-vis-list"></div>
          <div style="display:flex;justify-content:flex-end;gap:8px;padding-top:6px;border-top:1px solid var(--border)">
            <button type="button" class="btn xs" id="v59-vis-showall">${esc(t("v59ShowAllCards", "Show All"))}</button>
            <button type="button" class="btn xs primary" id="v59-vis-done">${esc(t("closeBtn", "Done"))}</button>
          </div>
        </div>
      </div>`;
    document.body.appendChild(win);
    let boxes = [];
    // The cards of a page that has just been loaded arrive one after another.
    const drawList = () => {
      hidden = loadHidden();
      win.querySelector("#v59-vis-list").innerHTML = pages.map(list).join("");
      boxes = [...win.querySelectorAll("[data-vis-card]")];
      boxes.forEach((b) => b.addEventListener("change", keep));
    };
    const arrivals = new MutationObserver(() => (win.isConnected ? drawList() : arrivals.disconnect()));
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
    drawList();
    pages.forEach((page) => arrivals.observe(document.getElementById(PAGES[page][0]), { childList: true }));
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
