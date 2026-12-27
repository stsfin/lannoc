/* Z9 Control Center — Nokia: the settings card (NSP, SR Linux, SR OS) and the window with the services of SR OS routers. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, errorFrom, errorText, fetchJson, serverText } = window.LanMapCore;

  let fillNokia = () => {};

  function mount() {
    const settingsGrid = document.querySelector("#settings-view .settings-grid") || document.getElementById("settings-view");
    if (!settingsGrid || document.getElementById("settings-nokia-card")) return;

    const nokiaCard = document.createElement("div");
    nokiaCard.id = "settings-nokia-card";
    nokiaCard.className = "settings-card";
    nokiaCard.dataset.settingsCat = "network";
    let curCat = "hub";
    try { curCat = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    if (curCat !== "all" && curCat !== "network") nokiaCard.classList.add("hidden");
    nokiaCard.innerHTML = `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px">
          <h2>📡 ${esc(t("v24NokiaTitle", "Nokia NSP / SR OS / SR Linux Switch API"))}</h2>
          <span class="badge" id="v24-nokia-badge">NSP RESTCONF / SR Linux</span>
        </div>
        <label class="chk" style="margin:0"><input type="checkbox" id="v24-nokia-enabled" /><span>${esc(window.LanMapI18n?.t?.("textMap.Enable Integration", "Enable Integration") || "Enable Integration")}</span></label>
      </div>
      <p class="hint">${esc(t("v24NokiaHint", "Connect to Nokia Network Services Platform (NSP REST Gateway + RESTCONF) or Nokia SR Linux JSON-RPC switches."))}</p>
      <p class="hint" id="v24-nokia-sros-hint" data-nk-modes="sros">${esc(t("v24NokiaSrosHint", "SR OS mode reads 7210 SAS, 7250 IXR, 7705 SAR and 7750 SR devices over SNMP v2c with a read-only community. Enter several hosts separated by commas. Ports, LLDP neighbours and links between the devices are added to the map. For 7250 IXR models that run SR Linux, use SR Linux mode."))}</p>
      <div class="v24-grid">
        <div class="field"><label>${esc(t("v24LblMode", "Mode"))}</label><select id="v24-nokia-mode"><option value="nsp">Nokia NSP (RESTCONF)</option><option value="srlinux">Nokia SR Linux (JSON-RPC)</option><option value="sros">Nokia SR OS / SAS-OS (SNMP)</option></select></div>
        <div class="field"><label>${esc(t("v24LblHostIp", "Host / IP"))}</label><input id="v24-nokia-host" type="text" placeholder="nsp.local / 192.168.0.20" /></div>
        <div class="field"><label>${esc(t("v24LblPort", "Port"))}</label><input id="v24-nokia-port" type="number" placeholder="443" /></div>
        <div class="field" data-nk-modes="nsp srlinux"><label>${esc(t("v24LblUser", "Username"))}</label><input id="v24-nokia-user" type="text" placeholder="admin" /></div>
        <div class="field" data-nk-modes="nsp srlinux"><label>${esc(t("v24LblPass", "Password"))}</label><input id="v24-nokia-pass" type="password" placeholder="••••••••" /></div>
        <div class="field" data-nk-modes="nsp srlinux"><label>${esc(t("v24LblToken", "Bearer Token (optional)"))}</label><input id="v24-nokia-tok" type="password" placeholder="${esc(t("v24TokenPh", "Optional API token"))}" /></div>
        <div class="field" data-nk-modes="sros"><label>${esc(t("v24LblCommunity", "SNMP community"))}</label><input id="v24-nokia-community" type="password" autocomplete="off" placeholder="••••••••" /></div>
        <div class="field" data-nk-modes="sros"><label>${esc(t("v73NkPoll", "Poll service state"))}</label><select id="v24-nokia-poll">
          <option value="0">${esc(t("v73NkPollOff", "Only when syncing"))}</option>
          ${[1, 5, 15, 30, 60].map((m) => `<option value="${m}">${esc(t("v73NkEvery", "Every {n} min").replace("{n}", m))}</option>`).join("")}
        </select></div>
      </div>
      <label class="chk" data-nk-modes="nsp srlinux" style="margin:8px 0 0"><input type="checkbox" id="v24-nokia-tls" /><span>${esc(t("hwVerify", "Check the TLS certificate"))}</span></label>
      <div data-nk-modes="sros" style="display:flex;flex-direction:column;gap:4px;margin-top:8px">
        <label class="chk" style="margin:0"><input type="checkbox" id="v24-nokia-timetra" checked /><span>${esc(t("v73NkTimetra", "Monitor services, SAPs, SDPs, LSPs, LDP and RSVP (TIMETRA MIBs)"))}</span></label>
        <label class="chk" style="margin:0"><input type="checkbox" id="v24-nokia-alert" checked /><span>${esc(t("v73NkAlert", "Alert when a service, SAP, SDP, LSP or LDP session changes state"))}</span></label>
        <p class="hint" style="margin:2px 0 0">${esc(t("v73NkTrapHint", "Traps: send the routers' SNMP traps to this server (UDP 1162) and start the SNMP trap receiver; add an 'SNMP Trap Received' trigger to a flow to act on them."))}</p>
      </div>
      <div class="v24-row" style="margin-top:10px">
        <button type="button" class="btn primary" id="v24-nokia-save" disabled>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <button type="button" class="btn" id="v24-nokia-test">🔌 ${esc(t("v24TestBtn", "Test Connection"))}</button>
        <button type="button" class="btn" id="v24-nokia-sync">☁ ${esc(t("v24NokiaSyncBtn", "Sync Nokia Now"))}</button>
        <button type="button" class="btn" id="v24-nokia-svc" data-nk-modes="sros">📊 ${esc(t("v73NkSvcBtn", "Services & LSPs"))}</button>
      </div>
      <div class="hint" id="v24-nokia-msg"></div>
    `;
    settingsGrid.appendChild(nokiaCard);

    // Show only the fields the selected mode uses (SR OS mode talks SNMP: community instead of user/password).
    const applyNokiaMode = () => {
      const mode = document.getElementById("v24-nokia-mode")?.value || "nsp";
      nokiaCard.querySelectorAll("[data-nk-modes]").forEach((el) => {
        el.classList.toggle("hidden", !el.dataset.nkModes.split(" ").includes(mode));
      });
      const hostEl = document.getElementById("v24-nokia-host");
      if (hostEl) hostEl.placeholder = mode === "sros" ? "192.0.2.10, 192.0.2.11" : "nsp.local / 192.168.0.20";
      const portEl = document.getElementById("v24-nokia-port");
      if (portEl) portEl.placeholder = mode === "sros" ? "161" : "443";
    };
    nokiaCard.querySelector("#v24-nokia-mode")?.addEventListener("change", applyNokiaMode);
    applyNokiaMode();

    const readNokiaForm = () => ({
      enabled: Boolean(document.getElementById("v24-nokia-enabled")?.checked),
      mode: document.getElementById("v24-nokia-mode")?.value || "nsp",
      host: document.getElementById("v24-nokia-host")?.value || "",
      port: Number(document.getElementById("v24-nokia-port")?.value) || (document.getElementById("v24-nokia-mode")?.value === "sros" ? 161 : 443),
      username: document.getElementById("v24-nokia-user")?.value || "",
      community: document.getElementById("v24-nokia-community")?.value || "",
      password: document.getElementById("v24-nokia-pass")?.value || "",
      bearerToken: document.getElementById("v24-nokia-tok")?.value || "",
      verifySsl: Boolean(document.getElementById("v24-nokia-tls")?.checked),
      timetra: document.getElementById("v24-nokia-timetra")?.checked !== false,
      alertOnChange: document.getElementById("v24-nokia-alert")?.checked !== false,
      pollMin: Number(document.getElementById("v24-nokia-poll")?.value || 0),
    });
    const syncNokiaBadge = (enabled) => {
      const b = document.getElementById("v24-nokia-badge");
      if (!b) return;
      b.className = enabled ? "badge ok" : "badge";
      b.textContent = enabled ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured");
    };
    const savedPh = t("macKeySavedPh", "•••••••• (saved — leave blank to keep)");
    const showSaved = (c) => { // which secrets are stored, never what they are
      for (const [id, has, empty] of [["v24-nokia-pass", c.hasPassword, "••••••••"], ["v24-nokia-tok", c.hasToken, t("v24TokenPh", "Optional API token")], ["v24-nokia-community", c.hasCommunity, "public"]]) {
        const el = document.getElementById(id);
        if (el) { el.value = ""; el.placeholder = has ? savedPh : empty; }
      }
    };
    const loadNokia = () => fetchJson("/api/v24/nokia");
    const nokiaErrors = (list) => (list || []).map((e) => { const s = errorText(e); return s.includes(e.host) ? s : `${e.host}: ${s}`; }).join("\n");
    const nokiaMsg = document.getElementById("v24-nokia-msg");
    if (nokiaMsg) nokiaMsg.style.whiteSpace = "pre-line";
    fillNokia = () => loadNokia().then((j) => {
      const c = j.config;
      fillNokia = () => {};
      nokiaCard.querySelector("#v24-nokia-save").disabled = false;  // before that the fields are empty, and saving them would clear the address
      const en = Boolean(c.enabled && c.host);
      if (document.getElementById("v24-nokia-enabled")) document.getElementById("v24-nokia-enabled").checked = en;
      syncNokiaBadge(en);
      if (document.getElementById("v24-nokia-mode")) document.getElementById("v24-nokia-mode").value = c.mode || "nsp";
      applyNokiaMode();
      if (document.getElementById("v24-nokia-host")) document.getElementById("v24-nokia-host").value = c.host || "";
      if (document.getElementById("v24-nokia-port")) document.getElementById("v24-nokia-port").value = (c.host && c.port) ? c.port : "";
      if (document.getElementById("v24-nokia-user")) document.getElementById("v24-nokia-user").value = c.username || "";
      if (document.getElementById("v24-nokia-tls")) document.getElementById("v24-nokia-tls").checked = !!c.verifySsl;
      if (document.getElementById("v24-nokia-timetra")) document.getElementById("v24-nokia-timetra").checked = c.timetra !== false;
      if (document.getElementById("v24-nokia-alert")) document.getElementById("v24-nokia-alert").checked = c.alertOnChange !== false;
      if (document.getElementById("v24-nokia-poll")) document.getElementById("v24-nokia-poll").value = String(c.pollMin ?? 5);
      showSaved(c);
    }).catch(() => syncNokiaBadge(false));
    fillNokia();

    nokiaCard.querySelector("#v24-nokia-enabled")?.addEventListener("change", (ev) => syncNokiaBadge(Boolean(ev.target.checked && document.getElementById("v24-nokia-host")?.value.trim())));
    nokiaCard.querySelector("#v24-nokia-save")?.addEventListener("click", async () => {
      const msg = document.getElementById("v24-nokia-msg");
      const form = readNokiaForm();
      const r = await fetch("/api/v24/nokia/save", { method: "POST", headers: authHeaders(), body: JSON.stringify(form) });
      const j = await r.json().catch(() => ({}));
      if (j.ok) {
        syncNokiaBadge(Boolean(form.enabled && form.host.trim()));
        loadNokia().then((s) => showSaved(s.config || {})).catch(() => {});
      }
      if (msg) msg.textContent = j.ok ? t("v24SavedOk", "✓ Saved.") : `⚠ ${errorFrom(j, r.status).message}`;
    });
    nokiaCard.querySelector("#v24-nokia-test")?.addEventListener("click", async () => {
      const msg = document.getElementById("v24-nokia-msg");
      if (msg) msg.textContent = t("v24Testing", "Testing…");
      const r = await fetch("/api/v24/nokia/test", { method: "POST", headers: authHeaders(), body: JSON.stringify(readNokiaForm()) });
      const j = await r.json().catch(() => ({}));
      if (msg) msg.textContent = j.ok
        ? [`✓ ${serverText("nkTested", "Connected. Devices online: {online}/{total} · ports up: {up}/{ports}", { online: j.onlineCount, total: j.elementCount, up: j.portsUp, ports: j.portsTotal })}`, nokiaErrors(j.errors)].filter(Boolean).join("\n⚠ ")
        : `⚠ ${j.errorList?.length ? nokiaErrors(j.errorList) : errorFrom(j, r.status).message}`;
    });
    const runNokiaSync = async (importUnmatched = false) => {
      const msg = document.getElementById("v24-nokia-msg");
      if (msg) msg.textContent = importUnmatched ? t("v24NokiaImporting", "Importing Nokia elements…") : t("v24NokiaSyncing", "Syncing Nokia elements…");
      try {
        const r = await fetch("/api/v24/nokia/sync", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ ...readNokiaForm(), importUnmatched: !!importUnmatched }),
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || !j.ok) throw j.errorList?.length ? new Error(nokiaErrors(j.errorList)) : errorFrom(j, r.status);
        if (j.topology && window.LanMapApp?.applyLiveTopology) window.LanMapApp.applyLiveTopology(j.topology);
        const total = j.snapshot?.elementCount || 0;
        if (msg) {
          const parts = [serverText("cliMatched", "Synced. On the map: {matched}/{total}", { matched: (j.matched || 0) + (j.imported || 0), total })];
          if (j.imported) parts.push(serverText("cliImported", "{n} imported", { n: j.imported }));
          msg.textContent = `✓ ${parts.join(" · ")}`;
          const sc = (j.snapshot?.elements || []).map((e) => e.srosCounts).filter(Boolean);
          if (sc.length) {
            const sum = (k) => sc.reduce((a, c) => a + (Number(c[k]) || 0), 0);
            msg.textContent += "\n" + serverText("nkSummary", "Services: {services} (down: {servicesDown}) · SAPs: {saps} (down: {sapsDown}) · SDP bindings: {binds} (MTU mismatch: {mtu}) · LSPs: {lsps} (down: {lspsDown})",
              { services: sum("services"), servicesDown: sum("servicesDown"), saps: sum("saps"), sapsDown: sum("sapsDown"), binds: sum("sdpBinds"), mtu: sum("mtuMismatches"), lsps: sum("lsps"), lspsDown: sum("lspsDown") });
          }
          if (j.snapshot?.mode === "sros") {
            msg.textContent += "\n" + t("v24NokiaAttachedMsg", "{n} device(s) placed on their Nokia ports; {u} MAC address(es) without a known IP skipped.")
              .replace("{n}", j.devicesAttached || 0).replace("{u}", j.unknownMacs || 0);
          }
          if (j.snapshot?.errors?.length) msg.textContent += `\n⚠ ${nokiaErrors(j.snapshot.errors)}`;
          if (Number(j.unmatched || 0) > 0) {
            const wrap = document.createElement("div");
            wrap.style.cssText = "margin-top:8px;display:flex;flex-wrap:wrap;align-items:center;gap:8px";
            const sp = document.createElement("span");
            sp.textContent = t("genericImportPrompt", "{n} device(s) are not on your map yet. Import them now?").replace("{n}", j.unmatched);
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "btn xs primary";
            btn.textContent = t("nebulaImportBtn", "Import {n} device(s)").replace("{n}", j.unmatched);
            btn.addEventListener("click", () => runNokiaSync(true));
            wrap.appendChild(sp);
            wrap.appendChild(btn);
            msg.appendChild(wrap);
            const sample = Array.isArray(j.unmatchedSample) ? j.unmatchedSample : [];
            if (sample.length) {
              const ul = document.createElement("div");
              ul.className = "hint";
              ul.style.cssText = "margin-top:6px;font-size:11px;line-height:1.5;white-space:pre-line";
              ul.textContent = sample.map((s) => `• ${s.name || s.model || "?"}${s.model && s.name ? ` (${s.model})` : ""}${s.ip ? ` · ${s.ip}` : ""}`).join("\n");
              msg.appendChild(ul);
            }
          }
        }
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err?.message || String(err)}`;
      }
    };
    nokiaCard.querySelector("#v24-nokia-sync")?.addEventListener("click", () => runNokiaSync(false));
    nokiaCard.querySelector("#v24-nokia-svc")?.addEventListener("click", () => openNokiaServices());
  }

  // Nokia SR OS: services, SAPs, SDP bindings, SDPs, LSPs, LDP / RSVP (TIMETRA MIBs), from the last poll.
  const fmtBps = (v) => {
    if (v === null || v === undefined) return "—";
    const u = ["b/s", "kb/s", "Mb/s", "Gb/s", "Tb/s"];
    let n = Number(v) || 0, i = 0;
    while (n >= 1000 && i < u.length - 1) { n /= 1000; i++; }
    return `${n >= 100 || i === 0 ? Math.round(n) : n.toFixed(1)} ${u[i]}`;
  };
  const fmtOct = (v) => {
    if (v === null || v === undefined) return "—";
    const u = ["B", "KB", "MB", "GB", "TB", "PB"];
    let n = Number(v) || 0, i = 0;
    while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
    return `${i === 0 ? n : n.toFixed(1)} ${u[i]}`;
  };
  const fmtWhen = (ts) => window.LanMapI18n?.formatDateTime?.(ts) || String(ts || "");
  async function openNokiaServices() {
    let modal = document.getElementById("v73-nk-modal");
    if (!modal) {
      modal = document.createElement("div");
      modal.id = "v73-nk-modal";
      modal.className = "modal-backdrop";
      document.body.appendChild(modal);
      modal.addEventListener("click", (e) => { if (e.target === modal) modal.classList.remove("open"); });
    }
    const st = { tab: "svc", q: "", bad: false, data: null };
    const pill = (admin, oper, reason) => {
      if (admin === "down") return `<span class="badge" style="opacity:.75">admin down</span>`;
      const ok = oper === "up" || oper === "operational" || oper === "active";
      return `<span class="badge ${ok ? "ok" : "bad"}" style="${ok ? "" : "background:rgba(239,68,68,.15);color:var(--red)"}">${esc(oper || "?")}${reason ? ` · ${esc(reason)}` : ""}</span>`;
    };
    const isBad = (x) => x.admin !== "down" && !["up", "operational", "active"].includes(x.oper ?? x.state);
    const tabs = [
      ["svc", t("v73NkTabSvc", "Services")], ["sap", "SAPs"], ["bind", t("v73NkTabBind", "SDP bindings")],
      ["sdp", "SDPs"], ["lsp", "LSPs"], ["sig", "LDP / RSVP"], ["ev", t("v73NkTabEvents", "Changes")],
    ];
    const H = {
      name: t("v73NkColName", "Name"), type: t("v73NkColType", "Type"), state: t("v73NkColState", "State"), node: t("v73NkColRouter", "Router"),
      traffic: t("v73NkColTraffic", "Traffic in / out"), drops: t("v73NkColDrops", "Dropped in / out"), labels: t("v73NkColLabels", "VC labels in / out"),
      far: t("v73NkColFarEnd", "Far end"), paths: t("v73NkColPaths", "Paths"), peer: t("v73NkColPeer", "Peer"),
    };
    const table = (head, rows) => `<table class="data-table" style="width:100%;font-size:12px"><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${rows.join("") || `<tr><td colspan="${head.length}" class="hint">—</td></tr>`}</tbody></table>`;
    const render = () => {
      const d = st.data || {};
      const hosts = Object.values(d.hosts || {});
      const all = (k) => hosts.flatMap((h) => (h[k] || []).map((x) => ({ ...x, _node: h.name || h.host })));
      const q = st.q.trim().toLowerCase();
      const pick = (arr) => {
        let out = arr.filter((x) => !q || JSON.stringify(x).toLowerCase().includes(q));
        if (st.bad) out = out.filter((x) => isBad(x) || x.mtuMismatch);
        return out;
      };
      const cap = (arr) => arr.slice(0, 500);
      let body = "";
      let shown = 0, total = 0;
      const count = (arr) => { total = arr.length; shown = Math.min(500, arr.length); return cap(arr); };
      if (st.tab === "svc") {
        body = table([H.node, "ID", H.name, H.type, "MTU", "SAPs", "SDPs", H.state], count(pick(all("services"))).map((x) =>
          `<tr><td>${esc(x._node)}</td><td>${esc(x.id)}</td><td>${esc(x.name)}${x.descr ? `<div class="hint">${esc(x.descr)}</div>` : ""}</td><td>${esc(x.type)}</td><td>${esc(x.mtu || "—")}</td><td>${esc(x.saps)}</td><td>${esc(x.sdps)}</td><td>${pill(x.admin, x.oper)}</td></tr>`));
      } else if (st.tab === "sap") {
        body = table([H.node, "SAP", t("v73NkTabSvc", "Services"), "QoS in/out", H.traffic, H.drops, H.state], count(pick(all("saps"))).map((x) => {
          const qd = (x.queues || []).filter((qq) => qq.dropOctets > 0).map((qq) => `${qq.dir} q${qq.queue}: ${fmtOct(qq.dropOctets)}`).join(", ");
          return `<tr><td>${esc(x._node)}</td><td><code>${esc(x.sap)}</code>${x.descr ? `<div class="hint">${esc(x.descr)}</div>` : ""}</td><td>${esc(x.service)}</td><td>${esc(x.ingQos)} / ${esc(x.egrQos)}</td><td>${fmtBps(x.inBps)} / ${fmtBps(x.outBps)}<div class="hint">${fmtOct(x.inOctets)} / ${fmtOct(x.outOctets)}</div></td><td>${fmtOct(x.inDropOctets)} / ${fmtOct(x.outDropOctets)}${qd ? `<div class="hint">${esc(qd)}</div>` : ""}</td><td>${pill(x.admin, x.oper, x.operReason)}</td></tr>`;
        }));
      } else if (st.tab === "bind") {
        body = table([H.node, "SDP:VC", t("v73NkTabSvc", "Services"), H.type, H.far, H.labels, H.traffic, H.state], count(pick(all("sdpBinds"))).map((x) =>
          `<tr><td>${esc(x._node)}</td><td><code>${esc(x.bind)}</code></td><td>${esc(x.service)}</td><td>${esc(x.type)} · ${esc(x.vcType)}</td><td>${esc(x.farEnd || "—")}</td><td>${esc(x.ingLabel)} / ${esc(x.egrLabel)}</td><td>${fmtBps(x.inBps)} / ${fmtBps(x.outBps)}</td><td>${pill(x.admin, x.oper)}${x.mtuMismatch ? ` <span class="badge" style="background:rgba(245,158,11,.18);color:var(--amber)">${esc(t("v73NkMtu", "MTU mismatch"))}</span>` : ""}${(x.flags || []).length ? `<div class="hint">${esc(x.flags.join(", "))}</div>` : ""}</td></tr>`));
      } else if (st.tab === "sdp") {
        body = table([H.node, "SDP", H.far, H.type, "MTU", H.state], count(pick(all("sdps"))).map((x) =>
          `<tr><td>${esc(x._node)}</td><td>${esc(x.id)}${x.descr ? `<div class="hint">${esc(x.descr)}</div>` : ""}</td><td>${esc(x.farEnd || "—")}</td><td>${esc(x.delivery)}</td><td>${esc(x.operMtu || "—")} / ${esc(x.adminMtu || "auto")}</td><td>${pill(x.admin, x.oper, x.operReason)}${(x.flags || []).length ? `<div class="hint">${esc(x.flags.join(", "))}</div>` : ""}</td></tr>`));
      } else if (st.tab === "lsp") {
        body = table([H.node, "LSP", H.type, H.far, H.paths, H.state], count(pick(all("lsps"))).map((x) =>
          `<tr><td>${esc(x._node)}</td><td>${esc(x.name)}${x.adaptive || x.autoBandwidth ? `<div class="hint">${x.adaptive ? "adaptive" : ""}${x.adaptive && x.autoBandwidth ? " · " : ""}${x.autoBandwidth ? "auto-bandwidth" : ""}</div>` : ""}</td><td>${esc(x.type)}</td><td>${esc(x.from || "?")} → ${esc(x.to || "?")}</td><td>${(x.paths || []).map((pth) => `<div>${esc(pth.type)}: ${esc(pth.state)} · ${esc(pth.oper)} · ${esc(pth.operBwMbps || pth.bwMbps || 0)} Mb/s${pth.failCode > 1 ? ` · fail ${esc(pth.failCode)}` : ""}</div>`).join("") || "—"}</td><td>${pill(x.admin, x.oper)}</td></tr>`));
      } else if (st.tab === "sig") {
        const ldp = pick(all("ldpSessions").map((x) => ({ ...x, oper: x.state })));
        const rs = pick(all("rsvpSessions").map((x) => ({ ...x, oper: x.state })));
        const rn = pick(all("rsvpNeighbors"));
        total = ldp.length + rs.length + rn.length; shown = Math.min(500, ldp.length) + Math.min(500, rs.length) + Math.min(500, rn.length);
        body = `<h4 style="margin:6px 0">LDP</h4>` + table([H.node, H.peer, H.type, H.state], cap(ldp).map((x) => `<tr><td>${esc(x._node)}</td><td>${esc(x.peer)}${x.peerAddr ? ` · ${esc(x.peerAddr)}` : ""}</td><td>${esc(x.adjacency || "—")}</td><td>${pill("up", x.state)}</td></tr>`))
          + `<h4 style="margin:10px 0 6px">RSVP</h4>` + table([H.node, H.name, H.far, H.state], cap(rs).map((x) => `<tr><td>${esc(x._node)}</td><td>${esc(x.name)}</td><td>${esc(x.endpoint || "—")}</td><td>${pill("up", x.state)}</td></tr>`))
          + table([H.node, H.peer, "IF", H.state], cap(rn).map((x) => `<tr><td>${esc(x._node)}</td><td>${esc(x.address)}</td><td>${esc(x.interface || x.ifIndex)}</td><td>${pill("up", x.oper)}</td></tr>`));
      } else {
        const ev = (d.events || []).filter((e) => !q || JSON.stringify(e).toLowerCase().includes(q));
        total = ev.length; shown = Math.min(500, ev.length);
        body = table(["", H.node, ""], cap(ev).map((e) => `<tr><td style="white-space:nowrap">${esc(fmtWhen(e.ts))}</td><td>${esc(e.node)}</td><td><span style="color:${e.severity === "critical" ? "var(--red)" : e.severity === "warn" ? "var(--amber)" : "var(--green)"}">●</span> ${esc(e.summary)}</td></tr>`));
      }
      const notes = hosts.map((h) => {
        const miss = Object.entries(h.answered || {}).filter(([, v]) => !v).map(([k]) => k);
        const polled = t("v73NkPolled", "Polled {t}").replace("{t}", fmtWhen(h.polledAt));
        const old = h.failed?.length ? ` · ⚠ ${esc(serverText("nkOld", "no answer this time, last known state shown: {t}", { t: h.failed.join(", ") }))}` : "";
        const bad = h.error ? `⚠ ${esc(errorText(h))}<br>` : "";
        if (!h.polledAt) return bad || esc(h.name || h.host);
        return `${bad}${esc(h.name || h.host)} · ${esc(polled)}${old}${miss.length ? ` · ${esc(t("v73NkNotAnswered", "not answered: {t}").replace("{t}", miss.join(", ")))}` : ""}`;
      }).join("<br>");
      modal.querySelector("#v73-nk-body").innerHTML = hosts.length
        ? `<div class="hint" style="margin-bottom:6px">${notes}</div>${total > shown ? `<div class="hint">${esc(t("v73NkShowing", "Showing {n} of {t}").replace("{n}", shown).replace("{t}", total))}</div>` : ""}${body}`
        : st.error ? `<p class="hint">⚠ ${esc(st.error)}</p>` : `<p class="hint">${esc(t("v73NkNoData", "No data yet. Save the settings and press Sync Nokia Now (SR OS mode)."))}</p>`;
      modal.querySelectorAll("[data-nk-tab]").forEach((b) => b.classList.toggle("primary", b.dataset.nkTab === st.tab));
    };
    modal.innerHTML = `
      <div class="modal-card" style="max-width:1180px;width:96%;max-height:90vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>📊 ${esc(t("v73NkSvcTitle", "Nokia SR OS services"))}</h3>
          <button type="button" class="btn xs" id="v73-nk-close">✕</button>
        </div>
        <div style="padding:10px 14px;display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          ${tabs.map(([k, l]) => `<button type="button" class="btn xs" data-nk-tab="${k}">${esc(l)}</button>`).join("")}
          <input id="v73-nk-q" type="search" placeholder="${esc(t("v73NkFilter", "Filter…"))}" style="margin-left:auto;width:180px" />
          <label class="chk" style="margin:0"><input type="checkbox" id="v73-nk-bad" /><span>${esc(t("v73NkProblems", "Only problems"))}</span></label>
          <button type="button" class="btn xs" id="v73-nk-refresh">↻ ${esc(t("v73NkRefresh", "Refresh"))}</button>
        </div>
        <div id="v73-nk-body" style="padding:0 14px 14px;overflow:auto"></div>
      </div>`;
    modal.classList.add("open");
    modal.querySelector("#v73-nk-close").addEventListener("click", () => modal.classList.remove("open"));
    modal.querySelectorAll("[data-nk-tab]").forEach((b) => b.addEventListener("click", () => { st.tab = b.dataset.nkTab; render(); }));
    modal.querySelector("#v73-nk-q").addEventListener("input", (e) => { st.q = e.target.value; render(); });
    modal.querySelector("#v73-nk-bad").addEventListener("change", (e) => { st.bad = e.target.checked; render(); });
    const load = async () => {
      try {
        st.data = await fetchJson("/api/v24/nokia/services", { headers: authHeaders() });
        st.error = "";
      } catch (e) {
        st.data = { hosts: {}, events: [] };
        st.error = trMsg(e.message || e);
      }
      render();
    };
    modal.querySelector("#v73-nk-refresh").addEventListener("click", load);
    await load();
  }

  // Builds the card again and keeps what is typed in it.
  function remount() {
    const savedNokia = {
      mode: document.getElementById("v24-nokia-mode")?.value,
      host: document.getElementById("v24-nokia-host")?.value,
      port: document.getElementById("v24-nokia-port")?.value,
      user: document.getElementById("v24-nokia-user")?.value,
      pass: document.getElementById("v24-nokia-pass")?.value,
      tok: document.getElementById("v24-nokia-tok")?.value,
      community: document.getElementById("v24-nokia-community")?.value,
    };
    document.getElementById("settings-nokia-card")?.remove();
    mount();
    if (savedNokia.mode && document.getElementById("v24-nokia-mode")) {
      document.getElementById("v24-nokia-mode").value = savedNokia.mode;
      document.getElementById("v24-nokia-mode").dispatchEvent(new Event("change"));
    }
    if (savedNokia.host && document.getElementById("v24-nokia-host")) document.getElementById("v24-nokia-host").value = savedNokia.host;
    if (savedNokia.port && document.getElementById("v24-nokia-port")) document.getElementById("v24-nokia-port").value = savedNokia.port;
    if (savedNokia.user && document.getElementById("v24-nokia-user")) document.getElementById("v24-nokia-user").value = savedNokia.user;
    if (savedNokia.pass && document.getElementById("v24-nokia-pass")) document.getElementById("v24-nokia-pass").value = savedNokia.pass;
    if (savedNokia.tok && document.getElementById("v24-nokia-tok")) document.getElementById("v24-nokia-tok").value = savedNokia.tok;
    if (savedNokia.community && document.getElementById("v24-nokia-community")) document.getElementById("v24-nokia-community").value = savedNokia.community;
  }

  function boot() {
    mount();
    window.addEventListener("lanmap:signed-in", () => fillNokia());
    window.addEventListener("lanmap:langchange", remount);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 150));
  else setTimeout(boot, 150);
})();
