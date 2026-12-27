/* Z9 Control Center — The settings card for planned maintenance windows. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, ensureCardVisibility, say, askDelete } = window.LanMapCore;

  let _maintList = null;

  function mountMaintenanceCard(again) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v40-maint-card");
    if (card && !again) return;
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v40-maint-card";
      card.dataset.v26Cat = "backups";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🗓️ ${esc(t("v40MaintTitle", "Planned Maintenance Windows"))}</h2>
          <span class="badge" id="v40-m-count"></span>
        </div>
        <button type="button" class="btn xs primary" id="v40-m-add">＋ ${esc(t("v40MaintAddBtn", "Schedule"))}</button>
      </div>
      <p class="hint">${esc(t("v40MaintHint", "Schedule maintenance for a device or room (its name, IP or room name). While a window runs, that device's outage alerts are muted. The time still counts toward SLA uptime."))}</p>
      <div class="v24-row">
        <input id="v40-m-tgt" type="text" placeholder="${esc(t("v40MaintTgtPh", "Device or Room name"))}" style="flex:1;min-width:140px" />
        <input id="v40-m-rsn" type="text" placeholder="${esc(t("v40MaintRsnPh", "Reason (e.g. Firmware upgrade)"))}" style="flex:1.2;min-width:160px" />
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v40-m-start" type="datetime-local" style="flex:1" />
        <input id="v40-m-end" type="datetime-local" style="flex:1" />
      </div>
      <div id="v40-m-msg" class="hint" style="font-size:12px;margin-top:4px"></div>
      <div id="v40-m-list" style="margin-top:8px;display:flex;flex-direction:column;gap:4px"></div>
    `;
    card.querySelector("#v40-m-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v40/maintenance", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            target: card.querySelector("#v40-m-tgt")?.value?.trim() || "",
            reason: card.querySelector("#v40-m-rsn")?.value?.trim() || "Planned maintenance",
            start: card.querySelector("#v40-m-start")?.value || "",
            end: card.querySelector("#v40-m-end")?.value || "",
          }),
        });
        _maintList = res.windows || [];
        ["tgt", "rsn", "start", "end"].forEach((x) => { card.querySelector(`#v40-m-${x}`).value = ""; });
        renderMaintenance();
      } catch (e) { say("v40-m-msg", "❌ " + e.message); }
    });
    renderMaintenance();
  }

  function renderMaintenance() {
    const list = document.getElementById("v40-m-list");
    if (!list || !_maintList) return;
    const count = document.getElementById("v40-m-count");
    count.className = `badge ${_maintList.length ? "ok" : ""}`;
    count.textContent = `${_maintList.length} ${t("v40MaintActiveLbl", "scheduled")}`;
    say("v40-m-msg", "");
    const when = (iso, none) => (iso ? window.LanMapI18n?.formatDateTime?.(iso) || iso.replace("T", " ") : none);
    list.innerHTML = _maintList.map((w) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:4px 8px;border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        <span><b>${esc(w.target)}</b> · ${esc(w.reason)} <span class="hint">(${esc(when(w.start, t("v40MaintNow", "now")))} → ${esc(when(w.end, t("v40MaintOpen", "open")))})</span>${w.active ? ` <span class="badge ok">${esc(t("v40MaintRunning", "running"))}</span>` : ""}</span>
        <button type="button" class="btn xs danger v40-m-del" data-id="${esc(w.id)}" aria-label="${esc(t("v40MaintDel", "Delete window"))}" title="${esc(t("v40MaintDel", "Delete window"))}">✕</button>
      </div>
    `).join("");
    list.querySelectorAll(".v40-m-del").forEach((b) => {
      b.addEventListener("click", async () => {
        if (!(await askDelete(_maintList.find((w) => w.id === b.dataset.id)?.target || ""))) return;
        try {
          const res = await fetchJson("/api/v40/maintenance/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) });
          _maintList = res.windows || [];
          renderMaintenance();
        } catch (e) { say("v40-m-msg", "❌ " + e.message); }
      });
    });
  }

  function loadMaintenance() {
    mountMaintenanceCard();
    fetchJson("/api/v40/maintenance").then((m) => { _maintList = m.windows || []; renderMaintenance(); }).catch((e) => say("v40-m-msg", "❌ " + e.message));
  }

  function boot() {
    loadMaintenance();
    document.getElementById("tab-settings")?.addEventListener("click", loadMaintenance);
    window.addEventListener("lanmap:signed-in", loadMaintenance);
    window.addEventListener("lanmap:langchange", () => mountMaintenanceCard(true));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
