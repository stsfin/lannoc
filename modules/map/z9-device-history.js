/* Z9 Control Center — The history of a device in its panel, and the words for a change (also for the CMDB). */
(() => {
  "use strict";

  const { t, esc, trMsg, fetchJson } = window.Z9Core;

  function fieldLabel(f) {
    const map = {
      ip: "IP",
      mac: "MAC",
      status: t("commonStatus", "Status"),
      ports: t("commonColPorts", "Ports"),
      firmware: t("cfgDriftFieldFirmware", "Firmware"),
      offline: t("evOffline", "OFFLINE"),
      critical_offline: t("evOffline", "OFFLINE"),
      online: t("evOnline", "ONLINE"),
      roam: t("evRoam", "ROAM"),
      new_mac: t("evNewMac", "NEW MAC"),
      service_down: t("evSvcDown", "SVC DOWN"),
      service_up: t("evOnline", "ONLINE"),
      wan_down: t("evWanDown", "WAN DOWN"),
      wan_up: t("evWanUp", "WAN UP"),
      name: t("commonAppsColName", "Name"),
      serial: t("epOverSerial", "Serial number"),
      item_id: "ID",
      cable_added: t("cmdbCableAdded", "Cable added"),
      cable_removed: t("cmdbCableRemoved", "Cable removed"),
      cable_moved: t("cmdbCableMoved", "Cable moved"),
      cable_book: t("cmdbCableNoted", "Cable details"),
      mounted: t("cmdbInRack", "In the rack"),
      unmounted: t("cmdbOutOfRack", "Out of the rack"),
      change: t("cmdbChange", "Change record"),
      ticket: t("mobDevTktFor", "Ticket"),
      incident: t("mobKindInc", "Incident"),
      item_added: t("cmdbItemAdded", "Item created"),
      need_added: t("cmdbNeedAdded", "Dependency added"),
      need_removed: t("cmdbNeedRemoved", "Dependency removed"),
      stage: t("cmdbStage", "Lifecycle stage"),
      purchase: t("itamCard", "Purchase and handover"),
      handed_out: t("itamOut", "Handed out"),
      returned: t("itamBack", "Returned"),
      owner: t("cmdbOwner", "Owner"),
      technical: t("cmdbTechnical", "Technical contact"),
      team: t("cmdbTeam", "Team"),
      notes: t("commonProbeNotes", "Notes"),
      specs: t("cmdbSpecs", "Technical specifications"),
      config: t("navConfig", "Configuration"),
    };
    return map[f] || f;
  }

  // What happened, in one line. name: the cable or the device in the rack that it was about.
  // The lifecycle stages of an item in the CMDB.
  const STAGES = () => ({
    planned: t("changeLogPlanned", "Planned"), ordered: t("cmdbStOrdered", "Ordered"), stock: t("cmdbStStock", "In storage"), in_use: t("cmdbStInUse", "In use"),
    repair: t("cmdbStRepair", "In repair"), retired: t("cmdbStRetired", "Retired"), disposed: t("cmdbStDisposed", "Disposed of"),
  });

  function detail(e) {
    const word = (v) => (e.field === "stage" ? STAGES()[v] || v : e.field === "status" ? (v === "online" ? t("onlineWord", "Online") : v === "offline" ? t("offlineWord", "Offline") : v)
      : String(v || "").replace(" ⇄", ` (${t("rackDesRearOpt", "Rear")})`)); // what the server writes for the rear of a rack
    const change = e.from && e.to ? `${word(e.from)} → ${word(e.to)}` : trMsg(word(e.to || e.from));
    return [e.name, e.rack, change].filter(Boolean).join(" · ");
  }

  async function mountInspectorHistory() {
    const insp = document.getElementById("insp-body") || document.getElementById("inspector-body") || document.getElementById("inspector");
    if (!insp) return;
    const node = window.Z9App?.getSelectedNode?.();
    if (!node || insp.querySelector("#v26-dev-history-box")) return;

    const box = document.createElement("div");
    box.id = "v26-dev-history-box";
    box.className = "v24-card";
    box.style.marginTop = "10px";
    box.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🕒 ${esc(t("devHistHistoryTitle", "Device Change History"))}</h3>
      </div>
      <div id="v26-dev-history-body" class="hint">${esc(t("commonLoading", "Loading…"))}</div>
    `;
    insp.appendChild(box);

    const body = box.querySelector("#v26-dev-history-body");
    try {
      const j = await fetchJson(`/api/v26/device-history?nodeId=${encodeURIComponent(node.id)}`);
      const rows = (j.entries || []).slice(0, 15).map((e) => {
        const dt = (window.Z9I18n?.formatTs?.(e.ts) ?? String(e.ts || "").replace("T", " ").slice(0, 16));
        return `<tr><td style="white-space:nowrap;font-size:11px;opacity:0.8">${esc(dt)}</td><td><span class="v24-pill" style="font-size:10px">${esc(fieldLabel(e.field))}</span></td><td style="font-size:11px">${esc(detail(e))}</td></tr>`;
      }).join("");
      body.innerHTML = rows
        ? `<table class="v24-table"><tbody>${rows}</tbody></table>`
        : `<div class="hint">${esc(t("devHistNoHistory", "No IP, MAC, port, firmware, or status changes recorded yet for this device."))}</div>`;
    } catch (err) {
      body.textContent = `⚠ ${err.message}`;
    }
  }

  window.Z9DeviceHistory = { STAGES, label: fieldLabel, detail };

  function drawAgain() {
    document.getElementById("v26-dev-history-box")?.remove();
    mountInspectorHistory();
  }

  function boot() {
    const insp = document.getElementById("insp-body") || document.getElementById("inspector-body") || document.getElementById("inspector");
    if (insp && !insp.dataset.v26Obs) {
      insp.dataset.v26Obs = "1";
      new MutationObserver(() => mountInspectorHistory()).observe(insp, { childList: true, subtree: false });
    }
    window.addEventListener("z9:signed-in", drawAgain);
    window.addEventListener("z9:langchange", drawAgain);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 550));
  else setTimeout(boot, 550);
})();
