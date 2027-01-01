/* Z9 Control Center — The RMM page for a TrueNAS SCALE host: load, pools, apps, virtual machines, disks, alerts, snapshots, replication, site and notes. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson } = window.Z9Core;
  const { S, custOptions, rmmHeaders, renderRmmTabView } = window.Z9RmmStore;
  const { pctLvl } = window.Z9RmmFacts;
  const { alertRow, cell, fmtBytes, fmtUptime, list, pageHtml, pctTile, pool, row, start, tile, wirePage } = window.Z9RmmHostPage;

  const HIDDEN_KEY = "z9_truenas_hidden_cards_v1";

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
    const guests = d?.guests || [];
    const disks = d?.disks || [];
    const alerts = d?.alerts || [];
    const snaps = d?.snapshots || { total: 0, latest: "", byDataset: [] };
    const reps = d?.replications || [];
    start(h.id);

    const load = sys.loadavg || h.loadavg || [], ram = sys.physmemBytes || h.physmemBytes || 0, cores = sys.cores || h.cores;
    // The pool of the system itself is in no other card. A TrueNAS that doesn't tell it: the fullest of the others.
    const top = d?.bootPool || pools.reduce((a, p) => (!a || p.usedPct > a.usedPct ? p : a), null);
    const badAlerts = alerts.filter((a) => a.level !== "INFO" && a.level !== "NOTICE").length, running = apps.filter((a) => a.running).length;
    const tiles = `
      ${pctTile(t("epPageCpu", "CPU"), sys.cpuPct, [load.length ? `${t("epPageLoad", "Load")} ${load.join(" / ")}` : "", cores ? t("procCores", "{n} cores").replace("{n}", cores) : "", sys.cpuTempC != null ? `${sys.cpuTempC}°C` : ""].filter(Boolean).join(" · "))}
      ${pctTile(t("epPageMem", "Memory"), sys.memPct, [sys.memUsedBytes != null ? `${fmtBytes(sys.memUsedBytes)} / ${fmtBytes(ram)}` : (ram ? fmtBytes(ram) : ""), sys.arcBytes ? `ZFS ARC ${fmtBytes(sys.arcBytes)}` : ""].filter(Boolean).join(" · "))}
      ${tile(top ? (d.bootPool ? top.name : `${t("tnDiskPool", "Pool")} ${top.name}`) : t("tnDiskPool", "Pool"), top ? `${Math.round(top.usedPct)}%` : "—", top ? `${top.healthy ? "" : `${top.status} · `}${t("tnFreeLbl", "Free")}: ${fmtBytes(top.freeBytes)} / ${fmtBytes(top.sizeBytes)}` : "", top ? (top.healthy ? pctLvl(top.usedPct) : "err") : "", top ? top.usedPct : null)}
      ${tile(t("tnAlertsHead", "Active Alerts"), d ? String(alerts.length) : "—", "", badAlerts ? "err" : "", null)}
      ${tile(t("tnAppsHead", "TrueNAS Apps"), d ? `${running}/${apps.length}` : "—", "", "", null)}
      ${tile(t("epPageUptime", "Uptime"), esc(fmtUptime(sys.uptimeSeconds)), "", "", null)}`;

    const poolsHtml = list("pools", d, pools.map((p) => pool(`<strong>${esc(p.name)}</strong>`, p.status, p.healthy, p.usedPct,
      `${fmtBytes(p.usedBytes)} / ${fmtBytes(p.sizeBytes)} (${p.usedPct}%) · ${esc(t("tnFreeLbl", "Free"))}: ${fmtBytes(p.freeBytes)}`,
      p.scrubState ? `${esc(t("zfsScrub", "Scrub"))}: ${esc(p.scrubState)}${p.scrubErrors ? ` (⚠ ${p.scrubErrors})` : ""}` : "")), t("tnNoPools", "No storage pools reported."));

    const appsHtml = list("apps", d, apps.map((a) => `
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
      </div>`), t("tnNoApps", "No apps installed."));

    const guestsHtml = list("guests", d, guests.map((g) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 0;border-bottom:1px solid var(--border);font-size:12px">
        <div style="min-width:0;overflow-wrap:anywhere">
          <strong>${esc(g.name)}</strong> <span class="badge" style="font-size:10px">${esc(g.kind === "vm" ? "VM" : t("flowBlkCfgContainer", "Container"))}</span>
          <div class="hint" style="margin:0;font-size:11px">${esc([g.cores ? t("procCores", "{n} cores").replace("{n}", g.cores) : "", g.memoryBytes ? fmtBytes(g.memoryBytes) : "", ...g.ips].filter(Boolean).join(" · "))}</div>
        </div>
        <span class="v24-pill ${g.state === "RUNNING" ? "ok" : (g.state === "ERROR" ? "err" : "warn")}" style="flex-shrink:0">${esc(g.state)}</span>
      </div>`), d && !d.guests ? "—" : t("tnNoGuests", "No VMs or containers."));

    const alertsHtml = list("alerts", d, alerts.map((al) => {
      const cls = ["CRITICAL", "ERROR", "ALERT", "EMERGENCY"].includes(al.level) ? "err" : (al.level === "WARNING" ? "warn" : "");
      return alertRow(cls, al.level, al.text || al.klass);
    }), t("tnNoAlerts", "No active alerts."));

    const inOrder = [...disks].sort((a, b) => a.name.length - b.name.length || (a.name < b.name ? -1 : 1)); // sdz before sdaa
    const diskTable = (rows) => `<table class="v24-table tn-disks" style="font-size:11.5px;table-layout:fixed;width:100%">
      <thead><tr><th style="width:17%">${esc(t("commonName", "Name"))}</th><th>${esc(t("tnDiskModel", "Model"))}</th><th style="width:27%">${esc(t("tnDiskPool", "Pool"))}</th><th style="width:20%">${esc(t("tnDiskSize", "Size"))}</th></tr></thead>
      <tbody>${rows}</tbody></table>`;
    const disksHtml = list("disks", d, inOrder.map((dk) => `<tr>
        ${cell(`<code>${esc(dk.name)}</code>`, dk.tempC != null ? `${dk.tempC}°C` : "", dk.name)}
        ${cell(esc(dk.model || "—"), dk.serial, [dk.model, dk.serial].filter(Boolean).join(" · "))}
        ${cell(esc(dk.pool || "—"), "", dk.pool)}
        ${cell(fmtBytes(dk.sizeBytes), dk.type, [fmtBytes(dk.sizeBytes), dk.type].filter(Boolean).join(" · "))}
      </tr>`), t("tnNoDisks", "No disks reported."), diskTable);

    const snapRepHtml = `
      ${row(t("tnSnapTotal", "Total snapshots"), d && snaps.total != null ? `${snaps.total}${snaps.more ? "+" : ""}` : "—")}
      ${snaps.latest ? row(t("tnSnapLatest", "Latest snapshot"), `<code>${esc(snaps.latest)}</code>`) : ""}
      ${reps.length ? `<div style="margin-top:8px;font-weight:600;font-size:12px">${esc(t("tnRepTasks", "Replication tasks"))} (${reps.length})</div>
        ${list("reps", d, reps.map((r) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
          <span><strong>${esc(r.name)}</strong> <span class="hint">${esc(r.direction)}</span>${r.error ? `<div class="hint" style="color:var(--red);margin:0">${esc(r.error)}</div>` : ""}</span>
          <span class="v24-pill ${r.state === "FINISHED" || r.state === "RUNNING" ? "ok" : (r.state === "ERROR" ? "err" : "warn")}">${esc(r.state)}</span>
        </div>`), "")}` : `<div class="hint" style="margin-top:6px">${esc(t("tnNoRep", "No replication tasks configured."))}</div>`}
    `;

    const cards = [
      ["pools", "server", t("tnPoolsHead", "Storage Pools"), `(${pools.length})`, poolsHtml],
      ["disks", "hardDrive", t("tnDisksHead", "Disk Health"), `(${disks.length})`, disksHtml],
      ["apps", "layers", t("tnAppsHead", "TrueNAS Apps"), `(${running}/${apps.length})`, appsHtml],
      ["guests", "monitor", t("tnGuestsHead", "VMs & Containers"), d && !d.guests ? "" : `(${guests.filter((g) => g.state === "RUNNING").length}/${guests.length})`, guestsHtml],
      ["snapshots", "clock", t("tnSnapRepHead", "Snapshots & Replication"), "", snapRepHtml],
      ["alerts", "alert", t("tnAlertsHead", "Active Alerts"), `(${alerts.length})`, alertsHtml],
    ];
    return pageHtml(h, { icon: "truenas", brand: "TrueNAS", version: sys.version || h.version, tiles, cards, hiddenKey: HIDDEN_KEY, editable: !h.primary, seen: d?.lastChecked || h.lastChecked, error: h.error });
  }

  function wireTruenasPage(view, selHost) {
    const load = async (fresh) => {
      const got = await fetchJson(`/api/v65/truenas-hosts/detail?id=${encodeURIComponent(selHost.id)}${fresh ? "&refresh=1" : ""}`, { headers: rmmHeaders() });
      if (S.truenasId !== selHost.id) return; // another page is open by now
      S.truenasDetail = got;
      renderRmmTabView(true, true);
    };
    wirePage(view, selHost, {
      hiddenKey: HIDDEN_KEY,
      refresh: () => load(true),
      edit: () => openAddModal(selHost),
      remove: async () => {
        if (!(await window.Z9UI.confirm(t("tnDelAsk", "Remove this TrueNAS host from RMM?"), { danger: true }))) return;
        await postJson("/api/v65/truenas-hosts/delete", { id: selHost.id }, rmmHeaders());
        toast(t("tnHostDeleted", "TrueNAS host removed."), "ok");
        S.truenasId = "";
        S.truenasDetail = null;
        renderRmmTabView(false);
      },
      save: async (place) => {
        await postJson("/api/v65/truenas-hosts/save", {
          id: selHost.id,
          ...place,
          ...(selHost.primary ? {} : { host: selHost.url || selHost.host, apiKey: "__KEEP__", name: selHost.name }),
        }, rmmHeaders());
        const shown = (S.truenasHosts || []).find((x) => x.id === selHost.id);
        if (shown) Object.assign(shown, place);
        toast(t("tnHostSaved", "TrueNAS host saved."), "ok");
        renderRmmTabView(true);
      },
    });
    if (S.truenasDetail?.id !== selHost.id) load(false).catch((e) => toast(e.message, "err"));
  }

  window.Z9RmmTruenasPage = { truenasPageHtml, wireTruenasPage, openAddModal };
})();
