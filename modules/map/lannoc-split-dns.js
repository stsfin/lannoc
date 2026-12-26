/* Z9 Control Center — The card that compares your own DNS server with public ones. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson } = window.LanMapCore;

  function mountDnsStudioCard(again) {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v40-dns-studio-card");
    if (card && !again) return;
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-dns-studio-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🔎 ${esc(t("v40DnsTitle", "Split-DNS & Resolver Diagnostics"))}</h3>
      </div>
      <div class="v24-row">
        <input id="v40-dns-dom" type="text" placeholder="example.com" style="flex:1;min-width:160px" />
        <button type="button" class="btn xs primary" id="v40-dns-go">🔎 ${esc(t("v40DnsCheckBtn", "Compare"))}</button>
      </div>
      <div id="v40-dns-out" class="hint" style="margin-top:6px">${esc(t("v40DnsHint", "Compare Local DNS vs. 1.1.1.1 & 8.8.8.8 side-by-side to spot split-DNS or ad-blocker sinkholes."))}</div>
    `;
    const run = async () => {
      const dom = card.querySelector("#v40-dns-dom")?.value?.trim();
      const out = card.querySelector("#v40-dns-out");
      if (!dom || !out) return;
      out.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetchJson("/api/v40/dns-studio", { method: "POST", headers: authHeaders(), body: JSON.stringify({ domain: dom }) });
        const tags = [];
        const none = (resolver) => ((r.answered || []).includes(resolver) ? "NXDOMAIN" : t("v88ProbeNoAnswer", "no answer"));
        if (r.sinkholed) tags.push(`<span class="badge warn">🛡️ ${esc(t("v40DnsSinkholed", "Blocked by the local DNS"))}</span>`);
        if (r.splitDns) tags.push(`<span class="badge ok">🔀 ${esc(t("v40DnsSplit", "Split DNS"))}</span>`);
        out.innerHTML = `
          <div style="margin-bottom:4px">${tags.join(" ")}</div>
          <div style="font-size:11.5px;display:flex;flex-direction:column;gap:3px">
            <div><b>${esc(t("dnsOwnServer", "Own DNS"))}:</b> <code>${esc((r.local || []).join(", ") || "NXDOMAIN")}</code></div>
            <div><b>1.1.1.1:</b> <code>${esc((r.cloudflare || []).join(", ") || none("1.1.1.1"))}</code></div>
            <div><b>8.8.8.8:</b> <code>${esc((r.google || []).join(", ") || none("8.8.8.8"))}</code></div>
          </div>
        `;
      } catch (e) {
        out.textContent = "❌ " + e.message;
      }
    };
    card.querySelector("#v40-dns-go")?.addEventListener("click", run);
    card.querySelector("#v40-dns-dom")?.addEventListener("keydown", (e) => { if (e.key === "Enter") run(); });
  }

  function boot() {
    mountDnsStudioCard();
    document.getElementById("tab-stats")?.addEventListener("click", () => mountDnsStudioCard());
    window.addEventListener("lanmap:langchange", () => mountDnsStudioCard(true));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
