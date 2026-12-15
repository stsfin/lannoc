/* LAN NOC v2.6.0 UI Suite (100% localized, zero hardcoded UI strings):
 * - Network Health Score (0-100) SVG Ring & Breakdown Card in Stats
 * - Per-Device Change History Timeline in Inspector
 * - One-Click Config Export / Import Migration Bundle in Settings (Backups)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1"));
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts = {}) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) { throw new Error(`HTTP ${r.status}`); }
    if (!r.ok) throw new Error((j && j.error) ? j.error : `HTTP ${r.status}`);
    return j;
  }

  // -------------------------------------------------------------------------
  // 1. Network Health Score Card (Top of Stats Grid)
  // -------------------------------------------------------------------------
  function mountHealthScoreCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!grid || document.getElementById("v26-health-card")) return;
    const card = document.createElement("div");
    card.id = "v26-health-card";
    card.className = "stats-chart-card full-span";
    card.dataset.statsId = "v26-health-card";
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:8px">
        <h3>💚 ${esc(t("v26HealthTitle", "Network Health Score"))}</h3>
        <button type="button" class="btn xs" id="v26-refresh-health">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <div id="v26-health-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    const headerCard = grid.querySelector('[data-stats-id="header"]');
    if (headerCard && headerCard.nextSibling) {
      grid.insertBefore(card, headerCard.nextSibling);
    } else {
      grid.prepend(card);
    }
    card.querySelector("#v26-refresh-health")?.addEventListener("click", loadHealthScore);
    loadHealthScore();
  }

  async function loadHealthScore() {
    const body = document.getElementById("v26-health-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v26/health-score");
      const sc = Number(j.score) || 0;
      const color = j.status === "ok" ? "#34d399" : (j.status === "warn" ? "#fbbf24" : "#f87171");
      const r = 30;
      const circ = 2 * Math.PI * r;
      const offset = circ * (1 - sc / 100);
      const b = j.breakdown || {};
      const av = b.availability || {};
      const ws = b.wanSla || {};
      const se = b.security || {};
      const ex = b.expiries || {};
      body.innerHTML = `
        <div style="display:flex;align-items:center;gap:18px;flex-wrap:wrap">
          <div style="position:relative;width:76px;height:76px;flex-shrink:0">
            <svg width="76" height="76" viewBox="0 0 76 76">
              <circle cx="38" cy="38" r="${r}" fill="none" stroke="rgba(148,163,184,0.18)" stroke-width="7"/>
              <circle cx="38" cy="38" r="${r}" fill="none" stroke="${color}" stroke-width="7" stroke-linecap="round"
                stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}" transform="rotate(-90 38 38)"/>
              <text x="38" y="42" text-anchor="middle" fill="${color}" font-size="18" font-weight="900">${sc}</text>
            </svg>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px;flex:1;min-width:240px">
            <button type="button" class="v24-pill ${av.criticalOffline ? "err" : "ok"}" data-health-cat="discovery" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthAvail", "Availability"))} ↗</span>
              <b>${av.online ?? 0}/${av.total ?? 0} (${av.score ?? 0}/${av.max ?? 40})</b>
            </button>
            <button type="button" class="v24-pill ${ws.slaMet === false ? "warn" : "ok"}" data-health-cat="network" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthWan", "WAN SLA"))} ↗</span>
              <b>${ws.uptimePct ?? 100}% (${ws.score ?? 0}/${ws.max ?? 25})</b>
            </button>
            <button type="button" class="v24-pill ${se.highRisk ? "err" : (se.mediumRisk ? "warn" : "ok")}" data-health-cat="security" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthSec", "Security Audit"))} ↗</span>
              <b>${se.score ?? 0}/${se.max ?? 20}</b>
            </button>
            <button type="button" class="v24-pill ${ex.expired ? "err" : (ex.critical ? "warn" : "ok")}" data-health-cat="backups" style="justify-content:space-between;padding:6px 10px;cursor:pointer;font-family:inherit">
              <span>${esc(t("v26HealthExp", "Expiries"))} ↗</span>
              <b>${ex.score ?? 0}/${ex.max ?? 15}</b>
            </button>
          </div>
        </div>
      `;
      body.querySelectorAll("[data-health-cat]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const cat = btn.dataset.healthCat;
          window.LanMapApp?.switchTab?.("settings");
          window._openSettingsCategory?.(cat);
        });
      });
    } catch (err) {
      body.innerHTML = `<div class="v24-pill err">⚠ ${esc(trMsg(err.message || err))}</div>`;
    }
  }

  // -------------------------------------------------------------------------
  // 2. Per-Device Change History Timeline (Inspector)
  // -------------------------------------------------------------------------
  function fieldLabel(f) {
    const map = {
      ip: "IP",
      mac: "MAC",
      status: t("v24ColStatus", "Status"),
      ports: t("v24ColPorts", "Ports"),
      firmware: t("v26FieldFirmware", "Firmware"),
    };
    return map[f] || f;
  }

  async function mountInspectorHistory() {
    const insp = document.getElementById("inspector-body") || document.getElementById("inspector");
    if (!insp) return;
    const node = window.LanMapApp?.getSelectedNode?.();
    if (!node || insp.querySelector("#v26-dev-history-box")) return;

    const box = document.createElement("div");
    box.id = "v26-dev-history-box";
    box.className = "v24-card";
    box.style.marginTop = "10px";
    box.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🕒 ${esc(t("v26DevHistoryTitle", "Device Change History"))}</h3>
      </div>
      <div id="v26-dev-history-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    insp.appendChild(box);

    const body = box.querySelector("#v26-dev-history-body");
    try {
      const j = await fetchJson(`/api/v26/device-history?nodeId=${encodeURIComponent(node.id)}`);
      const rows = (j.entries || []).slice(0, 15).map((e) => {
        const dt = (window.LanMapI18n?.formatTs?.(e.ts) ?? String(e.ts || "").replace("T", " ").slice(0, 16));
        const detail = e.from ? `${e.from} → ${e.to}` : e.to;
        return `<tr><td style="white-space:nowrap;font-size:11px;opacity:0.8">${esc(dt)}</td><td><span class="v24-pill" style="font-size:10px">${esc(fieldLabel(e.field))}</span></td><td style="font-size:11px">${esc(detail)}</td></tr>`;
      }).join("");
      body.innerHTML = rows
        ? `<table class="v24-table"><tbody>${rows}</tbody></table>`
        : `<div class="hint">${esc(t("v26NoDevHistory", "No IP, MAC, port, firmware, or status changes recorded yet for this device."))}</div>`;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  // -------------------------------------------------------------------------
  // 3. One-Click Config Export / Import Migration Bundle (Settings -> Backups)
  // -------------------------------------------------------------------------
  function mountBundleSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!grid || document.getElementById("settings-v26-bundle-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v26-bundle-card";
    card.className = "settings-card";
    card.dataset.settingsCat = "backups";
    let curCat = "hub";
    try { curCat = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (curCat !== "all" && curCat !== "backups") card.classList.add("hidden");
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📦 ${esc(t("v26BundleTitle", "Migration Bundle (Export / Import All)"))}</h2>
      </div>
      <p class="hint">${esc(t("v26BundleHint", "Export topology, settings, rack layouts, and WoL schedules into a single JSON file to migrate between Docker and Windows."))}"</p>
      <div class="v24-row">
        <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;cursor:pointer">
          <input type="checkbox" id="v26-bundle-secrets" />
          <span>${esc(t("v26BundleIncSecrets", "Include saved passwords & API keys"))}</span>
        </label>
        <button type="button" class="btn primary" id="v26-bundle-export">⬇ ${esc(t("v26BundleExportBtn", "Export Bundle"))}</button>
        <label class="btn" style="cursor:pointer;margin:0">
          ⬆ ${esc(t("v26BundleImportBtn", "Import Bundle"))}
          <input type="file" id="v26-bundle-file" accept=".json,application/json" style="display:none" />
        </label>
      </div>
      <div class="hint" id="v26-bundle-msg"></div>
    `;
    // Clean stray quote if any
    card.querySelector("p.hint").textContent = t("v26BundleHint", "Export topology, settings, rack layouts, and WoL schedules into a single JSON file to migrate between Docker and Windows.");
    grid.appendChild(card);

    card.querySelector("#v26-bundle-export")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v26-bundle-msg");
      const incSec = !!card.querySelector("#v26-bundle-secrets")?.checked;
      try {
        const j = await fetchJson(`/api/v26/bundle/export?secrets=${incSec ? "1" : "0"}`, { headers: adminHeaders() });
        const blob = new Blob([JSON.stringify(j, null, 2)], { type: "application/json;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `lan-noc-bundle-${new Date().toISOString().slice(0, 10)}.json`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 1000);
        if (msg) msg.textContent = t("v26BundleExportOk", "✓ Migration bundle exported.");
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      }
    });

    card.querySelector("#v26-bundle-file")?.addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const msg = card.querySelector("#v26-bundle-msg");
      try {
        const txt = await file.text();
        const bundle = JSON.parse(txt);
        await fetchJson("/api/v26/bundle/import", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify(bundle),
        });
        if (msg) msg.textContent = t("v26BundleImportOk", "✓ Bundle imported! Reloading…");
        setTimeout(() => location.reload(), 1200);
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${trMsg(err.message || err)}`;
      } finally {
        e.target.value = "";
      }
    });
  }

  function refreshLanguage() {
    document.getElementById("v26-health-card")?.remove();
    mountHealthScoreCard();
    document.getElementById("settings-v26-bundle-card")?.remove();
    mountBundleSettingsCard();
    document.getElementById("v26-dev-history-box")?.remove();
    mountInspectorHistory();
  }

  function boot() {
    mountHealthScoreCard();
    mountBundleSettingsCard();
    const insp = document.getElementById("inspector-body") || document.getElementById("inspector");
    if (insp && !insp.dataset.v26Obs) {
      insp.dataset.v26Obs = "1";
      new MutationObserver(() => mountInspectorHistory()).observe(insp, { childList: true, subtree: false });
    }
  }

  window.LanMapV26 = { refreshLanguage, loadHealthScore };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 550));
  } else {
    setTimeout(boot, 550);
  }
})();
