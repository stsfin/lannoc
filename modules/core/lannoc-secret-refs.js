/* Z9 Control Center — The settings card for passwords that stay in Vault, Bitwarden or 1Password. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, loadOrSay, drawCard, say, ensureCardVisibility, serverText } = window.LanMapCore;

  async function renderSecretsCard(fresh) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v43-secrets-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v43-secrets-card";
      card.className = "settings-card";
      card.dataset.settingsCat = "security";
      card.dataset.v26Cat = "security";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const title = `🔐 ${esc(t("v43SecTitle", "External Secrets Bridge"))}`;
    const d = await loadOrSay(card, title, "/api/v43/secrets/config", () => renderSecretsCard());
    if (!d) return;
      drawCard(card, `
        <div class="settings-card-head">
          <h2>${title}</h2>
          <span class="badge">${d.activeRefCount || 0} ${esc(t("v43SecRefs", "refs"))}</span>
        </div>
        <div class="hint" style="margin-bottom:8px">${esc(t("v43SecSub", "Reference secrets dynamically via ${ENV:VAR}, ${VAULT:path#key}, ${BW:item#field}, or ${OP:op://vault/item/field} so plaintext tokens never sit in settings.json."))}</div>
        <div style="display:grid;gap:8px;font-size:12px">
          <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="v43-sec-env" ${d.envEnabled ? "checked" : ""} /> <b>ENV</b> <input id="v43-sec-prefix" type="text" value="${esc(d.envPrefix ?? "LANNOC_")}" placeholder="LANNOC_" style="width:120px;padding:3px 6px;font-size:11.5px" /> <span class="hint">${(d.matchingEnvVars || []).length} ${esc(t("v43SecVarsFound", "vars"))}</span></label>
          <label style="display:flex;align-items:center;gap:8px"><input type="checkbox" id="v43-sec-vault" ${d.vaultEnabled ? "checked" : ""} /> <b>HashiCorp Vault</b> ${d.hasVaultToken ? `<span class="badge" style="color:var(--green);border-color:var(--green)">${esc(t("v61Saved", "Saved"))}</span>` : ""}</label>
          <div style="display:grid;grid-template-columns:1fr 90px 100px;gap:6px">
            <input id="v43-sec-vurl" type="text" value="${esc(d.vaultUrl || "")}" placeholder="https://vault.lan:8200" style="padding:4px 7px;font-size:11.5px" />
            <input id="v43-sec-vmount" type="text" value="${esc(d.vaultMount || "secret")}" placeholder="secret" style="padding:4px 7px;font-size:11.5px" />
            <input id="v43-sec-vns" type="text" value="${esc(d.vaultNamespace || "")}" placeholder="namespace" style="padding:4px 7px;font-size:11.5px" />
          </div>
          <input id="v43-sec-vtok" type="password" placeholder="${d.hasVaultToken ? "•••••••• · " + esc(t("v43SecTokSavedPh", "saved, leave empty to keep it")) : "hvs.•••••••• / VAULT_TOKEN"}" style="padding:4px 7px;font-size:11.5px" />
          <div style="display:flex;gap:14px;flex-wrap:wrap">
            <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="v43-sec-bw" ${d.bwEnabled ? "checked" : ""} /> Bitwarden CLI (<code>bw</code>: ${d.bwCliAvailable ? "✓" : "–"})</label>
            <label style="display:flex;align-items:center;gap:6px"><input type="checkbox" id="v43-sec-op" ${d.opEnabled ? "checked" : ""} /> 1Password CLI (<code>op</code>: ${d.opCliAvailable ? "✓" : "–"})</label>
          </div>
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v43-sec-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
            <input id="v43-sec-test-in" type="text" placeholder="\${ENV:LANNOC_API_KEY}" style="flex:1;min-width:160px;padding:4px 7px;font-size:11.5px;font-family:ui-monospace,Consolas,monospace" />
            <button type="button" class="btn xs" id="v43-sec-test-btn">🧪 ${esc(t("v43SecTest", "Test Ref"))}</button>
          </div>
          <div id="v43-sec-msg" class="hint" style="font-size:11.5px"></div>
        </div>
      `, fresh === true);
      card.querySelector("#v43-sec-save")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-sec-msg");
        try {
          await fetchJson("/api/v43/secrets/config", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({
              envEnabled: card.querySelector("#v43-sec-env")?.checked,
              envPrefix: card.querySelector("#v43-sec-prefix")?.value || "",
              vaultEnabled: card.querySelector("#v43-sec-vault")?.checked,
              vaultUrl: card.querySelector("#v43-sec-vurl")?.value || "",
              vaultMount: card.querySelector("#v43-sec-vmount")?.value || "secret",
              vaultNamespace: card.querySelector("#v43-sec-vns")?.value || "",
              vaultToken: card.querySelector("#v43-sec-vtok")?.value || "",
              bwEnabled: card.querySelector("#v43-sec-bw")?.checked,
              opEnabled: card.querySelector("#v43-sec-op")?.checked,
            }),
          });
          await renderSecretsCard(true);
          say("v43-sec-msg", "✓ " + t("v43SecSaved", "Secrets Bridge configuration saved"));
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
      card.querySelector("#v43-sec-test-btn")?.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-sec-msg");
        const ref = card.querySelector("#v43-sec-test-in")?.value?.trim() || "";
        try {
          const r = await fetchJson("/api/v43/secrets/test", { method: "POST", headers: authHeaders(), body: JSON.stringify({ ref }) });
          if (msg) msg.textContent = r.ok ? `✓ [${r.provider}] ${serverText("v43SecTestOk", "{masked} (characters: {n})", { masked: r.masked, n: r.length })}`
            : `⚠ ${r.error_key ? serverText(r.error_key, r.error, r.error_params || {}) : trMsg(r.error)}`;
        } catch (e) { if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`; }
      });
  }

  function boot() {
    renderSecretsCard();
    document.getElementById("tab-settings")?.addEventListener("click", renderSecretsCard);
    window.addEventListener("lanmap:signed-in", renderSecretsCard);
    window.addEventListener("lanmap:langchange", renderSecretsCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
