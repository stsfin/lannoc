/* Z9 Control Center — Remote Desktop of a Windows or Mac endpoint: starts the session, keeps the connection and starts over when the computer comes back (lannoc_rmm_remote_desktop.py). The parts of the window are in lannoc-remote-desktop-*.js. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, postConfirmed, rmmHeaders, serverText, errorFrom } = window.LanMapCore;
  const API = "/api/v56/rmm-agent/rd/";
  const PARTS = ["window", "input", "picture", "liveVideo", "screens", "chat", "fileDrop", "headlessFix", "noPicture"];
  const RETRY_MS = 15000;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  async function open(ag) {
    const isMac = /mac|darwin/i.test(String(ag.os || ""));
    const title = isMac ? t("v76MacRdTitle", "Mac Remote Desktop") : t("v56RdTitle", "Windows Remote Desktop");
    const label = `${t("v68LogRd", "Remote Desktop")} (${ag.hostname})`;
    if (!(await window.ensureRmmStepUp(label, `${API}start`))) return;
    const reason = ag.device_role === "server" && ag.rd_require_consent === false
      ? t("rdReasonUnattended", "Unattended server session")
      : await window.LanMapUI.prompt(isMac ? t("v76MacRdReasonPrompt", "Reason for the remote session (shown to the Mac user in the consent dialog):") : t("v56RdReasonPrompt", "Reason for remote session (shown to the Windows user in the consent dialog):"), t("rdReasonDefault", "Remote support"), { title });
    if (reason === null) return;
    const wanted = () => ({ agent_id: ag.agent_id, operator: rmmHeaders()["X-LanMap-Rmm-Group"], reason, lang: window.LanMapI18n.getLang() });
    const stop = (sid) => postJson(`${API}stop`, { session_id: sid }).catch(() => {});
    let sess;
    try { sess = (await postConfirmed(`${API}start`, wanted(), label))?.session; } catch (e) { toast(e.message, "err"); return; }
    if (!sess) return;

    const body = document.createElement("div");
    body.style.cssText = "display:flex;flex-direction:column;gap:8px;min-width:min(860px,90vw)";
    const desk = document.createElement("div");
    desk.style.cssText = "display:flex;flex-direction:column;gap:8px";
    body.appendChild(desk);
    const $ = (id) => body.querySelector(`#${id}`);

    // What the parts share. sid changes when the session is started over.
    const rd = {
      ag, isMac, sess, sid: sess.session_id, api: API, body, $, active: true,
      screen: { w: 1920, h: 1080 }, frameSeq: -1, clipSeq: 0, liveVideo: false,
      placeholder(text) { $("v56-rd-ph").textContent = text; $("v56-rd-ph").style.display = text ? "block" : "none"; },
      focus() { rd.stage.focus({ preventScroll: true }); },
      overWs: () => ws?.readyState === WebSocket.OPEN,
      sendWs(msg) {
        if (!rd.overWs()) return false;
        try { ws.send(JSON.stringify(msg)); return true; } catch (_) { return false; }
      },
      reopen() { close(); setTimeout(() => open(ag), 250); },
    };
    let ws = null, greeted = false, started = false;
    desk.innerHTML = window.LanMapRemoteDesktopParts.markup(rd);
    Object.assign(rd, { stage: $("v56-rd-stage"), img: $("v56-rd-img"), video: $("v88-rd-video") });
    const parts = PARTS.map((name) => window.LanMapRemoteDesktopParts[name](rd) || {});
    const status = (cls, text) => { $("v56-rd-status").className = `v24-pill ${cls}`; $("v56-rd-status").textContent = text; };

    const terminals = addTabs(rd, desk);
    $("v69-rd-files").addEventListener("click", () => window.LanMapFileManager.open(ag));
    window.LanMapProcessPanel.attach(rd.stage, $("v56-rd-stop").parentElement, ag);

    let cleaned = false;
    function cleanup() {
      if (cleaned) return;
      cleaned = true;
      rd.active = false;
      for (const x of [...Object.values(terminals), ...parts]) (x.cleanup || x.close)?.();
      ws?.close();
      ws = null;
      window.LanMapStepUp.forget();
      stop(rd.sid);
    }
    const win = window.LanMapUI.openModal({ title: `${title} — ${ag.hostname}`, icon: "monitor", maxWidth: "1080px", content: body, closeOnBackdrop: false, onClose: cleanup });
    const close = () => window.LanMapUI.closeModal(win);
    $("v56-rd-stop").addEventListener("click", close);
    setTimeout(rd.focus, 50);

    // --- The connection was lost ---
    const HINT = () => t("v78RdAutoReconnHint", "Will reconnect automatically when the computer comes back online.");
    let reconnecting = false, lastTry = 0, staleSince = 0;
    $("v78-rd-stale-hint").textContent = HINT();
    // byUser: the button. By itself nobody is asked for a PIN: once the confirmation has run out, the button is needed.
    async function reconnect(byUser) {
      if (reconnecting || !rd.active) return;
      reconnecting = true;
      lastTry = Date.now();
      let res = null;
      try {
        if (byUser && document.fullscreenElement && !window.LanMapStepUp.token()) await document.exitFullscreen(); // the question would be behind it
        if (byUser) res = await postConfirmed(`${API}start`, wanted(), label);
        else {
          const token = window.LanMapStepUp.token();
          res = await postJson(`${API}start`, wanted(), rmmHeaders(token ? { "X-LanMap-StepUp-Token": token } : {}));
        }
      } catch (e) {
        if (byUser) toast(e.message, "err");
        else if (e.data?.step_up_required) $("v78-rd-stale-hint").textContent = t("rdReconnConfirm", "The computer is back. Press Reconnect Now to confirm and go on.");
      }
      reconnecting = false;
      const next = res?.session;
      if (!next?.session_id) return;
      if (!rd.active) { stop(next.session_id); return; } // the window was closed meanwhile
      const old = rd.sid;
      Object.assign(rd, { sess: next, sid: next.session_id, frameSeq: -1, clipSeq: 0 }); // before the old one ends: its last answers no longer count
      greeted = false;
      staleSince = 0;
      const oldWs = ws;
      ws = null;
      oldWs?.close();
      for (const part of parts) part.reset?.();
      stop(old);
      $("v78-rd-stale-ovl").style.display = "none";
      $("v78-rd-stale-hint").textContent = HINT();
      rd.img.style.opacity = "1";
      rd.placeholder(t("v78RdReconnecting", "Rebooting / Reconnecting…"));
      status("warn", t("v78RdReconnecting", "Rebooting / Reconnecting…"));
      connect();
    }
    $("v78-rd-reconnect").addEventListener("click", () => reconnect(true));
    async function watchForReturn() {
      if (reconnecting || Date.now() - lastTry <= RETRY_MS) return;
      lastTry = Date.now();
      try {
        const it = ((await fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() })).agents || []).find((a) => a.agent_id === ag.agent_id);
        if (it?.online && staleSince && Number(it.last_seen_ts || 0) * 1000 > staleSince + 3000) reconnect(false);
      } catch (_) {}
    }
    function checkStale(p) {
      const age = typeof p.agent_sync_age_sec === "number" ? p.agent_sync_age_sec : 0;
      const stale = (p.status === "active" && age > 12) || (p.status === "connecting" && age > 35);
      if (!stale) staleSince = 0;
      else if (!staleSince) staleSince = Date.now() - Math.round(age * 1000);
      $("v78-rd-stale-ovl").style.display = stale ? "flex" : "none";
      rd.img.style.opacity = rd.video.style.opacity = stale ? "0.45" : "1";
      if (stale) watchForReturn();
      return stale;
    }

    // --- The answers of the server ---
    function over(cls, text) {
      rd.active = false;
      $("v78-rd-stale-ovl").style.display = "none";
      status(cls, text);
    }
    const ended = () => t("v56RdEnded", "Session Ended");
    // The server ended it without us (signed out, role taken away, session forgotten).
    function endedBy(why) { over("err", ended()); toast(why, "err"); }

    async function apply(p, sid, ms = 0) {
      const mine = () => rd.active && sid === rd.sid;
      if (!mine()) return;
      if (p.refused) { endedBy(serverText(p.error_key, p.error, p.error_params)); return; }
      if (p.width) rd.screen.w = p.width;
      if (p.height) rd.screen.h = p.height;
      for (const part of parts) {
        await part.apply?.(p, ms);
        if (!mine()) return;
      }
      const stale = checkStale(p);
      if (p.status === "active") {
        if (stale) status("warn", t("v78RdReconnecting", "Rebooting / Reconnecting…"));
        else status("ok", t("v56RdConnected", "Connected"));
        if (!greeted) { greeted = true; for (const part of parts) part.connected?.(); }
      } else if (p.status === "denied") over("err", t("v56RdDenied", "Denied by user"));
      else if (p.status === "locked") {
        over("err", t("v56RdLockedPill", "Nobody to approve"));
        toast(t("v56RdLockedMsg", "The computer is locked or nobody is signed in, so nobody can approve the session. To reach the sign-in screen, set the agent to Server with unattended access and consent off."), "err");
      } else if (p.status === "failed" || p.status === "not_connected") {
        over("err", t("v70PtyFailed", "Could not start"));
        rd.placeholder((p.status === "failed" && p.error) || t("liveErrNoConnect", "The endpoint did not connect in time. It may be offline."));
      } else if (p.status === "ended" || p.stop) over("", ended());
    }

    // Asks again and again, where a proxy lets no WebSocket through. ms: how long the answer itself took to arrive;
    // the wait for something to change on the screen does not count.
    async function poll(sid) {
      while (rd.active && sid === rd.sid) {
        try {
          const r = await fetch(`${API}poll?session_id=${encodeURIComponent(sid)}&since_frame=${rd.frameSeq}&since_clip=${rd.clipSeq}&wait=15`, { headers: rmmHeaders() });
          const from = performance.now();
          const p = await r.json().catch(() => null);
          if (!r.ok) throw errorFrom(p, r.status);
          await apply(p || {}, sid, performance.now() - from);
        } catch (e) {
          if (!rd.active || sid !== rd.sid) return;
          if ([401, 403, 404].includes(e.status)) { endedBy(e.message); return; }
          await sleep(1500);
        }
      }
    }
    function connect() {
      const sid = rd.sid, role = rmmHeaders()["X-LanMap-Rmm-Group"];
      let me;
      try { me = new WebSocket(`${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}${API}ws?session_id=${encodeURIComponent(sid)}&role=${encodeURIComponent(role)}`); }
      catch (_) { poll(sid); return; }
      ws = me;
      let turn = Promise.resolve(); // one answer after the other: a tile changes the picture before it
      me.onmessage = (ev) => { turn = turn.then(() => apply(JSON.parse(ev.data), sid)).catch(() => {}); };
      me.onclose = () => {
        if (ws !== me) return;
        ws = null;
        poll(sid);
      };
    }
    connect();
  }

  // Tabs: the remote desktop itself, then a terminal for each shell, started when first opened.
  function addTabs(rd, desk) {
    const { ag, body } = rd;
    const canRun = Boolean(ag.capabilities?.remote_exec), terminals = {}, panes = { desktop: desk };
    const tabs = [["desktop", "monitor", t("v74RdTabDesktop", "Desktop")], ...(rd.isMac
      ? [["bash", "terminal", t("v76RdTabTerminal", "Terminal")]]
      : [["cmd", "terminal", t("v74RdTabCmd", "Command Prompt")], ["powershell", "terminal", t("v74RdTabPs", "PowerShell")]])];
    const bar = document.createElement("div");
    bar.className = "v74-rd-tabs";
    bar.style.cssText = "display:flex;gap:4px;border-bottom:1px solid var(--border);padding-bottom:6px";
    bar.innerHTML = tabs.map(([k, icon, text]) => `<button type="button" class="btn xs ${k === "desktop" ? "primary" : ""}" data-rd-tab="${k}" ${k !== "desktop" && !canRun ? `disabled title="${esc(t("v74TermNoExec", "Remote execution is turned off on this agent."))}"` : ""}>${ico(icon, 12)} ${esc(text)}</button>`).join("");
    body.prepend(bar);
    for (const [k] of tabs.slice(1)) {
      panes[k] = document.createElement("div");
      panes[k].style.display = "none";
      body.appendChild(panes[k]);
    }
    bar.addEventListener("click", (ev) => {
      const k = ev.target.closest("[data-rd-tab]:not([disabled])")?.dataset.rdTab;
      if (!k) return;
      bar.querySelectorAll("[data-rd-tab]").forEach((b) => b.classList.toggle("primary", b.dataset.rdTab === k));
      for (const [name, pane] of Object.entries(panes)) pane.style.display = name !== k ? "none" : k === "desktop" ? "flex" : "block";
      if (k === "desktop") { setTimeout(rd.focus, 30); return; }
      terminals[k] ||= window.LanMapWebTerminal.mount(panes[k], ag, k);
      requestAnimationFrame(() => { terminals[k].fit(); terminals[k].focus(); });
    });
    return terminals;
  }

  window.LanMapRemoteDesktop = { open };
})();
