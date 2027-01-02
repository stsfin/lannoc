/* Z9 Control Center — Accounts and security groups, with and without Business Mode (Settings). */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, fetchJson, fetchOk, newSettingsCard, drawCard, askDelete, say, press } = window.Z9Core;
  const BM = window.Z9Business;
  const ID = "settings-v34-users-card";
  const PERMISSIONS = ["map:read", "map:write", "devices:power", "ansible:run", "settings:write", "users:manage", "audit:read", "passwords:use", "cmdb:read", "cmdb:write", "itam:read", "itam:write"];
  const el = (id) => document.getElementById(id);
  const post = (url, body) => fetchOk(url, { method: "POST", headers: authHeaders(), body: JSON.stringify(body), ...BM.TIMEOUT });
  let asked = 0, customers = [];

  // The customers and sites of an account: [{ id, sites }], a customer without sites is seen whole.
  const limitName = (c) => (customers.find((x) => x.id === c.id)?.name || c.id) + (c.sites.length ? ` (${c.sites.join(", ")})` : "");
  function limitBadges({ limits = {} }) {
    return (limits.readOnly ? ` <span class="badge">${esc(t("tokReadOnly", "Read-only"))}</span>` : "")
      + (limits.customers ? ` <span class="badge">${esc(t("bizUserLimitBadge", "Only: {names}", { names: limits.customers.map(limitName).join(", ") }))}</span>` : "");
  }
  // extra: customers and sites that an account is limited to and that are gone. They stay in its limit until somebody unticks them.
  function limitBoxes(extra = []) {
    const rows = [...customers, ...extra.filter((c) => !customers.some((x) => x.id === c.id)).map((c) => ({ id: c.id, name: c.id }))];
    return rows.map((c) => {
      const kept = extra.find((x) => x.id === c.id);
      const low = (x) => x.toLowerCase(), on = new Set((kept?.sites || []).map(low));
      const sites = [...(c.all_sites || [])];
      (kept?.sites || []).forEach((s) => { if (!sites.some((x) => low(x) === low(s))) sites.push(s); });
      return `<div class="v34-lim" data-id="${esc(c.id)}" style="margin-bottom:4px">
        <label class="chk" style="margin:0"><input type="checkbox" class="v34-lim-cust" ${kept ? "checked" : ""} /><span>${esc(c.name)}</span></label>
        ${sites.length ? `<div style="display:flex;gap:10px;flex-wrap:wrap;margin:2px 0 0 22px">${sites.map((s) => `<label class="chk" style="margin:0;font-size:11.5px"><input type="checkbox" class="v34-lim-site" value="${esc(s)}" ${on.has(low(s)) ? "checked" : ""} /><span>${esc(s)}</span></label>`).join("")}</div>` : ""}
      </div>`;
    }).join("");
  }
  const pickedLimits = (box) => ({
    readOnly: el("v34-nu-ro").checked,
    customers: [...box.querySelectorAll(".v34-lim")].filter((r) => r.querySelector(".v34-lim-cust").checked)
      .map((r) => ({ id: r.dataset.id, sites: [...r.querySelectorAll(".v34-lim-site:checked")].map((x) => x.value) })),
  });

  const ROW = "display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08)";
  const editBtn = (cls, name) => `<button type="button" class="btn xs ${cls}" data-name="${esc(name)}" title="${esc(t("commonRoleEdit", "Edit"))}">${ico("edit", 13)}</button>`;
  const deleteBtn = (cls, id, name) => `<button type="button" class="btn xs danger ${cls}" data-id="${esc(id)}" data-name="${esc(name)}" title="${esc(t("commonDelBtn", "Delete"))}">${ico("trash", 13)}</button>`;

  function userRow(u, groups) {
    const names = (u.groupIds || []).map((id) => groups.find((g) => g.id === id)?.name || id).join(", ");
    return `<div style="${ROW}">
      <span>${window.Z9People.tag(u.username)} <span class="hint">@${esc(u.username)}${u.email ? ` · ${esc(u.email)}` : ""}</span> · <span class="badge">${esc(names || t("bizUserNoGroup", "No group"))}</span>${u.is_active ? "" : ` <span class="badge">${esc(t("commonTotpOff", "Disabled"))}</span>`}${u.twoFactor ? ` <span class="badge ok">2FA</span>` : ""}${limitBadges(u)}</span>
      <span style="display:flex;gap:4px;flex-shrink:0">
        ${editBtn("v34-u-edit", u.username)}
        ${u.twoFactor && u.username !== BM.getMe()?.user?.username ? `<button type="button" class="btn xs v34-u-2fa" data-name="${esc(u.username)}">${esc(t("totpDisableBtn", "Disable 2FA"))}</button>` : ""}
        ${u.username !== "admin" ? deleteBtn("v34-u-del", u.id, u.username) : ""}
      </span>
    </div>`;
  }

  function drawUsers(box, { users = [], groups = [], adminHasDefaultPassword }, fresh) {
    drawCard(box, `
      ${adminHasDefaultPassword ? `<div class="hint" style="color:var(--amber);margin-bottom:8px">⚠️ ${esc(t("bizUserAdminDefaultPwWarn", "The admin account still has the old default password \"admin\". Signing in with it is refused: enter admin and a new password below and save."))}</div>` : ""}
      ${users.length ? "" : `<div class="hint" style="margin-bottom:8px">${esc(t("bizUserNoneYet", "Nobody has an account yet. Add one for yourself first and tick Administrators."))}</div>`}
      <div style="font-weight:700;margin-bottom:4px">${esc(t("bizUserAddUserLbl", "Add / Update User"))}</div>
      <div class="v24-row" style="margin-bottom:6px">
        <input id="v34-nu-name" type="text" placeholder="${esc(t("adminAcctUserPh", "Username"))}" autocomplete="off" style="width:120px" />
        <input id="v34-nu-disp" type="text" placeholder="${esc(t("bizUserDispPh", "Display Name"))}" style="width:130px" />
        <input id="v34-nu-email" type="email" placeholder="${esc(t("bizUserEmailPh", "Email address"))}" autocomplete="off" style="width:170px" />
        <input id="v34-nu-pass" type="password" placeholder="${esc(t("bizUserPassPh", "Password"))}" autocomplete="new-password" style="width:120px" />
        <button type="button" class="btn xs primary" id="v34-nu-save">＋ ${esc(t("commonSave", "Save"))}</button>
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:6px">
        ${groups.map((g) => `<label class="chk" style="margin:0"><input type="checkbox" class="v34-u-grp" id="v34-u-grp-${esc(g.id)}" value="${esc(g.id)}" /><span>${esc(g.name)}</span></label>`).join("")}
      </div>
      <label class="chk" style="margin:0 0 6px"><input type="checkbox" id="v34-nu-active" checked /><span>${esc(t("bizUserActiveLbl", "The account is on"))}</span></label>
      <div class="hint" style="margin:0 0 6px">${esc(t("bizUserOffHint", "Turning an account off also removes its paired phones and the browsers that get its alerts."))}</div>
      <label class="chk" style="margin:0 0 6px"><input type="checkbox" id="v34-nu-ro" /><span>${esc(t("bizUserReadOnlyLbl", "Read-only: may look, but change nothing"))}</span></label>
      <div id="v34-nu-lim-box" ${customers.length ? "" : "hidden"}>
        <div style="font-weight:600;font-size:11.5px;margin-bottom:4px">${esc(t("bizUserLimitLbl", "Customers and sites"))}</div>
        <div id="v34-nu-lim" style="max-height:220px;overflow:auto">${limitBoxes()}</div>
        <div class="hint" style="margin:0 0 6px">${esc(t("bizUserLimitHint", "Nothing ticked: all customers. Tick a customer, or only some of its sites. An account with a limit can't change the map or the settings."))}</div>
      </div>
      <div class="hint" id="v34-nu-msg" style="margin-bottom:10px"></div>
      <div style="font-weight:700;margin-bottom:4px">${esc(t("bizUserListLbl", "Accounts"))} (${users.length})</div>
      <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:10px">${users.map((u) => userRow(u, groups)).join("")}</div>`, fresh);

    // Saving writes the groups that are ticked, so an existing account is shown with its own first.
    const showUser = (name) => {
      const u = users.find((x) => x.username === String(name || "").trim());
      el("v34-nu-pass").placeholder = u ? t("bizUserPwKeepPh", "New password (empty: no change)") : t("bizUserPassPh", "Password");
      if (!u) return;
      el("v34-nu-name").value = u.username;
      el("v34-nu-disp").value = u.display_name || "";
      el("v34-nu-email").value = u.email || "";
      el("v34-nu-active").checked = Boolean(u.is_active);
      el("v34-nu-ro").checked = Boolean(u.limits?.readOnly);
      el("v34-nu-lim").innerHTML = limitBoxes(u.limits?.customers);
      el("v34-nu-lim-box").hidden = !el("v34-nu-lim").children.length;
      box.querySelectorAll(".v34-u-grp").forEach((cb) => { cb.checked = (u.groupIds || []).includes(Number(cb.value)); });
    };
    el("v34-nu-lim").addEventListener("change", (e) => { // a site belongs to its customer
      const row = e.target.closest(".v34-lim"), cust = row.querySelector(".v34-lim-cust");
      if (e.target === cust && !cust.checked) row.querySelectorAll(".v34-lim-site").forEach((x) => { x.checked = false; });
      else if (e.target.checked) cust.checked = true;
    });
    el("v34-nu-name").addEventListener("change", (e) => showUser(e.target.value));
    box.querySelectorAll(".v34-u-edit").forEach((b) => b.addEventListener("click", () => {
      showUser(b.dataset.name);
      el("v34-nu-pass").focus();
    }));
    button(el("v34-nu-save"), "v34-nu-msg", async () => {
      await post("/api/v34/business/users", {
        username: el("v34-nu-name").value.trim(),
        displayName: el("v34-nu-disp").value.trim(),
        email: el("v34-nu-email").value.trim(),
        password: el("v34-nu-pass").value,
        groupIds: [...box.querySelectorAll(".v34-u-grp:checked")].map((cb) => Number(cb.value)),
        isActive: el("v34-nu-active").checked,
        limits: pickedLimits(box),
      });
      if (!BM.config()?.accounts) await BM.loadConfig(); // the first account: the sign-in window offers it from now on
      await load({ users: true });
      say("v34-nu-msg", t("commonSavedTick", "✓ Saved."));
    });
    box.querySelectorAll(".v34-u-2fa").forEach((b) => button(b, "v34-nu-msg", async () => {
      if (!(await window.Z9UI.confirm(t("twoFactorOffAsk", "Turn off 2FA for {name}? The password alone is then enough to sign in.", { name: b.dataset.name }), { danger: true }))) return;
      await post("/api/v37/totp/disable", { username: b.dataset.name });
      await load();
    }));
    box.querySelectorAll(".v34-u-del").forEach((b) => button(b, "v34-nu-msg", async () => {
      if (!(await window.Z9UI.confirm(t("bizUserDelConfirm", "Delete the account {name}? It is signed out everywhere at once.", { name: b.dataset.name }), { danger: true }))) return;
      const id = Number(b.dataset.id);
      try { await post("/api/v34/business/users/delete", { id }); } catch (e) {
        if (e.key !== "pwErrOnlyManager") throw e;
        if (!(await window.Z9UI.confirm(`${e.message} ${t("bizUserDelAnyway", "Delete the account anyway?")}`, { danger: true }))) return;
        await post("/api/v34/business/users/delete", { id, withFolders: true });
      }
      await load();
    }));
  }

  function drawGroups(box, { groups = [] }, fresh) {
    drawCard(box, `
      <div style="font-weight:700;margin-bottom:4px">${esc(t("bizUserGroupsLbl", "Security Groups"))} (${groups.length})</div>
      <div style="font-weight:600;font-size:11.5px;margin-bottom:4px">${esc(t("bizUserAddGroupLbl", "Add / Update Security Group"))}</div>
      <div class="v24-row" style="margin-bottom:6px">
        <input id="v34-ng-name" type="text" placeholder="${esc(t("bizUserGroupNamePh", "Group name"))}" style="width:140px" />
        <input id="v34-ng-desc" type="text" placeholder="${esc(t("bizUserGroupDescPh", "Description"))}" style="width:180px" />
        <button type="button" class="btn xs primary" id="v34-ng-save">＋ ${esc(t("commonSave", "Save"))}</button>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px">
        ${PERMISSIONS.map((p) => `<label class="chk" style="margin:0;font-size:11.5px"><input type="checkbox" class="v34-g-perm" id="v34-g-perm-${p.replace(":", "-")}" value="${p}" ${p === "map:read" ? "checked" : ""} /><code>${p}</code></label>`).join("")}
      </div>
      <div class="hint" style="margin-bottom:6px">${esc(t("bizUserRegisterHint", "cmdb and itam: who may see (read) or change (write) the CMDB and the ITAM pages. Nobody else sees these pages, apart from groups with settings:write. People who have only these permissions see nothing else of Z9, so untick map:read for them."))}</div>
      <div class="hint" id="v34-ng-msg" style="margin-bottom:8px"></div>
      <div style="display:flex;flex-direction:column;gap:4px">
        ${groups.map((g) => `<div style="${ROW};font-size:11.5px">
          <span><b>${esc(g.name)}</b>${g.description ? ` <span class="hint">(${esc(g.description)})</span>` : ""} — <code>${esc((g.permissions || []).join(", "))}</code></span>
          <span style="display:flex;gap:4px;flex-shrink:0">${editBtn("v34-g-edit", g.name)}${g.name !== "Administrators" ? deleteBtn("v34-g-del", g.id, g.name) : ""}</span>
        </div>`).join("")}
      </div>`, fresh);

    // Saving writes the ticked permissions, so an existing group is shown with its own first.
    const showGroup = (name) => {
      const g = groups.find((x) => x.name === String(name || "").trim());
      if (!g) return;
      el("v34-ng-name").value = g.name;
      el("v34-ng-desc").value = g.description || "";
      box.querySelectorAll(".v34-g-perm").forEach((cb) => { cb.checked = (g.permissions || []).includes(cb.value); });
    };
    el("v34-ng-name").addEventListener("change", (e) => showGroup(e.target.value));
    box.querySelectorAll(".v34-g-edit").forEach((b) => b.addEventListener("click", () => {
      showGroup(b.dataset.name);
      el("v34-ng-name").focus();
    }));
    button(el("v34-ng-save"), "v34-ng-msg", async () => {
      await post("/api/v34/business/groups", {
        name: el("v34-ng-name").value.trim(),
        description: el("v34-ng-desc").value.trim(),
        permissions: [...box.querySelectorAll(".v34-g-perm:checked")].map((cb) => cb.value),
      });
      await load({ groups: true });
      say("v34-ng-msg", t("bizUserGroupSaved", "✓ Security group saved."));
    });
    box.querySelectorAll(".v34-g-del").forEach((b) => button(b, "v34-ng-msg", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      await post("/api/v34/business/groups/delete", { id: Number(b.dataset.id) });
      await load();
    }));
  }

  const button = (btn, msgId, run) => press(btn, async () => {
    say(msgId, "");
    try { await run(); } catch (e) { say(msgId, "❌ " + trMsg(e.message)); }
  });

  // fresh: which of the two forms was just saved and may be emptied.
  async function load(fresh = {}) {
    const body = el("v34-ug-body");
    if (!body) return;
    const mine = ++asked;
    let data;
    try {
      data = await fetchJson("/api/v34/business/users", { headers: authHeaders(), ...BM.TIMEOUT });
      customers = await fetchJson("/api/v56/rmm-agent/customers", { headers: authHeaders() }).then((r) => r.customers || [], (e) => {
        if ([403, 404].includes(e.status)) return []; // RMM is switched off, or not for this account
        throw e;
      });
    } catch (e) {
      if (mine !== asked) return;
      if (el("v34-ug-users")) say("v34-nu-msg", "❌ " + trMsg(e.message));
      else body.innerHTML = `<span style="color:var(--red)">❌ ${esc(trMsg(e.message))}</span>`;
      return;
    }
    if (mine !== asked) return;
    if (!el("v34-ug-users")) body.innerHTML = `<div id="v34-ug-users"></div><div id="v34-ug-groups"></div>`;
    drawUsers(el("v34-ug-users"), data, fresh.users);
    drawGroups(el("v34-ug-groups"), data, fresh.groups);
  }

  function mount() {
    const card = newSettingsCard(ID, "business");
    if (!card) return;
    if (!el("v34-ug-body")) {
      card.innerHTML = `
        <div class="settings-card-head"><h2 id="v34-ug-title"></h2><button type="button" class="btn xs" id="v34-ug-refresh">🔄</button></div>
        <div id="v34-ug-body" class="hint">${esc(t("commonLoading", "Loading…"))}</div>`;
      press(el("v34-ug-refresh"), () => load());
    }
    say("v34-ug-title", `👥 ${t("bizUserTitle", "Users & Security Groups (RBAC)")}`);
    load();
  }

  BM.onConfig((cfg) => { if (cfg) mount(); });
  window.addEventListener("z9:accounts-changed", () => load());
  window.addEventListener("z9:langchange", () => { if (el("v34-ug-body")) mount(); });
})();
