/* Z9 Control Center — The RMM page for a TrueNAS SCALE host: load, pools, apps, virtual machines, disks, alerts, snapshots, replication, site and notes. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson } = window.Z9Core;
  const { S, custOptions, hasRmmPerm, probeCustomer, rmmHeaders, renderRmmTabView } = window.Z9RmmStore;
  const { epBar, pctLvl } = window.Z9RmmFacts;

  const HIDDEN_KEY = "z9_truenas_hidden_cards_v1", PAGE = 10;
  const hiddenCards = () => {
    try { const ids = JSON.parse(localStorage.getItem(HIDDEN_KEY) || "[]"); return new Set(Array.isArray(ids) ? ids : []); } catch (_) { return new Set(); }
  };
  // The long lists of the host that is open: only the list whose page is turned is drawn again.
  let lists = {}, turned = { host: "", at: {} };

  function listHtml(key) {
    const { rows, wrap, none } = lists[key];
    if (!rows.length) return none;
    const pages = Math.ceil(rows.length / PAGE), all = turned.at[key] === 0;
    const at = Math.min(pages, turned.at[key] || 1);
    const pager = pages < 2 ? "" : `<div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-top:8px;font-size:11.5px">
        <div style="display:flex;align-items:center;gap:6px">${all ? "" : `<button type="button" class="btn xs" data-tn-turn="${key}:${at - 1}" ${at <= 1 ? "disabled" : ""}>◀</button>
          <span class="hint" style="margin:0">${esc(t("commonSvcPage", "Page"))} ${at} / ${pages} (${rows.length})</span>
          <button type="button" class="btn xs" data-tn-turn="${key}:${at + 1}" ${at >= pages ? "disabled" : ""}>▶</button>`}</div>
        <button type="button" class="btn xs" data-tn-turn="${key}:${all ? 1 : 0}">${esc(all ? t("commonSvcPaginate", "10 / page") : t("commonSvcShowAll", "Show All"))}</button>
      </div>`;
    return wrap((all ? rows : rows.slice((at - 1) * PAGE, at * PAGE)).join("")) + pager;
  }
  const plain = (rows) => rows;
  const list = (key, d, rows, none, wrap = plain) => {
    lists[key] = { rows, wrap, none: none ? `<div class="hint">${esc(d ? none : t("loading", "Loading…"))}</div>` : "" };
    return `<div data-tn-list="${key}" style="min-width:0">${listHtml(key)}</div>`;
  };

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
    const guests = d?.guests || [];
    const disks = d?.disks || [];
    const alerts = d?.alerts || [];
    const snaps = d?.snapshots || { total: 0, latest: "", byDataset: [] };
    const reps = d?.replications || [];
    const ts = (v) => (v ? esc(window.Z9I18n?.formatTs?.(v) || String(v)) : "—");
    const row = (lbl, val) => `<div style="display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid var(--border)"><span class="hint" style="margin:0">${esc(lbl)}</span><span style="text-align:end">${val}</span></div>`;
    if (turned.host !== h.id) turned = { host: h.id, at: {} };
    lists = {};

    const tile = (lbl, val, sub, lvl, pct) => `<div class="ep-tile ${lvl || ""}"><div class="ep-tile-l" title="${esc(lbl)}">${esc(lbl)}</div><div class="ep-tile-v">${val}</div>${pct != null ? epBar(pct) : ""}${sub ? `<div class="ep-tile-s" title="${esc(sub)}">${esc(sub)}</div>` : ""}</div>`;
    const pctTile = (lbl, pct, sub) => tile(lbl, pct != null ? `${Math.round(pct)}%` : "—", sub, pct != null ? pctLvl(pct) : "", pct);
    const load = sys.loadavg || h.loadavg || [], ram = sys.physmemBytes || h.physmemBytes || 0, cores = sys.cores || h.cores;
    // The pool of the system itself is in no other card. A TrueNAS that doesn't tell it: the fullest of the others.
    const top = d?.bootPool || pools.reduce((a, p) => (!a || p.usedPct > a.usedPct ? p : a), null);
    const badAlerts = alerts.filter((a) => a.level !== "INFO" && a.level !== "NOTICE").length, running = apps.filter((a) => a.running).length;
    const tilesHtml = `<div class="ep-health">
      ${pctTile(t("epPageCpu", "CPU"), sys.cpuPct, [load.length ? `${t("epPageLoad", "Load")} ${load.join(" / ")}` : "", cores ? t("procCores", "{n} cores").replace("{n}", cores) : "", sys.cpuTempC != null ? `${sys.cpuTempC}°C` : ""].filter(Boolean).join(" · "))}
      ${pctTile(t("epPageMem", "Memory"), sys.memPct, [sys.memUsedBytes != null ? `${fmtBytes(sys.memUsedBytes)} / ${fmtBytes(ram)}` : (ram ? fmtBytes(ram) : ""), sys.arcBytes ? `ZFS ARC ${fmtBytes(sys.arcBytes)}` : ""].filter(Boolean).join(" · "))}
      ${tile(top ? (d.bootPool ? top.name : `${t("tnDiskPool", "Pool")} ${top.name}`) : t("tnDiskPool", "Pool"), top ? `${Math.round(top.usedPct)}%` : "—", top ? `${top.healthy ? "" : `${top.status} · `}${t("tnFreeLbl", "Free")}: ${fmtBytes(top.freeBytes)} / ${fmtBytes(top.sizeBytes)}` : "", top ? (top.healthy ? pctLvl(top.usedPct) : "err") : "", top ? top.usedPct : null)}
      ${tile(t("tnAlertsHead", "Active Alerts"), d ? String(alerts.length) : "—", "", badAlerts ? "err" : "", null)}
      ${tile(t("tnAppsHead", "TrueNAS Apps"), d ? `${running}/${apps.length}` : "—", "", "", null)}
      ${tile(t("epPageUptime", "Uptime"), esc(fmtUptime(sys.uptimeSeconds)), "", "", null)}
    </div>`;

    const poolsHtml = list("pools", d, pools.map((p) => `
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
          ${p.scrubState ? `<span>${esc(t("zfsScrub", "Scrub"))}: ${esc(p.scrubState)}${p.scrubErrors ? ` (⚠ ${p.scrubErrors})` : ""}</span>` : ""}
        </div>
      </div>`), t("tnNoPools", "No storage pools reported."));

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
      return `<div style="padding:5px 0;border-bottom:1px solid var(--border);font-size:12px;display:flex;align-items:flex-start;gap:8px">
        <span class="v24-pill ${cls}" style="font-size:10px;flex-shrink:0">${esc(al.level)}</span>
        <span style="white-space:pre-line;min-width:0;overflow-wrap:anywhere">${esc(al.text || al.klass)}</span>
      </div>`;
    }), t("tnNoAlerts", "No active alerts."));

    const inOrder = [...disks].sort((a, b) => a.name.length - b.name.length || (a.name < b.name ? -1 : 1)); // sdz before sdaa
    // Each cell is one line that ends in "…" where it is too long: the whole text is in the tooltip.
    const cell = (text, more, tip) => `<td style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(tip || "")}">${text}${more ? `<div class="hint" style="margin:0;font-size:10px;overflow:hidden;text-overflow:ellipsis">${esc(more)}</div>` : ""}</td>`;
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

    const notesHtml = `
            ${hasRmmPerm("rmm_agent_admin") ? `
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin:8px 0"><span>${esc(t("commonCustomer", "Customer"))}</span><select id="v65-tn-pg-cust">${custOptions(h.customerId || "")}</select></label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("commonSite", "Site"))}</span><select id="v65-tn-pg-site"></select></label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("commonProbeNotes", "Notes"))}</span><textarea id="v65-tn-pg-notes" rows="4" maxlength="4000" placeholder="${esc(t("probePageNotesPh", "e.g. rack position, spare drives, maintenance window"))}" style="resize:vertical">${esc(h.notes || "")}</textarea></label>
            <button type="button" class="btn primary" id="v65-tn-pg-save" style="justify-self:start;align-self:flex-start">${ico("save", 12)} ${esc(t("probePageSave", "Save"))}</button>` : `
            ${row(t("commonCustomer", "Customer"), esc(probeCustomer(h) || "—"))}
            ${row(t("commonSite", "Site"), esc(h.siteName || "—"))}
            <div style="white-space:pre-wrap;margin-top:8px">${esc(h.notes || "")}</div>`}`;

    const hidden = hiddenCards();
    const cards = [
      ["pools", "server", t("tnPoolsHead", "Storage Pools"), `(${pools.length})`, poolsHtml],
      ["disks", "hardDrive", t("tnDisksHead", "Disk Health"), `(${disks.length})`, disksHtml],
      ["apps", "layers", t("tnAppsHead", "TrueNAS Apps"), `(${running}/${apps.length})`, appsHtml],
      ["guests", "monitor", t("tnGuestsHead", "VMs & Containers"), d && !d.guests ? "" : `(${guests.filter((g) => g.state === "RUNNING").length}/${guests.length})`, guestsHtml],
      ["snapshots", "clock", t("tnSnapRepHead", "Snapshots & Replication"), "", snapRepHtml],
      ["alerts", "alert", t("tnAlertsHead", "Active Alerts"), `(${alerts.length})`, alertsHtml],
      ["notes", "map", t("probePageCustSiteNotes", "Customer, site and notes"), "", notesHtml],
    ];
    const cardHtml = ([key, icon, title, count, body]) => `<div class="ep-sec" data-tn-card="${key}" ${hidden.has(key) ? 'style="display:none"' : ""}>
            <div class="ep-sec-h">${ico(icon, 14)} ${esc(title)} ${count}</div>
            ${body}
          </div>`;
    return `
      <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v65-tn-back">← ${esc(t("epPageBack", "All endpoints"))}</button>
      </div>
      <div class="settings-card ep-page" style="margin:0;gap:14px">
        <div class="ep-head">
          <div class="ep-osicon" title="TrueNAS">${ico("truenas", 28)}</div>
          <div class="ep-id">
            <h2>
              ${esc(h.title)}
              <span class="v24-pill ${h.online ? "ok" : "err"}" style="font-size:11px">${esc(h.online ? t("commonOnlineLbl", "Online") : t("commonOfflineLbl", "Offline"))}</span>
              <span class="badge" style="font-size:10px;border-color:var(--accent);color:var(--accent)">TrueNAS</span>
              ${(sys.version || h.version) ? `<span class="badge" style="font-size:10px">${esc(sys.version || h.version)}</span>` : ""}
            </h2>
            <div class="hint" style="margin:4px 0 0"><code>${esc(h.host)}</code>${probeCustomer(h) ? ` · ${esc(probeCustomer(h))}` : ""}${h.siteName ? ` · ${esc(h.siteName)}` : ""} · ${esc(t("probePageColSeen", "Last checked"))} ${ts(d?.lastChecked || h.lastChecked)}</div>
            ${h.error ? `<div class="hint" style="margin:2px 0 0;color:var(--red)">⚠ ${esc(h.error)}</div>` : ""}
          </div>
          <div class="ep-actions">
            <button type="button" class="btn xs" id="v65-tn-refresh">${ico("refresh", 12)} ${esc(t("commonRefreshBtn", "Refresh"))}</button>
            <details class="ep-more">
              <summary class="btn xs">${ico("layers", 12)} ${esc(t("cardVisCustomizeCards", "Cards"))} ▾</summary>
              <div class="ep-more-menu">
                ${cards.map(([key, , title]) => `<label class="check-row" style="margin:0;padding:3px 4px;font-size:12px"><input type="checkbox" data-tn-show="${key}" ${hidden.has(key) ? "" : "checked"} /> ${esc(title)}</label>`).join("")}
                <button type="button" class="btn xs" id="v65-tn-show-all">${esc(t("cardVisShowAllCards", "Show All"))}</button>
              </div>
            </details>
            ${hasRmmPerm("rmm_agent_admin") && !h.primary ? `
            <button type="button" class="btn xs" id="v65-tn-edit">${esc(t("commonRoleEdit", "Edit"))}</button>
            <button type="button" class="btn xs danger" id="v65-tn-del">${esc(t("deleteBtn", "Delete"))}</button>` : ""}
          </div>
        </div>

        ${tilesHtml}

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px;align-items:start">
          ${cards.slice(0, -2).map(cardHtml).join("")}
          <div class="ep-col">${cards.slice(-2).map(cardHtml).join("")}</div>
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
    view.querySelectorAll("[data-tn-list]").forEach((box) => box.addEventListener("click", (ev) => {
      const to = ev.target.closest("[data-tn-turn]")?.dataset.tnTurn.split(":");
      if (!to) return;
      turned.at[to[0]] = Number(to[1]);
      box.innerHTML = listHtml(to[0]);
    }));
    const boxes = [...view.querySelectorAll("[data-tn-show]")];
    const keepCards = () => {
      try { localStorage.setItem(HIDDEN_KEY, JSON.stringify(boxes.filter((b) => !b.checked).map((b) => b.dataset.tnShow))); } catch (_) {}
      boxes.forEach((b) => { view.querySelector(`[data-tn-card="${b.dataset.tnShow}"]`).style.display = b.checked ? "" : "none"; });
    };
    boxes.forEach((b) => b.addEventListener("change", keepCards));
    view.querySelector("#v65-tn-show-all")?.addEventListener("click", () => { boxes.forEach((b) => { b.checked = true; }); keepCards(); });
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
