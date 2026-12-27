/* Z9 Control Center — Creates and revokes the API key in Settings. */
(() => {
  "use strict";

  const { t, trMsg, esc, errorFrom, serverText, onSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  onSettings((res) => {
    if (!res.security) return;
    const revBtn = byId("btn-revoke-api-key");
    if (revBtn) revBtn.disabled = !res.security.hasApiKey;
    const akMsg = byId("set-apikey-msg");
    if (akMsg && res.security.hasApiKey && akMsg.classList.contains("hidden")) {
      akMsg.classList.remove("hidden");
      const tpl = t("ui.apiKeyActivePrefix", "🔑 Active API Key prefix: {prefix} (stored hashed on server)");
      akMsg.textContent = tpl.replace("{prefix}", res.security.apiKeyPrefix || "lm_...");
    }
  });

  byId("btn-gen-api-key")?.addEventListener("click", async () => {
    const msgEl = byId("set-apikey-msg");
    if (!byId("btn-revoke-api-key")?.disabled && !(await window.LanMapUI.confirm(serverText("apiKeyNewAsk", "Create a new API key? The current one stops working at once."), { danger: true }))) return;
    try {
      const resp = await fetch("/api/auth/api-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "generate" })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
      if (msgEl) {
        msgEl.classList.remove("hidden");
        msgEl.innerHTML = `🔑 <b>${esc(t("ui.apiKeyCopyNow", "Copy your new API Key now (shown once):"))}</b> <code>${esc(res.apiKey)}</code>`;
      }
      const revBtn = byId("btn-revoke-api-key");
      if (revBtn) revBtn.disabled = false;
    } catch (err) {
      if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = `⚠ ${trMsg(err.message)}`; }
    }
  });
  byId("btn-revoke-api-key")?.addEventListener("click", async () => {
    const msgEl = byId("set-apikey-msg");
    if (!(await window.LanMapUI.confirm(serverText("apiKeyRevokeAsk", "Revoke the API key? Programs that use it lose access at once."), { danger: true }))) return;
    try {
      const resp = await fetch("/api/auth/api-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "revoke" })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
      if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = t("ui.apiKeyRevoked", "🗑 API Key revoked."); }
      const revBtn = byId("btn-revoke-api-key");
      if (revBtn) revBtn.disabled = true;
    } catch (err) {
      if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = `⚠ ${trMsg(err.message)}`; }
    }
  });
})();
