/* The server settings (/api/settings) on the page: loaded once for all cards, and shown without wiping what somebody is typing.
   Also what every settings card needs: its message line, its buttons and removing a saved secret. */
(() => {
  "use strict";

  const { t, fetchJson, postJson, errorFrom, serverText, trMsg } = window.LanMapCore;
  const JSON_TYPE = { "Content-Type": "application/json" };
  const given = new WeakMap(); // what each field was last filled with
  const listeners = [];
  let shown = null;
  let asked = 0;

  const read = (el) => (el.type === "checkbox" ? el.checked : el.value);

  // Fills form fields from {id: value}. A field that somebody has changed since the last time keeps what they typed.
  function fillFields(values) {
    for (const [id, value] of Object.entries(values)) {
      const el = document.getElementById(id);
      const typed = el && given.has(el) && read(el) !== given.get(el) && read(el) !== String(value ?? "");
      if (!el || typed) continue;
      if (el.type === "checkbox") el.checked = Boolean(value);
      else el.value = String(value ?? "");
      given.set(el, read(el));
    }
  }

  // Remembers what a card has now. Calling the answer says that this was saved, so the saved values may take its place.
  function cardFields(cardId) {
    const sent = [...document.querySelectorAll(`#${cardId}:is(input, select), #${cardId} :is(input, select, textarea)`)].map((el) => [el, read(el)]);
    return () => sent.forEach(([el, value]) => given.set(el, value));
  }

  async function sendCard(cardId, send) {
    const saved = cardFields(cardId);
    const res = await send();
    saved();
    return res;
  }

  function showSettings(res) {
    if (!res || typeof res !== "object") return;
    shown = res;
    if (window.LanMapI18n?.apply) window.LanMapI18n.apply(); // it calls redrawSettings
    else redrawSettings();
  }

  // Shows the loaded settings again, for example in another language.
  function redrawSettings() {
    if (!shown) return;
    for (const fn of listeners) {
      try { fn(shown); } catch (e) { console.error(e); }
    }
  }

  // fn gets the settings each time they are loaded or saved, and at once when they are here already.
  function onSettings(fn) {
    listeners.push(fn);
    if (shown) queueMicrotask(() => fn(shown)); // when the whole script has run
  }

  // Asks the server again. An older answer that comes in late is not shown over a newer one.
  async function refreshSettings() {
    const mine = ++asked;
    const res = await fetchJson("/api/settings");
    if (mine === asked) showSettings(res);
    return res;
  }

  async function postSettings(body, saved) {
    const res = await postJson("/api/settings", body, JSON_TYPE);
    if (res.ok === false) throw errorFrom(res, 200);
    asked += 1;
    saved?.();
    showSettings(res);
    return res;
  }

  const notLoaded = () => new Error(t("settingsNotLoaded", "Nothing was saved: the saved settings have not been loaded from the server. Sign in or reload the page, then try again."));

  // Saves the fields of one card. Before the settings are loaded, or with a sign-in that doesn't show them all,
  // the card is empty: saving it would wipe what the server has.
  async function saveSettings(cardId, body) {
    if (!shown || shown.limited) {
      refreshSettings().catch(() => {});
      throw notLoaded();
    }
    return postSettings(body, cardFields(cardId));
  }

  // Asks before a saved password or key is removed.
  const askClear = (label) => window.LanMapUI.confirm(t("clearSavedConfirm", "Clear saved {label} from server settings?", { label }), { danger: true });

  // The message line of a card; no text hides it.
  function showBoxMsg(elId, kind, text) {
    const el = document.getElementById(elId);
    if (!el) return;
    el.classList.remove("ok", "err", "info", "hidden");
    el.textContent = text ? trMsg(text) : "";
    el.classList.add(!text ? "hidden" : ["ok", "err"].includes(kind) ? kind : "info");
  }

  // The badge of a card: switched off, set up or not set up yet.
  function statusBadge(id, enabled, configured) {
    const el = document.getElementById(id);
    if (!el) return;
    el.className = `badge${enabled && configured ? " ok" : ""}`;
    el.textContent = !enabled ? t("disabledLabel", "Disabled") : configured ? t("configuredLabel", "Configured") : t("notConfiguredLabel", "Not Configured");
  }

  // POST to the server; its {"ok": false} is an error too.
  async function askServer(path, body) {
    const res = await postJson(path, body, JSON_TYPE);
    if (res.ok === false) throw res.errorList?.length ? new Error(problemsText(res.errorList)) : errorFrom(res, 200);
    return res;
  }

  // "Attic: The device refused the sign-in. …; … (+2)" of the errors the server gives per device
  function problemsText(list) {
    const texts = list.slice(0, 3).map((p) => `${p.name ? `${p.name}: ` : ""}${serverText(p.error_key, p.error, p.error_params)}`);
    return texts.join("; ") + (list.length > 3 ? ` (+${list.length - 3})` : "");
  }

  // Runs what a button of a card does, with the button off meanwhile and an error in the card's message line.
  function cardButton(id, msgId, run, busy) {
    const btn = document.getElementById(id);
    btn?.addEventListener("click", async () => {
      btn.disabled = true;
      showBoxMsg(msgId, "info", busy ? t(...busy) : "");
      try { await run(); } catch (err) { showBoxMsg(msgId, "err", err.message || String(err)); }
      btn.disabled = false;
    });
  }

  // A button that removes a saved password or key: asks, removes it and says so. The button goes off with the new settings.
  const clearButton = (id, msgId, label, body, done) => document.getElementById(id)?.addEventListener("click", async () => {
    if (!(await askClear(label()))) return;
    try {
      await postSettings(body);
      showBoxMsg(msgId, "ok", done?.() || t("alSecretCleared", "✓ {label}: removed from the server.", { label: label() }));
    } catch (err) { showBoxMsg(msgId, "err", err.message); }
  });

  // "Password" of the field with this input, without the "(optional)" behind it
  const fieldLabel = (inputId) => document.getElementById(inputId)?.closest(".field")?.querySelector("label")?.textContent.replace(/\s*\(.*\)\s*$/, "").trim() || "";

  Object.assign(window.LanMapCore, { showBoxMsg, askServer, problemsText, cardButton, clearButton, fieldLabel, fillFields, sendCard, statusBadge, showSettings, redrawSettings, onSettings, refreshSettings, postSettings, saveSettings, notLoaded, askClear, settings: () => shown });
})();
