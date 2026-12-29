/* Z9 Control Center — The settings card for the private CA: its root certificate and key backup, and the certificates signed with it. */
(() => {
  "use strict";

  const { t, esc, ico, toast, trMsg, postConfirmed, saveFile, newSettingsCard, keepCard, drawCard, loadOrSay, press } = window.Z9Core;

  const cardTitle = () => t("privCaTitle", "Private CA for Your LAN");
  const savePem = (name, text) => saveFile(name, new Blob([text], { type: "application/x-pem-file" }));
  const askPassphrase = (text) => window.Z9UI.prompt(text, "", { title: cardTitle(), type: "password" });

  async function mountCaCard(fresh) {
    const card = newSettingsCard("settings-v62-ca-card", "security");
    if (!card) return;
    const st = await loadOrSay(card, `${ico("lock", 16)} ${esc(cardTitle())}`, "/api/v62/ca/status", mountCaCard);
    if (!st) return;
    const until = (iso) => esc(t("caUntil", "valid until {date}", { date: String(iso || "").slice(0, 10) }));
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${ico("lock", 16)} ${esc(cardTitle())}</h3>
        <span class="badge ${st.expired ? "err" : st.initialized ? "ok" : ""}">${esc(st.expired ? t("tlsRadarSevExpired", "expired") : st.initialized ? t("webhookActive", "Active") : t("caNotSet", "Not set up"))}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("privCaDesc", "Create your own root certificate and sign HTTPS certificates for switches, NAS and printers with it. Computers that have the root certificate installed trust them."))}</div>
      ${!st.initialized || st.expired ? `
        ${st.expired ? `<div class="hint" style="margin-bottom:8px;color:var(--warn,#f59e0b)">${esc(t("caErrExpired", "The root certificate has expired. Set up a new root CA."))}</div>` : ""}
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="v62-ca-cn" type="text" value="Z9 Control Center Internal Root CA" maxlength="64" style="flex:1;min-width:200px" />
          <button type="button" class="btn xs primary" id="v62-ca-init">${esc(t("privCaInit", "Initialize Root CA"))}</button>
          <button type="button" class="btn xs" id="v62-ca-import-key">${esc(t("caKeyImportBtn", "Restore Root Key"))}</button>
          <input id="v62-ca-import-file" type="file" accept=".enc" style="display:none" />
        </div>
      ` : `
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:11.5px">
          <span class="hint" style="flex:1;min-width:200px;margin:0"><strong>${esc(st.root_cn)}</strong> · ${until(st.expires_at)}<br><code style="font-size:10px;word-break:break-all">SHA-256 ${esc(st.fingerprint_sha256)}</code></span>
          <button type="button" class="btn xs" id="v62-ca-root">${ico("download", 12)} ${esc(t("caRootDl", "Download root certificate"))}</button>
          <a class="btn xs" href="/api/v62/ca/crl.pem" target="_blank" rel="noopener">${ico("download", 12)} ${esc(t("caCrlDl", "CRL (.pem)"))}</a>
          <button type="button" class="btn xs" id="v62-ca-export-key">${ico("key", 12)} ${esc(t("caKeyExportBtn", "Backup Root Key"))}</button>
          <button type="button" class="btn xs" id="v62-ca-import-key">${esc(t("caKeyImportBtn", "Restore Root Key"))}</button>
          <input id="v62-ca-import-file" type="file" accept=".enc" style="display:none" />
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <input id="v62-crt-cn" type="text" placeholder="${esc(t("caNamePh", "Name or IP address"))}" aria-label="${esc(t("caNamePh", "Name or IP address"))}" style="flex:1;min-width:170px" />
          <input id="v62-crt-sans" type="text" placeholder="${esc(t("caSansPh", "More names or IP addresses, separated by commas"))}" aria-label="${esc(t("caSansPh", "More names or IP addresses, separated by commas"))}" style="flex:1;min-width:170px" />
          <button type="button" class="btn xs primary" id="v62-crt-issue">${esc(t("privCaIssue", "Issue Cert"))}</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px;max-height:280px;overflow:auto">
          ${(st.certs || []).map((c) => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
              <div><strong>${esc(c.common_name)}</strong> <span class="badge ${c.status === "active" && c.days_left >= 0 ? "ok" : "err"}">${esc(c.status !== "active" ? t("caRevoked", "revoked") : c.days_left < 0 ? t("tlsRadarSevExpired", "expired") : t("webhookActive", "Active"))}</span> <span class="hint">${until(c.expires_at)}</span>${c.status === "active" && c.days_left >= 0 && c.days_left < 30 ? ` <span class="badge warn">${esc(t("ipamDays", "{n} days", { n: c.days_left }))}</span>` : ""}</div>
              ${c.status === "active" ? `<button type="button" class="btn xs v62-crt-rev" data-cid="${esc(c.cert_id)}" data-name="${esc(c.common_name)}">${esc(t("caRevokeBtn", "Mark as revoked"))}</button>` : ""}
            </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("privCaNone", "No internal certificates issued yet."))}</div>`}
        </div>
      `}
    `, fresh);

    const val = (id) => card.querySelector(`#v62-${id}`).value;
    const work = (id, fn) => press(card.querySelector(`#v62-${id}`), fn);
    work("ca-init", async () => {
      if (await postConfirmed("/api/v62/ca/init", { root_cn: val("ca-cn") }, cardTitle())) await mountCaCard(true);
    });
    work("ca-root", () => savePem("z9-root-ca.crt", st.root_pem));
    work("ca-export-key", async () => {
      const passphrase = await askPassphrase(t("caKeyPassPrompt", "Enter a passphrase (at least 8 characters) for the root key backup:"));
      if (!passphrase) return;
      const r = await postConfirmed("/api/v62/ca/export-key", { passphrase }, cardTitle());
      if (r) saveFile(r.filename || "z9-private-ca-root.enc", new Blob([Uint8Array.from(atob(r.data_b64), (ch) => ch.charCodeAt(0))]));
    });
    const file = card.querySelector("#v62-ca-import-file");
    card.querySelector("#v62-ca-import-key").addEventListener("click", () => file.click());
    file.addEventListener("change", async () => {
      const f = file.files[0];
      if (!f) return;
      const data = new Uint8Array(await f.arrayBuffer());
      file.value = "";
      if (st.initialized && !(await window.Z9UI.confirm(t("caErrReplace", "This server already has a root certificate. If the backup holds another one, it replaces this one, and the key of this one is gone for good."), { danger: true }))) return;
      const passphrase = await askPassphrase(t("caKeyPassRestore", "Enter the passphrase of this root key backup:"));
      if (!passphrase) return;
      try {
        if (await postConfirmed("/api/v62/ca/import-key", { data_b64: btoa([...data].map((b) => String.fromCharCode(b)).join("")), passphrase, replace: Boolean(st.initialized) }, cardTitle())) await mountCaCard(true);
      } catch (e) { toast(trMsg(e.message), "err"); }
    });
    work("crt-issue", async () => {
      const r = await postConfirmed("/api/v62/ca/issue", { common_name: val("crt-cn"), sans: val("crt-sans") }, cardTitle());
      if (!r) return;
      const name = r.cert.common_name.replace(/^\*/, "wildcard").replace(/[^\w.-]/g, "_");
      savePem(`${name}.crt`, r.cert_pem);
      savePem(`${name}.key`, r.key_pem);
      toast(t("caIssued", "Certificate and key downloaded. The key is not stored here, so keep it safe."), "ok");
      await mountCaCard(true);
    });
    card.querySelectorAll(".v62-crt-rev").forEach((b) => press(b, async () => {
      if (!(await window.Z9UI.confirm(t("caRevokeQ", "Mark {name} as revoked? It goes on the revocation list (CRL). Devices that do not read that list accept the certificate until it expires.", { name: b.dataset.name }), { danger: true }))) return;
      if (await postConfirmed("/api/v62/ca/revoke", { cert_id: b.dataset.cid }, cardTitle())) await mountCaCard();
    }));
  }

  keepCard(mountCaCard);
  window.Z9Help.registerTopic("private_ca", "privCaHelpTPrivateCa", "Private CA", [
      ["privCaHelpPrivateCa1", "Cloud backups do not include the Private CA root key by default. Use Encrypted Key Backup (Step-Up required) to export a passphrase-protected copy of private_ca/root.key.pem so you can restore the CA without reinstalling a new root on every device."],
      ["privCaHelpPrivateCa2", "Revoked certificates are published in the signed X.509 v2 Certificate Revocation List at /api/v62/ca/crl.pem and /api/v62/ca/crl.der so clients and proxies checking the CRL reject revoked certificates immediately."],
  ], () => {
      const card = document.getElementById("settings-v62-ca-card");
      return Boolean(card && !card.classList.contains("hidden") && card.offsetParent && document.activeElement && card.contains(document.activeElement));
  });
})();
