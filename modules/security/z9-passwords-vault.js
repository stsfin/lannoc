/* Z9 Control Center — Zero-knowledge Password Manager Vault UI (unlock, setup, recovery,
 * personal & shared folders with fine-grained per-user / per-group rights, entries, and history). */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, postJson, toast, openModal, copyText, askDelete } = window.Z9Core;
  const C = () => window.Z9PasswordsCrypto;

  const state = {
    status: null,
    unlocked: false,
    privateKey: null,
    personalKey: null,
    publicKeyJwk: null,
    folderKeys: new Map(), // folderId -> CryptoKey
    folders: [],
    items: [],             // decrypted view objects
    selectedFolder: "",
    selectedItem: "",
    search: "",
    idleTimer: null,
  };

  function lockVault() {
    state.unlocked = false;
    state.privateKey = null;
    state.personalKey = null;
    state.folderKeys.clear();
    state.items = [];
    state.selectedItem = "";
    if (state.idleTimer) { clearTimeout(state.idleTimer); state.idleTimer = null; }
  }

  function bumpIdle(again) {
    if (state.idleTimer) clearTimeout(state.idleTimer);
    if (!state.unlocked) return;
    state.idleTimer = setTimeout(() => {
      lockVault();
      toast(t("pwAutoLocked", "Password vault locked after inactivity."), "info");
      if (again) again();
    }, 15 * 60 * 1000);
  }

  async function reloadData() {
    if (!state.unlocked) return;
    const fRes = await fetchJson("/api/passwords/folders");
    state.folders = fRes.folders || [];
    state.folderKeys.clear();
    for (const f of state.folders) {
      try {
        if (f.kind === "personal") state.folderKeys.set(f.id, state.personalKey);
        else if (f.wrappedKey && state.privateKey) state.folderKeys.set(f.id, await C().unwrapFolderKey(f.wrappedKey, state.privateKey));
      } catch (_) { /* key pending sync or rotation */ }
    }
    if (!state.selectedFolder || !state.folders.some((f) => f.id === state.selectedFolder)) {
      state.selectedFolder = state.folders[0] ? state.folders[0].id : "";
    }
    const iRes = await fetchJson("/api/passwords/items");
    const decrypted = [];
    for (const raw of (iRes.items || [])) {
      const fkey = state.folderKeys.get(raw.folderId);
      let plain = null;
      if (fkey) {
        try {
          plain = await C().decryptItem(fkey, raw.ciphertext, raw.iv, `folder:${raw.folderId}`);
        } catch (_) {
          plain = { title: t("pwDecryptErr", "(Cannot decrypt — key changed)"), username: "", password: "", url: "", notes: "" };
        }
      } else {
        plain = { title: t("pwKeyPending", "(Waiting for folder key sync)"), username: "", password: "", url: "", notes: "" };
      }
      decrypted.push({ ...raw, plain });
    }
    state.items = decrypted;
  }

  function renderInsecureNotice(box) {
    box.innerHTML = `
      <div class="settings-card" style="max-width:620px;border-left:3px solid var(--warn,#f59e0b)">
        <h3 style="margin:0 0 8px;font-size:15px">${ico("lock", 16)} ${esc(t("pwHttpsRequiredTitle", "HTTPS or localhost required"))}</h3>
        <p class="muted" style="font-size:13px;line-height:1.5;margin:0 0 12px">${esc(t("pwHttpsRequiredDesc", "The password manager encrypts and decrypts everything inside your browser using WebCrypto. Browsers disable WebCrypto over plain HTTP on a network. Open Z9 over HTTPS or on localhost to use the password manager."))}</p>
        <button type="button" id="pw-open-https-btn" class="btn primary">${ico("shield", 14)} ${esc(t("pwOpenHttpsSettings", "Open HTTPS / TLS settings"))}</button>
      </div>`;
    box.querySelector("#pw-open-https-btn").addEventListener("click", () => {
      const tab = document.getElementById("tab-settings");
      if (tab) tab.click();
    });
  }

  function renderSetup(box, again) {
    box.innerHTML = `
      <div class="settings-card" style="max-width:520px">
        <h3 style="margin:0 0 6px;font-size:15px">${ico("key", 16)} ${esc(t("pwSetupTitle", "Set up your password vault"))}</h3>
        <p class="muted" style="font-size:12.5px;line-height:1.5;margin:0 0 12px">${esc(t("pwSetupDesc", "Choose a strong master password. It never leaves your browser — the Z9 server only stores encrypted data. You will also get a one-time Recovery Key in case you forget it."))}</p>
        <div style="display:grid;gap:10px">
          <label style="font-size:12.5px">${esc(t("pwMasterPass", "Master password (at least 12 characters)"))}
            <input id="pw-setup-p1" type="password" class="input" autocomplete="new-password" style="margin-top:4px;width:100%" />
          </label>
          <label style="font-size:12.5px">${esc(t("pwMasterPass2", "Repeat master password"))}
            <input id="pw-setup-p2" type="password" class="input" autocomplete="new-password" style="margin-top:4px;width:100%" />
          </label>
          <div id="pw-setup-err" style="color:var(--bad,#ef4444);font-size:12.5px"></div>
          <button type="button" id="pw-setup-go" class="btn primary">${ico("lock", 14)} ${esc(t("pwSetupBtn", "Create encrypted vault"))}</button>
        </div>
      </div>`;
    const errEl = box.querySelector("#pw-setup-err");
    const btn = box.querySelector("#pw-setup-go");
    btn.addEventListener("click", async () => {
      const p1 = box.querySelector("#pw-setup-p1").value;
      const p2 = box.querySelector("#pw-setup-p2").value;
      if (p1.length < 12) { errEl.textContent = t("pwErrPassShort", "Use at least 12 characters for your master password."); return; }
      if (p1 !== p2) { errEl.textContent = t("pwErrPassMatch", "The two master passwords do not match."); return; }
      btn.disabled = true;
      errEl.textContent = t("pwGeneratingKeys", "Generating your encryption keys in the browser…");
      try {
        const res = await C().generateMasterSetup(p1);
        await postJson("/api/passwords/setup", res.payload);
        state.privateKey = res.privateKey;
        state.personalKey = res.personalKey;
        state.publicKeyJwk = res.publicKeyJwk;
        state.unlocked = true;
        showRecoveryKeyModal(res.recoveryKey, async () => {
          state.status = await fetchJson("/api/passwords/status");
          await reloadData();
          bumpIdle(again);
          again();
        });
      } catch (e) {
        errEl.textContent = String(e.message || e);
        btn.disabled = false;
      }
    });
  }

  function showRecoveryKeyModal(recoveryKey, onDone) {
    const m = openModal(t("pwRecoveryTitle", "Save your Recovery Key"), `
      <p class="muted" style="font-size:12.5px;margin:0 0 10px">${esc(t("pwRecoveryWarn", "Print or store this Recovery Key in a safe place. It is shown only once and is the only way to reset a forgotten master password."))}</p>
      <div style="font-family:monospace;font-size:14px;padding:12px;background:var(--bg2,#0f172a);border:1px solid var(--border);border-radius:6px;word-break:break-all;user-select:all;margin-bottom:10px">${esc(recoveryKey)}</div>
      <div style="display:flex;gap:8px;margin-bottom:12px">
        <button type="button" id="pw-rec-copy" class="btn sm">${ico("copy", 13)} ${esc(t("copyBtn", "Copy"))}</button>
      </div>
      <label class="chk" style="margin-bottom:12px"><input type="checkbox" id="pw-rec-ack" /><span>${esc(t("pwRecoveryAck", "I have saved my Recovery Key safely"))}</span></label>
      <div><button type="button" id="pw-rec-done" class="btn primary" disabled>${esc(t("pwContinueVault", "Open vault"))}</button></div>`);
    m.querySelector("#pw-rec-copy").addEventListener("click", () => copyText(recoveryKey));
    const ack = m.querySelector("#pw-rec-ack");
    const done = m.querySelector("#pw-rec-done");
    ack.addEventListener("change", () => { done.disabled = !ack.checked; });
    done.addEventListener("click", () => { m.close(); onDone(); });
  }

  function renderUnlock(box, again) {
    box.innerHTML = `
      <div class="settings-card" style="max-width:460px">
        <h3 style="margin:0 0 6px;font-size:15px">${ico("lock", 16)} ${esc(t("pwUnlockTitle", "Unlock password vault"))}</h3>
        <p class="muted" style="font-size:12.5px;margin:0 0 12px">${esc(t("pwUnlockDesc", "Enter your master password to decrypt your vault in this browser."))}</p>
        <div style="display:grid;gap:10px">
          <input id="pw-unlock-pass" type="password" class="input" autocomplete="current-password" placeholder="${esc(t("pwMasterPassPh", "Master password"))}" style="width:100%" />
          <div id="pw-unlock-err" style="color:var(--bad,#ef4444);font-size:12.5px"></div>
          <div style="display:flex;gap:8px;align-items:center;justify-content:space-between">
            <button type="button" id="pw-unlock-go" class="btn primary">${ico("unlock", 14)} ${esc(t("pwUnlockBtn", "Unlock"))}</button>
            ${state.status.hasRecoveryKey ? `<button type="button" id="pw-unlock-recover" class="btn sm">${esc(t("pwForgotMaster", "Use Recovery Key…"))}</button>` : ""}
          </div>
        </div>
      </div>`;
    const passEl = box.querySelector("#pw-unlock-pass");
    const errEl = box.querySelector("#pw-unlock-err");
    const go = async () => {
      const pw = passEl.value;
      if (!pw) return;
      errEl.textContent = t("pwUnlocking", "Decrypting keys…");
      try {
        const res = await C().unlockWithPassword(state.status, pw);
        state.privateKey = res.privateKey;
        state.personalKey = res.personalKey;
        state.publicKeyJwk = res.publicKeyJwk;
        state.unlocked = true;
        await reloadData();
        bumpIdle(again);
        again();
      } catch (_) {
        errEl.textContent = t("pwWrongMaster", "Wrong master password.");
      }
    };
    box.querySelector("#pw-unlock-go").addEventListener("click", go);
    passEl.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
    const recBtn = box.querySelector("#pw-unlock-recover");
    if (recBtn) recBtn.addEventListener("click", () => openRecoveryModal(again));
    setTimeout(() => passEl.focus(), 20);
  }

  function openRecoveryModal(again) {
    const m = openModal(t("pwRecoverModalTitle", "Reset master password with Recovery Key"), `
      <div style="display:grid;gap:10px">
        <label style="font-size:12.5px">${esc(t("pwRecoveryKeyLbl", "Recovery Key"))}
          <input id="pw-rec-in" type="text" class="input" placeholder="XXXX-XXXX-..." style="margin-top:4px;width:100%;font-family:monospace" />
        </label>
        <label style="font-size:12.5px">${esc(t("pwNewMaster", "New master password (at least 12 characters)"))}
          <input id="pw-rec-p1" type="password" class="input" style="margin-top:4px;width:100%" />
        </label>
        <label style="font-size:12.5px">${esc(t("pwMasterPass2", "Repeat master password"))}
          <input id="pw-rec-p2" type="password" class="input" style="margin-top:4px;width:100%" />
        </label>
        <div id="pw-rec-err" style="color:var(--bad,#ef4444);font-size:12.5px"></div>
        <button type="button" id="pw-rec-go" class="btn primary">${esc(t("pwRecoverBtn", "Reset master password"))}</button>
      </div>`);
    m.querySelector("#pw-rec-go").addEventListener("click", async () => {
      const rk = m.querySelector("#pw-rec-in").value.trim();
      const p1 = m.querySelector("#pw-rec-p1").value;
      const p2 = m.querySelector("#pw-rec-p2").value;
      const err = m.querySelector("#pw-rec-err");
      if (p1.length < 12) { err.textContent = t("pwErrPassShort", "Use at least 12 characters for your master password."); return; }
      if (p1 !== p2) { err.textContent = t("pwErrPassMatch", "The two master passwords do not match."); return; }
      try {
        const res = await C().recoverWithKey(state.status, rk, p1);
        await postJson("/api/passwords/recover", res.payload);
        state.privateKey = res.privateKey;
        state.personalKey = res.personalKey;
        state.unlocked = true;
        m.close();
        showRecoveryKeyModal(res.newRecoveryKey, async () => {
          state.status = await fetchJson("/api/passwords/status");
          await reloadData();
          bumpIdle(again);
          again();
        });
      } catch (_) {
        err.textContent = t("pwWrongRecovery", "Invalid Recovery Key.");
      }
    });
  }

  function rightsToLevel(rights) {
    const r = new Set(rights || []);
    if (r.has("share")) return "share";
    if (r.has("write")) return "write";
    if (r.has("read")) return "read";
    if (r.has("use")) return "use";
    return "none";
  }

  function levelToRights(lvl) {
    if (lvl === "share") return ["use", "read", "write", "share"];
    if (lvl === "write") return ["use", "read", "write"];
    if (lvl === "read") return ["use", "read"];
    if (lvl === "use") return ["use"];
    return [];
  }

  async function openNewFolderModal(again) {
    const m = openModal(t("pwNewFolderTitle", "New shared folder"), `
      <div style="display:grid;gap:10px">
        <label style="font-size:12.5px">${esc(t("pwFolderName", "Folder name"))}
          <input id="pw-nf-name" type="text" class="input" placeholder="${esc(t("pwFolderNamePh", "e.g. Network Infrastructure or Customer A"))}" style="margin-top:4px;width:100%" />
        </label>
        <div id="pw-nf-err" style="color:var(--bad,#ef4444);font-size:12.5px"></div>
        <button type="button" id="pw-nf-go" class="btn primary">${ico("plus", 14)} ${esc(t("pwCreateFolderBtn", "Create shared folder"))}</button>
      </div>`);
    m.querySelector("#pw-nf-go").addEventListener("click", async () => {
      const name = m.querySelector("#pw-nf-name").value.trim();
      if (!name) return;
      try {
        const fkey = await C().generateFolderKey();
        const wrapped = await C().wrapFolderKeyFor(fkey, state.publicKeyJwk);
        const res = await postJson("/api/passwords/folders/save", { name, ownerWrappedKey: wrapped });
        state.selectedFolder = res.folder.id;
        m.close();
        await reloadData();
        again();
      } catch (e) {
        m.querySelector("#pw-nf-err").textContent = String(e.message || e);
      }
    });
  }

  async function openShareFolderModal(folder, again) {
    const fkey = state.folderKeys.get(folder.id);
    if (!fkey) { toast(t("pwNoFolderKey", "Folder key is not available."), "err"); return; }
    const dir = await fetchJson("/api/passwords/directory");
    const grants = folder.grants || { users: {}, groups: {} };
    const optHtml = (cur) => [
      ["none", t("pwRightNone", "No access")],
      ["use", t("pwRightUse", "Use only (copy)")],
      ["read", t("pwRightRead", "Read & view")],
      ["write", t("pwRightWrite", "Read & edit")],
      ["share", t("pwRightShare", "Manage & share")],
    ].map(([v, l]) => `<option value="${v}" ${cur === v ? "selected" : ""}>${esc(l)}</option>`).join("");

    const m = openModal(`${t("pwShareFolderTitle", "Folder access")}: ${folder.name}`, `
      <p class="muted" style="font-size:12.5px;margin:0 0 10px">${esc(t("pwShareFolderDesc", "Grant fine-grained rights per user group or per individual user. The folder encryption key is wrapped in your browser for each recipient's public key."))}</p>
      <h4 style="margin:8px 0 6px;font-size:13px">${esc(t("pwShareGroups", "User groups"))}</h4>
      <div style="display:grid;gap:6px;margin-bottom:12px">
        ${(dir.groups || []).map((g) => {
          const cur = rightsToLevel((grants.groups[String(g.id)] || {}).rights);
          const ready = (g.memberUsernames || []).filter((un) => (dir.users || []).some((u) => u.username === un && u.hasVault)).length;
          return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;background:var(--bg2);border-radius:6px">
            <div><strong style="font-size:12.5px">${esc(g.name)}</strong> <span class="muted" style="font-size:11.5px">(${ready}/${(g.memberUsernames || []).length} ${esc(t("pwVaultReady", "vault ready"))})</span></div>
            <select class="input" data-pw-grp="${esc(g.id)}" style="width:170px">${optHtml(cur)}</select>
          </div>`;
        }).join("") || `<div class="muted" style="font-size:12px">${esc(t("pwNoGroups", "No security groups found."))}</div>`}
      </div>
      <h4 style="margin:8px 0 6px;font-size:13px">${esc(t("pwShareUsers", "Individual users"))}</h4>
      <div style="display:grid;gap:6px;max-height:220px;overflow:auto;margin-bottom:12px">
        ${(dir.users || []).map((u) => {
          const uk = u.username.toLowerCase();
          const cur = rightsToLevel((grants.users[uk] || {}).rights);
          return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;background:var(--bg2);border-radius:6px">
            <div><strong style="font-size:12.5px">${esc(u.displayName)}</strong> <span class="muted" style="font-size:11.5px">@${esc(u.username)} ${u.hasVault ? "" : "· " + esc(t("pwNoVaultYet", "vault not set up yet"))}</span></div>
            <select class="input" data-pw-usr="${esc(u.username)}" style="width:170px" ${u.hasVault ? "" : "disabled"}>${optHtml(cur)}</select>
          </div>`;
        }).join("")}
      </div>
      <label class="chk" style="margin-bottom:10px"><input type="checkbox" id="pw-rotate-key" /><span>${esc(t("pwRotateKeyLbl", "Rotate folder encryption key and re-encrypt entries (recommended when removing someone)"))}</span></label>
      <div id="pw-sh-err" style="color:var(--bad,#ef4444);font-size:12.5px;margin-bottom:8px"></div>
      <div style="display:flex;justify-content:space-between;gap:8px">
        <button type="button" id="pw-sh-del" class="btn sm danger">${ico("trash", 13)} ${esc(t("pwDeleteFolder", "Delete folder"))}</button>
        <button type="button" id="pw-sh-save" class="btn primary">${ico("check", 14)} ${esc(t("save", "Save"))}</button>
      </div>`, { width: 620 });

    const userMap = new Map((dir.users || []).map((u) => [u.username.toLowerCase(), u]));
    const groupMap = new Map((dir.groups || []).map((g) => [String(g.id), g]));

    m.querySelector("#pw-sh-del").addEventListener("click", async () => {
      if (!(await askDelete(folder.name))) return;
      await postJson("/api/passwords/folders/delete", { folderId: folder.id });
      m.close();
      state.selectedFolder = "";
      await reloadData();
      again();
    });

    m.querySelector("#pw-sh-save").addEventListener("click", async () => {
      const err = m.querySelector("#pw-sh-err");
      const rotate = m.querySelector("#pw-rotate-key").checked;
      try {
        const useKey = rotate ? await C().generateFolderKey() : fkey;
        const usersPayload = {};
        for (const sel of m.querySelectorAll("[data-pw-usr]")) {
          const lvl = sel.value;
          if (lvl === "none") continue;
          const uname = sel.dataset.pwUsr;
          const u = userMap.get(uname.toLowerCase());
          if (!u || !u.publicKeyJwk) continue;
          usersPayload[uname.toLowerCase()] = {
            username: u.username,
            rights: levelToRights(lvl),
            wrappedKey: await C().wrapFolderKeyFor(useKey, u.publicKeyJwk),
          };
        }
        const groupsPayload = {};
        for (const sel of m.querySelectorAll("[data-pw-grp]")) {
          const lvl = sel.value;
          if (lvl === "none") continue;
          const gid = sel.dataset.pwGrp;
          const g = groupMap.get(gid);
          if (!g) continue;
          const memberKeys = {};
          for (const mu of (g.memberUsernames || [])) {
            const u = userMap.get(mu.toLowerCase());
            if (u && u.publicKeyJwk) memberKeys[mu.toLowerCase()] = await C().wrapFolderKeyFor(useKey, u.publicKeyJwk);
          }
          groupsPayload[gid] = { rights: levelToRights(lvl), memberKeys };
        }
        const reencryptedItems = [];
        if (rotate) {
          for (const it of state.items.filter((x) => x.folderId === folder.id)) {
            const enc = await C().encryptItem(useKey, it.plain, `folder:${folder.id}`);
            reencryptedItems.push({ id: it.id, ciphertext: enc.ciphertext, iv: enc.iv });
          }
        }
        await postJson("/api/passwords/folders/grants", {
          folderId: folder.id,
          users: usersPayload,
          groups: groupsPayload,
          rotateKey: rotate,
          reencryptedItems,
        });
        toast(t("pwGrantsSaved", "Folder permissions saved."), "ok");
        m.close();
        await reloadData();
        again();
      } catch (e) {
        err.textContent = String(e.message || e);
      }
    });
  }

  function openEntryModal(folderId, existing, again, defaults = {}) {
    const fkey = state.folderKeys.get(folderId);
    if (!fkey) { toast(t("pwNoFolderKey", "Folder key is not available."), "err"); return; }
    const p = existing ? existing.plain : { title: defaults.title || "", username: "", password: "", url: "", notes: "" };
    const kind = existing ? existing.kind : (defaults.kind || "login");
    const cmdbId = existing ? (existing.cmdbItemId || "") : (defaults.cmdbItemId || "");
    const rotAt = existing ? (existing.rotateAt || "") : (defaults.rotateAt || "");
    const m = openModal(existing ? t("pwEditEntry", "Edit entry") : t("pwNewEntry", "New entry"), `
      <div style="display:grid;gap:10px">
        <div style="display:grid;grid-template-columns:1fr 140px;gap:8px">
          <label style="font-size:12.5px">${esc(t("pwFieldTitle", "Title"))}
            <input id="pw-e-title" type="text" class="input" value="${esc(p.title || "")}" style="margin-top:4px;width:100%" />
          </label>
          <label style="font-size:12.5px">${esc(t("pwFieldKind", "Type"))}
            <select id="pw-e-kind" class="input" style="margin-top:4px;width:100%">
              <option value="login" ${kind === "login" ? "selected" : ""}>${esc(t("pwKindLogin", "Login"))}</option>
              <option value="api_key" ${kind === "api_key" ? "selected" : ""}>${esc(t("pwKindApiKey", "API key"))}</option>
              <option value="license" ${kind === "license" ? "selected" : ""}>${esc(t("pwKindLicense", "License key"))}</option>
              <option value="note" ${kind === "note" ? "selected" : ""}>${esc(t("pwKindNote", "Secure note"))}</option>
            </select>
          </label>
        </div>
        <label style="font-size:12.5px">${esc(t("pwFieldUser", "Username / email"))}
          <input id="pw-e-user" type="text" class="input" value="${esc(p.username || "")}" style="margin-top:4px;width:100%" />
        </label>
        <label style="font-size:12.5px">${esc(t("pwFieldSecret", "Password / secret"))}
          <div style="display:flex;gap:6px;margin-top:4px">
            <input id="pw-e-pass" type="text" class="input" value="${esc(p.password || "")}" style="flex:1;font-family:monospace" />
            <button type="button" id="pw-e-gen" class="btn sm">${ico("refresh", 13)} ${esc(t("pwGenerate", "Generate"))}</button>
          </div>
        </label>
        <div style="display:grid;grid-template-columns:1fr 160px;gap:8px">
          <label style="font-size:12.5px">${esc(t("pwFieldUrl", "Website / address"))}
            <input id="pw-e-url" type="text" class="input" value="${esc(p.url || "")}" placeholder="https://..." style="margin-top:4px;width:100%" />
          </label>
          <label style="font-size:12.5px">${esc(t("pwFieldRotateAt", "Rotation due"))}
            <input id="pw-e-rot" type="date" class="input" value="${esc(rotAt)}" style="margin-top:4px;width:100%" />
          </label>
        </div>
        <label style="font-size:12.5px">${esc(t("pwFieldNotes", "Notes"))}
          <textarea id="pw-e-notes" class="input" rows="3" style="margin-top:4px;width:100%">${esc(p.notes || "")}</textarea>
        </label>
        <div id="pw-e-err" style="color:var(--bad,#ef4444);font-size:12.5px"></div>
        <div style="display:flex;justify-content:flex-end;gap:8px">
          <button type="button" id="pw-e-save" class="btn primary">${ico("lock", 14)} ${esc(t("pwEncryptSave", "Encrypt & save"))}</button>
        </div>
      </div>`, { width: 540 });

    m.querySelector("#pw-e-gen").addEventListener("click", () => {
      m.querySelector("#pw-e-pass").value = C().generatePassword({ length: 22 });
    });
    m.querySelector("#pw-e-save").addEventListener("click", async () => {
      const title = m.querySelector("#pw-e-title").value.trim();
      if (!title) { m.querySelector("#pw-e-err").textContent = t("pwErrTitleReq", "Enter a title."); return; }
      const obj = {
        title,
        username: m.querySelector("#pw-e-user").value,
        password: m.querySelector("#pw-e-pass").value,
        url: m.querySelector("#pw-e-url").value.trim(),
        notes: m.querySelector("#pw-e-notes").value,
      };
      try {
        const enc = await C().encryptItem(fkey, obj, `folder:${folderId}`);
        const res = await postJson("/api/passwords/items/save", {
          id: existing ? existing.id : "",
          folderId,
          kind: m.querySelector("#pw-e-kind").value,
          cmdbItemId: cmdbId,
          rotateAt: m.querySelector("#pw-e-rot").value.trim(),
          ciphertext: enc.ciphertext,
          iv: enc.iv,
        });
        state.selectedItem = res.item.id;
        m.close();
        await reloadData();
        again();
      } catch (e) {
        m.querySelector("#pw-e-err").textContent = String(e.message || e);
      }
    });
  }

  async function openHistoryModal(item, again) {
    const fkey = state.folderKeys.get(item.folderId);
    const res = await fetchJson(`/api/passwords/items/history?itemId=${encodeURIComponent(item.id)}`);
    const rows = [];
    for (const h of (res.history || [])) {
      let plain = null;
      try { plain = await C().decryptItem(fkey, h.ciphertext, h.iv, `folder:${h.folderId}`); } catch (_) {}
      rows.push({ ...h, plain });
    }
    const canWrite = (item.myRights || []).includes("write");
    const m = openModal(`${t("pwHistoryTitle", "Version history")}: ${item.plain.title}`, rows.length ? `
      <div style="display:grid;gap:8px;max-height:360px;overflow:auto">
        ${rows.map((r, i) => `<div style="padding:8px 10px;background:var(--bg2);border-radius:6px;font-size:12.5px">
          <div style="display:flex;justify-content:space-between;align-items:center">
            <strong>v${r.version} · ${esc(r.savedBy)}</strong>
            <span class="muted" style="font-size:11.5px">${esc((r.savedAt || "").replace("T", " ").slice(0, 19))}</span>
          </div>
          ${r.plain ? `<div style="margin-top:4px;font-family:monospace;font-size:12px">${esc(r.plain.username || "")} · ${esc(r.plain.password || "")}</div>` : `<div class="muted">${esc(t("pwDecryptErr", "(Cannot decrypt — key changed)"))}</div>`}
          ${canWrite && r.plain ? `<button type="button" class="btn sm" data-pw-restore="${i}" style="margin-top:6px">${esc(t("pwRestoreVer", "Restore this version"))}</button>` : ""}
        </div>`).join("")}
      </div>` : `<p class="muted" style="font-size:12.5px">${esc(t("pwNoHistory", "No previous versions yet."))}</p>`, { width: 560 });

    m.querySelectorAll("[data-pw-restore]").forEach((b) => b.addEventListener("click", async () => {
      const r = rows[Number(b.dataset.pwRestore)];
      const enc = await C().encryptItem(fkey, r.plain, `folder:${item.folderId}`);
      await postJson("/api/passwords/items/save", { id: item.id, folderId: item.folderId, kind: item.kind, ciphertext: enc.ciphertext, iv: enc.iv });
      toast(t("pwRestored", "Previous version restored."), "ok");
      m.close();
      await reloadData();
      again();
    }));
  }

  async function render(box, again) {
    if (!C() || !C().isSecure()) { renderInsecureNotice(box); return; }
    if (!state.status) state.status = await fetchJson("/api/passwords/status");
    if (!state.status.initialized) { renderSetup(box, again); return; }
    if (!state.unlocked) { renderUnlock(box, again); return; }
    bumpIdle(again);

    const curFolder = state.folders.find((f) => f.id === state.selectedFolder) || state.folders[0];
    const q = state.search.trim().toLowerCase();
    const visible = state.items.filter((it) => {
      if (curFolder && it.folderId !== curFolder.id && !q) return false;
      if (!q) return true;
      const p = it.plain || {};
      return `${p.title || ""} ${p.username || ""} ${p.url || ""} ${p.notes || ""}`.toLowerCase().includes(q);
    });
    const active = visible.find((x) => x.id === state.selectedItem) || visible[0] || null;
    if (active) state.selectedItem = active.id;

    box.innerHTML = `
      <div style="display:grid;grid-template-columns:240px 280px 1fr;gap:12px;align-items:start">
        <div class="settings-card" style="padding:10px">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
            <strong style="font-size:13px">${esc(t("pwFolders", "Folders"))}</strong>
            <div style="display:flex;gap:4px">
              ${state.status && state.status.passwordsOnly ? "" : `<button type="button" id="pw-add-folder" class="btn sm" title="${esc(t("pwNewFolderTitle", "New shared folder"))}">${ico("plus", 13)}</button>`}
              <button type="button" id="pw-lock-now" class="btn sm" title="${esc(t("pwLockBtn", "Lock vault"))}">${ico("lock", 13)}</button>
            </div>
          </div>
          <div style="display:grid;gap:4px">
            ${state.folders.map((f) => {
              const sel = curFolder && curFolder.id === f.id;
              const warn = (f.missingGroupMembers || []).length;
              return `<div style="display:flex;align-items:center;gap:4px">
                <button type="button" class="btn sm ${sel ? "primary" : ""}" data-pw-f="${esc(f.id)}" style="flex:1;justify-content:space-between;text-align:left">
                  <span>${ico(f.kind === "personal" ? "user" : "users", 13)} ${esc(f.name)}</span>
                  <span style="opacity:.75;font-size:11px">${f.itemCount}${warn ? ` · !${warn}` : ""}</span>
                </button>
                ${f.kind === "shared" && (f.myRights || []).includes("share") ? `<button type="button" class="btn sm" data-pw-fshare="${esc(f.id)}" title="${esc(t("pwShareFolderTitle", "Folder access"))}">${ico("shield", 12)}</button>` : ""}
              </div>`;
            }).join("")}
          </div>
        </div>

        <div class="settings-card" style="padding:10px">
          <div style="display:flex;gap:6px;margin-bottom:8px">
            <input id="pw-search" type="search" class="input" value="${esc(state.search)}" placeholder="${esc(t("pwSearchPh", "Search vault…"))}" style="flex:1" />
            ${curFolder && (curFolder.myRights || []).includes("write") ? `<button type="button" id="pw-add-item" class="btn sm primary">${ico("plus", 13)}</button>` : ""}
          </div>
          <div style="display:grid;gap:4px;max-height:540px;overflow:auto">
            ${visible.map((it) => `<button type="button" class="btn sm ${active && active.id === it.id ? "primary" : ""}" data-pw-item="${esc(it.id)}" style="justify-content:flex-start;text-align:left;flex-direction:column;align-items:flex-start;gap:2px;padding:7px 9px">
              <strong style="font-size:12.5px">${esc((it.plain || {}).title || "(untitled)")}</strong>
              <span style="font-size:11.5px;opacity:.75">${esc((it.plain || {}).username || (it.plain || {}).url || it.kind)}</span>
            </button>`).join("") || `<div class="muted" style="font-size:12.5px;padding:12px 4px">${esc(t("pwEmptyFolder", "No entries in this folder yet."))}</div>`}
          </div>
        </div>

        <div class="settings-card" style="padding:14px">
          ${active ? renderDetailHtml(active) : `<p class="muted" style="font-size:13px;margin:0">${esc(t("pwSelectEntry", "Select an entry or create a new one."))}</p>`}
        </div>
      </div>`;

    box.querySelector("#pw-lock-now").addEventListener("click", () => { lockVault(); again(); });
    const addF = box.querySelector("#pw-add-folder");
    if (addF) addF.addEventListener("click", () => openNewFolderModal(again));
    box.querySelectorAll("[data-pw-f]").forEach((b) => b.addEventListener("click", () => { state.selectedFolder = b.dataset.pwF; state.selectedItem = ""; again(); }));
    box.querySelectorAll("[data-pw-fshare]").forEach((b) => b.addEventListener("click", () => {
      const f = state.folders.find((x) => x.id === b.dataset.pwFshare);
      if (f) openShareFolderModal(f, again);
    }));
    const sEl = box.querySelector("#pw-search");
    sEl.addEventListener("input", () => { state.search = sEl.value; again(); });
    const addBtn = box.querySelector("#pw-add-item");
    if (addBtn && curFolder) addBtn.addEventListener("click", () => openEntryModal(curFolder.id, null, again));
    box.querySelectorAll("[data-pw-item]").forEach((b) => b.addEventListener("click", () => { state.selectedItem = b.dataset.pwItem; again(); }));

    if (active) bindDetailEvents(box, active, again);
  }

  function renderDetailHtml(it) {
    const p = it.plain || {};
    const rights = new Set(it.myRights || []);
    const canRead = rights.has("read");
    const canWrite = rights.has("write");
    return `
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;margin-bottom:12px">
        <div>
          <h3 style="margin:0 0 2px;font-size:16px">${esc(p.title || "")}</h3>
          <span class="muted" style="font-size:11.5px">v${it.version} · ${esc(it.updatedBy || "")} · ${esc((it.updatedAt || "").replace("T", " ").slice(0, 16))}</span>
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          ${canRead ? `<button type="button" id="pw-d-hist" class="btn sm">${ico("clock", 13)} ${esc(t("pwHistoryBtn", "History"))}</button>` : ""}
          ${canWrite ? `<button type="button" id="pw-d-edit" class="btn sm">${ico("edit", 13)} ${esc(t("commonRoleEdit", "Edit"))}</button>
            <button type="button" id="pw-d-del" class="btn sm danger">${ico("trash", 13)}</button>` : ""}
        </div>
      </div>
      <div style="display:grid;gap:10px;font-size:13px">
        ${p.username ? `<div><div class="muted" style="font-size:11.5px">${esc(t("pwFieldUser", "Username / email"))}</div>
          <div style="display:flex;gap:6px;align-items:center;margin-top:2px"><code>${esc(p.username)}</code><button type="button" id="pw-c-user" class="btn sm">${ico("copy", 12)}</button></div></div>` : ""}
        <div><div class="muted" style="font-size:11.5px">${esc(t("pwFieldSecret", "Password / secret"))}</div>
          <div style="display:flex;gap:6px;align-items:center;margin-top:2px">
            <code id="pw-d-pass" style="letter-spacing:1px">••••••••••••</code>
            ${canRead ? `<button type="button" id="pw-d-reveal" class="btn sm">${ico("eye", 12)} ${esc(t("pwReveal", "Reveal"))}</button>` : ""}
            <button type="button" id="pw-c-pass" class="btn sm primary">${ico("copy", 12)} ${esc(t("copyBtn", "Copy"))}</button>
          </div>
        </div>
        ${p.url ? `<div><div class="muted" style="font-size:11.5px">${esc(t("pwFieldUrl", "Website / address"))}</div><div style="margin-top:2px">${esc(p.url)}</div></div>` : ""}
        ${canRead && p.notes ? `<div><div class="muted" style="font-size:11.5px">${esc(t("pwFieldNotes", "Notes"))}</div><pre style="margin:4px 0 0;white-space:pre-wrap;font-family:inherit;background:var(--bg2);padding:8px;border-radius:6px">${esc(p.notes)}</pre></div>` : ""}
      </div>`;
  }

  function bindDetailEvents(box, it, again) {
    const p = it.plain || {};
    const cu = box.querySelector("#pw-c-user");
    if (cu) cu.addEventListener("click", () => copyText(p.username || ""));
    const cp = box.querySelector("#pw-c-pass");
    if (cp) cp.addEventListener("click", async () => {
      await copyText(p.password || "");
      postJson("/api/passwords/items/access", { id: it.id, action: "copy" }).catch(() => {});
    });
    const rev = box.querySelector("#pw-d-reveal");
    if (rev) {
      let shown = false;
      rev.addEventListener("click", () => {
        shown = !shown;
        box.querySelector("#pw-d-pass").textContent = shown ? (p.password || "") : "••••••••••••";
        if (shown) postJson("/api/passwords/items/access", { id: it.id, action: "open" }).catch(() => {});
      });
    }
    const hb = box.querySelector("#pw-d-hist");
    if (hb) hb.addEventListener("click", () => openHistoryModal(it, again));
    const eb = box.querySelector("#pw-d-edit");
    if (eb) eb.addEventListener("click", () => openEntryModal(it.folderId, it, again));
    const db = box.querySelector("#pw-d-del");
    if (db) db.addEventListener("click", async () => {
      if (!(await askDelete(p.title || it.id))) return;
      await postJson("/api/passwords/items/delete", { id: it.id });
      state.selectedItem = "";
      await reloadData();
      again();
    });
  }

  window.Z9PasswordsVault = {
    render, reloadData, lockVault, openEntryModal, openHistoryModal,
    isUnlocked: () => state.unlocked,
    getFolders: () => state.folders,
    getFolderKey: (id) => state.folderKeys.get(id),
  };
})();
