/* Z9 Control Center — Which integrations are in use: a hint in the side panel while there is none, and a message when a new one starts. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, authHeaders, rmmHeaders } = window.LanMapCore;

  // Settings of these have an enabled switch, most also a configured mark (Hue and DIRIGERA are switched on before there is a bridge).
  const NAMES = ["asus", "nebula", "aruba", "arubaCentral", "routeros", "swos", "ilo", "snmp", "dirigera", "hue", "homey", "homeAssistant", "sagemcom", "dnsGuard", "speedtestTracker"];
  const inUse = (o) => Boolean(o && ("configured" in o ? o.configured && o.enabled !== false : o.enabled));
  const CATS = ["network", "switches", "servers", "smarthome", "dns", "cloud", "rmm", "telemetry"];

  let active = null;  // the ids of the integrations in use; null: not known yet

  async function refresh() {
    try {
      const s = await fetchJson("/api/settings", { headers: authHeaders() });
      const other = (url, headers, used) => fetchJson(url, { headers }).then(used).catch(() => false);
      const [nokia, rmm] = await Promise.all([
        other("/api/v24/nokia", authHeaders(), (j) => Boolean(j.config?.enabled && j.config?.host)),
        other("/api/v56/rmm-agent/list", rmmHeaders(), (j) => (j.agents || []).length > 0),
      ]);
      const own = s.integrations || {};
      active = new Set(NAMES.filter((id) => inUse(s[id])));
      if (s.dnsBlockerUrl) active.add("dnsBlocker");
      if (own.truenasEnabled) active.add("truenas");
      if (own.prusaEnabled) active.add("prusa");
      if (own.windowsEnabled) active.add("windows");
      if (nokia) active.add("nokia");
      if (rmm) active.add("rmm");
      drawHint();
    } catch (_) {}  // not signed in: nothing is said
  }

  function drawHint() {
    document.getElementById("v55-insp-no-integ")?.remove();
    const body = document.getElementById("insp-body");
    if (!active || active.size || !document.getElementById("insp-overview-tip")) return;
    const box = document.createElement("div");
    box.id = "v55-insp-no-integ";
    box.className = "kv-box";
    box.style.cssText = "margin-top:8px;text-align:center;padding:12px";
    box.innerHTML = `
      <div class="hint" style="font-size:12px;margin-bottom:6px">${esc(t("v55NoIntegYet", "No integrations active yet — add router, switch, NAS, or smart-home integrations to unlock live device modules."))}</div>
      <button type="button" class="btn xs primary" id="v55-go-settings">${ico("settings", 13)}${esc(t("v55AddIntegBtn", "Add Integrations"))} →</button>
    `;
    body.appendChild(box);
    box.querySelector("#v55-go-settings").addEventListener("click", () => document.getElementById("tab-settings")?.click());
  }

  // After a Save on the card of an integration: says so when one is in use that was not before.
  function watchSaves() {
    document.addEventListener("click", (e) => {
      const btn = e.target?.closest?.("#settings-view button.primary, #settings-view [id*='save'], #settings-view [id*='Save']");
      if (!CATS.includes(btn?.closest(".settings-card")?.dataset.v26Cat)) return;
      const before = active;
      setTimeout(async () => {
        await refresh();
        if (before && [...active].some((id) => !before.has(id))) toast(t("v55ModActivated", "Module activated in Device View"));
      }, 700);
    });
  }

  function boot() {
    watchSaves();
    const body = document.getElementById("insp-body");
    // The side panel is drawn anew often, and the hint goes with it.
    if (body) new MutationObserver(() => { if (!document.getElementById("v55-insp-no-integ")) drawHint(); }).observe(body, { childList: true });
    setTimeout(refresh, 750);
    ["lanmap:signed-in", "lanmap:langchange"].forEach((name) => window.addEventListener(name, refresh));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
