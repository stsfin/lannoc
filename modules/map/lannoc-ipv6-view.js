/* Z9 Control Center — The card with the IPv6 prefix and what it is divided into, on Stats. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, serverText, statsCard, loadCard, drawCard, askDelete, cardFail } = window.LanMapCore;

  async function mountIpv6Card(fresh) {
    const card = statsCard("stats-grid", "v46-ipv6-card");
    if (!card) return;
    let d = { ispPrefix: "", prefixRotated: false, allocations: [], hosts: [] };
    d = await loadCard(card, "/api/v46/ipv6", d);
    if (!d) return;
    const allocs = (d.allocations || []).map((a) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 7px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span><b>${esc(a.vlan)}</b> · <code>${esc(a.subnet)}</code> <span class="badge">${esc(a.mode)}</span></span>
        <button type="button" class="btn xs danger v46-v6-del" data-id="${esc(a.id)}" data-name="${esc(a.subnet)}">✕</button>
      </div>`).join("");
    const hosts = (d.hosts || []).slice(0, 10).map((h) => `<span class="badge" title="${esc(h.ipv6)}">${esc(h.label)}: ${esc(h.mode)}</span>`).join(" ");
    drawCard(card, `
      <div class="settings-card-head">
        <h3>🌐 ${esc(t("v46Ipv6Title", "IPv6 Prefix & SLAAC Visualizer"))}</h3>
        <span class="badge">${d.hostCount || 0} IPv6</span>
      </div>
      ${d.prefixRotated ? `<div style="margin-bottom:6px;padding:6px 8px;border:1px solid #f59e0b;border-radius:6px;background:rgba(245,158,11,.12);color:var(--amber);font-size:11px;display:flex;align-items:center;gap:6px"><span style="flex:1">⚠️ ${esc(serverText("v46PrefixChanged", "The ISP prefix changed: {a} → {b}", { a: d.prevPrefix, b: d.ispPrefix }))}</span><button type="button" class="btn xs" id="v46-v6-dismiss" title="${esc(t("btn-close-help-guide", "Close"))}">✕</button></div>` : ""}
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-v6-isp" type="text" value="${esc(d.ispPrefix || "")}" placeholder="2001:db8:abcd::/56" style="flex:1.4;min-width:170px" />
        <input id="v46-v6-vlan" type="text" placeholder="VLAN" style="width:75px" />
        <input id="v46-v6-sub" type="text" placeholder="::10::/64" style="width:110px" />
        <button type="button" class="btn xs primary" id="v46-v6-save">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:6px">${allocs || `<div class="hint">${esc(t("v46Ipv6Empty", "No /64 VLAN allocations recorded yet."))}</div>`}</div>
      <div style="display:flex;gap:4px;flex-wrap:wrap">${hosts}</div>
    `, fresh);
    card.querySelector("#v46-v6-dismiss")?.addEventListener("click", async () => {
      try {
        await fetchOk("/api/v46/ipv6", { method: "POST", headers: authHeaders(), body: JSON.stringify({ dismissPrefixChange: true }) });
        mountIpv6Card(true);
      } catch (e) { cardFail(card, e); }
    });
    card.querySelector("#v46-v6-save")?.addEventListener("click", async () => {
      try {
        const vlan = card.querySelector("#v46-v6-vlan")?.value?.trim();
        const sub = card.querySelector("#v46-v6-sub")?.value?.trim();
        if (vlan && !sub) {
          card.querySelector("#v46-v6-sub")?.focus?.();
          cardFail(card, new Error(t("v46Ipv6NeedSub", "Enter a /64 subnet for the VLAN.")));
          return;
        }
        await fetchOk("/api/v46/ipv6", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            ispPrefix: card.querySelector("#v46-v6-isp")?.value?.trim(),
            addAllocation: sub ? { vlan: vlan || "LAN", subnet: sub, mode: "SLAAC + RDNSS" } : null,
          }),
        });
        mountIpv6Card(true);
      } catch (e) { cardFail(card, e); }
    });
    card.querySelectorAll(".v46-v6-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v46/ipv6", { method: "POST", headers: authHeaders(), body: JSON.stringify({ deleteAllocationId: b.dataset.id }) }); mountIpv6Card(); } catch (e) { cardFail(card, e); }
    }));
  }

  function boot() {
    mountIpv6Card();
    document.getElementById("tab-stats")?.addEventListener("click", mountIpv6Card);
    window.addEventListener("lanmap:signed-in", mountIpv6Card);
    window.addEventListener("lanmap:langchange", mountIpv6Card);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 650));
  else setTimeout(boot, 650);
})();
