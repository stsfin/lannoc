/* Z9 Control Center — The settings card with a switch for each outside service that Z9 asks. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, drawCard, say } = window.LanMapCore;

  async function mountExternalLookupsCard(fresh) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let data;
    try { data = await fetchJson("/api/external-lookups"); } catch (_) { return; } // without the saved choices a click on Save would turn all of them on
    let card = document.getElementById("settings-external-lookups-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-external-lookups-card";
      card.dataset.v26Cat = "security";
      grid.appendChild(card);
    }
    const lk = data.lookups || {};
    const hostsOf = (id) => (data.services || []).find((x) => x.id === id)?.hosts || "";
    const rows = [
      ["publicIp", t("extLkPublicIp", "Public IP, ASN & Geolocation")],
      ["spotPrice", t("extLkSpotPrice", "Electricity Spot-Price Feed (spot-hinta.fi)")],
      ["spotElecz", t("extLkSpotElecz", "Electricity Prices — elecz-api (40+ countries)")],
      ["spotEntsoe", t("extLkSpotEntsoe", "Electricity Prices — ENTSO-E Transparency (Europe)")],
      ["spotOctopus", t("extLkSpotOctopus", "Electricity Prices — Octopus Agile (Great Britain)")],
      ["dnsbl", t("extLkDnsbl", "DNS Blocklist Checks")],
      ["updateCheck", t("extLkUpdateCheck", "Z9 Version Update Checks")],
      ["macLookup", t("extLkMacLookup", "MAC Address Vendor Lookup")],
      ["rdap", t("extLkRdap", "Domain Registration (RDAP)")],
      ["threatFeed", t("thrRadarTitle", "Connections to Known Malware Addresses (abuse.ch)")],
      ["cveFeeds", t("v86TabCve", "CVE Radar")],
    ];
    drawCard(card, `
      <div class="settings-card-head">
        <h2>🌐 ${esc(t("extLkTitle", "Outside Lookups & Privacy"))}</h2>
        <button type="button" class="btn xs primary" id="ext-lk-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <p class="hint">${esc(t("extLkHint", "Choose which external services Z9 may contact. When a switch is off, Z9 sends no requests to those addresses."))}</p>
      <div style="display:flex;flex-direction:column;gap:8px;margin-top:6px">
        ${rows.map(([key, lbl]) => `
          <label class="chk" style="align-items:flex-start;gap:8px">
            <input type="checkbox" class="ext-lk-chk" data-k="${key}" ${lk[key] !== false ? "checked" : ""} />
            <span><b>${esc(lbl)}</b><div class="hint" style="font-size:11px;margin-top:1px"><code>${esc(hostsOf(key))}</code></div></span>
          </label>
        `).join("")}
      </div>
      <div class="hint" id="ext-lk-msg" style="margin-top:6px"></div>
    `, fresh);
    card.querySelector("#ext-lk-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#ext-lk-msg");
      const lookups = {};
      card.querySelectorAll(".ext-lk-chk").forEach((c) => { lookups[c.dataset.k] = Boolean(c.checked); });
      try {
        await fetchJson("/api/external-lookups", { method: "POST", headers: authHeaders(), body: JSON.stringify({ lookups }) });
        await mountExternalLookupsCard(true);
        say("ext-lk-msg", t("v24SavedOk", "✓ Saved."));
      } catch (e) {
        if (msg) msg.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  function boot() {
    mountExternalLookupsCard();
    document.getElementById("tab-settings")?.addEventListener("click", mountExternalLookupsCard);
    window.addEventListener("lanmap:signed-in", mountExternalLookupsCard);
    window.addEventListener("lanmap:langchange", mountExternalLookupsCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
