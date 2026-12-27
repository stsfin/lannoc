/* Z9 Control Center — The card with the trap ports on Audit, and the settings card that leads to it. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchOk, serverText, statsCard, loadCard, drawCard, redrawCard, moreRows } = window.LanMapCore;

  async function mountCanaryCard(fresh) {
    const card = statsCard("audit-grid", "v46-canary-card");
    if (!card) return;
    let d = { enabled: false, running: false, ports: [2323, 4450, 6379], boundPorts: [], hits: [] };
    d = await loadCard(card, "/api/v46/canary", d);
    if (!d) return;
    const hitsHtml = (d.hits || []).slice(0, 15).map((h) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:5px 8px;border:1px solid rgba(239,68,68,.45);border-radius:7px;background:rgba(239,68,68,.10);font-size:11.5px">
        <span>🚨 <b>${esc(h.nodeLabel || h.sourceIp)}</b> (${esc(h.sourceIp)}) → :<b>${esc(h.port)}</b></span>
        <span class="hint">${esc((window.LanMapI18n?.formatTs?.(h.ts, { seconds: true }) ?? (h.ts || "").replace("T", " ").slice(0, 19)))}</span>
      </div>`).join("") + moreRows(d.hitCount, 15);
    drawCard(card, `
      <div class="settings-card-head">
        <h3>🍯 ${esc(t("v46CanaryTitle", "Canary / Honeypot Port Trap"))}</h3>
        <div style="display:flex;gap:5px;align-items:center">
          <span class="badge ${d.running ? "ok" : ""}">${d.running ? `${esc(t("v75On", "On"))} (${esc((d.boundPorts || []).join(", "))})` : esc(t("v75Off", "Off"))}</span>
          <button type="button" class="btn xs" id="v46-can-clear">🧹</button>
        </div>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-can-ports" type="text" value="${esc((d.ports || []).join(", "))}" placeholder="2323, 4450, 6379" style="flex:1;min-width:140px" />
        <button type="button" class="btn xs ${d.running ? "danger" : "primary"}" id="v46-can-toggle">${d.running ? `⏹ ${esc(t("v46StopBtn", "Stop"))}` : `▶ ${esc(t("v46ArmBtn", "Arm Trap"))}`}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:170px;overflow:auto">${hitsHtml || `<div class="hint">${esc(t("v46CanaryEmpty", "No intrusion tripwire hits recorded. Arm decoy ports above to detect LAN port scanners."))}</div>`}</div>
      ${(d.failedPorts || []).length ? `<div style="font-size:11.5px;margin-top:5px;color:var(--amber)">⚠️ ${esc(serverText("v46CanaryBusy", "Could not open: {ports}. Another program may be using them.", { ports: d.failedPorts.join(", ") }))}</div>` : ""}
      <div id="v46-can-msg" class="hint" style="margin-top:4px"></div>
    `, fresh);
    const msg = card.querySelector("#v46-can-msg");
    card.querySelector("#v46-can-toggle")?.addEventListener("click", async () => {
      try {
        await fetchOk("/api/v46/canary/config", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ enabled: !d.running, ports: card.querySelector("#v46-can-ports")?.value || "" }),
        });
        mountCanaryCard(true);
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v46-can-clear")?.addEventListener("click", async () => {
      if (!(await window.LanMapUI.confirm(t("canaryClearAsk", "Delete the list of hits?"), { danger: true }))) return;
      try { await fetchOk("/api/v46/canary/clear", { method: "POST", headers: authHeaders(), body: "{}" }); mountCanaryCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
  }

  function mountCanarySettingsShortcut() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    document.getElementById("settings-v46-canary-card")?.remove();
    const card = document.createElement("div");
    card.id = "settings-v46-canary-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "security";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🍯 ${esc(t("v46CanaryTitle", "Canary / Honeypot Port Trap"))}</h3>
        <button type="button" class="btn xs primary" id="v46-canary-jump">🛡️ ${esc(t("v46OpenAuditBtn", "Open in Audit ↗"))}</button>
      </div>
      <p class="hint" style="margin:0">${esc(t("canaryAbout", "Opens ports on the Z9 server that nobody should use, and alerts you when somebody connects to one."))}</p>
    `;
    grid.appendChild(card);
    card.querySelector("#v46-canary-jump")?.addEventListener("click", () => {
      document.getElementById("tab-audit")?.click();
      setTimeout(() => document.getElementById("v46-canary-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 120);
    });
  }

  function boot() {
    mountCanarySettingsShortcut();
    setTimeout(mountCanaryCard, 650);
    document.getElementById("tab-audit")?.addEventListener("click", mountCanaryCard);
    window.addEventListener("lanmap:signed-in", mountCanaryCard);
    window.addEventListener("lanmap:langchange", () => {
      mountCanaryCard();
      redrawCard("settings-v46-canary-card", mountCanarySettingsShortcut);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
