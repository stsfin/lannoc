/* Z9 Control Center — The Campus tab: sites, their buildings and floors, and the links between them. With its card in Settings. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, toast, fetchOk, authHeaders, newSettingsCard, keepCard } = window.LanMapCore;

  const CAMPUS_MODE_KEY = "lanmap_campus_mode_v1";
  let _sub = "sites"; // "sites" | "risers"

  const isOn = () => { try { return localStorage.getItem(CAMPUS_MODE_KEY) === "1"; } catch (_) { return false; } };

  function setOn(on) {
    try { localStorage.setItem(CAMPUS_MODE_KEY, on ? "1" : "0"); } catch (_) {}
    syncTab();
  }

  function syncTab() {
    let tabBtn = document.getElementById("tab-campus");
    if (!isOn()) {
      tabBtn?.classList.add("hidden");
      return;
    }
    if (!tabBtn) {
      tabBtn = document.createElement("button");
      tabBtn.type = "button";
      tabBtn.className = "tab-btn";
      tabBtn.id = "tab-campus";
      document.getElementById("tab-rack")?.insertAdjacentElement("afterend", tabBtn);
      tabBtn.addEventListener("click", () => window.LanMapApp.switchTab("campus"));
      const view = document.createElement("div");
      view.id = "campus-view";
      view.className = "hidden";
      view.style.cssText = "padding:16px 20px 42px;overflow:auto;height:calc(100vh - 54px);box-sizing:border-box;background:var(--bg)";
      document.getElementById("tools-view")?.insertAdjacentElement("afterend", view);
    }
    tabBtn.classList.remove("hidden");
    tabBtn.innerHTML = `${ico("building", 15)}${esc(t("v56CampusTab", "Campus"))}`;
  }

  const onlineState = (n) => window.LanMapApp.getNodeOnlineState(n);
  const text = (v) => String(v || "").trim();
  // Checked devices that answer, of all: a device that was never checked is not counted as online.
  const count = (nodes) => ({ total: nodes.length, up: nodes.filter((n) => onlineState(n) === true).length, down: nodes.filter((n) => onlineState(n) === false).length });

  // Shows a site, or one of its floors, on the map.
  function openOnMap(site, floorKey) {
    const fs = document.getElementById("filter-site");
    if (fs) {
      fs.value = [...fs.options].some((o) => o.value === site) ? site : "all";
      fs.dispatchEvent(new Event("change"));
    }
    window.LanMapApp.switchTab("map");
    window.LanMapApp.setFloorFilter(floorKey || "all");
  }

  function sitesHtml(nodes, lines) {
    const sites = new Map();
    nodes.forEach((n) => {
      const site = text(n.site), building = text(n.building), floor = text(n.floor);
      if (!sites.has(site)) sites.set(site, new Map());
      const buildings = sites.get(site);
      if (!buildings.has(building)) buildings.set(building, new Map());
      const floors = buildings.get(building);
      if (!floors.has(floor)) floors.set(floor, []);
      floors.get(floor).push(n);
    });
    const lineBadge = (i) => {
      const state = i.online == null ? t("notCheckedYet", "Not checked yet") : !i.online ? t("v56OfflineLbl", "Offline") : i.latencyMs == null ? t("v56OnlineLbl", "Online") : `${i.latencyMs} ms`;
      return `<span class="badge" style="font-size:10.5px;border-color:${i.online == null ? "var(--border)" : i.online ? "var(--green)" : "var(--red)"}">${esc(i.name)} · ${esc(state)}</span>`;
    };
    const floorButton = (site, floor, arr) => {
      const { total, up, down } = count(arr);
      return `<button type="button" class="btn xs v56-drill-fl" data-site="${esc(site)}" data-fk="${esc(window.LanMapApp.getNodeFloorKey(arr[0]))}" style="display:inline-flex;align-items:center;gap:5px">${esc(floor || t("floorNone", "No floor"))} <span class="badge" style="font-size:10px;background:${down ? "rgba(239,68,68,.2)" : "rgba(34,197,94,.16)"};color:${down ? "var(--red)" : "var(--green)"}">${up}/${total}</span></button>`;
    };
    return `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(min(360px,100%),1fr));gap:14px">
      ${[...sites].map(([site, buildings]) => {
        const all = count([...buildings.values()].flatMap((f) => [...f.values()].flat()));
        const badges = lines.filter((i) => !i.site || i.site === site).map(lineBadge).join(" ");
        const name = site || t("siteNone", "No site");
        return `<div class="settings-card" style="margin:0">
          <div class="settings-card-head">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("globe", 15)}${esc(name)}</h3>
            <span class="badge ${all.down ? "" : "ok"}">${all.up}/${all.total} ${esc(t("onlineWord", "online"))}</span>
          </div>
          ${badges ? `<div style="display:flex;flex-wrap:wrap;gap:5px;margin-bottom:6px">${badges}</div>` : ""}
          ${[...buildings].map(([building, floors]) => `<div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);margin-top:6px">
            <div style="font-weight:700;font-size:12px;margin-bottom:6px;display:flex;align-items:center;gap:5px">${ico("building", 13)}${esc(building || name)}</div>
            <div style="display:flex;flex-wrap:wrap;gap:6px">${[...floors].map(([floor, arr]) => floorButton(site, floor, arr)).join(" ")}</div>
          </div>`).join("")}
          <div style="display:flex;gap:6px;margin-top:10px">
            <button type="button" class="btn xs primary v56-drill-site" data-site="${esc(site)}">${ico("map", 13)}${esc(t("v56OpenSiteMap", "Open Site on Map"))}</button>
          </div>
        </div>`;
      }).join("")}
    </div>`;
  }

  function linksHtml(nodes, links, risers) {
    const byId = new Map(nodes.map((n) => [String(n.id), n]));
    const ends = (lk) => [byId.get(String(lk.from || "")), byId.get(String(lk.to || ""))];
    const differs = (a, b) => ["site", "building", "floor"].some((k) => text(a[k]) && text(b[k]) && text(a[k]) !== text(b[k]));
    const trunks = links.filter((lk) => {
      const [a, b] = ends(lk);
      return a && b && (differs(a, b) || ["vpn", "s2s-vpn", "optical"].includes(lk.type));
    });
    const place = (n) => [n.site, n.building, n.floor].map(text).filter(Boolean).join(" · ");
    const end = (n) => `<span><b>${esc(n.label || n.id)}</b> <span class="hint">${esc(place(n))}</span></span>`;
    const trunkRows = trunks.map((lk) => {
      const [a, b] = ends(lk);
      return `<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);font-size:12px">
        ${end(a)}<span class="badge">${esc([lk.type, lk.speed].filter(Boolean).join(" ") || "—")}</span>${end(b)}
      </div>`;
    }).join("");
    const riserRows = risers.map((r) => `<div style="padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface);font-size:12px"><b>${esc(r.label || `${r.fromLabel} ↔ ${r.toLabel}`)}</b>: ${esc(r.fromFloor || "?")} → ${esc(r.toFloor || "?")} <span class="hint">${esc(r.medium)}</span></div>`).join("");
    return `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(360px,100%),1fr));gap:14px">
        <div class="settings-card" style="margin:0">
          <div class="settings-card-head">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("link", 15)}${esc(t("v56TrunksTitle", "Inter-Floor & Inter-Site Trunks"))} <span class="badge">${trunks.length}</span></h3>
            <button type="button" class="btn xs" id="v56-open-rack">${ico("server", 13)}${esc(t("v56BtnOpenRack", "Open Rack"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">${trunkRows || `<div class="hint">${esc(t("v56NoTrunks", "No inter-floor or inter-site trunks detected yet."))}</div>`}</div>
        </div>
        <div class="settings-card" style="margin:0">
          <div class="settings-card-head">
            <h3 style="margin:0;display:inline-flex;align-items:center">${ico("layers", 15)}${esc(t("v43RisersTitle", "Multi-Floor & Building Risers"))} <span class="badge">${risers.length}</span></h3>
            <button type="button" class="btn xs primary" id="v56-edit-risers">${ico("edit", 13)}${esc(t("v56ManageRisers", "Manage Risers"))}</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">${riserRows || `<div class="hint">${esc(t("v56NoRisers", "No manual vertical risers defined yet. Click Manage Risers to link floors or buildings."))}</div>`}</div>
        </div>
      </div>
    `;
  }

  async function render() {
    const view = document.getElementById("campus-view");
    if (!view || view.classList.contains("hidden")) return;
    const { nodes = [], links = [] } = window.LanMapApp.getData?.() || {};
    const load = (url) => fetchOk(url, { headers: authHeaders() }).catch((e) => { toast(trMsg(e.message), "err"); return {}; });
    const [mw, rs] = await Promise.all([load("/api/v55/multi-wan"), load("/api/v43/risers")]);
    const lines = mw.config?.enabled ? mw.config.isps : [];
    const pill = (id, icon, name) => `<button type="button" class="v41-pill ${_sub === id ? "active" : ""}" data-csub="${id}">${ico(icon, 14)}${esc(name)}</button>`;
    view.innerHTML = `
      <div style="max-width:1380px;margin:0 auto">
        <div class="v41-bar" style="margin-bottom:14px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          ${pill("sites", "building", t("v56CampusSites", "Sites & Buildings"))}
          ${pill("risers", "layers", t("v56CampusRisers", "Risers, Cableways & Trunks"))}
        </div>
        ${_sub === "sites" ? sitesHtml(nodes, lines) : linksHtml(nodes, links, rs.risers || [])}
      </div>
    `;
    view.querySelectorAll("[data-csub]").forEach((b) => b.addEventListener("click", () => { _sub = b.dataset.csub; render(); }));
    view.querySelector("#v56-edit-risers")?.addEventListener("click", () => window.LanMapRisers.open());
    view.querySelector("#v56-open-rack")?.addEventListener("click", () => document.getElementById("tab-rack")?.click());
    view.querySelectorAll(".v56-drill-site, .v56-drill-fl").forEach((b) => b.addEventListener("click", () => openOnMap(b.dataset.site, b.dataset.fk)));
  }

  function mountCard() {
    const card = newSettingsCard("v56-campus-mode-card", "customization");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="align-items:center;gap:12px">
        <h3 style="margin:0;display:inline-flex;align-items:center;flex:1;min-width:0">${ico("building", 16)}${esc(t("v56CampusModeTitle", "Enterprise / Campus Physical View"))}</h3>
        <label class="check-row" style="flex:0 0 auto;white-space:nowrap"><input type="checkbox" id="v56-campus-en" ${isOn() ? "checked" : ""}/> ${esc(t("v53PlugEnable", "Enable"))}</label>
      </div>
      <p class="hint" style="margin:0">${esc(t("v56CampusModeHint", "Unlocks a dedicated Campus tab unifying Multi-Site & Building hierarchy, Dual-ISP status per site, vertical floor risers, and inter-building fiber/VPN trunks."))}</p>
      <div style="margin-top:8px;padding-top:8px;border-top:1px solid var(--border);display:flex;align-items:center;justify-content:space-between;gap:12px">
        <div style="flex:1;min-width:0">
          <strong style="font-size:12.5px">${esc(t("v57SidebarNavTitle", "Collapsible Left Sidebar Navigation"))}</strong>
          <div class="hint" style="margin:2px 0 0">${esc(t("v57SidebarNavHint", "Docks the top-level tabs into a sleek collapsible vertical rail on the left (and mobile drawer on narrow screens) to give the Topology Map maximum vertical space."))}</div>
        </div>
        <label class="check-row" style="flex:0 0 auto;white-space:nowrap"><input type="checkbox" id="v57-sidebar-en" ${window.LanMapUI?.isSidebarNavEnabled?.() ? "checked" : ""}/> ${esc(t("v53PlugEnable", "Enable"))}</label>
      </div>
    `;
    card.querySelector("#v56-campus-en")?.addEventListener("change", (ev) => {
      setOn(ev.target.checked);
    });
    card.querySelector("#v57-sidebar-en")?.addEventListener("change", (ev) => {
      window.LanMapUI?.setSidebarNavEnabled?.(Boolean(ev.target.checked));
    });
  }

  function boot() {
    syncTab();
    window.addEventListener("lanmap:tab", render);
    window.addEventListener("lanmap:langchange", () => { syncTab(); render(); });
    window.addEventListener("lanmap:map-loaded", render);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
  keepCard(mountCard);

  window.LanMapHelp.registerTopic("campus", "v90HelpTCampus", "Campus", [["v58HelpCampus1", "Browse Sites, Buildings, and Floors with Dual-ISP WAN status badges and click any floor to jump straight to its architectural blueprint on the LAN Map."], ["v58HelpCampus2", "Switch to Risers, Cableways & Trunks to inspect inter-floor fiber links and vertical risers."]]);
})();
