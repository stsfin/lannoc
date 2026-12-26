/* Z9 Control Center — The card VLAN Segmentation & Exposed Ports Audit on the Audit page. */
(() => {
  "use strict";

  const { t, esc, trMsg, fetchJson, addStatsCard } = window.LanMapCore;

  let _vlanData = null;
  let _vlanPage = 1;
  let _vlanShowAll = false;
  const VLAN_PAGE_SIZE = 10;

  function mount() {
    addStatsCard("v25-vlan-card", `
      <div class="v24-head">
        <h3>🔒 ${esc(t("v25VlanTitle", "VLAN Segmentation & Exposed Ports Audit"))}</h3>
        <button type="button" class="btn xs" id="v25-refresh-vlan">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <div id="v25-vlan-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `, "audit-grid");
    document.getElementById("v25-refresh-vlan")?.addEventListener("click", loadVlanAuditCard);
    loadVlanAuditCard();
  }

  function localizeExposureService(e) {
    if (e.source === "nat-forward") return `WAN NAT → :${e.port}`;
    const byPort = {
      23: t("v25SvcTelnet", "Telnet (cleartext)"),
      445: t("v25SvcSmb", "SMB file sharing"),
      3389: t("v25SvcRdp", "RDP remote desktop"),
      2375: t("v25SvcDocker", "Unencrypted Docker API"),
      5900: t("v25SvcVnc", "VNC remote desktop"),
      21: t("v25SvcFtp", "FTP (cleartext)"),
      22: t("v25SvcSsh", "SSH remote shell"),
      80: t("v25SvcHttp", "HTTP (unencrypted)"),
      8080: t("v25SvcHttpProxy", "HTTP Proxy / Admin"),
    };
    return byPort[Number(e.port)] || e.service;
  }

  function renderVlanAuditBody() {
    const body = document.getElementById("v25-vlan-body");
    if (!body || !_vlanData) return;
    const j = _vlanData;
    const vlanChips = (j.vlans || []).map((v) => {
      const vName = v.name === "Untagged" ? t("v25VlanUntagged", "Untagged") : v.name;
      return `<span class="v24-pill ok">${esc(vName)}: ${v.online}/${v.count}</span>`;
    }).join(" ");
    const allExposures = j.exposures || [];
    const totalPages = Math.max(1, Math.ceil(allExposures.length / VLAN_PAGE_SIZE));
    if (_vlanPage > totalPages) _vlanPage = totalPages;
    if (_vlanPage < 1) _vlanPage = 1;
    const slice = _vlanShowAll
      ? allExposures
      : allExposures.slice((_vlanPage - 1) * VLAN_PAGE_SIZE, _vlanPage * VLAN_PAGE_SIZE);
    const expRows = slice.map((e) => {
      const cls = e.risk === "high" ? "err" : (e.risk === "medium" ? "warn" : "ok");
      const riskLbl = e.risk === "high" ? t("v25RiskHigh", "High") : (e.risk === "medium" ? t("v25RiskMed", "Medium") : t("v25RiskLow", "Low"));
      return `<tr><td><b>${esc(e.device)}</b> <small>${esc(e.ip)}</small></td><td>:${e.port}</td><td>${esc(localizeExposureService(e))}</td><td><span class="v24-pill ${cls}">${esc(riskLbl)}</span></td></tr>`;
    }).join("");
    const pagerHtml = allExposures.length > VLAN_PAGE_SIZE
      ? `<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:8px;padding-top:6px;border-top:1px solid var(--border);font-size:11.5px">
          <div style="display:flex;align-items:center;gap:6px">
            ${_vlanShowAll ? "" : `<button type="button" class="btn xs" id="v25-vlan-prev" ${_vlanPage <= 1 ? "disabled" : ""}>◀</button>
            <span class="hint">${esc(t("v27SvcPage", "Page"))} ${_vlanPage} / ${totalPages} (${allExposures.length})</span>
            <button type="button" class="btn xs" id="v25-vlan-next" ${_vlanPage >= totalPages ? "disabled" : ""}>▶</button>`}
          </div>
          <button type="button" class="btn xs" id="v25-vlan-all">${esc(_vlanShowAll ? t("v27SvcPaginate", "10 / page") : `${t("v27SvcShowAll", "Show All")} (${allExposures.length})`)}</button>
        </div>`
      : "";
    body.innerHTML = `
      <div class="v24-row" style="margin-bottom:8px">${vlanChips || esc(t("v25NoVlans", "No VLANs detected"))}</div>
      ${expRows
        ? `<table class="v24-table"><thead><tr><th>${esc(t("v24ColHost", "Host"))}</th><th>${esc(t("v24LblPort", "Port"))}</th><th>${esc(t("v25ColService", "Service"))}</th><th>${esc(t("v25ColRisk", "Risk"))}</th></tr></thead><tbody>${expRows}</tbody></table>${pagerHtml}`
        : `<div class="hint">${esc(t("v25NoExposures", "No high/medium-risk exposed ports or NAT forwards detected."))}</div>`
      }
    `;
    body.querySelector("#v25-vlan-prev")?.addEventListener("click", () => { _vlanPage = Math.max(1, _vlanPage - 1); renderVlanAuditBody(); });
    body.querySelector("#v25-vlan-next")?.addEventListener("click", () => { _vlanPage = Math.min(totalPages, _vlanPage + 1); renderVlanAuditBody(); });
    body.querySelector("#v25-vlan-all")?.addEventListener("click", () => { _vlanShowAll = !_vlanShowAll; renderVlanAuditBody(); });
  }

  async function loadVlanAuditCard() {
    const body = document.getElementById("v25-vlan-body");
    if (!body) return;
    try {
      _vlanData = await fetchJson("/api/v25/vlan-audit");
      renderVlanAuditBody();
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  function boot() {
    mount();
    window.addEventListener("lanmap:signed-in", loadVlanAuditCard);
    window.addEventListener("lanmap:langchange", () => {
      document.getElementById("v25-vlan-card")?.remove();
      mount();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
