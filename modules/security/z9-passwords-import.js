/* Z9 Control Center — Client-side CSV/JSON password importer (Bitwarden, Chrome/Edge, KeePass CSV).
 * Parses files strictly in the browser and encrypts each entry with the target folder key before uploading. */
(() => {
  "use strict";

  const { t, esc, ico, postJson, toast } = window.Z9Core;

  function parseCsv(text) {
    const rows = [];
    let row = [], cell = "", inQ = false;
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (inQ) {
        if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; }
        else if (ch === '"') inQ = false;
        else cell += ch;
      } else if (ch === '"') inQ = true;
      else if (ch === ",") { row.push(cell); cell = ""; }
      else if (ch === "\n" || ch === "\r") {
        if (ch === "\r" && text[i + 1] === "\n") i++;
        row.push(cell);
        if (row.some((c) => c.trim())) rows.push(row);
        row = []; cell = "";
      } else cell += ch;
    }
    if (cell.length || row.length) {
      row.push(cell);
      if (row.some((c) => c.trim())) rows.push(row);
    }
    if (rows.length < 2) return [];
    const hdr = rows[0].map((h) => h.trim().toLowerCase());
    const idx = (...names) => {
      for (const n of names) { const i = hdr.indexOf(n); if (i >= 0) return i; }
      return -1;
    };
    const iName = idx("name", "title", "account", "group");
    const iUrl = idx("url", "login_uri", "web site", "website", "uri");
    const iUser = idx("username", "login_username", "user name", "user", "login");
    const iPass = idx("password", "login_password", "pass");
    const iNotes = idx("notes", "note", "comments", "comment");
    const iTotp = idx("login_totp", "totp");
    return rows.slice(1).map((r) => ({
      kind: "login",
      title: (iName >= 0 ? r[iName] : "") || (iUrl >= 0 ? r[iUrl] : "") || "Imported entry",
      url: iUrl >= 0 ? r[iUrl] : "",
      username: iUser >= 0 ? r[iUser] : "",
      password: iPass >= 0 ? r[iPass] : "",
      totp: iTotp >= 0 ? r[iTotp] : "",
      notes: iNotes >= 0 ? r[iNotes] : "",
    })).filter((e) => e.title || e.username || e.password);
  }

  function parseEntries(filename, text) {
    if (filename.toLowerCase().endsWith(".json") || text.trim().startsWith("{")) {
      const data = JSON.parse(text);
      const list = Array.isArray(data.items) ? data.items : Array.isArray(data) ? data : [];
      return list.map((it) => {
        const login = it.login || {};
        const uri = Array.isArray(login.uris) && login.uris[0] ? (login.uris[0].uri || "") : (it.url || "");
        return {
          kind: it.type === 2 ? "note" : "login",
          title: String(it.name || it.title || uri || "Imported entry"),
          url: String(uri),
          username: String(login.username || it.username || ""),
          password: String(login.password || it.password || ""),
          totp: String(login.totp || it.totp || ""),
          notes: String(it.notes || ""),
        };
      }).filter((e) => e.title || e.password || e.notes);
    }
    return parseCsv(text);
  }

  async function render(box, again) {
    const vault = window.Z9PasswordsVault;
    if (!vault || !vault.isUnlocked()) {
      box.innerHTML = `<div class="settings-card"><p class="muted" style="font-size:13px">${esc(t("pwImportUnlockFirst", "Unlock your password vault first to import entries."))}</p></div>`;
      return;
    }
    const writable = vault.getFolders().filter((f) => (f.myRights || []).includes("write") && vault.getFolderKey(f.id));
    box.innerHTML = `
      <div class="settings-card" style="max-width:680px">
        <h3 style="margin:0 0 6px;font-size:15px">${ico("upload", 15)} ${esc(t("pwImportTitle", "Import passwords"))}</h3>
        <p class="muted" style="font-size:12.5px;margin:0 0 12px">${esc(t("pwImportDesc", "Import from Bitwarden (JSON or CSV), Chrome / Edge CSV, or KeePass CSV. Files are parsed and encrypted in your browser before anything is sent to Z9."))}</p>
        <div style="display:grid;gap:10px">
          <label style="font-size:12.5px">${esc(t("pwImportFolder", "Destination folder"))}
            <select id="pw-imp-folder" class="input" style="margin-top:4px;width:100%">
              ${writable.map((f) => `<option value="${esc(f.id)}">${esc(f.name)} (${esc(f.kind === "personal" ? t("pwPersonal", "Personal") : t("pwShared", "Shared"))})</option>`).join("")}
            </select>
          </label>
          <label style="font-size:12.5px">${esc(t("pwImportFile", "Export file (.csv or .json)"))}
            <input id="pw-imp-file" type="file" accept=".csv,.json" class="input" style="margin-top:4px;width:100%" />
          </label>
          <div id="pw-imp-preview" class="muted" style="font-size:12.5px"></div>
          <div>
            <button type="button" id="pw-imp-run" class="btn primary" disabled>${ico("upload", 14)} ${esc(t("pwImportBtn", "Encrypt & import"))}</button>
          </div>
        </div>
      </div>`;

    let parsed = [];
    const fileEl = box.querySelector("#pw-imp-file");
    const prevEl = box.querySelector("#pw-imp-preview");
    const runBtn = box.querySelector("#pw-imp-run");

    fileEl.addEventListener("change", async () => {
      parsed = [];
      runBtn.disabled = true;
      const f = fileEl.files && fileEl.files[0];
      if (!f) return;
      try {
        parsed = parseEntries(f.name, await f.text());
        prevEl.textContent = parsed.length
          ? t("pwImportReady", "Ready to encrypt and import {n} entries.", { n: parsed.length })
          : t("pwImportEmpty", "No password entries found in this file.");
        runBtn.disabled = !parsed.length || !writable.length;
      } catch (err) {
        prevEl.textContent = String(err.message || err);
      }
    });

    runBtn.addEventListener("click", async () => {
      const fid = box.querySelector("#pw-imp-folder").value;
      const fkey = vault.getFolderKey(fid);
      if (!fkey || !parsed.length) return;
      runBtn.disabled = true;
      let ok = 0;
      for (const entry of parsed) {
        const enc = await window.Z9PasswordsCrypto.encryptItem(fkey, entry, `folder:${fid}`);
        await postJson("/api/passwords/items/save", {
          folderId: fid,
          kind: entry.kind,
          ciphertext: enc.ciphertext,
          iv: enc.iv,
        });
        ok++;
        prevEl.textContent = t("pwImportProgress", "Encrypted and imported {done} / {total}…", { done: ok, total: parsed.length });
      }
      toast(t("pwImportDone", "Imported {n} encrypted entries.", { n: ok }), "ok");
      await vault.reloadData();
      again();
    });
  }

  window.Z9PasswordsImport = { render, parseCsv, parseEntries };
})();
