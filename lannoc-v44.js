/* LAN NOC v4.4 — Phase 3 Completion UI:
 * 1. Chaos / Failover Simulator ("Click to Cut Cable" — NOC Tools modal)
 * 2. One-Click Compliance & MSP Audit Pack (ISO 27001 / NIS2 ZIP — Report Center & NOC Tools)
 * 3. Public IPv4/IPv6 ASN, Reverse DNS & DNSBL Monitor (Stats tab)
 * 4. Live Config Drift Alerting (Audit tab, Maintenance Window aware)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      if (window.LanMapAuth && typeof window.LanMapAuth.getHeaders === "function") {
        Object.assign(h, window.LanMapAuth.getHeaders());
      }
      const tok =
        sessionStorage.getItem("lanmap_auth_token_v1") ||
        localStorage.getItem("lanmap_admin_token_v1") ||
        sessionStorage.getItem("lanmap_admin_token") ||
        localStorage.getItem("lanmap_admin_token") ||
        "";
      if (tok) {
        h["X-LanMap-Token"] = tok;
        h["X-Admin-Token"] = tok;
      }
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

  function openModal(id, title, bodyHtml) {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      m.style.cssText = "position:fixed;inset:0;z-index:9992;background:rgba(2,6,23,.74);display:flex;align-items:center;justify-content:center;padding:16px";
      m.addEventListener("click", (e) => { if (e.target === m) m.remove(); });
      document.body.appendChild(m);
    }
    m.innerHTML = `
      <div class="modal-card" style="max-width:820px;width:100%;max-height:88vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>${title}</h3>
          <button type="button" class="btn xs" data-close="1">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto">${bodyHtml}</div>
      </div>`;
    m.querySelector("[data-close]")?.addEventListener("click", () => m.remove());
    if (!m._escBound) {
      // Escape closes it like the other dialogs (the Chaos simulator ignored it).
      m._escBound = true;
      const onKey = (e) => {
        if (!document.body.contains(m)) { document.removeEventListener("keydown", onKey); return; }
        if (e.key === "Escape") { e.stopPropagation(); m.remove(); document.removeEventListener("keydown", onKey); }
      };
      document.addEventListener("keydown", onKey);
    }
    return m;
  }

  // ── 1. Chaos / Failover Simulator ("Click to Cut Cable") ─────────────────
  async function openChaosModal() {
    const topo = window.LanMapApp?.getData?.() || { nodes: [], links: [] };
    const infra = (topo.nodes || []).filter((n) => ["router", "firewall", "switch", "ap", "modem", "wan"].includes(String(n.category || "").toLowerCase()));
    const allNodes = infra.length ? infra : (topo.nodes || []).slice(0, 40);
    const cutNodes = new Set();

    const m = openModal("v44-chaos-modal", `✂️ ${esc(t("v44ChaosTitle", "Chaos / Failover Simulator (Click to Cut Cable)"))}`, `
      <div class="hint" style="margin-bottom:10px">${esc(t("v44ChaosSub", "Toggle switches, routers, or uplinks offline to simulate blast radius, verify redundant failover paths, and preview which Visual Flows will trigger."))}</div>
      <div id="v44-chaos-picks" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px">
        ${allNodes.map((n) => `<button type="button" class="btn xs v44-chaos-node" data-nid="${esc(n.id)}">🔌 ${esc(n.label || n.id)}</button>`).join("")}
      </div>
      <div style="display:flex;gap:8px;margin-bottom:12px">
        <button type="button" class="btn xs primary" id="v44-chaos-run">⚡ ${esc(t("v44ChaosRun", "Simulate Failover"))}</button>
        <button type="button" class="btn xs" id="v44-chaos-clear">↺ ${esc(t("v44ChaosReset", "Reset Cuts"))}</button>
      </div>
      <div id="v44-chaos-out" class="hint">${esc(t("v44ChaosPickHint", "Select one or more devices above to unplug, then click Simulate Failover."))}</div>
    `);

    const runSim = async () => {
      const out = m.querySelector("#v44-chaos-out");
      if (!cutNodes.size) {
        if (out) out.innerHTML = `<div class="hint">${esc(t("v44ChaosPickHint", "Select one or more devices above to unplug, then click Simulate Failover."))}</div>`;
        return;
      }
      if (out) out.innerHTML = `<div class="hint">${esc(t("v24Loading", "Loading…"))}</div>`;
      try {
        const r = await fetchJson("/api/v44/chaos/simulate", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ cutNodeIds: [...cutNodes] }),
        });
        const isoRows = (r.isolated || []).slice(0, 20).map((x) =>
          `<span class="badge" style="color:${x.critical ? "#f87171" : "#fbbf24"};border-color:${x.critical ? "#ef4444" : "#f59e0b"}">${x.critical ? "🔥 " : ""}${esc(x.label)}</span>`
        ).join(" ") || `<span class="hint" style="color:#22c55e">✓ ${esc(t("v44ChaosNoIso", "No downstream devices isolated!"))}</span>`;
        const survRows = (r.failoverSurvived || []).slice(0, 12).map((x) =>
          `<span class="badge ok">🛡️ ${esc(x.label)} (${x.remainingLinks})</span>`
        ).join(" ");
        const flRows = (r.triggeredFlows || []).map((f) =>
          `<span class="badge" style="color:#38bdf8;border-color:#38bdf8">⚡ ${esc(f.name)}</span>`
        ).join(" ") || `<span class="hint">${esc(t("v44ChaosNoFlow", "No matching Visual Flows armed for these targets."))}</span>`;
        out.innerHTML = `
          <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px;text-align:center;margin-bottom:12px">
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosReach", "Reachable"))}</div><b style="color:#22c55e;font-size:17px">${r.reachableCount}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosIso", "Isolated"))}</div><b style="color:#ef4444;font-size:17px">${r.isolatedCount}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosCrit", "Critical Dark"))}</div><b style="color:#f59e0b;font-size:17px">${r.criticalIsolated}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosSurv", "Failover OK"))}</div><b style="color:#38bdf8;font-size:17px">${(r.failoverSurvived || []).length}</b></div>
          </div>
          <div style="margin-bottom:8px"><b>🔴 ${esc(t("v44ChaosIsoLbl", "Isolated Downstream Devices"))}:</b><div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:4px">${isoRows}</div></div>
          ${survRows ? `<div style="margin-bottom:8px"><b>🟢 ${esc(t("v44ChaosSurvLbl", "Survived via Redundant Path"))}:</b><div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:4px">${survRows}</div></div>` : ""}
          <div><b>⚡ ${esc(t("v44ChaosFlowsLbl", "Visual Flows Triggered"))}:</b><div style="display:flex;gap:5px;flex-wrap:wrap;margin-top:4px">${flRows}</div></div>
        `;
      } catch (e) { if (out) out.textContent = `⚠ ${trMsg(e.message)}`; }
    };

    m.querySelectorAll(".v44-chaos-node").forEach((b) => {
      b.addEventListener("click", () => {
        const nid = b.dataset.nid;
        if (cutNodes.has(nid)) {
          cutNodes.delete(nid);
          b.style.borderColor = "";
          b.style.color = "";
        } else {
          cutNodes.add(nid);
          b.style.borderColor = "#ef4444";
          b.style.color = "#f87171";
        }
      });
    });
    m.querySelector("#v44-chaos-run")?.addEventListener("click", runSim);
    m.querySelector("#v44-chaos-clear")?.addEventListener("click", () => {
      cutNodes.clear();
      m.querySelectorAll(".v44-chaos-node").forEach((b) => { b.style.borderColor = ""; b.style.color = ""; });
      runSim();
    });
  }

  // ── 2. Public IPv4/IPv6 ASN, Reverse DNS & DNSBL Monitor (Stats) ─────────
  async function renderNetIntelCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v44-net-intel-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v44-net-intel-card";
      card.className = "stats-chart-card";
      card.dataset.statsId = "v44-net-intel";
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v44/net-intel");
      const blBadges = (d.dnsbl || []).map((b) =>
        `<span class="badge" style="color:${b.listed ? "#f87171" : "#22c55e"};border-color:${b.listed ? "#ef4444" : "#22c55e"}">${b.listed ? "⚠" : "✓"} ${esc(b.name)}</span>`
      ).join(" ") || `<span class="hint">—</span>`;
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🌍 ${esc(t("v44NetIntelTitle", "Public IP, ASN & DNSBL Monitor"))}</h3>
          <button type="button" class="btn xs" id="v44-ni-ref">↻</button>
        </div>
        <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;font-size:11.5px;margin-bottom:8px">
          <div><span class="hint">IPv4:</span> <code>${esc(d.ipv4 || "—")}</code></div>
          <div><span class="hint">IPv6:</span> <code>${esc(d.ipv6 || "—")}</code></div>
          <div><span class="hint">ASN / ISP:</span> <b>${esc([d.asn, d.org, d.country].filter(Boolean).join(" · ") || "—")}</b></div>
          <div><span class="hint">rDNS:</span> <code>${esc(d.rdns || "—")}</code></div>
        </div>
        <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center">
          <span class="hint" style="font-size:11px">DNSBL:</span> ${blBadges}
        </div>
      `;
      card.querySelector("#v44-ni-ref")?.addEventListener("click", renderNetIntelCard);
    } catch (_) {}
  }

  // ── 3. Live Config Drift Alerting Card (Audit Tab) ───────────────────────
  async function renderConfigDriftCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v44-config-drift-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v44-config-drift-card";
      card.className = "stats-chart-card";
      card.style.cssText = "min-width:0;max-width:100%;overflow:hidden;box-sizing:border-box";
      grid.appendChild(card);
    }
    try {
      const d = await fetchJson("/api/v44/config-drift");
      const badgeCol = d.driftedCount > 0 ? "#ef4444" : "#22c55e";
      const rows = (d.items || []).slice(0, 8).map((it) => {
        const stCol = it.status === "drifted" ? (it.suppressed ? "#f59e0b" : "#ef4444") : "#22c55e";
        const stTxt = it.status === "drifted"
          ? (it.suppressed ? t("v44DriftMuted", "Muted (Maint)") : t("v44DriftAlert", "Drifted"))
          : (it.status === "clean" ? t("v44DriftClean", "Clean") : t("v44DriftPending", "Pending"));
        return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px;min-width:0">
          <span style="min-width:0;word-break:break-word"><b>${esc(it.label)}</b> <span class="hint">(${esc(it.category)})</span></span>
          <span style="color:${stCol};font-weight:700;white-space:nowrap;flex-shrink:0">${esc(stTxt)} <code class="hint">${esc(it.hash)}</code></span>
        </div>`;
      }).join("") || `<div class="hint">${esc(t("v44DriftEmpty", "No router, switch, or firewall nodes tracked yet."))}</div>`;

      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;max-width:100%">
          <div style="display:flex;align-items:center;gap:8px;min-width:0;flex:1 1 180px">
            <h3 style="margin:0;white-space:normal;word-break:break-word;line-height:1.25">🧬 ${esc(t("v44DriftTitle", "Live Config Drift Alerting"))}</h3>
            <span class="badge" style="color:${badgeCol};border-color:${badgeCol};white-space:nowrap;flex-shrink:0">${d.driftedCount || 0} / ${d.trackedCount || 0}</span>
          </div>
          <div style="display:flex;gap:5px;flex-wrap:wrap;max-width:100%">
            <button type="button" class="btn xs" id="v44-drift-check">🔍 ${esc(t("v44DriftCheckBtn", "Check"))}</button>
            <button type="button" class="btn xs" id="v44-drift-approve">✓ ${esc(t("v44DriftApproveBtn", "Approve Baseline"))}</button>
          </div>
        </div>
        ${rows}
      `;
      card.querySelector("#v44-drift-check")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v44/config-drift/check", { method: "POST", headers: adminHeaders() });
          window.LanMapUI?.toast?.(t("v44DriftCheckedMsg", "Config drift check complete"), "ok");
          renderConfigDriftCard();
        } catch (err) {
          window.LanMapUI?.toast?.(trMsg(err.message || "Drift check failed"), "err");
        }
      });
      card.querySelector("#v44-drift-approve")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v44/config-drift/approve", { method: "POST", headers: adminHeaders() });
          window.LanMapUI?.toast?.(t("v44DriftApprovedMsg", "Baseline approved — all tracked devices marked Clean"), "ok");
          renderConfigDriftCard();
        } catch (err) {
          window.LanMapUI?.toast?.(trMsg(err.message || "Approve baseline failed"), "err");
        }
      });
    } catch (_) {}
  }

  function refreshAll() {
    renderNetIntelCard();
    renderConfigDriftCard();
  }

  window.LanMapV44 = {
    openChaosModal,
    refreshLanguage: refreshAll,
  };

  function boot() {
    setTimeout(refreshAll, 700);
    document.getElementById("tab-stats")?.addEventListener("click", () => setTimeout(renderNetIntelCard, 120));
    document.getElementById("tab-audit")?.addEventListener("click", () => setTimeout(renderConfigDriftCard, 120));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
