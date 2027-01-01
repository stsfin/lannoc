/* Z9 Control Center — The settings card of the Microsoft Store app: start with Windows, and let other computers connect. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, fetchOk, newSettingsCard, say } = window.Z9Core;
  const ID = "settings-store-app-card";
  const MSG = "store-app-msg";

  function draw(now) {
    const card = newSettingsCard(ID, "security");
    if (!card) return;
    const blocked = now.startup === "blocked";
    const row = (key, on, off, name, hint) => `
      <label class="chk" style="align-items:flex-start;gap:8px;margin-top:8px">
        <input type="checkbox" data-store="${key}" ${on ? "checked" : ""} ${off ? "disabled" : ""} />
        <span><b>${esc(name)}</b><div class="hint" style="font-size:11.5px;margin-top:1px">${esc(hint)}</div></span>
      </label>`;
    card.innerHTML = `
      <div class="settings-card-head"><h2>${window.Z9Icons.svgIcon("appWindow", 16)} ${esc(t("storeAppTitle", "Microsoft Store App"))}</h2></div>
      ${row("startup", now.startup === "on", blocked || !now.startup, t("storeAtSignIn", "Start Z9 when I sign in to Windows"), blocked
        ? t("storeStartBlocked", "Windows keeps this off. Turn Z9 on in Task Manager under Startup apps, or ask whoever manages this computer.")
        : t("storeAtSignInHint", "Z9 then runs in the background, without opening the browser."))}
      ${row("network", now.network, false, t("storeNetwork", "Let other computers connect"), t("storeNetworkHint", "Computers, phones and agents in private and company networks can then open Z9. It runs only while you are signed in to Windows."))}
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 0 24px">${(now.addresses || []).map((a) => `<code>${esc(a)}</code>`).join("")}</div>
      <div class="hint" id="${MSG}" style="margin-top:6px"></div>`;
    card.querySelectorAll("[data-store]").forEach((box) => box.addEventListener("change", () => save(box)));
  }

  async function save(box) {
    const card = document.getElementById(ID);
    const boxes = [...card.querySelectorAll("[data-store]:not(:disabled)")];
    boxes.forEach((b) => { b.disabled = true; });
    say(MSG, t("commonLoading", "Loading…"));
    try {
      draw(await fetchOk("/api/store-app", { method: "POST", headers: authHeaders(), body: JSON.stringify({ [box.dataset.store]: box.checked }), timeoutMs: 30000 }));
      say(MSG, t("commonSavedTick", "✓ Saved."));
      setTimeout(() => window.Z9Business?.loadConfig(), 1500); // the notices about who can reach Z9
    } catch (e) {
      box.checked = !box.checked;
      boxes.forEach((b) => { b.disabled = false; });
      say(MSG, "❌ " + trMsg(e.message));
    }
  }

  async function mount() {
    try {
      const now = await fetchJson("/api/store-app", { headers: authHeaders() });
      if (now.storeApp) draw(now);
    } catch (_) { /* not signed in yet: z9:signed-in comes later */ }
  }

  mount();
  document.getElementById("tab-settings")?.addEventListener("click", mount);
  window.addEventListener("z9:signed-in", mount);
  window.addEventListener("z9:langchange", mount);
})();
