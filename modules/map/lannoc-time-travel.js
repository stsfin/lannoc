/* Z9 Control Center — Compares the map with an earlier one: a window of its own, and a tab of the MSP hub. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, openModal } = window.LanMapCore;

  // One time-travel view for both entry points (Tools palette and the MSP hub's Time-Machine tab):
  // compare the live map, snapshots captured by hand and Git topology backup commits with each other.
  async function renderTimeTravel(box) {
    if (!box) return;
    const fmtTs = (v) => window.LanMapI18n?.formatDateTime?.(v) || String(v || "").replace("T", " ").slice(0, 16);
    let src;
    try {
      src = await fetchJson("/api/v60/timemachine/snapshots");
    } catch (e) {
      box.innerHTML = `<div class="hint">❌ ${esc(trMsg(e.message))}</div>`;
      return;
    }
    const snaps = src.snapshots || [];
    const commits = (src.git && src.git.snapshots) || [];
    const devices = (n) => t("timeTravelDevices", "{n} devices").replace("{n}", n);
    const opt = (v, label) => `<option value="${esc(v)}">${esc(label)}</option>`;
    const options = [
      opt("live", t("timeTravelLive", "Live map")),
      snaps.length ? `<optgroup label="${esc(t("timeTravelSnapshots", "Saved snapshots"))}">${snaps.map((s) => opt(s.id, `${s.label && s.label !== s.ts ? `${s.label} · ` : ""}${fmtTs(s.ts)} (${devices(s.node_count)})`)).join("")}</optgroup>` : "",
      commits.length ? `<optgroup label="${esc(t("timeTravelGit", "Git topology backup"))}">${commits.map((c) => opt(c.ref || `git:${c.fullSha}`, `${c.sha} · ${c.date} · ${c.msg}`)).join("")}</optgroup>` : "",
    ].join("");
    const empty = !snaps.length && !commits.length;
    box.innerHTML = `
      <div class="v24-row" style="flex-wrap:wrap;gap:6px;align-items:center">
        <label style="font-size:12px">${esc(t("timeTravelFrom", "From"))} <select id="tt-from">${options}</select></label>
        <span>→</span>
        <label style="font-size:12px">${esc(t("timeTravelTo", "To"))} <select id="tt-to">${options}</select></label>
        <button type="button" class="btn xs" id="tt-capture">📸 ${esc(t("timeTravelCapture", "Capture snapshot"))}</button>
      </div>
      <div id="tt-out" class="hint" style="font-size:12px;margin-top:8px">${empty ? esc(t("timeTravelEmpty", "No snapshots yet. Capture one, or set up Git topology backup in Settings → Alerts & Backups.")) : ""}</div>
    `;
    const from = box.querySelector("#tt-from");
    const to = box.querySelector("#tt-to");
    const out = box.querySelector("#tt-out");
    // Start with the newest saved point in time against the live map.
    const newest = snaps[0]?.id || (commits[0] && (commits[0].ref || `git:${commits[0].fullSha}`)) || "live";
    if (from) from.value = newest;
    if (to) to.value = "live";
    const names = (rows) => rows.map((x) => esc(x.label || x.id)).join(", ") || "—";
    const run = async () => {
      if (!from || !to || from.value === to.value) { if (!empty) out.textContent = t("timeTravelPickTwo", "Pick two different points in time."); return; }
      out.textContent = t("timeTravelComparing", "Comparing…");
      try {
        const r = await fetchJson(`/api/v60/timemachine/diff?from=${encodeURIComponent(from.value)}&to=${encodeURIComponent(to.value)}`);
        const changed = (r.changed || []).map((x) => `${esc(x.label)} (${x.oldIp !== x.newIp ? `${esc(x.oldIp || "—")}→${esc(x.newIp || "—")}` : ""}${x.oldRoom !== undefined ? `${x.oldIp !== x.newIp ? ", " : ""}${esc(x.oldRoom || "—")}→${esc(x.newRoom || "—")}` : ""})`).join(", ") || "—";
        out.innerHTML = `
          <div style="color:var(--green)"><b>＋ ${esc(t("timeTravelAdded", "Added"))} (${(r.added || []).length}):</b> ${names(r.added || [])}</div>
          <div style="color:var(--red);margin-top:4px"><b>－ ${esc(t("timeTravelRemoved", "Removed"))} (${(r.removed || []).length}):</b> ${names(r.removed || [])}</div>
          <div style="color:var(--amber);margin-top:4px"><b>✎ ${esc(t("timeTravelChanged", "IP or room changed"))} (${(r.changed || []).length}):</b> ${changed}</div>
          ${r.status_compared ? `
          <div style="margin-top:4px"><b>⬇ ${esc(t("timeTravelWentOffline", "Went offline"))} (${(r.went_offline || []).length}):</b> ${names(r.went_offline || [])}</div>
          <div style="margin-top:4px"><b>⬆ ${esc(t("timeTravelCameOnline", "Came online"))} (${(r.came_online || []).length}):</b> ${names(r.came_online || [])}</div>` : `<div style="margin-top:4px">${esc(t("timeTravelNoStatus", "Online status is not compared: Git backups do not store it."))}</div>`}
          <div style="margin-top:4px"><b>🔗 ${esc(t("timeTravelLinks", "Links"))}:</b> +${(r.links_added || []).length} / −${(r.links_removed || []).length}</div>
        `;
      } catch (e) { out.textContent = "❌ " + trMsg(e.message); }
    };
    from?.addEventListener("change", run);
    to?.addEventListener("change", run);
    box.querySelector("#tt-capture")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v60/timemachine/snapshot", { method: "POST", headers: authHeaders(), body: "{}" });
        window.LanMapUI?.toast?.(t("timeTravelCaptured", "Topology snapshot saved."), "ok");
        renderTimeTravel(box);
      } catch (e) { out.textContent = "❌ " + trMsg(e.message); }
    });
    if (!empty) run();
  }

  async function openTimeTravelModal() {
    const m = openModal("v42-tt-modal", `🕰️ ${esc(t("v42TimeTravel", "Topology Time-Travel & Visual Diff"))}`, `<div id="v42-tt-box"></div>`);
    await renderTimeTravel(m.querySelector("#v42-tt-box"));
  }

  window.LanMapTimeTravel = { open: openTimeTravelModal, render: renderTimeTravel };
})();
