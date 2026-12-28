/* Z9 Control Center — The box in a map device's side panel with what its RMM agent reports. */
(() => {
  "use strict";

  const { t, esc, ico } = window.Z9Core;
  const { S, afterLoad, openUpdateCount } = window.Z9RmmStore;

  function injectInspectorRmmQuickActions() {
    const body = document.getElementById("insp-body") || document.getElementById("inspector");
    if (!body) return;
    const lblEl = body.querySelector("#f-label");
    if (!lblEl) {
      body.querySelector("#v56-insp-rmm-box")?.remove();
      return;
    }
    const lblVal = String(lblEl.value || "").trim().toLowerCase();
    // the selected device's own addresses (scraping the panel text also matched traceroute hops and merged devices)
    const selNode = window.Z9App?.getSelectedNode?.();
    const selNodeId = selNode?.id ? String(selNode.id) : "";
    const ipMatches = new Set((selNode?.ips || []).map((ip) => String(ip).toLowerCase()));
    const ag = (selNodeId && S.agents.find((a) => !a.revoked && String(a.linked_topology_node_id || "") === selNodeId))
      || S.agents.find((a) => !a.revoked && (
        (a.ip && ipMatches.has(String(a.ip).toLowerCase())) ||
        (a.source_ip && ipMatches.has(String(a.source_ip).toLowerCase())) ||
        (lblVal && String(a.hostname || "").toLowerCase() === lblVal)
      ));
    let box = body.querySelector("#v56-insp-rmm-box");
    if (!ag) {
      if (box) box.remove();
      return;
    }
    if (!box) {
      box = document.createElement("div");
      box.id = "v56-insp-rmm-box";
      box.style.cssText = "margin-bottom:10px;padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);display:flex;flex-direction:column;gap:6px;font-size:12px";
      body.insertBefore(box, body.firstChild);
    }
    const tel = ag.telemetry || {};
    const fmtUp = (sec) => {
      const s = Number(sec || 0);
      if (!s) return "—";
      const d = Math.floor(s / 86400);
      const h = Math.floor((s % 86400) / 3600);
      const m = Math.floor((s % 3600) / 60);
      const uD = t("rmmInspDayShort", "d");
      const uH = t("rmmInspHourShort", "h");
      const uM = t("rmmInspMinShort", "m");
      return d > 0 ? `${d}${uD} ${h}${uH}` : (h > 0 ? `${h}${uH} ${m}${uM}` : `${m}${uM}`);
    };
    const disks = (tel.disks || []).slice(0, 3);
    const loadTxt = tel.load_1m != null ? ` · ${t("mapHoverLoadLbl", "Load")} ${tel.load_1m}` : "";
    const ramDetail = tel.mem_total_mb ? ` (${Number(tel.mem_used_mb) || 0}/${Number(tel.mem_total_mb) || 0} MB)` : "";
    box.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:6px">
        <strong style="display:inline-flex;align-items:center;gap:5px">${ico("shield", 13)} ${esc(t("rmmInspTitle", "Z9 Control Center RMM Agent"))}</strong>
        <span class="v24-pill ${ag.online ? "ok" : "warn"}" style="font-size:10px">${esc(ag.online ? t("commonOnlineLbl", "Online") : t("commonOfflineLbl", "Offline"))}</span>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:4px 8px;font-size:11.5px">
        <div><span class="hint" style="margin:0">CPU:</span> <strong>${tel.cpu_pct != null ? `${Number(tel.cpu_pct)}%` : "—"}</strong>${esc(loadTxt)}</div>
        <div><span class="hint" style="margin:0">${esc(t("isolateRamLbl", "RAM"))}:</span> <strong>${tel.mem_pct != null ? `${Number(tel.mem_pct)}%` : "—"}</strong><span class="hint" style="margin:0;font-size:10px">${esc(ramDetail)}</span></div>
        <div><span class="hint" style="margin:0">${esc(t("ansibleUptimeLbl", "Uptime"))}:</span> <strong>${esc(fmtUp(tel.uptime_sec))}</strong></div>
        <div><span class="hint" style="margin:0">${esc(t("v56RmmPatches", "Pending Updates"))}:</span> <strong>${openUpdateCount(ag)}</strong>${Number(tel.security_updates || 0) > 0 && openUpdateCount(ag) > 0 ? ` <span class="v24-pill err" style="font-size:9.5px">${Number(tel.security_updates)} ${esc(t("rmmInspSecShort", "sec"))}</span>` : ""}</div>
      </div>
      ${disks.length ? `<div style="display:flex;flex-wrap:wrap;gap:4px;font-size:10.5px">${disks.map((dk) => `<span class="badge" style="font-family:monospace">${esc(dk.mount)} ${Number.isFinite(Number(dk.used_pct ?? NaN)) ? `${Number(dk.used_pct)}%` : ""}</span>`).join("")}</div>` : ""}
      <button type="button" class="btn xs primary" id="v56-insp-open-rmm">${ico("external", 12)} ${esc(t("rmmInspShowInRmm", "Show in RMM"))}</button>
    `;
    box.querySelector("#v56-insp-open-rmm")?.addEventListener("click", () => window.Z9RmmConsole.showAgent(ag.agent_id));
  }

  afterLoad.push(injectInspectorRmmQuickActions);

  function boot() {
    window.addEventListener("z9:langchange", injectInspectorRmmQuickActions);
    const inspEl = document.getElementById("insp-body") || document.getElementById("inspector");
    if (!inspEl) return;
    let itmr = 0;
    new MutationObserver((muts) => {
      if (muts.every((m) => Array.from(m.addedNodes).concat(Array.from(m.removedNodes)).every((n) => n?.id === "v56-insp-rmm-box"))) return;
      clearTimeout(itmr);
      itmr = setTimeout(injectInspectorRmmQuickActions, 100);
    }).observe(inspEl, { childList: true, subtree: false });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
