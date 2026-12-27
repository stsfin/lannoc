/* Z9 Control Center — The card Rack Environmental & Leak Sensor Wall on the Rack page. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, onClick, askDelete } = window.LanMapCore;

  const post = (url, body) => fetchJson(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(body || {}) });
  const when = (ts) => (ts ? window.LanMapI18n?.formatTs?.(ts) ?? ts : "");

  async function mountRackEnvCard() {
    const rackView = document.getElementById("rack-view");
    if (!rackView) return;
    let card = document.getElementById("v52-rack-env-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v52-rack-env-card";
      card.className = "v24-card";
      card.style.maxWidth = "1280px";
      card.style.margin = "14px auto 0";
      rackView.appendChild(card);
    }
    await refreshRackEnvCard(card);
  }

  async function refreshRackEnvCard(card) {
    if (!card) return;
    let d = { sensors: [] }, failed = "";
    try { d = await fetchJson("/api/v52/rack-env"); } catch (e) { failed = "❌ " + e.message; }
    const icons = { temp: "🌡️", humidity: "💧", leak: "🌊", door: "🚪" };
    const cardsHtml = (d.sensors || []).map((s) => {
      const col = { critical: "var(--red)", warn: "var(--amber)", ok: "var(--green)" }[s.status] || "var(--muted)";
      const wet = { critical: t("envWet", "Water!"), warn: t("envOpen", "Open"), ok: s.type === "leak" ? t("envDry", "Dry") : t("envClosed", "Closed") };
      const value = s.type === "leak" || s.type === "door" ? wet[s.status] || "—" : s.value === "" || s.value == null ? "—" : `${s.value}${s.unit || ""}`;
      const stamp = s.updatedAt ? when(s.updatedAt) : t("notCheckedYet", "Not checked yet");
      return `<div style="padding:10px;border:1px solid ${col};border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:4px">
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span style="font-weight:700;font-size:12.5px">${icons[s.type] || "📡"} ${esc(s.name)}</span>
          <button type="button" class="btn xs" data-del-env="${esc(s.id)}">✕</button>
        </div>
        <div style="font-size:20px;font-weight:800;color:${col}">${esc(value)}</div>
        <div class="hint" style="font-size:11px">${esc(s.rack)} · ${esc(s.source === "manual" ? t("v47GwManual", "Manual") : String(s.source).toUpperCase())}${s.entityId ? ` · ${esc(s.entityId.replace(/\/\/[^/@]*@/, "//"))}` : ""}</div>
        <div class="hint" style="font-size:11px">${esc(stamp)}</div>
        ${s.lastError ? `<div style="font-size:11px;color:var(--amber)">${esc(t("envErr", "Could not be read: {why}").replace("{why}", s.lastError))}</div>` : ""}
      </div>`;
    }).join("");
    card.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🌡️ ${esc(t("v52EnvTitle", "Rack Environmental & Leak Sensor Wall"))} ${d.alertCount ? `<span class="badge" style="background:#ef4444;color:#fff">${esc(t("v56RmmFltAlerts", "Alerts"))}: ${d.alertCount}</span>` : ""}</h3>
        <button type="button" class="btn xs" id="v52-env-poll">🔄 ${esc(t("v52EnvPollBtn", "Poll HA / Shelly"))}</button>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("v52EnvHint", "Track rack temperature, humidity, water-leak, and cabinet door sensors from Home Assistant, Shelly H&T or SNMP."))}</p>
      <div class="v24-row" style="margin-bottom:10px;flex-wrap:wrap">
        <input id="v52-env-name" type="text" placeholder="${esc(t("v52EnvNamePh", "Sensor name (e.g. Top-of-Rack Temp)"))}" style="flex:1;min-width:150px" />
        <input id="v52-env-rack" type="text" value="Main Rack" placeholder="${esc(t("v52EnvRackPh", "Rack"))}" style="width:110px" />
        <select id="v52-env-type" class="btn xs"><option value="temp">🌡️ ${esc(t("v52EnvTempOpt", "Temp (°C)"))}</option><option value="humidity">💧 ${esc(t("v52EnvHumOpt", "Humidity (%)"))}</option><option value="leak">🌊 ${esc(t("v52EnvLeakOpt", "Water Leak"))}</option><option value="door">🚪 ${esc(t("v52EnvDoorOpt", "Cabinet Door"))}</option></select>
        <select id="v52-env-src" class="btn xs"><option value="ha">Home Assistant</option><option value="shelly">Shelly HTTP</option><option value="snmp">SNMP</option><option value="manual">${esc(t("v47GwManual", "Manual"))}</option></select>
        <input id="v52-env-eid" type="text" placeholder="sensor.rack_temp · http://shelly/status · snmp://public@10.0.0.5/1.3.6.1…?div=10" style="flex:1;min-width:150px" />
        <input id="v52-env-val" type="text" value="" placeholder="${esc(t("v52EnvValPh", "Value"))}" style="width:68px" />
        <input id="v52-env-min" type="number" step="any" placeholder="${esc(t("envMin", "Lowest OK"))}" style="width:96px" />
        <input id="v52-env-max" type="number" step="any" placeholder="${esc(t("envMax", "Highest OK"))}" style="width:96px" />
        <button type="button" class="btn xs primary" id="v52-env-add">＋ ${esc(t("v24AddBtn", "Add"))}</button>
      </div>
      <div class="hint" id="v52-env-msg" style="margin-bottom:6px"></div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px">${cardsHtml || `<div class="hint">${esc(failed || t("v52EnvEmpty", "No environmental sensors added yet."))}</div>`}</div>
    `;
    const val = (id) => card.querySelector(id)?.value?.trim() || "";
    onClick(card, "#v52-env-add", "#v52-env-msg", async () => {
      const tp = val("#v52-env-type") || "temp";
      const manual = val("#v52-env-src") === "manual";
      await post("/api/v52/rack-env", {
        name: val("#v52-env-name") || card.querySelector("#v52-env-type").selectedOptions[0].textContent, rack: val("#v52-env-rack"), type: tp, source: val("#v52-env-src") || "manual",
        entityId: val("#v52-env-eid"), minThreshold: val("#v52-env-min"), maxThreshold: val("#v52-env-max"),
        // no made-up reading: a polled sensor starts empty; one kept by hand starts dry / closed
        value: val("#v52-env-val") || (manual && (tp === "leak" || tp === "door") ? "off" : ""),
      });
      await refreshRackEnvCard(card);
    });
    onClick(card, "#v52-env-poll", "#v52-env-msg", async () => {
      await post("/api/v52/rack-env/poll");
      await refreshRackEnvCard(card);
    });
    card.querySelectorAll("[data-del-env]").forEach((b) => onClick(card, `[data-del-env="${CSS.escape(b.dataset.delEnv)}"]`, "#v52-env-msg", async () => {
      const name = d.sensors.find((s) => s.id === b.dataset.delEnv)?.name || "";
      if (!(await askDelete(name))) return;
      await post("/api/v52/rack-env/delete", { id: b.dataset.delEnv });
      await refreshRackEnvCard(card);
    }));
  }

  function boot() {
    mountRackEnvCard();
    document.getElementById("tab-rack")?.addEventListener("click", () => setTimeout(mountRackEnvCard, 120));
    window.addEventListener("lanmap:signed-in", mountRackEnvCard);
    window.addEventListener("lanmap:langchange", mountRackEnvCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 800));
  else setTimeout(boot, 800);
})();
