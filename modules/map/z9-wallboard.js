/* Z9 Control Center — The wallboard: changes the view by itself on a big screen. With its bar, its settings and its address. */
(() => {
  "use strict";

  const { t, esc, copyText } = window.LanMapCore;

  // NOC Wallboard / TV Kiosk Auto-Rotate Mode (Full Polish)
  const WB_CFG_KEY = "lanmap_wallboard_cfg_v1";
  const WB_ALL_VIEWS = [
    { id: "tab-map", labelKey: "v54WbMap", fb: "Map" },
    { id: "tab-stats", labelKey: "v54WbStats", fb: "Stats" },
    { id: "tab-audit", labelKey: "v54WbAudit", fb: "Audit" },
    { id: "tab-rack", labelKey: "v54WbRack", fb: "Rack" },
    { id: "auto-mon", labelKey: "v55WbAutoTitle", fb: "Automation Monitor" },
    { id: "iso3d", labelKey: "v54WbIso3d", fb: "Isometric 3D" },
  ];
  let _wbTimer = null;
  let _wbClockTimer = null;
  let _wbBurnTimer = null;
  let _wbEscHandler = null;
  let _wbScrollRaf = 0;
  let _wbScrollDelay = 0;

  function stopWbAutoScroll() {
    if (_wbScrollDelay) { clearTimeout(_wbScrollDelay); _wbScrollDelay = 0; }
    if (_wbScrollRaf) { cancelAnimationFrame(_wbScrollRaf); _wbScrollRaf = 0; }
  }

  function startWbAutoScroll(viewId, intervalSec, isPausedFn) {
    stopWbAutoScroll();
    const map = {
      "tab-rack": "rack-view",
      "tab-stats": "stats-view",
      "tab-audit": "audit-view",
      "tab-flows": "flows-view",
    };
    const cid = map[viewId];
    if (!cid) return;
    const el = document.getElementById(cid);
    if (!el) return;
    el.scrollTop = 0;
    let userInterrupted = false;
    const onUserScroll = () => { userInterrupted = true; };
    el.addEventListener("wheel", onUserScroll, { passive: true, once: true });
    el.addEventListener("touchstart", onUserScroll, { passive: true, once: true });

    _wbScrollDelay = setTimeout(() => {
      const maxScroll = Math.max(0, el.scrollHeight - el.clientHeight);
      if (maxScroll < 30 || userInterrupted) return;
      const holdTopMs = 2200;
      const holdBotMs = 2200;
      const scrollMs = Math.max(3500, (intervalSec * 1000) - holdTopMs - holdBotMs);
      let elapsed = 0;
      let lastTs = performance.now();
      const tick = (now) => {
        if (userInterrupted || !document.body.classList.contains("ln-wallboard-active")) {
          _wbScrollRaf = 0;
          return;
        }
        const dt = Math.min(100, now - lastTs);
        lastTs = now;
        if (!isPausedFn()) {
          elapsed += dt;
          if (elapsed > holdTopMs) {
            const p = Math.min(1, (elapsed - holdTopMs) / scrollMs);
            // Smooth ease-in-out
            const eased = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
            el.scrollTop = Math.round(eased * maxScroll);
          }
        }
        if (elapsed < holdTopMs + scrollMs + 200) {
          _wbScrollRaf = requestAnimationFrame(tick);
        } else {
          _wbScrollRaf = 0;
        }
      };
      _wbScrollRaf = requestAnimationFrame(tick);
    }, 900);
  }

  function loadWbCfg() {
    const def = { views: ["tab-map", "iso3d", "tab-stats", "tab-audit", "tab-rack"], intervalSec: 20, burnIn: true, site: "all", cycleSites: false };
    try {
      const saved = JSON.parse(localStorage.getItem(WB_CFG_KEY) || "null");
      if (saved && Array.isArray(saved.views) && saved.views.length) {
        const validIds = new Set(WB_ALL_VIEWS.map((v) => v.id));
        const filtered = saved.views.filter((v) => validIds.has(v));
        return { ...def, ...saved, views: filtered.length ? filtered : def.views, intervalSec: Math.max(5, Math.min(300, Number(saved.intervalSec) || 20)) };
      }
    } catch (_) {}
    return def;
  }

  function saveWbCfg(cfg) {
    try { localStorage.setItem(WB_CFG_KEY, JSON.stringify(cfg)); } catch (_) {}
  }

  function getWbSites() {
    const nodes = window.LanMapApp?.getData?.()?.nodes || [];
    return Array.from(new Set(nodes.map((n) => String(n.site || "").trim()).filter(Boolean))).sort();
  }

  function applyWbSite(siteVal) {
    const s = siteVal || "all";
    const fs = document.getElementById("filter-site");
    if (fs && fs.value !== s && [...fs.options].some((o) => o.value === s)) {
      fs.value = s;
      fs.dispatchEvent(new Event("change"));
    }
    const wbs = document.getElementById("wb-site-select");
    if (wbs && wbs.value !== s && [...wbs.options].some((o) => o.value === s)) wbs.value = s;
  }

  function markUnconfiguredWallboardCards() {
    const isWb = document.body.classList.contains("wallboard-mode") || document.body.classList.contains("ln-wallboard-active");
    const offWords = [t("notConfiguredLabel", "Not Configured"), t("v28DnsDisabled", "Disabled")].map((x) => x.toLowerCase());
    ["audit-grid", "stats-grid"].forEach((gid) => {
      const grid = document.getElementById(gid);
      if (!grid) return;
      grid.querySelectorAll(":scope > .stats-chart-card").forEach((card) => {
        if (!isWb) { card.classList.remove("wb-unconfigured-card"); return; }
        const badges = Array.from(card.querySelectorAll(".badge")).map((b) => (b.textContent || "").toLowerCase());
        const notCfgBadge = badges.some((txt) => offWords.some((w) => txt.includes(w)) || /0\/0|^0 (rules|entries)/.test(txt));
        const hasData = card.querySelectorAll("tbody tr, .event-row, .v24-power-stat, .stat-big, svg, canvas, .aimesh-jump").length > 0;
        const hasInputs = card.querySelectorAll("input, select, textarea").length > 0;
        const onlyHint = !hasData && card.querySelectorAll(".hint").length > 0 && card.querySelectorAll("table, pre").length === 0;
        const emptyHint = !hasData && (onlyHint || /(no .* recorded|not configured|configure .* in settings|click .* to|arm decoy|no .* yet|ei .* vielä|waiting for)/i.test(card.textContent || ""));
        const hide = notCfgBadge || emptyHint || (hasInputs && !hasData);
        card.classList.toggle("wb-unconfigured-card", hide);
      });
    });
  }

  window.addEventListener("lanmap:page-loaded", () => setTimeout(markUnconfiguredWallboardCards, 350));

  function activateWbView(viewId, siteVal) {
    if (siteVal) applyWbSite(siteVal);
    if (viewId !== "auto-mon") window.LanMapAutomationSlide?.close();
    if (viewId === "auto-mon") {
      window.LanMapRoomView.hide();
      window.LanMapAutomationSlide?.open();
      return;
    }
    if (viewId === "iso3d") {
      window.LanMapRoomView.show({ site: siteVal || "all" });
      return;
    }
    window.LanMapRoomView.hide();
    document.getElementById(viewId)?.click();
    if (viewId === "tab-audit" || viewId === "tab-stats") setTimeout(markUnconfiguredWallboardCards, 350);
  }

  function toggleWallboardMode(forceStart = false) {
    const isActive = Boolean(_wbTimer || document.getElementById("v42-wb-hud"));
    if (isActive && !forceStart) {
      if (_wbTimer) clearInterval(_wbTimer);
      if (_wbClockTimer) clearInterval(_wbClockTimer);
      if (_wbBurnTimer) clearInterval(_wbBurnTimer);
      _wbTimer = _wbClockTimer = _wbBurnTimer = null;
      stopWbAutoScroll();
      if (_wbEscHandler) { document.removeEventListener("keydown", _wbEscHandler); _wbEscHandler = null; }
      window.LanMapRoomView.hide();
      window.LanMapAutomationSlide?.close();
      document.getElementById("v42-wb-hud")?.remove();
      document.getElementById("v42-wb-prefs")?.remove();
      document.body.classList.remove("ln-wallboard-active");
      try { if (document.fullscreenElement) document.exitFullscreen(); } catch (_) {}
      return;
    }
    if (isActive) return;

    if (!document.getElementById("v42-wb-kiosk-css")) {
      const st = document.createElement("style");
      st.id = "v42-wb-kiosk-css";
      st.textContent = "body.ln-wallboard-active #wallboard-bar{display:none!important}";
      document.head.appendChild(st);
    }

    const cfg = loadWbCfg();
    const qs = new URLSearchParams(window.location.search);
    if (qs.get("interval")) cfg.intervalSec = Math.max(5, Math.min(300, Number(qs.get("interval")) || cfg.intervalSec));
    if (qs.get("site")) cfg.site = qs.get("site");
    if (qs.get("views")) {
      const qv = qs.get("views").split(",").map((s) => s.trim()).filter((v) => WB_ALL_VIEWS.some((x) => x.id === v));
      if (qv.length) cfg.views = qv;
    }

    try { document.documentElement.requestFullscreen?.()?.catch(() => {}); } catch (_) {}
    document.body.classList.add("ln-wallboard-active");

    let idx = 0;
    let paused = false;
    let countdown = cfg.intervalSec;
    const allSites = getWbSites();

    const hud = document.createElement("div");
    hud.id = "v42-wb-hud";
    hud.style.cssText = [
      "position:fixed;bottom:14px;left:50%;transform:translateX(-50%);z-index:9995;",
      "background:var(--panel,#0f172a);border:1px solid var(--accent,#38bdf8);color:var(--text,#e2e8f0);",
      "padding:7px 14px;border-radius:999px;font-size:12px;display:flex;gap:10px;align-items:center;",
      "flex-wrap:wrap;max-width:94vw;box-shadow:0 12px 32px rgba(0,0,0,.45);transition:transform .6s ease",
    ].join("");
    const siteSelectHtml = allSites.length > 0
      ? `<select id="v42-wb-site" class="btn xs" style="max-width:130px;padding:3px 8px;background:var(--surface,#1e293b);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);border-radius:6px"><option value="all">${esc(t("v54WbSiteAll", "All Sites"))}</option>${allSites.map((s) => `<option value="${esc(s)}" ${cfg.site === s ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>`
      : "";
    hud.innerHTML = `
      <span style="font-weight:700;color:var(--accent,#38bdf8);display:inline-flex;align-items:center">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("monitor", 15) : ""}${esc(t("v54WbTitle", "NOC Wallboard"))}</span>
      ${siteSelectHtml}
      <span id="v42-wb-view" class="badge" style="font-weight:600"></span>
      <span id="v42-wb-health" style="font-size:11.5px;color:var(--muted)"></span>
      <span id="v42-wb-clock" style="font-family:ui-monospace,Consolas,monospace;font-weight:700;font-size:12px"></span>
      <span style="display:inline-flex;gap:4px;align-items:center">
        <button type="button" class="btn xs" id="v42-wb-prev" title="${esc(t("v54WbPrev", "Previous View"))}">◀</button>
        <button type="button" class="btn xs" id="v42-wb-pause" title="${esc(t("v54WbPause", "Pause / Resume"))}">⏸</button>
        <button type="button" class="btn xs" id="v42-wb-next" title="${esc(t("v54WbNext", "Next View"))}">▶</button>
        <button type="button" class="btn xs" id="v42-wb-cfg" title="${esc(t("v54WbSettings", "Wallboard Presets"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("settings", 14, true) : "⚙"}</button>
        <button type="button" class="btn xs" id="v42-wb-link" title="${esc(t("v54WbCopyLink", "Copy Kiosk URL"))}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("link", 14, true) : "🔗"}</button>
        <button type="button" class="btn xs" id="v42-wb-help" title="${esc(t("v90HelpWbBtn", "Help"))}" style="font-weight:800;color:var(--accent,#38bdf8)">?</button>
        <button type="button" class="btn xs danger" id="v42-wb-stop">✕ ${esc(t("v54WbExit", "Exit"))}</button>
      </span>
    `;
    document.body.appendChild(hud);
    hud.querySelector("#v42-wb-help")?.addEventListener("click", () => window.LanMapOpenContextHelp?.());

    const updateHudStatus = () => {
      const curId = cfg.views[idx % cfg.views.length] || "tab-map";
      const meta = WB_ALL_VIEWS.find((v) => v.id === curId);
      const vEl = hud.querySelector("#v42-wb-view");
      if (vEl) vEl.textContent = `${meta ? t(meta.labelKey, meta.fb) : curId} · ${paused ? "⏸" : `${countdown}s`}`;
      const cEl = hud.querySelector("#v42-wb-clock");
      if (cEl) {
        const lang = window.LanMapI18n?.getLang?.() || undefined;
        cEl.textContent = new Date().toLocaleTimeString(lang ? [lang] : [], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      }
      const hEl = hud.querySelector("#v42-wb-health");
      if (hEl) {
        const allNodes = window.LanMapApp?.getData?.()?.nodes || [];
        const nodes = cfg.site && cfg.site !== "all" ? allNodes.filter((n) => String(n.site || "").trim() === cfg.site) : allNodes;
        const up = nodes.filter((n) => n.online === true).length;
        const critDown = nodes.filter((n) => n.critical && n.online === false).length;
        hEl.innerHTML = critDown > 0
          ? `<span style="color:#ef4444;font-weight:700">⚠ ${critDown} ${esc(t("v54WbCritDown", "critical offline"))}</span> · ${up}/${nodes.length}`
          : `<span style="color:#22c55e">●</span> ${up}/${nodes.length} ${esc(t("onlineWord", "online"))}`;
      }
    };

    const stepView = (delta) => {
      const nextIdx = (idx + delta + cfg.views.length) % cfg.views.length;
      if (cfg.cycleSites && allSites.length > 1 && delta > 0 && nextIdx === 0) {
        cfg.site = allSites[(allSites.indexOf(cfg.site) + 1) % allSites.length];
        const sel = hud.querySelector("#v42-wb-site");
        if (sel) sel.value = cfg.site;
      }
      idx = nextIdx;
      countdown = cfg.intervalSec;
      activateWbView(cfg.views[idx], cfg.site);
      startWbAutoScroll(cfg.views[idx], cfg.intervalSec, () => paused);
      updateHudStatus();
    };

    hud.querySelector("#v42-wb-site")?.addEventListener("change", (ev) => {
      cfg.site = ev.target.value || "all";
      saveWbCfg(cfg);
      activateWbView(cfg.views[idx % cfg.views.length], cfg.site);
      updateHudStatus();
    });
    hud.querySelector("#v42-wb-prev")?.addEventListener("click", () => stepView(-1));
    hud.querySelector("#v42-wb-next")?.addEventListener("click", () => stepView(1));
    hud.querySelector("#v42-wb-pause")?.addEventListener("click", (ev) => {
      paused = !paused;
      ev.currentTarget.textContent = paused ? "▶" : "⏸";
      updateHudStatus();
    });
    hud.querySelector("#v42-wb-stop")?.addEventListener("click", () => toggleWallboardMode(false));
    hud.querySelector("#v42-wb-link")?.addEventListener("click", () => {
      const siteQ = cfg.site && cfg.site !== "all" ? `&site=${encodeURIComponent(cfg.site)}` : "";
      const u = `${window.location.origin}${window.location.pathname}?wallboard=1&interval=${cfg.intervalSec}&views=${encodeURIComponent(cfg.views.join(","))}${siteQ}`;
      copyText(u);
    });
    hud.querySelector("#v42-wb-cfg")?.addEventListener("click", () => {
      const existing = document.getElementById("v42-wb-prefs");
      if (existing) { existing.remove(); return; }
      const pop = document.createElement("div");
      pop.id = "v42-wb-prefs";
      pop.style.cssText = "position:fixed;bottom:62px;left:50%;transform:translateX(-50%);z-index:9996;background:var(--panel,#0f172a);border:1px solid var(--border,#334155);color:var(--text,#e2e8f0);padding:12px 14px;border-radius:12px;min-width:280px;box-shadow:0 16px 40px rgba(0,0,0,.55);font-size:12px";
      pop.innerHTML = `
        <div style="font-weight:700;margin-bottom:8px;display:flex;align-items:center;gap:6px;color:var(--text,#e2e8f0)">
          <span style="color:var(--accent,#38bdf8);display:inline-flex">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("settings", 15, true) : "⚙"}</span>
          <span>${esc(t("v54WbSettings", "Wallboard Presets"))}</span>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px">
          ${WB_ALL_VIEWS.map((v) => `<label class="check-row" style="display:flex;align-items:center;gap:8px;cursor:pointer;color:var(--text,#e2e8f0)"><input type="checkbox" class="wb-v-chk" value="${v.id}" ${cfg.views.includes(v.id) ? "checked" : ""} style="accent-color:var(--accent,#38bdf8)"/><span>${esc(t(v.labelKey, v.fb))}</span></label>`).join("")}
        </div>
        ${allSites.length > 1 ? `<label class="check-row" style="display:flex;align-items:center;gap:8px;margin-bottom:10px;cursor:pointer;color:var(--text,#e2e8f0)"><input type="checkbox" id="wb-cycle-sites" ${cfg.cycleSites ? "checked" : ""} style="accent-color:var(--accent,#38bdf8)"/><span>${esc(t("v54WbCycleSites", "Auto-cycle Sites"))}</span></label>` : ""}
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px">
          <span style="color:var(--text,#e2e8f0)">${esc(t("v54WbInterval", "Rotate every (sec)"))}</span>
          <select id="wb-int-sel" style="width:92px;padding:4px 8px;border-radius:6px;background:var(--surface,#1e293b);color:var(--text,#e2e8f0);border:1px solid var(--border,#334155);font-size:12px">
            ${[10, 15, 20, 30, 45, 60].map((s) => `<option value="${s}" ${cfg.intervalSec === s ? "selected" : ""}>${s}s</option>`).join("")}
          </select>
        </div>
        <div style="display:flex;justify-content:flex-end;gap:6px">
          <button type="button" class="btn xs primary" id="wb-prefs-save">${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      `;
      document.body.appendChild(pop);
      pop.querySelector("#wb-prefs-save")?.addEventListener("click", () => {
        const chosen = Array.from(pop.querySelectorAll(".wb-v-chk:checked")).map((c) => c.value);
        if (chosen.length) cfg.views = chosen;
        cfg.intervalSec = Number(pop.querySelector("#wb-int-sel")?.value || 20);
        const csEl = pop.querySelector("#wb-cycle-sites");
        if (csEl) cfg.cycleSites = Boolean(csEl.checked);
        countdown = cfg.intervalSec;
        idx = 0;
        saveWbCfg(cfg);
        pop.remove();
        activateWbView(cfg.views[0], cfg.site);
        startWbAutoScroll(cfg.views[0], cfg.intervalSec, () => paused);
        updateHudStatus();
      });
    });

    _wbEscHandler = (e) => { if (e.key === "Escape") toggleWallboardMode(false); };
    document.addEventListener("keydown", _wbEscHandler);

    activateWbView(cfg.views[0], cfg.site);
    startWbAutoScroll(cfg.views[0], cfg.intervalSec, () => paused);
    updateHudStatus();
    _wbClockTimer = setInterval(() => {
      if (!paused) {
        countdown -= 1;
        if (countdown <= 0) stepView(1);
      }
      updateHudStatus();
    }, 1000);
    _wbTimer = _wbClockTimer;

    // Subtle OLED burn-in pixel shift every 60s
    let shiftIdx = 0;
    const shifts = [[0, 0], [2, -1], [-2, 1], [1, 2], [-1, -2]];
    _wbBurnTimer = setInterval(() => {
      shiftIdx = (shiftIdx + 1) % shifts.length;
      const [dx, dy] = shifts[shiftIdx];
      hud.style.transform = `translate(calc(-50% + ${dx}px), ${dy}px)`;
    }, 60000);
  }

  function mountKioskSettingsPanel() {
    const card = document.getElementById("settings-wan-wallboard-card");
    if (!card) return;
    let box = document.getElementById("v42-kiosk-settings-box");
    if (!box) {
      box = document.createElement("div");
      box.id = "v42-kiosk-settings-box";
      box.style.cssText = "margin-top:12px;padding-top:12px;border-top:1px solid var(--border,#334155)";
      const saveRow = card.querySelector("#btn-save-integrations")?.parentElement;
      if (saveRow) card.insertBefore(box, saveRow);
      else card.appendChild(box);
    }
    if (box.contains(document.activeElement)) return;
    const cfg = loadWbCfg();
    const sites = getWbSites();
    box.innerHTML = `
      <h3 style="font-weight:700;font-size:13px;margin:0 0 6px;display:flex;align-items:center;gap:6px">
        ${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("monitor", 15) : ""}
        <span>${esc(t("v54WbSettings", "Wallboard Presets"))} (Kiosk TV)</span>
      </h3>
      <div style="display:flex;flex-wrap:wrap;gap:10px 16px;margin-bottom:10px">
        ${WB_ALL_VIEWS.map((v) => `<label class="check-row" style="font-size:12.5px"><input type="checkbox" class="v42-set-wb-chk" value="${v.id}" ${cfg.views.includes(v.id) ? "checked" : ""}/> ${esc(t(v.labelKey, v.fb))}</label>`).join("")}
      </div>
      <div class="row-2" style="margin-bottom:8px">
        <div class="field">
          <label>${esc(t("v54WbInterval", "Rotate every (sec)"))}</label>
          <select id="v42-set-wb-int">
            ${[10, 15, 20, 30, 45, 60].map((s) => `<option value="${s}" ${cfg.intervalSec === s ? "selected" : ""}>${s}s</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <label>${esc(t("v50IsoSiteTip", "Filter by Site"))}</label>
          <select id="v42-set-wb-site">
            <option value="all">${esc(t("v54WbSiteAll", "All Sites"))}</option>
            ${sites.map((s) => `<option value="${esc(s)}" ${cfg.site === s ? "selected" : ""}>${esc(s)}</option>`).join("")}
          </select>
        </div>
      </div>
      ${sites.length > 1 ? `<label class="check-row" style="margin-bottom:10px;font-size:12.5px"><input type="checkbox" id="v42-set-wb-cycle-sites" ${cfg.cycleSites ? "checked" : ""}/> ${esc(t("v54WbCycleSites", "Auto-cycle Sites"))}</label>` : ""}
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <button type="button" class="btn xs primary" id="v42-set-wb-launch">📺 ${esc(t("v54WbTitle", "NOC Wallboard"))}</button>
        <button type="button" class="btn xs" id="v42-set-wb-copy">🔗 ${esc(t("v54WbCopyLink", "Copy Kiosk URL"))}</button>
      </div>
    `;
    const persist = () => {
      const c = loadWbCfg();
      const chosen = Array.from(box.querySelectorAll(".v42-set-wb-chk:checked")).map((el) => el.value);
      if (chosen.length) c.views = chosen;
      c.intervalSec = Number(box.querySelector("#v42-set-wb-int")?.value || 20);
      c.site = box.querySelector("#v42-set-wb-site")?.value || "all";
      const cs = box.querySelector("#v42-set-wb-cycle-sites");
      if (cs) c.cycleSites = Boolean(cs.checked);
      saveWbCfg(c);
    };
    box.querySelectorAll("input, select").forEach((el) => el.addEventListener("change", persist));
    box.querySelector("#v42-set-wb-launch")?.addEventListener("click", () => { persist(); toggleWallboardMode(true); });
    box.querySelector("#v42-set-wb-copy")?.addEventListener("click", () => {
      persist();
      const c = loadWbCfg();
      const siteQ = c.site && c.site !== "all" ? `&site=${encodeURIComponent(c.site)}` : "";
      const u = `${window.location.origin}${window.location.pathname}?wallboard=1&interval=${c.intervalSec}&views=${encodeURIComponent(c.views.join(","))}${siteQ}`;
      copyText(u);
    });
  }

  // Auto-launch Wallboard Kiosk if ?wallboard=1 is in URL
  if (new URLSearchParams(window.location.search).get("wallboard") === "1") {
    setTimeout(() => toggleWallboardMode(true), 1200);
  }

  window.LanMapWallboard = { toggle: toggleWallboardMode };

  function boot() {
    setTimeout(mountKioskSettingsPanel, 600);
    for (const id of ["tab-stats", "tab-audit"]) document.getElementById(id)?.addEventListener("click", () => setTimeout(markUnconfiguredWallboardCards, 350));
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(mountKioskSettingsPanel, 250));
    new MutationObserver(() => markUnconfiguredWallboardCards()).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    window.addEventListener("lanmap:langchange", mountKioskSettingsPanel);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  window.LanMapHelp.registerTopic("wallboard", "v90HelpTWallboard", "Wallboard", [["v54HelpWb1", "Use the Site and Slide dropdowns in the bottom bar to switch locations or jump to Map, 2.5D Rooms, Stats, Audit, Rack, IPAM, or 3D Flyby."], ["v54HelpWb2", "Click Kiosk TV for full-screen auto-rotation with live clock, burn-in shift, tall-view auto-scroll, and customizable slide presets."], ["v54HelpWb3", "Bookmark kiosk URLs like #wallboard&site=HQ, #wallboard&kiosk=1, or ?wallboard=1&interval=20 — press Esc anytime to exit."]]);
})();
