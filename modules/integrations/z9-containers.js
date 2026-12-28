/* Z9 Control Center — The cards Docker & Kubernetes and TrueNAS SCALE Apps on the Stats page. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, addStatsCard, copyText, errorFrom, fetchJson } = window.LanMapCore;

  function mount() {
    addStatsCard("v24-containers-card", `
      <div class="v24-head">
        <h3>🐳 ${esc(t("v28DockerK8sTitle", "Docker & Kubernetes"))}</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs" id="v24-k8s-help">❓ ${esc(t("v28K8sHelpBtn", "K8s Help"))}</button>
          <button type="button" class="btn xs" id="v24-refresh-containers">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
        </div>
      </div>
      <div class="v24-row">
        <input id="v24-docker-urls" type="text" placeholder="${esc(t("v24DockerUrlsPh", "Docker URL(s) e.g. http://192.168.0.50:2375, http://192.168.0.60:2375"))}" style="flex:1;min-width:200px" />
      </div>
      <div class="v24-row">
        <input id="v24-k8s-url" type="text" placeholder="${esc(t("v24K8sUrlPh", "K8s API URL (e.g. https://192.168.1.41:6443)"))}" style="flex:1;min-width:170px" />
        <input id="v24-k8s-ns" type="text" placeholder="${esc(t("v24K8sNsPh", "Namespace (all)"))}" style="width:115px" />
        <input id="v24-k8s-tok" type="password" placeholder="${esc(t("v24K8sTokenPh", "K8s Bearer Token (optional)"))}" style="flex:1;min-width:140px" />
        <label class="hint" style="margin:0;display:flex;gap:4px;align-items:center"><input type="checkbox" id="v24-k8s-tls" /> ${esc(t("hwVerify", "Check the TLS certificate"))}</label>
        <button type="button" class="btn xs" id="v24-save-containers" disabled>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <div id="v24-containers-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `);
    addStatsCard("v24-truenas-apps-card", `
      <div class="v24-head">
        <h3>🗄️ TrueNAS SCALE Apps</h3>
        <button type="button" class="btn xs" id="v24-refresh-truenas-apps">🔄 ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <div id="v24-truenas-apps-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `);
    document.getElementById("v24-k8s-help")?.addEventListener("click", openK8sHelpModal);
    document.getElementById("v24-refresh-containers")?.addEventListener("click", loadContainersPanel);
    document.getElementById("v24-refresh-truenas-apps")?.addEventListener("click", loadContainersPanel);
    document.getElementById("v24-save-containers")?.addEventListener("click", saveContainersConfig);
    loadContainersPanel();
  }

  function openK8sHelpModal() {
    let bd = document.getElementById("v24-k8s-help-bd");
    if (!bd) {
      bd = document.createElement("div");
      bd.id = "v24-k8s-help-bd";
      bd.style.cssText = "position:fixed;inset:0;z-index:2600;background:rgba(2,6,23,0.75);display:none;align-items:center;justify-content:center;padding:16px";
      bd.addEventListener("click", (e) => { if (e.target === bd) bd.style.display = "none"; });
      document.body.appendChild(bd);
    }
    const cmdInCluster = `kubectl create clusterrole lanmap-pod-reader --verb=get,list --resource=pods\nkubectl create clusterrolebinding lanmap-pod-reader-binding \\\n  --clusterrole=lanmap-pod-reader \\\n  --serviceaccount=default:default`;
    const cmdExternal = `kubectl create serviceaccount lanmap-viewer -n default\nkubectl create clusterrole lanmap-pod-reader --verb=get,list --resource=pods\nkubectl create clusterrolebinding lanmap-viewer-binding \\\n  --clusterrole=lanmap-pod-reader \\\n  --serviceaccount=default:lanmap-viewer\nkubectl create token lanmap-viewer -n default --duration=8760h`;
    bd.innerHTML = `
      <div style="width:min(640px,95vw);max-height:85vh;display:flex;flex-direction:column;border-radius:12px;background:var(--panel,#111827);border:1px solid var(--border,#334155);box-shadow:0 20px 50px rgba(0,0,0,0.55);overflow:hidden">
        <div style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid var(--border,#263248)">
          <strong>☸️ ${esc(t("v28K8sHelpTitle", "Kubernetes / K3s Setup Guide"))}</strong>
          <button type="button" class="btn xs" id="v24-k8s-help-close">✕</button>
        </div>
        <div style="padding:14px 16px;overflow:auto;font-size:12.5px;line-height:1.55;display:flex;flex-direction:column;gap:12px">
          <div>
            <div style="font-weight:700;margin-bottom:4px">1. ${esc(t("v28K8sHelpInCluster", "Running Z9 Control Center inside Kubernetes / K3s (fixes HTTP 403 Forbidden)"))}</div>
            <p class="hint" style="margin:0 0 6px">${esc(t("k8sHelpIn", "Z9 signs in with the token of its own pod. These commands let it read pods. Replace default:default with your namespace:serviceaccount if they differ."))}</p>
            <div style="position:relative">
              <pre style="margin:0;padding:10px;border-radius:8px;background:#0b1120;border:1px solid #334155;overflow:auto;font-size:11.5px;color:#e2e8f0">${esc(cmdInCluster)}</pre>
              <button type="button" class="btn xs" data-copy-k8s="1" style="position:absolute;top:6px;right:6px">📋 ${esc(t("v28CopyBtn", "Copy"))}</button>
            </div>
          </div>
          <div>
            <div style="font-weight:700;margin-bottom:4px">2. ${esc(t("v28K8sHelpExternal", "Connecting to an External Kubernetes / K3s Cluster"))}</div>
            <p class="hint" style="margin:0 0 6px">${esc(t("k8sHelpOut", "These commands create an account that can only read pods and print its token. Enter the token and the API address (https://…:6443) on the card."))}</p>
            <div style="position:relative">
              <pre style="margin:0;padding:10px;border-radius:8px;background:#0b1120;border:1px solid #334155;overflow:auto;font-size:11.5px;color:#e2e8f0">${esc(cmdExternal)}</pre>
              <button type="button" class="btn xs" data-copy-k8s="2" style="position:absolute;top:6px;right:6px">📋 ${esc(t("v28CopyBtn", "Copy"))}</button>
            </div>
          </div>
        </div>
      </div>
    `;
    bd.style.display = "flex";
    bd.querySelector("#v24-k8s-help-close")?.addEventListener("click", () => { bd.style.display = "none"; });
    bd.querySelectorAll("[data-copy-k8s]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const txt = btn.dataset.copyK8s === "1" ? cmdInCluster : cmdExternal;
        copyText(txt);
      });
    });
  }

  async function saveContainersConfig() {
    const dockerUrl = (document.getElementById("v24-docker-urls")?.value || "").trim();
    const k8sUrl = (document.getElementById("v24-k8s-url")?.value || "").trim();
    const k8sNamespace = (document.getElementById("v24-k8s-ns")?.value || "").trim();
    const k8sToken = (document.getElementById("v24-k8s-tok")?.value || "").trim();
    const k8sVerifySsl = !!document.getElementById("v24-k8s-tls")?.checked;
    try {
      const r = await fetch("/api/v24/containers/config", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({ dockerEnabled: true, dockerUrl, k8sEnabled: true, k8sUrl, k8sNamespace, k8sToken, k8sVerifySsl }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) throw errorFrom(j, r.status);
      const tokInp = document.getElementById("v24-k8s-tok");
      if (tokInp) tokInp.value = "";
      window.LanMapApp?.flashBanner?.(t("v24SavedOk", "✓ Saved."), 2500);
      loadContainersPanel();
    } catch (err) {
      window.LanMapApp?.flashBanner?.(`⚠ ${trMsg(err.message || err)}`, 4000);
    }
  }

  let lastContainersPayload = null;
  const containersPageState = new Map();
  const containersShowAllState = new Set();

  function renderContainersPanel() {
    const body = document.getElementById("v24-containers-body");
    if (!body || !lastContainersPayload) return;
    const j = lastContainersPayload;
    const PAGE_SIZE = 10;

    const renderPagedTable = (key, headingHtml, theadHtml, items, rowFn, wrapRows = null) => {
      const total = items.length;
      const needsPager = total > PAGE_SIZE;
      const isAll = containersShowAllState.has(key);
      const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
      const page = Math.max(1, Math.min(totalPages, containersPageState.get(key) || 1));
      const startIdx = isAll ? 0 : (page - 1) * PAGE_SIZE;
      const visible = isAll ? items : items.slice(startIdx, startIdx + PAGE_SIZE);
      const rangeEnd = Math.min(total, startIdx + visible.length);
      const pagerHtml = needsPager ? `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:6px;padding-top:6px;border-top:1px solid rgba(148,163,184,0.16)">
          ${isAll ? `
            <span class="hint" style="font-size:11px">1–${total} / ${total}</span>
            <button type="button" class="btn xs" data-cnt-toggle-all="${esc(key)}">${esc(t("v27SvcPaginate", "10 / page"))}</button>
          ` : `
            <div style="display:flex;align-items:center;gap:6px">
              <button type="button" class="btn xs" data-cnt-prev="${esc(key)}" ${page <= 1 ? "disabled" : ""}>◀</button>
              <span class="hint" style="font-size:11px">${esc(t("v27SvcPage", "Page"))} ${page}/${totalPages} (${startIdx + 1}–${rangeEnd} / ${total})</span>
              <button type="button" class="btn xs" data-cnt-next="${esc(key)}" ${page >= totalPages ? "disabled" : ""}>▶</button>
            </div>
            <button type="button" class="btn xs" data-cnt-toggle-all="${esc(key)}">${esc(t("v27SvcShowAll", "Show All"))} (${total})</button>
          `}
        </div>
      ` : "";
      const rowsHtml = visible.map(rowFn).join("");
      return `${headingHtml}${wrapRows ? wrapRows(rowsHtml) : `<table class="v24-table"><thead>${theadHtml}</thead><tbody>${rowsHtml}</tbody></table>`}${pagerHtml}`;
    };

    const blocks = [];
    if (j.docker?.ok) {
      blocks.push(renderPagedTable(
        "docker",
        `<div><b>Docker</b> (${j.docker.running}/${j.docker.total})</div>`,
        `<tr><th>${esc(t("v24ColName", "Name"))}</th><th>${esc(t("v24ColImage", "Image"))}</th><th>${esc(t("v24ColState", "State"))}</th><th>${esc(t("v24ColPorts", "Ports"))}</th></tr>`,
        j.docker.containers || [],
        (c) => `<tr><td>${esc(c.name)}${c.host ? ` <small style="opacity:0.7">(${esc(c.host)})</small>` : ""}</td><td>${esc(c.image)}</td><td><span class="v24-pill ${c.running ? "ok" : "warn"}">${esc(c.state)}</span></td><td>${esc((c.ports || []).join(", "))}</td></tr>`
      ));
    }
    // Hosts that do not answer. Without an address the local socket is only tried, so its absence is no error.
    const dockerErrs = j.docker?.ok ? (j.docker.errors || []) : (j.config?.dockerUrl && j.docker?.error ? [j.docker.error] : []);
    for (const e of dockerErrs) blocks.push(`<div class="v24-pill warn" style="margin-top:6px">⚠ Docker: ${esc(trMsg(e))}</div>`);
    if (j.kubernetes?.ok) {
      const k8sPods = j.kubernetes.pods || [];
      const isPodDone = (p) => Boolean(p.succeeded) || String(p.phase || "").toLowerCase() === "succeeded";
      const k8sDone = Number.isFinite(j.kubernetes.succeeded) ? j.kubernetes.succeeded : k8sPods.filter(isPodDone).length;
      const k8sActiveTotal = Number.isFinite(j.kubernetes.total) ? j.kubernetes.total : (k8sPods.length - k8sDone);
      const k8sDoneHint = k8sDone > 0 ? ` <span style="color:var(--muted);font-weight:400">· ${k8sDone} ${esc(t("v24K8sFinished", "finished"))}</span>` : "";
      blocks.push(renderPagedTable(
        "k8s",
        `<div style="margin-top:${blocks.length ? "10px" : "0"}"><b>Kubernetes</b> (${j.kubernetes.running}/${k8sActiveTotal})${k8sDoneHint}</div>`,
        `<tr><th>${esc(t("v24ColPod", "Pod"))}</th><th>${esc(t("v24ColNode", "Node"))}</th><th>${esc(t("v24ColStatus", "Status"))}</th><th>${esc(t("v24ColRestarts", "Restarts"))}</th></tr>`,
        k8sPods,
        (p) => {
          const done = isPodDone(p);
          const pillCls = p.running ? "ok" : (done ? "" : "warn");
          const pillStyle = done ? ' style="color:var(--muted)"' : "";
          const label = done ? esc(t("v24K8sFinished", "finished")) : `${esc(p.phase)} (${esc(p.ready)})`;
          return `<tr><td>${esc(p.namespace)}/${esc(p.name)}</td><td>${esc(p.nodeName)}</td><td><span class="v24-pill ${pillCls}"${pillStyle}>${label}</span></td><td>${p.restarts}</td></tr>`;
        }
      ));
    } else if ((j.config?.k8sUrl || (j.kubernetes?.error && !String(j.kubernetes.error).includes("not configured"))) && j.kubernetes?.error) {
      blocks.push(`<div class="v24-pill warn" style="margin-top:6px">⚠ Kubernetes: ${esc(trMsg(j.kubernetes.error))}</div>`);
    }
    body.innerHTML = blocks.length ? blocks.join("") : esc(t("v24NoContainers", "No Docker socket or Kubernetes API detected yet. Configure above or click ❓ K8s Help."));

    // Render TrueNAS SCALE Apps in its own dedicated side-by-side Stats card
    const tnCard = document.getElementById("v24-truenas-apps-card");
    const tnBody = document.getElementById("v24-truenas-apps-body");
    if (tnCard && tnBody) {
      if (j.truenas?.ok) {
        tnCard.classList.remove("hidden");
        tnBody.innerHTML = renderPagedTable(
          "truenas",
          `<div><b>TrueNAS SCALE</b> (${j.truenas.running}/${j.truenas.total})</div>`,
          "",
          j.truenas.apps || [],
          (a) => {
            // "30027->80/tcp" as "30027 → 80/tcp" ("30024/udp" when both sides match); IPv4 and IPv6 list each port twice.
            const ports = [...new Set((a.ports || []).map((p) => {
              const m = /^(\d+)->(\d*)\/(\w+)$/.exec(String(p));
              return m ? (m[2] && m[2] !== m[1] ? `${m[1]} → ${m[2]}/${m[3]}` : `${m[1]}/${m[3]}`) : String(p);
            }))];
            const portal = (a.portals || [])[0];
            const stateCls = a.running ? "ok" : "warn";
            return `<div class="v24-tn-app">
              <div class="v24-tn-id"><span class="v24-tn-name" title="${esc(a.name)}">${esc(a.name)}</span>${a.version ? `<span class="v24-tn-ver" title="${esc(t("v24ColVersion", "Version"))}: ${esc(a.version)}">${esc(a.version)}</span>` : ""}</div>
              <div class="v24-tn-side">${portal ? `<a href="${esc(portal)}" target="_blank" rel="noopener noreferrer" title="${esc(portal)}">${esc(t("v24OpenLinkBtn", "Open"))} ↗</a>` : ""}<span class="v24-pill ${stateCls}">${esc(a.state)}</span></div>
              ${ports.length ? `<div class="v24-tn-ports" title="${esc(t("v24ColPorts", "Ports"))}">${ports.map((x) => `<span class="v24-tn-port">${esc(x)}</span>`).join("")}</div>` : ""}
            </div>`;
          },
          (rowsHtml) => `<div class="v24-tn-list">${rowsHtml}</div>`
        );
      } else if (j.config?.truenasConfigured && j.truenas?.error) {
        tnCard.classList.remove("hidden");
        tnBody.innerHTML = `<div class="v24-pill warn">⚠ TrueNAS SCALE: ${esc(trMsg(j.truenas.error))}</div>`;
      } else {
        tnCard.classList.add("hidden");
      }
    }

    const bindPagers = (rootEl) => {
      if (!rootEl) return;
      rootEl.querySelectorAll("[data-cnt-prev]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const k = btn.dataset.cntPrev;
          containersPageState.set(k, Math.max(1, (containersPageState.get(k) || 1) - 1));
          renderContainersPanel();
        });
      });
      rootEl.querySelectorAll("[data-cnt-next]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const k = btn.dataset.cntNext;
          containersPageState.set(k, (containersPageState.get(k) || 1) + 1);
          renderContainersPanel();
        });
      });
      rootEl.querySelectorAll("[data-cnt-toggle-all]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const k = btn.dataset.cntToggleAll;
          if (containersShowAllState.has(k)) containersShowAllState.delete(k);
          else containersShowAllState.add(k);
          renderContainersPanel();
        });
      });
    };
    bindPagers(body);
    bindPagers(tnBody);
  }

  async function loadContainersPanel() {
    const body = document.getElementById("v24-containers-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v24/containers");
      lastContainersPayload = j;
      const saveBtn = document.getElementById("v24-save-containers");
      if (saveBtn) saveBtn.disabled = false;  // before that the fields are empty, and saving them would clear the addresses
      window.dispatchEvent(new CustomEvent("lanmap:containers", { detail: j }));
      const urlInp = document.getElementById("v24-docker-urls");
      if (urlInp && !urlInp.value && j.config?.dockerUrl) urlInp.value = j.config.dockerUrl;
      const k8sUrlInp = document.getElementById("v24-k8s-url");
      if (k8sUrlInp && !k8sUrlInp.value && j.config?.k8sUrl) k8sUrlInp.value = j.config.k8sUrl;
      const k8sNsInp = document.getElementById("v24-k8s-ns");
      if (k8sNsInp && !k8sNsInp.value && j.config?.k8sNamespace) k8sNsInp.value = j.config.k8sNamespace;
      const k8sTokInp = document.getElementById("v24-k8s-tok");
      if (k8sTokInp) k8sTokInp.placeholder = j.config?.hasK8sToken ? "••••••••" : t("v24K8sTokenPh", "K8s Bearer Token (optional)");
      const k8sTlsInp = document.getElementById("v24-k8s-tls");
      if (k8sTlsInp) k8sTlsInp.checked = !!j.config?.k8sVerifySsl;
      renderContainersPanel();
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
      window.dispatchEvent(new CustomEvent("lanmap:containers-failed", { detail: err }));
    }
  }

  function boot() {
    mount();
    window.addEventListener("lanmap:signed-in", loadContainersPanel);
    window.addEventListener("lanmap:langchange", () => {
      for (const id of ["v24-containers-card", "v24-truenas-apps-card"]) document.getElementById(id)?.remove();
      mount();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 150));
  else setTimeout(boot, 150);
})();
