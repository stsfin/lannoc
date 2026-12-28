/* Z9 Control Center — What opens the windows of the map, whose scripts wait: buttons, keys, and the addresses of the wallboard and the fly-by. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, errorFrom, saveFile, toast } = window.Z9Core;
  const { onFirstClick } = window.Z9Features;
  const byId = (id) => document.getElementById(id);

  for (const id of ["btn-export-svg", "btn-export-png", "btn-export-csv", "btn-export-md", "btn-health-report", "btn-print-labels"]) onFirstClick(byId(id), "export");
  onFirstClick(byId("btn-wifi-planner"), "planner");
  onFirstClick(byId("btn-replay-toggle"), "replay");
  onFirstClick(byId("btn-wallboard"), "wallboard");
  onFirstClick(byId("btn-flyby-3d"), "flyby");

  // Two more in the Export menu.
  function menuButton(press) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn";
    btn.addEventListener("click", press);
    byId("btn-export-md").parentElement.append(btn);
    return btn;
  }
  async function saveInventory() {
    try { // a new tab would send no sign-in along
      const res = await fetch("/api/v29/ansible/inventory?format=ini", { headers: authHeaders() });
      if (!res.ok) throw errorFrom(await res.json().catch(() => ({})), res.status);
      saveFile("lannoc-inventory.ini", await res.blob());
    } catch (e) { toast(e.message, "err"); }
  }
  const binder = menuButton(() => window.Z9Features.open("export", () => window.Z9Binder.open()));
  binder.id = "btn-v29-binder";
  const inventory = menuButton(saveInventory);
  inventory.id = "btn-v29-ansible";
  function drawMenu() {
    binder.innerHTML = `${ico("fileText", 14)} ${esc(t("binderBtn", "Printable Homelab Binder (PDF)"))}`;
    inventory.innerHTML = `${ico("cpu", 14)} ${esc(t("mapWinAnsibleExportBtn", "Ansible Inventory (.ini)"))}`;
  }
  drawMenu();
  window.addEventListener("z9:langchange", drawMenu);

  // W: the wallboard, F: the fly-by. Once their scripts are there, they listen to the keys themselves.
  window.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || !window.Z9App || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName) || e.target?.isContentEditable) return;
    if (document.querySelector(".modal-backdrop.open, .lmui-backdrop, .modal-card, #map-node-ctx-menu")) return;
    const key = e.key.toLowerCase();
    if (key === "w" && !window.Z9WallboardMode) window.Z9Features.open("wallboard", () => window.Z9WallboardMode.toggle());
    else if (key === "f" && !window.Z9Flyby) window.Z9Features.open("flyby", () => window.Z9Flyby.start());
    else return;
    e.preventDefault();
  });

  // An address that asks for one of them. The scripts read the rest of it: rooms, seconds, views.
  function openFromAddress() {
    const { hash, search } = window.location;
    if (/^#(?:wallboard|kiosk)\b/i.test(hash) || /[?&](?:wallboard=(?:1|true|yes)|kiosk=1)(?:&|$)/i.test(search)) window.Z9Features.open("wallboard", () => {});
    if (/^#(?:flyby|3d)\b/i.test(hash) || /[?&](?:flyby|3d)=1/i.test(search)) window.Z9Features.open("flyby", () => {});
  }
  window.addEventListener("z9:ready", openFromAddress);
  window.addEventListener("hashchange", () => { if (!window.Z9WallboardMode) openFromAddress(); });
})();
