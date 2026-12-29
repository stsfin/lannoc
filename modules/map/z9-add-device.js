/* Z9 Control Center — The window that adds a device to the map by hand. */
(() => {
  "use strict";

  const { esc } = window.Z9Core;
  const P = window.Z9Page;
  const {
    S, isReadOnly, pushUndoState, getNode, flashBanner, CAT_STYLE, buildIconOptionsHtml, newIconSel,
    updateNewIconPreview, saveData, render, renderInspector,
  } = P;

  const addModal = document.getElementById("add-modal");

  document.querySelectorAll(".new-tpl-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      const t = btn.dataset.tpl;
      const presets = {
        pi:     { label: "Raspberry Pi", cat: "cluster", icon: "pi", vendor: "Raspberry Pi Foundation", notes: "Debian / ARM64" },
        vm:     { label: "Proxmox VM", cat: "server", icon: "linux", vendor: "QEMU / Proxmox", notes: "Virtual Machine" },
        docker: { label: "Docker Host", cat: "server", icon: "linux", vendor: "Docker Engine", notes: "Containers" },
        plug:   { label: "Smart Plug", cat: "iot", icon: "", vendor: "Matter / Zigbee", notes: "Smart Outlet" }
      };
      const p = presets[t];
      if (!p) return;
      document.getElementById("new-label").value = p.label;
      document.getElementById("new-cat").value = p.cat;
      if (newIconSel && [...newIconSel.options].some(o => o.value === p.icon)) newIconSel.value = S.lastNewIconVal = p.icon;
      document.getElementById("new-vendor").value = p.vendor;
      document.getElementById("new-notes").value = p.notes;
      updateNewIconPreview();
    });
  });

  function openAddDeviceModal(prefillIp = "", known = {}) {
    if (isReadOnly()) {
      if (window.Z9ViewLock.isLocked()) window.Z9ViewLock.signIn(window.Z9Core.t("mapAddNeedAdmin", "Only a signed-in administrator can add devices."));
      else flashBanner(window.Z9Core.t("mapAddNeedAdmin", "Only a signed-in administrator can add devices."), 3500);
      return;
    }
    const cleanIp = String(prefillIp || "").trim();
    const sel = document.getElementById("new-uplink");
    const gateway = S.data.nodes.find((n) => n.id === "gw-1") || S.data.nodes.find((n) => n.category === "router");
    sel.innerHTML = `<option value="">(None — connect later)</option>` +
      [...S.data.nodes]
        .sort((x, y) => String(x.label || x.id || "").localeCompare(String(y.label || y.id || ""), undefined, { numeric: true, sensitivity: "base" }))
        .map(n => `<option value="${esc(n.id)}" ${n === gateway ? "selected" : ""}>${esc(n.label)}</option>`).join("");
    document.getElementById("new-label").value = known.label || "";
    document.getElementById("new-room").value = "";
    document.getElementById("new-vendor").value = known.vendor || "";
    document.getElementById("new-notes").value = known.notes || "";
    if (known.category) document.getElementById("new-cat").value = known.category;
    const newIpEl = document.getElementById("new-ip");
    if (newIpEl) newIpEl.value = cleanIp;
    S.lastNewIconVal = "";
    if (newIconSel) {
      newIconSel.innerHTML = buildIconOptionsHtml("");
      newIconSel.value = known.icon || "";
    }
    updateNewIconPreview();
    addModal.classList.add("open");
    document.getElementById("new-label").focus();
  }
  function openAddDeviceWithIp(ip, known) {
    openAddDeviceModal(ip, known);
  }
  document.getElementById("btn-add-switch").addEventListener("click", () => openAddDeviceModal(""));
  document.getElementById("btn-cancel-add").addEventListener("click", () => {
    addModal.classList.remove("open");
  });
  document.getElementById("btn-confirm-add").addEventListener("click", () => {
    if (isReadOnly()) return;
    const label = document.getElementById("new-label").value.trim() || "Unmanaged Switch";
    const cat = document.getElementById("new-cat").value;
    const room = document.getElementById("new-room").value.trim();
    const vendor = document.getElementById("new-vendor").value.trim();
    const notes = document.getElementById("new-notes").value.trim();
    const rawIpVal = document.getElementById("new-ip").value.trim();
    const ips = rawIpVal ? rawIpVal.split(/[\s,]+/).map(s => s.trim()).filter(Boolean) : [];
    const uplink = document.getElementById("new-uplink").value;
    const iconVal = newIconSel ? newIconSel.value : "";
    const id = "manual-" + Date.now();
    const upNode = uplink ? getNode(uplink) : null;
    pushUndoState(window.Z9Core.t("hwAdd", "Add device"));
    const node = {
      id, label, category: cat, discovered: false, confirmed: true,
      ips, mac: null, vendor: vendor || CAT_STYLE[cat]?.label || "",
      ports: [], pingMs: null, room, notes,
      x: upNode ? upNode.x + 80 : 900,
      y: upNode ? upNode.y + 130 : 460
    };
    if (iconVal && iconVal !== "__upload__") node.icon = iconVal;
    S.data.nodes.push(node);
    if (upNode) {
      S.data.links.push({ id: "l-" + Date.now(), from: upNode.id, to: id, type: "ethernet", label: "Uplink", confirmed: true });
    }
    addModal.classList.remove("open");
    window.Z9MultiSelect.clear(true);
    S.selected = { kind: "node", id };
    saveData(); render(); renderInspector();
  });

  Object.assign(P, { addModal, openAddDeviceWithIp });
})();
