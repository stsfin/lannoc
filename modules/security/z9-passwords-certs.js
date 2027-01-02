/* Z9 Control Center — SSL/TLS certificates in the Password Manager (with encrypted private keys
 * and network-discovered / Let's Encrypt certificates). */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, toast, openModal, copyText, askDelete } = window.Z9Core;

  function expiryBadge(iso) {
    if (!iso) return "";
    const days = Math.floor((new Date(iso + "T00:00:00Z").getTime() - Date.now()) / 86400000);
    const cls = days < 0 ? "danger" : days <= 30 ? "warn" : "ok";
    const lbl = days < 0 ? t("pwCertExpired", "Expired") : t("pwCertDaysLeft", "{n}d left", { n: days });
    return `<span class="badge ${cls}" style="font-size:11px">${esc(lbl)} · ${esc(iso)}</span>`;
  }

  function openCertModal(defaults, again) {
    const vault = window.Z9PasswordsVault;
    const C = window.Z9PasswordsCrypto;
    if (!vault || !vault.isUnlocked()) {
      toast(t("pwUnlockFirstCert", "Unlock your password vault first to store or encrypt a certificate."), "info");
      return;
    }
    const existing = defaults && defaults.existing ? defaults.existing : null;
    const writable = vault.getFolders().filter((f) => (f.myRights || []).includes("write") && vault.getFolderKey(f.id));
    if (!writable.length) {
      toast(t("pwErrNoWriteRight", "You do not have permission to change entries in this folder."), "err");
      return;
    }
    const defFolder = (existing && existing.folderId) || (defaults && defaults.folderId) || writable[0].id;
    const defCmdb = (existing && existing.cmdbItemId) || (defaults && defaults.cmdbItemId) || "";
    const m = openModal(existing ? t("pwCertEditTitle", "Edit TLS certificate") : t("pwCertAddTitle", "Add TLS certificate"), `
      <div style="display:grid;gap:10px">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
          <label style="font-size:12.5px">${esc(t("pwCertNameLbl", "Certificate name"))}
            <input id="pwc-name" type="text" class="input" value="${esc(existing ? existing.name : (defaults && defaults.name) || "")}" placeholder="web.example.com" style="margin-top:4px;width:100%" />
          </label>
          <label style="font-size:12.5px">${esc(t("pwImportFolder", "Destination folder"))}
            <select id="pwc-folder" class="input" style="margin-top:4px;width:100%">
              ${writable.map((f) => `<option value="${esc(f.id)}" ${f.id === defFolder ? "selected" : ""}>${esc(f.name)}</option>`).join("")}
            </select>
          </label>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr 140px;gap:8px">
          <label style="font-size:12.5px">${esc(t("pwCertCnLbl", "Common name (CN)"))}
            <input id="pwc-cn" type="text" class="input" value="${esc(existing ? existing.commonName : "")}" style="margin-top:4px;width:100%" />
          </label>
          <label style="font-size:12.5px">${esc(t("pwCertIssuerLbl", "Issuer"))}
            <input id="pwc-issuer" type="text" class="input" value="${esc(existing ? existing.issuer : "")}" placeholder="Let's Encrypt / Internal CA" style="margin-top:4px;width:100%" />
          </label>
          <label style="font-size:12.5px">${esc(t("pwCertExpiresLbl", "Expires on"))}
            <input id="pwc-exp" type="date" class="input" value="${esc(existing ? existing.notAfter : "")}" style="margin-top:4px;width:100%" />
          </label>
        </div>
        <label style="font-size:12.5px">${esc(t("pwCertPemLbl", "Certificate PEM (public)"))}
          <textarea id="pwc-cert" class="input" rows="3" placeholder="-----BEGIN CERTIFICATE-----" style="margin-top:4px;width:100%;font-family:monospace;font-size:11.5px">${esc(existing ? existing.certPem : "")}</textarea>
        </label>
        <label style="font-size:12.5px">${esc(t("pwCertChainLbl", "Intermediate chain PEM (optional)"))}
          <textarea id="pwc-chain" class="input" rows="2" placeholder="-----BEGIN CERTIFICATE-----" style="margin-top:4px;width:100%;font-family:monospace;font-size:11.5px">${esc(existing ? existing.chainPem : "")}</textarea>
        </label>
        <label style="font-size:12.5px">${esc(t("pwCertKeyLbl", "Private key PEM (encrypted in your browser before saving)"))}
          <textarea id="pwc-key" class="input" rows="3" placeholder="${existing && existing.hasPrivateKey ? esc(t("pwCertKeyKeepPh", "Leave empty to keep the existing encrypted private key")) : "-----BEGIN PRIVATE KEY-----"}" style="margin-top:4px;width:100%;font-family:monospace;font-size:11.5px"></textarea>
        </label>
        <div id="pwc-err" style="color:var(--bad,#ef4444);font-size:12.5px"></div>
        <div style="display:flex;justify-content:flex-end;gap:8px">
          <button type="button" id="pwc-save" class="btn primary">${ico("lock", 14)} ${esc(t("pwEncryptSave", "Encrypt & save"))}</button>
        </div>
      </div>`, { width: 620 });

    m.querySelector("#pwc-save").addEventListener("click", async () => {
      const name = m.querySelector("#pwc-name").value.trim();
      if (!name) { m.querySelector("#pwc-err").textContent = t("pwErrCertName", "Enter a certificate name or common name."); return; }
      const fid = m.querySelector("#pwc-folder").value;
      const fkey = vault.getFolderKey(fid);
      const rawKey = m.querySelector("#pwc-key").value.trim();
      const body = {
        id: existing ? existing.id : "",
        folderId: fid,
        cmdbItemId: defCmdb,
        name,
        commonName: m.querySelector("#pwc-cn").value.trim() || name,
        issuer: m.querySelector("#pwc-issuer").value.trim(),
        notAfter: m.querySelector("#pwc-exp").value.trim(),
        certPem: m.querySelector("#pwc-cert").value.trim(),
        chainPem: m.querySelector("#pwc-chain").value.trim(),
      };
      try {
        if (rawKey) {
          const enc = await C.encryptItem(fkey, { privateKeyPem: rawKey }, `cert:${fid}`);
          body.encPrivateKey = { ciphertext: enc.ciphertext, iv: enc.iv };
        }
        await postJson("/api/passwords/certs/save", body);
        toast(t("pwCertSaved", "Certificate saved."), "ok");
        m.close();
        if (again) again();
      } catch (e) {
        m.querySelector("#pwc-err").textContent = String(e.message || e);
      }
    });
  }

  async function revealOrCopyKey(cert, mode) {
    const vault = window.Z9PasswordsVault;
    const C = window.Z9PasswordsCrypto;
    const fkey = vault && vault.getFolderKey(cert.folderId);
    if (!fkey || !cert.encPrivateKey) { toast(t("pwNoFolderKey", "Folder key is not available."), "err"); return; }
    const plain = await C.decryptItem(fkey, cert.encPrivateKey.ciphertext, cert.encPrivateKey.iv, `cert:${cert.folderId}`);
    await postJson("/api/passwords/certs/access", { id: cert.id, action: mode }).catch(() => {});
    if (mode === "copy") {
      await copyText(plain.privateKeyPem || "");
    } else {
      openModal(`${t("pwCertKeyTitle", "Private key")}: ${cert.name}`, `
        <pre style="margin:0;max-height:360px;overflow:auto;padding:10px;background:var(--bg2);border-radius:6px;font-family:monospace;font-size:11.5px;white-space:pre-wrap;word-break:break-all">${esc(plain.privateKeyPem || "")}</pre>`, { width: 580 });
    }
  }

  async function render(box, again) {
    const vault = window.Z9PasswordsVault;
    const res = await fetchJson("/api/passwords/certs");
    const certs = res.certs || [];
    const discovered = res.discovered || [];
    const unlocked = vault && vault.isUnlocked();

    box.innerHTML = `
      <div style="display:grid;gap:12px;max-width:920px">
        <div class="settings-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px">
            <h3 style="margin:0;font-size:15px">${ico("shield", 15)} ${esc(t("pwCertsVaultTitle", "Stored SSL/TLS certificates"))}</h3>
            <button type="button" id="pwc-add-btn" class="btn sm primary" ${unlocked ? "" : "disabled"}>${ico("plus", 13)} ${esc(t("pwCertAddBtn", "Add certificate"))}</button>
          </div>
          ${!unlocked ? `<p class="muted" style="font-size:12px;margin:0 0 8px">${esc(t("pwCertsUnlockHint", "Unlock your password vault to decrypt private keys or add certificates."))}</p>` : ""}
          ${certs.length ? `<div style="display:grid;gap:8px">
            ${certs.map((c, idx) => {
              const r = new Set(c.myRights || []);
              return `<div style="padding:10px;background:var(--bg2);border-radius:6px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
                <div>
                  <strong style="font-size:13px">${esc(c.name)}</strong> ${expiryBadge(c.notAfter)}
                  <div class="muted" style="font-size:11.5px;margin-top:2px">${esc(c.commonName || "")}${c.issuer ? " · " + esc(c.issuer) : ""}${c.cmdbItemId ? " · CMDB: " + esc(c.cmdbItemId) : ""}</div>
                </div>
                <div style="display:flex;gap:5px;flex-wrap:wrap">
                  ${c.certPem ? `<button type="button" class="btn xs" data-pwc-cpem="${idx}">${ico("copy", 12)} PEM</button>` : ""}
                  ${c.hasPrivateKey && unlocked && r.has("read") ? `<button type="button" class="btn xs" data-pwc-rkey="${idx}">${ico("eye", 12)} ${esc(t("pwCertRevealKey", "Private key"))}</button>` : ""}
                  ${c.hasPrivateKey && unlocked ? `<button type="button" class="btn xs primary" data-pwc-ckey="${idx}">${ico("copy", 12)} ${esc(t("pwCertCopyKey", "Copy key"))}</button>` : ""}
                  ${unlocked && r.has("write") ? `<button type="button" class="btn xs" data-pwc-edit="${idx}">${ico("edit", 12)}</button><button type="button" class="btn xs danger" data-pwc-del="${idx}">${ico("trash", 12)}</button>` : ""}
                </div>
              </div>`;
            }).join("")}
          </div>` : `<p class="muted" style="font-size:12.5px;margin:0">${esc(t("pwCertsEmpty", "No certificates stored in your vault yet."))}</p>`}
        </div>

        <div class="settings-card">
          <h3 style="margin:0 0 8px;font-size:14px">${ico("network", 14)} ${esc(t("pwCertsWatchedTitle", "Certificates watched by Z9 (network & Let's Encrypt)"))}</h3>
          ${discovered.length ? `<div style="display:grid;gap:6px">
            ${discovered.map((d) => `<div style="padding:8px 10px;background:var(--bg2);border-radius:6px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:12.5px">
              <div><strong>${esc(d.name)}</strong> <span class="muted">${esc(d.issuer || d.service || "")}</span></div>
              <div><span class="badge" style="font-size:11px;margin-right:6px">${esc(d.source)}</span>${expiryBadge(d.notAfter)}</div>
            </div>`).join("")}
          </div>` : `<p class="muted" style="font-size:12.5px;margin:0">${esc(t("pwCertsWatchedNone", "No network or Let's Encrypt certificates detected yet."))}</p>`}
        </div>
      </div>`;

    box.querySelector("#pwc-add-btn").addEventListener("click", () => openCertModal({}, again));
    box.querySelectorAll("[data-pwc-cpem]").forEach((b) => b.addEventListener("click", () => copyText(certs[Number(b.dataset.pwcCpem)].certPem)));
    box.querySelectorAll("[data-pwc-rkey]").forEach((b) => b.addEventListener("click", () => revealOrCopyKey(certs[Number(b.dataset.pwcRkey)], "open")));
    box.querySelectorAll("[data-pwc-ckey]").forEach((b) => b.addEventListener("click", () => revealOrCopyKey(certs[Number(b.dataset.pwcCkey)], "copy")));
    box.querySelectorAll("[data-pwc-edit]").forEach((b) => b.addEventListener("click", () => openCertModal({ existing: certs[Number(b.dataset.pwcEdit)] }, again)));
    box.querySelectorAll("[data-pwc-del]").forEach((b) => b.addEventListener("click", async () => {
      const c = certs[Number(b.dataset.pwcDel)];
      if (!(await askDelete(c.name))) return;
      await postJson("/api/passwords/certs/delete", { id: c.id });
      again();
    }));
  }

  window.Z9PasswordsCerts = { render, openCertModal, revealOrCopyKey, expiryBadge };
})();
