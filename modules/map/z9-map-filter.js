/* Z9 Control Center — The Filters button of the map: presets, device types, VLANs, and folding the clients of a switch or router. */
(() => {
  "use strict";

  const { t, esc, ico } = window.LanMapCore;

  const FILTER_KEY = "lanmap_ent_map_filter_v1";
  const HUB_CATS = new Set(["router", "gateway", "firewall", "switch", "unmanaged_switch", "ap"]);
  const INFRA_CATS = new Set([...HUB_CATS, "wan", "modem", "mesh", "aimesh", "poe_injector", "patch_panel", "server", "cluster", "nas", "ups"]);
  const CAT_GROUPS = [
    { id: "router", labelKey: "v55CatRouter", fb: "Routers / Firewalls", match: ["router", "gateway", "firewall", "modem", "wan"] },
    { id: "switch", labelKey: "v55CatSwitch", fb: "Switches", match: ["switch", "unmanaged_switch", "poe_injector", "patch_panel"] },
    { id: "ap", labelKey: "v55CatAp", fb: "Wi-Fi APs / Mesh", match: ["ap", "mesh", "aimesh", "wifi"] },
    { id: "server", labelKey: "v55CatServer", fb: "Servers / NAS / Cluster", match: ["server", "cluster", "nas", "vm", "docker", "ups"] },
    { id: "pc", labelKey: "v55CatClient", fb: "Workstations / Laptops / Phones", match: ["pc", "laptop", "workstation", "phone", "mobile", "tablet", "client", "printer"] },
    { id: "iot", labelKey: "v55CatIot", fb: "Smart Home / IoT / Media", match: ["iot", "smarthome", "smart", "media", "google", "tv", "console", "camera", "zigbee", "matter"] },
    { id: "unknown", labelKey: "v55CatUnknown", fb: "Unknown / Other", match: ["unknown", "other", ""] },
  ];

  const NO_FILTER = { preset: "all", hiddenCats: [], vlan: "", collapseClients: false, collapsedHubs: [] };
  let _filter = (() => {
    try { return { ...NO_FILTER, ...JSON.parse(localStorage.getItem(FILTER_KEY) || "{}") }; } catch (_) { return { ...NO_FILTER }; }
  })();

  function saveFilter() {
    try { localStorage.setItem(FILTER_KEY, JSON.stringify(_filter)); } catch (_) {}
  }

  const catOf = (node) => String(node?.category || "").trim().toLowerCase();
  const catGroupOf = (node) => CAT_GROUPS.find((g) => g.match.includes(catOf(node)))?.id || "unknown";

  function isInfraNode(node) {
    const cat = catOf(node);
    return INFRA_CATS.has(cat) || ["router", "switch", "firewall", "server"].some((word) => cat.includes(word));
  }

  // "10, IoT": a device with one of them. A number is a whole VLAN number, so 1 does not find 10.
  function vlanMatches(node, wanted) {
    const has = String(node.vlan || "").toLowerCase();
    return wanted.some((w) => (/^\d+$/.test(w) ? (has.match(/\d+/g) || []).includes(w) : has.includes(w)));
  }

  // The clients of each switch, router and access point, and the clients that are folded away.
  function foldedClients(nodes, links) {
    const byId = new Map(nodes.map((n) => [String(n.id), n]));
    const hubChildren = new Map();
    const hidden = new Set();
    const add = (hub, child) => {
      if (!HUB_CATS.has(catOf(hub)) || isInfraNode(child)) return;
      const id = String(hub.id);
      if (!hubChildren.has(id)) hubChildren.set(id, new Set());
      hubChildren.get(id).add(String(child.id));
    };
    links.forEach((lk) => {
      const a = byId.get(String(lk.from || "")), b = byId.get(String(lk.to || ""));
      if (!a || !b) return;
      add(a, b);
      add(b, a);
    });
    hubChildren.forEach((children, id) => {
      if (_filter.collapseClients || _filter.collapsedHubs.includes(id)) children.forEach((cid) => hidden.add(cid));
    });
    return { hubChildren, hidden };
  }

  // One hub folded or unfolded. After "Fold clients on switches" the others stay folded.
  function toggleHub(nid, hubIds) {
    const list = new Set(_filter.collapseClients ? hubIds : _filter.collapsedHubs);
    _filter.collapseClients = false;
    if (list.has(nid)) list.delete(nid);
    else list.add(nid);
    _filter.collapsedHubs = [...list];
    const box = document.getElementById("v55-flt-col");
    if (box) box.checked = false;
    change();
  }

  function change() {
    saveFilter();
    applyMapFilters();
  }

  function applyMapFilters() {
    const data = window.LanMapApp?.getData?.();
    if (!data || !Array.isArray(data.nodes)) return;
    const { hubChildren, hidden } = foldedClients(data.nodes, data.links || []);
    const hiddenCats = new Set(_filter.hiddenCats);
    const vlans = String(_filter.vlan || "").toLowerCase().split(",").map((x) => x.trim()).filter(Boolean);
    const online = (n) => window.LanMapApp.getNodeOnlineState?.(n) ?? n.online;
    // The floor filter belongs to the map itself (LanMapApp.setFloorFilter).
    const shown = (n) => !hidden.has(String(n.id))
      && !hiddenCats.has(catGroupOf(n))
      && !(_filter.preset === "critical" && !n.critical)
      && !(_filter.preset === "infra" && !isInfraNode(n))
      && !(_filter.preset === "offline" && online(n) !== false)
      && !(_filter.preset === "unconfirmed" && n.confirmed)
      && !(vlans.length && !vlanMatches(n, vlans));
    const visibleIds = new Set(data.nodes.filter(shown).map((n) => String(n.id)));

    document.querySelectorAll("#nodes-layer .node-group[data-id]").forEach((g) => {
      const nid = g.getAttribute("data-id") || "";
      if (!nid || nid.startsWith("__")) return;
      const hide = !visibleIds.has(nid);
      g.classList.toggle("v55-filtered-out", hide);
      g.querySelectorAll(".v55-collapse-pill").forEach((p) => p.remove());
      const kids = hubChildren.get(nid)?.size;
      if (hide || !kids) return;
      const folded = _filter.collapseClients || _filter.collapsedHubs.includes(nid);
      const pill = document.createElementNS("http://www.w3.org/2000/svg", "g");
      pill.setAttribute("class", "v55-collapse-pill");
      pill.setAttribute("transform", "translate(148, -10)");
      pill.innerHTML = `
        <rect x="0" y="0" width="46" height="18" rx="9" fill="${folded ? "#38bdf8" : "#1e293b"}" stroke="#38bdf8" stroke-width="1"/>
        <text x="23" y="12.5" text-anchor="middle" font-size="10" font-weight="700" fill="${folded ? "#0b101b" : "#e2e8f0"}">${folded ? `▸ +${kids}` : `▾ ${kids}`}</text>
      `;
      pill.addEventListener("click", (ev) => {
        ev.stopPropagation();
        toggleHub(nid, [...hubChildren.keys()]);
      });
      g.appendChild(pill);
    });

    document.querySelectorAll("#links-layer [data-from][data-to]").forEach((el) => {
      const gone = (id) => Boolean(id) && !id.startsWith("__") && !visibleIds.has(id);
      el.classList.toggle("v55-filtered-out", gone(el.dataset.from) || gone(el.dataset.to));
    });
    updateFilterButton();
  }

  function updateFilterButton() {
    const btn = document.getElementById("v55-map-filter-btn");
    if (!btn) return;
    const active = (_filter.preset !== "all" ? 1 : 0) + _filter.hiddenCats.length + (_filter.vlan ? 1 : 0) + (_filter.collapseClients ? 1 : 0);
    btn.classList.toggle("active", active > 0);
    btn.innerHTML = `${ico("layers", 14)}${esc(t("v55FilterBtn", "Filters"))}${active ? ` <span class="badge" style="margin-left:3px;padding:0 5px;font-size:10px">${active}</span>` : ""}`;
  }

  function openFilterPopover() {
    const old = document.getElementById("v55-filter-pop");
    if (old) { old.remove(); return; }
    const pop = document.createElement("div");
    pop.id = "v55-filter-pop";
    const presets = [
      ["all", t("v55PreAll", "All Devices")],
      ["infra", t("v55PreInfra", "Infrastructure Only")],
      ["critical", t("v55PreCrit", "Critical Only")],
      ["offline", t("v55PreOffline", "Offline / Alerting")],
      ["unconfirmed", t("v55PreUnconf", "Unconfirmed MACs")],
    ];
    pop.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <strong style="display:inline-flex;align-items:center;gap:6px"><span style="color:var(--accent,#38bdf8);display:inline-flex">${ico("layers", 15, true)}</span>${esc(t("v55FilterTitle", "Enterprise Map Filters"))}</strong>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v55-flt-reset">${esc(t("v54GuiShowAll", "Show All"))}</button>
          <button type="button" class="btn xs" id="v55-flt-x">✕</button>
        </div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px">
        ${presets.map(([k, lbl]) => `<button type="button" class="v55-preset-btn ${_filter.preset === k ? "active" : ""}" data-pre="${k}">${esc(lbl)}</button>`).join("")}
      </div>
      <div style="font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em;margin-bottom:6px">${esc(t("v55DeviceTypes", "Show Device Types"))}</div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:12px">
        ${CAT_GROUPS.map((g) => `<label class="check-row" style="font-size:12px"><input type="checkbox" class="v55-cat-chk" value="${g.id}" ${!(_filter.hiddenCats).includes(g.id) ? "checked" : ""}/><span>${esc(t(g.labelKey, g.fb))}</span></label>`).join("")}
      </div>
      <div class="row-2" style="margin-bottom:10px;align-items:end">
        <div class="field">
          <label>${esc(t("v55VlanFilter", "VLAN / Tag Filter"))}</label>
          <input type="text" id="v55-flt-vlan" value="${esc(_filter.vlan || "")}" placeholder="10, 20, IoT" />
        </div>
        <label class="check-row" style="font-size:12px;padding-bottom:6px">
          <input type="checkbox" id="v55-flt-col" ${_filter.collapseClients ? "checked" : ""}/>
          <span>${esc(t("v55CollapseAll", "Fold clients on switches"))}</span>
        </label>
      </div>
    `;
    document.body.appendChild(pop);
    pop.querySelector("#v55-flt-x").addEventListener("click", () => pop.remove());
    pop.querySelector("#v55-flt-reset").addEventListener("click", () => {
      _filter = { ...NO_FILTER };
      change();
      pop.remove();
    });
    pop.querySelectorAll(".v55-preset-btn").forEach((b) => b.addEventListener("click", () => {
      _filter.preset = b.dataset.pre;
      pop.querySelectorAll(".v55-preset-btn").forEach((x) => x.classList.toggle("active", x === b));
      change();
    }));
    pop.querySelectorAll(".v55-cat-chk").forEach((chk) => chk.addEventListener("change", () => {
      _filter.hiddenCats = [...pop.querySelectorAll(".v55-cat-chk")].filter((x) => !x.checked).map((x) => x.value);
      change();
    }));
    pop.querySelector("#v55-flt-vlan").addEventListener("input", (e) => { _filter.vlan = e.target.value.trim(); change(); });
    pop.querySelector("#v55-flt-col").addEventListener("change", (e) => { _filter.collapseClients = e.target.checked; change(); });
  }

  function addStyles() {
    const st = document.createElement("style");
    st.id = "v55-styles";
    st.textContent = `
      .v55-filtered-out{display:none!important}
      .v55-collapse-pill{cursor:pointer;user-select:none}
      #v55-filter-pop{
        position:fixed;top:102px;left:50%;transform:translateX(-50%);z-index:9960;
        background:var(--panel,#111827);border:1px solid var(--border,#334155);
        border-radius:12px;padding:14px 16px;width:min(460px,94vw);
        box-shadow:0 20px 52px rgba(0,0,0,.6);font-size:12.5px;color:var(--text,#e2e8f0);
      }
      .v55-preset-btn{padding:4px 10px;border-radius:999px;border:1px solid var(--border);background:var(--surface);color:var(--text);font-size:11.5px;font-weight:600;cursor:pointer}
      .v55-preset-btn.active,.v55-preset-btn:hover{border-color:var(--accent,#38bdf8);color:var(--accent,#38bdf8)}
    `;
    document.head.appendChild(st);
  }

  function boot() {
    addStyles();
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn";
    btn.id = "v55-map-filter-btn";
    btn.addEventListener("click", openFilterPopover);
    document.getElementById("filter-room")?.insertAdjacentElement("afterend", btn);
    updateFilterButton();
    window.addEventListener("lanmap:langchange", updateFilterButton);
    // The map draws all its devices anew each time.
    const layer = document.getElementById("nodes-layer");
    let timer = 0;
    if (layer) new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(applyMapFilters, 60); }).observe(layer, { childList: true });
    setTimeout(applyMapFilters, 750);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
