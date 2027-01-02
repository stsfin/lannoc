/* Z9 Control Center — Secrets & TLS Certificates card embedded on CMDB / ITAM item pages.
 * Enforces the Password Manager's zero-knowledge encryption and per-user / per-group folder rights. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, copyText } = window.Z9Core;

  async function mount(container, item, again) {
    if (!container || !item) return;
    await window.Z9Features.load("passwords");
    const C = window.Z9PasswordsCrypto;
    const vault = window.Z9PasswordsVault;
    const certsMod = window.Z9PasswordsCerts;
    const match = [item.nodeId, item.name, ...(item.ips || [])].filter(Boolean).join(",");

    let secRes = { items: [] }, certRes = { certs: [], discovered: [] };
    try {
      [secRes, certRes] = await Promise.all([
        fetchJson(`/api/passwords/items?cmdbItemId=${encodeURIComponent(item.key)}`),
        fetchJson(`/api/passwords/certs?cmdbItemId=${encodeURIComponent(item.key)}&match=${encodeURIComponent(match)}`),
      ]);
    } catch (_) {
      container.innerHTML = "";
      return;
    }

    const rawItems = secRes.items || [];
    const storedCerts = certRes.certs || [];
    const discCerts = certRes.discovered || [];
    const secure = C && C.isSecure();
    const unlocked = secure && vault && vault.isUnlocked();

    const decrypted = [];
    if (unlocked) {
      for (const it of rawItems) {
        const fkey = vault.getFolderKey(it.folderId);
        let plain = null;
        if (fkey) {
          try { plain = await C.decryptItem(fkey, it.ciphertext, it.iv, `folder:${it.folderId}`); } catch (_) {}
        }
        decrypted.push({ ...it, plain });
      }
    }

    const writableFolder = unlocked ? vault.getFolders().find((f) => (f.myRights || []).includes("write") && vault.getFolderKey(f.id)) : null;

    container.innerHTML = `<section class="settings-card" style="margin:0;gap:8px">
      <h3 style="margin:0;display:flex;gap:6px;align-items:center;font-size:14px">
        ${ico("key", 15)} <span style="flex:1">${esc(t("pwCmdbCardTitle", "Secrets & TLS certificates"))}</span>
        ${unlocked && writableFolder ? `<button type="button" class="btn xs" data-cs-addsec>${ico("plus", 12)} ${esc(t("pwCmdbAddSecret", "Add secret"))}</button>
          <button type="button" class="btn xs" data-cs-addcert>${ico("shield", 12)} ${esc(t("pwCertAddBtn", "Add certificate"))}</button>` : ""}
      </h3>
      ${!secure ? `<div class="hint" style="margin:0">${esc(t("pwHttpsRequiredTitle", "HTTPS or localhost required"))}</div>`
        : !unlocked ? `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="hint" style="margin:0">${esc(t("pwCmdbLockedHint", "{s} secret(s) and {c} certificate(s) linked. Unlock your vault to view secrets you have rights to.", { s: rawItems.length, c: storedCerts.length + discCerts.length }))}</span>
            <button type="button" class="btn xs primary" data-cs-unlock>${ico("unlock", 12)} ${esc(t("pwUnlockBtn", "Unlock"))}</button>
          </div>`
        : `<div style="display:grid;gap:6px">
            ${decrypted.map((it, idx) => {
              const p = it.plain || {};
              const r = new Set(it.myRights || []);
              return `<div style="padding:7px 9px;background:var(--bg2);border-radius:6px;display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;font-size:12.5px">
                <div>
                  <strong>${esc(p.title || it.kind)}</strong>
                  ${p.username ? `<span class="muted" style="margin-left:6px">${esc(p.username)}</span>` : ""}
                  ${it.rotateAt ? ` <span class="badge" style="font-size:10.5px">${esc(t("pwRotateDue", "Rotate"))}: ${esc(it.rotateAt)}</span>` : ""}
                </div>
                <div style="display:flex;gap:4px">
                  <button type="button" class="btn xs primary" data-cs-copy="${idx}">${ico("copy", 11)}</button>
                  ${r.has("read") ? `<button type="button" class="btn xs" data-cs-hist="${idx}" title="${esc(t("pwHistoryBtn", "History"))}">${ico("clock", 11)}</button>` : ""}
                  ${r.has("write") ? `<button type="button" class="btn xs" data-cs-edit="${idx}">${ico("edit", 11)}</button>` : ""}
                </div>
              </div>`;
            }).join("") || `<div class="hint" style="margin:0">${esc(t("pwCmdbNoSecrets", "No secrets linked to this item yet."))}</div>`}
          </div>`}
      ${(storedCerts.length || discCerts.length) ? `<div style="display:grid;gap:5px;margin-top:4px">
        ${storedCerts.map((c, idx) => `<div style="padding:6px 9px;background:var(--bg2);border-radius:6px;display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;font-size:12px">
          <div>${ico("shield", 12)} <strong>${esc(c.name)}</strong> ${certsMod.expiryBadge(c.notAfter)}</div>
          <div style="display:flex;gap:4px">
            ${c.hasPrivateKey && unlocked && (c.myRights || []).includes("read") ? `<button type="button" class="btn xs" data-cs-rkey="${idx}">${ico("eye", 11)} ${esc(t("pwCertRevealKey", "Private key"))}</button>` : ""}
            ${c.hasPrivateKey && unlocked ? `<button type="button" class="btn xs" data-cs-ckey="${idx}">${ico("copy", 11)}</button>` : ""}
          </div>
        </div>`).join("")}
        ${discCerts.map((d) => `<div style="padding:6px 9px;background:var(--bg2);border-radius:6px;display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:12px">
          <div>${ico("network", 12)} <strong>${esc(d.name)}</strong> <span class="muted">${esc(d.issuer || d.source)}</span></div>
          ${certsMod.expiryBadge(d.notAfter)}
        </div>`).join("")}
      </div>` : ""}
    </section>`;

    const uBtn = container.querySelector("[data-cs-unlock]");
    if (uBtn) uBtn.addEventListener("click", () => window.Z9PasswordsPage?.open());
    const addSec = container.querySelector("[data-cs-addsec]");
    if (addSec && writableFolder) addSec.addEventListener("click", () => vault.openEntryModal(writableFolder.id, null, again, { cmdbItemId: item.key, title: `${item.name} login` }));
    const addCert = container.querySelector("[data-cs-addcert]");
    if (addCert && writableFolder) addCert.addEventListener("click", () => certsMod.openCertModal({ folderId: writableFolder.id, cmdbItemId: item.key, name: item.name }, again));

    container.querySelectorAll("[data-cs-copy]").forEach((b) => b.addEventListener("click", async () => {
      const it = decrypted[Number(b.dataset.csCopy)];
      await copyText((it.plain || {}).password || "");
      postJson("/api/passwords/items/access", { id: it.id, action: "copy" }).catch(() => {});
    }));
    container.querySelectorAll("[data-cs-hist]").forEach((b) => b.addEventListener("click", () => vault.openHistoryModal(decrypted[Number(b.dataset.csHist)], again)));
    container.querySelectorAll("[data-cs-edit]").forEach((b) => b.addEventListener("click", () => {
      const it = decrypted[Number(b.dataset.csEdit)];
      vault.openEntryModal(it.folderId, it, again);
    }));
    container.querySelectorAll("[data-cs-rkey]").forEach((b) => b.addEventListener("click", () => certsMod.revealOrCopyKey(storedCerts[Number(b.dataset.csRkey)], "open")));
    container.querySelectorAll("[data-cs-ckey]").forEach((b) => b.addEventListener("click", () => certsMod.revealOrCopyKey(storedCerts[Number(b.dataset.csCkey)], "copy")));
  }

  window.Z9CmdbSecretsCard = { mount };
})();
