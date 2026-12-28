/* Z9 Control Center — The fresh confirmation before a protected action: the own PIN, the Admin PIN or the password, passkey / YubiKey, SSO sign-in or a push to the phone. */
(() => {
  "use strict";

  const { t, toast, fetchJson, postJson, rmmHeaders, serverText } = window.Z9Core;
  const API = "/api/v56/rmm-agent/step-up";
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // One confirmation is good for the protected actions of the next minutes. It is kept in this page only.
  let token = "", until = 0;
  const fresh = () => (Date.now() < until ? token : "");
  function forget() { token = ""; until = 0; }
  function keep(res) {
    token = res?.step_up_token || "";
    until = Date.now() + Math.max(30, Number(res?.expires_in_sec || 300) - 5) * 1000;
    return Boolean(token);
  }
  // Somebody else signed in without a reload: the confirmation belongs to the one before.
  window.addEventListener("z9:signed-in", forget);

  // Each way to confirm: true when it worked. It has told the user why when it did not.

  async function byPin(pin) {
    try { return keep(await postJson(API, { pin })); }
    catch (e) { toast(e.message, "err"); return false; }
  }

  // Fresh SSO sign-in in a popup; the server hands the result to this window through a one-time ticket
  // (identity providers often cut the popup's link back to this window, so no postMessage).
  async function bySso(label) {
    let start;
    const win = window.open("", "lannoc-stepup", "width=520,height=700");
    try { start = await postJson(`${API}/sso-start`, {}); }
    catch (e) { try { win?.close(); } catch (_) {} toast(e.message, "err"); return false; }
    if (!win) { toast(t("stepUpPopupBlocked", "The browser blocked the SSO window. Allow pop-ups for Z9 Control Center and try again."), "err"); return false; }
    win.location.href = start.url;
    toast(t("stepUpSsoWaiting", "Sign in again in the SSO window to authorize {a}.", { a: label }));
    const end = Date.now() + 5 * 60 * 1000;
    while (Date.now() < end) {
      await sleep(1500);
      let r;
      try { r = await fetchJson(`${API}/sso-result?ticket=${encodeURIComponent(start.ticket)}`, { headers: rmmHeaders() }); } catch (_) { continue; }
      if (r.pending) continue;
      const res = r.result || {};
      if (res.ok && keep(res)) return true;
      toast(serverText(res.error_key || "stepUpSsoFailed", res.error || "SSO verification failed.", res.error_params), "err");
      return false;
    }
    toast(t("stepUpSsoTimeout", "No SSO sign-in within 5 minutes: the action was not authorized."), "err");
    return false;
  }

  const passkeysWork = () => Boolean(window.PublicKeyCredential && navigator.credentials && window.isSecureContext);

  async function byPasskey(label) {
    if (!passkeysWork()) {
      toast(t("stepUpPkErrInsecure", "Passkeys need HTTPS (or localhost). Open Z9 Control Center over HTTPS to register or use a YubiKey."), "err");
      return false;
    }
    const b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    const unb64u = (s) => Uint8Array.from(atob(String(s).replace(/-/g, "+").replace(/_/g, "/") + "===".slice((String(s).length + 3) % 4)), (c) => c.charCodeAt(0));
    try {
      const ch = await postJson(`${API}/passkey-start`, {});
      toast(t("stepUpPkTouch", "Touch your passkey / YubiKey to authorize {a}.", { a: label }));
      const cred = await navigator.credentials.get({
        publicKey: {
          challenge: unb64u(ch.challenge),
          rpId: ch.rp_id || window.location.hostname,
          allowCredentials: (ch.allow_credentials || []).map((c) => ({ type: "public-key", id: unb64u(c.id) })),
          userVerification: "preferred",
          timeout: 120000,
        },
      });
      if (!cred) return false;
      return keep(await postJson(`${API}/passkey-verify`, {
        credential_id: b64u(cred.rawId),
        client_data_json: b64u(cred.response.clientDataJSON),
        authenticator_data: b64u(cred.response.authenticatorData),
        signature: b64u(cred.response.signature),
      }));
    } catch (e) {
      if (e?.name !== "NotAllowedError") toast(e.message, "err"); // that one: cancelled or timed out in the browser
      return false;
    }
  }

  async function byPush(label) {
    let start;
    try { start = await postJson(`${API}/push-start`, { action_label: label }); }
    catch (e) { toast(e.message, "err"); return false; }
    if (!start.request_id || !start.sent) {
      toast(t("stepUpPushNoDevice", "No subscribed phone/browser could be reached."), "err");
      return false;
    }
    toast(t("stepUpPushSent", "Approval notification sent — tap Approve on your phone…"), "info");
    const end = Date.now() + Number(start.expires_in_sec || 120) * 1000;
    while (Date.now() < end) {
      await sleep(1200);
      let st;
      try { st = await fetchJson(`${API}/push-result?id=${encodeURIComponent(start.request_id)}`, { headers: rmmHeaders() }); } catch (_) { continue; }
      if (st.pending) continue;
      if (st.status === "approved" && keep(st.result)) {
        toast(t("stepUpPushApproved", "Approved from phone notification"), "ok");
        return true;
      }
      if (st.status === "denied") { toast(t("stepUpPushDenied", "Step-up denied from phone notification."), "err"); return false; }
      break;
    }
    toast(t("stepUpPushExpired", "Phone approval timed out."), "err");
    return false;
  }

  const OTHERS = [
    ["passkey", byPasskey, () => t("stepUpOrPasskey", "(leave empty to use your passkey / YubiKey instead)")],
    ["sso", bySso, () => t("stepUpOrSso", "(leave empty to verify with SSO instead)")],
    ["push", byPush, () => t("stepUpOrPush", "(leave empty to approve on your phone)")],
  ];

  async function ask(label, url) {
    let methods = { pin: true, required: true };
    try { methods = await fetchJson(`${API}/methods`, { headers: rmmHeaders() }); } catch (_) {}
    if (methods.required === false) return true; // the server does not ask either
    if (url && (methods.not_asked || []).includes(url)) return true;
    const others = OTHERS.filter(([name]) => methods[name] && (name !== "passkey" || passkeysWork() || !(methods.pin || methods.sso || methods.push)));
    if (methods.pin) {
      const pin = await window.Z9UI.prompt(
        [methods.own_pin ? t("pinStepUp", "Enter your PIN to confirm:") : methods.password ? t("stepUpPw", "Enter your password to confirm:") : t("stepUpPrompt", "Step-Up Verification: Enter Admin PIN to authorize"), label, others[0]?.[2]()].filter(Boolean).join(" "), "",
        { title: methods.own_pin ? t("pinStepUpTitle", "Confirm with your PIN") : methods.password ? t("stepUpPwTitle", "Confirm with your password") : t("stepUpTitle", "Admin PIN Verification Required"), inputType: "password" });
      if (pin === null) return false;
      if (String(pin).trim() || !others.length) return byPin(pin);
    }
    if (!methods.pin && !others.length) toast(t("stepUpNoWay", "Sign in with your account to confirm this. An emergency code is not enough."), "err");
    for (const [name, way] of others) {
      if (await way(label)) return true;
      if (name !== "passkey") break; // a key that is not at hand: the next one
    }
    return false;
  }

  // label: what is about to happen, shown in the question. url: the route this is for; an administrator can switch the
  // question off for some of them (Settings -> Security). Answers yes or no: the token is in getRmmStepUpToken().
  let asking = null;
  async function ensureRmmStepUp(label, url = "") {
    while (asking) await asking; // a second button pressed meanwhile: one question at a time
    if (fresh()) return true;
    asking = ask(label, url);
    try { return await asking; } finally { asking = null; }
  }

  window.ensureRmmStepUp = ensureRmmStepUp;
  window.getRmmStepUpToken = fresh;
  window.Z9StepUp = { ensure: ensureRmmStepUp, token: fresh, forget };
})();
