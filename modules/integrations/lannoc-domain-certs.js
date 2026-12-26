/* Z9 Control Center — Watched domains and certificates on Stats: when each one expires. */
(() => {
  "use strict";

  const { t, trMsg, esc, serverText, errorText, setHtml, askServer, daysShort, emptyHint } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  let cachedDomainsCerts = [];
  let problem = "";

  async function fetchDomainsCerts(forceCheck) {
    try {
      const res = forceCheck ? await askServer("/api/domains-certs/check", {}) : await window.LanMapCore.fetchOk("/api/domains-certs");
      cachedDomainsCerts = Array.isArray(res.items) ? res.items : [];
      problem = "";
    } catch (err) {
      problem = err.message;
      if (forceCheck) window.LanMapApp?.flashBanner?.(`⚠ ${err.message}`, 5000);
    }
    renderDomainsCertsCard();
  }

  function renderDomainsCertsCard() {
    const el = byId("stats-domains-certs-list");
    if (!el) return;
    if (!cachedDomainsCerts.length) {
      setHtml(el, emptyHint(problem, t("ui.noDomainsCerts", "No domains or SSL certificates tracked yet. Add one above.")));
      return;
    }
    const drawn = setHtml(el, cachedDomainsCerts.map((item, idx) => {
      const days = item.daysLeft;
      const warn = Number(item.warnDays) || 14;
      const badgeCol = typeof days === "number"
        ? (days <= 7 ? "var(--red)" : (days <= warn ? "var(--amber)" : "var(--green)"))
        : "var(--muted)";
      const daysTxt = typeof days === "number" ? daysShort(days) : (item.error ? t("ui.errorLabel", "Error") : "—");
      const metaTxt = item.type === "ssl"
        ? `:${item.port || 443}${item.issuer ? ` · ${item.issuer}` : ""}`
        : (item.registrar || "RDAP");
      const notes = [
        item.error ? errorText(item) : "",
        item.type === "ssl" && item.verified === false && item.verifyError ? serverText("certNotTrusted", "Browsers do not trust this certificate: {why}", { why: item.verifyError }) : "",
      ].filter(Boolean).map((x) => `<div class="hint" style="color:var(--amber);white-space:normal;font-size:11px">⚠ ${esc(x)}</div>`).join("");
      return `<div class="event-row" style="justify-content:space-between;gap:8px">
        <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <span class="badge">${esc(String(item.type || "domain").toUpperCase())}</span>
          <b>${esc(item.target)}</b>
          <span class="hint">${esc(metaTxt)}</span>${notes}
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0">
          <span class="badge" style="color:${badgeCol};border-color:${badgeCol}">${esc(daysTxt)}</span>
          <button type="button" class="btn xs danger btn-del-dc" data-idx="${idx}">✕</button>
        </div>
      </div>`;
    }).join(""));
    if (drawn) el.querySelectorAll(".btn-del-dc").forEach(btn => {
      btn.addEventListener("click", async () => {
        const idx = Number(btn.dataset.idx);
        const { type, target, port } = cachedDomainsCerts[idx] || {};
        if (!target || !(await window.LanMapCore.askDelete(target))) return;
        try {
          cachedDomainsCerts = (await askServer("/api/domains-certs", { remove: { type, target, port } })).items || [];
          renderDomainsCertsCard();
        } catch (err) {
          window.LanMapApp?.flashBanner?.(`⚠ ${err.message}`, 4000);
        }
      });
    });
  }

  byId("btn-add-domain-cert")?.addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    const type = byId("dc-add-type")?.value || "domain";
    const rawTarget = String(byId("dc-add-target")?.value || "").trim();
    const target = rawTarget;
    const listEl = byId("stats-domains-certs-list");
    if (!target) {
      byId("dc-add-target")?.focus?.({ preventScroll: true });
      if (listEl && !cachedDomainsCerts.length) listEl.innerHTML = `<div class="hint" style="color:var(--amber)">⚠️ example.com</div>`;
      return;
    }
    const port = Number(byId("dc-add-port")?.value || 443);
    const warnDays = Number(byId("dc-add-warn")?.value || 14);
    const origTxt = btn.textContent;
    btn.disabled = true;
    btn.textContent = "⏳…";
    try {
      const res = await askServer("/api/domains-certs", { add: { type, target, port, warnDays } });
      cachedDomainsCerts = res.items || [];
      if (byId("dc-add-target")) byId("dc-add-target").value = "";
      renderDomainsCertsCard();
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`⚠ ${trMsg(err.message)}`, 5000); // the list stays on the page
    } finally {
      btn.disabled = false;
      btn.textContent = origTxt;
    }
  });

  byId("btn-refresh-domains-certs")?.addEventListener("click", () => fetchDomainsCerts(true));
  window.LanMapStatsView.onDraw(renderDomainsCertsCard);
  window.addEventListener("lanmap:history", () => fetchDomainsCerts(false));
})();
