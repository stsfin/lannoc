/* Z9 Control Center — The settings card for the fresh confirmation before risky actions: which methods count, which actions ask, and
 * the registered passkeys. */
(() => {
  "use strict";

  const { t, esc, ico, toast, authHeaders, fetchJson, postConfirmed, newSettingsCard, keepCard, drawCard, loadOrSay, press, askDelete } = window.LanMapCore;
  const cardTitle = () => t("v60StepUpTitle", "RMM Destructive-Task Step-Up Confirmation & Passkeys / SSO");
  const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const unb64u = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), (c) => c.charCodeAt(0));

  // Creates a key in the browser or on the YubiKey. null: the user cancelled or ran out of time.
  async function createPasskey(label, passkeys) {
    const ch = await fetchJson("/api/v60/stepup/challenge", { headers: authHeaders() });
    const existing = passkeys.filter((pk) => pk.public_key && pk.rp_id === window.location.hostname);
    try {
      return await navigator.credentials.create({
            publicKey: {
              challenge: unb64u(ch.challenge),
              rp: { name: "Z9 Control Center", id: window.location.hostname },
              user: { id: crypto.getRandomValues(new Uint8Array(16)), name: "admin", displayName: label },
              // ES256 (YubiKeys, most passkeys), EdDSA, RS256 (Windows Hello)
              pubKeyCredParams: [{ alg: -7, type: "public-key" }, { alg: -8, type: "public-key" }, { alg: -257, type: "public-key" }],
              excludeCredentials: existing.map((pk) => ({ type: "public-key", id: unb64u(pk.credential_id) })),
              authenticatorSelection: { userVerification: "preferred", residentKey: "discouraged" },
              attestation: "none",
              timeout: 120000,
            },
      });
    } catch (e) {
      if (e.name === "NotAllowedError") return null;
      throw e;
    }
  }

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
          <span class="badge ok">${passkeys.length} ${esc(t("v60SuPasskeysBadge", "Passkey(s)"))}</span>
        </div>
        <p class="hint" style="margin:0">${esc(t("v60StepUpDesc", "Destructive and risky RMM actions ask you to confirm again: with the Admin PIN, an SSO sign-in or a registered passkey, whichever is set up."))}</p>
        <div style="display:flex;gap:12px;flex-wrap:wrap;font-size:12px">
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-pin" ${p.allow_pin !== false ? "checked" : ""} /> ${esc(t("v60SuAdminPin", "Admin PIN"))}</label>
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-sso" ${p.allow_sso !== false ? "checked" : ""} /> ${esc(t("v60SuSsoMethod", "Single Sign-On (SSO)"))}</label>
          <label style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="v60-su-pk" ${p.allow_passkey !== false ? "checked" : ""} /> ${esc(t("v60SuPasskeyWebAuthn", "Hardware Passkey / YubiKey (WebAuthn)"))}</label>
        </div>
        <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;font-size:12px">
          <div style="font-weight:600;margin-bottom:5px">${esc(t("v60SuActionsLbl", "Actions that require confirmation"))}</div>
          <div style="display:flex;gap:10px;flex-wrap:wrap">
            ${actRow("rmm_commands", "v60SuActRmm", "Remote scripts, schedules & software policies")}
            ${actRow("secrets_and_laps", "v60SuActSecrets", "LAPS passwords, runbook secrets & Private CA")}
            ${actRow("dns_and_certs", "v60SuActDns", "DNS pushes & live ACME certificates")}
            ${actRow("switch_and_power", "v60SuActSwitch", "Switch port changes & power-cycle")}
            ${actRow("backups_and_restore", "v60SuActBackups", "Offsite backup restore")}
          </div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button type="button" class="btn primary xs" id="v60-su-save">${esc(t("v82SaveBtn", "Save"))}</button>
          <input id="v60-pk-lbl" type="text" placeholder="${esc(t("v60SuPkLabelPh", "Passkey label (e.g. YubiKey 5C)"))}" style="width:185px" />
          <button type="button" class="btn xs" id="v60-pk-reg">${ico("key", 12)} ${esc(t("v60SuPkRegBtn", "Register Passkey / YubiKey"))}</button>
        </div>
        ${passkeys.length ? `<div style="display:flex;gap:6px;flex-wrap:wrap">${passkeys.map((pk) => `<span class="badge">${esc(pk.label)}${pk.public_key ? ` <span class="hint" style="font-size:10.5px">${esc(pk.rp_id || "")}</span>` : ` <span style="color:var(--danger,#ef4444);font-size:10.5px">(${esc(t("v87PkNeedsReReg", "remove and register again"))})</span>`} <button type="button" class="btn xs" data-pk-del="${esc(pk.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}" style="padding:0 4px;margin-left:4px">✕</button></span>`).join("")}</div>` : ""}
        <div class="hint" style="margin:2px 0 0;font-size:11px">${esc(t("v87PkHint", "A registered passkey or YubiKey can confirm Step-Up instead of the Admin PIN: touch the key when asked. It works on the address it was registered on, over HTTPS (or on localhost)."))}</div>
    `, fresh);
    press(card.querySelector("#v60-su-save"), async () => {
      const on = (sel) => card.querySelector(sel).checked;
      const actions = Object.fromEntries([...card.querySelectorAll(".v60-su-act")].map((cb) => [cb.dataset.act, cb.checked]));
      if (!(await postConfirmed("/api/v60/stepup/policy", { allow_pin: on("#v60-su-pin"), allow_sso: on("#v60-su-sso"), allow_passkey: on("#v60-su-pk"), actions }, cardTitle()))) return;
      toast(t("v87SuPolicySaved", "Step-Up confirmation policy saved"), "ok");
      await mountStepUpCard(true);
    });
    press(card.querySelector("#v60-pk-reg"), async () => {
      const label = card.querySelector("#v60-pk-lbl").value.trim() || t("v60SuPasskeyWebAuthn", "Hardware Passkey / YubiKey (WebAuthn)");
      const action = t("v60SuPkRegBtn", "Register Passkey / YubiKey");
      if (!(window.PublicKeyCredential && navigator.credentials && window.isSecureContext)) throw new Error(t("v87PkErrInsecure", "Passkeys need HTTPS (or localhost). Open Z9 Control Center over HTTPS to register or use a YubiKey."));
      // Confirmed before the key is touched, so that a refusal doesn't leave a key on it that Z9 doesn't know.
      if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(action))) return;
      const cred = await createPasskey(label, passkeys);
      if (!cred) return;
      if (!(await postConfirmed("/api/v60/stepup/passkeys/register", { label, credential_id: b64u(cred.rawId), attestation_object: b64u(cred.response.attestationObject), client_data_json: b64u(cred.response.clientDataJSON) }, action))) return;
      toast(t("v87PkRegistered", "Passkey {label} registered", { label }), "ok");
      card.querySelector("#v60-pk-lbl").value = "";
      await mountStepUpCard();
    });
    card.querySelectorAll("[data-pk-del]").forEach((b) => press(b, async () => {
      const label = passkeys.find((k) => k.id === b.dataset.pkDel)?.label || "";
      if (await askDelete(label) && await postConfirmed("/api/v60/stepup/passkeys/delete", { id: b.dataset.pkDel }, label)) await mountStepUpCard();
    }));
  }

  keepCard(mountStepUpCard);
})();
