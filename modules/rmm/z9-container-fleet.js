/* Z9 Control Center — Containers of all endpoints, a tab of the operations hub: Docker and Podman with logs, start, stop and update. */
(() => {
  "use strict";

  const { t, esc, rmmHeaders, fetchJson, drawCard } = window.Z9Core;
  const { ops, lookup, faultLine } = window.Z9RmmHubs;

  const fmtDockerState = (raw) => {
    const k = String(raw || "").trim().toLowerCase();
    if (k === "running") return t("contFleetDockRunning", "Running");
    if (k === "exited" || k === "stopped") return t("contFleetDockExited", "Exited");
    if (k === "restarting") return t("contFleetDockRestarting", "Restarting");
    if (k === "paused") return t("contFleetDockPaused", "Paused");
    if (k === "created") return t("contFleetDockCreated", "Created");
    if (k === "dead") return t("contFleetDockDead", "Dead");
    return String(raw || "");
  };

  async function render(box, again, fresh) {
    const { run, statusLine, can } = window.Z9EpTools;
    const mayRun = can("rmm_scripting");
    const [data, agents] = await Promise.all([
      fetchJson("/api/v56/rmm-agent/fleet/containers", { headers: rmmHeaders() }),
      mayRun ? lookup("/api/v56/rmm-agent/list", "agents") : { rows: [], fault: "" },
    ]);
    const rows = data.containers || [];
    const hosts = agents.rows.filter((a) => !a.revoked && a.capabilities?.remote_exec);
    const before = box.querySelector(".v2514-line");  // how the last command went stays on the screen
    const told = { text: before?.textContent || "", color: before?.style.color || "" };
    drawCard(box, `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:10px">
        <div>
          <strong>${esc(t("contFleetTitle", "Unified Docker / Podman Fleet View"))}</strong>
          <span class="v24-pill ok" style="margin-inline-start:6px;font-size:10.5px">${Number(data.running || 0)}/${Number(data.total || 0)} ${esc(t("commonRunning", "Running"))}</span>
          ${data.restart_loops ? `<span class="v24-pill err" style="margin-inline-start:4px;font-size:10.5px">${data.restart_loops} ${esc(t("contFleetLoops", "Restart loop"))}</span>` : ""}
        </div>
        <input id="v2514-q" type="search" aria-label="${esc(t("contFleetSearchPh", "Filter host, container, image…"))}" placeholder="${esc(t("contFleetSearchPh", "Filter host, container, image…"))}" style="min-width:220px" />
      </div>
      ${faultLine(agents)}
      ${hosts.length ? `<div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;font-size:12px;margin-bottom:6px">
        <select id="v2514-host" aria-label="${esc(t("contFleetColHost", "Host"))}">${hosts.map((a) => `<option value="${esc(a.agent_id)}">${esc(a.hostname || a.agent_id)}</option>`).join("")}</select>
        <button type="button" class="btn xs" id="v2514-scan">${esc(t("contFleetCtScan", "Look for containers"))}</button></div>` : ""}
      ${statusLine("v2514-line")}
      <div style="overflow:auto">
        <table class="v56-tbl" style="width:100%;font-size:12px">
          <thead><tr><th>${esc(t("contFleetColHost", "Host"))}</th><th>${esc(t("contFleetColName", "Container"))}</th><th>${esc(t("contFleetColImage", "Image"))}</th><th>${esc(t("commonColStatus", "Status"))}</th><th>${esc(t("contFleetCpuRam", "CPU / RAM"))}</th><th>${esc(t("ringColActions", "Actions"))}</th></tr></thead>
          <tbody id="v2514-tbody">
            ${rows.length ? rows.map((c) => `<tr data-s="${esc((c.hostname + " " + c.name + " " + c.image).toLowerCase())}">
              <td><strong>${esc(c.hostname)}</strong> <span class="badge" style="font-size:10px">${esc(c.runtime)}</span></td>
              <td><code>${esc(c.name || c.id)}</code></td>
              <td style="font-family:monospace;font-size:11px">${esc(c.image)}</td>
              <td><span class="v24-pill ${c.restart_loop ? "err" : (c.state === "running" ? "ok" : "warn")}" style="font-size:10.5px">${esc(fmtDockerState(c.state || c.status))}</span>${c.status && String(c.status).toLowerCase() !== String(c.state || "").toLowerCase() ? `<span class="hint" style="margin-inline-start:5px;font-size:11px">${esc(c.status)}</span>` : ""}</td>
              <td style="font-family:monospace;font-size:11px">${esc(c.cpu || "—")} / ${esc(c.mem || "—")}</td>
              <td style="white-space:nowrap">
                ${[["logs", t("contFleetLogs", "Logs")], c.state === "running" ? ["stop", t("epSvcStop", "Stop")] : ["start", t("epSvcStart", "Start")],
                  ["restart", t("contFleetRestart", "Restart")], ["pull_update", t("contFleetPullUpdate", "Pull & Update")]]
                  .map(([a, l]) => `<button type="button" class="btn xs ${a === "pull_update" ? "primary " : ""}v2514-op" data-act="${a}" data-aid="${esc(c.agent_id)}" data-cid="${esc(c.id)}" data-name="${esc(c.name || c.id)}" ${hosts.some((h) => h.agent_id === c.agent_id) ? "" : "disabled"}>${esc(l)}</button>`).join("\n                ")}
              </td>
            </tr>`).join("") : `<tr><td colspan="6" class="hint">${esc(t("contFleetEmpty", "No containers reported yet. Scan a Docker/Podman host from its endpoint page or telemetry."))}</td></tr>`}
          </tbody>
        </table>
      </div>`, fresh);
    const line = box.querySelector(".v2514-line"), search = box.querySelector("#v2514-q");
    const say = (text, color = "") => { line.textContent = text; line.style.color = color; };
    say(told.text, told.color);
    const filter = () => {
      const q = search.value.trim().toLowerCase();
      box.querySelectorAll("#v2514-tbody tr[data-s]").forEach((tr) => { tr.style.display = tr.dataset.s.includes(q) ? "" : "none"; });
    };
    search.addEventListener("input", filter);
    filter();
    box.querySelectorAll(".v2514-op").forEach((b) => b.addEventListener("click", async () => {
      const act = b.dataset.act;
      const res = await run(b.dataset.aid, "ops/containers", { action: act, container_id: b.dataset.cid }, {
        line, buttons: [...box.querySelectorAll(".v2514-op")].filter((x) => !x.disabled),
        done: act === "logs" ? " " : `${b.textContent}: ${b.dataset.name} · ${t("commonDone", "Done.")}`,
      });
      if (act === "logs") {
        if (res) window.Z9UI.openModal({ title: `${t("contFleetLogs", "Logs")} — ${b.dataset.name}`, icon: "terminal", maxWidth: "900px",
          content: `<pre style="margin:0;max-height:60vh;overflow:auto;font-size:11.5px;white-space:pre-wrap;overflow-wrap:anywhere">${esc(res.output || t("contFleetCtNoLog", "The container has written nothing."))}</pre>` });
        return;
      }
      if (res && act === "pull_update" && /^OK:latest/m.test(res.output)) say(t("contFleetCtLatest", "The container already runs the newest image."));
      if (line.isConnected) await again();
    }));
    box.querySelector("#v2514-scan")?.addEventListener("click", async (ev) => {
      const res = await run(box.querySelector("#v2514-host").value, "ops/containers", { action: "list" }, { line, buttons: [ev.currentTarget] });
      if (!res || !line.isConnected) return;
      if (/^OK:0\b|^OK:\s*$/m.test(res.output)) say(t("contFleetCtNoRuntime", "Neither Docker nor Podman was found on this endpoint."));
      await again();
    });
  }

  ops.addTab("containers", () => t("contFleetTabContainers", "Docker / Podman Fleet"), render, "ops_radars");
})();
