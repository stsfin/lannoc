/* Z9 Control Center — The settings card for the fresh confirmation before risky actions: which methods count, which actions ask, and
 * the registered passkeys. */
(() => {
  "use strict";

  const { t, esc, ico, toast, authHeaders, fetchJson, postConfirmed, newSettingsCard, keepCard, drawCard, loadOrSay, press, askDelete } = window.Z9Core;
  const cardTitle = () => t("stepUpSetUpTitle", "RMM Destructive-Task Step-Up Confirmation & Passkeys / SSO");

  async function mountStepUpCard(fresh) {
    const card = newSettingsCard("settings-v60-stepup-card", "security");
    if (!card) return;
    const title = `${ico("key", 15)} ${esc(cardTitle())}`;
    const d = await loadOrSay(card, title, "/api/v60/stepup/policy", mountStepUpCard);
    if (!d) return;
    const p = d.policy || {}, acts = p.actions || {}, passkeys = p.passkeys || [];
    const actRow = (k, key, english) => `<label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-act-${k}" class="v60-su-act" data-act="${k}" ${acts[k] !== false ? "checked" : ""} /> ${esc(t(key, english))}</label>`;
    drawCard(card, `
        <div class="settings-card-head">
          <h2 style="display:inline-flex;align-items:center;gap:6px">${title}</h2>
          <span class="badge ok">${passkeys.length} ${esc(t("stepUpSetPasskeysBadge", "Passkey(s)"))}</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("stepUpSetUpDesc", "Destructive and risky RMM actions ask you to confirm again: with the Admin PIN, an SSO sign-in or a registered passkey, whichever is set up."))}</p>
        <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:12px">
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-pin" ${p.allow_pin !== false ? "checked" : ""} /> ${esc(t("stepUpSetPin", "PIN or password"))}</label>
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-sso" ${p.allow_sso !== false ? "checked" : ""} /> ${esc(t("stepUpSetSsoMethod", "Single Sign-On (SSO)"))}</label>
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-pk" ${p.allow_passkey !== false ? "checked" : ""} /> ${esc(t("stepUpSetPasskeyWebAuthn", "Hardware Passkey / YubiKey (WebAuthn)"))}</label>
        </div>
        <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;font-size:12px">
          <div style="font-weight:600;margin-bottom:5px">${esc(t("stepUpSetActionsLbl", "Actions that require confirmation"))}</div>
          <div style="display:flex;gap:10px;flex-wrap:wrap">
            ${actRow("rmm_commands", "stepUpSetActRmm", "Remote scripts, schedules & software policies")}
            ${actRow("secrets_and_laps", "stepUpSetActSecrets", "LAPS passwords, runbook secrets & Private CA")}
            ${actRow("dns_and_certs", "stepUpSetActDns", "DNS pushes & live ACME certificates")}
            ${actRow("switch_and_power", "stepUpSetActSwitch", "Switch port changes & power-cycle")}
            ${actRow("backups_and_restore", "stepUpSetActBackups", "Offsite backup restore")}
          </div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn primary xs" id="v60-su-save">${esc(t("commonSaveBtn", "Save"))}</button>
        </div>
        ${passkeys.length ? `<div style="display:flex;gap:6px;flex-wrap:wrap">${passkeys.map((pk) => `<span class="badge">${esc(pk.label)}${pk.public_key ? ` <span class="hint" style="font-size:10.5px">${esc(pk.rp_id || "")}</span>` : ` <span style="color:var(--danger,#ef4444);font-size:10.5px">(${esc(t("stepUpSetPkNeedsReReg", "remove and register again"))})</span>`} <button type="button" class="btn xs" data-pk-del="${esc(pk.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}" style="padding:0 4px;margin-left:4px">✕</button></span>`).join("")}</div>` : ""}
        <div class="hint" style="margin:2px 0 0;font-size:11px">${esc(t("stepUpSetPkHint", "A registered passkey or YubiKey can confirm Step-Up instead of the Admin PIN: touch the key when asked. It works on the address it was registered on, over HTTPS (or on localhost)."))}</div>
    `, fresh);
    press(card.querySelector("#v60-su-save"), async () => {
      const on = (sel) => card.querySelector(sel).checked;
      const actions = Object.fromEntries([...card.querySelectorAll(".v60-su-act")].map((cb) => [cb.dataset.act, cb.checked]));
      if (!(await postConfirmed("/api/v60/stepup/policy", { allow_pin: on("#v60-su-pin"), allow_sso: on("#v60-su-sso"), allow_passkey: on("#v60-su-pk"), actions }, cardTitle()))) return;
      toast(t("stepUpSetPolicySaved", "Step-Up confirmation policy saved"), "ok");
      await mountStepUpCard(true);
    });
    card.querySelectorAll("[data-pk-del]").forEach((b) => press(b, async () => {
      const label = passkeys.find((k) => k.id === b.dataset.pkDel)?.label || "";
      if (await askDelete(label) && await postConfirmed("/api/v60/stepup/passkeys/delete", { id: b.dataset.pkDel }, label)) await mountStepUpCard();
    }));
  }

  keepCard(mountStepUpCard);
})();
