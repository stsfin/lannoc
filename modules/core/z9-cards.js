/* Z9 Control Center — Cards of the Stats and Audit pages: their styles (.v24-…, used by many files) and the helpers that add, load and guard one. */
(() => {
  "use strict";

  const { t, esc, trMsg, toast, authHeaders, fetchJson, errorFrom, serverText } = window.LanMapCore;

  function ensureCardStyles() {
    if (document.getElementById("lanmap-v24-css")) return;
    const st = document.createElement("style");
    st.id = "lanmap-v24-css";
    st.textContent = `
      .v24-card { margin-top: 16px; padding: 14px 16px; border-radius: 12px; background: var(--panel, #111827); border: 1px solid var(--border, #263248); }
      .v24-card input, .v24-card select, .v24-card textarea,
      .stats-chart-card input, .stats-chart-card select, .stats-chart-card textarea {
        background: var(--bg, #0b1120); color: var(--text, #e2e8f0);
        border: 1px solid var(--border, #334155); border-radius: 6px; padding: 4px 8px; font-size: 12px;
      }
      a.btn, a.btn:visited { color: var(--text, #e2e8f0) !important; text-decoration: none; }
      a.btn.primary, a.btn.primary:visited { color: #ffffff !important; }
      .v24-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }
      .v24-head h3 { margin: 0; font-size: 14px; font-weight: 700; display: flex; align-items: center; gap: 6px; }
      .v24-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 8px; }
      .v24-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
      .v24-rack-subtabs { max-width: 1280px; margin: 0 auto 14px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 8px 12px; border-radius: 10px; background: var(--panel, #111827); border: 1px solid var(--border, #263248); }
      .v24-rack-subtabs-group { display: flex; gap: 6px; flex-wrap: wrap; }
      .v24-rack-subtab { padding: 6px 12px; border-radius: 8px; border: 1px solid var(--border, #334155); background: transparent; color: var(--text, #e2e8f0); font-size: 12px; font-weight: 600; cursor: pointer; transition: all 0.15s; }
      .v24-rack-subtab:hover { border-color: #38bdf8; color: var(--accent); }
      .v24-rack-subtab.active { background: rgba(56,189,248,0.16); border-color: #38bdf8; color: var(--accent); }
      #v24-rack-designer { max-width: 1280px; margin: 0 auto 16px; }
      .v24-power-bar { display: grid; grid-template-columns: repeat(auto-fit, minmax(145px, 1fr)); gap: 8px; margin: 10px 0 12px; padding: 10px 12px; border-radius: 10px; background:var(--panel2); border: 1px solid rgba(148,163,184,0.18); }
      .v24-power-stat { display: flex; flex-direction: column; gap: 2px; }
      .v24-power-stat .lbl { font-size: 10px; text-transform: uppercase; letter-spacing: 0.4px; color: var(--muted, #94a3b8); font-weight: 600; }
      .v24-power-stat .val { font-size: 14px; font-weight: 700; color: var(--text, #f8fafc); }
      .v24-rack-frame { margin: 12px auto; border: 4px solid #475569; border-radius: 10px; background: linear-gradient(180deg, #0b1120 0%, #090f1d 100%); padding: 8px 10px; box-shadow: inset 0 0 28px rgba(0,0,0,0.7), 0 8px 24px rgba(0,0,0,0.3); transition: max-width 0.2s; }
      .v24-rack-frame.w19 { max-width: 740px; }
      .v24-rack-frame.w10 { max-width: 440px; }
      .v24-rack-u { display: grid; grid-template-columns: 42px 1fr 16px; align-items: stretch; min-height: 30px; border-bottom: 1px dashed rgba(148,163,184,0.16); transition: background 0.12s; }
      .v24-rack-u.drag-over { background: rgba(56,189,248,0.18); outline: 1px dashed #38bdf8; }
      .v24-rack-u-num { font-size: 11px; color: #94a3b8; display: flex; align-items: center; justify-content: center; border-right: 2px solid #334155; font-family: ui-monospace, monospace; background: rgba(30,41,59,0.45); }
      .v24-rack-rail-r { border-left: 2px solid #334155; background: rgba(30,41,59,0.45); display: flex; align-items: center; justify-content: center; font-size: 8px; color: rgba(148,163,184,0.4); }
      .v24-rack-slot { padding: 5px 10px; border-radius: 5px; margin: 2px 5px; display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 12px; font-weight: 600; color: #f8fafc; cursor: grab; box-shadow: inset 0 1px 0 rgba(255,255,255,0.14), 0 2px 6px rgba(0,0,0,0.35); border: 1px solid rgba(255,255,255,0.12); }
      .v24-rack-slot:active { cursor: grabbing; }
      .v24-rack-slot-main { display: flex; align-items: center; gap: 8px; min-width: 0; overflow: hidden; }
      .v24-rack-led { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
      .v24-rack-led.up { background: #34d399; box-shadow: 0 0 7px #34d399; }
      .v24-rack-led.down { background: #f87171; box-shadow: 0 0 7px #f87171; }
      .v24-rack-led.none { background: #94a3b8; opacity: 0.65; }
      .v24-rack-jump { color: #f8fafc; text-decoration: none; cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
      .v24-rack-jump:hover { text-decoration: underline; }
      .v24-rack-empty { font-size: 11px; color: rgba(148,163,184,0.38); padding: 4px 10px; display: flex; align-items: center; justify-content: space-between; cursor: pointer; }
      .v24-rack-empty:hover { background: rgba(56,189,248,0.08); color: var(--accent); }
      .v24-pill { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; border: 1px solid var(--border, #334155); }
      .v24-pill.ok { color: var(--green); border-color: rgba(52,211,153,0.4); background: rgba(52,211,153,0.1); }
      .v24-pill.warn { color: var(--amber); border-color: rgba(251,191,36,0.4); background: rgba(251,191,36,0.1); }
      .v24-pill.err { color: var(--red); border-color: rgba(248,113,113,0.4); background: rgba(248,113,113,0.1); }
      .v24-table { width: 100%; border-collapse: collapse; font-size: 12px; }
      .v24-tn-list { display: flex; flex-direction: column; gap: 6px; margin-top: 6px; }
      .v24-tn-app { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px 8px; align-items: center; padding: 7px 9px; border: 1px solid rgba(148,163,184,0.16); border-radius: 8px; background: rgba(148,163,184,0.04); }
      .v24-tn-id { min-width: 0; display: flex; align-items: baseline; gap: 6px; }
      .v24-tn-name { font-weight: 600; font-size: 12.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
      .v24-tn-ver { color: var(--muted, #94a3b8); font-size: 11px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex-shrink: 1; min-width: 0; max-width: 45%; }
      .v24-tn-side { display: flex; align-items: center; gap: 6px; }
      .v24-tn-side a { font-size: 11px; white-space: nowrap; }
      .v24-tn-ports { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 4px; }
      .v24-tn-port { font: 11px/1.5 ui-monospace, SFMono-Regular, Consolas, monospace; padding: 0 6px; border-radius: 5px; background: rgba(148,163,184,0.12); color: var(--text, #e2e8f0); white-space: nowrap; }
      .v24-table th, .v24-table td { text-align: left; padding: 6px 8px; border-bottom: 1px solid rgba(148,163,184,0.14); }
      .v24-table th { color: var(--muted, #94a3b8); font-size: 11px; text-transform: uppercase; }
      .v24-prog-wrap { margin-bottom: 12px; padding: 10px 14px; border-radius: 10px; background: var(--panel, #111827); border: 1px solid rgba(56,189,248,0.45); display: flex; flex-direction: column; gap: 7px; }
      .v24-prog-wrap.ok { border-color: rgba(52,211,153,0.5); }
      .v24-prog-wrap.err { border-color: rgba(248,113,113,0.5); }
      .v24-prog-meta { display: flex; align-items: center; justify-content: space-between; gap: 10px; font-size: 12px; font-weight: 600; }
      .v24-prog-track { height: 7px; border-radius: 999px; background: rgba(148,163,184,0.18); overflow: hidden; position: relative; }
      .v24-prog-fill { height: 100%; width: 15%; border-radius: 999px; background: linear-gradient(90deg, #0284c7, #38bdf8, #22d3ee); transition: width 0.25s ease; }
      .v24-prog-wrap.running .v24-prog-fill { background-size: 200% 100%; animation: v24-shimmer 1.1s linear infinite; }
      .v24-prog-wrap.ok .v24-prog-fill { background: linear-gradient(90deg, #059669, #34d399); }
      .v24-prog-wrap.err .v24-prog-fill { background: linear-gradient(90deg, #dc2626, #f87171); }
      @keyframes v24-shimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
      @keyframes v24-spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
      .v24-spin { display: inline-block; animation: v24-spin 0.8s linear infinite; }
    `;
    document.head.appendChild(st);
  }


  // Adds a card to a grid, once. Returns it, or null when it is there already or the page has no such grid.
  function addStatsCard(id, html, gridId = "stats-grid") {
    const grid = document.getElementById(gridId) || document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!grid || document.getElementById(id)) return null;
    const el = document.createElement("div");
    el.id = id;
    el.className = "stats-chart-card";
    el.dataset.statsId = id;
    el.innerHTML = html;
    grid.appendChild(el);
    return el;
  }

  // A card made while another group of the Settings page is open stays hidden until its own group is opened.
  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    const cat = card.dataset.settingsCat || card.dataset.v26Cat || "";
    if (cur !== "all" && cur !== cat) card.classList.add("hidden");
  }

  // A settings card that is made by a script: in its group, and counted on the overview of Settings.
  function newSettingsCard(id, cat) {
    const isNew = !document.getElementById(id);
    const card = window.LanMapCore.ensureSettingsCard(id, cat);
    if (card && isNew) {
      ensureCardVisibility(card);
      window._refreshSettingsHub?.();
    }
    return card;
  }

  // The card with this id on Stats ("stats-grid") or Audit ("audit-grid"), made when it isn't there. null without that view.
  function statsCard(gridId, id) {
    const grid = document.getElementById(gridId);
    if (!grid) return null;
    let card = document.getElementById(id);
    if (!card) {
      card = document.createElement("div");
      card.id = id;
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    return card;
  }

  // Opens a page and scrolls to one of its cards as soon as it is there: the first time, the page has to load. shown: gets the card.
  function showCard(tabId, cardId, shown) {
    const tab = document.getElementById(tabId);
    tab?.click();
    const until = Date.now() + 15000;
    const look = () => {
      const card = document.getElementById(cardId) || document.querySelector(`[data-stats-id="${cardId}"]`);
      if (card?.getClientRects().length) {
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        shown?.(card);
      } else if (Date.now() < until && tab?.classList.contains("active")) setTimeout(look, 150);
    };
    setTimeout(look, 180);
  }

  const say = (id, text) => { const el = document.getElementById(id); if (el) el.textContent = text; };

  // Draws a card anew, for example in another language: at its old place, and hidden if it was.
  function redrawCard(id, mount) {
    const old = document.getElementById(id);
    if (!old) return mount();
    const place = document.createComment("");
    const hidden = old.classList.contains("hidden");
    old.replaceWith(place);
    mount();
    const card = document.getElementById(id);
    if (card) {
      place.replaceWith(card);
      card.classList.toggle("hidden", hidden);
    } else place.remove();
  }

  // Draws the content of a card. What somebody has typed into it and not saved yet stays, unless fresh is true.
  function drawCard(card, html, fresh) {
    const fields = () => [...card.querySelectorAll("input:not([type=file]), select, textarea")];
    const key = (el) => el.id || [el.className, el.dataset.sw || el.dataset.id].join("|");  // not the whole dataset: the translator adds to it
    const first = (el) => Math.max(0, [...el.options].findIndex((o) => o.defaultSelected));
    const isBox = (el) => el.type === "checkbox";
    const edited = (el) => (isBox(el) ? el.checked !== el.defaultChecked : el.options ? el.selectedIndex !== first(el) : el.value !== el.defaultValue);
    const typed = new Map(fresh === true ? [] : fields().filter(edited).map((el) => [key(el), isBox(el) ? el.checked : el.value]));
    const links = card.querySelector(".v42-dep-bar");
    card.innerHTML = html;
    if (links) card.querySelector(".settings-card-head, .v24-head")?.after(links);
    for (const el of fields()) {
      if (!typed.has(key(el))) continue;
      if (isBox(el)) el.checked = typed.get(key(el));
      else el.value = typed.get(key(el));
    }
  }

  // What went wrong with a button of the card, under its content.
  function cardFail(card, e) {
    let el = card.querySelector(".v46-say");
    if (!el) { el = document.createElement("div"); el.className = "hint v46-say"; el.style.marginTop = "5px"; card.appendChild(el); }
    el.textContent = "❌ " + trMsg(e.message);
  }

  // A window in the middle of the page. It is made again with the same id each time.
  function openModal(id, title, bodyHtml) {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      document.body.appendChild(m);
      m.addEventListener("click", (e) => { if (e.target === m) m.classList.remove("open"); });
    }
    m.innerHTML = `
      <div class="modal-card" style="max-width:660px;width:94%;max-height:86vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${title}</h3>
          <button type="button" class="btn xs" id="${id}-close">✕</button>
        </div>
        <div style="padding:14px;overflow:auto;display:flex;flex-direction:column;gap:10px">${bodyHtml}</div>
      </div>
    `;
    m.querySelector(`#${id}-close`)?.addEventListener("click", () => m.classList.remove("open"));
    m.classList.add("open");
    return m;
  }

  // The card with this id, made with its title and "Loading…" when it isn't there.
  function loadingCard(grid, id, titleHtml) {
    let card = document.getElementById(id);
    if (!card) {
      card = document.createElement("div");
      card.id = id;
      card.className = "stats-chart-card";
      card.innerHTML = `<div class="settings-card-head" style="margin-bottom:6px"><h3>${titleHtml}</h3></div><div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`;
      grid.appendChild(card);
    }
    return card;
  }

  // In place of a card that could not be loaded: why, and a button to try again.
  function cardError(card, titleHtml, err, retryFn) {
    if (err?.key === "moduleDisabled") { card.remove(); return; }
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${titleHtml}</h3>
        <button type="button" class="btn xs v42-retry">↻</button>
      </div>
      <div class="hint" style="color:var(--amber)">⚠️ ${esc(err?.message || err || "Error")}</div>
    `;
    card.querySelector(".v42-retry")?.addEventListener("click", retryFn);
  }

  // The saved values of a settings card: keep(config) gets them, then the card is drawn. A fault is shown on the card.
  async function loadSettings(url, msgId, keep, mount) {
    let fault = "";
    try { keep((await fetchJson(url, { headers: authHeaders() })).config); } catch (e) { fault = "❌ " + trMsg(e.message); }
    mount();
    if (fault) say(msgId, fault);
  }

  // After saving: the note that the server has dropped the password because the address is another one.
  const secretGone = (before, now, name) => (before?.[name] && !now?.[name] ? " " + t("errSecretNewAddress", "The address changed. Enter the password or token again.") : "");

  // The line under a list that shows only its first entries.
  const moreRows = (total, shown) => (total > shown ? `<div class="hint">${esc(serverText("listMore", "+{n} more", { n: total - shown }))}</div>` : "");

  // fetchJson that also throws when the server answers {"ok": false}.
  async function fetchOk(url, opts) {
    const j = await fetchJson(url, opts);
    if (j.ok === false) throw errorFrom(j, 200);
    return j;
  }

  // A card's data. Switched off: the card goes away (null). Any other failure is shown on the card, not as an empty list.
  async function loadCard(card, url, empty) {
    try { return await fetchOk(url); }
    catch (e) {
      if (e.key === "moduleDisabled") { card.remove(); return null; }
      setTimeout(() => cardFail(card, e), 0);
      return empty;
    }
  }

  // The saved values of a settings card, or null. A card that is drawn already stays as it is when loading them again fails;
  // the first time it says why, with a button to try again. So nothing can be saved over values that were never loaded.
  async function loadOrSay(card, titleHtml, url, again, headers = authHeaders()) {
    try {
      const d = await fetchJson(url, { headers });
      card.dataset.loaded = "1";
      return d;
    } catch (e) {
      if (!card.dataset.loaded) cardError(card, titleHtml, e, again);
      return null;
    }
  }

  // Draws a card with mount(), and again when its page is opened (Settings, unless another tab is named), somebody signs in or the
  // language changes.
  function keepCard(mount, tabId = "tab-settings") {
    const boot = () => {
      const again = () => { mount(); };
      setTimeout(again, 180);
      document.getElementById(tabId)?.addEventListener("click", again);
      ["lanmap:signed-in", "lanmap:langchange"].forEach((name) => window.addEventListener(name, again));
    };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
    else boot();
  }

  // Runs the work of one button and tells the user when it failed. The button can't be pressed again while it runs.
  const press = (el, fn) => el?.addEventListener("click", async (ev) => {
    el.disabled = true;
    try { await fn(ev); } catch (e) { toast(trMsg(e.message), "err"); } finally { el.disabled = false; }
  });

  // Runs a button's work and shows what went wrong on the card. sel: a selector, or the button itself.
  const onClick = (card, sel, msgSel, fn) => (typeof sel === "string" ? card.querySelector(sel) : sel)?.addEventListener("click", async () => {
    try { await fn(); } catch (e) { const el = card.querySelector(msgSel); if (el) el.textContent = "❌ " + e.message; }
  });

  const askDelete = (name) => window.LanMapUI.confirm(serverText("askDelete", "Delete “{name}”?", { name }), { danger: true });

  // Escape closes the window with this id, unless a question or the help lies on top of it.
  const escapeCloses = (id, close) => window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !document.getElementById(id) || document.querySelector(".lmui-backdrop, #v54-ctx-help-modal")) return;
    e.stopImmediatePropagation();
    close();
  }, true);

  // The tabs of a window or a page: their buttons in head, the open one in body. A tab is { id, name(), render(box, again, fresh) };
  // again() draws it once more with what is typed, again(true) without. Every opening gets a box of its own: a late answer never
  // lands in the tab that was opened after it. A tab that can't be loaded says why.
  function tabView(head, body, tabs, first, opened) {
    const open = (id) => {
      const tab = tabs.find((x) => x.id === id) || tabs[0];
      const box = document.createElement("div");
      box.innerHTML = `<div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`;
      body.replaceChildren(box);
      head.querySelectorAll("[data-tab-id]").forEach((b) => {
        const on = b.dataset.tabId === tab.id;
        b.classList.toggle("primary", on);
        b.setAttribute("aria-pressed", String(on));
      });
      opened?.(tab.id);
      let drawn = false;
      const again = async (fresh) => {
        try {
          await tab.render(box, again, fresh);
          drawn = true;
        } catch (e) {
          if (!drawn) cardError(box, esc(tab.name()), e, again);
          else if (box.isConnected) toast(trMsg(e.message), "err");
        }
      };
      return again();
    };
    head.innerHTML = tabs.map((x) => `<button type="button" class="btn xs" data-tab-id="${x.id}">${esc(x.name())}</button>`).join("");
    head.querySelectorAll("[data-tab-id]").forEach((b) => b.addEventListener("click", () => open(b.dataset.tabId)));
    return open(first);
  }

  // A window of its own with tabs. above: more HTML between the tab buttons and the tab.
  function tabWindow(id, titleHtml, tabs, first, { width = 820, above = "" } = {}) {
    document.getElementById(id)?.remove();
    const win = document.createElement("div");
    win.id = id;
    win.style.cssText = "position:fixed;inset:0;z-index:10015;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
    win.innerHTML = `
      <div class="modal-card" role="dialog" aria-modal="true" style="max-width:${width}px;width:100%;max-height:86vh;display:flex;flex-direction:column;overflow:hidden">
        <div class="modal-head">
          <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${titleHtml}</h3>
          <button type="button" class="btn xs" data-win-close aria-label="${esc(t("close", "Close"))}">✕</button>
        </div>
        <div data-win-tabs style="display:flex;gap:6px;flex-wrap:wrap;padding:10px 14px;border-bottom:1px solid var(--border);background:var(--panel2)"></div>
        ${above}
        <div data-win-body style="padding:14px;overflow:auto"></div>
      </div>`;
    document.body.appendChild(win);
    win.addEventListener("mousedown", (e) => { if (e.target === win) win.remove(); });
    win.querySelector("[data-win-close]").addEventListener("click", () => win.remove());
    tabView(win.querySelector("[data-win-tabs]"), win.querySelector("[data-win-body]"), tabs, first);
    return win;
  }

  Object.assign(window.LanMapCore, { ensureCardStyles, addStatsCard, ensureCardVisibility, newSettingsCard, statsCard, showCard, say, redrawCard, drawCard, moreRows, cardFail, openModal, loadingCard, cardError, loadSettings, secretGone, fetchOk, loadCard, loadOrSay, keepCard, press, onClick, askDelete, escapeCloses, tabView, tabWindow });

  const boot = ensureCardStyles;

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 150));
  else setTimeout(boot, 150);
})();
