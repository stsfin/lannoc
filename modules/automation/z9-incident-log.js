/* Z9 Control Center — The incident log on Audit: outages and incidents with their cause and solution. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, serverText, toast, redrawCard, askDelete } = window.Z9Core;

  let cachedIncidents = [];
  let showClosedIncidents = false;
  let incidentsShown = 12;
  const drafts = new Map();  // notes typed and not saved yet: the list is drawn again after every change

  function mountIncidentsCard() {
    const statsGrid = document.getElementById("audit-grid") || document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v28-incidents-card")) return;

    const card = document.createElement("div");
    card.id = "v28-incidents-card";
    card.className = "v24-card";
    card.innerHTML = `
      <div class="v24-head">
        <h3>🚨 ${esc(t("incidentTitle", "Incident Timeline & Post-Mortem Log"))}</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs primary" id="v28-inc-new">＋ ${esc(t("incidentBtn", "Log Incident"))}</button>
          <button type="button" class="btn xs hidden" id="v28-inc-close-resolved" title="${esc(t("incidentCloseResolvedTip", "Close every resolved incident at once. They stay saved with their post-mortem notes."))}">✔ ${esc(t("incidentCloseResolved", "Close resolved"))} <span id="v28-inc-close-count"></span></button>
          <label class="hint hidden" id="v28-inc-show-closed-wrap" style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;cursor:pointer"><input type="checkbox" id="v28-inc-show-closed" ${showClosedIncidents ? "checked" : ""} /> ${esc(t("incidentShowClosed", "Show closed"))} <span id="v28-inc-closed-count"></span></label>
          <button type="button" class="btn xs" id="v28-inc-refresh">🔄 ${esc(t("commonRefreshBtn", "Refresh"))}</button>
        </div>
      </div>
      <div id="v28-inc-form" class="hidden" style="margin-bottom:10px;padding:10px;border-radius:8px;border:1px solid var(--border,#334155);background:var(--panel2)">
        <div class="v24-row">
          <input id="v28-inc-f-title" type="text" placeholder="${esc(t("incidentTitlePh", "Incident title (e.g. ISP Fiber Drop / Switch Reboot)"))}" style="flex:1;min-width:200px" />
          <select id="v28-inc-f-sev" class="btn xs">
            <option value="critical">${esc(t("logAlertSevCrit", "Critical"))}</option>
            <option value="warning" selected>${esc(t("logAlertSevWarn", "Warning"))}</option>
            <option value="info">${esc(t("logAlertSevInfo", "Info"))}</option>
          </select>
          <button type="button" class="btn xs primary" id="v28-inc-f-save">💾 ${esc(t("commonSave", "Save"))}</button>
        </div>
        <div class="v28-inc-notes">
          <textarea id="v28-inc-f-root" placeholder="${esc(t("incidentRootPh", "Root cause notes…"))}"></textarea>
          <textarea id="v28-inc-f-res" placeholder="${esc(t("incidentResPh", "Resolution / fix notes…"))}"></textarea>
        </div>
      </div>
      <div id="v28-inc-list" class="hint">${esc(t("commonLoading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);

    card.querySelector("#v28-inc-new")?.addEventListener("click", () => {
      card.querySelector("#v28-inc-form")?.classList.toggle("hidden");
    });
    card.querySelector("#v28-inc-refresh")?.addEventListener("click", () => loadIncidents());
    card.querySelector("#v28-inc-show-closed")?.addEventListener("change", (e) => {
      showClosedIncidents = !!e.target.checked;
      renderIncidents();
    });
    card.querySelector("#v28-inc-close-resolved")?.addEventListener("click", async () => {
      const ask = t("incidentCloseConfirm", "Close all resolved incidents? They stay saved with their notes; tick Show closed to see them again.");
      if (!(await window.Z9UI.confirm(ask))) return;
      try {
        await fetchJson("/api/v28/incidents/close-resolved", { method: "POST", headers: authHeaders(), body: "{}" });
        loadIncidents();
      } catch (err) {
        toast(err.message, "err");
      }
    });
    card.querySelector("#v28-inc-f-save")?.addEventListener("click", async () => {
      const title = (card.querySelector("#v28-inc-f-title")?.value || "").trim();
      if (!title) return toast(t("runbookWikiErrTitle", "Enter a title."), "warn");
      try {
        await fetchJson("/api/v28/incidents", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            title,
            severity: card.querySelector("#v28-inc-f-sev")?.value || "warning",
            rootCause: card.querySelector("#v28-inc-f-root")?.value || "",
            resolution: card.querySelector("#v28-inc-f-res")?.value || "",
          }),
        });
        card.querySelector("#v28-inc-f-title").value = "";
        card.querySelector("#v28-inc-f-root").value = "";
        card.querySelector("#v28-inc-f-res").value = "";
        card.querySelector("#v28-inc-form")?.classList.add("hidden");
        loadIncidents();
      } catch (err) {
        toast(err.message, "err");
      }
    });
  }

  async function loadIncidents() {
    try {
      const j = await fetchJson("/api/v28/incidents");
      cachedIncidents = Array.isArray(j.incidents) ? j.incidents : [];
    } catch (err) {
      const listEl = document.getElementById("v28-inc-list");
      if (listEl) listEl.textContent = `⚠ ${err.message}`;
      return;
    }
    renderIncidents();
  }

  // 95 -> "1 h 35 min"
  const lasted = (min) => [[Math.floor(min / 1440), "d"], [Math.floor((min % 1440) / 60), "h"], [min % 60, "min"]].filter(([n]) => n).map(([n, unit]) => `${n} ${unit}`).join(" ");

  function renderIncidents() {
    const listEl = document.getElementById("v28-inc-list");
    if (!listEl) return;
    const closedCount = cachedIncidents.filter((x) => x.closed).length;
    const resolvedOpen = cachedIncidents.filter((x) => x.status === "resolved" && !x.closed).length;
    const closeBtn = document.getElementById("v28-inc-close-resolved");
    if (closeBtn) {
      closeBtn.classList.toggle("hidden", !resolvedOpen);
      document.getElementById("v28-inc-close-count").textContent = resolvedOpen ? `(${resolvedOpen})` : "";
    }
    const showWrap = document.getElementById("v28-inc-show-closed-wrap");
    if (showWrap) {
      showWrap.classList.toggle("hidden", !closedCount);
      document.getElementById("v28-inc-closed-count").textContent = closedCount ? `(${closedCount})` : "";
    }
    if (!cachedIncidents.length) {
      listEl.innerHTML = `<div class="hint">${esc(t("incidentEmpty", "No incidents logged yet. Outages are automatically grouped here, or click ＋ Log Incident to record one."))}</div>`;
      return;
    }
    const visible = cachedIncidents.filter((x) => showClosedIncidents || !x.closed);
    if (!visible.length) {
      listEl.innerHTML = `<div class="hint">${esc(t("incidentAllClosed", "No open incidents. Tick Show closed to see the closed ones."))}</div>`;
      return;
    }
    listEl.innerHTML = visible.slice(0, incidentsShown).map((inc) => {
      const sevCls = inc.severity === "critical" ? "err" : inc.severity === "warning" ? "warn" : "ok";
      const stCls = inc.closed ? "" : inc.status === "resolved" ? "ok" : "err";
      const stLbl = inc.closed ? t("incidentClosed", "Closed") : inc.status === "resolved" ? t("incidentResolved", "Resolved") : t("incidentOpen", "Open");
      const nodesHtml = (inc.affectedNodes || []).slice(0, 6).map((n) => `<span class="v24-pill" style="font-size:10px">${esc(n.label || n.id)}</span>`).join(" ");
      const dt = inc.startedAt ? (window.Z9I18n?.formatTs?.(inc.startedAt) ?? inc.startedAt.replace("T", " ").replace("Z", " UTC")) : "";
      return `
        <div class="v28-inc-item" data-inc-id="${esc(inc.id)}">
          <div class="v28-inc-head">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
              <span class="v24-pill ${sevCls}">${esc({ critical: t("logAlertSevCrit", "Critical"), warning: t("logAlertSevWarn", "Warning"), info: t("logAlertSevInfo", "Info") }[inc.severity] || inc.severity)}</span>
              <span class="v24-pill ${stCls}">${esc(stLbl)}</span>
              <strong>${esc(serverText(inc.titleKey, inc.title, inc.titleParams))}</strong>
              <small class="hint">${esc(dt)}${inc.durationMin ? ` · ${esc(lasted(inc.durationMin))}${inc.autoGrouped && inc.status === "open" ? ` (${esc(t("incGoing", "still going"))})` : ""}` : ""}</small>
            </div>
            <div style="display:flex;gap:5px">
              <button type="button" class="btn xs" data-inc-toggle="${esc(inc.id)}">${inc.status === "resolved" ? esc(t("incidentReopen", "Reopen")) : esc(t("incidentResolve", "Resolve"))}</button>
              <button type="button" class="btn xs primary" data-inc-save="${esc(inc.id)}">💾 ${esc(t("commonSave", "Save"))}</button>
              <button type="button" class="btn xs danger" data-inc-del="${esc(inc.id)}">🗑</button>
            </div>
          </div>
          ${nodesHtml ? `<div style="margin-top:6px;display:flex;gap:4px;flex-wrap:wrap">${nodesHtml}</div>` : ""}
          <div class="v28-inc-notes">
            <textarea data-inc-root="${esc(inc.id)}" placeholder="${esc(t("incidentRootPh", "Root cause notes…"))}">${esc(inc.rootCause || "")}</textarea>
            <textarea data-inc-res="${esc(inc.id)}" placeholder="${esc(t("incidentResPh", "Resolution / fix notes…"))}">${esc(inc.resolution || "")}</textarea>
          </div>
        </div>
      `;
    }).join("") + (visible.length > incidentsShown ? `<button type="button" class="btn xs" data-inc-more>${esc(t("listMore", "+{n} more", { n: visible.length - incidentsShown }))}</button>` : "");
    listEl.querySelector("[data-inc-more]")?.addEventListener("click", () => { incidentsShown += 50; renderIncidents(); });
    listEl.querySelectorAll("textarea").forEach((el) => {
      const key = el.dataset.incRoot ? `root ${el.dataset.incRoot}` : `res ${el.dataset.incRes}`;
      if (drafts.has(key)) el.value = drafts.get(key);
      el.addEventListener("input", () => drafts.set(key, el.value));
    });

    listEl.querySelectorAll("[data-inc-save]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.incSave;
        const inc = cachedIncidents.find((x) => x.id === id);
        if (!inc) return;
        const rootCause = listEl.querySelector(`[data-inc-root="${CSS.escape(id)}"]`)?.value || "";
        const resolution = listEl.querySelector(`[data-inc-res="${CSS.escape(id)}"]`)?.value || "";
        try {
          await fetchJson("/api/v28/incidents", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({ id, rootCause, resolution, status: inc.status, severity: inc.severity }),
          });
          Object.assign(inc, { rootCause, resolution });
          drafts.delete(`root ${id}`);
          drafts.delete(`res ${id}`);
          btn.textContent = "✓";
          setTimeout(() => { btn.textContent = `💾 ${t("commonSave", "Save")}`; }, 1200);
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    listEl.querySelectorAll("[data-inc-toggle]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.incToggle;
        const inc = cachedIncidents.find((x) => x.id === id);
        if (!inc) return;
        const nextStatus = inc.status === "resolved" ? "open" : "resolved";
        try {
          await fetchJson("/api/v28/incidents", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({ id, status: nextStatus }),
          });
          loadIncidents();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });

    listEl.querySelectorAll("[data-inc-del]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.incDel;
        const inc = cachedIncidents.find((x) => x.id === id);
        if (!inc || !(await askDelete(serverText(inc.titleKey, inc.title, inc.titleParams)))) return;
        try {
          await fetchJson("/api/v28/incidents/delete", {
            method: "POST",
            headers: authHeaders(),
            body: JSON.stringify({ id }),
          });
          loadIncidents();
        } catch (err) {
          toast(err.message, "err");
        }
      });
    });
  }

  function boot() {
    mountIncidentsCard();
    loadIncidents();
    window.addEventListener("z9:signed-in", loadIncidents);
    window.addEventListener("z9:langchange", () => {
      redrawCard("v28-incidents-card", mountIncidentsCard);
      loadIncidents();
    });
  }

  boot();
})();
