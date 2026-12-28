/* Z9 Control Center — The Automation tab: its bar, the data that its pages share, and which cards belong to it. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, toast } = window.LanMapCore;

  // Each page draws itself into the part below the bar: pages[name](host, actions). Their scripts load when the tab is opened.
  const pages = {};
  const data = { sshKeys: [], bootSeqs: [], scripts: [] };
  let current = "builder";
  let takeFlows = () => {};

  function injectStyles() {
    if (document.getElementById("v41-flow-styles")) return;
    const st = document.createElement("style");
    st.id = "v41-flow-styles";
    st.textContent = `
      #flows-view .v41-bar{max-width:1540px}
      .v41-flow-shell{display:grid;grid-template-columns:215px 1fr 290px;gap:12px;min-height:560px;max-width:1540px;margin:0 auto}
      @media(max-width:1080px){.v41-flow-shell{grid-template-columns:1fr}}
      .v41-panel{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:8px;overflow:auto}
      .v41-canvas-wrap{position:relative;background:var(--surface,#0b1120);border:1px solid var(--border);border-radius:12px;overflow:auto;min-height:540px;background-image:radial-gradient(rgba(148,163,184,.22) 1px,transparent 1px);background-size:20px 20px}
      .v41-canvas-inner{position:relative;width:1320px;height:560px}
      .v41-svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
      .v41-node{position:absolute;width:200px;background:var(--panel);border:1.5px solid var(--border);border-radius:10px;box-shadow:0 8px 22px rgba(0,0,0,.35);cursor:grab;user-select:none;overflow:hidden}
      .v41-node.sel{border-color:var(--accent);box-shadow:0 0 0 2px rgba(56,189,248,.3)}
      .v41-node.run-ok{border-color:#22c55e !important;box-shadow:0 0 0 3px rgba(34,197,94,.35) !important;transition:all .2s}
      .v41-node.run-fail{border-color:#ef4444 !important;box-shadow:0 0 0 3px rgba(239,68,68,.38) !important;transition:all .2s}
      .v41-node-head{padding:6px 9px;font-size:11.5px;font-weight:700;display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--border)}
      .v41-node-body{padding:7px 9px;font-size:11px;color:var(--muted);line-height:1.35}
      .v41-pal-btn{width:100%;text-align:left;padding:6px 8px;border-radius:7px;border:1px solid var(--border);background:var(--surface,var(--panel-2));color:var(--text);font-size:11.5px;cursor:pointer;display:flex;align-items:center;gap:6px}
      .v41-pal-btn:hover{border-color:var(--accent)}
      .v41-pal-cat{font-size:10px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);font-weight:700;margin-top:6px}
      .v41-console-out{background:var(--surface,#090d16);color:var(--text,#e2e8f0);font-family:ui-monospace,Consolas,monospace;font-size:11.5px;padding:10px;border-radius:8px;border:1px solid var(--border);min-height:180px;max-height:360px;overflow:auto;white-space:pre-wrap}
      #flows-view input:not([type="checkbox"]):not([type="radio"]),#flows-view select,#flows-view textarea{background:var(--surface,var(--panel-2,#1e293b));color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:7px;padding:6px 8px;font-size:12px;box-sizing:border-box;outline:none}
      #flows-view input:not([type="checkbox"]):not([type="radio"]):focus,#flows-view select:focus,#flows-view textarea:focus{border-color:var(--accent,#38bdf8);box-shadow:0 0 0 2px color-mix(in srgb,var(--accent,#38bdf8) 22%,transparent)}
      #flows-view input::placeholder,#flows-view textarea::placeholder{color:var(--muted,#94a3b8);opacity:.85}
      #flows-view input[type="checkbox"]{accent-color:var(--accent,#38bdf8)}
      .v41-panel-title{font-weight:700;font-size:12.5px;display:flex;align-items:center;gap:6px;color:var(--text)}
      .v41-panel-title .ln-svg-ico{color:var(--accent,#38bdf8);margin-right:0}
    `;
    document.head.appendChild(st);
  }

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
    injectStyles();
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
