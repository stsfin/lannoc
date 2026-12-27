/* Z9 Control Center — The card with the public address, its provider and three blocklists on Stats. */
(() => {
  "use strict";

  const { t, esc, loadCard, drawCard } = window.LanMapCore;

  async function renderNetIntelCard(fresh) {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v44-net-intel-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v44-net-intel-card";
      card.className = "stats-chart-card";
      card.dataset.statsId = "v44-net-intel";
      grid.appendChild(card);
    }
    const d = await loadCard(card, "/api/v44/net-intel" + (fresh === true ? "?fresh=1" : ""), {});
    if (!d) return;
    const off = (name) => t("cliErrOff", "{name} is switched off in Settings.").replace("{name}", name);
    const blBadges = (d.dnsbl || []).map((b) =>
      b.checked === false
        ? `<span class="badge" title="${esc(t("dnsblUnchecked", "No answer from: {zones}").replace("{zones}", b.zone))}">? ${esc(b.name)}</span>`
        : `<span class="badge" style="color:${b.listed ? "var(--red)" : "var(--green)"};border-color:${b.listed ? "var(--red)" : "var(--green)"}">${b.listed ? "⚠" : "✓"} ${esc(b.name)}</span>`
    ).join(" ") || `<span class="hint">${d.dnsblOff ? esc(off("DNSBL")) : "—"}</span>`;
    drawCard(card, `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🌍 ${esc(t("v44NetIntelTitle", "Public IP, ASN & DNSBL Monitor"))}</h3>
        <button type="button" class="btn xs" id="v44-ni-ref">↻</button>
      </div>
      ${d.disabled ? `<p class="hint">${esc(off(t("extLkPublicIp", "Public IP, ASN & Geolocation")))}</p>` : ""}
      <div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;font-size:11.5px;margin-bottom:8px">
        <div><span class="hint">IPv4:</span> <code>${esc(d.ipv4 || "—")}</code></div>
        <div><span class="hint">IPv6:</span> <code>${esc(d.ipv6 || "—")}</code></div>
        <div><span class="hint">ASN / ISP:</span> <b>${esc([d.asn, d.org, d.country].filter(Boolean).join(" · ") || "—")}</b></div>
        <div><span class="hint">rDNS:</span> <code>${esc(d.rdns || "—")}</code></div>
      </div>
      <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center">
        <span class="hint" style="font-size:11px">DNSBL:</span> ${blBadges}
      </div>
    `);
    card.querySelector("#v44-ni-ref")?.addEventListener("click", () => renderNetIntelCard(true));
  }

  function boot() {
    renderNetIntelCard();
    document.getElementById("tab-stats")?.addEventListener("click", () => renderNetIntelCard());
    window.addEventListener("lanmap:signed-in", () => renderNetIntelCard());
    window.addEventListener("lanmap:langchange", () => renderNetIntelCard());
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 700));
  else setTimeout(boot, 700);
})();
