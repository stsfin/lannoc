/* Mesh peers noted down by hand, and map devices with a Tailscale address (the Sync menu). */
(() => {
  "use strict";
  const { t, esc, ico, toast, rmmHeaders, fetchJson, postJson } = window.LanMapCore;

  async function open() {
    const wrap = document.createElement("div");
    wrap.style.cssText = "min-width:0;max-width:600px";
    wrap.innerHTML = `
      <p class="hint" style="font-size:12px;margin:0 0 8px">${esc(t("meshHint", "A list you keep yourself, plus the map devices with a Tailscale address. The real connections of this server are in Stats:"))}
        <button type="button" class="btn xs" id="v63-m-vpn">${esc(t("v25VpnTitle", "WireGuard & Tailscale VPN Overlay"))}</button></p>
      <form style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px">
        <input id="v63-m-lbl" maxlength="80" placeholder="${esc(t("v74AppsColName", "Name"))}" style="flex:1;min-width:120px" />
        <input id="v63-m-ip" placeholder="${esc(t("v75Ip", "IP address"))}" style="width:150px;font-family:monospace" />
        <select id="v63-m-type" class="btn xs"><option value="wireguard">WireGuard</option><option value="tailscale">Tailscale</option></select>
        <select id="v63-m-node" class="btn xs" style="max-width:220px"><option value="">${esc(t("meshNode", "Device on the map (optional)"))}</option></select>
        <button type="submit" class="btn xs primary">${esc(t("meshAdd", "Add peer"))}</button>
      </form>
      <div id="v63-m-list" style="font-size:12px"></div>`;
    const modal = window.LanMapUI.openModal({ title: t("meshTitle", "Mesh Peers (WireGuard & Tailscale)"), content: wrap });
    const list = wrap.querySelector("#v63-m-list");
    const state = (on) => (on === null ? t("v69StUnknown", "Unknown") : on ? t("v56OnlineLbl", "Online") : t("v56OfflineLbl", "Offline"));
    const refresh = async () => {
      try {
        const r = await fetchJson("/api/v63/mesh/overlay", { headers: rmmHeaders() });
        list.innerHTML = r.peers.map((p) => `
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 0;border-bottom:1px solid var(--border)">
            <span><span class="badge">${p.mesh_type === "tailscale" ? "Tailscale" : "WireGuard"}</span> <strong>${esc(p.label)}</strong> <code>${esc(p.mesh_ip)}</code> <span class="badge ${p.online ? "ok" : ""}">${esc(state(p.online))}</span></span>
            ${p.auto ? `<span class="hint" style="margin:0">${esc(t("meshAuto", "from the map"))}</span>` : `<button type="button" class="btn xs" data-del="${esc(p.id)}" data-name="${esc(p.label)}">${esc(t("v24DelBtn", "Delete"))}</button>`}
          </div>`).join("") || esc(t("v74DcMdmNone", "None"));
      } catch (e) { list.textContent = e.message; }
    };
    fetchJson("/api/topology", { headers: rmmHeaders() }).then((topo) => {
      const nodes = (topo.nodes || []).filter((n) => n?.id).sort((a, b) => String(a.label).localeCompare(String(b.label)));
      wrap.querySelector("#v63-m-node").insertAdjacentHTML("beforeend", nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.label || n.id)}</option>`).join(""));
    }).catch(() => {});
    wrap.querySelector("form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      try {
        const val = (id) => wrap.querySelector(id).value;
        await postJson("/api/v63/mesh/peer/save", { label: val("#v63-m-lbl"), mesh_ip: val("#v63-m-ip"), mesh_type: val("#v63-m-type"), node_id: val("#v63-m-node") });
        ev.target.reset();
        refresh();
      } catch (e) { toast(e.message, "err"); }
    });
    list.addEventListener("click", async (ev) => {
      const { del: id, name } = ev.target.closest("[data-del]")?.dataset || {};
      if (!id) return;
      const label = t("v24DelBtn", "Delete");
      if (!(await window.LanMapUI.confirm(`${label}: ${name}?`, { title: label, confirmText: label, cancelText: t("v64CmdCancel", "Cancel"), danger: true }))) return;
      try { await postJson("/api/v63/mesh/peer/delete", { id }); refresh(); } catch (e) { toast(e.message, "err"); }
    });
    wrap.querySelector("#v63-m-vpn").addEventListener("click", () => {
      window.LanMapUI.closeModal(modal);
      document.getElementById("tab-stats")?.click();
      setTimeout(() => document.getElementById("v25-vpn-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 300);
    });
    refresh();
  }

  // In the Sync menu, next to VPN Peers.
  const vpn = document.getElementById("btn-vpn-sync");
  if (vpn) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "v63-btn-mesh";
    btn.className = "btn";
    btn.innerHTML = `${ico("shield", 13)} <span>${esc(t("meshTitle", "Mesh Peers (WireGuard & Tailscale)"))}</span>`;
    btn.addEventListener("click", open);
    vpn.after(btn);
  }
})();
