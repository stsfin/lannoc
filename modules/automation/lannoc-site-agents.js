/* Z9 Control Center — The settings card for the script that reports the network of another site. */
(() => {
  "use strict";

  const { t, esc, fetchJson } = window.LanMapCore;

  let _agents = [];
  let _agentsErr = "";

  function mountAgentSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v38-agent-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v38-agent-card";
      card.dataset.v26Cat = "discovery";
      grid.appendChild(card);
    }
    const onlineCnt = (_agents || []).filter((a) => a.online).length;
    const rows = (_agents || []).map((a) =>
      `<div style="display:flex;justify-content:space-between;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span>${a.online ? "🟢" : "⚪"} <b>${esc(a.site)}</b> · ${esc(a.hostname)} (${a.hostCount} ${esc(t("hostsWord", "hosts"))})</span>
        <span class="hint">${esc(a.lastSeen || "")}</span>
      </div>`
    ).join("");
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛰️ ${esc(t("v38AgentTitle", "Remote Site Push Agent (lannoc-agent.py)"))}</h2>
          <span class="badge ${onlineCnt > 0 ? "ok" : ""}">${onlineCnt > 0 ? `${onlineCnt} ${esc(t("v35OnlineLbl", "online"))}` : esc(t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <button type="button" class="btn xs primary" id="v38-agent-dl">⬇ ${esc(t("v38AgentDlBtn", "Download Agent"))}</button>
      </div>
      <p class="hint">${esc(t("v38AgentHint", "Drop this zero-dependency Python script onto any remote Raspberry Pi, branch Linux server, or cloud VM behind NAT to push local subnet discoveries to Z9 Control Center over HTTPS + API Key."))}</p>
      <div class="v24-row">
        <input id="v38-agent-site" type="text" placeholder="${esc(t("v38AgentSitePh", "Site name (e.g. Branch-Office)"))}" style="flex:1;min-width:180px" />
        <button type="button" class="btn xs" id="v38-agent-refresh">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      ${_agentsErr ? `<div class="hint" style="margin-top:6px">${esc(_agentsErr)}</div>` : ""}
      ${rows ? `<div style="margin-top:8px;display:flex;flex-direction:column;gap:4px">${rows}</div>` : ""}
    `;
    card.querySelector("#v38-agent-dl")?.addEventListener("click", () => {
      const site = card.querySelector("#v38-agent-site")?.value?.trim() || "Branch-Office";
      window.open(`/api/v38/agent/download?site=${encodeURIComponent(site)}`, "_blank");
    });
    card.querySelector("#v38-agent-refresh")?.addEventListener("click", loadAgents);
  }

  async function loadAgents() {
    try {
      const r = await fetchJson("/api/v38/agents");
      _agents = r.agents || [];
      _agentsErr = "";
    } catch (e) { _agentsErr = "❌ " + e.message; }
    mountAgentSettingsCard();
  }

  function boot() {
    loadAgents();
    document.getElementById("tab-settings")?.addEventListener("click", loadAgents);
    window.addEventListener("lanmap:signed-in", loadAgents);
    window.addEventListener("lanmap:langchange", mountAgentSettingsCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
