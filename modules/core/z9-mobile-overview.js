/* Z9 Control Center — Mobile page (/mobile): Overview tab (KPIs, Needs attention, Recent changes, Automation flows, Check now). */
(() => {
  "use strict";

  const M = window.Z9Mobile;
  const { t, ico, esc, $, setHtml, setTxt, ago, toast, go, S, nodeState, isInfra, firstIp, agentIssues, openTickets } = M;

  function renderOverview() {
    const up = S.nodes.filter((n) => nodeState(n) === "up").length;
    const down = S.nodes.filter((n) => nodeState(n) === "down");
    setTxt("k-online", up);
    setTxt("k-offline", down.length);
    setTxt("k-unknown", S.nodes.length - up - down.length);
    setTxt("k-agents", S.agents.length ? `${S.agents.filter((a) => a.online).length}/${S.agents.length}` : "–");

    // Ordered by urgency: things an engineer on site should act on first.
    const items = [];
    S.storms.filter((e) => e.isolation_status === "awaiting_approval").forEach((e) => items.push({
      lvl: 0, icon: "shield", title: `${t("mobOverStorm", "Packet storm")} · ${e.device_id} ${e.interface || ""}`,
      sub: `${e.bcast_pps} ${t("mobOverPps", "broadcast packets/s")}`, action: `<button type="button" class="btn sm accent" data-isolate="${esc(e.id)}">${esc(t("portExpoApprove", "Approve isolation"))}</button>`,
    }));
    down.filter(isInfra).forEach((n) => items.push({ lvl: 1, icon: "radio", title: n.label || n.id, sub: `${t("mobOverInfraDown", "Infrastructure offline")} · ${firstIp(n)}`, dev: n.id }));
    openTickets().filter((x) => x.sla_breached || x.priority === "critical").forEach((x) => items.push({
      lvl: 2, icon: "tag", title: `${x.id} · ${x.title}`, sub: x.sla_breached ? t("mobOverSlaBreached", "SLA breached") : t("mobPrCrit", "Critical"), pane: "pane-tickets",
    }));
    S.agents.filter((a) => a.online && agentIssues(a).length).forEach((a) => items.push({
      lvl: 3, icon: "monitor", title: a.hostname || a.agent_id, sub: agentIssues(a).map((x) => x[1]).join(" · "), agent: a.agent_id,
    }));
    items.sort((a, b) => a.lvl - b.lvl);
    setTxt("m-attn-cnt", items.length);
    const nc = $("nc-ov");
    if (nc) { nc.textContent = items.length; nc.style.display = items.length ? "inline" : "none"; }
    setHtml("m-attn", items.length ? items.slice(0, 15).map((it, i) => `
      <div class="row tap" data-attn="${i}">
        <div class="main"><b>${ico(it.icon, 13)} ${esc(it.title)}</b><div class="muted">${esc(it.sub)}</div></div>${it.action || ""}
      </div>`).join("") : `<div class="muted" style="color:var(--ok)">✓ ${esc(t("mobOverAllGood", "Nothing needs attention right now."))}</div>`);
    document.querySelectorAll("[data-attn]").forEach((row) => row.addEventListener("click", (ev) => {
      if (ev.target.closest("button")) return;
      const it = items[Number(row.dataset.attn)];
      if (it.dev) M.showDevice?.(it.dev);
      else if (it.agent) { go("pane-fleet"); $("m-rmm-search").value = it.agent; M.renderFleet?.(); }
      else if (it.pane) go(it.pane);
    }));
    document.querySelectorAll("[data-isolate]").forEach((b) => b.addEventListener("click", async () => {
      b.disabled = true;
      try { await M.post("/api/v60/packet-storm/approve", { storm_id: b.dataset.isolate }); toast("✓ " + t("portExpoApproved", "Isolation approved. Shut the port on the switch.")); M.load(); }
      catch (e) { toast("⚠ " + e.message); b.disabled = false; }
    }));

    const ev = S.events.filter((e) => ["online", "offline", "wan", "new", "new_device"].includes(e.kind)).slice(0, 8);
    setHtml("m-recent", ev.length ? ev.map((e) => `
      <div class="row${e.nodeId && e.nodeId !== "wan" ? " tap" : ""}" ${e.nodeId && e.nodeId !== "wan" ? `data-dev="${esc(e.nodeId)}"` : ""}>
        <div class="main"><b><span class="dot ${e.kind === "offline" ? "down" : (e.kind === "online" ? "up" : "")}"></span>${esc(e.label)}</b><div class="muted">${esc(e.detail)}</div></div>
        <span class="muted">${esc(ago(e.ts))}</span>
      </div>`).join("") : `<div class="muted">${esc(t("mobOverNoChanges", "No changes recorded yet."))}</div>`);
    document.querySelectorAll("#m-recent [data-dev]").forEach((r) => r.addEventListener("click", () => M.showDevice?.(r.dataset.dev)));

    setHtml("m-flows", S.flows.length ? S.flows.map((f) => `<button type="button" class="btn" data-flow="${esc(f.id)}" data-name="${esc(f.name)}"${f.enabled ? "" : " disabled"}>▶ ${esc(f.name)}</button>`).join("")
      : `<div class="muted">${esc(t("mobOverNoFlows", "No flows configured yet."))}</div>`);
    document.querySelectorAll("[data-flow]").forEach((b) => b.addEventListener("click", async () => {
      if (!confirm(t("mobOverRunFlowQ", "Run this flow now?") + "\n\n" + b.dataset.name)) return;
      b.disabled = true;
      try {
        const r = await M.post("/api/v41/flows/run", { id: b.dataset.flow, dryRun: false });
        toast("✓ " + t("mobOverFlowDone", "Flow ran") + ` (${(r.trace || []).length} ${t("mobOverSteps", "steps")})`);
      } catch (e) { toast("⚠ " + e.message); }
      finally { b.disabled = false; }
    }));
  }

  $("m-check-now")?.addEventListener("click", async () => {
    const b = $("m-check-now");
    b.disabled = true;
    toast(t("mobOverChecking", "Checking which devices are reachable…"));
    try { await M.post("/api/quick-scan", {}); await M.load(); toast("✓ " + t("mobOverChecked", "Check finished")); }
    catch (e) { toast("⚠ " + e.message); }
    finally { b.disabled = false; }
  });

  document.querySelectorAll("[data-goto]").forEach((k) => k.addEventListener("click", () => {
    const g = k.dataset.goto;
    if (g === "fleet") { go("pane-fleet"); return; }
    go("pane-devices");
    S.devFilter = "problems";
    $("m-dev-search").value = "";
    M.renderDevices?.();
    if (g === "online") { S.devFilter = "all"; M.renderDevices?.(); }
  }));

  M.renderOverview = renderOverview;
})();
