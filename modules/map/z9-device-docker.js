/* Z9 Control Center — The Docker containers of a device, in its side panel. */
(() => {
  "use strict";

  const { t, trMsg, esc, errorFrom } = window.LanMapCore;

  window.LanMapDevicePanel.add("tools", 40, {
    html(node) {
      const dockerEligible = ["server", "cluster", "pc", "router"].includes(node.category || "");
      return dockerEligible ? `
        <div class="kv-box" data-panel="docker">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
            <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.dockerContainersTitle", "🐳 Docker Containers"))}</span>
            <button type="button" class="btn xs" id="btn-fetch-docker">${esc(t("ui.discoverShortBtn", "🐳 Discover"))}</button>
          </div>
          <div class="diag-output hidden" id="docker-output"></div>
        </div>
      ` : "";
    },
    bind(q, node) {
      const btnDocker = q("btn-fetch-docker");
      if (btnDocker) btnDocker.addEventListener("click", async () => {
        const outEl = q("docker-output");
        const prev = btnDocker.textContent;
        btnDocker.disabled = true;
        btnDocker.textContent = t("ui.queryingBtn", "⏳ Querying…");
        if (outEl) {
          outEl.classList.remove("hidden");
          outEl.innerHTML = `<div class="hint">${esc(t("ui.queryingDockerHint", "Querying Docker socket / :2375…"))}</div>`;
        }
        try {
          const resp = await fetch("/api/docker-containers", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ip: window.LanMapDiagnostics.ip(q, node), nodeId: node.id })
          });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
          const list = Array.isArray(res.containers) ? res.containers : [];
          if (outEl) {
            if (!list.length) {
              outEl.innerHTML = `<div class="hint">${esc(t("ui.dockerConnectedEmpty", "Connected ({src}) — 0 containers found.").replace("{src}", res.source || "docker"))}</div>`;
            } else {
              const byStack = new Map();
              for (const c of list) {
                const sk = String(c.stack || "").trim() || "standalone";
                if (!byStack.has(sk)) byStack.set(sk, []);
                byStack.get(sk).push(c);
              }
              const stackNames = [...byStack.keys()].filter(s => s !== "standalone");
              const mapNode = window.LanMapViewLock.isReadOnly() ? {} : window.LanMapApp?.getNode?.(node.id) || node; // a viewer sees the list, the map stays as it is
              if (stackNames.length) mapNode.dockerStacks = stackNames;
              mapNode.dockerUrls = list.flatMap(c => (Array.isArray(c.urls) ? c.urls.map(u => ({ name: c.name, url: u })) : []));
              if (!window.LanMapViewLock.isReadOnly()) window.LanMapApp?.saveData?.(); // stacks / URLs were lost on reload
              const sumTxt = t("ui.dockerCountSummary", "{c} container(s) · {s} stack(s)").replace("{c}", String(list.length)).replace("{s}", String(byStack.size));
              let html = `<div style="font-weight:600;margin-bottom:4px">${esc(sumTxt)} <span class="hint">(${esc(res.source || "")})</span></div>`;
              for (const [stack, items] of byStack.entries()) {
                html += `<div style="font-size:10.5px;font-weight:700;color:var(--accent);margin-top:5px;border-bottom:1px solid var(--border);padding-bottom:2px">📦 ${esc(stack)} (${items.length})</div>`;
                html += items.map(c => {
                  const up = String(c.state || "").toLowerCase() === "running";
                  const diagIp = window.LanMapDiagnostics.ip(q, node);
                  const rawUrls = Array.isArray(c.urls) && c.urls.length
                    ? c.urls
                    : (Array.isArray(c.ports) && diagIp ? c.ports.map(p => `http://${window.LanMapCore.urlHost(diagIp)}:${p}`) : []);
                  const linksHtml = rawUrls
                    .filter(u => /^https?:\/\//i.test(String(u)))
                    .map(u => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);text-decoration:none;font-size:10.5px;word-break:break-all">${esc(u)}</a>`)
                    .join(" ");
                  const updBadge = c.upgradeAvailable === true
                    ? `<span style="color:var(--amber);font-size:10px;font-weight:700">${esc(t("ui.dockerUpdateBadge", "⬆ Update"))}</span>`
                    : (c.upgradeAvailable === false ? `<span style="color:var(--muted);font-size:10px">${esc(t("ui.dockerUpToDateBadge", "✓ Up to date"))}</span>` : "");
                  return `<div class="kv-row" style="font-size:11px;gap:8px;align-items:flex-start"><span style="display:flex;flex-direction:column;gap:2px;min-width:0"><b>${esc(c.name || "?")}</b>${linksHtml ? `<span>${linksHtml}</span>` : ""}</span><span style="display:flex;align-items:center;gap:6px;flex-shrink:0;white-space:nowrap">${updBadge}<span style="color:${up ? "var(--green)" : "var(--amber)"};font-weight:600">${esc(c.state || "?")}</span></span></div>`;
                }).join("");
              }
              outEl.innerHTML = html;
            }
          }
        } catch (err) {
          if (outEl) outEl.innerHTML = `<div style="color:var(--amber);font-size:11px">${esc(trMsg(err.message))}</div>`;
        } finally {
          if (btnDocker.isConnected) {
            btnDocker.disabled = false;
            btnDocker.textContent = prev;
          }
        }
      });
    },
  });
})();
