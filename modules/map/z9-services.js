/* Z9 Control Center — Services page: the services of every device, with links, found by the scan and in containers. */
(() => {
  "use strict";

  const { t, esc, authHeaders, ensureCardStyles, errorFrom, toast } = window.LanMapCore;

  const WEB_PORTS = new Set([80, 443, 3000, 3001, 5000, 5001, 7878, 8000, 8006, 8080, 8081, 8096, 8123, 8443, 8888, 8989, 9000, 9090, 9443, 30030, 32400]);
  const HTTPS_PORTS = new Set([443, 5001, 8006, 8443, 9443]);
  const PORT_NAMES = {
    22: "SSH", 53: "DNS", 80: "HTTP", 443: "HTTPS", 445: "SMB", 548: "AFP", 1883: "MQTT",
    3000: "Grafana / Web", 3001: "Uptime Kuma", 3306: "MySQL", 3389: "RDP", 5000: "Web / NAS",
    5001: "NAS HTTPS", 5432: "PostgreSQL", 6379: "Redis", 7878: "Radarr", 8000: "HTTP Alt",
    8006: "Proxmox VE", 8080: "HTTP Proxy / Web", 8096: "Jellyfin", 8123: "Home Assistant",
    8443: "HTTPS Admin", 8989: "Sonarr", 9000: "Portainer / Web", 9090: "Prometheus / Cockpit",
    9100: "JetDirect / Node Exporter", 9443: "Portainer HTTPS", 32400: "Plex Media Server",
  };

  let servicesFilter = "";
  let servicesDeepScan = false;
  let servicesRefreshing = false;
  let cachedContainers = null;
  let servicesProbeState = { active: false, status: "", text: "", pct: 0, elapsed: "" };
  let servicesProbeHideTimer = null;

  async function runServicesQuickRefresh() {
    if (servicesRefreshing || servicesProbeState.active) return;
    servicesRefreshing = true;
    renderServicesTab(false);
    try {
      const [scanResp, contResp] = await Promise.all([
        fetch("/api/quick-scan", { method: "POST", headers: authHeaders() }).catch(() => null),
        fetch("/api/v24/containers").catch(() => null),
      ]);
      if (scanResp && scanResp.ok) {
        const res = await scanResp.json().catch(() => null);
        const topo = res?.topology || (Array.isArray(res?.nodes) ? res : null);
        if (topo && Array.isArray(topo.nodes)) {
          const app = window.LanMapApp;
          app?.mergeServerSnapshot?.(topo, { version: topo.meta?.version });
          const dataNodes = app?.getData?.()?.nodes || [];
          const freshById = new Map(topo.nodes.map((n) => [n.id, n]));
          for (const n of dataNodes) {
            const f = freshById.get(n.id);
            if (f) {
              if (typeof f.online === "boolean") n.online = f.online;
              if (Array.isArray(f.ports)) n.ports = f.ports;
              if (Array.isArray(f.services)) n.services = f.services;
            }
          }
          app?.saveData?.(false);
          app?.render?.();
        }
      } else {
        toast(`⚠ ${scanResp ? errorFrom(await scanResp.json().catch(() => null), scanResp.status).message : t("probeFailed", "Service probe failed")}`, "err");
      }
      if (contResp && contResp.ok) {
        const cont = await contResp.json().catch(() => null);
        if (cont) cachedContainers = cont;
      }
    } finally {
      servicesRefreshing = false;
      renderServicesTab(false);
    }
  }

  function renderProbeBannerHtml() {
    if (!servicesProbeState.active && !servicesProbeState.status) return "";
    const cls = servicesProbeState.active ? "running" : (servicesProbeState.status || "");
    const pct = Math.max(5, Math.min(100, Number(servicesProbeState.pct) || 0));
    return `
      <div class="v24-prog-wrap ${cls}" id="v24-svc-progress">
        <div class="v24-prog-meta">
          <span id="v24-svc-prog-text">${esc(servicesProbeState.text)}</span>
          <span id="v24-svc-prog-time" style="color:var(--muted,#94a3b8);font-family:ui-monospace,monospace">${esc(servicesProbeState.elapsed)}</span>
        </div>
        <div class="v24-prog-track"><div class="v24-prog-fill" id="v24-svc-prog-fill" style="width:${pct}%"></div></div>
      </div>
    `;
  }

  async function runServicesPageProbe() {
    if (servicesProbeState.active) return;
    if (servicesProbeHideTimer) { clearTimeout(servicesProbeHideTimer); servicesProbeHideTimer = null; }
    const startTs = performance.now();
    const isDeep = !!servicesDeepScan;
    servicesProbeState = {
      active: true,
      status: "running",
      text: isDeep
        ? `⏳ ${t("v24DeepScanningMsg", "Deep scanning 65+ known ports across online devices (this may take a while)…")}`
        : `⏳ ${t("probingServices", "Probing homelab services (HTTP/TCP)...")}`,
      pct: 10,
      elapsed: "0.0s",
    };
    renderServicesTab(false);

    const tick = setInterval(() => {
      const sec = (performance.now() - startTs) / 1000;
      // Smoothly ease toward 92% while waiting for backend probe to finish
      const tau = isDeep ? 12.0 : 3.5;
      const pct = Math.min(92, Math.round(10 + 82 * (1 - Math.exp(-sec / tau))));
      servicesProbeState.pct = pct;
      servicesProbeState.elapsed = `${sec.toFixed(1)}s`;
      const fill = document.getElementById("v24-svc-prog-fill");
      const tm = document.getElementById("v24-svc-prog-time");
      if (fill) fill.style.width = `${pct}%`;
      if (tm) tm.textContent = servicesProbeState.elapsed;
    }, 150);

    try {
      const [probeResp, contResp] = await Promise.all([
        fetch("/api/service-check", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ deep: isDeep }),
        }),
        fetch("/api/v24/containers").catch(() => null),
      ]);
      if (contResp && contResp.ok) {
        try { cachedContainers = await contResp.json(); } catch (_) {}
      }
      const res = await probeResp.json().catch(() => ({}));
      if (!probeResp.ok || !res.ok || !res.topology) throw errorFrom(res, probeResp.status);

      const app = window.LanMapApp;
      app?.mergeServerSnapshot?.(res.topology, { version: res.topology.meta?.version });
      const dataNodes = app?.getData?.()?.nodes || [];
      const freshById = new Map((res.topology.nodes || []).map((n) => [n.id, n]));
      for (const n of dataNodes) {
        const f = freshById.get(n.id);
        if (f && Array.isArray(f.services)) n.services = f.services;
        if (f && Array.isArray(f.ports)) n.ports = f.ports;
      }
      app?.saveData?.(false);
      app?.render?.();

      const secs = ((Number(res.durationMs) || (performance.now() - startTs)) / 1000).toFixed(1);
      servicesProbeState = {
        active: false,
        status: "ok",
        text: `✓ ${t("probedWord", "🩺 Probed")} ${res.checked || 0} ${t("servicesWord", "service(s) in")} ${secs}s: ${res.up || 0} ${t("svcUpWord", "up")}, ${res.down || 0} ${t("svcDownWord", "down")}`,
        pct: 100,
        elapsed: `${secs}s`,
      };
    } catch (err) {
      const secs = ((performance.now() - startTs) / 1000).toFixed(1);
      servicesProbeState = {
        active: false,
        status: "err",
        text: `⚠ ${t("probeFailed", "Service probe failed")}: ${err.message}`,
        pct: 100,
        elapsed: `${secs}s`,
      };
    } finally {
      clearInterval(tick);
      renderServicesTab(false);
      servicesProbeHideTimer = setTimeout(() => {
        if (!servicesProbeState.active) {
          servicesProbeState = { active: false, status: "", text: "", pct: 0, elapsed: "" };
          document.getElementById("v24-svc-progress")?.remove();
        }
      }, 9000);
    }
  }

  // the containers card asked again, for example after its addresses were changed
  window.addEventListener("lanmap:containers", (e) => { cachedContainers = e.detail; });

  async function renderServicesTab(forceFetch = false) {
    const view = document.getElementById("services-view");
    if (!view) return;
    ensureCardStyles();
    if (forceFetch || !cachedContainers) {
      try {
        const r = await fetch("/api/v24/containers");
        if (r.ok) cachedContainers = await r.json();
      } catch (_) {}
    }
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    const perDevice = [];
    const byIp = new Map();

    for (const n of nodes) {
      const ip = (n.ips || [])[0] || n.ip || "";
      const items = [];
      const seenKey = new Set();
      const pushSvc = (name, port, url, state, kind) => {
        const key = `${name}|${port || ""}|${url || ""}`;
        if (seenKey.has(key)) return;
        seenKey.add(key);
        items.push({ name, port, url, state, kind });
      };

      if (Array.isArray(n.dockerUrls)) {
        for (const du of n.dockerUrls) {
          if (du?.url) pushSvc(du.name || du.url, "", du.url, "", "docker"); // a configured link: its state is not checked
        }
      }
      if (Array.isArray(n.services)) {
        for (const s of n.services) {
          const p = Number(s.port) || 0;
          let url = s.url || "";
          if (!url && ip && p && WEB_PORTS.has(p)) {
            url = `${HTTPS_PORTS.has(p) ? "https" : "http"}://${ip}:${p}`;
          }
          // an offline device's last probe result is stale: none of its services are up now
          const st = n.online !== false && (s.ok === true || s.up === true || String(s.status || "").toLowerCase() === "up") ? "up" : "down";
          pushSvc(s.name || PORT_NAMES[p] || (p ? `Port ${p}` : "Service"), p || "", url, st, "service");
        }
      }
      if (Array.isArray(n.ports)) {
        for (const rawP of n.ports) {
          const p = Number(rawP);
          if (!p || (n.services || []).some((s) => Number(s.port) === p)) continue; // that one is in the list with its state
          const url = (ip && WEB_PORTS.has(p)) ? `${HTTPS_PORTS.has(p) ? "https" : "http"}://${ip}:${p}` : "";
          pushSvc(PORT_NAMES[p] || `TCP :${p}`, p, url, n.online === false ? "down" : "seen", "port"); // open at the last scan, not probed now
        }
      }

      const entry = {
        id: n.id,
        label: n.label || ip || n.id,
        ip,
        room: n.room || "",
        online: n.online !== false,
        items,
      };
      if (ip) byIp.set(ip, entry);
      if (items.length) perDevice.push(entry);
    }

    // Merge TrueNAS SCALE apps, Docker containers & K8s pods into matching host device (or dedicated host card)
    const ensureHostEntry = (hostKey, label) => {
      let e = byIp.get(hostKey) || perDevice.find((x) => x.id === hostKey || x.label.toLowerCase() === label.toLowerCase());
      if (!e) {
        e = { id: hostKey, label, ip: hostKey.includes(".") ? hostKey : "", room: "", online: true, items: [] };
        if (e.ip) byIp.set(e.ip, e);
      }
      if (!perDevice.includes(e)) perDevice.push(e);
      return e;
    };

    if (cachedContainers?.truenas?.ok && Array.isArray(cachedContainers.truenas.apps)) {
      const tnHost = cachedContainers.truenas.host || "TrueNAS SCALE";
      const e = ensureHostEntry(tnHost, `TrueNAS SCALE (${tnHost})`);
      for (const a of cachedContainers.truenas.apps) {
        const url = (a.portals && a.portals[0]) || "";
        e.items.push({ name: a.name, port: (a.ports || []).join(", "), url, state: a.running ? "up" : "down", kind: "truenas" });
      }
    }
    if (cachedContainers?.docker?.ok && Array.isArray(cachedContainers.docker.containers)) {
      for (const c of cachedContainers.docker.containers) {
        // One card per Docker endpoint; links point at that host (they all pointed at the Z9 Control Center server).
        const rawHost = String(c.host || "local");
        const hostName = rawHost.startsWith("[") ? rawHost.slice(0, rawHost.indexOf("]") + 1) : rawHost.split(":")[0];
        const isLocal = !hostName || hostName === "local" || hostName.startsWith("/") || hostName.startsWith("var");
        const e = isLocal ? ensureHostEntry("local-docker", "Docker Host") : ensureHostEntry(hostName.replace(/^\[|\]$/g, ""), `Docker (${hostName})`);
        const pubMatch = (c.ports || []).map((p) => /^(\d+)->/.exec(p)).find(Boolean);
        const pubPort = pubMatch ? Number(pubMatch[1]) : 0;
        const hostIp = isLocal ? (location.hostname || "127.0.0.1") : hostName;
        const url = pubPort ? `${HTTPS_PORTS.has(pubPort) ? "https" : "http"}://${hostIp}:${pubPort}` : "";
        e.items.push({ name: c.name, port: (c.ports || []).join(", "), url, state: c.running ? "up" : "down", kind: "docker" });
      }
    }
    if (cachedContainers?.kubernetes?.ok && Array.isArray(cachedContainers.kubernetes.pods)) {
      const byNode = new Map();
      for (const p of cachedContainers.kubernetes.pods) {
        const nk = p.hostIP || p.nodeName || "kubernetes";
        if (!byNode.has(nk)) byNode.set(nk, []);
        byNode.get(nk).push(p);
      }
      for (const [nk, pods] of byNode.entries()) {
        const e = ensureHostEntry(nk, `Kubernetes (${nk})`);
        for (const p of pods) {
          e.items.push({ name: `${p.namespace}/${p.name}`, port: p.podIP || "", url: "", state: p.running ? "up" : "down", kind: "k8s" });
        }
      }
    }

    const q = servicesFilter.trim().toLowerCase();
    const filtered = perDevice
      .map((d) => ({
        ...d,
        items: q ? d.items.filter((it) => `${d.label} ${d.ip} ${it.name} ${it.port} ${it.url} ${it.kind}`.toLowerCase().includes(q)) : d.items,
      }))
      .filter((d) => d.items.length > 0);

    const SVC_PAGE_SIZE = 10;
    if (!window._v27SvcCardPage) window._v27SvcCardPage = new Map();
    if (!window._v27SvcCardShowAll) window._v27SvcCardShowAll = new Set();
    const svcCardPage = window._v27SvcCardPage;
    const svcCardShowAll = window._v27SvcCardShowAll;

    const totalServices = filtered.reduce((acc, d) => acc + d.items.length, 0);
    const cardsHtml = filtered.length
      ? filtered.map((d) => {
          const total = d.items.length;
          const needsPager = total > SVC_PAGE_SIZE;
          const isAll = svcCardShowAll.has(d.id);
          const totalPages = Math.max(1, Math.ceil(total / SVC_PAGE_SIZE));
          const page = Math.max(1, Math.min(totalPages, svcCardPage.get(d.id) || 1));
          const startIdx = isAll ? 0 : (page - 1) * SVC_PAGE_SIZE;
          const visibleItems = isAll ? d.items : d.items.slice(startIdx, startIdx + SVC_PAGE_SIZE);
          const rangeEnd = Math.min(total, startIdx + visibleItems.length);
          const pagerHtml = needsPager ? `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:8px;padding-top:8px;border-top:1px solid rgba(148,163,184,0.16)">
              ${isAll ? `
                <span class="hint" style="font-size:11px">1–${total} / ${total}</span>
                <button type="button" class="btn xs" data-svc-toggle-all="${esc(d.id)}">${esc(t("v27SvcPaginate", "10 / page"))}</button>
              ` : `
                <div style="display:flex;align-items:center;gap:6px">
                  <button type="button" class="btn xs" data-svc-prev="${esc(d.id)}" ${page <= 1 ? "disabled" : ""}>◀</button>
                  <span class="hint" style="font-size:11px">${esc(t("v27SvcPage", "Page"))} ${page}/${totalPages} (${startIdx + 1}–${rangeEnd} / ${total})</span>
                  <button type="button" class="btn xs" data-svc-next="${esc(d.id)}" ${page >= totalPages ? "disabled" : ""}>▶</button>
                </div>
                <button type="button" class="btn xs" data-svc-toggle-all="${esc(d.id)}">${esc(t("v27SvcShowAll", "Show All"))} (${total})</button>
              `}
            </div>
          ` : "";
          return `
          <div class="v24-card" style="margin-top:0">
            <div class="v24-head" style="margin-bottom:8px">
              <h3>
                <span style="width:8px;height:8px;border-radius:50%;display:inline-block;background:${d.online ? "#34d399" : "#f87171"}"></span>
                ${esc(d.label)}
                ${d.ip ? `<small style="color:var(--muted,#94a3b8);font-weight:500">${esc(d.ip)}</small>` : ""}
              </h3>
              <span class="v24-pill ok">${total}</span>
            </div>
            <table class="v24-table">
              <tbody>
                ${visibleItems.map((it) => {
                  const kindLbl = it.kind === "port" ? t("v24LblPort", "Port").toLowerCase() : it.kind;
                  const stateLbl = it.state === "up" ? t("svcUpWord", "up") : it.state === "seen" ? t("v73SvcSeen", "open at last scan") : it.state ? t("svcDownWord", "down") : "—";
                  return `
                  <tr>
                    <td><b>${esc(it.name)}</b> <span class="v24-pill" style="font-size:10px;opacity:0.8">${esc(kindLbl)}</span></td>
                    <td style="color:var(--muted,#94a3b8);font-family:ui-monospace,monospace">${esc(it.port ? String(it.port) : "—")}</td>
                    <td><span class="v24-pill ${it.state === "up" ? "ok" : it.state === "seen" || !it.state ? "" : "warn"}">${esc(stateLbl)}</span></td>
                    <td style="text-align:right">${it.url ? `<a class="btn xs primary" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">↗ ${esc(t("v24OpenLinkBtn", "Open"))}</a>` : ""}</td>
                  </tr>
                `;
                }).join("")}
              </tbody>
            </table>
            ${pagerHtml}
          </div>
        `;
        }).join("")
      : `<div class="v24-card"><div class="hint">${esc(t("v24ServicesEmpty", "No services discovered yet. Run 🩺 Probe Services, Port Scan, or configure Docker / Kubernetes / TrueNAS SCALE in Settings."))}</div></div>`;

    view.innerHTML = `
      <div class="v24-head" style="margin-bottom:${servicesDeepScan ? "8px" : "14px"}">
        <h2 style="margin:0;font-size:17px">🧩 ${esc(t("v24ServicesPageTitle", "Services by Device"))} <span class="badge">${totalServices}</span></h2>
        <div class="v24-row" style="margin:0">
          <input id="v24-svc-search" type="text" value="${esc(servicesFilter)}" placeholder="${esc(t("v24ServicesSearchPh", "Filter devices, ports, or services…"))}" style="width:220px" />
          <label title="${esc(t("v24DeepScanWarn", "Scans 65+ known ports on every online device — takes a long time"))}" style="display:inline-flex;align-items:center;gap:5px;font-size:12px;cursor:pointer;padding:4px 8px;border-radius:8px;border:1px solid ${servicesDeepScan ? "rgba(251,191,36,0.55)" : "var(--border,#334155)"};background:${servicesDeepScan ? "rgba(251,191,36,0.10)" : "transparent"};color:${servicesDeepScan ? "var(--amber)" : "inherit"}">
            <input id="v24-svc-deep" type="checkbox" ${servicesDeepScan ? "checked" : ""} ${servicesProbeState.active ? "disabled" : ""} />
            <span>${esc(t("v24DeepScanLabel", "Deep Scan"))}</span>
          </label>
          <button type="button" class="btn primary" id="v24-svc-probe" ${servicesProbeState.active || servicesRefreshing ? "disabled" : ""}>${servicesProbeState.active ? esc(t("probingBtn", "⏳ Probing...")) : `🩺 ${esc(t("v24ProbeServicesBtn", "Probe Services"))}`}</button>
          <button type="button" class="btn" id="v24-svc-refresh" ${servicesProbeState.active || servicesRefreshing ? "disabled" : ""}>${servicesRefreshing ? `<span class="v24-spin">⟳</span> ${esc(t("v24Loading", "Loading…"))}` : `🔄 ${esc(t("v24RefreshBtn", "Refresh"))}`}</button>
        </div>
      </div>
      ${servicesDeepScan ? `<div style="margin-bottom:12px;padding:7px 12px;border-radius:8px;border:1px solid rgba(251,191,36,0.45);background:rgba(251,191,36,0.08);color:var(--amber);font-size:12px">⚠ ${esc(t("v24DeepScanWarn", "Scans 65+ known ports on every online device — takes a long time"))}</div>` : ""}
      ${renderProbeBannerHtml()}
      <div class="v24-grid" style="grid-template-columns:repeat(auto-fit,minmax(360px,1fr))">${cardsHtml}</div>
    `;

    view.querySelector("#v24-svc-search")?.addEventListener("input", (e) => {
      servicesFilter = e.target.value;
      const at = e.target.selectionStart ?? servicesFilter.length;
      renderServicesTab(false);
      const inp = document.getElementById("v24-svc-search");
      if (inp) { inp.focus(); inp.setSelectionRange(at, at); }
    });
    view.querySelector("#v24-svc-deep")?.addEventListener("change", (e) => {
      servicesDeepScan = !!e.target.checked;
      renderServicesTab(false);
    });
    view.querySelector("#v24-svc-refresh")?.addEventListener("click", () => runServicesQuickRefresh());
    view.querySelector("#v24-svc-probe")?.addEventListener("click", () => runServicesPageProbe());
    view.querySelectorAll("[data-svc-prev]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.svcPrev;
        svcCardPage.set(id, Math.max(1, (svcCardPage.get(id) || 1) - 1));
        renderServicesTab(false);
      });
    });
    view.querySelectorAll("[data-svc-next]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.svcNext;
        svcCardPage.set(id, (svcCardPage.get(id) || 1) + 1);
        renderServicesTab(false);
      });
    });
    view.querySelectorAll("[data-svc-toggle-all]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.svcToggleAll;
        if (svcCardShowAll.has(id)) svcCardShowAll.delete(id);
        else svcCardShowAll.add(id);
        renderServicesTab(false);
      });
    });
  }

  window.addEventListener("lanmap:langchange", () => {
    const view = document.getElementById("services-view");
    if (view && !view.classList.contains("hidden")) renderServicesTab(false);
  });

  (() => {
    const item = { key: "services", titleKey: "v90HelpTServices", titleFallback: "Services", bullets: [["v61HelpSvc1", "See the web interfaces, open ports, Docker containers, TrueNAS apps and Kubernetes pods found on each device."], ["v61HelpSvc2", "Probe Services checks the ports again; 'open at last scan' means the port was open then and has not been checked since."]] };
    if (window.LanMapHelp?.registerTopic) window.LanMapHelp.registerTopic(item.key, item.titleKey, item.titleFallback, item.bullets);
    else (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push(item);
  })();

  window.LanMapServices = { renderServicesTab };
})();
