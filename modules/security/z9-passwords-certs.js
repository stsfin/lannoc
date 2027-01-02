/* Z9 Control Center — Password manager: TLS certificates with their private key, encrypted here, and those that Z9 has seen on devices. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, toast, copyText, askDelete, press } = window.Z9Core;
  const V = window.Z9PasswordsVault, C = window.Z9PasswordsCrypto;
  const KEY_BLOCK = /-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----/g;

  function expiryBadge(iso) {
    if (!iso) return "";
    const days = Math.floor((new Date(`${iso}T00:00:00Z`).getTime() - Date.now()) / 86400000);
    return `<span class="badge ${days <= 30 ? "warn" : "ok"}" data-i18n-skip>${esc(days < 0 ? t("pwCertExpired", "Expired") : t("pwCertDaysLeft", "{n}d left", { n: days }))} · ${esc(iso)}</span>`;
  }

  const privateKeyOf = async (c) => (await C.decryptItem(V.key(c.folderId), c.encPrivateKey.ciphertext, c.encPrivateKey.iv, `cert:${c.folderId}`)).privateKeyPem;

  // A new certificate (old is null) or a change. Everything but its name is read from the certificate itself, by the server.
  function edit(old, first, saved) {
    const folders = V.writable(), home = old?.folderId || first.folderId || (folders.find((f) => f.kind === "shared") || folders[0])?.id;
    const area = (name, label, value, hint) => `<label class="field"><span class="hint">${esc(label)}</span><textarea name="${name}" rows="5" spellcheck="false" placeholder="${esc(hint)}" style="font-family:ui-monospace,monospace;font-size:11.5px">${esc(value)}</textarea></label>`;
    const d = V.dialog({
      title: old ? t("pwCertEditTitle", "Edit TLS certificate") : t("pwCertAddTitle", "Add TLS certificate"), icon: "shield", width: 640, html: `<form style="display:flex;flex-direction:column;gap:10px" data-i18n-skip>
        ${area("pem", t("pwCertPemLbl", "Certificate PEM (public)"), old?.certPem || "", "-----BEGIN CERTIFICATE-----")}
        ${area("key", t("pwCertKeyLbl", "Private key PEM (encrypted in your browser before saving)"), "", old?.encPrivateKey ? t("pwCertKeyKeepPh", "Leave empty to keep the existing encrypted private key") : "-----BEGIN PRIVATE KEY-----")}
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px"><label class="field"><span class="hint">${esc(t("pwCertNameLbl", "Certificate name"))}</span><input name="name" maxlength="140" value="${esc(old?.name || first.name || "")}"></label>
          <label class="field"><span class="hint">${esc(t("pwOneFolder", "Folder"))}</span><select name="folder">${folders.map((f) => `<option value="${esc(f.id)}" ${f.id === home ? "selected" : ""}>${esc(V.nameOf(f))}</option>`).join("")}</select></label></div>
        <div role="alert" class="hint" style="color:var(--amber)"></div><div style="text-align:end"><button type="submit" class="btn primary">${ico("lock", 14)} ${esc(t("pwEncryptSave", "Encrypt & save"))}</button></div></form>`,
    });
    const form = d.el.querySelector("form"), { pem, key } = form.elements;
    // A file with both in it: the private key goes into its own field, and never to the server in clear.
    pem.addEventListener("input", () => {
      const found = pem.value.match(KEY_BLOCK);
      if (!found) return;
      key.value = found.join("\n");
      pem.value = pem.value.replace(KEY_BLOCK, "").trim();
    });
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(form)), f = folders.find((x) => x.id === v.folder), btn = form.querySelector("[type=submit]");
      btn.disabled = true;
      try {
        const privateKeyPem = v.key.trim() || (old?.encPrivateKey && old.folderId !== f.id ? await privateKeyOf(old) : ""); // another folder has another key
        await postJson("/api/passwords/certs/save", {
          id: old?.id || "", version: old?.version, folderId: f.id, keyVersion: f.keyVersion, name: v.name.trim(), certPem: v.pem.trim(), cmdbItemId: old ? old.cmdbItemId : first.cmdbItemId || "",
          ...(privateKeyPem ? { encPrivateKey: await C.encryptItem(V.key(f.id), { privateKeyPem }, `cert:${f.id}`) } : {}),
        });
        toast(t("pwCertSaved", "Certificate saved."));
        d.close();
        await saved();
      } catch (err) { form.querySelector("[role=alert]").textContent = err.message; btn.disabled = false; }
    });
  }

  async function copyKey(c) {
    await copyText(await privateKeyOf(c));
    V.note("cert", c.id, "copy");
  }
  async function showKey(c) {
    const pem = await privateKeyOf(c);
    V.note("cert", c.id, "open");
    V.dialog({ title: `${t("pwCertKeyTitle", "Private key")}: ${c.name}`, width: 640, html: `<pre style="margin:0;white-space:pre-wrap;overflow-wrap:anywhere;font-size:11.5px" data-i18n-skip>${esc(pem)}</pre>` });
  }

  // The rows of some certificates. again() is called after a change.
  const rows = (certs) => certs.map((c, i) => {
    const key = c.encPrivateKey && V.key(c.folderId), btn = (what, icon, text, cls = "") => `<button type="button" class="btn xs ${cls}" data-cert="${i}" data-do="${what}" title="${esc(text)}" aria-label="${esc(text)}">${ico(icon, 12)}`;
    return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;border:1px solid var(--border);border-radius:8px;padding:8px 10px">
      <div style="min-width:0" data-i18n-skip><b style="overflow-wrap:anywhere">${esc(c.name)}</b> ${expiryBadge(c.notAfter)}<div class="hint">${esc([c.commonName !== c.name ? c.commonName : "", c.issuer, V.nameOf(V.folders().find((f) => f.id === c.folderId))].filter(Boolean).join(" · "))}</div></div>
      <div style="display:flex;gap:5px;flex-wrap:wrap">${btn("pem", "copy", t("pwCertPemLbl", "Certificate PEM (public)"))} PEM</button>
        ${key && c.myRights.includes("read") ? `${btn("show", "eye", t("pwCertRevealKey", "Private key"))} ${esc(t("pwCertRevealKey", "Private key"))}</button>` : ""}${key ? `${btn("key", "key", t("pwCertCopyKey", "Copy key"))} ${esc(t("pwCertCopyKey", "Copy key"))}</button>` : ""}
        ${c.myRights.includes("write") && V.key(c.folderId) ? `${btn("edit", "edit", t("commonRoleEdit", "Edit"))}</button>${btn("del", "trash", t("deleteBtn", "Delete"), "danger")}</button>` : ""}</div></div>`;
  }).join("");
  function wire(box, certs, again) {
    const run = { pem: (c) => copyText(c.certPem), show: showKey, key: copyKey, edit: (c) => edit(c, {}, again), del: async (c) => {
      if (!(await askDelete(c.name))) return;
      await postJson("/api/passwords/certs/delete", { id: c.id });
      await again();
    } };
    box.querySelectorAll("[data-cert]").forEach((b) => press(b, () => run[b.dataset.do](certs[b.dataset.cert])));
  }
  const seenRows = (seen) => seen.map((c) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;border:1px solid var(--border);border-radius:8px;padding:6px 10px" data-i18n-skip><span style="min-width:0;overflow-wrap:anywhere"><b>${esc(c.name)}</b> <span class="hint">${esc(c.issuer)}</span></span>${expiryBadge(c.notAfter)}</div>`).join("");

  async function render(box, again) {
    if (!(await window.Z9PasswordsUnlock.gate(box, again))) return;
    const { certs, seen } = await fetchJson("/api/passwords/certs");
    const part = (icon, title, body, button = "") => `<div class="settings-card" style="gap:8px"><div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap"><h3 style="margin:0;font-size:14px;display:flex;gap:6px;align-items:center">${ico(icon, 15)} ${esc(title)}</h3>${button}</div>${body}</div>`;
    const none = (text) => `<p class="hint" style="margin:0">${esc(text)}</p>`;
    box.innerHTML = `<div style="display:flex;flex-direction:column;gap:12px;max-width:960px">${part("shield", t("pwCertsVaultTitle", "Stored SSL/TLS certificates"), rows(certs) || none(t("pwCertsEmpty", "No certificates stored in your vault yet.")),
      V.writable().length ? `<button type="button" class="btn sm primary" data-add>${ico("plus", 13)} ${esc(t("pwCertAddBtn", "Add certificate"))}</button>` : "")}
      ${window.Z9PageRights?.().only ? "" : part("network", t("pwCertsWatchedTitle", "Certificates watched by Z9 (network & Let's Encrypt)"), seenRows(seen) || none(t("pwCertsWatchedNone", "No network or Let's Encrypt certificates detected yet.")))}</div>`;
    wire(box, certs, again);
    box.querySelector("[data-add]")?.addEventListener("click", () => edit(null, {}, again));
  }

  window.Z9PasswordsCerts = { render, edit, rows, wire, seenRows };
})();
