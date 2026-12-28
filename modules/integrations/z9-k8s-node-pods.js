/* Z9 Control Center — The Kubernetes pods of a node in the device panel. */
(() => {
  "use strict";

  const { t, esc, fetchJson } = window.LanMapCore;

  let cachedK8sPods = [];

  async function refreshK8sPodsCache() {
    try {
      const j = await fetchJson("/api/v24/containers");
      if (j.kubernetes?.ok && Array.isArray(j.kubernetes.pods)) {
        cachedK8sPods = j.kubernetes.pods;
      }
    } catch (_) {}
  }

  function renderInspectorK8sHtml(node) {
    if (!node || !cachedK8sPods.length) return "";
    const ips = new Set([...(node.ips || []), node.ip].filter(Boolean));
    const lbl = String(node.label || "").toLowerCase();
    const nid = String(node.id || "").toLowerCase();
    const matched = cachedK8sPods.filter((p) => {
      const nn = String(p.nodeName || "").toLowerCase();
      const hip = String(p.hostIP || "");
      // exact names only: "k3s-1".includes would also put k3s-1's pods on k3s-10
      const short = (x) => x.split(".")[0];
      return (hip && ips.has(hip)) || (nn && (lbl === nn || short(lbl) === short(nn) || nid === nn));
    });
    if (!matched.length) return "";
    const isDone = (p) => Boolean(p.succeeded) || String(p.phase || "").toLowerCase() === "succeeded";
    const active = matched.filter((p) => !isDone(p));
    const running = active.filter((p) => p.running).length;
    const rows = matched.slice(0, 12).map((p) => {
      const done = isDone(p);
      const color = p.running ? "var(--green)" : (done ? "var(--muted)" : "var(--amber)");
      const statusTxt = done ? esc(t("v24K8sFinished", "finished")) : `${esc(p.phase)} (${esc(p.ready)})`;
      return `
      <div class="kv-row" style="font-size:11px">
        <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:170px" title="${esc(p.namespace)}/${esc(p.name)}">${esc(p.namespace)}/${esc(p.name)}</span>
        <span style="color:${color};white-space:nowrap">${statusTxt}${p.restarts ? ` · ↻${p.restarts}` : ""}</span>
      </div>
    `;
    }).join("");
    const more = matched.length > 12 ? `<div class="hint" style="font-size:10.5px;margin-top:3px">${esc(t("listMore", "+{n} more", { n: matched.length - 12 }))}</div>` : "";
    return `
      <div class="kv-box">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px">
          <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">☸️ ${esc(t("v29K8sNodePods", "Kubernetes Pods"))}</span>
          <span class="badge ${running === active.length ? "ok" : "warn"}" style="font-size:10px">${running}/${active.length}</span>
        </div>
        ${rows}${more}
      </div>
    `;
  }

  window.LanMapDevicePanel.add("tools", 20, { html: renderInspectorK8sHtml });

  function boot() {
    window.addEventListener("lanmap:signed-in", refreshK8sPodsCache);
    refreshK8sPodsCache();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
