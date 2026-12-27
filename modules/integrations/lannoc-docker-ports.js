/* Z9 Control Center — The card on Stats that shows which container uses which port. */
(() => {
  "use strict";

  const { t, esc, serverText, drawCard, cardError, loadingCard } = window.LanMapCore;

  // Drawn from what the Docker & Kubernetes card fetched, so the hosts are asked once for both.
  let lastContainers = null;
  window.addEventListener("lanmap:containers", (e) => { lastContainers = e.detail; renderDockerMapCard(); });

  window.addEventListener("lanmap:containers-failed", (e) => {
    const card = document.getElementById("v42-docker-card");
    if (card && !lastContainers) cardError(card, `🐳 ${esc(t("v42DockerTitle", "Docker Compose & Port-Map"))}`, e.detail, () => document.getElementById("v24-refresh-containers")?.click());
  });

  function renderDockerMapCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    const titleHtml = `🐳 ${esc(t("v42DockerTitle", "Docker Compose & Port-Map"))}`;
    const card = loadingCard(grid, "v42-docker-card", titleHtml);
    if (!lastContainers) return;
    const ports = lastContainers.portMap || [];
    const count = (lastContainers.docker?.containers || []).length + (lastContainers.truenas?.apps || []).length;
    const clashes = ports.filter((p) => p.names.length > 1);
    drawCard(card, `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${titleHtml}</h3>
        <span class="badge ${clashes.length ? "warn" : "ok"}">${esc(serverText("dockerCount", "{n} containers", { n: count }))}</span>
      </div>
      ${clashes.map((c) => `<div style="font-size:11.5px;color:var(--amber);margin-bottom:4px">⚠️ ${esc(serverText("dockerClash", "Port {port} on {host} is used by {names}", { port: `${c.port}/${c.proto}`, host: c.host, names: c.names.join(", ") }))}</div>`).join("")}
      <div style="max-height:230px;overflow:auto">${ports.map((p) => `<div style="display:flex;justify-content:space-between;gap:8px;font-size:11.5px;padding:3px 0;border-bottom:1px solid var(--border)">
        <span style="min-width:0;overflow:hidden;text-overflow:ellipsis"><b>${esc(p.names.join(", "))}</b> <span class="hint">(${esc(p.host)})</span></span>
        <code>${esc(p.port)}/${esc(p.proto)}</code>
      </div>`).join("")}</div>
      ${count ? "" : `<div class="hint">${esc(t("v42DockerEmpty", "No containers found. Enter the Docker address on the Docker & Kubernetes card."))}</div>`}
    `);
  }

  function boot() {
    renderDockerMapCard();
    document.getElementById("tab-stats")?.addEventListener("click", renderDockerMapCard);
    window.addEventListener("lanmap:langchange", renderDockerMapCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
