/* Z9 Control Center — Mobile page (/mobile): Fleet tab (RMM endpoints search, telemetry badges, and issue sorting). */
(() => {
  "use strict";

  const M = window.Z9Mobile;
  const { t, esc, $, setHtml, setTxt, ago, S, tel, worstDisk, agentIssues } = M;

  function renderFleet() {
    const q = ($("m-rmm-search")?.value || "").trim().toLowerCase();
    const list = S.agents.filter((a) => !q || [a.agent_id, a.hostname, a.ip, a.os, a.os_version, a.customer_name, a.customer_id, a.site].join(" ").toLowerCase().includes(q))
      .sort((a, b) => (agentIssues(b).length - agentIssues(a).length) || String(a.hostname || "").localeCompare(String(b.hostname || "")));
    setTxt("m-rmm-cnt", list.length);
    const bad = S.agents.filter((a) => agentIssues(a).length).length;
    const nc = $("nc-fl");
    if (nc) { nc.textContent = bad; nc.style.display = bad ? "inline" : "none"; }
    if (S.agentsDenied) { setHtml("m-rmm-list", `<div class="muted">${esc(S.agentsDenied)}</div>`); return; }
    setHtml("m-rmm-list", list.length ? list.map((a) => {
      const tl = tel(a);
      const iss = agentIssues(a);
      return `
        <div class="row" style="flex-direction:column;align-items:stretch;gap:2px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
            <b style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><span class="dot ${a.online ? "up" : "down"}"></span>${esc(a.hostname || a.agent_id)}</b>
            <span class="muted">${esc(a.online ? (a.ip || "") : t("mobFleetSeen", "seen") + " " + ago(a.last_seen_ts))}</span>
          </div>
          <div class="muted">${esc([a.os_version || a.os, a.customer_name, a.site].filter(Boolean).join(" · "))}</div>
          <div class="badges">
            ${tl.cpu_pct != null ? `<span class="badge">CPU ${Math.round(tl.cpu_pct)}%</span>` : ""}
            ${tl.mem_pct != null ? `<span class="badge">RAM ${Math.round(tl.mem_pct)}%</span>` : ""}
            ${(tl.disks || []).length ? `<span class="badge ${worstDisk(a) >= 90 ? "warn" : ""}">${esc(t("mobDiskFull", "disk"))} ${Math.round(worstDisk(a))}%</span>` : ""}
            ${tl.antivirus_active === true ? `<span class="badge ok">AV</span>` : ""}
            ${tl.bitlocker_active === true ? `<span class="badge ok">${esc(t("scoreMobEnc", "Encrypted"))}</span>` : (tl.bitlocker_active === false ? `<span class="badge warn">${esc(t("mobFleetNotEnc", "Not encrypted"))}</span>` : "")}
            ${iss.filter((x) => x[1] !== t("mobAgOffline", "offline") && !x[1].startsWith(t("mobDiskFull", "disk"))).map((x) => `<span class="badge ${x[0]}">${esc(x[1])}</span>`).join("")}
          </div>
        </div>`;
    }).join("") : `<div class="muted">${esc(S.agents.length ? t("mobFleetNoMatch", "Nothing matches the search.") : t("mobFleetNoAgents", "No RMM agents enrolled yet."))}</div>`);
  }

  $("m-rmm-search")?.addEventListener("input", renderFleet);
  M.renderFleet = renderFleet;
})();
