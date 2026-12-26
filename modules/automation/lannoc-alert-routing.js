/* Z9 Control Center — The settings card Alert Routing, Quiet Hours & Native Presets. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson } = window.LanMapCore;

  let _alertCfg = null;
  let _alertErr = "";

  function mountAlertRoutingCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v38-alerts-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v38-alerts-card";
      card.dataset.v26Cat = "backups";
      grid.appendChild(card);
    }
    const c = _alertCfg || {};
    const active = Boolean(c.enabled);
    const preset = c.preset || "slack";
    const ev = c.events || {};
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📣 ${esc(t("v38AlertTitle", "Alert Routing, Quiet Hours & Native Presets"))}</h2>
          <span class="badge ${active ? "ok" : ""}">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v38-al-test" ${_alertCfg ? "" : "disabled"}>🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v38-al-save" ${_alertCfg ? "" : "disabled"}>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v38AlertHint", "Route alerts with native payloads for Slack, Microsoft Teams, Ntfy, Gotify, or Discord — with Quiet Hours suppression and critical-outage bypass."))}</p>
      <label class="chk" style="margin:4px 0 8px"><input type="checkbox" id="v38-al-en" ${active ? "checked" : ""} /><span>${esc(t("v38AlertEnable", "Enable Routed Alert Channel"))}</span></label>
      <div class="v24-row">
        <select id="v38-al-preset" style="width:170px">
          <option value="slack" ${preset === "slack" ? "selected" : ""}>Slack</option>
          <option value="teams" ${preset === "teams" ? "selected" : ""}>Microsoft Teams</option>
          <option value="ntfy" ${preset === "ntfy" ? "selected" : ""}>Ntfy</option>
          <option value="gotify" ${preset === "gotify" ? "selected" : ""}>Gotify</option>
          <option value="discord" ${preset === "discord" ? "selected" : ""}>Discord</option>
          <option value="generic" ${preset === "generic" ? "selected" : ""}>Generic JSON</option>
        </select>
        <input id="v38-al-url" type="text" placeholder="https://ntfy.sh/my-topic" value="${esc(c.url || "")}" style="flex:1.4;min-width:190px" />
        <input id="v38-al-tok" type="password" placeholder="${esc(c.hasToken ? t("v36GitTokenSavedPh", "Token (saved)") : t("v38AlertTokPh", "Token (optional, Ntfy/Gotify)"))}" style="flex:1;min-width:140px" />
      </div>
      <div class="v24-row" style="margin-top:8px;gap:12px">
        <label class="chk"><input type="checkbox" id="v38-al-qen" ${c.quietEnabled ? "checked" : ""} /><span>${esc(t("v38AlertQuiet", "Quiet Hours"))}</span></label>
        <input id="v38-al-qs" type="time" value="${esc(c.quietStart || "22:00")}" style="width:110px" />
        <span class="hint">→</span>
        <input id="v38-al-qe" type="time" value="${esc(c.quietEnd || "07:00")}" style="width:110px" />
        <label class="chk"><input type="checkbox" id="v38-al-byp" ${c.bypassCritical !== false ? "checked" : ""} /><span>${esc(t("v38AlertBypass", "Bypass for Critical Outages"))}</span></label>
      </div>
      <div class="v24-row" style="margin-top:6px;gap:12px">
        <label class="chk"><input type="checkbox" id="v38-ev-out" ${ev.outage !== false ? "checked" : ""} /><span>${esc(t("v38EvOutage", "Outages"))}</span></label>
        <label class="chk"><input type="checkbox" id="v38-ev-mac" ${ev.unknownMac !== false ? "checked" : ""} /><span>${esc(t("v38EvMac", "Unknown MACs"))}</span></label>
        <label class="chk"><input type="checkbox" id="v38-ev-ssl" ${ev.sslExpiry !== false ? "checked" : ""} /><span>${esc(t("v38EvSsl", "SSL Expiry"))}</span></label>
        <label class="chk"><input type="checkbox" id="v38-ev-drf" ${ev.drift !== false ? "checked" : ""} /><span>${esc(t("v38EvDrift", "Baseline Drift"))}</span></label>
      </div>
      <div class="hint" id="v38-al-msg" style="margin-top:6px">${esc(_alertErr)}</div>
    `;
    const collect = () => ({
      enabled: Boolean(card.querySelector("#v38-al-en")?.checked),
      preset: card.querySelector("#v38-al-preset")?.value || "slack",
      url: card.querySelector("#v38-al-url")?.value?.trim() || "",
      token: card.querySelector("#v38-al-tok")?.value?.trim() || "",
      quietEnabled: Boolean(card.querySelector("#v38-al-qen")?.checked),
      quietStart: card.querySelector("#v38-al-qs")?.value || "22:00",
      quietEnd: card.querySelector("#v38-al-qe")?.value || "07:00",
      bypassCritical: Boolean(card.querySelector("#v38-al-byp")?.checked),
      events: {
        outage: Boolean(card.querySelector("#v38-ev-out")?.checked),
        unknownMac: Boolean(card.querySelector("#v38-ev-mac")?.checked),
        sslExpiry: Boolean(card.querySelector("#v38-ev-ssl")?.checked),
        drift: Boolean(card.querySelector("#v38-ev-drf")?.checked),
      },
    });
    card.querySelector("#v38-al-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-al-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/alerts/routing", { method: "POST", headers: authHeaders(), body: JSON.stringify(collect()) });
        _alertCfg = res.config || _alertCfg;
        mountAlertRoutingCard();
        const m2 = document.querySelector("#settings-v38-alerts-card #v38-al-msg");
        if (m2) m2.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
    card.querySelector("#v38-al-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v38-al-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v38/alerts/test-channel", { method: "POST", headers: authHeaders(), body: JSON.stringify(collect()) });
        if (msg) msg.textContent = `✅ ${t("v69SentOk", "Sent.")} ${res.preset} (HTTP ${res.status})`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
  }

  async function loadAlertRouting() {
    _alertCfg = null;
    try {
      _alertCfg = (await fetchJson("/api/v38/alerts/routing")).config || {};
      _alertErr = "";
    } catch (e) { _alertErr = "❌ " + e.message; }
    mountAlertRoutingCard();
  }

  function boot() {
    loadAlertRouting();
    document.getElementById("tab-settings")?.addEventListener("click", loadAlertRouting);
    window.addEventListener("lanmap:signed-in", loadAlertRouting);
    window.addEventListener("lanmap:langchange", mountAlertRoutingCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
