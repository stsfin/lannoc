/* Z9 Control Center — Mobile page (/mobile): shared state, helpers, labels, navigation, and data loader. */
(() => {
  "use strict";

  try {
    const lang = (localStorage.getItem("lanmap_lang_v1") || "en").toLowerCase();
    if (lang !== "en") window.Z9I18n?.setLang?.(lang, { silent: true });
  } catch (_) {}

  const t = (k, fb) => (window.Z9I18n?.t ? window.Z9I18n.t("ui." + k, fb) : fb);
  const ico = (name, sz = 15) => (window.Z9Icons?.svgIcon ? window.Z9Icons.svgIcon(name, sz) : "");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const $ = (id) => document.getElementById(id);
  const setHtml = (id, html) => { const el = $(id); if (el) el.innerHTML = html; };
  const setTxt = (id, txt) => { const el = $(id); if (el) el.textContent = txt; };

  const ago = (ts) => {
    const d = (Date.now() - (typeof ts === "number" ? ts * (ts < 1e12 ? 1000 : 1) : Date.parse(ts))) / 1000;
    if (!isFinite(d)) return "";
    if (d < 90) return t("mobNow", "just now");
    if (d < 5400) return Math.round(d / 60) + " " + t("mobMin", "min ago");
    if (d < 129600) return Math.round(d / 3600) + " " + t("mobHours", "h ago");
    return Math.round(d / 86400) + " " + t("mobDays", "d ago");
  };

  let toastTimer = null;
  const toast = (msg) => {
    const el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 3000);
  };

  const errText = (j, fallback) => {
    if (j && j.error_key) {
      let s = t(j.error_key, j.error || fallback);
      Object.entries(j.error_params || {}).forEach(([k, v]) => { s = s.replaceAll("{" + k + "}", String(v)); });
      return s;
    }
    return (j && j.error) || fallback;
  };

  const go = (pane) => {
    document.querySelectorAll("#m-bnav button").forEach((x) => x.classList.toggle("active", x.dataset.pane === pane));
    document.querySelectorAll(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === pane));
    window.scrollTo(0, 0);
  };

  const S = {
    nodes: [], agents: [], tickets: [], events: [], storms: [], flows: [], inbox: [],
    devFilter: "problems", openDev: "", agentsDenied: "", ticketsDenied: "",
    session: 1, // counts up with every sign-in and sign-out, so that answers of the one before are dropped
  };
  const clearState = () => {
    S.nodes = []; S.agents = []; S.tickets = []; S.events = []; S.storms = []; S.flows = []; S.inbox = []; S.openDev = "";
    S.session += 1;
  };

  const nodeState = (n) => (n.online === true ? "up" : (n.online === false ? "down" : "unknown"));
  const INFRA = new Set(["router", "gateway", "firewall", "switch", "server", "nas", "ap", "modem"]);
  const isInfra = (n) => !!(n.critical || n.isCritical || INFRA.has(String(n.category || n.type || "").toLowerCase()));
  const firstIp = (n) => (n.ips && n.ips[0]) || n.ip || "";
  const tel = (a) => a.telemetry || {};
  const worstDisk = (a) => Math.max(0, ...((tel(a).disks || []).map((d) => Number(d.used_pct) || 0)));
  const agentIssues = (a) => {
    const out = [];
    const tl = tel(a);
    if (!a.online) out.push(["err", t("mobAgOffline", "offline")]);
    if (tl.antivirus_active === false) out.push(["err", t("mobAvOff", "antivirus off")]);
    if (worstDisk(a) >= 90) out.push(["warn", t("mobDiskFull", "disk") + " " + Math.round(worstDisk(a)) + "%"]);
    if ((Number(tl.security_updates) || 0) > 0) out.push(["warn", tl.security_updates + " " + t("mobSecUpd", "security updates")]);
    if (tl.reboot_pending === true) out.push(["warn", t("commonRebootPending", "Reboot pending")]);
    return out;
  };
  const openTickets = () => S.tickets.filter((x) => !["resolved", "closed"].includes(x.status));

  function applyLabels() {
    setHtml("m-title", ico("zap", 18) + "Z9 Control Center");
    setHtml("m-refresh", ico("refresh", 14));
    setHtml("m-desktop-btn", ico("map", 14) + esc(t("mobDesktop", "Desktop")));
    setHtml("m-sec-status", ico("radio", 15) + esc(t("mobNetwork", "Network")));
    setHtml("m-check-now", ico("activity", 14) + esc(t("mobCheckNow", "Check now")));
    setTxt("m-lbl-online", t("commonMobOnline", "Online"));
    setTxt("m-lbl-offline", t("mobOffline", "Offline"));
    setTxt("m-lbl-unknown", t("commonStUnknown", "Unknown"));
    setTxt("m-lbl-agents", t("mobAgentsOn", "Agents online"));
    setHtml("m-sec-attn", ico("alert", 15) + esc(t("mobAttention", "Needs attention")));
    setHtml("m-sec-recent", ico("clock", 15) + esc(t("mobRecent", "Recent changes")));
    setHtml("m-sec-flows", ico("zap", 15) + esc(t("mobFlows", "Automation flows")));
    setHtml("m-sec-devices", ico("radio", 15) + esc(t("mobDevices", "Devices")));
    $("m-dev-search").placeholder = t("mobDevSearch", "Name, IP, MAC, vendor or room…");
    setHtml("m-sec-calc", ico("grid", 15) + esc(t("mobCalcTitle", "Subnet calculator")));
    $("m-calc-in").placeholder = t("mobCalcPh", "e.g. 10.0.4.17/22 or 10.0.4.17 255.255.252.0");
    setHtml("m-sec-rmm", ico("monitor", 15) + esc(t("mobRmm", "RMM endpoints")));
    $("m-rmm-search").placeholder = t("mobRmmSearch", "Host name, IP, OS, customer…");
    setHtml("m-sec-tkt", ico("tag", 15) + esc(t("mobNewTkt", "New ticket")));
    $("m-tkt-subj").placeholder = t("mobTktSubj", "What happened? (e.g. Replaced SFP+ module on Core-SW1)");
    $("m-tkt-desc").placeholder = t("mobTktDesc", "Details, affected device…");
    $("m-tkt-kind").innerHTML = `<option value="incident">${esc(t("mobKindInc", "Incident"))}</option><option value="change">${esc(t("mobKindChg", "Change request"))}</option>`;
    $("m-tkt-prio").innerHTML = [["low", "mobPrLow", "Low"], ["medium", "mobPrMed", "Medium"], ["high", "mobPrHigh", "High"], ["critical", "mobPrCrit", "Critical"]]
      .map(([v, k, fb]) => `<option value="${v}"${v === "medium" ? " selected" : ""}>${esc(t(k, fb))}</option>`).join("");
    setTxt("m-tkt-submit", t("mobCreateTkt", "Create ticket"));
    setHtml("m-sec-open", ico("file", 15) + esc(t("commonMobOpenTkts", "Open tickets")));
    setHtml("m-sec-alerts", ico("bell", 15) + esc(t("mobAlerts", "Alerts")));
    setTxt("m-push-test", t("mobTestAlert", "Send test"));
    setHtml("m-sec-qr", ico("box", 15) + esc(t("mobQr", "QR labels")));
    setTxt("m-qr-hint", t("mobQrHint", "Print QR labels for racks, switches and cables. Scanning one opens that device here."));
    setTxt("m-qr-open", t("mobQrOpen", "Open printable labels ↗"));
    setHtml("ni-ov", ico("activity", 17)); setTxt("nl-ov", t("mobTabOverview", "Overview"));
    setHtml("ni-dv", ico("radio", 17)); setTxt("nl-dv", t("mobDevices", "Devices"));
    setHtml("ni-fl", ico("monitor", 17)); setTxt("nl-fl", t("mobTabFleet", "Fleet"));
    setHtml("ni-tk", ico("tag", 17)); setTxt("nl-tk", t("mobTabTickets", "Tickets"));
    document.title = "Z9 Control Center — " + t("mobTitle", "Mobile");
  }

  let loading = 0; // the session that is being loaded
  async function load() {
    const session = S.session;
    if (loading === session) return;
    loading = session;
    const M = window.Z9Mobile;
    $("m-qr-open").href = "/api/v60/cable-qr-labels?title=" + encodeURIComponent(t("timeTravelQrLabels", "Print cable & rack QR labels"));
    const denied = (e) => (e && e.auth ? t("mobNeedPin", "Sign in with the Admin PIN first.") : (e ? e.message : ""));
    try {
      const [topo, qa, hist, rmm, tk, storms] = await Promise.allSettled([
        M.api("/api/topology"), M.api("/api/v43/quick-actions"), M.api("/api/history"),
        M.api("/api/v56/rmm-agent/list"), M.api("/api/v57/tickets?status=all"), M.api("/api/v60/packet-storm/events"),
      ]);
      if (session !== S.session) return;
      if (topo.status === "fulfilled") {
        S.nodes = (topo.value.nodes || []).filter((n) => n && n.id);
        const calc = $("m-calc-in");
        if (!calc.value && topo.value.meta?.subnet) calc.value = topo.value.meta.subnet;
      } else {
        toast("⚠ " + denied(topo.reason));
      }
      if (qa.status === "fulfilled") {
        S.flows = qa.value.flows || [];
        S.inbox = (qa.value.push && qa.value.push.inbox) || [];
        M.showNewAlerts?.().catch(() => {});
      }
      if (hist.status === "fulfilled") S.events = hist.value.events || [];
      S.agentsDenied = rmm.status === "rejected" ? denied(rmm.reason) : "";
      if (rmm.status === "fulfilled") S.agents = rmm.value.agents || [];
      S.ticketsDenied = tk.status === "rejected" ? denied(tk.reason) : "";
      if (tk.status === "fulfilled") S.tickets = tk.value.tickets || [];
      if (storms.status === "fulfilled") S.storms = storms.value.events || [];
      M.renderOverview?.();
      M.renderDevices?.();
      M.renderFleet?.();
      M.renderTickets?.();
      M.renderCalc?.();
    } finally {
      if (loading === session) loading = 0;
    }
  }

  function boot() {
    const M = window.Z9Mobile;
    applyLabels();
    document.querySelectorAll("#m-bnav button").forEach((b) => b.addEventListener("click", () => go(b.dataset.pane)));
    $("m-refresh")?.addEventListener("click", load);
    $("m-qr-open")?.addEventListener("click", async (ev) => {
      ev.preventDefault();
      const url = $("m-qr-open").getAttribute("href");
      if (!url) return;
      try {
        const r = await fetch(url, { headers: M.headers(), credentials: "same-origin" });
        if (!r.ok) {
          toast("⚠ " + (r.status === 401 ? t("mobNeedPin", "Sign in with the Admin PIN first.") : `HTTP ${r.status}`));
          return;
        }
        const html = await r.text();
        const blobUrl = URL.createObjectURL(new Blob([html], { type: "text/html;charset=utf-8" }));
        window.open(blobUrl, "_blank", "noopener");
        setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
      } catch (e) {
        toast("⚠ " + e.message);
      }
    });
    if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
    M.showAuth?.();
    const devParam = new URLSearchParams(location.search).get("device");
    load().then(() => { if (devParam) M.showDevice?.(devParam); });
    setInterval(() => { if (!document.hidden) load(); }, 20000);
  }

  window.Z9Mobile = {
    t, ico, esc, $, setHtml, setTxt, ago, toast, errText, go, S, clearState,
    nodeState, isInfra, firstIp, tel, worstDisk, agentIssues, openTickets, load, boot,
  };
})();
