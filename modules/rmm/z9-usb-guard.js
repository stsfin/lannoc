/* Z9 Control Center — A tab of the window "Deep Control": USB drives allowed or blocked on an endpoint. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, rmmHeaders, fetchJson } = window.Z9Core;
  const { addTab, chosen, agentSelect, statusLine, runOnAgent } = window.Z9DeepControl;

  const usbText = (mode, until) => (mode === "removable_blocked" ? t("dcUsbBlocked", "blocked")
          : mode === "all_usb_disabled_server" ? t("dcUsbAllOff", "all USB ports are off")
            : mode === "temp_30m_grant" && until ? t("dcUsbUntil", "allowed until {time}", { time: window.Z9EpTools.when(until) })
              : t("dcUsbAllow", "allowed"));

  function render(box) {
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("shield", 14)} ${esc(t("usbTitle", "USB & Removable Media Guard"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              ${agentSelect("v59-usb-agent")}
            </div>
            <div id="v59-usb-now" style="font-size:12.5px;font-weight:600"></div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn xs primary" data-usb-act="disable_removable">${esc(t("usbDisableRemovable", "Disable USB Removable Storage"))}</button>
              <button type="button" class="btn xs" data-usb-act="grant_temp_30m">${esc(t("usbGrantTemp", "Grant Temp USB Access (30 min)"))}</button>
              <button type="button" class="btn xs" data-usb-act="enable_removable">${esc(t("usbReEnable", "Re-Enable USB Storage"))}</button>
            </div>
            <div style="padding:10px;border:1px solid rgba(239,68,68,.5);border-radius:8px;background:rgba(239,68,68,.07);display:flex;flex-direction:column;gap:6px">
              <strong style="font-size:12px;color:var(--red)">${esc(t("usbFullTitle", "Server-Only Full USB Port Disable (Includes HID)"))}</strong>
              <label style="display:flex;align-items:center;gap:6px;font-size:11.5px;cursor:pointer">
                <input type="checkbox" id="v59-usb-hid-chk" />
                <span>${esc(t("usbHidConfirm", "I confirm this endpoint is a Server and disabling all USB ports will lock out local USB keyboards/mice."))}</span>
              </label>
              <div><button type="button" class="btn xs" id="v59-usb-full-off" style="color:var(--red);border-color:var(--red)">${esc(t("usbDisableAll", "Disable ALL USB Ports (Server Only)"))}</button></div>
            </div>
            ${statusLine}
          </div>
    `;
    const showUsb = async () => {
      const line = box.querySelector("#v59-usb-now"), id = chosen();
      line.textContent = "";
      if (!id) return;
      let text;
      try {
        const d = await fetchJson(`/api/v59/usb/policy?agent_id=${encodeURIComponent(id)}`, { headers: rmmHeaders() });
        text = t("dcUsbNow", "USB drives now: {state}", { state: usbText(d.policy?.mode, d.policy?.temp_grant_expires_at) })
          + (d.pending ? ` · ${t("commonOpWaiting", "Queued: waiting for the endpoint to pick it up…")}` : "");
      } catch (e) { text = `⚠️ ${trMsg(e.message)}`; }
      if (id === chosen()) line.textContent = text;
    };
    showUsb();
    // The confirmation for all USB ports holds for one endpoint only.
    box.agentChanged = () => { box.querySelector("#v59-usb-hid-chk").checked = false; showUsb(); };
    const act = async (btn, body) => {
      await runOnAgent(box, "/api/v59/usb/policy", { agent_id: chosen(), ...body }, btn.textContent.trim());
      showUsb();
    };
    box.querySelectorAll("[data-usb-act]").forEach((b) => b.addEventListener("click", () => act(b, { action: b.dataset.usbAct })));
    box.querySelector("#v59-usb-full-off").addEventListener("click", (ev) => act(ev.currentTarget, { action: "disable_all_usb_server", confirm_hid_lockout: box.querySelector("#v59-usb-hid-chk").checked }));
  }

  addTab("usb", () => t("usbTabUsb", "USB Guard"), render);
})();
