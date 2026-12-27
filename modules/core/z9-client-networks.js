/* Z9 Control Center — The settings card with the client networks: each has its own map and settings, and the server shows one of them. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, toast, askDelete, press, ensureCardVisibility, serverText } = window.LanMapCore;

  function mountWorkspacesCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v50-workspaces-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v50-workspaces-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "business";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🏢 ${esc(t("v50WsTitle", "List of client networks"))}</h3>
        <button type="button" class="btn xs primary" id="v50-ws-add">＋ ${esc(t("addBtn", "Add"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50WsDesc", "Each client network has its own map and settings. Switching changes what the whole server shows, for everybody."))}</p>
      <div id="v50-ws-list" style="display:flex;flex-direction:column;gap:4px;font-size:11.5px"></div>
    `;

    const openWorkspaceModal = (existing) => {
      document.getElementById("v50-ws-modal")?.remove();
      const isEdit = Boolean(existing);
      const modal = document.createElement("div");
      modal.id = "v50-ws-modal";
      modal.className = "modal-backdrop open";
      modal.innerHTML = `
        <div class="modal-card" style="max-width:420px;width:95vw">
          <div class="modal-head">
            <h3>🏢 ${esc(isEdit ? t("v50WsRename", "Rename") : t("addBtn", "Add"))}</h3>
            <button type="button" class="btn xs" id="v50-wm-x">✕</button>
          </div>
          <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span style="font-weight:600">${esc(t("v50WsPrompt", "Client / Workspace name:"))}</span>
              <input id="v50-wm-name" type="text" value="${esc(existing?.dispName || "")}" placeholder="${esc(t("v50WsPrimaryNet", "Primary Network"))}" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px" />
            </label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px">
              <span style="font-weight:600">IT Glue Org ID <span class="hint">(${esc(t("optionalLabel", "optional"))})</span></span>
              <input id="v50-wm-itg" type="text" value="${esc(existing?.itglueOrgId || "")}" placeholder="123456" style="width:100%;padding:7px 10px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px" />
            </label>
            <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:4px">
              <button type="button" class="btn xs" id="v50-wm-cancel">${esc(t("cancelBtn", "Cancel"))}</button>
              <button type="button" class="btn xs primary" id="v50-wm-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
            </div>
          </div>
        </div>
      `;
      document.body.appendChild(modal);
      const close = () => modal.remove();
      const inpName = modal.querySelector("#v50-wm-name");
      const inpItg = modal.querySelector("#v50-wm-itg");
      const submit = async () => {
        const name = (inpName?.value || "").trim().slice(0, 60);
        if (!name) { inpName?.focus(); return; }
        const itglueOrgId = (inpItg?.value || "").trim();
        try {
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: authHeaders(), body: JSON.stringify(isEdit ? { renameId: existing.id, newName: name, itglueOrgId } : { name, itglueOrgId }) });
          close();
          loadWs();
        } catch (e) { toast(e.message, "err"); }
      };
      modal.querySelector("#v50-wm-x")?.addEventListener("click", close);
      modal.querySelector("#v50-wm-cancel")?.addEventListener("click", close);
      modal.querySelector("#v50-wm-save")?.addEventListener("click", submit);
      modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
      inpName?.addEventListener("keydown", (e) => { if (e.key === "Enter") submit(); });
      setTimeout(() => { inpName?.focus(); inpName?.select(); }, 40);
    };

    const loadWs = async () => {
      const list = card.querySelector("#v50-ws-list");
      try {
        const r = await fetchJson("/api/v50/workspaces");
        list.innerHTML = (r.workspaces || []).map((w) => {
          const dispName = (w.id === "default" && (!w.name || w.name === "Primary Network"))
            ? t("v50WsPrimaryNet", "Primary Network")
            : w.name;
          const dispId = w.id === "default" ? t("v50WsDefaultTag", "default") : w.id;
          const small = [dispId, typeof w.nodeCount === "number" ? `${t("ui.devicesWord", "Devices")}: ${w.nodeCount}` : "", w.itglueOrgId ? `ITG:${w.itglueOrgId}` : ""].filter(Boolean).join(" · ");
          return `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:5px 8px;border:1px solid var(--border);border-radius:7px">
            <span><b>${esc(dispName)}</b> ${w.active ? `<span class="badge">${esc(t("v50WsActive", "Active"))}</span> ` : ""}<span class="hint">(${esc(small)})</span></span>
            <div style="display:flex;gap:4px;align-items:center">
              ${w.active ? "" : `<button type="button" class="btn xs primary v50-ws-sw" data-id="${esc(w.id)}" data-name="${esc(dispName)}">${esc(t("v50WsSwitch", "Switch"))}</button>`}
              <button type="button" class="btn xs v50-ws-ren" data-id="${esc(w.id)}" data-name="${esc(dispName)}" data-itg="${esc(w.itglueOrgId || "")}" title="${esc(t("v50WsRename", "Rename"))}">✏️</button>
              ${w.id !== "default" && !w.active ? `<button type="button" class="btn xs v50-ws-del" data-id="${esc(w.id)}" data-name="${esc(dispName)}">✕</button>` : ""}
            </div>
          </div>`;
        }).join("");
        list.querySelectorAll(".v50-ws-ren").forEach((b) => b.addEventListener("click", () => {
          openWorkspaceModal({ id: b.dataset.id, dispName: b.dataset.name || "", itglueOrgId: b.dataset.itg || "" });
        }));
        list.querySelectorAll(".v50-ws-sw").forEach((b) => press(b, async () => {
          const ask = serverText("v50WsSwitchAsk", "Switch to {name}? Everybody then sees its map and settings. Until you switch back, the alerts, flows and schedules in the settings of the other networks don't run.", { name: b.dataset.name });
          if (!(await window.LanMapUI.confirm(ask))) return;
          await fetchJson("/api/v50/workspaces/switch", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          localStorage.removeItem("lanmap_topology_v1");  // the copy of the other network's map in this browser
          window.location.reload();
        }));
        list.querySelectorAll(".v50-ws-del").forEach((b) => press(b, async () => {
          if (!(await askDelete(b.dataset.name))) return;
          await fetchJson("/api/v50/workspaces", { method: "POST", headers: authHeaders(), body: JSON.stringify({ deleteId: b.dataset.id }) });
          loadWs();
        }));
      } catch (e) { list.innerHTML = `<span class="hint">✕ ${esc(e.message)}</span>`; }
    };
    loadWs();

    card.querySelector("#v50-ws-add")?.addEventListener("click", () => openWorkspaceModal(null));
  }

  function boot() {
    mountWorkspacesCard();
    window.addEventListener("lanmap:signed-in", mountWorkspacesCard);
    window.addEventListener("lanmap:langchange", mountWorkspacesCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
