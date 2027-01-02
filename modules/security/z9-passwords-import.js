/* Z9 Control Center — Password manager: takes over a CSV file, such as from Excel, Chrome, Edge or KeePass, or the JSON export of Bitwarden. Read and encrypted here. */
(() => {
  "use strict";

  const { t, esc, ico, postJson, toast } = window.Z9Core;
  const V = window.Z9PasswordsVault, C = window.Z9PasswordsCrypto;
  const AT_ONCE = 200;

  // Excel writes the letters of Windows, or UTF-16, unless it is told otherwise.
  function textOf(buffer) {
    const [a, b] = new Uint8Array(buffer);
    if ((a === 0xff && b === 0xfe) || (a === 0xfe && b === 0xff)) return new TextDecoder(a === 0xff ? "utf-16le" : "utf-16be").decode(buffer);
    try { return new TextDecoder("utf-8", { fatal: true }).decode(buffer); } catch (_) { return new TextDecoder("windows-1252").decode(buffer); }
  }

  // Comma, semicolon (Excel in many countries) or tab: what the first line has most of, outside quotes.
  function separatorOf(src) {
    const first = src.replace(/"(?:[^"]|"")*"/g, "").split(/[\r\n]/, 1)[0];
    return [",", ";", "\t"].sort((a, b) => first.split(b).length - first.split(a).length)[0];
  }

  function rowsOf(text) {
    const rows = [], src = text.replace(/^\uFEFF/, ""), between = separatorOf(src);
    let row = [], cell = "", quoted = false;
    const endRow = () => { row.push(cell); if (row.some((c) => c.trim())) rows.push(row); row = []; cell = ""; };
    for (let i = 0; i < src.length; i++) {
      const ch = src[i];
      if (quoted) {
        if (ch !== '"') cell += ch;
        else if (src[i + 1] === '"') { cell += '"'; i++; } else quoted = false;
      } else if (ch === '"') quoted = true;
      else if (ch === between) { row.push(cell); cell = ""; } else if (ch === "\n" || ch === "\r") {
        if (ch === "\r" && src[i + 1] === "\n") i++;
        endRow();
      } else cell += ch;
    }
    if (cell || row.length) endRow();
    return rows;
  }

  // Columns by their names in the exports. What belongs to no field of an entry is kept in its notes.
  const COLUMNS = {
    title: ["name", "title", "account"], url: ["url", "login_uri", "web site", "website", "uri", "address", "link"], username: ["username", "login_username", "user name", "login name", "user", "login", "email", "e-mail"],
    password: ["password", "login_password", "pass"], notes: ["notes", "note", "comments", "comment"], totp: ["login_totp", "totp", "otpauth", "otp", "one-time password"],
  };
  const LEAVE = new Set(["favorite", "reprompt", "type", "last modified", "created", "icon", "uuid", "deletiondate", "archiveddate"]);
  const entry = (kind, f, extra = []) => {
    const notes = [f.notes, ...extra.filter(([, v]) => String(v ?? "").trim()).map(([k, v]) => `${k}: ${v}`)].filter(Boolean).join("\n");
    return { kind, plain: { title: String(f.title || f.url || f.username || t("pwTabImport", "Import")), username: String(f.username || ""), password: String(f.password || ""), url: String(f.url || ""), totp: String(f.totp || ""), notes } };
  };

  // { head, rows, col }: which column holds which field, as far as the headings say. -1: none.
  function readCsv(text) {
    const [head = [], ...rows] = rowsOf(text), names = head.map((h) => h.trim().toLowerCase());
    return { head: head.map((h) => h.trim()), rows, col: Object.fromEntries(Object.entries(COLUMNS).map(([k, all]) => [k, names.indexOf(all.find((n) => names.includes(n)))])) };
  }

  function csvEntries({ head, rows, col }) {
    const names = head.map((h) => h.toLowerCase()), used = new Set(Object.values(col));
    return rows.map((r) => {
      const f = Object.fromEntries(Object.entries(col).map(([k, i]) => [k, i < 0 ? "" : r[i] || ""]));
      return entry(r[names.indexOf("type")] === "note" ? "note" : "login", f, head.map((h, i) => [h, r[i]]).filter((_, i) => !used.has(i) && !LEAVE.has(names[i])));
    }).filter(({ plain: p }) => p.username || p.password || p.notes || p.url);
  }

  function parseJson(text) {
    const data = JSON.parse(text);
    if (data.encrypted) throw new Error(t("pwImportEncrypted", "This export file is encrypted. Export it once more without encryption, and delete the file after the import."));
    const folders = new Map((data.folders || data.collections || []).map((f) => [f.id, f.name]));
    return (Array.isArray(data) ? data : data.items || []).filter((it) => !it.deletedDate).map((it) => {
      const login = it.login || {}, [first, ...more] = (login.uris || []).map((u) => u.uri).filter(Boolean);
      const flat = (o) => Object.entries(o || {}).filter(([, v]) => typeof v !== "object");
      return entry((it.type || 1) === 1 ? "login" : "note", { title: it.name || it.title, url: first || it.url, username: login.username || it.username, password: login.password || it.password, totp: login.totp || it.totp, notes: it.notes },
        [...more.map((u) => ["URL", u]), ...flat(it.card), ...flat(it.identity), ...flat(it.sshKey), ...(it.fields || []).map((f) => [f.name, f.value]), [t("pwOneFolder", "Folder"), folders.get(it.folderId)]]);
    });
  }

  const isJson = (name, text) => /\.json$/i.test(name) || /^\uFEFF?\s*[{[]/.test(text);
  const FIELDS = () => ({ title: t("pwFieldTitle", "Title"), username: t("pwFieldUser", "Username / email"), password: t("pwFieldSecret", "Password / secret"), totp: t("pwTotpCode", "One-time code"), url: t("pwFieldUrl", "Website / address"), notes: t("pwFieldNotes", "Notes") });

  // mine: into the own folder. Otherwise into a team folder of one's choice.
  async function render(box, again, mine) {
    if (!(await window.Z9PasswordsUnlock.gate(box, again))) return;
    const folders = V.writable().filter((f) => (f.kind === "personal") === mine);
    box.innerHTML = `<form class="settings-card" style="max-width:640px;gap:10px;margin:0 auto"><h3 style="margin:0;font-size:15px;display:flex;gap:6px;align-items:center">${ico("upload", 15)} ${esc(t("pwImportTitle", "Import passwords"))}</h3>
      <p class="hint" style="margin:0">${esc(t("pwImportDesc", "Takes any CSV file with headings in its first line, such as from Excel, Chrome, Edge or KeePass, and the JSON export of Bitwarden. Your browser reads and encrypts it before anything is sent to Z9."))}</p>
      <label class="field" ${mine ? "hidden" : ""}><span class="hint">${esc(t("pwImportFolder", "Destination folder"))}</span><select name="folder" data-i18n-skip>${folders.map((f) => `<option value="${esc(f.id)}">${esc(V.nameOf(f))}</option>`).join("")}</select></label>
      <label class="field"><span class="hint">${esc(t("pwImportFile", "Export file (.csv or .json)"))}</span><input name="file" type="file" accept=".csv,.txt,.json"></label>
      <div data-columns hidden></div>
      <div role="status" class="hint">${folders.length ? "" : esc(t("pwErrNoWriteRight", "You do not have permission to change entries in this folder."))}</div><div><button type="submit" class="btn primary" disabled>${ico("upload", 14)} ${esc(t("pwImportBtn", "Encrypt & import"))}</button></div></form>`;
    const form = box.querySelector("form"), say = form.querySelector("[role=status]"), btn = form.querySelector("[type=submit]");
    let found = [];
    const columns = form.querySelector("[data-columns]");
    const ready = () => {
      say.textContent = found.length ? t("pwImportReady", "Ready to encrypt and import {n} entries.", { n: found.length }) : t("pwImportEmpty", "No password entries found in this file.");
      btn.disabled = !found.length || !folders.length;
    };
    function askColumns(csv) {
      columns.hidden = false;
      columns.innerHTML = `<p class="hint" style="margin:0 0 8px">${esc(t("pwImportColumns", "Which column of the file holds what? What you leave out is added to the notes."))}</p><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px" data-i18n-skip>${Object.entries(FIELDS()).map(([k, name]) => `<label class="field"><span class="hint">${esc(name)}</span><select data-col="${k}"><option value="-1">—</option>${csv.head.map((h, i) => `<option value="${i}" ${csv.col[k] === i ? "selected" : ""}>${esc(h || String(i + 1))}</option>`).join("")}</select></label>`).join("")}</div>`;
      columns.querySelectorAll("[data-col]").forEach((s) => s.addEventListener("change", () => { csv.col[s.dataset.col] = Number(s.value); found = csvEntries(csv); ready(); }));
    }
    form.elements.file.addEventListener("change", async (e) => {
      const file = e.target.files[0];
      found = [];
      columns.hidden = true;
      if (!file) { say.textContent = ""; btn.disabled = true; return; }
      try {
        const text = textOf(await file.arrayBuffer());
        if (isJson(file.name, text)) found = parseJson(text);
        else {
          const csv = readCsv(text);
          if (csv.rows.length) askColumns(csv);
          found = csvEntries(csv);
        }
        ready();
      } catch (err) { ready(); if (!(err instanceof SyntaxError)) say.textContent = err.message; }
    });
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const f = folders.find((x) => x.id === form.elements.folder.value), all = found.length;
      btn.disabled = true;
      try {
        while (found.length) {
          const items = await Promise.all(found.slice(0, AT_ONCE).map(async (x) => ({ kind: x.kind, ...(await C.encryptItem(V.key(f.id), x.plain, `folder:${f.id}`)) })));
          await postJson("/api/passwords/items/import", { folderId: f.id, keyVersion: f.keyVersion, items });
          found = found.slice(AT_ONCE); // after a fault, the button goes on with the rest
          say.textContent = t("pwImportProgress", "Encrypted and imported {done} / {total}…", { done: all - found.length, total: all });
        }
        toast(t("pwImportDone", "Imported {n} encrypted entries.", { n: all }));
        form.reset();
        columns.hidden = true;
      } catch (err) { say.textContent = `${say.textContent} ${err.message}`.trim(); btn.disabled = false; }
    });
  }

  window.Z9PasswordsImport = { render };
})();
