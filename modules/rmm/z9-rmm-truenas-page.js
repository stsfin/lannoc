/* Z9 Control Center — The RMM page for a TrueNAS SCALE host: load, pools, apps, disks, alerts, snapshots, replication, site and notes. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson } = window.Z9Core;
  const { S, custOptions, hasRmmPerm, probeCustomer, rmmHeaders, renderRmmTabView } = window.Z9RmmStore;

  const fmtBytes = (b) => {
    const n = Number(b || 0);
    if (!n) return "—";
    const u = ["B", "KB", "MB", "GB", "TB", "PB"];
    let i = 0, v = n;
    while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
    return `${v >= 100 ? v.toFixed(0) : v.toFixed(1)} ${u[i]}`;
  };

  const fmtUptime = (sec) => {
    const s = Number(sec || 0);
    if (!s) return "—";
    const d = Math.floor(s / 86400);
    const h = Math.floor((s % 86400) / 3600);
    const m = Math.floor((s % 3600) / 60);
    return d > 0 ? `${d}d ${h}h` : `${h}h ${m}m`;
  };

  function openAddModal(existing) {
    const isEdit = Boolean(existing && !existing.primary);
    window.Z9UI.openModal({
      title: isEdit ? t("tnEditHostTitle", "Edit TrueNAS Host") : t("tnAddHostTitle", "Add TrueNAS SCALE Host"),
      icon: "server",
      maxWidth: "520px",
      content: `
        <div style="display:flex;flex-direction:column;gap:8px;font-size:12px">
          <label style="display:flex;flex-direction:column;gap:2px">
            <span class="hint" style="margin:0">${esc(t("tnHostNameLbl", "Display name"))}</span>
            <input id="v65-tn-name" type="text" maxlength="80" value="${esc(existing?.name || "")}" placeholder="TrueNAS Office" />
          </label>
          <label style="display:flex;flex-direction:column;gap:2px">
            <span class="hint" style="margin:0">${esc(t("tnHostUrlLbl", "Host / URL (HTTPS recommended)"))}</span>
            <input id="v65-tn-host" type="text" value="${esc(existing?.url || existing?.host || "")}" placeholder="https://192.0.2.20" />
          </label>
          <label style="display:flex;flex-direction:column;gap:2px">
            <span class="hint" style="margin:0">${esc(t("tnApiKeyLbl", "API Key"))}</span>
            <input id="v65-tn-key" type="password" placeholder="${esc(isEdit ? t("commonSecTokSavedPh", "saved, leave empty to keep it") : "1-xxxxxxxxxxxxxxxx")}" />
          </label>
          <label style="display:flex;flex-direction:column;gap:2px">
            <span class="hint" style="margin:0">${esc(t("commonCustomer", "Customer"))}</span>
            <select id="v65-tn-cust">${custOptions(existing?.customerId || "")}</select>
          </label>
          <label style="display:flex;flex-direction:column;gap:2px">
            <span class="hint" style="margin:0">${esc(t("commonSite", "Site"))}</span>
            <input id="v65-tn-site" type="text" maxlength="80" value="${esc(existing?.siteName || "")}" placeholder="HQ" />
          </label>
          <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:4px">
            <button type="button" class="btn xs primary" id="v65-tn-modal-save">${ico("save", 12)} ${esc(t("probePageSave", "Save"))}</button>
          </div>
        </div>`,
      onOpen: (modal) => {
        modal.querySelector("#v65-tn-modal-save")?.addEventListener("click", async () => {
          try {
            await postJson("/api/v65/truenas-hosts/save", {
              id: isEdit ? existing.id : "",
              name: modal.querySelector("#v65-tn-name")?.value?.trim() || "",
              host: modal.querySelector("#v65-tn-host")?.value?.trim() || "",
              apiKey: modal.querySelector("#v65-tn-key")?.value?.trim() || (isEdit ? "__KEEP__" : ""),
              customerId: modal.querySelector("#v65-tn-cust")?.value || "",
              siteName: modal.querySelector("#v65-tn-site")?.value?.trim() || "",
            }, rmmHeaders());
            toast(t("tnHostSaved", "TrueNAS host saved."), "ok");
            window.Z9UI.closeModal?.();
            S.truenasDetail = null;
            renderRmmTabView(false);
          } catch (e) { toast(e.message, "err"); }
        });
      },
    });
  }

  function truenasPageHtml(h) {
    const d = (S.truenasDetail && S.truenasDetail.id === h.id) ? S.truenasDetail : null;
    const sys = d?.system || {};
    const pools = d?.pools || [];
    const apps = d?.apps || [];
    const disks = d?.disks || [];
    const alerts = d?.alerts || [];
    const snaps = d?.snapshots || { total: 0, latest: "", byDataset: [] };
    const reps = d?.replications || [];
    const ts = (v) => (v ? esc(window.Z9I18n?.formatTs?.(v) || String(v)) : "—");
    const row = (lbl, val) => `<div style="display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid var(--border)"><span class="hint" style="margin:0">${esc(lbl)}</span><span style="text-align:end">${val}</span></div>`;
    const loadStr = (sys.loadavg || h.loadavg || []).length ? (sys.loadavg || h.loadavg).join(" / ") : "—";

    const poolsHtml = pools.length ? pools.map((p) => `
      <div style="padding:7px 9px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);margin-bottom:6px">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
          <strong>${esc(p.name)}</strong>
          <span class="v24-pill ${p.healthy ? "ok" : "err"}">${esc(p.status)}</span>
        </div>
        <div style="height:6px;background:var(--border);border-radius:999px;overflow:hidden;margin:6px 0">
          <div style="height:100%;width:${Math.min(100, Number(p.usedPct || 0))}%;background:${p.usedPct >= 85 ? "var(--red)" : (p.usedPct >= 75 ? "var(--amber)" : "var(--accent)")}"></div>
        </div>
        <div class="hint" style="margin:0;font-size:11px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <span>${fmtBytes(p.usedBytes)} / ${fmtBytes(p.sizeBytes)} (${p.usedPct}%) · ${esc(t("tnFreeLbl", "Free"))}: ${fmtBytes(p.freeBytes)}</span>
          ${p.scrubState ? `<span>Scrub: ${esc(p.scrubState)}${p.scrubErrors ? ` (${p.scrubErrors} err)` : ""}</span>` : ""}
        </div>
      </div>`).join("") : `<div class="hint">${esc(d ? t("tnNoPools", "No storage pools reported.") : t("loading", "Loading…"))}</div>`;

    const appsHtml = apps.length ? apps.map((a) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 0;border-bottom:1px solid var(--border);font-size:12px">
        <div style="min-width:0">
          <strong>${esc(a.name)}</strong>
          ${a.version ? `<span class="hint" style="margin-inline-start:6px;font-size:11px">${esc(a.version)}</span>` : ""}
          ${a.upgradeAvailable ? `<span class="v24-pill warn" style="margin-inline-start:4px;font-size:10px">${esc(t("tnAppUpdate", "update"))}</span>` : ""}
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-shrink:0">
          ${(a.portals || [])[0] ? `<a href="${esc(a.portals[0])}" target="_blank" rel="noopener noreferrer" class="btn xs" style="text-decoration:none">${esc(t("commonOpenLinkBtn", "Open"))} ↗</a>` : ""}
          <span class="v24-pill ${a.running ? "ok" : "warn"}">${esc(a.state)}</span>
        </div>
      </div>`).join("") : `<div class="hint">${esc(d ? t("tnNoApps", "No apps installed.") : t("loading", "Loading…"))}</div>`;

    const alertsHtml = alerts.length ? alerts.slice(0, 15).map((al) => {
      const cls = ["CRITICAL", "ERROR", "ALERT", "EMERGENCY"].includes(al.level) ? "err" : (al.level === "WARNING" ? "warn" : "");
      return `<div style="padding:5px 0;border-bottom:1px solid var(--border);font-size:12px;display:flex;align-items:flex-start;gap:8px">
        <span class="v24-pill ${cls}" style="font-size:10px;flex-shrink:0">${esc(al.level)}</span>
        <span style="white-space:pre-line;min-width:0;overflow-wrap:anywhere">${esc(al.text || al.klass)}</span>
      </div>`;
    }).join("") : `<div class="hint">${esc(d ? t("tnNoAlerts", "No active alerts.") : t("loading", "Loading…"))}</div>`;

    const disksHtml = disks.length ? `<div style="overflow-x:auto"><table class="v24-table" style="font-size:11.5px">
      <thead><tr><th>${esc(t("commonName", "Name"))}</th><th>${esc(t("tnDiskModel", "Model"))}</th><th>${esc(t("tnDiskPool", "Pool"))}</th><th>${esc(t("tnDiskSize", "Size"))}</th><th>S.M.A.R.T.</th></tr></thead>
      <tbody>${disks.map((dk) => `<tr>
        <td><code>${esc(dk.name)}</code>${dk.tempC != null ? ` <span class="hint">${dk.tempC}°C</span>` : ""}</td>
        <td>${esc(dk.model || "—")}${dk.serial ? `<div class="hint" style="margin:0;font-size:10px">${esc(dk.serial)}</div>` : ""}</td>
        <td>${esc(dk.pool || "—")}</td>
        <td>${fmtBytes(dk.sizeBytes)}${dk.type ? ` (${esc(dk.type)})` : ""}</td>
        <td><span class="v24-pill ${dk.smartEnabled ? "ok" : ""}" style="font-size:10px">${dk.smartEnabled ? "ON" : "OFF"}</span></td>
      </tr>`).join("")}</tbody></table></div>` : `<div class="hint">${esc(d ? t("tnNoDisks", "No disks reported.") : t("loading", "Loading…"))}</div>`;

    const snapRepHtml = `
      ${row(t("tnSnapTotal", "Total snapshots"), esc(String(snaps.total || 0)))}
      ${snaps.latest ? row(t("tnSnapLatest", "Latest snapshot"), `<code>${esc(snaps.latest)}</code>`) : ""}
      ${reps.length ? `<div style="margin-top:8px;font-weight:600;font-size:12px">${esc(t("tnRepTasks", "Replication tasks"))} (${reps.length})</div>
        ${reps.map((r) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
          <span><strong>${esc(r.name)}</strong> <span class="hint">${esc(r.direction)}</span>${r.error ? `<div class="hint" style="color:var(--red);margin:0">${esc(r.error)}</div>` : ""}</span>
          <span class="v24-pill ${r.state === "FINISHED" || r.state === "RUNNING" ? "ok" : (r.state === "ERROR" ? "err" : "warn")}">${esc(r.state)}</span>
        </div>`).join("")}` : `<div class="hint" style="margin-top:6px">${esc(t("tnNoRep", "No replication tasks configured."))}</div>`}
    `;

    return `
      <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v65-tn-back">← ${esc(t("epPageBack", "All endpoints"))}</button>
        <button type="button" class="btn xs" id="v65-tn-refresh">${ico("refresh", 12)} ${esc(t("commonRefreshBtn", "Refresh"))}</button>
        ${hasRmmPerm("rmm_agent_admin") && !h.primary ? `
          <button type="button" class="btn xs" id="v65-tn-edit">${esc(t("commonRoleEdit", "Edit"))}</button>
          <button type="button" class="btn xs danger" id="v65-tn-del">${esc(t("deleteBtn", "Delete"))}</button>` : ""}
      </div>
      <div class="settings-card ep-page" style="margin:0;gap:14px">
        <div class="ep-head">
          <div class="ep-osicon">${ico("server", 26)}</div>
          <div class="ep-id">
            <h2>
              ${esc(h.name || h.host)}
              <span class="v24-pill ${h.online ? "ok" : "err"}" style="font-size:11px">${esc(h.online ? t("commonOnlineLbl", "Online") : t("commonOfflineLbl", "Offline"))}</span>
              <span class="badge" style="font-size:10px;border-color:var(--accent);color:var(--accent)">TrueNAS</span>
              ${(sys.version || h.version) ? `<span class="badge" style="font-size:10px">${esc(sys.version || h.version)}</span>` : ""}
            </h2>
            <div class="hint" style="margin:4px 0 0"><code>${esc(h.host)}</code> · ${esc(t("tnLoadLbl", "Load"))}: <strong>${esc(loadStr)}</strong> · RAM: <strong>${fmtBytes(sys.physmemBytes || h.physmemBytes)}</strong>${sys.cores || h.cores ? ` · ${sys.cores || h.cores} cores` : ""}${sys.uptimeSeconds ? ` · Uptime: ${fmtUptime(sys.uptimeSeconds)}` : ""}</div>
            ${h.error ? `<div class="hint" style="margin:2px 0 0;color:var(--red)">⚠ ${esc(h.error)}</div>` : ""}
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px">
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("hard-drive", 14)} ${esc(t("tnPoolsHead", "Storage Pools"))} (${pools.length})</div>
            ${poolsHtml}
          </div>
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("layers", 14)} ${esc(t("tnAppsHead", "TrueNAS Apps"))} (${apps.filter((a) => a.running).length}/${apps.length})</div>
            ${appsHtml}
          </div>
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("alert", 14)} ${esc(t("tnAlertsHead", "Active Alerts"))} (${alerts.length})</div>
            ${alertsHtml}
          </div>
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("clock", 14)} ${esc(t("tnSnapRepHead", "Snapshots & Replication"))}</div>
            ${snapRepHtml}
          </div>
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("cpu", 14)} ${esc(t("tnDisksHead", "Disk Health"))} (${disks.length})</div>
            ${disksHtml}
          </div>
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("map", 14)} ${esc(t("probePageCustSiteNotes", "Customer, site and notes"))}</div>
            ${row(t("probePageColSeen", "Last checked"), ts(d?.lastChecked || h.lastChecked))}
            ${hasRmmPerm("rmm_agent_admin") ? `
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin:8px 0"><span>${esc(t("commonCustomer", "Customer"))}</span><select id="v65-tn-pg-cust">${custOptions(h.customerId || "")}</select></label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("commonSite", "Site"))}</span><select id="v65-tn-pg-site"></select></label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("commonProbeNotes", "Notes"))}</span><textarea id="v65-tn-pg-notes" rows="4" maxlength="4000" placeholder="${esc(t("probePageNotesPh", "e.g. rack position, spare drives, maintenance window"))}" style="resize:vertical">${esc(h.notes || "")}</textarea></label>
            <button type="button" class="btn primary" id="v65-tn-pg-save" style="justify-self:start;align-self:flex-start">${ico("save", 12)} ${esc(t("probePageSave", "Save"))}</button>` : `
            ${row(t("commonCustomer", "Customer"), esc(probeCustomer(h) || "—"))}
            ${row(t("commonSite", "Site"), esc(h.siteName || "—"))}
            <div style="white-space:pre-wrap;margin-top:8px">${esc(h.notes || "")}</div>`}
          </div>
        </div>
      </div>`;
  }

  function wireTruenasPage(view, selHost) {
    view.querySelector("#v65-tn-back")?.addEventListener("click", () => { S.truenasId = ""; S.truenasDetail = null; renderRmmTabView(true); });
    const loadDetail = async (force) => {
      try {
        const res = await fetchJson(`/api/v65/truenas-hosts/detail?id=${encodeURIComponent(selHost.id)}${force ? "&refresh=1" : ""}`, { headers: rmmHeaders() });
        S.truenasDetail = res;
        renderRmmTabView(true, true);
      } catch (e) { toast(e.message, "err"); }
    };
    if (!S.truenasDetail || S.truenasDetail.id !== selHost.id) {
      loadDetail(false);
    }
    view.querySelector("#v65-tn-refresh")?.addEventListener("click", () => loadDetail(true));
    view.querySelector("#v65-tn-edit")?.addEventListener("click", () => openAddModal(selHost));
    view.querySelector("#v65-tn-del")?.addEventListener("click", async () => {
      if (!(await window.Z9UI.confirm(t("tnDelAsk", "Remove this TrueNAS host from RMM?"), { danger: true }))) return;
      try {
        await postJson("/api/v65/truenas-hosts/delete", { id: selHost.id }, rmmHeaders());
        toast(t("tnHostDeleted", "TrueNAS host removed."), "ok");
        S.truenasId = "";
        S.truenasDetail = null;
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    window.Z9Sites?.mountPicker(view.querySelector("#v65-tn-pg-site"), selHost.siteName || "", null, [
      ...S.customers.flatMap((c) => c.sites || []),
      ...S.agents.map((a) => a.site),
    ]);
    view.querySelector("#v65-tn-pg-save")?.addEventListener("click", async () => {
      try {
        const cust = String(view.querySelector("#v65-tn-pg-cust")?.value || "");
        const site = String(view.querySelector("#v65-tn-pg-site")?.value || "").trim();
        const notes = String(view.querySelector("#v65-tn-pg-notes")?.value || "");
        await postJson("/api/v65/truenas-hosts/save", {
          id: selHost.id,
          customerId: cust,
          siteName: site,
          notes,
          ...(selHost.primary ? {} : { host: selHost.url || selHost.host, apiKey: "__KEEP__", name: selHost.name }),
        }, rmmHeaders());
        const cached = (S.truenasHosts || []).find((x) => x.id === selHost.id);
        if (cached) { cached.customerId = cust; cached.siteName = site; cached.notes = notes; }
        if (S.truenasDetail && S.truenasDetail.id === selHost.id) {
          S.truenasDetail.customerId = cust; S.truenasDetail.siteName = site; S.truenasDetail.notes = notes;
        }
        toast(t("tnHostSaved", "TrueNAS host saved."), "ok");
        renderRmmTabView(true);
      } catch (e) { toast(e.message, "err"); }
    });
  }

  window.Z9RmmTruenasPage = { truenasPageHtml, wireTruenasPage, openAddModal };
})();
