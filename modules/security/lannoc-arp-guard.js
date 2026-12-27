/* Z9 Control Center — The card ARP Spoof Guard on Audit. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, serverText, toast, drawCard, moreRows, cardError, loadingCard } = window.LanMapCore;

  async function renderArpGuardCard() {
    const grid = document.getElementById("audit-grid") || document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🛡️ ${esc(t("v42ArpTitle", "ARP Spoof Guard"))}`;
    const card = loadingCard(grid, "v42-arp-card", titleHtml);
    try {
      const d = await fetchJson("/api/v42/arp-guard");
      const alerts = d.alerts || [];
      const none = !d.liveArpCount;  // nothing to compare is not "clean"
      const col = alerts.length ? "var(--red)" : none ? "var(--amber)" : "var(--green)";
      const about = (a) => a.type === "ARP_FLIP"
        ? serverText("v42ArpFlip", "{ip} answers from {new}, but it should be {old}.", { ip: a.ip, new: a.seenMac, old: a.expectedMac })
        : serverText("v42ArpMulti", "{mac} answers for {n} addresses: {ips}. Normal for a router or a server with virtual machines, otherwise suspicious.", { mac: a.mac, n: a.count, ips: (a.ips || []).join(", ") });
      drawCard(card, `
        <div class="settings-card-head" style="margin-bottom:6px">
          <div style="display:flex;align-items:center;gap:8px">
            <h3>🛡️ ${esc(t("v42ArpTitle", "ARP Spoof Guard"))}</h3>
            <span class="badge" style="color:${col};border-color:${col}">${alerts.length ? `${alerts.length} ${esc(t("v42AlertsWord", "Alerts"))}` : none ? "—" : esc(t("v42CleanWord", "Clean"))}</span>
          </div>
          <button type="button" class="btn xs" id="v42-arp-ok">✓ ${esc(t("v42ArpApprove", "Approve Baseline"))}</button>
        </div>
        <div class="hint" style="font-size:11px;margin-bottom:6px">${esc(t("v42ArpBaseLbl", "Baseline"))}: ${d.baselineCount} · ${esc(t("v42ArpLiveLbl", "Live ARP"))}: ${d.liveArpCount}</div>
        ${alerts.length ? alerts.slice(0, 6).map((a) => `<div style="font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border);color:var(--amber)">⚠️ ${esc(about(a))}</div>`).join("") + moreRows(alerts.length, 6) : none ? `<div class="hint">⚠️ ${esc(t("v42ArpNone", "The address table of the Z9 server is empty, so nothing was checked."))}</div>` : `<div class="hint">✅ ${esc(t("v42ArpClean", "No MAC flips or suspicious ARP spoofing detected."))}</div>`}
      `);
      card.querySelector("#v42-arp-ok")?.addEventListener("click", async () => {
        try { await fetchJson("/api/v42/arp-guard/approve", { method: "POST", headers: authHeaders(), body: "{}" }); } catch (e) { toast(e.message, "err"); return; }
        renderArpGuardCard();
      });
    } catch (e) { cardError(card, titleHtml, e, renderArpGuardCard); }
  }

  function boot() {
    renderArpGuardCard();
    document.getElementById("tab-audit")?.addEventListener("click", renderArpGuardCard);
    window.addEventListener("lanmap:signed-in", renderArpGuardCard);
    window.addEventListener("lanmap:langchange", renderArpGuardCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
