/* Z9 Control Center — "My account": the own name and picture, the password, and signing out everywhere else. */
(() => {
  "use strict";

  const { t, esc, ico, toast, postJson, authHeaders, drawCard, press } = window.Z9Core;
  const Menu = window.Z9UserMenu, People = window.Z9People;
  const SIDE = 128;
  const post = (what, body) => postJson(`/api/v90/account/${what}`, body, authHeaders());

  // The middle of the picture as a small square: nobody uploads a photo of 12 MB for a circle of 20 pixels.
  async function smallSquare(file) {
    let img;
    try { img = await createImageBitmap(file); } catch (_) { throw new Error(t("acctPictureBad", "Choose a PNG, JPEG or WebP picture.")); }
    const side = Math.min(img.width, img.height);
    const c = document.createElement("canvas");
    c.width = c.height = SIDE;
    c.getContext("2d").drawImage(img, (img.width - side) / 2, (img.height - side) / 2, side, side, 0, 0, SIDE, SIDE);
    return c.toDataURL("image/webp", 0.85); // a browser that cannot write WebP gives a PNG
  }

  function drawProfile(me) {
    const card = Menu.card("account-profile-card", "profile");
    if (me.kind === "emergency") {
      drawCard(card, `<div class="settings-card-head"><h2>${ico("key", 15)} ${esc(People.shownName(me))}</h2></div><p class="hint">${esc(t("acctUsePin", "Sign in with your account first."))}</p>`);
      return;
    }
    drawCard(card, `
      <div class="settings-card-head"><h2>${ico("user", 15)} ${esc(t("acctProfile", "Profile"))}</h2></div>
      <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap">
        ${People.face(me, 72)}
        <div style="display:flex;flex-direction:column;gap:6px">
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn xs" id="acct-pic-set">${ico("upload", 13)} ${esc(t("acctPictureSet", "Set profile picture"))}</button>
            ${me.picture ? `<button type="button" class="btn xs" id="acct-pic-del">${ico("trash", 13)} ${esc(t("acctPictureRemove", "Remove picture"))}</button>` : ""}
          </div>
          <div class="hint" style="margin:0">${esc(t("acctNameHint", "Others see your name and picture next to what you do, for example in tickets."))}</div>
          <input type="file" id="acct-pic-file" accept="image/png,image/jpeg,image/webp" hidden />
        </div>
      </div>
      <div class="field">
        <label for="acct-name">${esc(t("commonName", "Name"))}</label>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <input id="acct-name" type="text" maxlength="80" autocomplete="name" style="flex:1;min-width:180px" value="${esc(me.displayName)}" placeholder="${esc(People.shownName({ username: me.username }))}" ${me.sso ? "disabled" : ""} />
          ${me.sso ? "" : `<button type="button" class="btn primary" id="acct-name-save">${ico("save", 13)} ${esc(t("commonSave", "Save"))}</button>`}
        </div>
        ${me.sso ? `<div class="hint">${esc(t("acctNameFromSso", "Your name comes from your single sign-on. Change it there."))}</div>` : ""}
      </div>
      ${me.kind === "user" ? `<div class="hint">@${esc(me.username)} · ${esc(t("bizUserGroupsLbl", "Security Groups"))}: <b>${esc(me.groups.join(", ") || "—")}</b></div>` : ""}`);
    const save = async (body) => {
      await post("profile", body);
      await Menu.reload();
      toast(t("commonSaved", "Saved"), "ok");
    };
    const file = card.querySelector("#acct-pic-file");
    card.querySelector("#acct-pic-set").addEventListener("click", () => file.click());
    file.addEventListener("change", async () => {
      if (!file.files[0]) return;
      try { await save({ picture: await smallSquare(file.files[0]) }); } catch (e) { toast(e.message, "err"); }
      file.value = "";
    });
    press(card.querySelector("#acct-pic-del"), () => save({ picture: "" }));
    press(card.querySelector("#acct-name-save"), () => save({ displayName: card.querySelector("#acct-name").value }));
  }

  function drawPassword(me) {
    if (me.kind !== "user") return;
    const card = Menu.card("account-password-card", "signin");
    const field = (id, text, auto) => `<div class="field"><label for="${id}">${esc(text)}</label><input id="${id}" type="password" autocomplete="${auto}" /></div>`;
    drawCard(card, `
      <div class="settings-card-head"><h2>${ico("key", 15)} ${esc(t("acctPassword", "Change password"))}</h2></div>
      ${me.sso ? `<p class="hint">${esc(t("acctSsoOnly", "You sign in with single sign-on. Your password and second step are set there."))}</p>` : `
      <div class="row-2">
        ${field("acct-pw-now", t("acctPasswordNow", "Current password"), "current-password")}
        ${field("acct-pw-new", t("acctPasswordNew", "New password"), "new-password")}
      </div>
      <p class="hint">${esc(t("acctPasswordHint", "At least {n} characters. You stay signed in here and have to sign in again everywhere else.", { n: me.minPassword }))}</p>
      <div><button type="button" class="btn primary" id="acct-pw-save">${esc(t("acctPassword", "Change password"))}</button></div>`}`);
    press(card.querySelector("#acct-pw-save"), async () => {
      const [now, next] = ["now", "new"].map((x) => card.querySelector(`#acct-pw-${x}`));
      await post("password", { currentPassword: now.value, newPassword: next.value });
      now.value = next.value = "";
      toast(t("acctPasswordSaved", "Password changed."), "ok");
    });
  }

  // The own PIN: it opens a locked page and confirms risky actions, in the browsers that know this account.
  function drawPin(me) {
    if (me.kind !== "user") return;
    const { set, here, until, min } = me.pin;
    const card = Menu.card("account-own-pin-card", "signin");
    const state = here ? t("pinOnHere", "It works in this browser until {date}.", { date: window.Z9I18n.formatDateTime(until * 1000) })
      : t("pinOffHere", "It does not work in this browser. Sign out and sign in with your password to change that.");
    drawCard(card, `
      <div class="settings-card-head"><h2>${ico("lock", 15)} ${esc(t("pinTitle", "Your PIN"))}</h2>${set ? `<span class="badge ok">${esc(t("commonTotpOn", "Enabled"))}</span>` : ""}</div>
      <p class="hint">${esc(t("pinHint", "Opens a locked page and confirms risky actions, only in browsers where you have signed in fully. After {n} wrong tries or {d} days you sign in fully again.", { n: 5, d: 30 }))}</p>
      ${set ? `<p class="hint">${esc(state)}</p>` : ""}
      <div class="row-2">
        ${me.sso ? "" : `<div class="field"><label for="acct-own-pin-pw">${esc(t("acctPasswordNow", "Current password"))}</label><input id="acct-own-pin-pw" type="password" autocomplete="current-password" /></div>`}
        <div class="field"><label for="acct-own-pin-new">${esc(t("pinNew", "New PIN (at least {n} characters)", { n: min }))}</label><input id="acct-own-pin-new" type="password" autocomplete="off" /></div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <button type="button" class="btn primary" id="acct-own-pin-save">${esc(t("commonSave", "Save"))}</button>
        ${set ? `<button type="button" class="btn" id="acct-own-pin-del">${ico("trash", 13)} ${esc(t("pinRemove", "Remove PIN"))}</button>` : ""}
      </div>`);
    const send = async (body) => {
      await postJson("/api/v90/account/pin", body, authHeaders({ "X-Z9-StepUp-Token": window.getRmmStepUpToken() }));
      await Menu.reload();
      toast(t("commonSaved", "Saved"), "ok");
    };
    press(card.querySelector("#acct-own-pin-save"), async () => {
      if (me.sso && !(await window.ensureRmmStepUp(t("pinTitle", "Your PIN")))) return;
      await send({ newPin: card.querySelector("#acct-own-pin-new").value, currentPassword: card.querySelector("#acct-own-pin-pw")?.value });
    });
    press(card.querySelector("#acct-own-pin-del"), () => send({ remove: true }));
  }

  function drawSessions() {
    const card = Menu.card("account-sessions-card", "signin");
    drawCard(card, `
      <div class="settings-card-head"><h2>${ico("logOut", 15)} ${esc(t("acctOthers", "Other browsers"))}</h2></div>
      <p class="hint">${esc(t("acctOthersHint", "Ends your sign-ins in all other browsers, for example after you have lost a device."))}</p>
      <div><button type="button" class="btn" id="acct-others">${esc(t("acctOthersBtn", "Sign out everywhere else"))}</button></div>`);
    press(card.querySelector("#acct-others"), async () => {
      const r = await post("sign-out-others", {});
      toast(t("acctOthersDone", "Sign-ins ended: {n}", { n: r.ended }), "ok");
    });
  }

  function draw() {
    const me = Menu.account();
    if (!me) return;
    drawProfile(me);
    drawPassword(me);
    drawPin(me);
    drawSessions();
  }
  window.addEventListener("z9:my-account", draw);
  window.addEventListener("z9:langchange", draw);
})();
