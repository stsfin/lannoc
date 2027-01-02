/* Z9 Control Center — Password manager: the list with the team folders and the passwords in them, or with the own passwords (My passwords). */
(() => {
  "use strict";

  const { t, esc, ico, press } = window.Z9Core;
  const V = window.Z9PasswordsVault, Entries = window.Z9PasswordsEntries;
  const OPEN_ALL = 40; // up to so many passwords, all folders are open at first
  const fresh = () => ({ open: null, q: "", sort: { key: "title", dir: 1 } });
  const at = { mine: fresh(), team: fresh() }; // what is open in each, until the page is left
  const COLUMNS = () => [
    ["title", t("commonAppsColName", "Name"), Entries.titleOf],
    ["", t("colActions", "Actions")],
    ["user", t("pwFieldUser", "Username / email"), (it) => it.plain?.username || ""],
    ["kind", t("pwFieldKind", "Type"), (it) => Entries.kindName(it)],
    ["changed", t("pwLogChanged", "Changed"), (it) => it.updatedAt],
    ["otp", "OTP", (it) => (window.Z9PasswordsTotp.read(it.plain?.totp) ? "0" : "1")],
    ["", ""],
  ];
  const small = (data, icon, name, off = false) => `<button type="button" class="btn xs" ${data} ${off ? "disabled" : ""} title="${esc(name)}" aria-label="${esc(name)}">${ico(icon, 13)}</button>`;
  const group = (body) => `<div style="display:flex;gap:4px;justify-content:flex-end">${body}</div>`;

  async function render(box, again, mine) {
    if (!(await window.Z9PasswordsUnlock.gate(box, again))) return;
    const now = mine ? at.mine : at.team, Folders = window.Z9PasswordsFolders, { mayShare, mayCreate, admin } = V.status();
    const folders = V.folders().filter((f) => (f.kind === "personal") === mine).sort((a, b) => V.nameOf(a).localeCompare(V.nameOf(b)));
    const inside = (f) => V.items().filter((i) => i.folderId === f.id);
    if (!now.open) now.open = new Set(folders.reduce((n, f) => n + inside(f).length, 0) <= OPEN_ALL ? folders.map((f) => f.id) : []);
    const mayAdd = (f) => V.can(f, "write") && V.key(f.id);
    const addFolder = () => Folders.create((id) => { now.open.add(id); again(); });
    const buttons = `${mayCreate && !mine ? `<button type="button" class="btn sm ${folders.length ? "" : "primary"}" data-new-folder>${ico("folder", 13)} ${esc(t("pwNewFolderTitle", "New shared folder"))}</button>` : ""}
      ${admin && !mine ? `<button type="button" class="btn sm" data-creators>${ico("users", 13)} ${esc(t("pwCreators", "Who may make team folders"))}</button>` : ""}`;
    box.innerHTML = folders.length ? `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px"><input type="search" data-q value="${esc(now.q)}" placeholder="${esc(t("pwSearchPh", "Search vault…"))}" aria-label="${esc(t("pwSearchPh", "Search vault…"))}" style="flex:1 1 220px;min-width:0;max-width:420px">
        ${folders.some(mayAdd) ? `<button type="button" class="btn sm primary" data-new>${ico("plus", 13)} ${esc(t("pwNewEntry", "New entry"))}</button>` : ""}${buttons}</div><div class="table-card" style="overflow-x:auto;margin:0" data-list></div>`
      : `<div class="settings-card" style="max-width:620px;margin:0 auto"><p class="hint" style="margin:0">${esc(mayCreate ? t("pwTeamEmpty", "There is no team folder yet. Make one, and choose which accounts and groups may use or change its passwords.") : t("pwTeamNone", "Nobody has shared a folder with you yet."))}</p><div style="display:flex;gap:6px;flex-wrap:wrap">${buttons}</div></div>`;
    press(box.querySelector("[data-creators]"), Folders.creators);
    press(box.querySelector("[data-new-folder]"), addFolder);
    if (!folders.length) return;

    const list = box.querySelector("[data-list]"), columns = COLUMNS();
    const write = (folderId) => Entries.edit(null, { folderId }, (_id, f) => { now.open.add(f); again(); });
    const entryRow = (it) => {
      const p = it.plain, may = (right) => it.myRights.includes(right), name = Entries.titleOf(it), copy = t("copyBtn", "Copy"), due = it.rotateAt && it.rotateAt <= new Date().toISOString().slice(0, 10);
      return `<tr data-item="${esc(it.id)}"><td style="${mine ? "" : "padding-inline-start:38px"}"><button type="button" data-open style="all:unset;cursor:pointer;font-weight:600;overflow-wrap:anywhere">${ico(Entries.iconOf(it), 13)} ${esc(name)}</button>${due ? ` <span class="badge warn">${esc(t("pwRotateDue", "Rotate"))}</span>` : ""}</td>
        <td><div style="display:flex;gap:4px">${small(`data-copy="username"`, "user", `${copy}: ${t("pwFieldUser", "Username / email")}`, !p?.username)}${small(`data-copy="password"`, "key", `${copy}: ${t("pwFieldSecret", "Password / secret")}`, !p?.password)}
          ${small("data-go", "external", `${t("commonOpenLinkBtn", "Open")}: ${t("pwFieldUrl", "Website / address")}`, !Entries.webOf(p))}</div></td>
        <td style="overflow-wrap:anywhere">${esc(p?.username || "")}</td><td>${esc(Entries.kindName(it))}</td><td style="white-space:nowrap">${esc(window.Z9I18n.formatDate(it.updatedAt))}</td>
        <td>${window.Z9PasswordsTotp.read(p?.totp) ? small(`data-copy="totp"`, "check", `${copy}: ${t("pwTotpCode", "One-time code")}`) : ""}</td>
        <td>${group(`${p && may("write") ? small("data-edit", "edit", t("commonRoleEdit", "Edit")) : ""}${may("write") ? small("data-del", "trash", t("deleteBtn", "Delete")) : ""}`)}</td></tr>`;
    };
    const folderRow = (f, count, open) => `<tr data-folder="${esc(f.id)}"><td colspan="${columns.length - 1}"><button type="button" data-toggle aria-expanded="${open}" style="all:unset;cursor:pointer;font-weight:700">${ico(open ? "chevronDown" : "chevronRight", 13)} ${ico("folder", 14)} ${esc(f.name)}</button> <span class="hint">${count}</span></td>
      <td>${group(`${mayAdd(f) ? small("data-add", "plus", t("pwNewEntry", "New entry")) : ""}${f.myRights.includes("share") && mayShare ? small("data-access", "users", `${t("pwShareFolderTitle", "Folder access")}: ${f.name}`) : ""}`)}</td></tr>`;

    function draw() {
      const q = now.q.trim().toLowerCase(), value = columns.find(([key]) => key === now.sort.key)[2];
      const rows = folders.map((f) => {
        const hits = inside(f).filter((it) => !q || [it.plain?.title, it.plain?.username, it.plain?.url, it.plain?.notes].join("\n").toLowerCase().includes(q))
          .sort((a, b) => now.sort.dir * value(a).localeCompare(value(b)) || Entries.titleOf(a).localeCompare(Entries.titleOf(b)));
        if (q && !hits.length) return "";
        const open = mine || !!q || now.open.has(f.id);
        const none = `<tr><td colspan="${columns.length}" class="hint" style="cursor:default;${mine ? "" : "padding-inline-start:38px"}">${esc(!V.key(f.id) ? t("pwKeyWait", "You may open this folder, but you do not have its key yet. You get it as soon as somebody who manages the folder opens Z9.") : t("pwEmptyFolder", "No entries in this folder yet."))}</td></tr>`;
        return (mine ? "" : folderRow(f, hits.length, open)) + (open ? (V.key(f.id) && hits.map(entryRow).join("")) || none : "");
      }).join("");
      list.innerHTML = `<table class="inv-table"><thead><tr>${columns.map(([key, label]) => (key ? `<th aria-sort="${key !== now.sort.key ? "none" : now.sort.dir > 0 ? "ascending" : "descending"}"><button type="button" data-sort="${key}" style="all:unset;cursor:pointer;white-space:nowrap">${esc(label)}${key === now.sort.key ? (now.sort.dir > 0 ? " ▲" : " ▼") : ""}</button></th>` : `<th>${esc(label)}</th>`)).join("")}</tr></thead>
        <tbody data-i18n-skip>${rows || `<tr><td colspan="${columns.length}" class="hint" style="cursor:default">${esc(t("navNothing", "Nothing found."))}</td></tr>`}</tbody></table>`;
      list.querySelectorAll("[data-sort]").forEach((b) => b.addEventListener("click", () => {
        now.sort = { key: b.dataset.sort, dir: b.dataset.sort === now.sort.key ? -now.sort.dir : 1 };
        draw();
        list.querySelector(`[data-sort="${now.sort.key}"]`).focus();
      }));
      const click = (tr, sel, run) => tr.querySelector(sel)?.addEventListener("click", (e) => { e.stopPropagation(); run(); });
      list.querySelectorAll("tr[data-folder]").forEach((tr) => {
        const f = folders.find((x) => x.id === tr.dataset.folder);
        const toggle = () => { if (!now.open.delete(f.id)) now.open.add(f.id); draw(); list.querySelector(`tr[data-folder="${f.id}"] [data-toggle]`).focus(); };
        tr.addEventListener("click", toggle);
        click(tr, "[data-toggle]", toggle);
        click(tr, "[data-add]", () => write(f.id));
        click(tr, "[data-access]", () => Folders.access(f, again));
      });
      list.querySelectorAll("tr[data-item]").forEach((tr) => {
        const it = V.items().find((x) => x.id === tr.dataset.item), show = () => Entries.show(it, again);
        tr.querySelectorAll("td button").forEach((b) => b.addEventListener("click", (e) => e.stopPropagation()));
        tr.addEventListener("click", () => { if (!String(getSelection())) show(); });
        tr.querySelector("[data-open]").addEventListener("click", show);
        Entries.wireCopy(tr, it);
        tr.querySelector("[data-go]").addEventListener("click", () => window.open(Entries.webOf(it.plain), "_blank", "noopener,noreferrer"));
        tr.querySelector("[data-edit]")?.addEventListener("click", () => Entries.edit(it, {}, again));
        press(tr.querySelector("[data-del]"), () => Entries.remove(it, again));
      });
    }
    box.querySelector("[data-q]").addEventListener("input", (e) => { now.q = e.target.value; draw(); });
    box.querySelector("[data-new]")?.addEventListener("click", () => {
      const may = folders.filter(mayAdd);
      write((may.find((f) => now.open.has(f.id)) || may[0]).id);
    });
    draw();
  }

  window.Z9PasswordsList = { render };
})();