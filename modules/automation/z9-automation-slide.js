/* Z9 Control Center — The Automation Monitor of the wallboard: which flows wait for something, and what the last ones did. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, fetchJson, authHeaders } = window.Z9Core;

  const ID = "v55-wb-auto-slide";
  const EVERY_MS = 60000;

  const STATES = {
    ok: ["#22c55e", "●", () => t("commonCmdStCompleted", "completed")],
    paused: ["#f59e0b", "⏸", () => t("webhookPaused", "Paused")],
    warn: ["#ef4444", "✕", () => t("failedWord", "Failed")],
  };
  const stateOf = (h) => STATES[h.status] || STATES.warn;

  // The name of the block that starts a flow: its own, else that of its type.
  function starterName(node) {
    const { PALETTE, trStarter } = window.Z9FlowBlocks;
    if (node.label) return trStarter(node.label);
    const type = PALETTE.flatMap((g) => g.items).find((x) => x.type === node.type);
    return type ? t(type.labelKey, type.label) : node.type;
  }

  async function draw(root) {
    const grid = root.querySelector("#v55-wb-auto-grid");
    let flows, history;
    try {
      await window.Z9Features.load("blocks");  // the names of the blocks
      const [fl, hi] = await Promise.all(["/api/v41/flows", "/api/v41/flows/history"].map((url) => fetchJson(url, { headers: authHeaders() })));
      flows = fl.flows || [];
      history = hi.history || [];
    } catch (e) {
      grid.innerHTML = `<div class="hint">⚠️ ${esc(trMsg(e.message))}</div>`;
      return;
    }
    const starter = (f) => (f.nodes || []).find((n) => String(n.type || "").startsWith("trigger_"));
    const scheduled = flows.filter((f) => f.enabled !== false && starter(f));
    const recentRuns = history.slice(0, 14);
    const selfHeals = history.filter((h) => !h.dryRun).slice(0, 12);
    grid.innerHTML = `
      <div class="stats-chart-card" style="display:flex;flex-direction:column;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px"><span style="color:var(--accent);display:inline-flex">${ico("clock", 15, true)}</span>${esc(t("autoSlideUpcoming", "Scheduled & Armed Flows"))} <span class="badge">${scheduled.length}</span></h3>
        ${scheduled.length ? scheduled.map((f) => {
          const trig = starter(f);
          return `<div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface)"><b>${esc(f.name || f.id)}</b><div class="hint" style="font-size:11px">${esc(starterName(trig))} ${trig.cfg?.cron ? `· <code>${esc(trig.cfg.cron)}</code>` : ""}</div></div>`;
        }).join("") : `<div class="hint">${esc(t("autoSlideNoneSched", "No scheduled or armed automation flows yet."))}</div>`}
      </div>
      <div class="stats-chart-card" style="display:flex;flex-direction:column;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px"><span style="color:var(--accent);display:inline-flex">${ico("activity", 15, true)}</span>${esc(t("autoSlideRecentRuns", "Recent Flow Executions"))} <span class="badge">${recentRuns.length}</span></h3>
        ${recentRuns.length ? recentRuns.map((h) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);font-size:12px">
            <span style="color:${stateOf(h)[0]};font-weight:700">${stateOf(h)[1]}</span>
            <span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"><b>${esc(h.flowName || h.flowId || "—")}</b> ${h.dryRun ? `<span class="hint">(${esc(t("flowDry", "Dry-Run"))})</span>` : ""}</span>
            <span class="hint">${Number(h.durationMs) || 0} ms</span>
          </div>`).join("") : `<div class="hint">${esc(t("autoSlideNoneRuns", "No flow executions recorded yet."))}</div>`}
      </div>
      <div class="stats-chart-card" style="display:flex;flex-direction:column;gap:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px"><span style="color:var(--green);display:inline-flex">${ico("shield", 15, true)}</span>${esc(t("autoSlideSelfHeals", "Live Self-Heal Actions"))} <span class="badge">${selfHeals.length}</span></h3>
        ${selfHeals.length ? selfHeals.map((h) => `
          <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);font-size:12px">
            <div style="display:flex;justify-content:space-between"><b>${esc(h.flowName || h.flowId || "—")}</b><span class="badge ${h.status === "ok" ? "ok" : ""}">${esc(stateOf(h)[2]())}</span></div>
            <div class="hint" style="font-size:11px">${esc(window.Z9I18n.formatTs(h.ts))} · ${Number(h.durationMs) || 0} ms</div>
          </div>`).join("") : `<div class="hint">${esc(t("autoSlideNoneHeals", "No live self-healing actions triggered yet."))}</div>`}
      </div>
    `;
  }

  function open() {
    close();
    const root = document.createElement("div");
    root.id = "v55-wb-auto-slide";
    root.style.cssText = "position:fixed;inset:0;z-index:9900;background:var(--bg,#060b16);color:var(--text,#e2e8f0);display:flex;flex-direction:column;padding:18px 22px 76px;box-sizing:border-box;overflow:auto";
    root.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:14px;border-bottom:1px solid var(--border);padding-bottom:10px">
        <h2 style="margin:0;font-size:17px;display:inline-flex;align-items:center;gap:8px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${ico("zap", 18, true)}</span>${esc(t("wallboardAutoTitle", "Automation & Self-Heal Monitor"))}</h2>
        <button type="button" class="btn xs" id="v55-wb-auto-x">✕</button>
      </div>
      <div id="v55-wb-auto-grid" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px;flex:1">
        <div class="hint">${esc(t("commonLoading", "Loading…"))}</div>
      </div>
    `;
    document.body.appendChild(root);
    root.querySelector("#v55-wb-auto-x")?.addEventListener("click", () => close());
    const again = async () => {
      if (!root.isConnected) return;
      await draw(root);
      setTimeout(again, EVERY_MS);
    };
    again();
  }

  function close() {
    document.getElementById(ID)?.remove();
  }

  window.Z9AutomationSlide = { open, close };
})();
