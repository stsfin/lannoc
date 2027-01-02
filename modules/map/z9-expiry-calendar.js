/* Z9 Control Center — The card Expiry & Warranty Calendar on the Audit page. */
(() => {
  "use strict";

  const { t, esc, trMsg, addStatsCard, fetchJson } = window.Z9Core;

  function mount() {
    addStatsCard("v24-expiry-card", `
      <div class="v24-head">
        <h3>📅 ${esc(t("expiryTitle", "Expiry & Warranty Calendar (SSL / Domains / Warranty)"))}</h3>
        <button type="button" class="btn xs" id="v24-refresh-expiry">🔄 ${esc(t("commonRefreshBtn", "Refresh"))}</button>
      </div>
      <div id="v24-expiry-body" class="hint">${esc(t("commonLoading", "Loading…"))}</div>
    `, "audit-grid");
    document.getElementById("v24-refresh-expiry")?.addEventListener("click", loadExpiryPanel);
    loadExpiryPanel();
  }

  async function loadExpiryPanel() {
    const body = document.getElementById("v24-expiry-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v24/expiry-calendar");
      const evs = j.events || [];
      if (!evs.length) {
        body.textContent = t("expiryNoExpiries", "Nothing with an expiry date yet. Certificates and domains come from the domain and certificate tracker and from scans, warranties from RMM.");
        return;
      }
      const kinds = { ssl: t("expSsl", "Certificate"), domain: t("expDomain", "Domain"), warranty: t("commonWarranty", "Warranty"), license: t("itamLicense", "License"), password: t("pwFieldRotateAt", "Rotation due") };
      const days = new Intl.NumberFormat(window.Z9I18n?.getLang?.() || "en", { style: "unit", unit: "day", unitDisplay: "narrow" });
      const rows = evs.map((e) => {
        const cls = e.urgency === "expired" || e.urgency === "critical" ? "err" : (e.urgency === "warning" ? "warn" : "ok");
        return `<tr><td>${esc(kinds[e.kind] || e.kind)}: ${esc(e.target || t("pwMine", "My passwords"))}</td><td>${esc(e.expiresOn)}</td><td><span class="v24-pill ${cls}">${esc(days.format(e.daysRemaining))}</span></td><td>${esc(e.detail)}</td></tr>`;
      }).join("");
      body.innerHTML = `<table class="v24-table"><thead><tr><th>${esc(t("expiryColItem", "Item"))}</th><th>${esc(t("ispUptimeColDate", "Date"))}</th><th>${esc(t("expiryColRemaining", "Remaining"))}</th><th>${esc(t("expiryColDetails", "Details"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  function boot() {
    mount();
    window.addEventListener("z9:signed-in", loadExpiryPanel);
    window.addEventListener("z9:langchange", () => {
      document.getElementById("v24-expiry-card")?.remove();
      mount();
    });
  }

  boot();
})();
