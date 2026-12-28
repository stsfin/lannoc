/* Z9 Control Center — The menu with the name of who is signed in, and the window "My account" with the settings that belong to one
 * person or one browser. What it shows about the account comes from z9-my-account.js and z9-my-devices.js, loaded when it opens. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, fetchJson, newSettingsCard } = window.Z9Core;
  const VL = window.Z9ViewLock, BM = window.Z9Business, People = window.Z9People;
  const byId = (id) => document.getElementById(id);
  const TABS = [
    ["profile", "user", () => t("acctProfile", "Profile")],
    ["signin", "shield", () => t("acctSignIn", "Sign-in & security")],
    ["display", "palette", () => t("acctDisplay", "Language & display")],
    ["notify", "bell", () => t("flowBlkPalNotify", "Notifications")],
  ];
  // Taken when it is needed: the script that makes Z9Page is loaded after this one.
  const closeMenus = () => { const Page = window.Z9Page; Page.closeAllToolbarMenus(); };
  let account = null; // of who is signed in: GET /api/v90/account
  let tab = "profile";

  const isSignedIn = () => Boolean(account) && (account.kind === "user" || !VL.isLocked());
  const hasNoPin = () => !account && !VL.isLocked(); // a server without a PIN lets everybody in

  async function loadAccount() {
    let now = null;
    if (authHeaders()["X-Z9-Token"]) {
      try { now = await fetchJson("/api/v90/account", { headers: authHeaders() }); } catch (e) { now = e.status === 401 ? null : account; }
    }
    account = now;
    draw();
    window.dispatchEvent(new CustomEvent("z9:my-account"));
    return account;
  }

  function drawButton() {
    const btn = byId("btn-auth-lock");
    if (!btn) return;
    const on = isSignedIn(), ro = VL.isReadOnly();
    const name = on ? People.shownName(account) : t("bizAcctSignInBtn", "Sign In");
    const first = on ? name.trim().split(/\s+/)[0] : name; // the whole name is in the menu
    btn.innerHTML = `${on ? People.face(account, 20) : ico("key", 14)}<span class="user-menu-name">${esc(first)}</span>${on && ro ? ico("eye", 13) : ""}${ico("chevronDown", 12)}`;
    btn.title = on && ro ? `${name} · ${t("readOnlyModeErr", "Read-only mode")}` : name;
  }

  function drawList() {
    const list = byId("user-menu-list");
    if (!list) return;
    const on = isSignedIn();
    const settings = byId("tab-settings");
    const items = [];
    const add = (icon, text, run, extra = "") => items.push({ html: `${ico(icon, 15)}<span>${esc(text)}</span>${extra}`, run });
    if (on) TABS.forEach(([id, icon, text]) => add(icon, text(), () => open(id)));
    else {
      if (!hasNoPin() || BM.config()?.accounts) add("key", t("bizAcctSignInBtn", "Sign In"), signIn);
      if (hasNoPin()) add("lock", "Admin PIN", () => open("signin"));
      add("palette", t("acctDisplay", "Language & display"), () => open("display"));
    }
    items.push(null);
    if (on && !VL.isLocked()) add("eye", t("readOnlyModeErr", "Read-only mode"), VL.toggleReadOnly, VL.isReadOnly() ? ico("check", 14) : "");
    if (settings && getComputedStyle(settings).display !== "none") add("settings", t("userMenuMobSettings", "Settings"), () => settings.click());
    add("help", t("wallboardHelpWbBtn", "Help"), () => window.Z9OpenContextHelp?.());
    if (on) {
      items.push(null);
      if (account.pin?.here) add("lock", t("pinLock", "Lock"), () => BM.lock().catch((e) => window.Z9Core.toast(e.message, "err")));
      add("logOut", t("userMenuSignOutBtn", "Sign Out"), signOut);
    }
    const under = on && (account.kind === "user" ? [`@${account.username}`, ...(account.groups || []).slice(0, 2)].join(" · ") : "Admin PIN");
    list.innerHTML = (on ? `<div class="user-menu-who">${People.face(account, 36)}<div><b>${esc(People.shownName(account))}</b><div class="hint">${esc(under)}</div></div></div><div class="tb-drop-sep"></div>` : "")
      + items.map((it, i) => (it ? `<button type="button" class="btn" role="menuitem" data-item="${i}">${it.html}</button>` : `<div class="tb-drop-sep"></div>`)).join("");
    list.querySelectorAll("[data-item]").forEach((b) => b.addEventListener("click", () => {
      closeMenus();
      items[Number(b.dataset.item)].run();
    }));
  }

  function draw() {
    drawButton();
    if (byId("menu-user")?.classList.contains("open")) drawList();
  }

  // With accounts, their sign-in comes first; the Admin PIN is a link in that window.
  const signIn = () => (BM.config()?.accounts ? BM.openSignIn() : VL.openPinModal());
  const signOut = () => (account?.kind === "user" ? BM.signOut() : VL.signOut());

  const tabsNow = () => (isSignedIn() ? TABS : TABS.filter(([id]) => id === "display" || (id === "signin" && hasNoPin())));
  const isOpen = () => Boolean(byId("account-window")?.classList.contains("open"));

  function showTab(id) {
    const tabs = tabsNow();
    tab = tabs.some(([x]) => x === id) ? id : tabs[0][0];
    const head = byId("account-tabs");
    head.innerHTML = tabs.map(([x, icon, text]) => `<button type="button" class="btn ${x === tab ? "primary" : ""}" role="tab" aria-selected="${x === tab}" data-account-go="${x}">${ico(icon, 14)}<span>${esc(text())}</span></button>`).join("");
    head.querySelectorAll("[data-account-go]").forEach((b) => b.addEventListener("click", () => showTab(b.dataset.accountGo)));
    const mayPin = VL.hasAdminPin() && isSignedIn() && (account.kind === "pin" || account.admin);
    byId("account-cards").querySelectorAll(":scope > .settings-card").forEach((c) => {
      c.classList.toggle("hidden", c.dataset.accountTab !== tab || (c.id === "account-pin-card" && !mayPin));
    });
  }

  // A card in the window, made the first time.
  function card(id, inTab) {
    let el = byId(id);
    if (!el) {
      el = document.createElement("div");
      el.id = id;
      el.className = "settings-card";
      el.dataset.accountTab = inTab;
      byId("account-cards").appendChild(el);
    }
    el.classList.toggle("hidden", inTab !== tab);
    return el;
  }

  async function open(id = "profile") {
    byId("account-window").classList.add("open");
    showTab(id);
    if (!isSignedIn()) return;
    const wait = card("account-wait", tab);
    wait.innerHTML = `<div class="hint">${esc(t("commonLoading", "Loading…"))}</div>`;
    try {
      await window.Z9Features.load("account");
      await loadAccount();
      wait.remove();
    } catch (e) {
      wait.innerHTML = `<div role="alert">${esc(e.message)}</div>`;
    }
  }
  const close = () => byId("account-window").classList.remove("open");

  // Whoever looks for these settings in Settings finds the way.
  function mountPointer() {
    const el = newSettingsCard("settings-personal-card", "appearance");
    if (!el) return;
    el.style.order = "-1";
    el.dataset.searchWords = ["language theme password 2fa mfa totp passkey profile picture notifications time zone clock", ...TABS.map(([, , text]) => text())].join(" ").toLowerCase();
    el.innerHTML = `<div class="settings-card-head"><h2>${ico("user", 15)} ${esc(t("acctTitle", "My account"))}</h2><button type="button" class="btn xs primary">${esc(t("commonOpenLinkBtn", "Open"))}</button></div>
      <p class="hint" data-i18n-skip>${esc(t("acctPointer", "Your name, picture, password, two-factor sign-in, language, colours and notifications are in the menu with your name, at the top right."))}</p>`;
    el.querySelector("button").addEventListener("click", () => open("profile"));
  }

  byId("btn-auth-lock")?.addEventListener("click", drawList);
  byId("account-close")?.addEventListener("click", close);
  byId("account-window")?.addEventListener("mousedown", (e) => { if (e.target.id === "account-window") close(); });
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || document.querySelector(".lmui-backdrop, #v54-ctx-help-modal")) return;
    if (isOpen()) { e.stopImmediatePropagation(); close(); } else if (byId("menu-user")?.classList.contains("open")) closeMenus();
  }, true);
  window.addEventListener("z9:langchange", () => { draw(); mountPointer(); if (isOpen()) showTab(tab); });
  window.addEventListener("z9:signed-in", loadAccount);
  draw();
  loadAccount();
  mountPointer();

  window.Z9UserMenu = { draw, open, card, account: () => account, reload: loadAccount };
})();
