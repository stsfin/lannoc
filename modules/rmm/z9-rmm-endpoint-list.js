/* Z9 Control Center — The list of all endpoints and network probes: search, filters, sorting and its columns. */
(() => {
  "use strict";

  const { t, esc, ico, serverText } = window.Z9Core;
  const { roleLabel } = window.Z9RmmWords;
  const { S, isPicked, openUpdateCount, probeCustomer, hasRmmPerm, renderRmmTabView } = window.Z9RmmStore;
  const { agentAlerts, agentLocation, deviceIcon, deviceType, locText, renderAgentVerBadge, renderRebootPill, secPill, secState, hostType } = window.Z9RmmFacts;
  const { bulkBar, rollingBanner, wireBulk } = window.Z9RmmBulk;

  const RMM_COLS_KEY = "z9_rmm_cols_v1";
  // "icon" and "status" stand in front of the name.
  const RMM_COLS_DEFAULT = ["icon", "status", "os", "ip", "cust", "site", "loc", "cpu", "mem", "av", "enc", "updates", "alerts", "seen", "ver"];
  // Columns added in a later version show up once for people who saved their own choice before;
  // after that their choice stands (RMM_COLS_SEEN_KEY remembers which columns they were offered).
  const RMM_COLS_SEEN_KEY = "z9_rmm_cols_seen_v1";
  S.cols = (() => {
    let cols = null;
    try { const v = JSON.parse(localStorage.getItem(RMM_COLS_KEY) || "null"); if (Array.isArray(v)) cols = v; } catch (_) {}
    if (!cols) return RMM_COLS_DEFAULT.slice();
    let seen = null;
    try { const v = JSON.parse(localStorage.getItem(RMM_COLS_SEEN_KEY) || "null"); if (Array.isArray(v)) seen = v; } catch (_) {}
    if (!seen) seen = RMM_COLS_DEFAULT.filter((k) => !["icon", "status", "loc", "cust"].includes(k)); // the default columns before these existed
    const added = RMM_COLS_DEFAULT.filter((k) => !seen.includes(k) && !cols.includes(k));
    if (added.length) {
      cols = RMM_COLS_DEFAULT.filter((k) => cols.includes(k) || added.includes(k)).concat(cols.filter((k) => !RMM_COLS_DEFAULT.includes(k)));
      try { localStorage.setItem(RMM_COLS_KEY, JSON.stringify(cols)); } catch (_) {}
    }
    try { localStorage.setItem(RMM_COLS_SEEN_KEY, JSON.stringify(RMM_COLS_DEFAULT)); } catch (_) {}
    return cols;
  })();

  document.addEventListener("click", (ev) => {
    if (!S.colsOpen || ev.target.closest?.("#v74-rmm-cols-pop, #v74-rmm-cols-btn")) return;
    S.colsOpen = false;
    renderRmmTabView(true);
  }, true);

  const probeCell = (k, p) => {
    switch (k) {
      case "os": return `<td>${esc(p.os || "—")}</td>`;
      case "ip": return `<td><code>${esc(p.sourceIp || "—")}</code></td>`;
      case "cust": return `<td>${esc(probeCustomer(p) || "—")}</td>`;
      case "site": return `<td>${esc(p.siteName || "—")}</td>`;
      case "seen": return `<td style="white-space:nowrap">${p.lastSeen ? esc(window.Z9I18n?.formatTs?.(p.lastSeen) || String(p.lastSeen)) : "—"}</td>`;
      case "type": return `<td>${esc(t("epOverTypeProbe", "Probe"))}</td>`;
      case "ver": return `<td>${p.agentVersion ? `<span class="badge" style="font-size:10px">${esc(/^v/i.test(p.agentVersion) ? p.agentVersion : `v${p.agentVersion}`)}</span>` : "—"}</td>`;
      default: return "<td>—</td>";
    }
  };

  const sortVal = (a, k) => {
    const tel = a.telemetry || {};
    switch (k) {
      case "status": return a.revoked ? 2 : (a.online ? 0 : 1);
      case "os": return `${a.os || ""} ${a.os_version || ""}`.toLowerCase();
      case "ip": return String(a.ip || a.source_ip || "").split(".").map((p) => p.padStart(3, "0")).join(".");
      case "cust": return String(a.customer_name || "").toLowerCase();
      case "cpu": return Number(tel.cpu_pct ?? -1);
      case "mem": return Number(tel.mem_pct ?? -1);
      case "updates": return openUpdateCount(a);
      case "alerts": return agentAlerts(a);
      case "seen": return Date.parse(a.last_seen || "") || 0;
      case "ver": return String(a.agent_version || "").replace(/^v/i, "").split(".").map((p) => String(p).padStart(4, "0")).join(".");
      case "av": return secState(a).av === true ? 2 : (secState(a).av === false ? 0 : 1);
      case "enc": return secState(a).enc === true ? 2 : (secState(a).enc === false ? 0 : 1);
      case "build": return String(a.inventory?.os_build || a.os_version || "").toLowerCase();
      case "site": return String(agentLocation(a).site.v || "").toLowerCase();
      case "loc": return locText(agentLocation(a)).toLowerCase();
      case "mfg": return String(a.manufacturer || "").toLowerCase();
      case "type": return deviceType(a).toLowerCase();
      case "pm": return Array.isArray(a.package_managers) ? a.package_managers.join(",").toLowerCase() : "";
      case "warranty": return String(a.warranty?.warranty_end || "9999-99-99");
      default: return String(a.hostname || a.agent_id || "").toLowerCase();
    }
  };

  // The same for the rows that are no agents. What they don't have comes where an agent without it is.
  const otherSortVal = (o, k) => {
    const v = { ...o, ip: String(o.ip || "").replace(/:\d+$/, "").split(".").map((p) => p.padStart(3, "0")).join("."), status: o.online ? 0 : 1, seen: Date.parse(o.seen || "") || 0,
      ver: String(o.ver || "").replace(/^v/i, "").split(".").map((p) => p.padStart(4, "0")).join("."), updates: o.updates || 0, av: 1, enc: 1, warranty: "9999-99-99" }[k] ?? { cpu: -1, mem: -1, alerts: 0 }[k] ?? "";
    return typeof v === "string" ? v.toLowerCase() : v;
  };
  const inOrder = (x, y) => (x.val < y.val ? -1 : x.val > y.val ? 1 : 0) * S.sort.dir || x.name.localeCompare(y.name);

  const colCell = (k, a) => {
    const tel = a.telemetry || {};
    const pct = (v) => (v != null && v !== "" && !Number.isNaN(Number(v)) ? `${Number(v).toFixed(0)}%` : "—");
    const sec = secState(a);
    switch (k) {
      case "os": {
        const eol = a.os_eol || {};
        const eolPill = eol.status === "eol"
          ? ` <span class="v24-pill err" style="font-size:9.5px;padding:1px 5px" title="${esc((eol.label || "OS") + " EOL: " + (eol.eol_date || ""))}">EOL</span>`
          : (eol.status === "soon"
            ? ` <span class="v24-pill warn" style="font-size:9.5px;padding:1px 5px" title="${esc((eol.label || "OS") + " EOL: " + (eol.eol_date || ""))}">EOL &lt;6m</span>`
            : "");
        return `<td>${esc(a.os_version || a.os || "—")}${eolPill}</td>`;
      }
      case "build": return `<td style="font-size:11.5px">${esc(a.inventory?.os_build || "—")}</td>`;
      case "ip": return `<td><code>${esc(a.ip || a.source_ip || "—")}</code></td>`;
      case "cust": return `<td>${esc(a.customer_name || "—")}</td>`;
      case "site": { const st = agentLocation(a).site; return `<td${st.src === "map" ? ` title="${esc(t("epOverLocFromMap", "from the map"))}"` : ""}>${esc(st.v || "—")}</td>`; }
      case "loc": { const lt = locText(agentLocation(a)); return `<td>${lt ? esc(lt) : "—"}</td>`; }
      case "mfg": return `<td>${esc(a.manufacturer || "—")}</td>`;
      case "type": return `<td>${esc(deviceType(a) || "—")}</td>`;
      case "pm": {
        const pms = Array.isArray(a.package_managers) ? a.package_managers : null;
        if (!pms) return "<td>—</td>";
        if (!pms.length) return `<td><span class="v24-pill warn" style="font-size:10px">${esc(t("epListPmNoneShort", "None"))}</span></td>`;
        return `<td>${pms.map((p) => `<span class="badge" style="font-size:10px;margin-inline-end:3px">${esc(p)}</span>`).join("")}</td>`;
      }
      case "warranty": {
        const w = a.warranty && typeof a.warranty === "object" ? a.warranty : null;
        if (w && w.warranty_end) {
          const cls = w.status === "expired" ? "err" : (w.status === "expiring_soon" ? "warn" : "ok");
          return `<td><span class="v24-pill ${cls}" style="font-size:10px" title="${esc(w.support_tier || "")}">${esc(w.warranty_end)}</span></td>`;
        }
        if (w && w.needs_api_key) return `<td><span class="v24-pill warn" style="font-size:10px">${esc(t("warrantyApiKeyNeededBadge", "API key needed"))}</span></td>`;
        return "<td>—</td>";
      }
      case "cpu": return `<td>${pct(tel.cpu_pct)}</td>`;
      case "mem": return `<td>${pct(tel.mem_pct)}</td>`;
      case "av": return `<td>${secPill(sec.av, t("epListOn", "On"), t("epListOff", "Off"))}</td>`;
      case "enc": return `<td title="${esc(sec.encMethod)}">${secPill(sec.enc, sec.encMethod || t("epListOn", "On"), t("epListOff", "Off"))}</td>`;
      case "updates": { const upd = openUpdateCount(a); return `<td>${upd > 0 ? `<span class="v24-pill warn" style="font-size:10px">${upd}</span>` : "—"}</td>`; }
      case "alerts": { const al = agentAlerts(a); return `<td>${al > 0 ? `<span class="v24-pill err" style="font-size:10px">${al}</span>` : "—"}</td>`; }
      case "seen": return `<td style="white-space:nowrap">${a.last_seen ? esc(window.Z9I18n?.formatTs?.(a.last_seen) || String(a.last_seen)) : "—"}</td>`;
      case "ver": return `<td>${renderAgentVerBadge(a, false)}</td>`;
      default: return "<td></td>";
    }
  };

  // The endpoints and probes that search and filters leave, in order.
  function listedAgents() {
    const { agents } = S;
    const q = S.search.trim().toLowerCase();

    const filtered = agents.filter((a) => {
      if (!isPicked(a.customer_id, agentLocation(a).site.v)) return false;
      const tel = a.telemetry || {};
      const badSvcs = (tel.services || []).filter((s) => String(s.status || "").toLowerCase() !== "running").length;
      if (S.filter === "online" && !a.online) return false;
      if (S.filter === "offline" && a.online) return false;
      if (S.filter === "updates" && openUpdateCount(a) <= 0) return false;
      if (S.filter === "alerts" && badSvcs <= 0 && !(tel.critical_events || []).length) return false;
      if (!q) return true;
      const loc = agentLocation(a);
      return `${a.hostname || ""} ${a.ip || ""} ${a.os || ""} ${a.customer_name || ""} ${loc.site.v} ${locText(loc)} ${a.device_role || ""} ${a.manufacturer || ""} ${a.model || ""} ${a.form_factor || ""} ${deviceType(a)} ${(a.package_managers || []).join(" ")} ${a.agent_id || ""} ${a.notes || ""}`.toLowerCase().includes(q);
    });

    // Network probes (discovery only, no endpoint control) are listed in the same table. They report a
    // version, an address, a subnet and a host count; updates and alerts do not apply to them.
    const probesShown = S.probes.filter((p) => {
      if (p.revoked || !isPicked(p.customerId, p.siteName || "")) return false;
      if (S.filter === "online" && !p.online) return false;
      if (S.filter === "offline" && p.online) return false;
      if (S.filter === "updates" || S.filter === "alerts") return false;
      if (!q) return true;
      return `${p.name || ""} ${p.hostname || ""} ${p.sourceIp || ""} ${p.os || ""} ${p.siteName || ""} ${probeCustomer(p)} ${p.subnet || ""} probe ${t("epOverTypeProbe", "Probe")}`.toLowerCase().includes(q);
    });
    const truenasShown = (S.truenasHosts || []).filter((h) => {
      if (!isPicked(h.customerId, h.siteName || "")) return false;
      if (S.filter === "online" && !h.online) return false;
      if (S.filter === "offline" && h.online) return false;
      if (S.filter === "updates") return false;
      if (S.filter === "alerts" && !(h.warnAlertCount > 0 || h.degradedPools > 0)) return false;
      if (!q) return true;
      return `${h.title} ${h.name || ""} ${h.host || ""} ${h.version || ""} ${h.siteName || ""} ${probeCustomer(h)} ${hostType(h)} truenas scale nas`.toLowerCase().includes(q);
    });
    const agentIds = new Set(agents.map((a) => a.agent_id));
    const proxmoxShown = S.proxmoxHosts.filter((h) => {
      if (agentIds.has(h.agentId) || !isPicked(h.customerId, h.siteName || "")) return false; // with an agent, it has a row already
      if (S.filter === "online" && !h.online) return false;
      if (S.filter === "offline" && h.online) return false;
      if ((S.filter === "updates" && !h.updateCount) || (S.filter === "alerts" && !h.alertCount)) return false;
      return !q || `${h.title} ${h.host || ""} ${h.cluster || ""} ${h.version || ""} ${h.siteName || ""} ${probeCustomer(h)} ${hostType(h)} proxmox ve pve`.toLowerCase().includes(q);
    });
    const sortedAgents = filtered.slice().sort((x, y) => {
      const a = sortVal(x, S.sort.key), b = sortVal(y, S.sort.key);
      return (a < b ? -1 : a > b ? 1 : 0) * S.sort.dir || String(x.hostname || "").localeCompare(String(y.hostname || ""));
    });
    return { filtered, probesShown, truenasShown, proxmoxShown, sortedAgents };
  }

  const truenasCell = (k, h) => {
    switch (k) {
      case "os": return `<td>${esc(h.version || "TrueNAS SCALE")}</td>`;
      case "ip": return `<td><code>${esc(h.host || "—")}</code></td>`;
      case "cust": return `<td>${esc(probeCustomer(h) || "—")}</td>`;
      case "site": return `<td>${esc(h.siteName || "—")}</td>`;
      case "type": return `<td>${esc(hostType(h))}</td>`;
      case "cpu": return `<td>${h.cpuPct != null ? `${Math.round(h.cpuPct)}%` : "—"}</td>`;
      case "mem": return `<td>${h.memPct != null ? `${Math.round(h.memPct)}%` : (h.physmemBytes ? esc(`${Math.round(h.physmemBytes / (1024 ** 3))} GB`) : "—")}</td>`;
      case "alerts": return `<td>${(h.warnAlertCount || h.degradedPools) ? `<span class="v24-pill err">${(h.warnAlertCount || 0) + (h.degradedPools || 0)}</span>` : `<span class="hint">0</span>`}</td>`;
      case "seen": return `<td>${h.lastChecked ? esc(window.Z9I18n?.formatTs?.(h.lastChecked) || h.lastChecked) : "—"}</td>`;
      default: return `<td><span class="hint">—</span></td>`;
    }
  };

  const proxmoxCell = (k, h) => {
    switch (k) {
      case "os": return `<td>Proxmox VE${h.version ? ` ${esc(h.version)}` : ""}</td>`;
      case "ip": return `<td><code>${esc(h.host || "—")}</code></td>`;
      case "cust": return `<td>${esc(probeCustomer(h) || "—")}</td>`;
      case "site": return `<td>${esc(h.siteName || "—")}</td>`;
      case "type": return `<td>${esc(hostType(h))}</td>`;
      case "cpu": return `<td>${h.cpuPct != null ? `${Math.round(h.cpuPct)}%` : "—"}</td>`;
      case "mem": return `<td>${h.memPct != null ? `${Math.round(h.memPct)}%` : "—"}</td>`;
      case "updates": return `<td>${h.updateCount == null ? "—" : h.updateCount ? `<span class="v24-pill warn">${h.updateCount}</span>` : `<span class="hint">0</span>`}</td>`;
      case "alerts": return `<td>${h.alertCount ? `<span class="v24-pill err">${h.alertCount}</span>` : `<span class="hint">0</span>`}</td>`;
      case "seen": return `<td>${h.lastChecked ? esc(window.Z9I18n?.formatTs?.(h.lastChecked) || h.lastChecked) : "—"}</td>`;
      default: return `<td><span class="hint">—</span></td>`;
    }
  };

  function listHtml(sortedAgents, probesShown, truenasShown = [], proxmoxShown = []) {
    const { agents } = S;
    const nodeOf = new Map(S.proxmoxHosts.filter((h) => h.agentId).map((h) => [h.agentId, h]));
    const allCols = [["os", t("nocProColOs", "OS")], ["build", t("epListColBuild", "OS build")], ["ip", "IP"], ["cust", t("commonCustomer", "Customer")], ["site", t("commonSite", "Site")], ["loc", t("epListColLoc", "Location")],
      ["mfg", t("epOverManufacturer", "Manufacturer")], ["type", t("netDevType", "Device type")], ["pm", t("epListColPkgMgrs", "Package managers")], ["warranty", t("commonWarranty", "Warranty")],
      ["cpu", "CPU"], ["mem", "RAM"], ["av", t("epListColAv", "Antivirus")], ["enc", t("epListColEnc", "Disk encryption")], ["updates", t("epListFltUpdates", "Updates")],
      ["alerts", t("epListFltAlerts", "Alerts")], ["seen", t("epPageLastSeen", "Last seen")], ["ver", t("epListColAgent", "Agent")]];
    const shown = new Set(S.cols);
    const cols = allCols.filter(([k]) => shown.has(k));
    const front = [["icon", t("epListColIcon", "Device icon")], ["status", t("epListColDot", "Status dot")]];
    const thCols = [...front.filter(([k]) => shown.has(k)).map(([k]) => [k, ""]), ["hostname", t("commonRmmColEndpoint", "Endpoint")], ...cols];
    const inFront = (icon, type, online, color) => `${shown.has("icon") ? `<td title="${esc(type)}" style="width:20px;padding-inline-end:0;color:var(--accent)"><span style="display:flex">${icon}</span></td>` : ""}${shown.has("status") ? `<td title="${esc(online)}"><span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${color}"></span></td>` : ""}`;
    const isOn = (x) => (x.online ? t("commonOnlineLbl", "Online") : t("commonOfflineLbl", "Offline"));
    const colPicker = `<div style="position:relative">
      <button type="button" class="btn xs" id="v74-rmm-cols-btn" aria-expanded="${S.colsOpen}">${ico("layers", 12)} ${esc(t("epListCols", "Columns"))}</button>
      ${S.colsOpen ? `<div id="v74-rmm-cols-pop" style="position:absolute;inset-inline-end:0;top:calc(100% + 4px);z-index:20;background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:8px 10px;display:flex;flex-direction:column;gap:4px;min-width:190px;box-shadow:0 8px 24px rgba(0,0,0,.35);font-size:12px">
        ${[...front, ...allCols].map(([k, l]) => `<label class="check-row" style="margin:0"><input type="checkbox" data-rmm-col="${k}" ${shown.has(k) ? "checked" : ""} /> ${esc(l)}</label>`).join("")}
        <button type="button" class="btn xs" id="v74-rmm-cols-reset" style="margin-top:4px">${esc(t("epListColsReset", "Default columns"))}</button>
      </div>` : ""}
    </div>`;
    const validVisibleIds = sortedAgents.filter((a) => !a.revoked).map((a) => a.agent_id);
    for (const id of Array.from(S.bulkSel)) {
      if (!agents.some((a) => a.agent_id === id && !a.revoked)) S.bulkSel.delete(id);
    }
    const allVisChecked = validVisibleIds.length > 0 && validVisibleIds.every((id) => S.bulkSel.has(id));
    const rollingBannerHtml = rollingBanner();
    const bulkBarHtml = bulkBar(validVisibleIds);
    const agentRow = (a) => {
      const dotCol = a.revoked ? "#ef4444" : (a.online ? "#22c55e" : "#f59e0b");
      const chk = S.bulkSel.has(a.agent_id) ? "checked" : "";
      return `<tr data-aid="${esc(a.agent_id)}" class="${a.online ? "" : "row-offline"}">
        <td style="text-align:center" class="v78-bulk-cell"><input type="checkbox" class="v78-bulk-cb" value="${esc(a.agent_id)}" ${chk} ${a.revoked ? "disabled" : ""} /></td>
        ${inFront(deviceIcon(a), deviceType(a) || roleLabel(a.device_role || "workstation"), a.revoked ? t("epPageRevoked", "Revoked") : isOn(a), dotCol)}
        <td><strong>${esc(a.hostname || a.agent_id)}</strong>${nodeOf.has(a.agent_id) ? ` <button type="button" class="badge" data-pxid="${esc(nodeOf.get(a.agent_id).id)}" style="font-size:10px;border-color:var(--accent);color:var(--accent);cursor:pointer">${ico("proxmox", 11)}Proxmox</button>` : ""}${renderRebootPill(a) ? ` <span style="white-space:nowrap">${renderRebootPill(a)}</span>` : ""}<div class="hint" style="margin:0;font-size:11px">${esc(roleLabel(a.device_role || "workstation"))}${a.model ? ` · ${esc(a.model)}` : ""}</div></td>
        ${cols.map(([k]) => colCell(k, a)).join("")}
      </tr>`;
    };
    const probeRow = (p) => `<tr class="v76-probe-row ${p.online ? "" : "row-offline"}" data-pid="${esc(p.id)}" title="${esc(t("probePageOnlyDesc", "network discovery only (no RMM endpoint control)"))}" style="cursor:pointer">
        <td></td>
        ${inFront(ico("radar", 18), t("epOverTypeProbe", "Probe"), isOn(p), p.online ? "#22c55e" : "#94a3b8")}
        <td><strong>${esc(p.name || p.hostname || p.id)}</strong> <span class="badge" style="font-size:10px">${esc(t("probePageOnlyBadge", "Probe Only"))}</span><div class="hint" style="margin:0;font-size:11px">${esc(t("probePageRole", "network probe"))}${p.subnet ? ` · ${esc(p.subnet)}` : ""}${p.hostCount ? ` · ${esc(t("epListProbeHosts", "{0} hosts found").replace("{0}", String(p.hostCount)))}` : ""}</div></td>
        ${cols.map(([k]) => probeCell(k, p)).join("")}
      </tr>`;
    const truenasRow = (h) => {
      const dotCol = !h.online ? "#ef4444" : ((h.degradedPools > 0 || h.warnAlertCount > 0) ? "#f59e0b" : "#22c55e");
      return `<tr class="v65-truenas-row ${h.online ? "" : "row-offline"}" data-tnid="${esc(h.id)}" style="cursor:pointer">
        <td></td>
        ${inFront(ico("truenas", 18), `TrueNAS, ${hostType(h)}`, isOn(h), dotCol)}
        <td><strong>${esc(h.title)}</strong> <span class="badge" style="font-size:10px;border-color:var(--accent);color:var(--accent)">${ico("truenas", 11)}TrueNAS</span><div class="hint" style="margin:0;font-size:11px">${h.poolCount || 0} ${esc(t("tnPoolsShort", "pools"))} · ${h.appRunning || 0}/${h.appTotal || 0} ${esc(t("tnAppsShort", "apps"))}${h.diskCount ? ` · ${h.diskCount} ${esc(t("tnDisksShort", "disks"))}` : ""}</div></td>
        ${cols.map(([k]) => truenasCell(k, h)).join("")}
      </tr>`;
    };
    const proxmoxRow = (h) => `<tr class="${h.online ? "" : "row-offline"}" data-pxid="${esc(h.id)}" style="cursor:pointer">
        <td></td>
        ${inFront(ico("proxmox", 18), `Proxmox VE, ${hostType(h)}`, isOn(h), h.online ? (h.alertCount ? "#f59e0b" : "#22c55e") : "#ef4444")}
        <td><strong>${esc(h.title)}</strong> <span class="badge" style="font-size:10px;border-color:var(--accent);color:var(--accent)">${ico("proxmox", 11)}Proxmox</span><div class="hint" style="margin:0;font-size:11px">${esc([h.cluster || h.connectionName, h.guestTotal != null ? t("pveGuestsShort", "{n}/{total} VMs and containers running").replace("{n}", h.guestRunning).replace("{total}", h.guestTotal) : ""].filter(Boolean).join(" · "))}</div>${h.error ? `<div class="hint" style="margin:0;font-size:11px;color:var(--red)">⚠ ${esc(serverText(h.error_key, h.error, h.error_params))}</div>` : ""}</td>
        ${cols.map(([k]) => proxmoxCell(k, h)).join("")}
      </tr>`;
    const key = S.sort.key;
    const rows = [
      ...sortedAgents.map((a) => ({ name: String(a.hostname || a.agent_id || ""), val: sortVal(a, key), html: agentRow(a) })),
      ...probesShown.map((p) => ({ name: String(p.name || p.hostname || p.id), html: probeRow(p), val: otherSortVal({ hostname: p.name || p.hostname || p.id, online: p.online, os: p.os, ip: p.sourceIp, cust: probeCustomer(p), site: p.siteName, type: t("epOverTypeProbe", "Probe"), seen: p.lastSeen, ver: p.agentVersion }, key) })),
      ...truenasShown.map((h) => ({ name: h.title, html: truenasRow(h), val: otherSortVal({ hostname: h.title, online: h.online, os: h.version || "TrueNAS SCALE", ip: h.host, cust: probeCustomer(h), site: h.siteName, type: hostType(h), cpu: h.cpuPct, mem: h.memPct, alerts: (h.warnAlertCount || 0) + (h.degradedPools || 0), seen: h.lastChecked }, key) })),
      ...proxmoxShown.map((h) => ({ name: h.title, html: proxmoxRow(h), val: otherSortVal({ hostname: h.title, online: h.online, os: `Proxmox VE ${h.version || ""}`, ip: h.host, cust: probeCustomer(h), site: h.siteName, type: hostType(h), cpu: h.cpuPct, mem: h.memPct, alerts: h.alertCount, updates: h.updateCount || 0, seen: h.lastChecked }, key) })),
    ].sort(inOrder);
    const tableHtml = sortedAgents.length || probesShown.length || truenasShown.length || proxmoxShown.length ? `
      ${rollingBannerHtml}${bulkBarHtml}
      <div class="table-card" style="overflow-x:auto;min-width:0;width:100%;max-width:100%;margin:0">
        <table class="inv-table v74-rmm-table">
          <thead><tr><th style="width:28px;text-align:center"><input type="checkbox" id="v78-bulk-all" ${allVisChecked ? "checked" : ""} ${validVisibleIds.length ? "" : "disabled"} aria-label="${esc(t("epListBulkSelectAll", "Select all endpoints"))}" /></th>${thCols.map(([k, l]) => `<th data-rmm-sort="${k}" title="${esc(l || front.find(([x]) => x === k)?.[1] || "")}" style="cursor:pointer;white-space:nowrap;user-select:none${k === "icon" ? ";padding-inline-end:0" : ""}">${esc(l)}${S.sort.key === k ? (S.sort.dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead>
          <tbody>${rows.map((r) => r.html).join("")}</tbody>
        </table>
      </div>` : `${rollingBannerHtml}<div class="hint" style="padding:14px;border:1px dashed var(--border);border-radius:10px;text-align:center">${esc(t("epListNoMatch", "No endpoints match your filter. Enroll a Linux, macOS or Windows agent in Settings → MSP & RMM."))}</div>`;
    return `
      <div style="display:flex;flex-direction:column;gap:10px">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <input id="v56-rmm-tab-search" type="search" value="${esc(S.search)}" placeholder="${esc(t("epPageSearchPh", "Search hostname, IP, OS, site..."))}" style="flex:1;min-width:220px;max-width:420px" />
          <div style="display:flex;gap:5px;flex-wrap:wrap">
            ${["all", "online", "offline", "updates", "alerts"].map((f) => `<button type="button" class="btn xs ${S.filter === f ? "primary" : ""}" data-rmm-flt="${f}">${esc({ all: t("epListFltAll", "All"), online: t("commonOnlineLbl", "Online"), offline: t("commonOfflineLbl", "Offline"), updates: t("epListFltUpdates", "Updates"), alerts: t("epListFltAlerts", "Alerts") }[f])}</button>`).join("")}
          </div>
          <div style="margin-inline-start:auto;display:flex;gap:6px;align-items:center">
            ${hasRmmPerm("rmm_agent_admin") ? `<button type="button" class="btn xs" id="v65-rmm-add-truenas">+ TrueNAS</button><button type="button" class="btn xs" id="rmm-add-proxmox">+ Proxmox</button>` : ""}
            ${colPicker}
          </div>
        </div>
        ${tableHtml}
      </div>`;
  }

  function wireList(view, sortedAgents) {
    view.querySelector("#v56-rmm-tab-search")?.addEventListener("input", (ev) => {
      S.search = ev.target.value;
      const at = ev.target.selectionStart;
      renderRmmTabView(true);
      const inp = view.querySelector("#v56-rmm-tab-search");
      if (inp) { inp.focus(); inp.setSelectionRange(at, at); }
    });
    view.querySelectorAll("[data-rmm-flt]").forEach((b) => {
      b.addEventListener("click", () => { S.filter = b.getAttribute("data-rmm-flt") || "all"; renderRmmTabView(true); });
    });
    view.querySelectorAll(".v74-rmm-table tbody tr[data-aid]").forEach((r) => {
      r.addEventListener("click", () => { S.probeId = ""; S.truenasId = ""; S.selId = r.getAttribute("data-aid") || ""; renderRmmTabView(true); view.scrollTop = 0; });
    });
    view.querySelectorAll("[data-rmm-sort]").forEach((th) => {
      th.addEventListener("click", () => {
        const k = th.getAttribute("data-rmm-sort") === "icon" ? "type" : th.getAttribute("data-rmm-sort"); // the icon shows the type
        S.sort = S.sort.key === k ? { key: k, dir: -S.sort.dir } : { key: k, dir: k === "hostname" || k === "os" || k === "site" || k === "cust" || k === "ip" ? 1 : -1 };
        renderRmmTabView(true);
      });
    });
    view.querySelectorAll(".v74-rmm-table tbody tr[data-pid]").forEach((r) => {
      r.addEventListener("click", () => { S.selId = ""; S.truenasId = ""; S.probeId = r.getAttribute("data-pid") || ""; renderRmmTabView(true); view.scrollTop = 0; });
    });
    view.querySelectorAll(".v74-rmm-table tbody tr[data-tnid]").forEach((r) => {
      r.addEventListener("click", () => { S.selId = ""; S.probeId = ""; S.truenasDetail = null; S.truenasId = r.getAttribute("data-tnid") || ""; renderRmmTabView(true); view.scrollTop = 0; });
    });
    view.querySelectorAll(".v74-rmm-table [data-pxid]").forEach((r) => {
      r.addEventListener("click", (ev) => { ev.stopPropagation(); S.selId = ""; S.probeId = ""; S.truenasId = ""; S.proxmoxDetail = null; S.proxmoxId = r.dataset.pxid; renderRmmTabView(true); view.scrollTop = 0; });
    });
    view.querySelector("#rmm-add-proxmox")?.addEventListener("click", () => window.Z9RmmProxmoxPage.openAddModal(null));
    view.querySelector("#v65-rmm-add-truenas")?.addEventListener("click", () => window.Z9RmmTruenasPage?.openAddModal?.(null));
    view.querySelector("#v74-rmm-cols-btn")?.addEventListener("click", (ev) => { ev.stopPropagation(); S.colsOpen = !S.colsOpen; renderRmmTabView(true); });
    view.querySelector("#v74-rmm-cols-pop")?.addEventListener("click", (ev) => ev.stopPropagation());
    const saveCols = () => { try { localStorage.setItem(RMM_COLS_KEY, JSON.stringify(S.cols)); } catch (_) {} renderRmmTabView(true); };
    view.querySelectorAll("[data-rmm-col]").forEach((cb) => cb.addEventListener("change", () => {
      const k = cb.getAttribute("data-rmm-col");
      S.cols = cb.checked ? [...S.cols.filter((x) => x !== k), k] : S.cols.filter((x) => x !== k);
      saveCols();
    }));
    view.querySelector("#v74-rmm-cols-reset")?.addEventListener("click", () => { S.cols = RMM_COLS_DEFAULT.slice(); saveCols(); });
    wireBulk(view, sortedAgents.filter((a) => !a.revoked).map((a) => a.agent_id));
  }

  window.Z9RmmList = { listHtml, listedAgents, wireList };
})();
