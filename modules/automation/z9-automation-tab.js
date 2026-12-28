/* Z9 Control Center — The Automation tab: its bar, the data that its pages share, and which cards belong to it. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, toast } = window.LanMapCore;

  // Each page draws itself into the part below the bar: pages[name](host, actions). Their scripts load when the tab is opened.
  const pages = {};
  const data = { sshKeys: [], bootSeqs: [], scripts: [] };
  let current = "builder";
  let takeFlows = () => {};

  async function load() {
    try {
      const h = { headers: authHeaders() };  // without them the server leaves out scripts, addresses and keys
      const [fl, kk, bs, sc, tp, hi] = await Promise.all([
        fetchJson("/api/v41/flows", h),
        fetchJson("/api/v41/ssh-keys", h),
        fetchJson("/api/v41/boot-seq", h),
        fetchJson("/api/v41/scripts", h),
        fetchJson("/api/v41/flows/templates", h).catch(() => ({ templates: [] })),
        fetchJson("/api/v41/flows/history", h).catch(() => ({ history: [] })),
      ]);
      data.sshKeys = kk.keys || [];
      data.bootSeqs = bs.sequences || [];
      data.scripts = sc.scripts || [];
      takeFlows(fl.flows || [], tp.templates || [], hi.history || []);
    } catch (e) { toast(e.message, "err"); }
  }

  function stashMountedAutoCards() {
    let stash = document.getElementById("v41-auto-stash");
    if (!stash) {
      stash = document.createElement("div");
      stash.id = "v41-auto-stash";
      stash.className = "hidden";
      document.body.appendChild(stash);
    }
    ["v30-ansible-card", "v24-wol-card", "settings-v40-selfheal-card", "settings-v45-shutdown-card", "settings-v33-power-card"].forEach((cid) => {
      const c = document.getElementById(cid);
      if (c && c.parentElement && c.parentElement.id !== "v41-auto-stash") {
        stash.appendChild(c);
      }
    });
  }

  async function draw(reload = true) {
    const view = document.getElementById("flows-view");
    if (!view) return;
    stashMountedAutoCards();
    if (!(await window.LanMapFeatures.loadInto(view, "flows", () => draw(reload)))) return;
    stashMountedAutoCards();  // also those that came with the scripts
    if (reload) await load();
    const tabs = [
      ["builder", `🧩 ${t("v41SubBuilder", "Visual Flow Builder")}`],
      ["selfheal", `🩹 ${t("v40HealTitle", "Self-Healing Automation Rules")}`],
      ["ansible", `📜 ${t("v41SubAnsible", "Ansible Automation")}`],
      ["vault", `🔑 ${t("v41SubVault", "SSH Key Vault")} (${data.sshKeys.length})`],
      ["console", `🖥️ ${t("v41SubConsole", "Quick Remote Console")}`],
      ["wol", `⚡ ${t("v41SubWol", "WoL & Boot Sequences")}`],
    ];
    const barMax = current === "builder" ? "1540px" : "1180px";
    // The part below the bar is only made anew for another sub-page: what is typed in it stays.
    if (view.querySelector("#v41-sub-host")?.dataset.sub !== current) {
      view.innerHTML = `<div class="v41-bar" id="v41-top-bar" style="justify-content:space-between"></div><div id="v41-sub-host" data-sub="${esc(current)}"></div>`;
    }
    const bar = view.querySelector("#v41-top-bar");
    bar.style.maxWidth = barMax;
    bar.innerHTML = `
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          ${tabs.map(([k, lbl]) => `<button type="button" class="v41-pill ${current === k ? "active" : ""}" data-sub="${k}">${esc(lbl)}</button>`).join("")}
        </div>
        <div id="v41-top-actions" style="display:flex;gap:6px;flex-wrap:wrap"></div>
    `;
    view.querySelectorAll(".v41-pill[data-sub]").forEach((b) => {
      b.addEventListener("click", () => { current = b.dataset.sub; draw(false); });
    });
    const host = view.querySelector("#v41-sub-host");
    const acts = view.querySelector("#v41-top-actions");
    pages[current](host, acts);
  }

  function relocateAuditAndAutoCards() {
    const auditGrid = document.getElementById("audit-grid");
    if (auditGrid) {
      ["domains-certs", "vpn-inventory", "alert-history", "events"].forEach((sid) => {
        const el = document.querySelector(`#stats-grid > [data-stats-id="${sid}"]`);
        if (el) auditGrid.appendChild(el);
      });
    }
    // Keep Ansible & Scheduled WoL out of Stats (hosted in Automation tab)
    let stash = document.getElementById("v41-auto-stash");
    if (!stash) {
      stash = document.createElement("div");
      stash.id = "v41-auto-stash";
      stash.className = "hidden";
      document.body.appendChild(stash);
    }
    ["v30-ansible-card", "v24-wol-card"].forEach((cid) => {
      const c = document.getElementById(cid);
      if (c && c.parentElement && c.parentElement.id === "stats-grid") {
        stash.appendChild(c);
      }
    });
    ["settings-v40-selfheal-card", "settings-v45-shutdown-card", "settings-v33-power-card"].forEach((cid) => {
      const c = document.getElementById(cid);
      if (c && c.parentElement && c.parentElement.classList.contains("settings-grid")) {
        stash.appendChild(c);
      }
    });
  }

  // A card that another file makes, shown as a page of this tab.
  const cardPage = (mountId, cardId) => (host) => {
    host.innerHTML = `<div id="${mountId}" style="max-width:1180px;margin:0 auto"></div>`;
    const mount = host.querySelector(`#${mountId}`);
    const card = document.getElementById(cardId);
    if (card) {
      card.classList.remove("hidden", "v41-cat-hidden");
      card.style.display = "";
      mount.appendChild(card);
    } else {
      mount.innerHTML = `<div class="settings-card"><p class="hint">${esc(t("v24Loading", "Loading…"))}</p></div>`;
    }
  };
  pages.selfheal = cardPage("v41-selfheal-mount", "settings-v40-selfheal-card");
  pages.ansible = cardPage("v41-ansible-mount", "v30-ansible-card");

  function refreshLanguage() {
    const tab = document.getElementById("tab-flows");
    if (tab) tab.textContent = `⚡ ${t("v41AutoTabShort", "Automation")}`;
    const view = document.getElementById("flows-view");
    if (view && !view.classList.contains("hidden")) draw(false);
  }

  window.LanMapAutomationTab = {
    pages, data, load, draw,
    onFlows: (fn) => { takeFlows = fn; },
    isOpen: (name) => current === name,
    show: (name) => { current = name; draw(false); },
  };

  function boot() {
    relocateAuditAndAutoCards();
    setTimeout(relocateAuditAndAutoCards, 800);
    refreshLanguage();
    for (const name of ["stats", "audit"]) document.getElementById(`tab-${name}`)?.addEventListener("click", relocateAuditAndAutoCards);
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(relocateAuditAndAutoCards, 180));
    window.addEventListener("lanmap:langchange", refreshLanguage);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
