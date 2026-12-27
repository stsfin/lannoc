/* Z9 Control Center — A tab of the window "Deep Control": USB drives allowed or blocked on an endpoint, and its role as server or workstation. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, rmmHeaders, fetchJson, postJson, press } = window.LanMapCore;
  const { addTab, agentOf, chosen, agentSelect, statusLine, refreshSelects, runOnAgent, roleName } = window.LanMapDeepControl;

  const usbText = (mode, until) => (mode === "removable_blocked" ? t("dcUsbBlocked", "blocked")
          : mode === "all_usb_disabled_server" ? t("dcUsbAllOff", "all USB ports are off")
            : mode === "temp_30m_grant" && until ? t("dcUsbUntil", "allowed until {time}", { time: window.LanNocEpTools.when(until) })
              : t("dcUsbAllow", "allowed"));

  function render(box) {
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("shield", 14)} ${esc(t("v59UsbTitle", "USB & Removable Media Guard + Server Role Control"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              ${agentSelect("v59-usb-agent")}
              <select id="v59-usb-role">
                <option value="server">${esc(t("v74DcRoleSetServer", "Set Role: Server (Manual Lock)"))}</option>
                <option value="workstation">${esc(t("v74DcRoleSetWorkstation", "Set Role: Workstation (Manual Lock)"))}</option>
                <option value="auto">${esc(t("v74DcRoleAuto", "Role: Auto-Detect"))}</option>
              </select>
              <button type="button" class="btn xs" id="v59-usb-setrole">${esc(t("v74DcApplyRole", "Apply Role"))}</button>
            </div>
            <div id="v59-usb-now" style="font-size:12.5px;font-weight:600"></div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn xs primary" data-usb-act="disable_removable">${esc(t("v74DcUsbDisableRemovable", "Disable USB Removable Storage"))}</button>
              <button type="button" class="btn xs" data-usb-act="grant_temp_30m">${esc(t("v74DcUsbGrantTemp", "Grant Temp USB Access (30 min)"))}</button>
              <button type="button" class="btn xs" data-usb-act="enable_removable">${esc(t("v74DcUsbReEnable", "Re-Enable USB Storage"))}</button>
            </div>
            <div style="padding:10px;border:1px solid rgba(239,68,68,.5);border-radius:8px;background:rgba(239,68,68,.07);display:flex;flex-direction:column;gap:6px">
              <strong style="font-size:12px;color:var(--red)">${esc(t("v74DcUsbFullTitle", "Server-Only Full USB Port Disable (Includes HID)"))}</strong>
              <label style="display:flex;align-items:center;gap:6px;font-size:11.5px;cursor:pointer">
                <input type="checkbox" id="v59-usb-hid-chk" />
                <span>${esc(t("v74DcUsbHidConfirm", "I confirm this endpoint is a Server and disabling all USB ports will lock out local USB keyboards/mice."))}</span>
              </label>
              <div><button type="button" class="btn xs" id="v59-usb-full-off" style="color:var(--red);border-color:var(--red)">${esc(t("v74DcUsbDisableAll", "Disable ALL USB Ports (Server Only)"))}</button></div>
            </div>
            ${statusLine}
          </div>
    `;
    const showUsb = async () => {
      const line = box.querySelector("#v59-usb-now"), id = chosen();
      line.textContent = "";
      if (!id) return;
      box.querySelector("#v59-usb-role").value = agentOf(id)?.device_role === "server" ? "server" : "workstation";
      let text;
      try {
        const d = await fetchJson(`/api/v59/usb/policy?agent_id=${encodeURIComponent(id)}`, { headers: rmmHeaders() });
        text = t("dcUsbNow", "USB drives now: {state}", { state: usbText(d.policy?.mode, d.policy?.temp_grant_expires_at) })
          + (d.pending ? ` · ${t("v68OpWaiting", "Queued: waiting for the endpoint to pick it up…")}` : "");
      } catch (e) { text = `⚠️ ${trMsg(e.message)}`; }
      if (id === chosen()) line.textContent = text;
    };
    showUsb();
    // The confirmation for all USB ports holds for one endpoint only.
    box.agentChanged = () => { box.querySelector("#v59-usb-hid-chk").checked = false; showUsb(); };
    press(box.querySelector("#v59-usb-setrole"), async () => {
      const id = chosen();
      const r = await postJson("/api/v59/agent/role", { agent_id: id, role: box.querySelector("#v59-usb-role").value, locked: true });
      const own = agentOf(id);
      if (own) own.device_role = r.device_role;
      refreshSelects();
      showUsb();
      toast(`${t("v87Done", "Done.")} ${roleName(r.device_role)}`, "ok");
    });
    const act = async (btn, body) => {
      await runOnAgent(box, "/api/v59/usb/policy", { agent_id: chosen(), ...body }, btn.textContent.trim());
      showUsb();
    };
    box.querySelectorAll("[data-usb-act]").forEach((b) => b.addEventListener("click", () => act(b, { action: b.dataset.usbAct })));
    box.querySelector("#v59-usb-full-off").addEventListener("click", (ev) => act(ev.currentTarget, { action: "disable_all_usb_server", confirm_hid_lockout: box.querySelector("#v59-usb-hid-chk").checked }));
  }

  addTab("usb", () => t("v74DcTabUsb", "USB Guard"), render);
})();
