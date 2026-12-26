/* Z9 Control Center — The subnet planner on the IPAM tab. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson } = window.LanMapCore;

  function mountCidrPlannerCard(again) {
    const view = document.getElementById("ipam-view");
    if (!view) return;
    let card = document.getElementById("v40-cidr-planner-card");
    if (card && !again) return;
    if (!card) {
      card = document.createElement("div");
      card.id = "v40-cidr-planner-card";
      card.className = "settings-card";
      card.style.cssText = "max-width:1240px;margin:14px auto 0;box-sizing:border-box";
      view.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>📐 ${esc(t("v40CidrTitle", "Visual CIDR / VLAN Subnet Planner"))}</h2>
      </div>
      <div class="v24-row">
        <input id="v40-cidr-net" type="text" placeholder="10.10.0.0/22" value="10.10.0.0/22" style="width:160px" />
        <select id="v40-cidr-pfx" style="width:110px">
          <option value="24" selected>/24 (254)</option>
          <option value="25">/25 (126)</option>
          <option value="26">/26 (62)</option>
          <option value="27">/27 (30)</option>
          <option value="28">/28 (14)</option>
        </select>
        <button type="button" class="btn xs primary" id="v40-cidr-go">📐 ${esc(t("v40CidrSplitBtn", "Split Subnets"))}</button>
      </div>
      <div id="v40-cidr-out" class="hint" style="margin-top:8px"></div>
    `;
    card.querySelector("#v40-cidr-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v40-cidr-out");
      if (!out) return;
      out.textContent = t("v24Loading", "Loading…");
      try {
        const r = await fetchJson("/api/v40/cidr/plan", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            supernet: card.querySelector("#v40-cidr-net")?.value?.trim() || "10.10.0.0/22",
            newPrefix: Number(card.querySelector("#v40-cidr-pfx")?.value || 24),
          }),
        });
        const rows = (r.subnets || []).map((s) =>
          `<tr><td>VLAN ${s.vlanSuggest}</td><td><code>${esc(s.cidr)}</code></td><td><code>${esc(s.gateway)}</code></td><td><code>${esc(s.dhcpRange)}</code></td><td>${s.usable}</td></tr>`
        ).join("");
        out.innerHTML = `<table class="v24-table"><thead><tr><th>VLAN</th><th>CIDR</th><th>${esc(t("gatewayWord", "Gateway"))}</th><th>${esc(t("dhcpPoolLabel", "DHCP Pool"))}</th><th>${esc(t("hostsWord", "hosts"))}</th></tr></thead><tbody>${rows}</tbody></table>${r.total > r.subnets.length ? `<div class="hint">${esc(t("shownOf", "{n} of {total} shown", { n: r.subnets.length, total: r.total }))}</div>` : ""}`;
      } catch (e) {
        out.textContent = "❌ " + e.message;
      }
    });
  }

  function boot() {
    document.getElementById("tab-ipam")?.addEventListener("click", () => mountCidrPlannerCard());
    window.addEventListener("lanmap:langchange", () => mountCidrPlannerCard(true));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
