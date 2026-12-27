/* Z9 Control Center — The banner above the endpoint list that offers to link endpoints to their devices on the map. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson } = window.LanMapCore;
  const { reloadRmmPage, rmmHeaders } = window.LanMapRmmStore;

  function offerLinks(view) {
    const autoSlot = view.querySelector("#v78-rmm-autolink-slot");
    if (autoSlot && !window._lannocAutoLinkDismissed) {
      fetchJson("/api/v56/rmm-agent/topology-links", { headers: rmmHeaders() }).then((tl) => {
        const sugs = Array.isArray(tl?.suggestions) ? tl.suggestions : [];
        if (!sugs.length || !autoSlot.isConnected) return;
        autoSlot.innerHTML = `
          <div style="margin:0 0 10px;padding:8px 12px;border:1px solid rgba(56,189,248,0.35);border-radius:10px;background:rgba(56,189,248,0.07);font-size:12px">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
              <strong>${ico("link", 13)} ${esc(t("v78AutoLinkTitle", "Suggested LAN Map Links"))} (${sugs.length})</strong>
              <div style="display:flex;gap:6px">
                <button type="button" class="btn xs primary" id="v78-autolink-all">${esc(t("v78AutoLinkAllBtn", "Link All"))} (${sugs.length})</button>
                <button type="button" class="btn xs" id="v78-autolink-hide">✕</button>
              </div>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:6px">
              ${sugs.slice(0, 8).map((s, i) => `<span style="display:inline-flex;align-items:center;gap:5px;padding:3px 7px;border:1px solid var(--border);border-radius:7px;background:var(--panel);font-size:11px">
                <strong>${esc(s.hostname)}</strong> → ${esc(s.node_label)} <span class="badge" style="font-size:9.5px">${esc(s.match_reason === "Hostname" ? t("v83Hostname", "Hostname") : s.match_reason)}</span>
                <button type="button" class="btn xs v78-autolink-one" data-idx="${i}" style="padding:1px 6px;font-size:10px">${esc(t("v78AutoLinkOneBtn", "Link"))}</button>
              </span>`).join("")}
            </div>
          </div>`;
        autoSlot.querySelector("#v78-autolink-hide")?.addEventListener("click", () => { window._lannocAutoLinkDismissed = true; autoSlot.innerHTML = ""; });
        const doConfirm = async (items) => {
          try {
            const r = await fetchJson("/api/v56/rmm-agent/topology-links/confirm", {
              method: "POST", headers: rmmHeaders(),
              body: JSON.stringify({ links: items.map((s) => ({ agent_id: s.agent_id, node_id: s.node_id, node_label: s.node_label })) }),
            });
            toast(t("v78AutoLinkDone", "Linked {n} RMM endpoint(s) to LAN Map").replace("{n}", String(r.confirmed || 0)), "ok");
            window.LanMapInspectorRmm?.forget();
            await reloadRmmPage();
          } catch (e) { toast(e.message, "err"); }
        };
        autoSlot.querySelector("#v78-autolink-all")?.addEventListener("click", () => doConfirm(sugs));
        autoSlot.querySelectorAll(".v78-autolink-one").forEach((b) => b.addEventListener("click", () => doConfirm([sugs[Number(b.dataset.idx)]])));
      }).catch(() => {});
    }
  }

  window.LanMapRmmLinkSuggestions = { offerLinks };
})();
