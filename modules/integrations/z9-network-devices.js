/* Z9 Control Center: the "Network devices" card of the Hardware settings page. One list for routers, modems, gateways,
 * firewalls and switches of every brand (server: z9_network_devices.py, /api/network-devices). */
(() => {
  "use strict";

  const API = "/api/network-devices";
  const CARD_ID = "settings-network-devices-card";
  const t = (k, fb) => (window.LanMapI18n?.t?.(k, fb) || fb);
  const trMsg = (text) => window.LanMapI18n?.translateMsg?.(text) || text;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const ico = (name, size = 13) => window.LanMapIcons?.svgIcon?.(name, size) || "";

  const GROUPS = [
    { kinds: ["asus"], title: () => t("hwGrpRouter", "Routers & Wi-Fi") },
    { kinds: ["fw"], title: () => t("hwGrpFirewall", "Firewalls") },
    { kinds: ["fiber", "sagemcom"], title: () => t("hwGrpModem", "Modems & gateways") },
    { kinds: ["routeros", "swos", "aruba", "nokia", "zyxel", "nebula", "aruba_central"], title: () => t("v55CatSwitch", "Switches") },
  ];
  const COVERS = {
    clients: () => t("hwCovClients", "Clients"), wifi: () => t("hwCovWifi", "Wi-Fi mesh"), live: () => t("hwCovLive", "Live figures"),
    modem: () => t("hwCovModem", "Internet line"), ports: () => t("v24ColPorts", "Ports"), status: () => t("v24ColStatus", "Status"),
  };
  const HINTS = { // the same sign-in hints as on the old router card
    unifi: ["routerHintUnifi", "With an API key: leave the username empty and enter the key as the password. Make the key on the console itself (UniFi Network: Settings › Control Plane › Integrations), not on unifi.ui.com. Without a key: use a local UniFi admin without two-factor sign-in. UniFi OS consoles use port 443, the older controller 8443."],
    omada: ["routerHintOmada", "Use an account of the Omada Controller. Its usual port is 8043."],
    fritzbox: ["routerHintFritz", "Use a FRITZ!Box user that may change the settings, and allow access for apps in the FRITZ!Box network settings."],
    opnsense: ["routerHintOpnsense", "Enter an API key as the username and its secret as the password (OPNsense: System › Access › Users)."],
  };

  const SIGN_IN = { // what the two fields hold when it is not a username and a password
    nebula: [() => t("v48ItgOrgId", "Organization ID"), () => t("v83ApiKeyPh", "API key")],
    aruba_central: [() => trMsg("OAuth2 Client ID (Optional)"), () => trMsg("Access Token (Bearer)")],
  };

  let state = { devices: [], types: [] };
  let editing = null; // row id, "new", or null
  let busy = false;
  const notes = {}; // row id -> { ok, text, unmatched } of the last sync in this page

  function headers() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function api(path, body) {
    const r = await fetch(API + path, body === undefined ? { headers: headers() } : { method: "POST", headers: headers(), body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok || j.ok === false) {
      const text = j.error || `HTTP ${r.status}`;
      throw new Error(j.error_key ? window.LanMapCore.serverText(j.error_key, text, j.error_params) : window.LanMapI18n?.translateMsg?.(text) || text);
    }
    return j;
  }

  const typeOf = (id) => state.types.find((x) => x.id === id);
  // "Google Wifi / Nest Wifi (Local /api/v1/status)": the part about its API is not for the reader
  const plain = (name) => String(name || "").replace(/\s*\((?:Local )?\/[^)]*\)/, "");
  const label = (d) => d.name || `${plain(d.typeName)} · ${d.host}`;

  function summaryText(s) {
    if (!s) return "";
    return [
      [s.model, s.version].filter(Boolean).join(" "),
      s.clients !== undefined ? `${s.clients} ${t("clientsLower", "clients")}` : "",
      s.ports ? `${t("v24ColPorts", "Ports")} ${s.portsUp}/${s.ports}` : "",
      s.channels ? `DOCSIS ${s.channels}` : "",
      s.rxDbm !== undefined ? `RX ${s.rxDbm} dBm` : "",
    ].filter(Boolean).join(" · ");
  }

  function rowHtml(d) {
    const st = d.status;
    const note = notes[d.id];
    const color = !d.enabled ? "var(--muted)" : st ? (st.ok ? "var(--green,#34d399)" : "var(--danger-text,#f87171)") : "var(--border)";
    const line = !d.enabled ? t("paused", "Paused")
      : st && !st.ok ? `${t("errorLabel", "Error")}: ${(st.errorKey && window.LanMapCore.serverText(st.errorKey, st.error, st.errorParams)) || window.LanMapI18n?.translateMsg?.(st.error) || st.error}`
        : [summaryText(st?.summary), st?.at ? `${t("lastSyncLabel", "Last sync")}: ${window.LanMapI18n?.formatDateTime?.(st.at) || st.at}` : ""].filter(Boolean).join(" · ");
    const chips = d.covers.map((c) => `<span class="badge ${d.enabled && st?.ok ? "ok" : ""}">${esc((COVERS[c] || (() => c))())}</span>`).join(" ");
    const btn = (act, icon, text, cls = "") => `<button type="button" class="btn xs ${cls}" data-act="${act}" ${busy ? "disabled" : ""}>${ico(icon)}${esc(text)}</button>`;
    return `<div class="hw-row" data-id="${esc(d.id)}" style="border:1px solid var(--border);border-radius:10px;padding:10px 12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;${d.enabled ? "" : "opacity:.7"}">
      <span aria-hidden="true" style="width:9px;height:9px;border-radius:50%;background:${color};flex:none"></span>
      <div style="flex:1 1 260px;min-width:0">
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap"><strong style="overflow-wrap:anywhere">${esc(d.name || plain(d.typeName))}</strong> ${chips}</div>
        <div class="hint" style="margin:2px 0 0;overflow-wrap:anywhere">${esc(d.name ? `${plain(d.typeName)} · ` : "")}${esc(d.host)}:${esc(d.port)}${d.type === "unifi" && d.site && d.site !== "default" ? ` · ${esc(t("hwUnifiSite", "UniFi site"))}: ${esc(d.site)}` : ""}</div>
        ${line ? `<div class="hint" style="margin:2px 0 0;overflow-wrap:anywhere;${d.enabled && st && !st.ok ? "color:var(--danger-text,#f87171)" : ""}">${esc(line)}</div>` : ""}
        ${note?.unmatched ? `<button type="button" class="btn xs primary" data-act="import" style="margin-top:6px">${esc(t("hwImport", "Add {n} to the map").replace("{n}", note.unmatched))}</button>` : ""}
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        ${d.enabled ? btn("sync", "refresh", t("hwSyncOne", "Sync"), "primary") : ""}
        ${d.type === "nokia" && d.mode === "sros" && d.enabled ? btn("nokia-svc", "layers", t("v73NkSvcBtn", "Services")) : ""}
        ${btn("edit", "edit", t("v74RoleEdit", "Edit"))}
        ${btn("pause", d.enabled ? "pause" : "play", d.enabled ? t("v73TmPause", "Pause") : t("v73TmResume", "Resume"))}
        ${btn("remove", "trash", t("v27RackRemoveSlot", "Remove"), "danger")}
      </div>
    </div>`;
  }

  function typeOptions(selected) {
    return GROUPS.map((g) => {
      const list = state.types.filter((x) => g.kinds.includes(x.kind));
      return `<optgroup label="${esc(g.title())}">${list.map((x) => `<option value="${esc(x.id)}" ${x.id === selected ? "selected" : ""}>${esc(plain(x.name))}</option>`).join("")}</optgroup>`;
    }).join("");
  }

  function formHtml(d) {
    const cur = d || { type: "asus", port: typeOf("asus")?.port, https: true, user: "", mode: "rest", encryption: "auto", snmpCommunity: "public" };
    const field = (text, html) => `<div class="field"><label>${esc(text)}</label>${html}</div>`;
    const sel = (id, value, opts) => `<select id="${id}">${opts.map(([v, x]) => `<option value="${v}" ${v === value ? "selected" : ""}>${esc(x)}</option>`).join("")}</select>`;
    return `<div id="hw-form" style="border:1px solid var(--accent,#38bdf8);border-radius:10px;padding:12px;display:flex;flex-direction:column;gap:10px">
      <div class="row-2">
        ${field(t("v77DeviceType", "Device type"), `<select id="hw-type">${typeOptions(cur.type)}</select>`)}
        ${field(t("v24ColName", "Name"), `<input type="text" id="hw-name" maxlength="80" value="${esc(cur.name)}" autocomplete="off" />`)}
      </div>
      <p class="hint" id="hw-type-hint" style="margin:0"></p>
      <div class="row-2">
        ${field(t("v24LblHostIp", "Host / IP"), `<input type="text" id="hw-host" value="${esc(cur.host)}" placeholder="192.168.0.1" autocomplete="off" />`)}
        ${field(t("v24LblPort", "Port"), `<input type="number" id="hw-port" min="1" max="65535" value="${esc(cur.port)}" />`)}
      </div>
      <div class="row-2">
        ${field(t("v24LblUser", "Username"), `<input type="text" id="hw-user" value="${esc(cur.user)}" autocomplete="off" />`)}
        ${field(t("passwordPh", "Password"), `<input type="password" id="hw-pass" placeholder="${esc(cur.hasPassword ? t("offsiteKeepBlank", "Leave blank to keep existing") : "")}" autocomplete="new-password" />`)}
      </div>
      <div class="row-2">
        <div class="field" data-for-type="unifi"><label>${esc(t("hwUnifiSite", "UniFi site"))}</label><input type="text" id="hw-site" maxlength="64" value="${esc(cur.site || "default")}" placeholder="default" autocomplete="off" /></div>
        <div class="field" data-for="nebula"><label>${esc(trMsg("Site ID (Optional)"))}</label><input type="text" id="hw-nebula-site" maxlength="64" value="${esc(cur.type === "nebula" ? cur.site : "")}" autocomplete="off" /></div>
        <div class="field" data-for="nokia"><label>${esc(t("v24LblMode", "Mode"))}</label>${sel("hw-nokia-mode", cur.mode, [["nsp", "Nokia NSP"], ["srlinux", "SR Linux"], ["sros", "SR OS (SNMP)"]])}</div>
        <div class="field" data-for="routeros"><label>API</label>${sel("hw-mode", cur.mode, [["rest", "REST (RouterOS 7)"], ["api", "API (8728)"]])}</div>
        <div class="field" data-for="sagemcom"><label>Hash</label>${sel("hw-enc", cur.encryption, [["auto", "auto"], ["sha512", "SHA-512"], ["md5", "MD5"]])}</div>
        <div class="field" data-for="fiber nokia"><label>SNMP community</label><input type="text" id="hw-snmp" value="${esc(cur.snmpCommunity)}" autocomplete="off" /></div>
        <div class="field" data-for="aruba_central"><label>${esc(trMsg("OAuth2 Client Secret (Optional)"))}</label><input type="password" id="hw-ac-csec" placeholder="${esc(cur.hasClientSecret ? t("offsiteKeepBlank", "Leave blank to keep existing") : "")}" autocomplete="new-password" /></div>
        <div class="field" data-for="aruba_central"><label>${esc(trMsg("OAuth2 Refresh Token (Optional)"))}</label><input type="password" id="hw-ac-rtok" placeholder="${esc(cur.hasRefreshToken ? t("offsiteKeepBlank", "Leave blank to keep existing") : "")}" autocomplete="new-password" /></div>
      </div>
      <div style="display:flex;gap:16px;flex-wrap:wrap">
        <label class="check-row"><input type="checkbox" id="hw-https" ${cur.https ? "checked" : ""} /> ${esc(t("hwHttps", "Use HTTPS"))}</label>
        <label class="check-row"><input type="checkbox" id="hw-verify" ${cur.verifySsl ? "checked" : ""} /> ${esc(t("hwVerify", "Check the TLS certificate"))}</label>
        <label class="check-row" data-for="nokia"><input type="checkbox" id="hw-timetra" ${cur.timetra !== false ? "checked" : ""} /> ${esc(t("hwNokiaTimetra", "Read SR OS services (SAPs, SDPs, LSPs)"))}</label>
        <label class="check-row" data-for="nokia nebula aruba_central"><input type="checkbox" id="hw-autoscan" ${cur.autoSyncOnScan !== false ? "checked" : ""} /> ${esc(t("hwAutoScan", "Auto-sync during status scans"))}</label>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn primary" data-act="save">${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn" data-act="test">${esc(t("v43WhTest", "Test"))}</button>
        <button type="button" class="btn" data-act="cancel">${esc(t("cancelBtn", "Cancel"))}</button>
      </div>
      <div class="settings-msg hidden" id="hw-form-msg"></div>
    </div>`;
  }

  const $ = (id) => document.getElementById(id);
  const card = () => $(CARD_ID);

  function say(id, kind, text) {
    const el = $(id);
    if (!el) return;
    el.className = `settings-msg ${text ? kind : "hidden"}`;
    el.textContent = text || "";
  }

  function render() {
    const c = card();
    if (!c) return;
    const n = state.devices.filter((d) => d.enabled).length;
    c.innerHTML = `
      <div class="settings-card-head">
        <h2>${ico("ethernetPort", 16)}${esc(t("hwListTitle", "Network devices"))}</h2>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          ${n > 1 ? `<button type="button" class="btn" data-act="sync-all" ${busy ? "disabled" : ""}>${ico("refresh")}${esc(t("hwSyncAll", "Sync all"))}</button>` : ""}
          <button type="button" class="btn primary" data-act="add">${ico("plus")}${esc(t("hwAdd", "Add device"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("hwListHint", "Add each device once. Z9 shows what it can read from it, and puts it on the map."))}</p>
      <div class="settings-msg hidden" id="hw-msg"></div>
      <div style="display:flex;flex-direction:column;gap:8px">
        ${editing === "new" ? formHtml(null) : ""}
        ${state.devices.map((d) => (editing === d.id ? formHtml(d) : rowHtml(d))).join("") || (editing ? "" : `<p class="hint" style="margin:0">${esc(t("hwEmpty", "No network devices yet."))}</p>`)}
      </div>`;
    if (editing) followType(false);
    window.LanMapIcons?.applyIcons?.();
  }

  function followType(changed) {
    const type = typeOf($("hw-type")?.value);
    if (!type) return;
    if (changed) {
      $("hw-port").value = type.port;
      $("hw-https").checked = type.https;
    }
    const [user, pass] = SIGN_IN[type.id] || [() => t("v24LblUser", "Username"), () => t("passwordPh", "Password")];
    $("hw-user").previousElementSibling.textContent = user();
    $("hw-pass").previousElementSibling.textContent = pass();
    const hint = HINTS[type.id];
    const covers = type.covers.map((c) => (COVERS[c] || (() => c))()).join(" · ");
    $("hw-type-hint").textContent = [covers, hint ? t(hint[0], hint[1]) : ""].filter(Boolean).join(" — ");
    document.querySelectorAll("#hw-form [data-for]").forEach((el) => { el.style.display = el.dataset.for.split(" ").includes(type.kind) ? "" : "none"; });
    document.querySelectorAll("#hw-form [data-for-type]").forEach((el) => { el.style.display = el.dataset.forType === type.id ? "" : "none"; });
  }

  function formBody() {
    const body = {
      type: $("hw-type").value, name: $("hw-name").value, host: $("hw-host").value.trim(), port: $("hw-port").value, user: $("hw-user").value.trim(),
      password: $("hw-pass").value, https: $("hw-https").checked, verifySsl: $("hw-verify").checked, mode: $($("hw-type").value === "nokia" ? "hw-nokia-mode" : "hw-mode").value,
      encryption: $("hw-enc").value, snmpCommunity: $("hw-snmp").value, site: $("hw-type").value === "nebula" ? $("hw-nebula-site").value.trim() : $("hw-site").value.trim() || "default",
      timetra: $("hw-timetra")?.checked !== false, autoSyncOnScan: $("hw-autoscan")?.checked !== false,
      clientSecret: $("hw-ac-csec")?.value || "", refreshToken: $("hw-ac-rtok")?.value || "",
    };
    if (editing !== "new") body.id = editing;
    return body;
  }

  async function load() {
    try {
      state = await api("");
      if (card()) card().dataset.searchWords = state.types.map((x) => x.name).join(" "); // omni-search finds the card by any brand
      render();
    } catch (err) {
      say("hw-msg", "err", err.message);
    }
  }

  async function syncOne(id, importUnmatched) {
    try {
      const r = await api("/sync", { id, importUnmatched: !!importUnmatched });
      if (r.topology) window.LanMapApp?.applyLiveTopology?.(r.topology);
      notes[id] = { ok: true, unmatched: importUnmatched ? 0 : r.unmatched || 0 };
      return true;
    } catch (_) { // the reason is on the row
      delete notes[id];
      window.LanMapMovedDevice?.check?.(state.devices.find((x) => x.id === id)?.host);
      return false;
    }
  }

  async function act(name, row, btn) {
    const d = state.devices.find((x) => x.id === row);
    if (name === "add") { editing = "new"; render(); $("hw-host")?.focus(); return; }
    if (name === "nokia-svc") { window.LanMapNokia?.openServices?.(); return; }
    if (name === "edit") { editing = row; render(); $("hw-name")?.focus(); return; }
    if (name === "cancel") { editing = null; render(); return; }
    if (name === "test") {
      btn.disabled = true;
      say("hw-form-msg", "info", t("routerReading", "Reading the router…"));
      try {
        const r = await api("/test", formBody());
        say("hw-form-msg", "ok", `✓ ${t("v31AzureConnected", "Connected")}: ${summaryText(r.summary)}`);
      } catch (err) { say("hw-form-msg", "err", err.message); }
      btn.disabled = false;
      return;
    }
    if (name === "save") {
      btn.disabled = true;
      try {
        state = await api("/save", formBody());
        editing = null;
        render();
        say("hw-msg", "ok", t("v48SavedOk", "Saved ✓"));
        window.dispatchEvent(new CustomEvent("lanmap:network-devices-changed"));
      } catch (err) { say("hw-form-msg", "err", err.message); btn.disabled = false; }
      return;
    }
    if (name === "remove" && d) {
      const q = t("hwRemoveAsk", "Remove {name} and its saved sign-in?").replace("{name}", label(d));
      const yes = window.LanMapUI?.confirm ? await window.LanMapUI.confirm(q) : window.confirm(q);
      if (!yes) return;
    }
    if (busy) return;
    busy = true;
    if (name !== "remove") render();
    try {
      if (name === "remove") state = await api("/delete", { id: row });
      else if (name === "pause") state = await api("/save", { id: row, enabled: !d.enabled });
      else if (name === "sync" || name === "import") await syncOne(row, name === "import");
      else if (name === "sync-all") for (const x of state.devices.filter((y) => y.enabled)) await syncOne(x.id);
      if (name === "remove" || name === "pause") window.dispatchEvent(new CustomEvent("lanmap:network-devices-changed"));
    } catch (err) {
      busy = false;
      render();
      say("hw-msg", "err", err.message);
      return;
    }
    busy = false;
    await load();
  }

  function mount() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || card()) return;
    const c = document.createElement("div");
    c.id = CARD_ID;
    c.className = "settings-card";
    c.dataset.v26Cat = "network";
    c.dataset.i18nSkip = ""; // draws itself in the current language
    c.style.gridColumn = "1 / -1";
    c.addEventListener("click", (e) => {
      const b = e.target.closest("[data-act]");
      if (b && !b.disabled) act(b.dataset.act, b.closest(".hw-row")?.dataset.id, b);
    });
    c.addEventListener("change", (e) => { if (e.target.id === "hw-type") followType(true); });
    const bar = $("settings-jump-bar"); // the page's title and search
    if (bar?.parentElement === grid) bar.after(c); else grid.prepend(c);
    render();
    load();
  }

  window.addEventListener("lanmap:langchange", () => { if (!editing) render(); });
  document.addEventListener("click", (e) => { if (e.target.closest("#tab-settings") && !editing && !busy) setTimeout(load, 150); });
  setInterval(() => { if (!document.hidden && card()?.offsetParent && !editing && !busy) load(); }, 60000); // the scan syncs them
  window.LanMapNetworkDevices = { load };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();
