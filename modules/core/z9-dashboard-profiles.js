/* Z9 Control Center — The settings card Shareable Dashboard Profiles, and the address ?profile= that shows only the tabs of a profile. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, ensureCardVisibility, askDelete, copyText } = window.Z9Core;

  let cachedProfiles = null;  // null: not loaded, so nothing may be saved over them

  async function applyUrlProfileIfPresent() {
    const pid = new URLSearchParams(window.location.search).get("profile");
    if (!pid) return;
    try {
      const j = await fetchJson("/api/v29/profiles");
      const prof = (j.profiles || []).find((p) => p.id === pid);
      if (!prof) return;
      const allowed = new Set(prof.tabs || ["map"]);
      // A style rule, because other parts of the page show and hide the same tabs by themselves.
      const hidden = Array.from(document.querySelectorAll(".tab-btn[id^='tab-']")).map((el) => el.id.slice(4)).concat(["rmm", "msp", "campus"]).filter((id) => !allowed.has(id));
      const style = document.createElement("style");
      style.id = "v29-profile-tabs";
      style.textContent = hidden.map((id) => `#tab-${id}`).join(",") + "{display:none!important}";
      document.head.appendChild(style);
      if (prof.readOnly) window.Z9ViewLock.setViewReadOnly();
      if (prof.defaultTab) document.getElementById(`tab-${prof.defaultTab}`)?.click();
    } catch (_) {}
  }

  function mountProfilesSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v29-profiles-card")) return;
    const card = document.createElement("div");
    card.className = "settings-card";
    card.id = "settings-v29-profiles-card";
    card.dataset.v26Cat = "security";
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>👥 ${esc(t("dashProfileTitle", "Shareable Dashboard Profiles"))}</h2>
        <button type="button" class="btn xs primary" id="v29-prof-add" disabled>＋ ${esc(t("dashProfileNewBtn", "New Profile"))}</button>
      </div>
      <p class="hint">${esc(t("dashProfileHint", "Create read-only shareable URLs (?profile=id) with only selected tabs visible (e.g. Family / Guest Status or NOC Wallboard)."))}</p>
      <div id="v29-prof-list" class="hint">${esc(t("commonLoading", "Loading…"))}</div>
    `;
    grid.appendChild(card);
    ensureCardVisibility(card);
    card.querySelector("#v29-prof-add")?.addEventListener("click", () => openProfileModal(null));
    loadProfilesUi();
  }

  const ALL_PROFILE_TABS = ["map", "table", "rack", "ipam", "zigbee", "services", "stats", "audit", "flows", "rmm", "tools", "settings"];

  function locProfileTabName(tb) {
    const btn = document.getElementById("tab-" + tb);
    const txt = btn ? btn.textContent.trim() : "";
    return txt || tb;
  }

  const profileName = (p) => (p.name === "Family / Guest Status" ? t("dashProfileDefaultFamily", "Family / Guest Status")
    : p.name === "NOC Operations (Read-Only)" ? t("dashProfileDefaultNoc", "NOC Operations (Read-Only)") : p.name);

  function openProfileModal(existing) {
    document.getElementById("v29-prof-modal")?.remove();
    const isEdit = Boolean(existing);
    const curName = existing ? profileName(existing) : "";
    const selectedTabs = new Set(existing && Array.isArray(existing.tabs) && existing.tabs.length ? existing.tabs : ["map", "zigbee", "stats"]);
    const defTab = (existing && existing.defaultTab) || Array.from(selectedTabs)[0] || "map";
    const readOnly = existing ? existing.readOnly !== false : true;

    const modal = document.createElement("div");
    modal.id = "v29-prof-modal";
    modal.className = "modal-backdrop open";
    modal.innerHTML = `
      <div class="modal-card" style="max-width:460px;width:95vw">
        <div class="modal-head">
          <h3>👥 ${esc(isEdit ? t("dashProfileModalEdit", "Edit Dashboard Profile") : t("dashProfileModalNew", "New Dashboard Profile"))}</h3>
          <button type="button" class="btn xs" id="v29-pm-x">✕</button>
        </div>
        <div style="padding:14px;display:flex;flex-direction:column;gap:12px">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span style="font-weight:600">${esc(t("dashProfileNamePrompt", "Profile name (e.g. Guest Status):"))}</span>
            <input id="v29-pm-name" type="text" value="${esc(curName)}" placeholder="${esc(t("dashProfileDefaultFamily", "Family / Guest Status"))}" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px" />
          </label>
          <div>
            <div style="font-size:12px;font-weight:600;margin-bottom:6px">${esc(t("dashProfileVisibleTabs", "Visible Tabs"))}</div>
            <div id="v29-pm-tabs" style="display:grid;grid-template-columns:1fr 1fr;gap:6px 12px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface)">
              ${ALL_PROFILE_TABS.map((tb) => `
                <label class="chk" style="margin:0;font-size:12px">
                  <input type="checkbox" class="v29-pm-tab-chk" value="${esc(tb)}" ${selectedTabs.has(tb) ? "checked" : ""} />
                  <span>${esc(locProfileTabName(tb))}</span>
                </label>`).join("")}
            </div>
          </div>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
            <span style="font-weight:600">${esc(t("dashProfileDefTab", "Default Landing Tab"))}</span>
            <select id="v29-pm-def" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px"></select>
          </label>
          <label class="chk" style="margin:0;font-size:12px">
            <input type="checkbox" id="v29-pm-ro" ${readOnly ? "checked" : ""} />
            <span>${esc(t("dashProfileReadOnly", "Enforce Read-Only Mode"))}</span>
          </label>
          <div id="v29-pm-err" class="hint" style="color:var(--danger-text,#f87171);min-height:14px"></div>
          <div style="display:flex;justify-content:flex-end;gap:8px">
            <button type="button" class="btn xs" id="v29-pm-cancel">${esc(t("cancelBtn", "Cancel"))}</button>
            <button type="button" class="btn xs primary" id="v29-pm-save">💾 ${esc(t("commonSave", "Save"))}</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(modal);

    const defSel = modal.querySelector("#v29-pm-def");
    const syncDefOpts = () => {
      const checked = Array.from(modal.querySelectorAll(".v29-pm-tab-chk:checked")).map((c) => c.value);
      const prevVal = defSel.value || defTab;
      defSel.innerHTML = (checked.length ? checked : ["map"]).map((tb) =>
        `<option value="${esc(tb)}" ${tb === prevVal ? "selected" : ""}>${esc(locProfileTabName(tb))}</option>`
      ).join("");
    };
    syncDefOpts();
    modal.querySelectorAll(".v29-pm-tab-chk").forEach((c) => c.addEventListener("change", syncDefOpts));

    const close = () => modal.remove();
    modal.querySelector("#v29-pm-x")?.addEventListener("click", close);
    modal.querySelector("#v29-pm-cancel")?.addEventListener("click", close);
    modal.addEventListener("click", (e) => { if (e.target === modal) close(); });

    modal.querySelector("#v29-pm-save")?.addEventListener("click", async () => {
      const errEl = modal.querySelector("#v29-pm-err");
      const name = (modal.querySelector("#v29-pm-name")?.value || "").trim().slice(0, 60);
      const tabs = Array.from(modal.querySelectorAll(".v29-pm-tab-chk:checked")).map((c) => c.value);
      if (!name) { errEl.textContent = t("dashProfileErrName", "Please enter a profile name."); return; }
      if (!tabs.length) { errEl.textContent = t("dashProfileErrTabs", "Select at least one visible tab."); return; }
      const dTab = tabs.includes(defSel.value) ? defSel.value : tabs[0];
      const ro = Boolean(modal.querySelector("#v29-pm-ro")?.checked);
      if (isEdit) {
        if (name !== curName) existing.name = name;  // the ready-made names stay translatable
        existing.tabs = tabs;
        existing.defaultTab = dTab;
        existing.readOnly = ro;
      } else {
        const baseId = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 24) || `prof-${Date.now()}`;
        const id = cachedProfiles.some((x) => x.id === baseId) ? `${baseId}-${Date.now().toString().slice(-4)}` : baseId;
        cachedProfiles.push({ id, name, tabs, readOnly: ro, defaultTab: dTab });
      }
      close();
      await saveProfilesUi();
    });
    setTimeout(() => modal.querySelector("#v29-pm-name")?.focus(), 40);
  }

  async function saveProfilesUi() {
    try {
      const j = await fetchJson("/api/v29/profiles", { method: "POST", headers: authHeaders(), body: JSON.stringify({ profiles: cachedProfiles }) });
      if (j.ok && Array.isArray(j.profiles)) cachedProfiles = j.profiles;
      renderProfilesUi();
    } catch (err) {
      loadProfilesUi();  // nothing was saved: show what the server has
      (window.Z9UI ? window.Z9UI.alert : alert)(trMsg(err.message || err));
    }
  }

  async function loadProfilesUi() {
    cachedProfiles = null;
    try {
      cachedProfiles = (await fetchJson("/api/v29/profiles", { headers: authHeaders() })).profiles || [];
      renderProfilesUi();
    } catch (e) {
      const el = document.getElementById("v29-prof-list");
      if (el) el.textContent = "❌ " + e.message;
    }
    const add = document.getElementById("v29-prof-add");
    if (add) add.disabled = !cachedProfiles;
  }

  function renderProfilesUi() {
    const el = document.getElementById("v29-prof-list");
    if (!el || !cachedProfiles) return;
    const locTab = (tb) => {
      const btn = document.getElementById("tab-" + tb);
      const txt = btn ? btn.textContent.trim() : "";
      return txt || tb;
    };
    el.innerHTML = cachedProfiles.map((p) => {
      const url = `${location.origin}${location.pathname}?profile=${encodeURIComponent(p.id)}`;
      const dispName = profileName(p);
      const dispTabs = (p.tabs || []).map(locTab).join(", ");
      return `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding:6px 0;border-bottom:1px solid rgba(148,163,184,0.14);font-size:12px">
          <div><b>${esc(dispName)}</b> <span class="hint">(${esc(dispTabs)})</span></div>
          <div style="display:flex;gap:5px">
            <a class="btn xs" href="${esc(url)}" target="_blank">↗ ${esc(t("commonOpenLinkBtn", "Open"))}</a>
            <button type="button" class="btn xs" data-prof-copy="${esc(url)}">📋 ${esc(t("contCopyBtn", "Copy"))}</button>
            <button type="button" class="btn xs" data-prof-ren="${esc(p.id)}" title="${esc(t("dashProfileWsRename", "Rename"))}">✏️</button>
            <button type="button" class="btn xs danger" data-prof-del="${esc(p.id)}">🗑</button>
          </div>
        </div>
      `;
    }).join("") || `<div class="hint">—</div>`;

    el.querySelectorAll("[data-prof-copy]").forEach((btn) => {
      btn.addEventListener("click", () => {
        copyText(btn.dataset.profCopy);
      });
    });
    el.querySelectorAll("[data-prof-ren]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = cachedProfiles.find((x) => x.id === btn.dataset.profRen);
        if (target) openProfileModal(target);
      });
    });
    el.querySelectorAll("[data-prof-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const gone = cachedProfiles.find((x) => x.id === btn.dataset.profDel);
        if (!gone || !(await askDelete(profileName(gone)))) return;
        cachedProfiles = cachedProfiles.filter((x) => x.id !== btn.dataset.profDel);
        await saveProfilesUi();
      });
    });
  }

  function refreshLanguage() {
    document.getElementById("settings-v29-profiles-card")?.remove();
    mountProfilesSettingsCard();
  }

  function boot() {
    applyUrlProfileIfPresent();
    mountProfilesSettingsCard();
    window.addEventListener("z9:signed-in", loadProfilesUi);
    window.addEventListener("z9:langchange", refreshLanguage);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
