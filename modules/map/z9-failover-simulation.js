/* Z9 Control Center — The window that shows which devices lose their connection when others are unplugged. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchOk } = window.LanMapCore;

  function openWindowOverPage(id, title, bodyHtml) {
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

  async function openChaosModal() {
    const topo = window.LanMapApp?.getData?.() || { nodes: [], links: [] };
    const infra = (topo.nodes || []).filter((n) => ["router", "firewall", "switch", "ap", "modem", "wan"].includes(String(n.category || "").toLowerCase()));
    const allNodes = infra.length ? infra : (topo.nodes || []).slice(0, 40);
    const cutNodes = new Set();

    const m = openWindowOverPage("v44-chaos-modal", `✂️ ${esc(t("v44ChaosTitle", "Chaos / Failover Simulator (Click to Cut Cable)"))}`, `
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
        const r = await fetchOk("/api/v44/chaos/simulate", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ cutNodeIds: [...cutNodes] }),
        });
        const isoRows = (r.isolated || []).slice(0, 20).map((x) =>
          `<span class="badge" style="color:${x.critical ? "var(--red)" : "var(--amber)"};border-color:${x.critical ? "var(--red)" : "var(--amber)"}">${x.critical ? "🔥 " : ""}${esc(x.label)}</span>`
        ).join(" ") || `<span class="hint" style="color:var(--green)">✓ ${esc(t("v44ChaosNoIso", "No downstream devices isolated!"))}</span>`;
        const survRows = (r.failoverSurvived || []).slice(0, 12).map((x) =>
          `<span class="badge ok">🛡️ ${esc(x.label)} (${x.remainingLinks})</span>`
        ).join(" ");
        const flRows = (r.triggeredFlows || []).map((f) =>
          `<span class="badge" style="color:var(--accent);border-color:var(--accent)">⚡ ${esc(f.name)}</span>`
        ).join(" ") || `<span class="hint">${esc(t("v44ChaosNoFlow", "No matching Visual Flows armed for these targets."))}</span>`;
        out.innerHTML = `
          <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:8px;text-align:center;margin-bottom:12px">
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosReach", "Reachable"))}</div><b style="color:var(--green);font-size:17px">${r.reachableCount}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosIso", "Isolated"))}</div><b style="color:var(--red);font-size:17px">${r.isolatedCount}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosCrit", "Critical Dark"))}</div><b style="color:var(--amber);font-size:17px">${r.criticalIsolated}</b></div>
            <div style="padding:8px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v44ChaosSurv", "Failover OK"))}</div><b style="color:var(--accent);font-size:17px">${(r.failoverSurvived || []).length}</b></div>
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
          b.style.color = "var(--red)";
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

  window.LanMapFailoverSim = { open: openChaosModal };
})();
