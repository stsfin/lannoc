/* Z9 Control Center — A tab of the window "Deep Control": USB drives allowed or blocked on an endpoint. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, rmmHeaders, fetchJson } = window.Z9Core;
  const { addTab, chosen, agentSelect, statusLine, runOnAgent } = window.Z9DeepControl;

  const usbText = (mode, until) => (mode === "removable_blocked" ? t("dcUsbBlocked", "blocked")
          : mode === "all_usb_disabled_server" ? t("dcUsbAllOff", "all USB ports are off")
            : mode === "temp_30m_grant" && until ? t("dcUsbUntil", "allowed until {time}", { time: window.Z9EpTools.when(until) })
              : t("dcUsbAllow", "allowed"));

  const shown = (d) => [d.product || "USB", d.vid ? `${d.vid}:${d.pid}` : "", d.serial].filter(Boolean).join(" · ");

  function logHtml(d) {
    if (!d.log?.on && !d.events?.length) return "";
    const said = { attached: t("usbLogIn", "plugged in"), detached: t("usbLogOut", "taken out"), blocked: t("usbLogBlocked", "refused") };
    const events = (d.events || []).map((e) => `<div>${esc(window.Z9EpTools.when(e.ts))} · <b>${esc(said[e.action] || e.action)}</b> · ${esc(shown(e))}</div>`).join("");
    const now = (d.devices || []).map((x) => `<div>${ico(x.storage ? "save" : "plug", 12)} ${esc(shown(x))}</div>`).join("");
    return `${now ? `<div style="font-weight:600">${esc(t("usbLogNow", "Plugged in now"))}</div>${now}<div style="height:8px"></div>` : ""}
      ${events || `<div class="hint">${esc(t("usbLogNone", "Nothing has been plugged in or taken out yet."))}</div>`}`;
  }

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
            <label style="display:flex;align-items:center;gap:6px;font-size:12.5px;cursor:pointer">
              <input type="checkbox" id="z9-usb-log-on" />
              <span>${esc(t("usbLogSwitch", "Keep a log of USB devices"))}</span>
            </label>
            <div class="hint" style="font-size:11.5px">${esc(t("usbLogHint", "Z9 then notes which USB devices are plugged in and taken out, with name and serial number. Tell the people who use this computer."))}</div>
            <div id="z9-usb-log" style="font-size:12px;max-height:240px;overflow:auto"></div>
            ${statusLine}
          </div>
    `;
    const showUsb = async () => {
      const line = box.querySelector("#v59-usb-now"), id = chosen();
      const logOn = box.querySelector("#z9-usb-log-on"), log = box.querySelector("#z9-usb-log");
      line.textContent = "";
      log.innerHTML = "";
      logOn.checked = false;
      logOn.disabled = !id;
      if (!id) return;
      let text;
      try {
        const d = await fetchJson(`/api/v59/usb/policy?agent_id=${encodeURIComponent(id)}`, { headers: rmmHeaders() });
        if (id !== chosen()) return;
        logOn.checked = d.log?.on === true;
        log.innerHTML = logHtml(d);
        text = t("dcUsbNow", "USB drives now: {state}", { state: usbText(d.policy?.mode, d.policy?.temp_grant_expires_at) })
          + (d.pending ? ` · ${t("commonOpWaiting", "Queued: waiting for the endpoint to pick it up…")}` : "");
      } catch (e) { text = `⚠️ ${trMsg(e.message)}`; }
      if (id === chosen()) line.textContent = text;
    };
    showUsb();
    // The confirmation for all USB ports holds for one endpoint only.
    box.agentChanged = () => { box.querySelector("#v59-usb-hid-chk").checked = false; showUsb(); };
    box.querySelector("#z9-usb-log-on").addEventListener("change", async (ev) => {
      const line = box.querySelector("[data-dc-status]");
      let failed = "";
      try {
        await fetchJson("/api/v59/usb/log", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: chosen(), on: ev.target.checked }) });
      } catch (e) { failed = trMsg(e.message); }
      line.textContent = failed || t("commonDone", "Done.");
      line.style.color = failed ? "var(--danger)" : "";
      showUsb();
    });
    const act = async (btn, body) => {
      await runOnAgent(box, "/api/v59/usb/policy", { agent_id: chosen(), ...body }, btn.textContent.trim());
      showUsb();
    };
    box.querySelectorAll("[data-usb-act]").forEach((b) => b.addEventListener("click", () => act(b, { action: b.dataset.usbAct })));
    box.querySelector("#v59-usb-full-off").addEventListener("click", (ev) => act(ev.currentTarget, { action: "disable_all_usb_server", confirm_hid_lockout: box.querySelector("#v59-usb-hid-chk").checked }));
  }

  addTab("usb", () => t("usbTabUsb", "USB Guard"), render);
})();
