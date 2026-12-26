/* Z9 Control Center — The settings card for the clock that starts flows, and flows that wait for an approval. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, toast, loadOrSay, drawCard, say, press, ensureCardVisibility } = window.LanMapCore;

  async function mountSchedulerCard(fresh) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v50-scheduler-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v50-scheduler-card";
      card.className = "settings-card";
      card.dataset.v26Cat = "automation";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }
    const title = `⏱️ ${esc(t("v50SchedTitle", "24/7 Autonomous Flow Scheduler & Approvals"))}`;
    const c = await loadOrSay(card, title, "/api/v50/scheduler/status", () => mountSchedulerCard());
    if (!c) return;
    const state = t("v50SchedState", "Checks: {ticks} · Flows started: {runs}", { ticks: c.state?.ticks || 0, runs: c.state?.autoRuns || 0 })
      + (c.state?.lastError ? ` · ⚠️ ${c.state.lastError}` : "");
    const num = "font-size:11.5px;display:flex;flex-direction:column;gap:3px";
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <button type="button" class="btn xs" id="v50-sc-eval">▶ ${esc(t("v50SchedEval", "Evaluate Now"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v50SchedDesc", "Continuously evaluates enabled Visual Flows (Cron, Offline, Spot-Price) with per-flow flap-damping circuit-breakers and Admin Approval Gates."))}</p>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:8px">
        <label style="${num}"><span>${esc(t("v50SchedInt", "Interval (sec)"))}</span><input id="v50-sc-int" type="number" min="30" max="3600" value="${esc(c.intervalSec || 60)}" /></label>
        <label style="${num}"><span>${esc(t("v50SchedMaxHr", "Max Runs / hr"))}</span><input id="v50-sc-max" type="number" min="1" max="60" value="${esc(c.maxRunsPerHour || 3)}" /></label>
        <label style="${num}"><span>${esc(t("v50SchedCool", "Cooldown (sec)"))}</span><input id="v50-sc-cool" type="number" min="60" max="86400" value="${esc(c.cooldownSec || 300)}" /></label>
      </div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        <label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="v50-sc-en" ${c.enabled ? "checked" : ""} /> ${esc(t("v48Enabled", "Enabled"))}</label>
        <button type="button" class="btn xs primary" id="v50-sc-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v50-sc-status">${esc(state)}</span>
      </div>
      <div id="v50-approvals-box" style="border-top:1px solid var(--border);padding-top:6px;font-size:11.5px"></div>
    `, fresh === true);

    const loadApprovals = async () => {
      const box = card.querySelector("#v50-approvals-box");
      if (!box) return;
      try {
        const r = await fetchJson("/api/v50/approvals");
        const pend = (r.approvals || []).filter((a) => a.status === "pending");
        if (!pend.length) {
          const handIco = window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("hand", 13, false) : "";
          box.innerHTML = `<span class="hint" style="display:inline-flex;align-items:center">${handIco}${esc(t("v50ApprNone", "No pending Flow Approval Gates."))}</span>`;
          return;
        }
        box.innerHTML = pend.map((a) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
            <span><b>${esc(a.flowName)}</b>: ${esc(a.prompt)} <span class="hint">${esc(a.createdAt || "")}</span></span>
            <div style="display:flex;gap:4px">
              <button type="button" class="btn xs primary v50-apr-btn" data-id="${esc(a.id)}" data-dec="approve">✓ ${esc(t("v50ApprYes", "Approve"))}</button>
              <button type="button" class="btn xs v50-apr-btn" data-id="${esc(a.id)}" data-dec="deny">✕ ${esc(t("v83PpDecline", "Decline"))}</button>
            </div>
          </div>
        `).join("");
        box.querySelectorAll(".v50-apr-btn").forEach((b) => press(b, async () => {
          box.querySelectorAll("button").forEach((x) => { x.disabled = true; });  // the rest of the flow can take a while
          try {
            const r2 = await fetchJson("/api/v50/approvals/decide", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id, decision: b.dataset.dec }) });
            const bad = (r2.resumed?.trace || []).filter((x) => x.branch === "fail").map((x) => `${x.label}: ${window.LanMapCore.serverText(x.detailKey, x.detail, x.detailParams)}`);
            if (r2.resumed?.running) toast(t("flStillRunning", "The flow is still running. Its result will be in the run history."), "ok");
            else if (r2.resumed?.ok === false || bad.length) toast(r2.resumed.error || bad.join(" · "), "warn");
          } finally { loadApprovals(); }
        }));
      } catch (e) { box.innerHTML = `<span class="hint">✕ ${esc(e.message)}</span>`; }
    };

    loadApprovals();

    press(card.querySelector("#v50-sc-save"), async () => {
      await fetchJson("/api/v50/scheduler/config", {
        method: "POST", headers: authHeaders(),
        body: JSON.stringify({
          enabled: card.querySelector("#v50-sc-en").checked,
          intervalSec: Number(card.querySelector("#v50-sc-int").value || 60),
          maxRunsPerHour: Number(card.querySelector("#v50-sc-max").value || 3),
          cooldownSec: Number(card.querySelector("#v50-sc-cool").value || 300),
        }),
      });
      await mountSchedulerCard(true);
      say("v50-sc-status", t("v48SavedOk", "Saved ✓"));
    });
    press(card.querySelector("#v50-sc-eval"), async () => {
      const r = await fetchJson("/api/v50/scheduler/evaluate", { method: "POST", headers: authHeaders(), body: JSON.stringify({ dryRun: true }) });
      const names = (r.triggered || []).map((x) => x.flowName).join(", ");
      card.querySelector("#v50-sc-status").textContent = (names ? t("v50SchedMatched", "Would start now: {names}", { names }) : t("v50SchedNone", "No flow would start now"))
        + ((r.errors || []).length ? ` · ⚠️ ${r.errors.join("; ")}` : "");
      loadApprovals();
    });
  }

  function boot() {
    mountSchedulerCard();
    document.getElementById("tab-settings")?.addEventListener("click", mountSchedulerCard);
    window.addEventListener("lanmap:signed-in", mountSchedulerCard);
    window.addEventListener("lanmap:langchange", mountSchedulerCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
