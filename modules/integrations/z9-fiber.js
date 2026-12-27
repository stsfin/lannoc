/* Z9 Control Center v3.2.0 — Fiber ONT, Inteno IOPSYS & Google/Nest Wifi Integration */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const FIBER_SVG = `<svg viewBox="0 0 24 24" width="16" height="16" style="vertical-align:-3px"><rect x="2" y="2" width="20" height="20" rx="5" fill="#0F172A" stroke="#38BDF8" stroke-width="1.5"/><path d="M5 15c3-6 5-6 7 0s4 6 7 0" fill="none" stroke="#38BDF8" stroke-width="2" stroke-linecap="round"/><circle cx="12" cy="7.5" r="2" fill="#34D399"/></svg>`;

  const { fetchJson, authHeaders: adminHeaders, errorText, addMapNode } = window.LanMapCore;

  // The state of the line: Z9 says up or down only when the device does.
  function lineState(d) {
    const word = d.linkUp === true ? t("svcUpWord", "up") : d.linkUp === false ? t("svcDownWord", "down") : t("v69StUnknown", "Unknown");
    return d.ponState ? `${word} (${d.ponState})` : word;
  }

  function fmtUptime(sec) {
    const s = Number(sec) || 0;
    if (s <= 0) return "";
    const d = Math.floor(s / 86400);
    const h = Math.floor((s % 86400) / 3600);
    const m = Math.floor((s % 3600) / 60);
    return d > 0 ? `${d}d ${h}h` : (h > 0 ? `${h}h ${m}m` : `${m}m`);
  }

  let _lastConfig = null;
  let _lastData = null;

  const MODELS = [
    ["auto", "Auto-Detect (ONT / IOPSYS / Google Wifi)"],
    ["inteno_eg300ac", "Inteno EG300AC (IOPSYS /ubus)"],
    ["inteno_eg400ac", "Inteno EG400AC (IOPSYS /ubus)"],
    ["inteno_fg101", "Inteno FG101 (Fiber ONT)"],
    ["huawei_hn8012ts", "Huawei OptiXstar HN8012Ts-20 (XGS-PON)"],
    ["huawei_hg8012hv6", "Huawei OptiXstar HG8012Hv6 (GPON)"],
    ["genexis_xgs2120", "Genexis FiberTwist FT-XGS2120 (XGS-PON)"],
    ["alcatel_nokia", "Alcatel-Lucent / Nokia ONT (GPON / XGS-PON)"],
    ["google_wifi", "Google Wifi / Nest Wifi (/api/v1/status)"],
    ["huawei_hilink", "Huawei 4G / 5G HiLink (B535 / B818 / CPE Pro)"],
    ["airlink_os", "Sierra Wireless AirLink OS (EX400 / RX55 / XR60-90)"],
    ["zyxel_ee3110", "Zyxel EE3110 / EE4600 / ZyOS DAL"],
    ["tplink_deco", "TP-Link Deco Mesh (BE85 / X60 / X20 / XE75)"],
    ["technicolor_docsis", "Technicolor CGA2121 / TC7230 (DOCSIS)"],
    ["arris_docsis", "ARRIS TG2492S / TG3442 (DOCSIS)"],
    ["telewell_vdsl", "Telewell EAV-510 (VDSL2 / Fiber)"],
    ["huawei_k572", "Huawei K572 / Wi-Fi 7 Mesh Router"],
  ];

  function renderSettingsHtml() {
    const cfg = _lastConfig || {};
    const curModel = cfg.model || "auto";
    const isCfg = Boolean(cfg.enabled || cfg.host);
    const opts = MODELS.map(([k, lbl]) => {
      const label = k === "auto" ? t("v37FiberAutoDetect", "Auto-Detect (ONT / IOPSYS / Google Wifi)") : lbl;
      return `<option value="${esc(k)}" ${curModel === k ? "selected" : ""}>${esc(label)}</option>`;
    }).join("");
    const portPh = cfg.https ? "443" : "80";
    const portVal = isCfg && cfg.port ? String(cfg.port) : "";
    const userVal = isCfg && cfg.user ? cfg.user : "";
    const snmpVal = isCfg && cfg.snmpCommunity && cfg.snmpCommunity !== "public" ? cfg.snmpCommunity : "";
    const active = Boolean(cfg.enabled);
    return `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>${FIBER_SVG} ${esc(t("v32FiberTitle", "Fiber ONT, Inteno IOPSYS & Google Wifi"))}</h2>
          <span class="badge ${active ? "ok" : ""}" id="v32-fib-badge">${esc(active ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
        <div style="display:flex;gap:6px;align-items:center">
          <button type="button" class="btn xs" id="v32-fib-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
          <button type="button" class="btn xs primary" id="v32-fib-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v32FiberHint", "Monitor Huawei OptiXstar (HN8012Ts-20 / HG8012Hv6), Genexis FT-XGS2120, Inteno (FG101 / EG300AC / EG400AC IOPSYS), Alcatel-Lucent / Nokia ONTs, and Google / Nest Wifi (local /api/v1/status — no password needed). Sagemcom F-266 VDSL2/DSL is also auto-supported in the Sagemcom card."))}</p>
      <label class="chk" style="margin:4px 0 8px">
        <input type="checkbox" id="v32-fib-enabled" ${cfg.enabled ? "checked" : ""} />
        <span>${esc(t("v32FiberEnable", "Enable Fiber ONT / Gateway Telemetry"))}</span>
      </label>
      <div class="v24-row">
        <select id="v32-fib-model" style="flex:1.4;min-width:210px">${opts}</select>
        <input id="v32-fib-host" type="text" placeholder="192.168.100.1 / 192.168.86.1" value="${esc(cfg.host || "")}" style="flex:1;min-width:140px" />
        <input id="v32-fib-port" type="number" min="1" max="65535" placeholder="${portPh}" value="${esc(portVal)}" style="width:74px" />
        <label class="chk" style="margin:0"><input type="checkbox" id="v32-fib-https" ${cfg.https ? "checked" : ""} /><span>HTTPS</span></label>
      </div>
      <div class="v24-row" style="margin-top:6px">
        <input id="v32-fib-user" type="text" placeholder="${esc(t("v32FiberUserPh", "Username (for Inteno IOPSYS)"))}" value="${esc(userVal)}" style="flex:1;min-width:130px" />
        <input id="v32-fib-pass" type="password" placeholder="${esc(cfg.hasPassword ? t("v32FiberPassSavedPh", "Password (saved — leave blank to keep)") : t("v32FiberPassPh", "Password (optional)"))}" style="flex:1;min-width:150px" />
        <input id="v32-fib-snmp" type="text" placeholder="${esc(t("v32FiberSnmpPh", "SNMP Community (public)"))}" value="${esc(snmpVal)}" style="flex:0.8;min-width:120px" />
      </div>
      <div class="hint" id="v32-fib-msg" style="margin-top:6px"></div>
    `;
  }

  function collectForm(card) {
    const useHttps = Boolean(card.querySelector("#v32-fib-https")?.checked);
    return {
      enabled: Boolean(card.querySelector("#v32-fib-enabled")?.checked),
      model: card.querySelector("#v32-fib-model")?.value || "auto",
      host: card.querySelector("#v32-fib-host")?.value?.trim() || "",
      port: Number(card.querySelector("#v32-fib-port")?.value) || null,
      https: useHttps,
      user: card.querySelector("#v32-fib-user")?.value?.trim() || "",
      password: card.querySelector("#v32-fib-pass")?.value?.trim() || "",
      snmpCommunity: card.querySelector("#v32-fib-snmp")?.value?.trim() || "",
    };
  }

  function mountSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v32-fiber-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v32-fiber-card";
      card.dataset.v26Cat = "network";
      grid.appendChild(card);
    }
    card.innerHTML = renderSettingsHtml();

    card.querySelector("#v32-fib-https")?.addEventListener("change", (ev) => {
      const portEl = card.querySelector("#v32-fib-port");
      if (!portEl) return;
      const isHttps = Boolean(ev.target.checked);
      portEl.placeholder = isHttps ? "443" : "80";
      if (portEl.value === "80" && isHttps) portEl.value = "443";
      else if (portEl.value === "443" && !isHttps) portEl.value = "80";
    });

    card.querySelector("#v32-fib-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v32-fib-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v32/fiber/test", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify(collectForm(card)),
        });
        const extra = [];
        if (res.linkUp != null || res.ponState) extra.push(lineState(res));
        if (res.rxDbm != null) extra.push(`Rx ${res.rxDbm} dBm`);
        if (res.txDbm != null) extra.push(`Tx ${res.txDbm} dBm`);
        if (res.signalDbm != null) extra.push(`RSRP ${res.signalDbm} dBm`);
        if (msg) msg.textContent = `✅ ${res.model || "ONT"} (${res.protocol || ""})${extra.length ? " · " + extra.join(" · ") : ""}`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });

    card.querySelector("#v32-fib-save")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v32-fib-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v32/fiber/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify(collectForm(card)),
        });
        _lastConfig = res.config || _lastConfig;
        if (card.querySelector("#v32-fib-pass")) card.querySelector("#v32-fib-pass").value = "";
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
        refreshStats();
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
  }

  function addFiberToMap() {
    const data = _lastData;
    const app = window.LanMapApp;
    const topo = app?.getData?.() || window.topologyData;
    if (!data || !topo || !Array.isArray(topo.nodes)) return;
    const host = data.host || "";
    const existing = topo.nodes.find((n) => (host && (n.ip === host || (n.ips || []).includes(host))) || n.id === "fiber-ont-gw");
    if (existing) {
      window.LanMapUI.alert(t("v32FiberAlreadyOnMap", "This Fiber ONT / Gateway is already on your Topology Map."));
      return;
    }
    const key = String(data.modelKey || "").toLowerCase();
    const icon = [["huawei", "huawei"], ["genexis", "genexis"], ["inteno", "inteno"], ["alcatel", "nokia"], ["google", "google"], ["airlink", "airlink"], ["zyxel", "zyxel"]].find(([k]) => key.includes(k))?.[1] || "router";
    const isRouter = /google|deco|zyxel|airlink|hilink|k572/.test(key);
    addMapNode({
      id: "fiber-ont-gw",
      label: data.model || "ONT",
      ips: host ? [host] : [],
      category: isRouter ? "router" : "modem",
      vendor: data.vendor || "",
      icon,
      online: Boolean(data.ok),
      dx: -200,
      dy: -80,
    }, isRouter ? { type: "ethernet", label: "" } : { type: "wan", label: "WAN" });
    window.LanMapUI.alert(t("v32FiberAddedToMap", "Added Fiber ONT / Gateway to your Topology Map! Click 💾 Save in the toolbar to persist."));
  }

  function renderStatsCard(data) {
    const grid = document.getElementById("stats-grid") || document.querySelector("#stats-view .stats-grid") || document.getElementById("stats-view");
    if (!grid) return;
    let card = document.getElementById("stats-v32-fiber-card");
    if (!data || !data.enabled || !data.configured) {
      if (card) card.style.display = "none";
      return;
    }
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "stats-v32-fiber-card";
      card.dataset.statsId = "v32-fiber";
      grid.appendChild(card);
    }
    card.style.display = "";

    const rxColor = data.rxDbm == null ? "" : (data.rxDbm >= -25 && data.rxDbm <= -8 ? "var(--green)" : (data.rxDbm >= -28 ? "var(--amber)" : "var(--red)"));

    let html = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h2 style="margin:0;display:flex;align-items:center;gap:6px;flex-wrap:wrap">${FIBER_SVG} ${esc(data.model || t("v32FiberTitle", "Fiber ONT / Gateway"))} ${data.host ? `<span class="badge">${esc(data.host)}</span>` : ""}</h2>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v32-fib-add-map">＋ ${esc(t("v31AzureAddMapBtn", "Add to Map"))}</button>
          <button type="button" class="btn xs" id="v32-fib-refresh">🔄</button>
        </div>
      </div>
    `;

    if (data.error) {
      html += `<div class="hint" style="color:var(--red)">❌ ${esc(errorText(data))}</div>`;
    } else {
      html += `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px">`;
      html += `<span class="badge ${data.linkUp === true ? "ok" : ""}" ${data.linkUp === false ? 'style="color:var(--red)"' : ""}>● ${esc(lineState(data))}</span>`;
      if (data.signalDbm != null) html += `<span class="badge">RSRP: <b>${esc(data.signalDbm)} dBm</b></span>`;
      if (data.rxDbm != null) html += `<span class="badge" style="color:${rxColor}">⬇ Rx: <b>${esc(data.rxDbm)} dBm</b></span>`;
      if (data.txDbm != null) html += `<span class="badge">⬆ Tx: <b>${esc(data.txDbm)} dBm</b></span>`;
      if (data.tempC != null) html += `<span class="badge">🌡 <b>${esc(data.tempC)}°C</b></span>`;
      if (data.voltageV != null) html += `<span class="badge">⚡ <b>${esc(data.voltageV)} V</b></span>`;
      if (data.wanIp) html += `<span class="badge">🌍 WAN: <b>${esc(data.wanIp)}</b></span>`;
      if (data.firmware) html += `<span class="badge">FW: ${esc(data.firmware)}</span>`;
      if (data.uptimeSec) html += `<span class="badge">⏱ ${esc(fmtUptime(data.uptimeSec))}</span>`;
      html += `</div>`;

      if (Array.isArray(data.ports) && data.ports.length) {
        html += `<div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:4px">`;
        for (const pt of data.ports) {
          html += `<span class="badge" style="border-color:${pt.up ? "rgba(52,211,153,.5)" : "rgba(148,163,184,.25)"};color:${pt.up ? "var(--green)" : "var(--muted)"}">${esc(pt.name)}: ${pt.up ? esc(pt.speed || "UP") : "DOWN"}</span>`;
        }
        html += `</div>`;
      }
    }

    card.innerHTML = html;
    card.querySelector("#v32-fib-refresh")?.addEventListener("click", (ev) => { ev.currentTarget.disabled = true; refreshStats(); });
    card.querySelector("#v32-fib-add-map")?.addEventListener("click", () => addFiberToMap());
  }

  async function loadConfig() {
    try {
      const j = await fetchJson("/api/v32/fiber/config", { headers: adminHeaders() });
      _lastConfig = j.config || {};
      mountSettingsCard();
    } catch (_) {}
  }

  async function refreshStats() {
    try {
      const data = await fetchJson("/api/v32/fiber", { headers: adminHeaders() });
      _lastData = data;
      renderStatsCard(data);
    } catch (e) {
      const btn = document.getElementById("v32-fib-refresh");
      if (btn) { btn.disabled = false; window.LanMapCore.toast(e.message, "err"); }
    }
  }

  function refreshLanguage() {
    mountSettingsCard();
    mountZyxelLocalSection();
    if (_lastData) renderStatsCard(_lastData);
  }

  window.LanMapFiber = { refreshStats, refreshLanguage, FIBER_SVG };

  function mountZyxelLocalSection() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v35-zyxel-local-card");
    const prevHost = card?.querySelector("#v32-zyx-host")?.value || "";
    const prevUser = card?.querySelector("#v32-zyx-user")?.value || "admin";
    const prevPass = card?.querySelector("#v32-zyx-pass")?.value || "";
    const prevHttps = Boolean(card?.querySelector("#v32-zyx-https")?.checked);
    const prevMsg = card?.querySelector("#v32-zyx-msg")?.textContent || "";
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v35-zyxel-local-card";
      card.dataset.v26Cat = "network";
      const neb = document.getElementById("settings-nebula-card");
      if (neb && neb.parentNode === grid) {
        grid.insertBefore(card, neb.nextSibling);
      } else {
        grid.appendChild(card);
      }
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>📶 ${esc(t("v35ZyxelLocalTitle", "Zyxel EE3110 / EE4600 (Local ZyOS DAL)"))}</h3>
      </div>
      <p class="hint" style="margin:2px 0 8px">${esc(t("v35ZyxelLocalHint", "Connect directly over LAN to Zyxel EE3110, EE4600, and local ZyOS DAL Wi-Fi routers/APs without Zyxel Nebula Cloud — polls firmware, WAN/LAN status, and connected clients."))}</p>
      <div class="v24-row">
        <input id="v32-zyx-host" type="text" placeholder="192.168.1.1" value="${esc(prevHost)}" style="flex:1;min-width:130px" />
        <input id="v32-zyx-user" type="text" placeholder="admin" value="${esc(prevUser)}" style="width:105px" />
        <input id="v32-zyx-pass" type="password" placeholder="${esc(t("v32FiberPassPh", "Password (optional)"))}" value="${esc(prevPass)}" style="flex:1;min-width:120px" />
        <label class="chk" style="margin:0"><input type="checkbox" id="v32-zyx-https" ${prevHttps ? "checked" : ""} /><span>HTTPS</span></label>
        <button type="button" class="btn xs" id="v32-zyx-test">🧪 ${esc(t("v31AzureTestBtn", "Test"))}</button>
      </div>
      <div class="hint" id="v32-zyx-msg" style="margin-top:4px">${esc(prevMsg)}</div>
    `;
    card.querySelector("#v32-zyx-test")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v32-zyx-msg");
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v32/fiber/test", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            model: "zyxel_ee3110",
            host: card.querySelector("#v32-zyx-host")?.value?.trim() || "",
            https: Boolean(card.querySelector("#v32-zyx-https")?.checked),
            user: card.querySelector("#v32-zyx-user")?.value?.trim() || "admin",
            password: card.querySelector("#v32-zyx-pass")?.value?.trim() || "",
          }),
        });
        if (msg) msg.textContent = `✅ ${res.model || "Zyxel EE3110"} (${res.protocol || "zyxel-dal"})${res.firmware ? " · FW " + res.firmware : ""}`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + e.message;
      }
    });
  }

  function boot() {
    loadConfig();
    refreshStats();
    mountZyxelLocalSection();
    document.getElementById("tab-stats")?.addEventListener("click", () => refreshStats());
    document.getElementById("tab-settings")?.addEventListener("click", () => { loadConfig(); mountZyxelLocalSection(); });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
