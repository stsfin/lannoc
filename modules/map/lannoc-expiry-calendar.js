/* Z9 Control Center — The card Expiry & Warranty Calendar on the Audit page. */
(() => {
  "use strict";

  const { t, esc, trMsg, addStatsCard, fetchJson } = window.LanMapCore;

  function mount() {
    addStatsCard("v24-expiry-card", `
      <div class="v24-head">
        <h3>📅 ${esc(t("v24ExpiryTitle", "Expiry & Warranty Calendar (SSL / Domains / Warranty)"))}</h3>
        <button type="button" class="btn xs" id="v24-refresh-expiry">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <div id="v24-expiry-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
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
        body.textContent = t("v24NoExpiries", "Nothing with an expiry date yet. Certificates and domains come from the domain and certificate tracker and from scans, warranties from RMM.");
        return;
      }
      const kinds = { ssl: t("expSsl", "Certificate"), domain: t("expDomain", "Domain"), warranty: t("v77Warranty", "Warranty") };
      const days = new Intl.NumberFormat(window.LanMapI18n?.getLang?.() || "en", { style: "unit", unit: "day", unitDisplay: "narrow" });
      const rows = evs.map((e) => {
        const cls = e.urgency === "expired" || e.urgency === "critical" ? "err" : (e.urgency === "warning" ? "warn" : "ok");
        return `<tr><td>${esc(kinds[e.kind] || e.kind)}: ${esc(e.target)}</td><td>${esc(e.expiresOn)}</td><td><span class="v24-pill ${cls}">${esc(days.format(e.daysRemaining))}</span></td><td>${esc(e.detail)}</td></tr>`;
      }).join("");
      body.innerHTML = `<table class="v24-table"><thead><tr><th>${esc(t("v24ColItem", "Item"))}</th><th>${esc(t("v24ColDate", "Date"))}</th><th>${esc(t("v24ColRemaining", "Remaining"))}</th><th>${esc(t("v24ColDetails", "Details"))}</th></tr></thead><tbody>${rows}</tbody></table>`;
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  function boot() {
    mount();
    window.addEventListener("lanmap:signed-in", loadExpiryPanel);
    window.addEventListener("lanmap:langchange", () => {
      document.getElementById("v24-expiry-card")?.remove();
      mount();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 150));
  else setTimeout(boot, 150);
})();
