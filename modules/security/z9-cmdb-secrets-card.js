/* Z9 Control Center — The passwords and certificates of an item, on its page in the CMDB and ITAM. They are in the folders of the password manager. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson } = window.Z9Core;

  async function mount(box, item, again) {
    if (!box || !item || window.Z9PageRights?.().passwords !== true || window.Z9_ENABLED_MODULES?.passwords === false) return;
    await window.Z9Features.load("passwords");
    const V = window.Z9PasswordsVault, Entries = window.Z9PasswordsEntries, Certs = window.Z9PasswordsCerts;
    const key = encodeURIComponent(item.key), match = encodeURIComponent([item.nodeId, item.name, ...(item.ips || [])].filter(Boolean).join(","));

    async function draw() {
      if (V.isOpen()) await V.reload();
      const [{ items }, { certs, seen }] = await Promise.all([fetchJson(`/api/passwords/items?cmdbItemId=${key}`), fetchJson(`/api/passwords/certs?cmdbItemId=${key}&match=${match}`)]);
      const open = V.isOpen(), secure = window.Z9PasswordsCrypto.isSecure();
      const mine = V.items().filter((i) => i.cmdbItemId === item.key), folders = V.writable();
      V.watch(box, draw);
      box.innerHTML = `<section class="settings-card" style="margin:0;gap:8px"><h3 style="margin:0;display:flex;gap:6px;align-items:center;flex-wrap:wrap;font-size:14px">${ico("key", 15)} <span style="flex:1">${esc(t("pwCmdbCardTitle", "Secrets & TLS certificates"))}</span>
          ${open && folders.length ? `<button type="button" class="btn xs" data-add>${ico("plus", 12)} ${esc(t("pwCmdbAddSecret", "Add secret"))}</button><button type="button" class="btn xs" data-add-cert>${ico("shield", 12)} ${esc(t("pwCertAddBtn", "Add certificate"))}</button>` : ""}</h3>
        ${!secure ? `<div class="hint">${esc(t("pwHttpsRequiredTitle", "HTTPS or localhost required"))}</div>` : !open ? `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap"><span class="hint">${esc(t("pwCmdbLockedHint", "{s} secret(s) and {c} certificate(s) linked. Unlock your vault to view secrets you have rights to.", { s: items.length, c: certs.length }))}</span>
          <button type="button" class="btn xs primary" data-unlock>${ico("unlock", 12)} ${esc(t("pwUnlockBtn", "Unlock"))}</button></div>`
          : mine.map((it, i) => `<div data-entry="${i}" style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;border:1px solid var(--border);border-radius:8px;padding:6px 10px"><span style="min-width:0" data-i18n-skip><button type="button" data-open style="all:unset;cursor:pointer;font-weight:700">${esc(Entries.titleOf(it))}</button> <span class="hint">${esc([it.plain?.username, V.nameOf(V.folders().find((f) => f.id === it.folderId))].filter(Boolean).join(" · "))}</span>
            ${it.rotateAt ? `<span class="badge">${esc(t("pwRotateDue", "Rotate"))}: ${esc(it.rotateAt)}</span>` : ""}</span><span style="display:flex;gap:4px">${it.plain?.password ? `<button type="button" class="btn xs" data-copy="password">${ico("copy", 12)} ${esc(t("copyBtn", "Copy"))}</button>` : ""}
            ${it.plain && it.myRights.includes("write") ? `<button type="button" class="btn xs" data-edit aria-label="${esc(t("commonRoleEdit", "Edit"))}" title="${esc(t("commonRoleEdit", "Edit"))}">${ico("edit", 12)}</button>` : ""}</span></div>`).join("") || `<div class="hint">${esc(t("pwCmdbNoSecrets", "No secrets linked to this item yet."))}</div>`}
        ${open ? `<div data-certs style="display:flex;flex-direction:column;gap:6px">${Certs.rows(certs)}</div>` : ""}${Certs.seenRows(seen)}</section>`;
      const team = (folders.find((f) => f.kind === "shared") || folders[0])?.id; // the window asks in which folder, and starts with one of a team
      box.querySelector("[data-unlock]")?.addEventListener("click", () => window.Z9PasswordsUnlock.askOpen(draw));
      box.querySelector("[data-add]")?.addEventListener("click", () => Entries.edit(null, { folderId: team, cmdbItemId: item.key, title: item.name }, draw));
      box.querySelector("[data-add-cert]")?.addEventListener("click", () => Certs.edit(null, { folderId: team, cmdbItemId: item.key }, draw));
      box.querySelectorAll("[data-entry]").forEach((el) => {
        const it = mine[el.dataset.entry];
        Entries.wireCopy(el, it);
        el.querySelector("[data-open]").addEventListener("click", () => Entries.show(it, draw));
        el.querySelector("[data-edit]")?.addEventListener("click", () => Entries.edit(it, {}, draw));
      });
      if (open) Certs.wire(box.querySelector("[data-certs]"), certs, draw);
    }
    try { await draw(); } catch (e) { if (e.key !== "moduleDisabled") box.innerHTML = `<div class="hint" role="alert">${esc(e.message)}</div>`; }
  }

  window.Z9CmdbSecretsCard = { mount };
})();
