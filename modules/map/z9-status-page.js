/* Settings from before 5.41 move to their new names (same lines in network-map, mobile, setup and the status page) */[()=>localStorage,()=>sessionStorage].forEach((g)=>{try{const s=g();Object.keys(s).forEach((k)=>{const m=/^(?:lanmap|lannoc)([_.].+)$/.exec(k);if(m){const v=s.getItem(k);s.removeItem(k);s.setItem("z9"+m[1],v);}});}catch(_){}});
/* The public status page (/status): its texts in the viewer's language, and its settings behind the gear. */
(function(){
  // "Updated" in the viewer's own time zone and date style (Settings > My preferences), not server UTC.
  try {
    var u = document.getElementById("st-upd-ts");
    if (u && window.Z9I18n && window.Z9I18n.formatDateTime) u.textContent = window.Z9I18n.formatDateTime(Number(u.dataset.ts));
  } catch(e) {}
})();
(function(){
  try {
    var l = (localStorage.getItem("z9_lang_v1") || "en").toLowerCase();
    if (l && l !== "en" && /^[a-z]{2}$/.test(l)) {
      var s = document.createElement("script");
      s.src = "/lang/z9-i18n-" + l + ".js";
      s.onload = function() {
        try {
          window.Z9I18n && window.Z9I18n.setLang && window.Z9I18n.setLang(l, { silent: true });
          var tr = function(k, fb){ return (window.Z9I18n && window.Z9I18n.t) ? window.Z9I18n.t("ui." + k, fb) : fb; };
          var onTxt = tr("commonOnlineLbl", "Online");
          var offTxt = tr("commonOfflineLbl", "Offline");
          var opTxt = tr("stPageOperational", "Operational");
          var sub = document.getElementById("st-sub");
          if (sub && sub.textContent.trim() === "Live Network & Service Status") sub.textContent = tr("stPageSub", "Live Network & Service Status");
          var upd = document.getElementById("st-upd-lbl");
          if (upd) upd.textContent = tr("stPageUpdated", "Updated");
          var cnt = document.getElementById("st-online-cnt");
          if (cnt) cnt.textContent = cnt.textContent.replace("Online", onTxt);
          var b = document.getElementById("st-banner");
          if (b) {
            if (b.dataset.state === "ok") b.textContent = "✓ " + tr("stPageAllOk", "All Systems Operational");
            else if (b.dataset.state === "unknown") b.textContent = "… " + tr("stNotChecked", "Nothing has been checked yet");
            else b.textContent = "⚠ " + (b.dataset.offCnt || "0") + " " + tr("stPageDevOff", "Device(s) Currently Offline");
          }
          var hi = document.getElementById("st-hdr-infra");
          if (hi) hi.textContent = tr("stPageInfraHdr", "Monitored Infrastructure (30-Day History)");
          var hm = document.getElementById("st-hdr-maint");
          if (hm) hm.textContent = tr("stPageMaintHdr", "Planned Maintenance Windows");
          var nd = document.getElementById("st-no-dev");
          if (nd) nd.textContent = tr("stPageNoDev", "No devices discovered yet.");
          document.querySelectorAll(".card .muted").forEach(function(el){
            if (el.textContent.trim() === "No active maintenance windows.") el.textContent = tr("stPageNoMaint", "No active maintenance windows.");
          });
          document.querySelectorAll(".pill.ok").forEach(function(el){
            var tx = el.textContent.trim();
            if (tx === "Operational") el.textContent = opTxt;
            else if (tx === "Online") el.textContent = onTxt;
          });
          document.querySelectorAll(".pill.bad").forEach(function(el){ if (el.textContent.trim() === "Offline") el.textContent = offTxt; });
          document.querySelectorAll(".pill.warn").forEach(function(el){ if (el.textContent.trim() === "Maintenance window") el.textContent = tr("commonUpcMaint", "Maintenance window"); });
          document.querySelectorAll(".st-now").forEach(function(el){ el.textContent = tr("stNow", "Now"); });
          document.querySelectorAll(".st-all").forEach(function(el){ el.textContent = tr("stAllDevices", "All devices"); });
          document.querySelectorAll(".pill.unk").forEach(function(el){ el.textContent = tr("commonStUnknown", "Unknown"); });
        } catch(e) {}
      };
      document.head.appendChild(s);
    }
  } catch(e) {}
})();

