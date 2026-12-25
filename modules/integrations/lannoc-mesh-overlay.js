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
        <select id="v63-m-type" class="btn xs"><option value="wireguard">WireGuard</option><option value="tailscale">Tailscale</option><option value="ipsec">IPsec</option><option value="zerotier">ZeroTier</option></select>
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
            <span><span class="badge">${esc(String(p.mesh_type || "wireguard").toUpperCase())}</span> <strong>${esc(p.label)}</strong> <code>${esc(p.mesh_ip)}</code>${p.latency_ms != null ? ` <span class="hint">${esc(p.latency_ms)}ms</span>` : ""}${p.handshake_age_sec != null ? ` <span class="hint">${ico("clock", 11)} ${esc(p.handshake_age_sec)}s</span>` : ""} <span class="badge ${p.online ? "ok" : ""}">${esc(state(p.online))}</span></span>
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

  // Lines on the map between the devices of the list. They are drawn again whenever the map draws its devices.
  let meshLayerOn = false;
  let drawing = 0;
  async function drawMeshMapLayer(again) {
    const mine = ++drawing;
    if (!meshLayerOn) { document.getElementById("z9-vpn-mesh-layer")?.remove(); return; }
    const svg = document.getElementById("viewport");
    const app = window.LanMapApp;
    if (!svg || !app?.getData) return;
    try {
      const r = await fetchJson("/api/v63/mesh/overlay", { headers: rmmHeaders() });
      if (mine !== drawing || !meshLayerOn) return;  // switched off, or asked again, meanwhile
      const nodesById = new Map((app.getData()?.nodes || []).map((n) => [String(n.id), n]));
      const ns = "http://www.w3.org/2000/svg";
      const g = document.createElementNS(ns, "g");
      g.id = "z9-vpn-mesh-layer";
      g.style.pointerEvents = "none";
      const colors = { wireguard: "#38bdf8", tailscale: "#a78bfa", ipsec: "#f59e0b", zerotier: "#34d399" };
      for (const tun of (r.tunnels || [])) {
        const a = nodesById.get(String(tun.from_node_id));
        const b = nodesById.get(String(tun.to_node_id));
        if (!a || !b) continue;
        const x1 = Number(a.x || 0) + 79, y1 = Number(a.y || 0) + 34;
        const x2 = Number(b.x || 0) + 79, y2 = Number(b.y || 0) + 34;
        const mx = (x1 + x2) / 2, my = (y1 + y2) / 2 - 28;
        const col = colors[tun.mesh_type] || "#38bdf8";
        const path = document.createElementNS(ns, "path");
        path.setAttribute("d", `M ${x1} ${y1} Q ${mx} ${my} ${x2} ${y2}`);
        path.setAttribute("fill", "none");
        path.setAttribute("stroke", col);
        path.setAttribute("stroke-width", "2.2");
        path.setAttribute("stroke-dasharray", "6 4");
        g.appendChild(path);
        const parts = [String(tun.mesh_type || "VPN").toUpperCase()];
        if (tun.latency_ms != null) parts.push(`${tun.latency_ms}ms`);
        if (tun.handshake_age_sec != null) parts.push(`${tun.handshake_age_sec}s`);
        const lbl = document.createElementNS(ns, "text");
        lbl.setAttribute("x", String(mx));
        lbl.setAttribute("y", String(my - 4));
        lbl.setAttribute("text-anchor", "middle");
        lbl.setAttribute("fill", col);
        lbl.setAttribute("font-size", "10");
        lbl.setAttribute("font-weight", "700");
        lbl.textContent = parts.join(" · ");
        g.appendChild(lbl);
      }
      document.getElementById("z9-vpn-mesh-layer")?.remove();
      svg.appendChild(g);
      if (!again && !g.childNodes.length) toast(`${t("meshLayer", "Show VPN connections on the map")}: 0`, "warn");
    } catch (e) { if (!again) toast(e.message, "err"); }
  }
  let timer = 0;
  const watcher = new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(() => drawMeshMapLayer(true), 400); });
  function toggleLayer() {
    meshLayerOn = !meshLayerOn;
    const nodes = document.getElementById("nodes-layer");
    if (meshLayerOn && nodes) watcher.observe(nodes, { childList: true }); else watcher.disconnect();
    drawMeshMapLayer();
    return meshLayerOn;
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

    const layerBtn = document.createElement("button");
    layerBtn.type = "button";
    layerBtn.id = "v63-btn-mesh-layer";
    layerBtn.className = "btn";
    layerBtn.innerHTML = `${ico("globe", 13)} <span>${esc(t("meshLayer", "Show VPN connections on the map"))}</span>`;
    layerBtn.addEventListener("click", () => {
      const on = toggleLayer();
      layerBtn.classList.toggle("primary", on);
    });
    btn.after(layerBtn);
  }
})();
