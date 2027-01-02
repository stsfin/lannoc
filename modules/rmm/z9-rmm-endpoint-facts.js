/* Z9 Control Center — What an endpoint's report says: its versions, updates, alerts, protection and place, and the badges for them. */
(() => {
  "use strict";

  const { t, esc, ico } = window.Z9Core;
  const { S, hasRmmPerm } = window.Z9RmmStore;

  // Mac endpoints: the native agent reports "macos", the Python agent "darwin".
  const isMacAgent = (a) => /mac|darwin/i.test(String(a?.os || ""));
  // Remote Desktop on a Mac needs an agent with the Mac helper (reports the "mac-rd" feature).
  const macRdReady = (a) => (a?.features || []).includes("mac-rd");

  // The map device an endpoint belongs to: linked node ID, else matching IP/source_ip, MAC, or hostname.
  function mapNodeForAgent(a) {
    const nodes = window.Z9App?.getData?.()?.nodes || [];
    if (!a || !nodes.length) return null;
    if (a.linked_topology_node_id) {
      const n = nodes.find((x) => String(x.id) === String(a.linked_topology_node_id));
      if (n) return n;
    }
    const candIps = [a.ip, a.source_ip].map((s) => String(s || "").trim().toLowerCase()).filter(Boolean);
    if (candIps.length) {
      const byIp = nodes.find((x) => (x.ips || []).some((ip) => candIps.includes(String(ip || "").trim().toLowerCase())));
      if (byIp) return byIp;
    }
    const mac = String(a.mac || "").trim().toLowerCase();
    if (mac) {
      const byMac = nodes.find((x) => String(x.mac || "").trim().toLowerCase() === mac);
      if (byMac) return byMac;
    }
    const host = String(a.hostname || "").trim().toLowerCase();
    if (host) {
      const byHost = nodes.find((x) => {
        const lbl = String(x.label || "").trim().toLowerCase();
        const dhcp = String(x.dhcpName || "").trim().toLowerCase();
        return (lbl && lbl === host) || (dhcp && dhcp === host);
      });
      if (byHost) return byHost;
    }
    return null;
  }
  // Site, building, room and floor: the endpoint's own value (set in RMM) wins, else the map device's.
  function agentLocation(a) {
    const own = (a && typeof a.location === "object" && a.location) || {};
    const node = mapNodeForAgent(a);
    const pick = (ownVal, nodeKey) => {
      const v = String(ownVal || "").trim();
      if (v) return { v, src: "rmm" };
      const m = node ? String(node[nodeKey] || "").trim() : "";
      return m ? { v: m, src: "map" } : { v: "", src: "" };
    };
    return { site: pick(a?.site, "site"), building: pick(own.building, "building"), room: pick(own.room, "room"), floor: pick(own.floor, "floor"), node };
  }
  const locText = (loc) => [loc.building.v, loc.room.v, loc.floor.v].filter(Boolean).join(" · ");

  function fmtUptimeShort(sec) {
    sec = Math.max(0, Number(sec) || 0);
    const d = Math.floor(sec / 86400), h = Math.floor((sec % 86400) / 3600), m = Math.floor((sec % 3600) / 60);
    return d ? `${d}d ${h}h` : (h ? `${h}h ${m}m` : `${m}m`);
  }

  function latestAgentVer() {
    const polV = String(S.autoUpdate.target_version || "").replace(/^v/i, "").trim();
    if (polV) return polV;
    const bdg = (document.getElementById("app-version-badge")?.textContent || "").replace(/^v/i, "").trim();
    return bdg || "0"; // not known: no agent is called too old
  }

  const cmpVer = (a, b) => {
    const pa = String(a || "0").replace(/^v/i, "").split("-")[0].split(".").map((n) => parseInt(n, 10) || 0);
    const pb = String(b || "0").replace(/^v/i, "").split("-")[0].split(".").map((n) => parseInt(n, 10) || 0);
    for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
      if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0);
    }
    return 0;
  };
  // Oldest agent allowed to run remote desktop / web terminal; keep in step with
  // MIN_INTERACTIVE_AGENT_VERSION in z9_rmm_agent.py (the server refuses older agents too).
  const MIN_INTERACTIVE_AGENT = "5.10.7";
  const agentTooOldForInteractive = (ag) => cmpVer(String(ag?.agent_version || "0").replace(/^v/i, ""), MIN_INTERACTIVE_AGENT) < 0;
  const renderAgentVerBadge = (ag, showBtn) => {
    const cur = String(ag?.agent_version || "1.0.0").replace(/^v/i, "");
    const upToDate = cmpVer(cur, latestAgentVer()) >= 0;
    const col = upToDate ? "var(--green)" : "var(--red)";
    const bg = upToDate ? "rgba(34,197,94,.14)" : "rgba(239,68,68,.14)";
    const lbl = upToDate ? `v${cur}` : `v${cur} (${t("epFactAgentOutdated", "Outdated")})`;
    const tip = upToDate
      ? t("epFactAgentUpToDateTip", "Agent is running the latest version.")
      : `${t("epFactAgentOutdatedTip", "Older agent version. Latest available:")} v${latestAgentVer()}`;
    const badge = `<span title="${esc(tip)}" style="display:inline-flex;align-items:center;gap:4px;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:600;border:1px solid color-mix(in srgb, ${col} 40%, transparent);background:${bg};color:${col}"><span style="width:7px;height:7px;border-radius:50%;background:${col};display:inline-block"></span>${esc(lbl)}</span>`;
    if (showBtn && !upToDate && !ag.revoked && hasRmmPerm("rmm_agent_admin")) {
      return `${badge} <button type="button" class="btn xs" id="v56-rmm-force-upd" style="border-color:var(--red);color:var(--red)" title="${esc(t("epFactForceUpdTip", "Queue an immediate signed agent update on the next heartbeat."))}">${esc(t("epFactForceUpdBtn", "Force Update Now"))}</button>`;
    }
    return badge;
  };

  const renderWinSecBubbles = (ag) => {
    if (String(ag?.os || "").toLowerCase() !== "windows") return "";
    const tl = ag.telemetry || {};
    const encSt = String(ag.inventory?.encryption?.status || "").toLowerCase();
    const avOn = tl.antivirus_active === true;
    const blOn = tl.bitlocker_active === true || ["protected", "encrypted", "on", "active"].includes(encSt);
    const pill = (on, lbl, tip) => {
      const col = on ? "var(--green)" : "var(--red)";
      const bg = on ? "rgba(34,197,94,.14)" : "rgba(239,68,68,.14)";
      return `<span title="${esc(tip)}" style="display:inline-flex;align-items:center;gap:4px;padding:1px 7px;border-radius:999px;font-size:10px;font-weight:600;border:1px solid color-mix(in srgb, ${col} 40%, transparent);background:${bg};color:${col}"><span style="width:7px;height:7px;border-radius:50%;background:${col};display:inline-block"></span>${esc(lbl)}</span>`;
    };
    return pill(
      avOn,
      avOn ? t("epFactAvActive", "AV Active") : t("epFactAvInactive", "AV Inactive"),
      avOn ? t("epFactAvActiveTip", "Windows Antivirus real-time protection is active.") : t("epFactAvInactiveTip", "Windows Antivirus real-time protection is inactive or not reported.")
    ) + " " + pill(
      blOn,
      blOn ? t("epFactBlActive", "BitLocker Active") : t("epFactBlInactive", "BitLocker Off"),
      blOn ? t("epFactBlActiveTip", "BitLocker drive encryption is active on system drive.") : t("epFactBlInactiveTip", "BitLocker drive encryption is inactive or not reported.")
    );
  };

  // Restart waiting (Windows Update, component servicing, a rename, or Linux packages): reported by the agent.
  const renderRebootPill = (ag) => {
    const tl = ag?.telemetry || {};
    if (tl.reboot_pending !== true) return "";
    const why = (tl.reboot_reasons || []).join(", ");
    return `<span class="v24-pill warn" style="font-size:10px" title="${esc(t("epFactRebootTip", "The operating system is waiting for a restart to finish installing.") + (why ? " " + why : ""))}">↻ ${esc(t("commonRebootPending", "Reboot pending"))}</span>`;
  };

  // Identity icon on the endpoint page: Lucide-style stroke OS logo, or monitor / server icon when unknown.
  const osLogo = (ag, size = 24) => {
    const os = String(ag?.os || "").toLowerCase();
    const svg = (body) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
    if (os.startsWith("win")) {
      return svg('<rect x="3" y="4" width="8" height="7" rx="1"/><rect x="13" y="4" width="8" height="7" rx="1"/><rect x="3" y="13" width="8" height="7" rx="1"/><rect x="13" y="13" width="8" height="7" rx="1"/>');
    }
    if (os === "darwin" || os.startsWith("mac")) {
      return svg('<path d="M16.5 12.6c0-2.1 1.6-3.2 1.8-3.4-1-1.4-2.5-1.6-3.1-1.6-1.3-.1-2.5.8-3.2.8s-1.7-.8-2.8-.7c-1.4 0-2.7.9-3.4 2.1-1.5 2.6-.4 6.5 1 8.6.7 1 1.5 2.1 2.6 2.1 1 0 1.5-.7 2.7-.7s1.6.7 2.7.7c1.1 0 1.8-1 2.5-2 .8-1.2 1.1-2.3 1.1-2.4-.1 0-1.9-.8-1.9-3.5z"/><path d="M12.2 6.8c.1-1.5 1.1-2.9 2.6-3.3.1 1.5-.9 3-2.6 3.3z"/>');
    }
    if (os === "linux") {
      return svg('<path d="M8.5 7.5a3.5 3.5 0 0 1 7 0c0 1.4.4 2.4 1.3 3.7 1.1 1.6 2 3.4 2 5.3 0 1.8-1 3-2.8 3H8c-1.8 0-2.8-1.2-2.8-3 0-1.9.9-3.7 2-5.3.9-1.3 1.3-2.3 1.3-3.7z"/><path d="M9.2 16.5c0-2.1 1.2-3.7 2.8-3.7s2.8 1.6 2.8 3.7"/><path d="M10.7 8.8 12 10l1.3-1.2"/><circle cx="10.4" cy="6.6" r=".45" fill="currentColor"/><circle cx="13.6" cy="6.6" r=".45" fill="currentColor"/><path d="M6.5 21h3.5M14 21h3.5"/>');
    }
    return ico(ag?.device_role === "server" ? "server" : "monitor", size);
  };

  // What kind of computer it is: a virtual machine by its role, a server also as real hardware. "" when the endpoint does not tell.
  const deviceType = (a) => {
    const form = String(a.form_factor || "").trim(), ff = form.toLowerCase();
    if (!ff) return "";
    const server = a.device_role === "server", word = server ? t("epOverTypeServer", "Server") : t("epOverTypeDesktop", "Desktop");
    if (ff === "vm") return `${word} (VM)`;
    if (ff === "single-board") return "SBC";
    if (server || ff === "server") return `${t("epOverTypeServer", "Server")} (HW)`;
    return { laptop: t("epOverTypeLaptop", "Laptop"), desktop: word }[ff] || form;
  };
  // The same as an icon. Without a type it goes by the role. Hosts without an agent have the icon of their system.
  const deviceIcon = (a, size = 18) => {
    const form = String(a.form_factor || "").trim().toLowerCase(), server = a.device_role === "server";
    return ico(form === "vm" ? (server ? "serverCog" : "monitorCog") : form === "single-board" ? "circuitBoard" : server || form === "server" ? "server" : form === "laptop" ? "laptop" : "monitor", size);
  };
  // A TrueNAS or Proxmox host is always a server. One that doesn't name its hardware is only that.
  const hostType = (h) => deviceType({ device_role: "server", form_factor: h.formFactor }) || t("epOverTypeServer", "Server");

  // AV / disk encryption: true, false, or null when the endpoint does not report it.
  const secState = (a) => {
    const tl = a.telemetry || {};
    const encSt = String(a.inventory?.encryption?.status || "").toLowerCase();
    const isWin = String(a.os || "").toLowerCase().startsWith("win");
    const av = typeof tl.antivirus_active === "boolean" ? tl.antivirus_active : (isWin ? false : null);
    let enc = null;
    if (tl.bitlocker_active === true || ["protected", "encrypted", "on", "active"].includes(encSt)) enc = true;
    else if (["unencrypted", "off", "unprotected", "not encrypted", "decrypted"].includes(encSt) || (isWin && tl.bitlocker_active === false)) enc = false;
    return { av, enc, encMethod: a.inventory?.encryption?.method || (isWin ? "BitLocker" : "") };
  };
  const secPill = (v, onTxt, offTxt) => (v === true ? `<span class="v24-pill ok" style="font-size:10px">${esc(onTxt)}</span>`
    : (v === false ? `<span class="v24-pill err" style="font-size:10px">${esc(offTxt)}</span>` : "—"));
  const agentAlerts = (a) => {
    const tel = a.telemetry || {};
    return (tel.services || []).filter((x) => String(x.status || "").toLowerCase() !== "running").length + (tel.critical_events || []).length;
  };

  const pctLvl = (p) => (p >= 90 ? "err" : p >= 80 ? "warn" : "ok");
  const epBar = (p) => `<div class="ep-bar"><span class="${pctLvl(p)}" style="width:${Math.max(0, Math.min(100, p))}%"></span></div>`;
  const gb = (n) => (n >= 100 ? Math.round(n) : Math.round(n * 10) / 10);

  const paneHid = (p) => (S.epTab === p ? "" : "hidden");

  const kv = (k, v) => (v === "" || v == null ? "" : `<dt>${esc(k)}</dt><dd>${v}</dd>`);

  // What the parts of an endpoint's page need.
  function endpointFacts(sel) {
    const tel = sel.telemetry || {};
    const execOn = Boolean(sel.capabilities?.remote_exec);
    const disks = tel.disks || [];
    const svcs = tel.services || [];
    const evts = tel.critical_events || [];
    const inv0 = sel.inventory || {};
    const availUpd0 = tel.available_updates || [];
    const blocked0 = new Set(sel.blocked_updates || []);
    const updOpen = availUpd0.length ? availUpd0.filter((u) => !blocked0.has(u.id)).length : Number(tel.pending_updates || 0);
    const updSec = availUpd0.length ? availUpd0.filter((u) => !blocked0.has(u.id) && (u.severity === "security" || u.severity === "critical")).length : Number(tel.security_updates || 0);
    const badSvcs = svcs.filter((x) => String(x.status || "").toLowerCase() !== "running");
    const sec = secState(sel);
    const agentOutdated = cmpVer(String(sel.agent_version || "0").replace(/^v/i, ""), latestAgentVer()) < 0;
    return { sel, tel, execOn, disks, svcs, evts, inv0, updOpen, updSec, badSvcs, sec, agentOutdated };
  }

  window.Z9RmmFacts = { MIN_INTERACTIVE_AGENT, agentAlerts, agentLocation, agentTooOldForInteractive, deviceIcon, deviceType, endpointFacts, epBar, fmtUptimeShort, gb, isMacAgent, kv, latestAgentVer, locText, macRdReady, mapNodeForAgent, osLogo, paneHid, pctLvl, renderAgentVerBadge, renderRebootPill, secPill, secState, hostType };
})();
