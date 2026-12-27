/* Z9 Control Center — The box in a device's panel with the computer of RMM that belongs to it, or could. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, toast } = window.LanMapCore;

  let linksCache = null;

  function bindInspectorRmm(inspBody, node) {
    if (!inspBody || !node || !node.id) return;
    const slot = document.createElement("div");
    slot.id = "v78-insp-rmm-card";
    inspBody.appendChild(slot);
    const load = () => {
      const now = Date.now();
      const cache = linksCache;
      if (cache && (now - cache.ts) < 15000) return Promise.resolve(cache.data);
      return fetchJson("/api/v56/rmm-agent/topology-links").then((d) => {
        linksCache = { ts: Date.now(), data: d };
        return d;
      });
    };
    load().then((d) => {
      if (!slot.isConnected || !d) return;
      const linked = (d.linked || {})[node.id];
      const sug = !linked ? (d.suggestions || []).find((s) => s.node_id === node.id) : null;
      if (!linked && !sug) return;
      const s = linked || sug.summary || {};
      const eol = s.os_eol || {};
      const eolBadge = eol.status === "eol"
        ? `<span class="badge" style="background:rgba(239,68,68,.18);color:var(--red)">EOL (${esc(eol.eol_date)})</span>`
        : (eol.status === "soon" ? `<span class="badge" style="background:rgba(245,158,11,.18);color:var(--amber)">EOL ${esc(eol.eol_date)}</span>` : "");
      slot.innerHTML = `
        <div class="field" style="margin-top:8px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:4px">
            <strong style="font-size:11.5px">${esc(t("v78InspRmmTitle", "RMM Endpoint"))}</strong>
            <span class="badge" style="font-size:10px;color:${s.online ? "var(--green)" : "var(--red)"}">● ${esc(s.online ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline"))}</span>
          </div>
          <div style="font-size:11px;color:var(--muted,#94a3b8);display:flex;flex-wrap:wrap;gap:6px;margin-bottom:6px">
            ${s.cpu_pct != null ? `<span>CPU <b>${Math.round(Number(s.cpu_pct))}%</b></span>` : ""}
            ${s.mem_pct != null ? `<span>RAM <b>${Math.round(Number(s.mem_pct))}%</b></span>` : ""}
            ${s.updates_count ? `<span style="color:var(--amber)">${esc(t("v56RmmPatches", "Pending Updates"))}: <b>${Number(s.updates_count)}</b></span>` : ""}
            ${s.reboot_required ? `<span style="color:var(--red)">${esc(t("v69RebootPending", "Reboot pending"))}</span>` : ""}
            ${s.warranty_end_date ? `<span>${esc(t("v77Warranty", "Warranty"))}: ${esc(s.warranty_end_date)}</span>` : ""}
            ${eolBadge}
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${sug ? `<button type="button" class="btn xs primary" id="v78-insp-rmm-link">${esc(t("v78AutoLinkOneBtn", "Link"))} (${esc(sug.match_reason === "Hostname" ? t("v83Hostname", "Hostname") : sug.match_reason)})</button>` : ""}
            <button type="button" class="btn xs" id="v78-insp-rmm-open">${esc(t("v78InspRmmOpenBtn", "Open in RMM →"))}</button>
          </div>
        </div>`;
      slot.querySelector("#v78-insp-rmm-link")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/topology-links/confirm", {
            method: "POST", headers: authHeaders(),
            body: JSON.stringify({ links: [{ agent_id: sug.agent_id, node_id: sug.node_id, node_label: sug.node_label }] }),
          });
          linksCache = null;
          slot.remove();
          bindInspectorRmm(inspBody, node);
        } catch (e) { toast(e.message, "err"); }
      });
      slot.querySelector("#v78-insp-rmm-open")?.addEventListener("click", () => {
        try { localStorage.setItem("lanmap_rmm_open_agent_v1", s.agent_id || ""); } catch (_) {}
        document.getElementById("tab-rmm")?.click();
      });
    }).catch(() => {});
  }

  window.LanMapInspectorRmm = { mount: bindInspectorRmm, forget: () => { linksCache = null; } };
})();
