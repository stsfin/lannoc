/* Z9 Control Center — The card Scheduled Wake-on-LAN & Power Groups on the Stats page. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, addStatsCard, fetchJson, serverText, toast } = window.LanMapCore;

  function mount() {
    addStatsCard("v24-wol-card", `
      <div class="v24-head">
        <h3>⚡ ${esc(t("v24WolTitle", "Scheduled Wake-on-LAN & Power Groups"))}</h3>
      </div>
      <div class="v24-row">
        <input id="v24-wol-gname" type="text" placeholder="${esc(t("v24WolGroupPh", "Group name (e.g. Homelab)"))}" style="width:160px" />
        <input id="v24-wol-gmacs" type="text" placeholder="${esc(t("v24WolMacsPh", "MACs comma-separated"))}" style="flex:1;min-width:150px" />
        <button type="button" class="btn xs primary" id="v24-wol-add-group">＋ ${esc(t("v24AddGroupBtn", "Add Group"))}</button>
      </div>
      <div class="v24-row">
        <input id="v24-wol-sname" type="text" placeholder="${esc(t("v24WolSchedPh", "Schedule name"))}" style="width:140px" />
        <input id="v24-wol-smac" type="text" placeholder="AA:BB:CC:DD:EE:FF" list="v24-wol-groups" style="width:145px" /><datalist id="v24-wol-groups"></datalist>
        <input id="v24-wol-stime" type="time" value="02:00" />
        <button type="button" class="btn xs primary" id="v24-wol-add-sched">＋ ${esc(t("v24AddSchedBtn", "Add Schedule"))}</button>
      </div>
      <div id="v24-wol-body"></div>
    `);
    document.getElementById("v24-wol-add-group")?.addEventListener("click", addWolGroup);
    document.getElementById("v24-wol-add-sched")?.addEventListener("click", addWolSchedule);
    loadWolPanel();
  }

  let wolState = null;  // null until the saved groups and schedules are here: adding to an empty list would replace them

  async function loadWolPanel() {
    const body = document.getElementById("v24-wol-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v24/wol-automation");
      wolState = { groups: j.groups || [], schedules: j.schedules || [] };
    } catch (err) {
      if (!wolState) {
        body.innerHTML = `<div class="hint">⚠ ${esc(trMsg(err.message || err))}</div>`;
        return;
      }
    }
    renderWolPanel(body);
  }

  function renderWolPanel(body) {
    const groupName = (id) => (wolState.groups || []).find((g) => g.id === id)?.name || id;
    const list = document.getElementById("v24-wol-groups");
    if (list) list.innerHTML = (wolState.groups || []).map((g) => `<option value="${esc(g.name)}"></option>`).join("");
    const lastRun = (s) => (s.lastRunAt ? ` · ${s.lastSent ? "✓" : "⚠"} ${esc(serverText("wolLastRun", "Last run: {date}", { date: window.LanMapI18n?.formatDateTime?.(s.lastRunAt) || s.lastRunAt }))}${s.lastSent ? "" : ` (${esc(t("v24WolFailed", "WoL failed"))})`}` : "");
    const gHtml = (wolState.groups || []).map((g) => `
      <div class="v24-row" style="justify-content:space-between;padding:4px 8px;border:1px solid rgba(148,163,184,0.16);border-radius:8px">
        <span><b>${esc(g.name)}</b> <small>(${(g.macs || []).length} MAC)</small></span>
        <span>
          <button type="button" class="btn xs primary" data-wake-gid="${esc(g.id)}">⚡ ${esc(t("v24WakeNowBtn", "Wake Group"))}</button>
          <button type="button" class="btn xs" data-del-gid="${esc(g.id)}">✕</button>
        </span>
      </div>`).join("");
    const sHtml = (wolState.schedules || []).map((s) => `
      <div class="v24-row" style="justify-content:space-between;padding:4px 8px;border:1px solid rgba(148,163,184,0.16);border-radius:8px">
        <span>🕒 <b>${esc(s.timeHHMM)}</b> · ${esc(s.name)} <small>(${esc(s.mac || groupName(s.groupId))})${lastRun(s)}</small></span>
        <button type="button" class="btn xs" data-del-sid="${esc(s.id)}">✕</button>
      </div>`).join("");
    body.innerHTML = (gHtml + sHtml) || `<div class="hint">${esc(t("v24NoWolItems", "No power groups or WoL schedules configured yet."))}</div>`;
    body.querySelectorAll("[data-wake-gid]").forEach((b) => b.addEventListener("click", async () => {
      try {
        const j = await fetchJson("/api/v24/wol-automation/wake-group", { method: "POST", headers: authHeaders(), body: JSON.stringify({ groupId: b.dataset.wakeGid }) });
        toast(`${t("v24WolSent", "WoL sent")} (${j.sent})${(j.failed || []).length ? ` · ${t("v24WolFailed", "WoL failed")}: ${j.failed.join(", ")}` : ""}`, (j.failed || []).length ? "err" : "ok");
      } catch (e) { toast(e.message, "err"); }
    }));
    body.querySelectorAll("[data-del-gid]").forEach((b) => b.addEventListener("click", async () => {
      await saveWolState({ ...wolState, groups: wolState.groups.filter((g) => g.id !== b.dataset.delGid) });
    }));
    body.querySelectorAll("[data-del-sid]").forEach((b) => b.addEventListener("click", async () => {
      await saveWolState({ ...wolState, schedules: wolState.schedules.filter((s) => s.id !== b.dataset.delSid) });
    }));
  }

  async function saveWolState(next) {
    try {
      const j = await fetchJson("/api/v24/wol-automation", { method: "POST", headers: authHeaders(), body: JSON.stringify(next) });
      wolState = { groups: j.groups || [], schedules: j.schedules || [] };
    } catch (e) { toast(e.message, "err"); }
    renderWolPanel(document.getElementById("v24-wol-body"));
  }

  async function addWolGroup() {
    const name = (document.getElementById("v24-wol-gname")?.value || "").trim();
    const macs = (document.getElementById("v24-wol-gmacs")?.value || "").split(",").map((x) => x.trim().toUpperCase()).filter(Boolean);
    if (!name || !macs.length) return;
    if (!wolState) await loadWolPanel();
    if (!wolState) return;
    await saveWolState({ ...wolState, groups: [...wolState.groups, { id: `grp-${Date.now()}`, name, macs, nodeIds: [] }] });
  }

  async function addWolSchedule() {
    const target = (document.getElementById("v24-wol-smac")?.value || "").trim();  // a MAC address, or the name of a group
    if (!target) return;
    if (!wolState) await loadWolPanel();
    if (!wolState) return;
    const groupId = wolState.groups.find((g) => g.name === target)?.id || "";
    const mac = groupId ? "" : target;
    const name = (document.getElementById("v24-wol-sname")?.value || "").trim() || target;
    const timeHHMM = document.getElementById("v24-wol-stime")?.value || "02:00";
    await saveWolState({ ...wolState, schedules: [...wolState.schedules, { id: `sch-${Date.now()}`, name, mac, groupId, timeHHMM, days: [0, 1, 2, 3, 4, 5, 6], enabled: true }] });
  }

  function boot() {
    mount();
    window.addEventListener("lanmap:signed-in", loadWolPanel);
    window.addEventListener("lanmap:langchange", () => {
      document.getElementById("v24-wol-card")?.remove();
      mount();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 150));
  else setTimeout(boot, 150);

  const _regHelp = (k, tk, tf, b) => window.LanMapHelp ? window.LanMapHelp.registerTopic(k, tk, tf, b) : (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push({ key: k, titleKey: tk, titleFallback: tf, bullets: b });
  _regHelp("wol", ...["v90HelpTWol", "Wake-on-LAN & boot sequences", [["v90HelpWol1", "Wake a device by its MAC address with Wake."], ["v90HelpWol2", "A boot sequence wakes devices in order, for example the NAS before the hypervisor. A step can wait until an IP answers before the next one starts."]]]);
})();
