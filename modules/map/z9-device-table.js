/* Z9 Control Center — The Device Table tab: its columns, search, sorting and buttons. */
(() => {
  "use strict";

  const { esc } = window.LanMapCore;
  const P = window.LanMapPage;
  const {
    S, openPhotoLightbox, canvasWrap, rssiMeta, applyTransform, getNode, isZigbeeChildNode, getNodeProtocolKind,
    getNodeOnlineState, iconHtml, matchesFilter, getServiceLinks, render, renderInspector,
  } = P;

  // Devices table columns: the location columns (site, building, room, floor) and a column chooser like the
  // RMM endpoint list's. Choices are kept per browser; columns added later appear once (DEV_COLS_SEEN_KEY).
  const DEV_COLS_KEY = "lanmap_dev_cols_v1";
  const DEV_COLS_SEEN_KEY = "lanmap_dev_cols_seen_v1";
  const DEV_COLS = [
    ["customer", "v75Customer", "Customer"], ["site", "v76DevColSite", "Site"], ["building", "v76DevColBuilding", "Building"], ["room", "v76DevColRoom", "Room"],
    ["floor", "v76DevColFloor", "Floor / Level"], ["ips", "v76DevColIps", "IP Address(es)"], ["mac", "v76DevColMac", "MAC"],
    ["uplink", "v76DevColUplink", "Uplink / Connection"], ["status", "v76DevColStatus", "Status"], ["quick", "v76DevColQuick", "Quick Access"],
  ];
  const DEV_COLS_DEFAULT = DEV_COLS.map(c => c[0]);
  let devCols = (() => {
    let cols = null;
    try { const v = JSON.parse(localStorage.getItem(DEV_COLS_KEY) || "null"); if (Array.isArray(v)) cols = v; } catch {}
    if (!cols) return DEV_COLS_DEFAULT.slice();
    let seen = null;
    try { const v = JSON.parse(localStorage.getItem(DEV_COLS_SEEN_KEY) || "null"); if (Array.isArray(v)) seen = v; } catch {}
    const added = DEV_COLS_DEFAULT.filter(k => !(seen || []).includes(k) && !cols.includes(k));
    if (added.length) cols = cols.concat(added);
    try { localStorage.setItem(DEV_COLS_SEEN_KEY, JSON.stringify(DEV_COLS_DEFAULT)); localStorage.setItem(DEV_COLS_KEY, JSON.stringify(cols)); } catch {}
    return cols;
  })();
  let devSort = { key: "", dir: 1 };
  // Devices page search: only filters this table (the top bar's search covers the whole app).
  let devSearch = "";
  document.addEventListener("input", (e) => {
    if (e.target?.id !== "dev-search") return;
    devSearch = String(e.target.value || "").trim().toLowerCase();
    renderTable();
  });
  const devSearchText = (n) => [n.label, n.hostname, n.type, n.vendor, n.model, n.mac, n.site, n.building, n.room, n.floor, n.vlan,
    ...(n.ips || []), ...(n.ipv6 || []), ...(n.ipv6Found || []), devCustomer(n).name].map(v => String(v || "")).join(" ").toLowerCase();
  let devColsOpen = false;
  const devColLabel = (c) => window.LanMapI18n?.t?.(`ui.${c[1]}`, c[2]) || c[2];

  function renderDevColsBar() {
    const bar = document.getElementById("dev-cols-bar");
    if (!bar) return;
    const t = (k, fb) => window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb;
    const shown = new Set(devCols);
    bar.innerHTML = `<div style="position:relative">
      <button type="button" class="btn xs" id="dev-cols-btn" aria-expanded="${devColsOpen}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("layers", 12) : ""} ${esc(t("v74RmmCols", "Columns"))}</button>
      ${devColsOpen ? `<div style="position:absolute;right:0;top:calc(100% + 4px);z-index:20;background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:8px 10px;display:flex;flex-direction:column;gap:4px;min-width:190px;box-shadow:var(--card-shadow)">
        ${DEV_COLS.map(c => `<label class="check-row" style="margin:0"><input type="checkbox" data-dev-col="${c[0]}" ${shown.has(c[0]) ? "checked" : ""} /> ${esc(devColLabel(c))}</label>`).join("")}
        <button type="button" class="btn xs" id="dev-cols-reset" style="margin-top:4px">${esc(t("v74RmmColsReset", "Default columns"))}</button>
      </div>` : ""}
    </div>`;
    const save = () => { try { localStorage.setItem(DEV_COLS_KEY, JSON.stringify(devCols)); } catch {} renderTable(); };
    bar.querySelector("#dev-cols-btn").addEventListener("click", (e) => { e.stopPropagation(); devColsOpen = !devColsOpen; renderDevColsBar(); });
    bar.querySelectorAll("[data-dev-col]").forEach(cb => cb.addEventListener("change", () => {
      const k = cb.dataset.devCol;
      devCols = cb.checked ? [...new Set([...devCols, k])] : devCols.filter(x => x !== k);
      save();
    }));
    bar.querySelector("#dev-cols-reset")?.addEventListener("click", () => { devCols = DEV_COLS_DEFAULT.slice(); save(); });
  }
  document.addEventListener("click", (e) => {
    if (devColsOpen && !e.target.closest?.("#dev-cols-bar")) { devColsOpen = false; renderDevColsBar(); }
  });

  // A device's customer: set in Edit Device, otherwise the customer of the RMM endpoint with the same IP.
  function devCustomer(n) {
    const C = window.LanMapCustomers;
    if (!C) return { name: n.customer || "", fromRmm: false };
    if (!C.loaded()) C.list().then(() => { if (S.activeTab === "table") renderTable(); });
    if (n.customerId) return { name: C.nameFor(n.customerId) || n.customer || "", fromRmm: false };
    const r = C.forIps(n.ips);
    return { name: r, fromRmm: Boolean(r) };
  }

  function renderTable() {
    const tbody = document.getElementById("table-body");
    if (!tbody) return;
    const shownCols = DEV_COLS.filter(c => devCols.includes(c[0]));
    const thead = document.getElementById("table-head");
    if (thead) {
      const head = [["label", "v76DevColDevice", "Device"], ...shownCols];
      thead.innerHTML = `<tr>${head.map(c => {
        const sortable = !["quick"].includes(c[0]);
        return `<th ${sortable ? `data-dev-sort="${c[0]}" style="cursor:pointer;user-select:none;white-space:nowrap"` : ""}>${esc(devColLabel(c))}${devSort.key === c[0] ? (devSort.dir > 0 ? " ▲" : " ▼") : ""}</th>`;
      }).join("")}</tr>`;
      thead.querySelectorAll("[data-dev-sort]").forEach(th => th.addEventListener("click", () => {
        const k = th.dataset.devSort;
        devSort = devSort.key === k ? { key: k, dir: -devSort.dir } : { key: k, dir: 1 };
        renderTable();
      }));
    }
    renderDevColsBar();
    const sortText = (n, k) => {
      if (k === "label") return String(n.label || "");
      if (k === "ips") return (n.ips || []).join(",") || window.LanMapCore.nodeIp(n);
      if (k === "status") { const st = getNodeOnlineState(n); return st === true ? "0" : st === false ? "2" : "1"; }
      if (k === "uplink") { const up = S.data.links.find(l => l.to === n.id); return up ? String(getNode(up.from)?.label || "") : ""; }
      if (k === "customer") return devCustomer(n).name;
      return String(n[k] || "");
    };
    const srch = document.getElementById("dev-search");
    if (srch) srch.placeholder = window.LanMapI18n?.t?.("ui.v76DevSearchPh", "Search devices: name, IP, MAC, site, customer…") || srch.placeholder;
    const words = devSearch ? devSearch.split(/\s+/).filter(Boolean) : [];
    const rows = S.data.nodes.filter(matchesFilter).filter(n => { if (!words.length) return true; const s = devSearchText(n); return words.every(w => s.includes(w)); }).sort((a, b) => {
      if (devSort.key) {
        const va = sortText(a, devSort.key), vb = sortText(b, devSort.key);
        if (!va !== !vb) return va ? -1 : 1; // empty values last, whichever direction
        const c = va.localeCompare(vb, undefined, { numeric: true, sensitivity: "base" }) * devSort.dir;
        if (c) return c;
      } else {
        const ra = a.room || "zzz", rb = b.room || "zzz";
        if (ra !== rb) return ra.localeCompare(rb);
      }
      return String(a.label || "").localeCompare(String(b.label || ""));
    });
    tbody.innerHTML = rows.map(n => {
      const up = S.data.links.find(l => l.to === n.id);
      const upNode = up ? getNode(up.from) : null;
      const svcs = getServiceLinks(n);
      const onlineState = getNodeOnlineState(n);
      const onlineTxt = window.LanMapI18n?.t?.("ui.online", "Online") || "Online";
      const offlineTxt = window.LanMapI18n?.t?.("ui.offline", "Offline") || "Offline";
      const layer2Txt = window.LanMapI18n?.t?.("ui.layer2", "Layer 2") || "Layer 2";
      const statusHtml = typeof onlineState === "boolean"
        ? `<span class="status-pill" style="color:${onlineState ? 'var(--green)' : 'var(--red)'}"><span style="width:7px;height:7px;border-radius:50%;background:${onlineState ? '#22c55e' : '#ef4444'}"></span>${onlineState ? onlineTxt : offlineTxt}</span>`
        : `<span class="status-pill" style="color:var(--muted)">${layer2Txt}</span>`;
      const svcHtml = svcs.urls.slice(0, 2).map(u =>
        `<a class="svc-btn" style="padding:2px 7px;font-size:11px" href="${esc(window.LanMapCore?.safeHttpUrl?.(u.href) || u.href)}" target="_blank" rel="noopener">${u.icon} ${esc(u.label)}</a>`
      ).join(" ");
      const rm = (onlineState !== false && n.wifi && typeof n.wifi.rssi === "number") ? rssiMeta(n.wifi.rssi) : null;
      const wifiPill = rm ? `<span style="margin-left:5px;font-size:11px;font-weight:600;color:${rm.textColor}">${esc([n.wifi.band, n.wifi.rssi + ' dBm'].filter(Boolean).join(' · '))}</span>` : "";
      const safePhoto = typeof n.photo === "string" &&
        (/^\/api\/images\/[a-zA-Z0-9._-]+$/.test(n.photo.trim()) ||
         /^data:image\/(?:jpeg|png|webp|gif);base64,[A-Za-z0-9+/=\s]+$/i.test(n.photo.trim()));
      const photoBtnHtml = safePhoto
        ? `<button type="button" class="btn xs table-photo-btn" data-nid="${esc(n.id)}" title="View hardware photo">📷</button>`
        : "";
      const rmmAgents = Array.isArray(window._rmmAgentsCache) ? window._rmmAgentsCache : [];
      const nIps = new Set([...(n.ips || []), n.ip].filter(Boolean).map((x) => String(x).trim()));
      const nLbl = String(n.label || n.hostname || "").trim().toLowerCase();
      const active = rmmAgents.filter((a) => a && !a.revoked);
      const matchedRmm = active.find((a) => String(a.linked_topology_node_id || "") === String(n.id))
        || active.find((a) => nIps.has(String(a.ip || "").trim()) || nIps.has(String(a.source_ip || "").trim())
          || (nLbl && nLbl === String(a.hostname || "").trim().toLowerCase()));
      const rmmBtnHtml = matchedRmm
        ? `<button type="button" class="btn xs table-rmm-btn" data-aid="${esc(matchedRmm.agent_id)}" style="padding:1px 6px;font-size:10.5px;border-color:var(--accent,#0ea5e9);color:var(--accent,#0ea5e9)" title="Open in RMM">RMM ↗</button>`
        : "";
      return `<tr class="${onlineState === false ? "row-offline" : ""}" data-nid="${esc(n.id)}">
        <td><div style="display:flex;align-items:center;gap:6px;font-weight:600">${iconHtml(n, 15)}<span>${esc(n.label)}</span>${photoBtnHtml}${rmmBtnHtml}</div><div style="font-size:11px;color:var(--muted);margin-left:21px">${esc(n.vendor || "")}</div></td>
        ${shownCols.map(c => {
          switch (c[0]) {
            case "customer": { const c = devCustomer(n); return `<td${c.fromRmm ? ` title="${esc(window.LanMapI18n?.t?.("ui.v76CustFromRmm", "from the RMM endpoint") || "from the RMM endpoint")}"` : ""}>${esc(c.name || "—")}${c.fromRmm ? ` <span class="hint" style="font-size:10.5px">(RMM)</span>` : ""}</td>`; }
            case "site": case "building": case "room": case "floor": return `<td>${esc(String(n[c[0]] || "").trim() || "—")}</td>`;
            case "ips": return `<td style="font-family:ui-monospace,Consolas,monospace">${esc((n.ips || []).join(", ") || window.LanMapCore.nodeIp(n) || "—")}</td>`;
            case "mac": return `<td style="font-family:ui-monospace,Consolas,monospace;color:var(--muted)">${esc(n.mac || "—")}</td>`;
            case "uplink": return `<td>${upNode ? `${esc(upNode.label)} <span style="color:var(--muted)">(${esc(up.label || up.type)})</span>${wifiPill}` : "—"}</td>`;
            case "status": return `<td>${statusHtml}</td>`;
            case "quick": return `<td class="svc-cell">${svcHtml || '<span style="color:var(--muted)">—</span>'}</td>`;
            default: return "<td></td>";
          }
        }).join("")}
      </tr>`;
    }).join("");

    tbody.querySelectorAll(".svc-cell a").forEach(a => {
      a.addEventListener("click", (e) => e.stopPropagation());
    });
    tbody.querySelectorAll(".table-rmm-btn").forEach(btn => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const aid = btn.dataset.aid;
        if (aid) window._rmmSelectAgentId = aid;
        document.getElementById("tab-rmm")?.click();
      });
    });
    tbody.querySelectorAll(".table-photo-btn").forEach(btn => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const target = getNode(btn.dataset.nid);
        if (target && target.photo) {
          openPhotoLightbox(target.photo, target.label, target.vendor || "");
        }
      });
    });
    tbody.querySelectorAll("tr").forEach(tr => {
      tr.addEventListener("click", () => {
        const nid = tr.dataset.nid;
        const target = getNode(nid);
        window.LanMapMultiSelect.clear(true);
        S.selected = { kind: "node", id: nid };
        P.switchTab("map", { focusNodeId: nid });
        if (target && isZigbeeChildNode(target) && !S.showZigbeeInline && S.protocolSubMap !== getNodeProtocolKind(target)) {
          S.protocolSubMap = getNodeProtocolKind(target); // otherwise the view centred on a spot where nothing is drawn
        }
        if (target) {
          const rect = canvasWrap.getBoundingClientRect();
          S.view.x = rect.width / 2 - target.x * S.view.scale;
          S.view.y = rect.height / 2 - target.y * S.view.scale;
          applyTransform();
        }
        render();
        renderInspector();
      });
    });
  }

  Object.assign(P, { renderTable });
})();
