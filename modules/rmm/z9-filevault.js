/* Z9 Control Center — A tab of the window "Deep Control": FileVault, SIP, Gatekeeper, firewall and MDM of the Macs, and their recovery keys. */
(() => {
  "use strict";

  const { t, esc, ico, rmmHeaders, fetchJson, postJson, postConfirmed, errorFrom, press } = window.Z9Core;
  const { addTab, agentOf } = window.Z9DeepControl;

  // Not reported is neither on nor off.
  const flag = (name, on, off = "warn") => `<span class="badge ${on === true ? "ok" : on === false ? off : ""}">${esc(name)} ${esc(on === true ? t("filevaultOn", "ON") : on === false ? t("portalDcOff", "OFF") : t("unknown", "Unknown"))}</span>`;

  const KEY = /^[A-Z0-9]{4}(-[A-Z0-9]{4}){5}$/;

  // How far a FileVault that Z9 turns on is.
  function planText(m) {
    const { state, error } = m.plan || {};
    return state === "sent" ? `${t("fvTurnOn", "Turn on FileVault")}: ${t("commonCmdStQueued", "queued")}` : state === "waiting" ? t("fvWaiting", "Waiting for the user to sign in") : state === "collecting" ? t("fvCollecting", "Waiting for the recovery key")
      : state === "missed" ? t("fvMissed", "The recovery key could not be collected. Enter it by hand.") : state === "failed" ? `❌ ${error || t("rmmWordCmdStFailed", "failed")}` : "";
  }

  function buttons(m) {
    const btn = (what, text) => `<button type="button" class="btn xs" data-fv="${what}" data-aid="${esc(m.agent_id)}">${esc(text)}</button>`;
    const planned = ["sent", "waiting"].includes(m.plan?.state);
    return [
      m.filevault_enabled === false && !planned ? btn("on", t("fvTurnOn", "Turn on FileVault")) : "",
      planned ? btn("cancel", t("cancelBtn", "Cancel")) : "",
      m.filevault_enabled ? btn("key", t("fvEnterKey", "Enter recovery key")) : "",
      m.has_escrow_key ? btn("reveal", t("filevaultRevealPrk", "Reveal PRK ({hint})", { hint: m.key_hint ?? "" })) : "",
    ].join("");
  }

  async function act(what, agentId, again) {
    const API = "/api/v59/macos/filevault/", host = agentOf(agentId)?.hostname || agentId;
    if (what === "on" || what === "cancel") {
      const on = what === "on", name = on ? t("fvTurnOn", "Turn on FileVault") : t("cancelBtn", "Cancel");
      if (on && !(await window.Z9UI.confirm(`${host}: ${t("fvTurnOnAsk", "macOS asks the user for their password at the next sign-in, and then encrypts the disk. Z9 stores the recovery key.")}`))) return;
      if (await postConfirmed(`${API}enable`, { agent_id: agentId, on }, `${name}: ${host}`)) await again();
    } else if (what === "key") {
      const typed = await window.Z9UI.prompt(t("fvEnterAsk", "macOS doesn't show the key of a Mac that is already encrypted. Enter the key here, and Z9 stores it encrypted."), "", { title: `${t("fvEnterKey", "Enter recovery key")}: ${host}`, placeholder: "ABCD-1234-ABCD-1234-ABCD-1234" });
      if (typed == null) return;
      const key = typed.trim().toUpperCase();
      if (!KEY.test(key)) throw errorFrom({ error_key: "fvErrFormat", error: "A recovery key has six groups of four letters and digits, joined with hyphens." }, 400);
      await postJson(`${API}escrow`, { agent_id: agentId, recovery_key: key });
      await again();
    } else {
      const r = await postConfirmed(`${API}reveal`, { agent_id: agentId, reason: "RMM Console Reveal" }, "FileVault");
      if (r) window.Z9UI.alert(`FileVault PRK (${host}):\n${r.recovery_key}`);
    }
  }

  async function render(box) {
    const post = await fetchJson("/api/v59/macos/posture", { headers: rmmHeaders() });
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("key", 14)} ${esc(t("filevaultMacTitle", "macOS FileVault Escrow & SIP / Gatekeeper / MDM Posture"))}</h4>
            ${(post.items || []).map((m) => `
              <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px">
                <div>
                  <b>${esc(m.hostname || m.agent_id)}</b> ·
                  ${flag("FileVault:", m.filevault_enabled, "err")}
                  ${flag("SIP:", m.sip_enabled)}
                  ${flag("Gatekeeper:", m.gatekeeper_enabled)}
                  ${flag(t("filevaultFirewall", "Firewall:"), m.firewall_enabled)}
                  ${m.mdm_enrolled && m.mdm_vendor ? `<span class="badge ok">MDM: ${esc(m.mdm_vendor)}</span>` : flag("MDM:", m.mdm_enrolled, "")}
                  ${planText(m) ? `<div class="hint" style="margin:4px 0 0;font-size:11.5px">${esc(planText(m))}</div>` : ""}
                </div>
                <div style="display:flex;gap:6px;flex-wrap:wrap">${buttons(m)}</div>
              </div>
            `).join("") || `<div class="hint">${esc(t("dcNoMacs", "No Mac has the agent yet."))}</div>`}
          </div>
    `;
    box.querySelectorAll("[data-fv]").forEach((b) => press(b, () => act(b.dataset.fv, b.dataset.aid, () => render(box))));
  }

  addTab("macos", () => "macOS FileVault", render);
})();
