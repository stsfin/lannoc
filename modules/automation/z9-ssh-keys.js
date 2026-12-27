/* Z9 Control Center — The page with the SSH keys that Z9 signs in to devices with. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, drawCard, askDelete, press, copyText } = window.LanMapCore;

  const tab = window.LanMapAutomationTab;

  function renderSshVault(host) {
    const rows = tab.data.sshKeys.map((k) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="min-width:0">
          <b>🔑 ${esc(k.name)}</b> <span class="badge ok">${esc(k.keyType)}</span>
          <div class="hint" style="font-size:11px">${k.fingerprint ? `<code>${esc(k.fingerprint)}</code>` : `⚠️ ${esc(t("errSshKeyBad", "This isn't a private key that ssh can read."))}`} · ${esc((k.createdAt || "").slice(0, 10))}</div>
        </div>
        <div style="display:flex;gap:5px">
          ${k.publicKey ? `<button type="button" class="btn xs v41-k-copy" data-pub="${esc(k.publicKey)}">📋 ${esc(t("v41CopyPub", "Copy .pub"))}</button>` : ""}
          ${k.manual ? `<span class="badge" title="${esc(t("errSshKeyMounted", "This key was put on the server as a file. Remove the file there."))}">🔒</span>` : `<button type="button" class="btn xs danger v41-k-del" data-id="${esc(k.id)}" data-name="${esc(k.name)}">✕</button>`}
        </div>
      </div>
    `).join("");
    drawCard(host, `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px;max-width:1180px;margin:0 auto">
        <div class="settings-card">
          <div class="settings-card-head"><h2>🔑 ${esc(t("v41VaultGenTitle", "Generate Ed25519 Keypair"))}</h2></div>
          <p class="hint">${esc(t("v41VaultHint", "Private keys are saved server-side with 0600 permissions and are never sent back to the browser."))}</p>
          <div class="v24-row">
            <input id="v41-kg-name" type="text" placeholder="${esc(t("v41VaultNamePh", "Key name (e.g. homelab-root)"))}" style="flex:1" />
            <button type="button" class="btn xs primary" id="v41-kg-btn">⚡ ${esc(t("v41VaultGenBtn", "Generate Key"))}</button>
          </div>
          <div id="v41-kg-msg" class="hint" style="margin-top:6px"></div>
          <div style="margin-top:12px;display:flex;flex-direction:column;gap:6px">${rows || `<div class="hint">${esc(t("v41VaultEmpty", "No SSH keys stored in vault yet."))}</div>`}</div>
        </div>
        <div class="settings-card">
          <div class="settings-card-head"><h2>📥 ${esc(t("v41VaultImpTitle", "Import Existing Private Key"))}</h2></div>
          <input id="v41-ki-name" type="text" placeholder="${esc(t("v41VaultNamePh", "Key name (e.g. proxmox-admin)"))}" style="width:100%;margin-bottom:8px" />
          <textarea id="v41-ki-pem" rows="8" placeholder="-----BEGIN OPENSSH PRIVATE KEY-----&#10;...&#10;-----END OPENSSH PRIVATE KEY-----" style="width:100%;font-family:ui-monospace,monospace;font-size:11px;padding:8px"></textarea>
          <div class="v24-row" style="margin-top:8px">
            <button type="button" class="btn xs primary" id="v41-ki-btn">💾 ${esc(t("v41VaultImpBtn", "Save to Vault"))}</button>
            <span id="v41-ki-msg" class="hint"></span>
          </div>
        </div>
        <div class="settings-card" style="grid-column:1 / -1">
          <div class="settings-card-head"><h2>🛡️ ${esc(t("v41VaultManualTitle", "Manual / Read-Only File Mount Guide (Zero Browser Exposure)"))}</h2></div>
          <p class="hint">${esc(t("v41VaultManualHint", "Prefer never pasting a private key into a browser? Place or read-only mount your key directly into /data/ssh_keys/ (*.key, *.pem, or id_*) with 0600 permissions — Z9 Control Center auto-discovers it on reload."))}</p>
          <pre style="background:#090d16;color:#e2e8f0;border:1px solid var(--border);border-radius:8px;padding:10px;font-size:11.5px;overflow:auto;margin:6px 0 0"><code># 1) Linux / Host filesystem (0600 permissions):
cp ~/.ssh/id_ed25519 /path/to/lannoc/data/ssh_keys/homelab.key
cp ~/.ssh/id_ed25519.pub /path/to/lannoc/data/ssh_keys/homelab.key.pub
chmod 600 /path/to/lannoc/data/ssh_keys/homelab.key

# 2) Docker Compose (read-only bind mount — container cannot modify key):
volumes:
  - ./data:/data
  - ~/.ssh/id_ed25519:/data/ssh_keys/homelab.key:ro
  - ~/.ssh/id_ed25519.pub:/data/ssh_keys/homelab.key.pub:ro

# 3) Kubernetes Secret mount:
# Mount Secret key as /data/ssh_keys/homelab.key with defaultMode: 0400 (readOnly: true)</code></pre>
        </div>
      </div>
    `);
    // After a key was added: its name and the key itself don't stay in the fields.
    const added = (res, ...fields) => {
      tab.data.sshKeys = res.keys || [];
      fields.forEach((id) => { host.querySelector(id).value = ""; });
      tab.draw(false);
    };
    host.querySelector("#v41-kg-btn")?.addEventListener("click", async () => {
      const msg = host.querySelector("#v41-kg-msg");
      try {
        const res = await fetchJson("/api/v41/ssh-keys/generate", { method: "POST", headers: authHeaders(), body: JSON.stringify({ name: host.querySelector("#v41-kg-name")?.value?.trim() }) });
        added(res, "#v41-kg-name");
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    host.querySelector("#v41-ki-btn")?.addEventListener("click", async () => {
      const msg = host.querySelector("#v41-ki-msg");
      try {
        const res = await fetchJson("/api/v41/ssh-keys/import", { method: "POST", headers: authHeaders(), body: JSON.stringify({ name: host.querySelector("#v41-ki-name")?.value?.trim(), privateKey: host.querySelector("#v41-ki-pem")?.value }) });
        added(res, "#v41-ki-name", "#v41-ki-pem");
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    host.querySelectorAll(".v41-k-copy").forEach((b) => b.addEventListener("click", () => copyText(b.dataset.pub || "")));
    host.querySelectorAll(".v41-k-del").forEach((b) => press(b, async () => {
      if (!(await askDelete(b.dataset.name))) return;
      const res = await fetchJson("/api/v41/ssh-keys/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
      tab.data.sshKeys = res.keys || [];
      tab.draw(false);
    }));
  }

  tab.pages.vault = renderSshVault;

  window.LanMapHelp.registerTopic("vault", "v90HelpTVault", "SSH key vault", [["v90HelpVault1", "Generate an Ed25519 key pair or import a private key you already have. Private keys are stored on the server with 0600 permissions and are never sent back to the browser."], ["v90HelpVault2", "The quick remote console can use these keys to sign in to your devices."]]);
})();
