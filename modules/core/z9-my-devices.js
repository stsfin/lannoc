/* Z9 Control Center — "My account": the phone that confirms sign-ins, the own passkeys, alerts in this browser and which ones there are. */
(() => {
  "use strict";

  const { t, esc, ico, toast, authHeaders, stepUpHeaders, fetchJson, postJson, postConfirmed, drawCard, press, askDelete, copyText, qrSvg, say } = window.Z9Core;
  const Menu = window.Z9UserMenu, Alerts = window.Z9PageAlerts;
  const PHONES = "/api/v64/android-companion";
  const when = (x) => window.Z9I18n.formatDateTime(x) || "";

  // ── Phone ──────────────────────────────────────────────────────────────
  let pairing = null; // the code that is shown

  async function phonesOfMine() {
    return ((await fetchJson(`${PHONES}/devices`, { headers: authHeaders() })).devices || []).filter((d) => d.mine);
  }

  async function drawPhone() {
    const me = Menu.account();
    if (!me || me.sso) return;
    const card = Menu.card("account-phone-card", "signin");
    let phones = [], fault = "";
    try { phones = await phonesOfMine(); } catch (e) { fault = e.message; }
    drawCard(card, `
      <div class="settings-card-head"><h2>${ico("tabletSmartphone", 15)} ${esc(t("acctPhone", "Phone with Z9 Companion"))}</h2></div>
      <p class="hint">${esc(t("acctPhoneHint", "Approve a sign-in with a tap on your Android phone instead of typing a code, and get your alerts there. Phones of administrators can also confirm protected actions."))}</p>
      ${fault ? `<div role="alert" class="hint">❌ ${esc(fault)}</div>` : ""}
      ${phones.map((d) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
        <span><b>${esc(d.name)}</b> <span class="hint">${esc(d.connected ? t("connectedLabel", "Connected") : when(d.lastSeenAt))}</span></span>
        <button type="button" class="btn xs danger" data-phone="${esc(d.id)}" aria-label="${esc(t("deleteBtn", "Delete"))}">${ico("trash", 12)}</button></div>`).join("")}
      ${me.admin ? "" : `<div class="row-2">
        <div class="field"><label for="acct-ph-pw">${esc(t("acctPasswordNow", "Current password"))}</label><input id="acct-ph-pw" type="password" autocomplete="current-password" /></div>
        <div class="field"><label for="acct-ph-code">${esc(t("totpCodeNowPh", "Current 2FA code"))}</label><input id="acct-ph-code" type="text" inputmode="numeric" maxlength="6" autocomplete="one-time-code" /></div></div>`}
      <div><button type="button" class="btn primary" id="acct-ph-pair">${ico("link", 13)} ${esc(t("myDevPairBtn", "Pair Android App"))}</button></div>
      <div id="acct-ph-qr"></div>`);
    card.querySelectorAll("[data-phone]").forEach((b) => press(b, async () => {
      if (!(await askDelete(phones.find((d) => d.id === b.dataset.phone).name))) return;
      await postJson(`${PHONES}/revoke`, { id: b.dataset.phone }, authHeaders());
      await drawPhone();
    }));
    press(card.querySelector("#acct-ph-pair"), async () => {
      const headers = me.admin ? await stepUpHeaders(t("myDevPairBtn", "Pair Android App")) : authHeaders();
      if (!headers) return;
      const own = me.admin ? {} : { currentPassword: card.querySelector("#acct-ph-pw").value, code: card.querySelector("#acct-ph-code").value.trim() };
      const res = await postJson(`${PHONES}/pair-start`, { url: window.location.origin, ...own }, headers);
      if (!me.admin) card.querySelectorAll("#acct-ph-pw, #acct-ph-code").forEach((el) => { el.value = ""; });
      showCode(card.querySelector("#acct-ph-qr"), res, new Set(phones.map((d) => d.id)));
    });
    if (pairing) showCode(card.querySelector("#acct-ph-qr"), pairing.res, pairing.known);
  }

  function showCode(box, res, known) {
    const note = res.certSha256 ? `SHA-256: <code style="word-break:break-all">${esc(res.certSha256)}</code>`
      : res.url.startsWith("https:") ? "" : `⚠ ${esc(t("myDevNoTls", "HTTP mode: no TLS certificate to pin. Enable HTTPS for certificate pinning."))}`;
    box.innerHTML = `
      <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;padding:10px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="background:#fff;padding:6px;border-radius:6px;line-height:0">${qrSvg(res.qrPayload, 176)}</div>
        <div style="flex:1;min-width:180px;display:grid;gap:5px">
          <b>${esc(t("myDevScanHint", "Scan this QR code in the Z9 Android Companion app (valid 5 min, single use)."))}</b>
          <code>${esc(res.url)}</code><div class="hint">${note}</div>
          <div><button type="button" class="btn xs" id="acct-ph-copy">${ico("copy", 12)} ${esc(t("myDevCopyQr", "Copy pairing payload"))}</button></div>
        </div>
      </div>`;
    box.querySelector("#acct-ph-copy").addEventListener("click", () => copyText(res.qrPayload));
    if (pairing?.res.code !== res.code) awaitPhone(res, known);
  }

  // Puts the code away once a phone has used it, or when it has run out.
  async function awaitPhone(res, known) {
    pairing = { res, known };
    const until = Date.now() + Number(res.expiresInSec || 300) * 1000;
    while (Date.now() < until && pairing?.res.code === res.code) {
      await new Promise((r) => setTimeout(r, 3000));
      if (document.hidden) continue;
      const now = await phonesOfMine().catch(() => []);
      if (now.some((d) => !known.has(d.id))) break;
    }
    if (pairing?.res.code !== res.code) return;
    pairing = null;
    drawPhone();
  }

  // ── Passkeys ───────────────────────────────────────────────────────────
  const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const unb64u = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), (c) => c.charCodeAt(0));

  // Creates a key in the browser or on the YubiKey. null: the user cancelled or ran out of time.
  async function createPasskey(label, passkeys, name) {
    const ch = await fetchJson("/api/v60/stepup/challenge", { headers: authHeaders() });
    const existing = passkeys.filter((pk) => pk.public_key && pk.rp_id === window.location.hostname);
    try {
      return await navigator.credentials.create({
        publicKey: {
          challenge: unb64u(ch.challenge),
          rp: { name: "Z9 Control Center", id: window.location.hostname },
          user: { id: crypto.getRandomValues(new Uint8Array(16)), name, displayName: label },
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

  // Only administrators do what asks for a confirmation with a passkey.
  async function drawPasskeys() {
    const me = Menu.account();
    if (!me?.admin) return;
    const card = Menu.card("account-passkeys-card", "signin");
    let all = [], fault = "";
    try { all = (await fetchJson("/api/v60/stepup/policy", { headers: authHeaders() })).policy?.passkeys || []; } catch (e) { fault = e.message; }
    const mine = all.filter((k) => String(k.user || "").toLowerCase() === me.username.toLowerCase());
    const action = t("myDevSuPkRegBtn", "Register Passkey / YubiKey");
    drawCard(card, `
      <div class="settings-card-head"><h2>${ico("key", 15)} ${esc(t("acctPasskeys", "Passkeys and security keys"))}</h2></div>
      <p class="hint">${esc(t("stepUpSetPkHint", "A registered passkey or YubiKey can confirm Step-Up instead of your PIN: touch the key when asked. It works on the address it was registered on, over HTTPS (or on localhost)."))}</p>
      ${fault ? `<div role="alert" class="hint">❌ ${esc(fault)}</div>` : ""}
      ${mine.map((k) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px"><span><b>${esc(k.label)}</b> <span class="hint">${esc([k.rp_id, when(k.registered_at)].filter(Boolean).join(" · "))}</span></span>
        <button type="button" class="btn xs danger" data-passkey="${esc(k.id)}" aria-label="${esc(t("deleteBtn", "Delete"))}">${ico("trash", 12)}</button></div>`).join("")}
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <input id="acct-pk-label" type="text" maxlength="80" style="flex:1;min-width:180px" placeholder="${esc(t("myDevSuPkLabelPh", "Passkey label (e.g. YubiKey 5C)"))}" />
        <button type="button" class="btn primary" id="acct-pk-add">${ico("plus", 13)} ${esc(action)}</button>
      </div>`);
    press(card.querySelector("#acct-pk-add"), async () => {
      const label = card.querySelector("#acct-pk-label").value.trim() || t("stepUpSetPasskeyWebAuthn", "Hardware Passkey / YubiKey (WebAuthn)");
      if (!(window.PublicKeyCredential && navigator.credentials && window.isSecureContext)) throw new Error(t("stepUpPkErrInsecure", "Passkeys need HTTPS (or localhost). Open Z9 Control Center over HTTPS to register or use a YubiKey."));
      // Confirmed before the key is touched, so that a refusal doesn't leave a key on it that Z9 doesn't know.
      if (window.ensureRmmStepUp && !(await window.ensureRmmStepUp(action))) return;
      const cred = await createPasskey(label, all, me.username);
      if (!cred) return;
      if (!(await postConfirmed("/api/v60/stepup/passkeys/register", { label, credential_id: b64u(cred.rawId), attestation_object: b64u(cred.response.attestationObject), client_data_json: b64u(cred.response.clientDataJSON) }, action))) return;
      toast(t("myDevPkRegistered", "Passkey {label} registered", { label }), "ok");
      card.querySelector("#acct-pk-label").value = "";
      await drawPasskeys();
    });
    card.querySelectorAll("[data-passkey]").forEach((b) => press(b, async () => {
      const { label } = mine.find((k) => k.id === b.dataset.passkey);
      if (await askDelete(label) && await postConfirmed("/api/v60/stepup/passkeys/delete", { id: b.dataset.passkey }, label)) await drawPasskeys();
    }));
  }

  // ── Alerts in this browser ─────────────────────────────────────────────
  function drawAlerts() {
    const me = Menu.account();
    if (!me) return;
    const card = Menu.card("account-alerts-card", "notify");
    drawCard(card, `
      <div class="settings-card-head"><h2>${ico("bell", 15)} ${esc(t("acctAlerts", "Alerts in this browser"))}</h2></div>
      <p class="hint">${esc(t("acctAlertsHint", "Shows alerts of Z9 as notifications of this computer or phone."))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <button type="button" class="btn primary" id="acct-al-on">${ico(Alerts.isOn() ? "check" : "bell", 13)} ${esc(t("webPushEnable", "Enable Browser Alerts"))}</button>
        ${Alerts.isOn() ? `<button type="button" class="btn" id="acct-al-off">${esc(t("acctAlertsOff", "Turn off in this browser"))}</button>` : ""}
      </div>
      <div id="acct-al-msg" class="hint" role="status"></div>
      <div id="acct-al-list"></div>`);
    press(card.querySelector("#acct-al-on"), async () => {
      const text = await Alerts.turnOn(me.kind !== "emergency");
      drawAlerts();
      say("acct-al-msg", text);
    });
    press(card.querySelector("#acct-al-off"), async () => {
      await Alerts.turnOff();
      drawAlerts();
    });
    window.Z9WebPush.showDevices(card.querySelector("#acct-al-list"), me.username);
  }

  // ── Which alerts ───────────────────────────────────────────────────────
  const KINDS = [ // [kind, text, only by push, which only administrators get]
    ["outage", () => t("alertRouteEvOutage", "Outages")],
    ["unknownMac", () => t("alertRouteEvMac", "Unknown MACs")],
    ["drift", () => t("alertRouteEvDrift", "Baseline Drift")],
    ["flow", () => t("acctAlFlow", "A webhook started a flow")],
    ["ticketNew", () => t("acctAlTicketNew", "New tickets")],
    ["ticket", () => t("acctAlTicket", "A note in a ticket names you, or a ticket of yours that waited is open again")],
    ["sslExpiry", () => t("alertRouteEvSsl", "Certificates and licenses"), true],
    ["approval", () => t("acctAlApproval", "A flow waits for approval"), true],
  ];

  async function drawKinds() {
    const me = Menu.account();
    if (!me || me.kind === "emergency") return;
    const card = Menu.card("account-alert-kinds-card", "notify");
    let on = {}, fault = "";
    try { on = (await fetchJson("/api/v90/account/alerts", { headers: authHeaders() })).choices; } catch (e) { fault = e.message; }
    drawCard(card, `
      <div class="settings-card-head"><h2>${ico("sliders", 15)} ${esc(t("acctAlKinds", "Which alerts you get"))}</h2></div>
      <p class="hint">${esc(t("acctAlKindsHint", "For your own browsers and your paired phone. An administrator sets up shared channels, such as Slack or email."))}${me.admin ? "" : ` ${esc(t("acctAlKindsTech", "While Z9 is closed, you get only the alerts about tickets."))}`}</p>
      ${fault ? `<div role="alert" class="hint">❌ ${esc(fault)}</div>` : KINDS.filter(([, , pushed]) => me.admin || !pushed).map(([kind, text]) =>
        `<label class="chk"><input type="checkbox" id="acct-al-k-${kind}" data-kind="${kind}" ${on[kind] ? "checked" : ""} /><span>${esc(text())}</span></label>`).join("")}
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <button type="button" class="btn" id="acct-al-test">${ico("bell", 13)} ${esc(t("pushTest", "Send Test Push"))}</button>
        <button type="button" class="btn" id="acct-al-test-phone">${ico("tabletSmartphone", 13)} ${esc(t("pushAndroidTestBtn", "Test Android Alert"))}</button></div>
      <div id="acct-al-test-msg" class="hint" role="status"></div>`);
    card.querySelectorAll("[data-kind]").forEach((box) => box.addEventListener("change", async () => {
      try {
        await postJson("/api/v90/account/alerts", { choices: { [box.dataset.kind]: box.checked } }, authHeaders());
        box.defaultChecked = box.checked; // saved: no longer something typed that a redraw has to keep
        toast(t("commonSaved", "Saved"), "ok");
      } catch (e) {
        box.checked = !box.checked;
        toast(e.message, "err");
      }
    }));
    const test = { title: "Z9 Control Center", message: t("pushMobTestMsg", "Test alert from the mobile view.") };
    press(card.querySelector("#acct-al-test"), async () => {
      await postJson("/api/v43/push/test", test, authHeaders());
      await window.Z9WebPush.sendTest(test, me.username);
      Alerts.showNew();
      say("acct-al-test-msg", "✓ " + t("pushTestSent", "Test alert sent"));
    });
    press(card.querySelector("#acct-al-test-phone"), async () => {
      const n = (await postJson("/api/v64/android-companion/test", test, authHeaders())).delivered || 0;
      say("acct-al-test-msg", `${n ? "✓" : "⚠"} ${t("pushAndroidTestSent", "Sent to {n} connected Android device(s)", { n })}`);
    });
  }

  function draw() {
    drawPhone();
    drawPasskeys();
    drawAlerts();
    drawKinds();
  }
  window.addEventListener("z9:my-account", draw);
  window.addEventListener("z9:langchange", draw);
})();
