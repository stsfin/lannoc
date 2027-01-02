/* Z9 Control Center — Cards of the Stats and Audit pages: their styles (.v24-…, used by many files) and the helpers that add, load and guard one. */
(() => {
  "use strict";

  const { t, esc, trMsg, toast, authHeaders, fetchJson, errorFrom, serverText } = window.Z9Core;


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
    try { cur = localStorage.getItem("z9_settings_subtab_v1") || "hub"; } catch (_) {}
    const cat = card.dataset.settingsCat || card.dataset.v26Cat || "";
    if (cur !== "all" && cur !== cat) card.classList.add("hidden");
  }

  // A settings card that is made by a script: in its group, and counted on the overview of Settings.
  function newSettingsCard(id, cat) {
    const isNew = !document.getElementById(id);
    const card = window.Z9Core.ensureSettingsCard(id, cat);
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
    const key = (el) => el.id || [el.className, el.dataset.sw || el.dataset.id || el.dataset.field].join("|");  // not the whole dataset: the translator adds to it
    const first = (el) => Math.max(0, [...el.options].findIndex((o) => o.defaultSelected));
    const isBox = (el) => el.type === "checkbox";
    const edited = (el) => (isBox(el) ? el.checked !== el.defaultChecked : el.options ? el.selectedIndex !== first(el) : el.value !== el.defaultValue);
    const shared = (el, _i, all) => key(el) === "|" && all.length > 1;  // nobody could say which of them it was
    const typed = new Map(fresh === true ? [] : fields().filter((el, i, all) => edited(el) && !shared(el, i, all)).map((el) => [key(el), isBox(el) ? el.checked : el.value]));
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
      card.innerHTML = `<div class="settings-card-head" style="margin-bottom:6px"><h3>${titleHtml}</h3></div><div class="hint">${esc(t("commonLoading", "Loading…"))}</div>`;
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
      ["z9:signed-in", "z9:langchange"].forEach((name) => window.addEventListener(name, again));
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

  const askDelete = (name) => window.Z9UI.confirm(serverText("askDelete", "Delete “{name}”?", { name }), { danger: true });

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
      box.innerHTML = `<div class="hint">${esc(t("commonLoading", "Loading…"))}</div>`;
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
    if (tabs.length < 2) win.querySelector("[data-win-tabs]").style.display = "none";
    return win;
  }

  Object.assign(window.Z9Core, { addStatsCard, ensureCardVisibility, newSettingsCard, statsCard, showCard, say, redrawCard, drawCard, moreRows, cardFail, openModal, loadingCard, cardError, loadSettings, secretGone, fetchOk, loadCard, loadOrSay, keepCard, press, onClick, askDelete, escapeCloses, tabView, tabWindow });

})();
