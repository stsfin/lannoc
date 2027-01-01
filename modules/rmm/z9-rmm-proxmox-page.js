/* Z9 Control Center — The RMM page of a Proxmox VE node: load, storage, disks, updates, failed tasks, virtual machines and containers, alerts. */
(() => {
  "use strict";

  const { t, esc, ico, toast, serverText, fetchJson, postJson } = window.Z9Core;
  const { S, custOptions, rmmHeaders, renderRmmTabView } = window.Z9RmmStore;
  const { pctLvl } = window.Z9RmmFacts;
  const { alertRow, cell, fmtBytes, fmtUptime, list, pageHtml, pctTile, pool, row, start, tile, time, wirePage } = window.Z9RmmHostPage;

  const HIDDEN_KEY = "z9_proxmox_hidden_cards_v1";
  const cores = (n) => t("procCores", "{n} cores").replace("{n}", n);

  // conn: a node of the connection that is changed, or null for a new one.
  function openAddModal(conn) {
    const field = (id, lbl, attrs) => `<label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(lbl)}</span><input id="${id}" ${attrs} /></label>`;
    window.Z9UI.openModal({
      title: conn ? (conn.connectionName || conn.connectionHost) : t("pveAddTitle", "Add Proxmox host or cluster"),
      icon: "server",
      maxWidth: "520px",
      content: `
        <div style="display:flex;flex-direction:column;gap:8px;font-size:12px">
          <p class="hint" style="margin:0">${esc(t("pveAddHint", "One address is enough for a whole cluster: each node gets a row of its own. In Proxmox, make an API token (Datacenter → Permissions → API Tokens) and give the token itself the role PVEAuditor on the path /."))}</p>
          ${field("pve-host-name", t("tnHostNameLbl", "Display name"), `type="text" maxlength="80" value="${esc(conn?.connectionName || "")}"`)}
          ${field("pve-host-addr", t("pveAddrLbl", "Host name or IP address"), `type="text" value="${esc(conn ? `${conn.connectionHost.includes(":") ? `[${conn.connectionHost}]` : conn.connectionHost}:${conn.port}` : "")}" placeholder="pve.example.com:8006"`)}
          ${field("pve-host-token", t("pveTokenIdLbl", "Token ID"), `type="text" value="${esc(conn?.tokenId || "")}" placeholder="z9@pve!z9"`)}
          ${field("pve-host-secret", t("pveSecretLbl", "Token secret"), `type="password" autocomplete="new-password" placeholder="${esc(conn ? t("commonSecTokSavedPh", "saved, leave empty to keep it") : "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx")}"`)}
          <label class="chk" style="margin:0"><input id="pve-host-verify" type="checkbox" ${conn && !conn.verifyTls ? "" : "checked"} /> <span>${esc(t("hwVerify", "Check the TLS certificate"))}</span></label>
          <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("commonCustomer", "Customer"))}</span><select id="pve-host-cust">${custOptions(conn?.customerId || "")}</select></label>
          ${field("pve-host-site", t("commonSite", "Site"), `type="text" maxlength="80" value="${esc(conn?.siteName || "")}"`)}
          <div style="display:flex;justify-content:flex-end"><button type="button" class="btn xs primary" id="pve-host-save">${ico("save", 12)} ${esc(t("probePageSave", "Save"))}</button></div>
        </div>`,
      onOpen: (modal) => {
        const val = (id) => modal.querySelector(id).value.trim();
        const save = modal.querySelector("#pve-host-save");
        save.addEventListener("click", async () => {
          save.disabled = true;
          try {
            await postJson("/api/proxmox-hosts/save", {
              id: conn?.connectionId || "", name: val("#pve-host-name"), host: val("#pve-host-addr"),
              tokenId: val("#pve-host-token"), tokenSecret: val("#pve-host-secret"), verifyTls: modal.querySelector("#pve-host-verify").checked,
              customerId: val("#pve-host-cust"), siteName: val("#pve-host-site"),
            }, rmmHeaders());
            toast(t("commonSaved", "Saved"), "ok");
            window.Z9UI.closeModal?.();
            S.proxmoxDetail = null;
            renderRmmTabView(false);
          } catch (e) { toast(e.message, "err"); save.disabled = false; }
        });
      },
    });
  }

  const taskWord = (k) => [k.type, k.about].filter(Boolean).join(" ");

  function proxmoxPageHtml(h) {
    const d = S.proxmoxDetail?.id === h.id ? S.proxmoxDetail : null;
    const sys = d?.system || {}, guests = d?.guests || [], storages = (d?.storages || []).filter((s) => s.enabled);
    const disks = d?.disks || [], updates = d?.updates || [], tasks = d?.tasks || [], alerts = d?.alerts || [];
    // None of it was answered: the token may not read it, or the node is offline.
    const unread = (v, none) => (d && !v ? (d.online ? t("pveNoRight", "The token may not read this. Give it the role PVEAuditor on the path /.") : "—") : none);
    start(h.id);

    const real = guests.filter((g) => !g.template), running = real.filter((g) => g.status === "running").length;
    const tiles = [
      pctTile(t("epPageCpu", "CPU"), d?.cpuPct ?? h.cpuPct, [sys.loadavg?.length ? `${t("epPageLoad", "Load")} ${sys.loadavg.join(" / ")}` : "", h.cores ? cores(h.cores) : ""].filter(Boolean).join(" · ")),
      pctTile(t("epPageMem", "Memory"), d?.memPct ?? h.memPct, sys.memBytes ? `${fmtBytes(sys.memUsedBytes)} / ${fmtBytes(sys.memBytes)}` : (h.memBytes ? fmtBytes(h.memBytes) : "")),
      tile(t("pveRootTile", "System disk"), sys.rootPct != null ? `${Math.round(sys.rootPct)}%` : "—", sys.rootBytes ? `${fmtBytes(sys.rootUsedBytes)} / ${fmtBytes(sys.rootBytes)}` : "", sys.rootPct != null ? pctLvl(sys.rootPct) : "", sys.rootPct),
      tile(t("tnAlertsHead", "Active Alerts"), d ? String(alerts.length) : "—", "", alerts.some((a) => a.level === "err") ? "err" : (alerts.length ? "warn" : ""), null),
      tile(t("tnGuestsHead", "VMs & Containers"), d ? `${running}/${real.length}` : "—", "", "", null),
      tile(t("epPageUptime", "Uptime"), esc(fmtUptime(d?.uptimeSec ?? h.uptimeSec)), "", "", null),
    ].join("");

    const guestsHtml = list("guests", d, guests.map((g) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 0;border-bottom:1px solid var(--border);font-size:12px">
        <div style="min-width:0;overflow-wrap:anywhere">
          <strong>${esc(g.name)}</strong> <span class="hint" style="margin:0;font-size:11px">${esc(g.vmid)}</span>
          <span class="badge" style="font-size:10px">${esc(g.kind === "vm" ? "VM" : t("flowBlkCfgContainer", "Container"))}</span>${g.template ? ` <span class="badge" style="font-size:10px">${esc(t("pveTemplate", "Template"))}</span>` : ""}${g.lock ? ` <span class="v24-pill warn" style="font-size:10px">${esc(g.lock)}</span>` : ""}
          <div class="hint" style="margin:0;font-size:11px">${esc([g.cpuPct != null ? `CPU ${g.cpuPct}%` : "", g.cores ? cores(g.cores) : "", g.memPct != null ? `RAM ${Math.round(g.memPct)}%` : "", g.memBytes ? fmtBytes(g.memBytes) : "", g.uptimeSec ? fmtUptime(g.uptimeSec) : ""].filter(Boolean).join(" · "))}</div>
        </div>
        <span class="v24-pill ${g.status === "running" ? "ok" : ""}" style="flex-shrink:0">${esc(g.status)}</span>
      </div>`), t("tnNoGuests", "No VMs or containers."));

    const storageHtml = list("storage", d, storages.map((s) => pool(
      `<strong>${esc(s.name)}</strong> <span class="hint" style="margin:0;font-size:11px">${esc(s.type)}</span>`,
      s.active ? t("commonOnlineLbl", "Online") : t("commonOfflineLbl", "Offline"), s.active, s.usedPct,
      s.sizeBytes ? `${fmtBytes(s.usedBytes)} / ${fmtBytes(s.sizeBytes)} (${s.usedPct}%) · ${esc(t("tnFreeLbl", "Free"))}: ${fmtBytes(s.freeBytes)}` : "—", "")), unread(d?.storages, t("tnNoPools", "No storage pools reported.")));

    const health = (k) => (k.health ? `<span class="v24-pill ${["PASSED", "OK"].includes(k.health.toUpperCase()) ? "ok" : (k.health.toUpperCase() === "UNKNOWN" ? "" : "err")}" style="font-size:10px">${esc(k.health)}</span>` : "—");
    const disksHtml = list("disks", d, disks.map((k) => `<tr>
        ${cell(`<code>${esc(k.name.replace("/dev/", ""))}</code>`, k.use, k.name)}
        ${cell(esc(k.model || "—"), k.serial, [k.model, k.serial].filter(Boolean).join(" · "))}
        ${cell(fmtBytes(k.sizeBytes), k.type, [fmtBytes(k.sizeBytes), k.type].filter(Boolean).join(" · "))}
        ${cell(health(k), k.lifePct != null ? t("pveLifeLeft", "{n} % life left").replace("{n}", k.lifePct) : "", k.health)}
      </tr>`), unread(d?.disks, t("tnNoDisks", "No disks reported.")), (rows) => `<table class="v24-table tn-disks" style="font-size:11.5px;table-layout:fixed;width:100%">
      <thead><tr><th style="width:20%">${esc(t("commonName", "Name"))}</th><th>${esc(t("tnDiskModel", "Model"))}</th><th style="width:20%">${esc(t("tnDiskSize", "Size"))}</th><th style="width:27%">${esc(t("commonColStatus", "Status"))}</th></tr></thead>
      <tbody>${rows}</tbody></table>`);

    const updatesHtml = list("updates", d, updates.map((u) => `<div style="padding:5px 0;border-bottom:1px solid var(--border);font-size:12px;overflow-wrap:anywhere"><strong>${esc(u.name)}</strong> <span class="hint" style="margin:0;font-size:11px">${esc([u.from, u.to].filter(Boolean).join(" → "))}</span>${u.title ? `<div class="hint" style="margin:0;font-size:11px">${esc(u.title)}</div>` : ""}</div>`), unread(d?.updates, t("pveNoUpdates", "No updates were waiting when Proxmox last checked.")));
    const tasksHtml = list("tasks", d, tasks.map((k) => `<div style="padding:5px 0;border-bottom:1px solid var(--border);font-size:12px;overflow-wrap:anywhere"><strong>${esc(taskWord(k))}</strong> <span class="hint" style="margin:0;font-size:11px">${time(k.ts ? new Date(k.ts * 1000).toISOString() : "")} · ${esc(k.user)}</span><div class="hint" style="margin:0;color:var(--red)">${esc(k.status)}</div></div>`), unread(d?.tasks, t("pveNoTasks", "No task has failed in the last 24 hours.")));
    const alertsHtml = list("alerts", d, alerts.map((a) => alertRow(a.level, a.level === "err" ? t("logAlertSevCrit", "Critical") : t("logAlertSevWarn", "Warning"), serverText(a.key, a.text, a.params))), t("tnNoAlerts", "No active alerts."));
    const systemHtml = [
      [t("epPageCpu", "CPU"), sys.cpuModel && `${sys.sockets > 1 ? `${sys.sockets} × ` : ""}${sys.cpuModel}`], ["Kernel", sys.kernel],
    ].filter(([, v]) => v).map(([lbl, v]) => row(lbl, esc(v))).join("") || `<div class="hint">${esc(unread(d?.system, t("loading", "Loading…")))}</div>`;

    const count = (v) => (v ? `(${v.length})` : "");
    return pageHtml(h, {
      icon: "proxmox", brand: "Proxmox VE", group: d?.cluster || h.cluster, version: sys.version || h.version, tiles, hiddenKey: HIDDEN_KEY, editable: !h.primary,
      seen: d?.lastChecked || h.lastChecked, error: h.error ? serverText(h.error_key, h.error, h.error_params) : "",
      cards: [
        ["guests", "monitor", t("tnGuestsHead", "VMs & Containers"), d ? `(${running}/${real.length})` : "", guestsHtml],
        ["storage", "server", t("tnPoolsHead", "Storage Pools"), count(d?.storages && storages), storageHtml],
        ["disks", "hardDrive", t("tnDisksHead", "Disk Health"), count(d?.disks), disksHtml],
        ["updates", "refresh", t("epListFltUpdates", "Updates"), count(d?.updates), updatesHtml],
        ["tasks", "clock", t("pveTasksHead", "Failed tasks (24 h)"), count(d?.tasks), tasksHtml],
        ["system", "cpu", t("logTailChSystem", "System"), "", systemHtml],
        ["alerts", "alert", t("tnAlertsHead", "Active Alerts"), d ? `(${alerts.length})` : "", alertsHtml],
      ],
    });
  }

  function wireProxmoxPage(view, h) {
    const load = async (fresh) => {
      const got = await fetchJson(`/api/proxmox-hosts/detail?id=${encodeURIComponent(h.id)}${fresh ? "&refresh=1" : ""}`, { headers: rmmHeaders() });
      if (S.proxmoxId !== h.id) return; // another page is open by now
      S.proxmoxDetail = got;
      renderRmmTabView(true, true);
    };
    wirePage(view, h, {
      hiddenKey: HIDDEN_KEY,
      refresh: () => load(true),
      edit: () => openAddModal(h),
      remove: async () => {
        if (!(await window.Z9UI.confirm(t("pveDelAsk", "Remove this Proxmox host from Z9? All its nodes leave the list, with their notes."), { danger: true }))) return;
        await postJson("/api/proxmox-hosts/delete", { id: h.connectionId }, rmmHeaders());
        S.proxmoxId = "";
        S.proxmoxDetail = null;
        renderRmmTabView(false);
      },
      save: async (place) => {
        await postJson("/api/proxmox-hosts/save-node", { id: h.id, ...place }, rmmHeaders());
        const shown = S.proxmoxHosts.find((x) => x.id === h.id);
        if (shown) Object.assign(shown, place);
        toast(t("commonSaved", "Saved"), "ok");
        renderRmmTabView(true);
      },
    });
    if (S.proxmoxDetail?.id !== h.id) load(false).catch((e) => toast(e.message, "err"));
  }

  window.Z9RmmProxmoxPage = { proxmoxPageHtml, wireProxmoxPage, openAddModal };
})();