(function(){
  var KEY = "z9_status_tok_v1";
  var tok = ""; try { tok = sessionStorage.getItem(KEY) || ""; } catch (e) {}
  var paused = false;
  // Refresh every 30 s, but not while the settings are open or the tab is hidden.
  setInterval(function(){ if (!paused && !document.hidden) location.reload(); }, 30000);
  var tr = function(k, fb){ return (window.Z9I18n && window.Z9I18n.t) ? window.Z9I18n.t("ui." + k, fb) : fb; };
  var esc = function(x){ return String(x == null ? "" : x).replace(/[&<>"']/g, function(c){ return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]; }); };
  var ov = document.getElementById("st-ov"), body = ov.querySelector(".st-ov-body");
  var hdr = function(){ return {"Content-Type": "application/json", "X-Z9-Token": tok}; };
  var open = function(){ paused = true; ov.style.display = "flex"; document.getElementById("st-ov-title").textContent = tr("stPageStSetTitle", "Status page settings"); if (!tok) { try { tok = sessionStorage.getItem("z9_auth_token_v1") || localStorage.getItem("z9_admin_token_v1") || ""; } catch (e) {} } if (tok) load(); else signIn(); };
  var close = function(){ paused = false; ov.style.display = "none"; };
  document.getElementById("st-gear").addEventListener("click", open);
  document.getElementById("st-ov-close").addEventListener("click", close);
  ov.addEventListener("click", function(e){ if (e.target === ov) close(); });
  document.addEventListener("keydown", function(e){ if (e.key === "Escape" && ov.style.display === "flex") close(); });

  // With the Admin PIN right here; on a server without one, with an account on the main page.
  function signIn(){
    fetch("/api/auth/status").then(function(r){ return r.json(); }).then(function(s){
      if (s.pinEnabled && !s.moveRequired) { pinForm(""); return; }
      body.innerHTML = '<p class="muted" style="margin:0 0 10px">' + esc(tr("stPageSignIn", "Sign in to Z9 Control Center in this browser, then open this window again.")) + '</p>'
        + '<a href="/">' + esc(tr("bizAcctSignInBtn", "Sign In")) + '</a>';
    }).catch(function(){ pinForm(tr("stPageNetErr", "Could not reach Z9 Control Center.")); });
  }

  function pinForm(err){
    body.innerHTML = '<p class="muted" style="margin:0 0 8px">' + esc(tr("stPagePinHint", "Enter the Z9 Control Center Admin PIN to change which devices this page shows.")) + '</p>'
      + '<form id="st-pin-f" style="display:flex;gap:6px"><input type="password" id="st-pin" autocomplete="current-password" style="flex:1" placeholder="' + esc(tr("stPagePinPh", "Admin PIN")) + '"><button class="pri" type="submit">' + esc(tr("stPageUnlock", "Unlock")) + '</button></form>'
      + (err ? '<p style="color:#f87171;font-size:12.5px;margin:8px 0 0">' + esc(err) + '</p>' : '');
    var f = document.getElementById("st-pin-f");
    document.getElementById("st-pin").focus();
    f.addEventListener("submit", function(e){
      e.preventDefault();
      fetch("/api/auth/unlock", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({pin: document.getElementById("st-pin").value})})
        .then(function(r){ return r.json().then(function(j){ return [r, j]; }); })
        .then(function(x){
          if (!x[0].ok || !x[1].token) { pinForm(x[1].error || tr("stPagePinWrong", "Wrong PIN.")); return; }
          tok = x[1].token; try { sessionStorage.setItem(KEY, tok); } catch (e2) {}
          load();
        }).catch(function(){ pinForm(tr("stPageNetErr", "Could not reach Z9 Control Center.")); });
    });
  }

  function load(){
    body.innerHTML = '<p class="muted">…</p>';
    Promise.all([
      fetch("/api/v39/status-page/config", {headers: hdr()}),
      fetch("/api/topology", {headers: hdr()})
    ]).then(function(rs){
      if (rs[0].status === 401 || rs[1].status === 401) { tok = ""; try { sessionStorage.removeItem(KEY); } catch (e) {} signIn(); return null; }
      return Promise.all([rs[0].json(), rs[1].json()]);
    }).then(function(x){ if (x) render(x[0].config || {}, (x[1].nodes || []).filter(function(n){ return n && n.id; })); })
      .catch(function(){ body.innerHTML = '<p style="color:#f87171">' + esc(tr("stPageNetErr", "Could not reach Z9 Control Center.")) + '</p>'; });
  }

  function render(cfg, nodes){
    var custom = cfg.filterMode === "custom";
    var inc = new Set(cfg.includeIds || []), exc = new Set(cfg.excludeIds || []);
    nodes.sort(function(a, b){ return String(a.label || a.id).localeCompare(String(b.label || b.id)); });
    var modes = [["all", tr("stPageModeAll", "All devices")], ["critical_only", tr("stPageModeCrit", "Only critical and infrastructure devices")], ["online_only", tr("stPageModeOn", "Only devices that are online")], ["offline_only", tr("stPageModeOff", "Only devices that are offline")], ["custom", tr("stPageModeCustom", "Only the devices ticked below")]];
    body.innerHTML =
      '<label class="muted" for="st-c-title">' + esc(tr("stPageTitleLbl", "Page title")) + '</label><input id="st-c-title" style="width:100%;margin:2px 0 8px" value="' + esc(cfg.title || "") + '">'
      + '<label class="muted" for="st-c-mode">' + esc(tr("stPageShowLbl", "Show")) + '</label><select id="st-c-mode" style="width:100%;margin:2px 0 8px">' + modes.map(function(m){ return '<option value="' + m[0] + '"' + (cfg.filterMode === m[0] ? " selected" : "") + '>' + esc(m[1]) + '</option>'; }).join("") + '</select>'
      + '<div style="display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12.5px;margin-bottom:8px">'
      + '<label><input type="checkbox" id="st-c-on"' + (cfg.showOnline !== false ? " checked" : "") + '> ' + esc(tr("stPageShowOn", "List online devices")) + '</label>'
      + '<label><input type="checkbox" id="st-c-off"' + (cfg.showOffline !== false ? " checked" : "") + '> ' + esc(tr("stPageShowOff", "List offline devices")) + '</label>'
      + '<label><input type="checkbox" id="st-c-ips"' + (cfg.showIps ? " checked" : "") + '> ' + esc(tr("stPageShowIps", "Show IP addresses")) + '</label>'
      + '<label>' + esc(tr("stPageMax", "At most")) + ' <input type="number" id="st-c-max" min="1" max="500" value="' + esc(cfg.maxDevices || 100) + '" style="width:70px"></label></div>'
      + '<div class="muted" id="st-c-listhint"></div>'
      + '<input id="st-c-q" type="search" style="width:100%;margin-top:6px" placeholder="' + esc(tr("stPageSearch", "Search devices…")) + '">'
      + '<div style="display:flex;gap:6px;margin-top:6px"><button type="button" id="st-c-all">' + esc(tr("stPageTickAll", "Tick all")) + '</button><button type="button" id="st-c-none">' + esc(tr("stPageTickNone", "Untick all")) + '</button></div>'
      + '<div class="st-devs">' + nodes.map(function(n){
          var on = custom ? inc.has(n.id) : !exc.has(n.id);
          var st = n.online === true ? "●" : (n.online === false ? "○" : "·");
          return '<label data-q="' + esc(((n.label || "") + " " + (n.ips || []).join(" ") + " " + (n.room || "")).toLowerCase()) + '"><input type="checkbox" value="' + esc(n.id) + '"' + (on ? " checked" : "") + '> <span title="' + (n.online === true ? "online" : n.online === false ? "offline" : "unknown") + '">' + st + '</span> ' + esc(n.label || n.id) + ' <span class="muted">' + esc((n.ips || [])[0] || "") + ' ' + esc(n.room || "") + '</span></label>';
        }).join("") + '</div>'
      + '<div style="display:flex;gap:6px;justify-content:space-between;margin-top:10px;flex-wrap:wrap"><button type="button" id="st-c-lock">' + esc(tr("stPageLock", "Lock")) + '</button><span><span class="muted" id="st-c-msg"></span> <button type="button" class="pri" id="st-c-save">' + esc(tr("stPageSave", "Save")) + '</button></span></div>';
    var modeSel = document.getElementById("st-c-mode");
    var hint = function(){ document.getElementById("st-c-listhint").textContent = modeSel.value === "custom" ? tr("stPageHintCustom", "Ticked devices are shown; nothing else is.") : tr("stPageHintExclude", "Unticked devices are never shown (excluded)."); };
    modeSel.addEventListener("change", hint); hint();
    document.getElementById("st-c-q").addEventListener("input", function(e){ var q = e.target.value.toLowerCase(); body.querySelectorAll(".st-devs label").forEach(function(l){ l.style.display = l.dataset.q.indexOf(q) >= 0 ? "" : "none"; }); });
    var tick = function(v){ body.querySelectorAll(".st-devs label").forEach(function(l){ if (l.style.display !== "none") l.querySelector("input").checked = v; }); };
    document.getElementById("st-c-all").addEventListener("click", function(){ tick(true); });
    document.getElementById("st-c-none").addEventListener("click", function(){ tick(false); });
    document.getElementById("st-c-lock").addEventListener("click", function(){ tok = ""; try { sessionStorage.removeItem(KEY); } catch (e) {} close(); });
    document.getElementById("st-c-save").addEventListener("click", function(){
      var boxes = Array.prototype.slice.call(body.querySelectorAll(".st-devs input"));
      var isCustom = modeSel.value === "custom";
      var payload = {
        title: document.getElementById("st-c-title").value.trim(),
        filterMode: modeSel.value,
        showOnline: document.getElementById("st-c-on").checked,
        showOffline: document.getElementById("st-c-off").checked,
        showIps: document.getElementById("st-c-ips").checked,
        maxDevices: parseInt(document.getElementById("st-c-max").value || "100", 10),
        includeIds: isCustom ? boxes.filter(function(b){ return b.checked; }).map(function(b){ return b.value; }) : (cfg.includeIds || []),
        excludeIds: isCustom ? (cfg.excludeIds || []) : boxes.filter(function(b){ return !b.checked; }).map(function(b){ return b.value; })
      };
      fetch("/api/v39/status-page/config", {method: "POST", headers: hdr(), body: JSON.stringify(payload)})
        .then(function(r){ return r.json().then(function(j){ return [r, j]; }); })
        .then(function(x){
          if (x[0].status === 401) { tok = ""; signIn(); return; }
          if (!x[1].ok) { document.getElementById("st-c-msg").textContent = "❌ " + (x[1].error || x[0].status); return; }
          paused = false; location.reload();
        });
    });
  }
})();
