/* Z9 Control Center — The history of a device in its panel. */
(() => {
  "use strict";

  const { t, esc, trMsg, fetchJson } = window.LanMapCore;

  function fieldLabel(f) {
    const map = {
      ip: "IP",
      mac: "MAC",
      status: t("v24ColStatus", "Status"),
      ports: t("v24ColPorts", "Ports"),
      firmware: t("v26FieldFirmware", "Firmware"),
      offline: t("evOffline", "OFFLINE"),
      critical_offline: t("evOffline", "OFFLINE"),
      online: t("evOnline", "ONLINE"),
      roam: t("evRoam", "ROAM"),
      new_mac: t("evNewMac", "NEW MAC"),
      service_down: t("evSvcDown", "SVC DOWN"),
      service_up: t("evOnline", "ONLINE"),
      wan_down: t("evWanDown", "WAN DOWN"),
      wan_up: t("evWanUp", "WAN UP"),
    };
    return map[f] || f;
  }

  async function mountInspectorHistory() {
    const insp = document.getElementById("insp-body") || document.getElementById("inspector-body") || document.getElementById("inspector");
    if (!insp) return;
    const node = window.LanMapApp?.getSelectedNode?.();
    if (!node || insp.querySelector("#v26-dev-history-box")) return;

    const box = document.createElement("div");
    box.id = "v26-dev-history-box";
    box.className = "v24-card";
    box.style.marginTop = "10px";
    box.innerHTML = `
      <div class="v24-head" style="margin-bottom:6px">
        <h3>🕒 ${esc(t("v26DevHistoryTitle", "Device Change History"))}</h3>
      </div>
      <div id="v26-dev-history-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    insp.appendChild(box);

    const body = box.querySelector("#v26-dev-history-body");
    try {
      const j = await fetchJson(`/api/v26/device-history?nodeId=${encodeURIComponent(node.id)}`);
      const rows = (j.entries || []).slice(0, 15).map((e) => {
        const dt = (window.LanMapI18n?.formatTs?.(e.ts) ?? String(e.ts || "").replace("T", " ").slice(0, 16));
        const word = (v) => (e.field !== "status" ? v : v === "online" ? t("onlineWord", "Online") : v === "offline" ? t("offlineWord", "Offline") : v);
        const detail = e.from ? `${word(e.from)} → ${word(e.to)}` : trMsg(e.to);
        return `<tr><td style="white-space:nowrap;font-size:11px;opacity:0.8">${esc(dt)}</td><td><span class="v24-pill" style="font-size:10px">${esc(fieldLabel(e.field))}</span></td><td style="font-size:11px">${esc(detail)}</td></tr>`;
      }).join("");
      body.innerHTML = rows
        ? `<table class="v24-table"><tbody>${rows}</tbody></table>`
        : `<div class="hint">${esc(t("v26NoDevHistory", "No IP, MAC, port, firmware, or status changes recorded yet for this device."))}</div>`;
    } catch (err) {
      body.textContent = `⚠ ${err.message}`;
    }
  }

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
    window.addEventListener("lanmap:signed-in", drawAgain);
    window.addEventListener("lanmap:langchange", drawAgain);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 550));
  else setTimeout(boot, 550);
})();
