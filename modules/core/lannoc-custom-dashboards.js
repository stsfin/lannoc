/* Saved widget boards (Settings, Appearance): a name and the order of the widgets. No page shows a board yet (docs/ROADMAP.md). */
(() => {
  "use strict";
  const { t, esc, ico, toast, rmmHeaders, fetchJson, postJson, onTabOpen } = window.LanMapCore;
  const ID = "v63-dash-builder";
  let boards = [];
  let types = [];
  let widgets = [];
  let board = "";
  let dragged = -1;
  const $ = (s) => document.getElementById(ID)?.querySelector(s);

  const title = (type) => ({
    kpi_uptime: t("v56OnlineLbl", "Online"), rmm_patch_ring: t("v61KpiPatch", "Patch Compliance"), open_tickets: t("v69MobOpenTkts", "Open tickets"), top_talkers: t("v59NiNfTitle", "NetFlow / sFlow / IPFIX Top Talkers"),
    warranty_expiry: t("v61OmniGrpWar", "Warranties"), finops_savings: t("v63FinopsTitle", "Idle Virtual Machines & Servers"), sparkline_latency: t("v52IspLat", "Avg Latency"), alert_feed: t("v63CorrTitle", "Outage Cause & Flapping Devices"),
  }[type] || type);

  function draw() {
    $("#v63-db-widgets").innerHTML = widgets.map((w, i) => `
      <div draggable="true" data-i="${i}" style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);cursor:grab;display:flex;justify-content:space-between;align-items:center;gap:6px">
        <span style="font-size:12px;font-weight:600">${ico("menu", 12)} ${esc(title(w))}</span>
        <button type="button" class="btn xs" data-rm="${i}" title="${esc(t("v24DelBtn", "Delete"))}" aria-label="${esc(t("v24DelBtn", "Delete"))}">${ico("close", 11)}</button>
      </div>`).join("");
    const left = types.filter((x) => !widgets.includes(x));
    $("#v63-db-add").innerHTML = `<option value="">${esc(t("dashAdd", "Add a widget"))}</option>` + left.map((x) => `<option value="${esc(x)}">${esc(title(x))}</option>`).join("");
    $("#v63-db-add").disabled = !left.length;
    $("#v63-db-pick").innerHTML = `<option value="">${esc(t("dashNew", "New board"))}</option>` + boards.map((b) => `<option value="${esc(b.id)}">${esc(b.name)}</option>`).join("");
    $("#v63-db-pick").value = board;
    $("#v63-db-del").hidden = !board;
  }

  function pick(id) {
    const b = boards.find((x) => x.id === id);
    board = b?.id || "";
    widgets = b ? b.widgets.map((w) => w.type) : types.slice(0, 4);
    $("#v63-db-name").value = b?.name || "";
    draw();
  }

  async function load(id) {
    try {
      const r = await fetchJson("/api/v63/dashboards", { headers: rmmHeaders() });
      boards = r.dashboards;
      types = r.catalog.map((w) => w.type);
      pick(id);
    } catch (e) { $("#v63-db-widgets").textContent = e.message; }
  }

  function render() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById(ID)) return;
    const c = document.createElement("div");
    c.id = ID;
    c.className = "settings-card";
    c.dataset.v26Cat = "customization";
    c.innerHTML = `
      <div class="settings-card-head"><h3>${ico("grid", 15)} ${esc(t("v63DashTitle", "Custom Drag-and-Drop Dashboard Builder"))}</h3></div>
      <p class="hint" style="font-size:11.5px;margin:0 0 8px">${esc(t("v63DashHint", "Drag the widgets into the order you want. For now boards are only saved: there is no page that shows them yet."))}</p>
      <form style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <select id="v63-db-pick" class="btn xs" style="max-width:220px"></select>
        <input id="v63-db-name" type="text" maxlength="80" placeholder="${esc(t("v74AppsColName", "Name"))}" style="flex:1;min-width:140px" />
        <select id="v63-db-add" class="btn xs"></select>
        <button type="submit" class="btn xs primary">${esc(t("save", "Save"))}</button>
        <button type="button" class="btn xs" id="v63-db-del" hidden>${esc(t("v24DelBtn", "Delete"))}</button>
      </form>
      <div id="v63-db-widgets" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px"></div>`;
    grid.appendChild(c);
    const box = $("#v63-db-widgets");
    box.addEventListener("dragstart", (ev) => { dragged = Number(ev.target.closest("[data-i]")?.dataset.i ?? -1); });
    box.addEventListener("dragover", (ev) => ev.preventDefault());
    box.addEventListener("drop", (ev) => {
      ev.preventDefault();
      const to = Number(ev.target.closest("[data-i]")?.dataset.i ?? -1);
      if (dragged >= 0 && to >= 0) widgets.splice(to, 0, ...widgets.splice(dragged, 1));
      dragged = -1;
      draw();
    });
    box.addEventListener("click", (ev) => {
      const rm = ev.target.closest("[data-rm]");
      if (rm) { widgets.splice(Number(rm.dataset.rm), 1); draw(); }
    });
    $("#v63-db-pick").addEventListener("change", (ev) => pick(ev.target.value));
    $("#v63-db-add").addEventListener("change", (ev) => { if (ev.target.value) { widgets.push(ev.target.value); draw(); } });
    c.querySelector("form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const r = await postJson("/api/v63/dashboards/save", { ...(board ? { id: board } : {}), name: $("#v63-db-name").value, widgets: widgets.map((type) => ({ type })) });
        toast(t("v61Saved", "Saved"), "ok");
        load(r.dashboard.id);
      } catch (e) { toast(e.message, "err"); }
    });
    $("#v63-db-del").addEventListener("click", async () => {
      const label = t("v24DelBtn", "Delete");
      if (!(await window.LanMapUI.confirm(`${label}: ${boards.find((b) => b.id === board)?.name}?`, { title: label, confirmText: label, cancelText: t("v64CmdCancel", "Cancel"), danger: true }))) return;
      try { await postJson("/api/v63/dashboards/delete", { id: board }); load(""); } catch (e) { toast(e.message, "err"); }
    });
    load("");
  }

  onTabOpen("tab-settings", render);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(render, 300));
  else setTimeout(render, 300);
})();
