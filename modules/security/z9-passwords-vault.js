/* Z9 Control Center — Password manager: the opened vault of this page. Keys and decrypted entries are only here, in the memory of the page, and go
 * when the vault is locked. The pages are in the files beside it: unlock, entries, folders, certs, shares, tokens, import, log. */
(() => {
  "use strict";

  const { t, fetchJson, postJson, toast } = window.Z9Core;
  const C = window.Z9PasswordsCrypto;
  const IDLE = 15 * 60 * 1000;
  const S = { status: null, open: false, privateKey: null, personalKey: null, keys: new Map(), folders: [], items: [], used: 0 };
  const dialogs = new Set(); // what closes each open window with secrets
  let watching = []; // [box, again] of the parts of the page that show something of the vault

  function lock(why = "") {
    Object.assign(S, { status: null, open: false, privateKey: null, personalKey: null, folders: [], items: [] });
    S.keys.clear();
    [...dialogs].forEach((close) => close());
    if (why) toast(why, "info");
    const shown = watching.filter(([box]) => box.isConnected);
    watching = [];
    shown.forEach(([box, again]) => { box.textContent = ""; again(); });
  }

  // For what happens in one window and another one shows too.
  const drawAll = () => watching.filter(([box]) => box.isConnected).forEach(([, again]) => again());

  const loadStatus = async () => { S.status = await fetchJson("/api/passwords/status"); return S.status; };

  async function opened(keys) {
    Object.assign(S, { open: true, privateKey: keys.privateKey, personalKey: keys.personalKey, used: Date.now() });
    await loadStatus();
    await reload();
  }

  // The key of a folder for people who got a right in it, but have no key yet. Only somebody with the key can give it, so this is done here.
  async function giveKeys(f) {
    const missing = Object.entries(f.missing || {}), key = S.keys.get(f.id);
    if (!missing.length || !key) return;
    const keys = {};
    for (const [name, pub] of missing) keys[name] = await C.wrapFolderKeyFor(key, pub);
    await postJson("/api/passwords/folders/keys", { folderId: f.id, keyVersion: f.keyVersion, keys });
  }

  async function reload() {
    const [{ folders }, { items }] = await Promise.all([fetchJson("/api/passwords/folders"), fetchJson("/api/passwords/items")]);
    const keys = new Map();
    for (const f of folders) {
      try {
        if (f.kind === "personal") keys.set(f.id, S.personalKey);
        else if (f.wrappedKey) keys.set(f.id, await C.unwrapFolderKey(f.wrappedKey, S.privateKey));
      } catch (_) { /* a key of another vault: the folder says that it waits for one */ }
    }
    const shown = await Promise.all(items.map(async (it) => ({ ...it, plain: await decrypt(keys.get(it.folderId), it) })));
    if (!S.open) return; // locked in the meantime
    Object.assign(S, { keys, folders, items: shown });
    folders.forEach((f) => giveKeys(f).catch(() => {})); // the next time, then
  }

  // null when it cannot be read. Such an entry is never saved again: that would put the text of an error in its place.
  const decrypt = (key, it) => (key ? C.decryptItem(key, it.ciphertext, it.iv, `folder:${it.folderId}`).catch(() => null) : null);

  async function saveEntry(old, { folderId, kind, rotateAt, cmdbItemId, plain }) {
    const f = S.folders.find((x) => x.id === folderId);
    const { item } = await postJson("/api/passwords/items/save", {
      id: old?.id || "", version: old?.version, folderId, keyVersion: f.keyVersion, kind, rotateAt, cmdbItemId,
      ...(await C.encryptItem(S.keys.get(folderId), plain, `folder:${folderId}`)),
    });
    if (old && old.folderId !== folderId) drawAll(); // from the own passwords to the team, or back
    return item;
  }

  // A window with secrets in it: closed when the vault is locked. html is markup, title plain text.
  function dialog({ title, icon = "key", html, width = 540, closed }) {
    let el = null, close = null;
    window.Z9UI.openModal({
      title, icon, bodyHtml: html, maxWidth: `${width}px`, closeOnBackdrop: false,
      onMount: (bd, run) => { el = bd; close = run; dialogs.add(run); },
      onClose: () => { dialogs.delete(close); closed?.(); },
    });
    return { el, close };
  }

  const can = (f, right) => f.myRights.includes(right) && S.keys.has(f.id);
  // For the log: that somebody looked at a secret or copied it.
  const note = (sort, id, action) => postJson(`/api/passwords/${sort}s/access`, { id, action }).catch(() => {});

  ["pointerdown", "keydown"].forEach((name) => document.addEventListener(name, () => { S.used = Date.now(); }, { capture: true, passive: true }));
  setInterval(() => { if (S.open && Date.now() - S.used > IDLE) lock(t("pwAutoLocked", "Password vault locked after inactivity.")); }, 20000); // also right after the computer was asleep
  window.addEventListener("z9:my-account", () => {
    if (S.status && window.Z9UserMenu.account()?.username !== S.status.username) lock(); // somebody else, or nobody
  });

  window.addEventListener("z9:modules", () => { if (S.open && window.Z9_ENABLED_MODULES?.passwords === false) lock(); }); // the feature was switched off

  window.Z9PasswordsVault = {
    lock, loadStatus, opened, reload, saveEntry, dialog, can, note, decrypt,
    isOpen: () => S.open,
    status: () => S.status,
    watch: (box, again) => { watching = [...watching.filter(([b]) => b !== box && b.isConnected), [box, again]]; },
    folders: () => S.folders,
    items: () => S.items,
    key: (id) => S.keys.get(id),
    writable: () => S.folders.filter((f) => can(f, "write")),
    nameOf: (f) => (f?.kind === "personal" || f?.folderKind === "personal" ? t("pwPersonal", "Personal") : f?.name || f?.folderName || ""),
  };
})();
