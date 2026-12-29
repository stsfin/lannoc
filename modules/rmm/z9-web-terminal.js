/* Z9 Control Center — The Web Terminal of an endpoint: a window of its own, or a tab in Remote Desktop (z9_rmm_web_terminal.py). */
(() => {
  "use strict";

  const { t, esc, ico, toast, serverText, fetchJson, postJson, postConfirmed, rmmHeaders } = window.Z9Core;
  const API = "/api/v56/rmm-agent/pty/";
  const nameOf = (ag) => ag.hostname || ag.agent_id;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const title = () => t("slogPtyTitle", "Web Terminal");

  // Why a terminal ended, from the status of its session.
  const endText = (status) => ({
    idle_timeout: t("slogPtyIdle", "Closed after inactivity"),
    not_connected: t("liveErrNoConnect", "The endpoint did not connect in time. It may be offline."),
  }[status] || t("termEnded", "Session ended"));

  // Draws a terminal into host and starts it. ag.joined: the session of another technician instead, which this page takes part in. shell: "cmd", "powershell" or "bash"; "" for the endpoint's own.
  // Returns { cleanup, fit, focus, bar }: bar is the element with the buttons.
  function mount(host, ag, shell = "") {
    host.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px">
          <span class="v24-pill warn v74-pt-st">${esc(t("slogPtyConnecting", "Connecting…"))}</span>
          <span class="hint" style="margin:0;font-size:11px">${esc(/^win/i.test(String(ag.os || "")) ? t("termAsSystem", "Runs as SYSTEM (administrator) on the endpoint.") : t("termAsRoot", "Runs as root on the endpoint."))}</span>
        </div>
        <div class="v74-pt-bar" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs primary v74-pt-python" style="display:none">${esc(t("termInstPy", "Install python3 on this Mac"))}</button>
          <button type="button" class="btn xs v74-pt-restart" style="display:none">${ico("refresh", 12)} ${esc(t("termRestart", "New session"))}</button>
          <button type="button" class="btn xs v74-pt-copy" title="Ctrl+Shift+C">${esc(t("termCopy", "Copy"))}</button>
          <button type="button" class="btn xs v74-pt-paste" title="Ctrl+V / Ctrl+Shift+V">${esc(t("termPaste", "Paste"))}</button>
        </div>
      </div>
      <div class="v74-pt-people" style="margin-bottom:6px" hidden></div>
      <div class="v74-pt-term" style="height:min(62vh,640px);border:1px solid var(--border);border-radius:8px"></div>`;
    const $ = (name) => host.querySelector(`.v74-pt-${name}`);
    const pill = $("st"), restart = $("restart"), python = $("python"), bar = $("bar");
    const say = (cls, text) => { pill.className = `v24-pill ${cls} v74-pt-st`; pill.textContent = text; };

    let run = null; // the session that runs: { sid, key, seq, ws, connected }
    const viaWs = (msg) => {
      if (run?.ws?.readyState !== WebSocket.OPEN) return false;
      try { run.ws.send(JSON.stringify(msg)); return true; } catch (_) { return false; }
    };
    const who = (me = run) => ({ session_id: me?.sid, viewer: me?.key });
    const input = (msg) => postJson(`${API}input`, { ...who(), ...msg });
    const others = window.Z9LiveGuests.line($("people"), "pty", who);
    let watching = Boolean(ag.joined);

    // Keystrokes: at once over the WebSocket, else one request after the other.
    let pending = "", sending = false, resizeTimer = 0;
    const flush = async () => {
      if (sending) return;
      sending = true;
      try {
        while (pending && run?.sid) {
          const data = pending.slice(0, 8000);
          pending = pending.slice(data.length);
          if (viaWs({ data })) continue;
          try { await input({ data }); } catch (e) { pending = ""; toast(e.message, "err"); }
        }
      } finally { sending = false; }
    };
    const sendSize = (cols, rows) => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {
        if (ag.joined) return; // the size is that of the technician who started it
        const resize = { cols, rows };
        if (run?.sid && !viaWs({ resize })) input({ resize }).catch(() => {});
      }, 150);
    };

    const term = window.Z9Term?.create($("term"), { onData: (d) => { if (run && d && !watching) { pending += d; flush(); } }, onResize: sendSize });
    if (!term) {
      say("err", t("termErrMissing", "The terminal could not be loaded. Reload the page and try again."));
      return { cleanup() {}, fit() {}, focus() {}, bar };
    }
    const fit = () => { if (ag.joined) return; const s = term.fit(); sendSize(s.cols, s.rows); };

    const stop = (me) => { if (me?.sid) postJson(`${API}stop`, who(me)).catch(() => {}); };
    // Lets go of the running session. It ends on the endpoint too, unless it is over there already.
    const leave = (over) => {
      const me = run;
      run = null;
      pending = "";
      clearTimeout(resizeTimer);
      try { me?.ws?.close(); } catch (_) {}
      if (!over) stop(me);
    };
    const over = (cls, text, lines = []) => {
      leave(true);
      say(cls, text);
      term.write(`\r\n\x1b[${cls === "err" ? 31 : 90}m[${text}]\x1b[0m\r\n`);
      for (const l of lines) term.write(`\x1b[90m${String(l).replace(/\n/g, "\r\n")}\x1b[0m\r\n`);
      restart.style.display = ag.joined ? "none" : "";
    };

    // One answer of the server about the running session.
    function apply(me, p) {
      const chunks = Array.isArray(p.chunks) ? p.chunks : [];
      watching = Boolean(p.watching);
      others(p);
      if (ag.joined && p.size) term.resize(p.size[1], p.size[0]);
      if (chunks.length && !me.connected) {
        me.connected = true;
        term.write("\x1b[2J\x1b[H");
        say("ok", `${t("termConnected", "Connected")}${me.ws ? " · WS" : ""}`);
      }
      for (const ch of chunks) term.write(ch.data ?? ch.text ?? "");
      if (p.last_seq > me.seq) me.seq = p.last_seq;
      if (p.status === "failed") {
        const why = String(p.error || "");
        const onMac = why.includes("NO_PYTHON_MAC");
        python.style.display = onMac ? "" : "none";
        over("err", t("termFailed", "Could not start"), onMac
          ? [t("termNoPyMac", "This Mac has no python3, which the Web Terminal needs (its agent was installed before the Z9 Control Center installer set it up). Install it from here: Apple's Command Line Tools are installed through the agent, which takes a few minutes. Then open the terminal again.")]
          : why.includes("NO_PYTHON") ? [t("termNoPy", "This endpoint has no python3, which the Web Terminal needs. Install python3 (for example: apt install python3), then try again.")]
            : [t("termRelayFailed", "The terminal could not start on the endpoint."), why].filter(Boolean));
      } else if (p.refused || p.ok === false) over("warn", serverText(p.error_key, p.error, p.error_params));
      else if (p.stop || p.status === "ended" || p.status === "idle_timeout") over("warn", endText(p.status));
    }

    // What the terminal prints: over a WebSocket, or by asking again and again where a proxy lets none through.
    async function poll(me) {
      while (run === me) {
        try {
          const p = await fetchJson(`${API}poll?${new URLSearchParams(who(me))}&since_seq=${me.seq}&wait=20`, { headers: rmmHeaders() });
          if (run === me) apply(me, p);
        } catch (e) {
          if (run !== me) return;
          if ([401, 403, 404].includes(e.status)) { over("warn", e.message); return; } // gone or no longer ours
          await sleep(1500);
        }
      }
    }
    function listen(me) {
      const role = rmmHeaders()["X-Z9-Rmm-Group"];
      try { me.ws = new WebSocket(`${location.protocol === "https:" ? "wss:" : "ws:"}//${location.host}${API}ws?${new URLSearchParams(who(me))}&role=${encodeURIComponent(role)}`); }
      catch (_) { poll(me); return; }
      me.ws.onmessage = (ev) => { if (run === me) apply(me, JSON.parse(ev.data)); };
      me.ws.onclose = () => {
        me.ws = null;
        if (run !== me) return;
        if (me.connected) say("ok", t("termConnected", "Connected"));
        poll(me);
      };
    }

    async function start() {
      const me = run = { sid: ag.joined?.session_id || "", key: ag.joined?.viewer, seq: 0, ws: null, connected: false };
      restart.style.display = python.style.display = "none";
      if (ag.joined) { term.focus(); listen(me); return; }
      say("warn", t("slogPtyConnecting", "Connecting…"));
      term.write(`\x1b[90m${t("termWaitDisclaimer", "Connecting may take 20–30 seconds, please be patient.")}\x1b[0m\r\n`);
      try {
        const res = await postConfirmed(`${API}start`, { agent_id: ag.agent_id, shell }, `${{ powershell: "PowerShell", cmd: "cmd" }[shell] || title()} (${nameOf(ag)})`);
        me.sid = res?.session_id || "";
        me.key = res?.viewer;
        if (!me.sid) throw new Error(t("termNoSession", "Could not start the terminal session."));
      } catch (e) {
        if (run === me) over("err", t("termFailed", "Could not start"), [e.message]);
        return;
      }
      if (run !== me) { stop(me); return; } // closed while the session was being started
      fit();
      term.focus();
      listen(me);
    }

    $("copy").addEventListener("click", async () => {
      if (!(await term.copySelection())) toast(t("termNothingSelected", "Select text in the terminal first."), "err");
      term.focus();
    });
    $("paste").addEventListener("click", async () => {
      try { term.paste(await navigator.clipboard.readText()); }
      catch (_) { toast(t("termPasteBlocked", "The browser blocked clipboard access here. Press Ctrl+V in the terminal instead."), "err"); }
      term.focus();
    });
    restart.addEventListener("click", () => { term.write("\x1b[2J\x1b[H"); start(); });
    python.addEventListener("click", async () => {
      python.disabled = true;
      try {
        if (await postConfirmed(`${API}install-python`, { agent_id: ag.agent_id }, python.textContent)) {
          toast(t("termInstPyQueued", "Installing… follow it in the endpoint's command history, then open the terminal again."));
          python.style.display = "none";
        }
      } catch (e) { toast(e.message, "err"); }
      python.disabled = false;
    });
    start();
    return { cleanup() { leave(); term.dispose(); }, fit, focus: () => term.focus(), bar };
  }

  async function open(ag) {
    if (!ag.joined && !(await window.ensureRmmStepUp(`${title()} (${nameOf(ag)})`))) return;
    const box = document.createElement("div");
    box.style.cssText = "display:flex;flex-direction:column;gap:8px;width:min(1100px,92vw)";
    box.innerHTML = `<div class="v56-pty-host"></div>
      <div class="hint" style="font-size:11px">${esc(t("termKeysHint", "Type directly in the terminal. Copy: select text, then Ctrl+C or Ctrl+Shift+C. Paste: Ctrl+V or Ctrl+Shift+V. Scroll back: mouse wheel or Shift+PageUp."))}</div>`;
    let pty = null;
    const win = window.Z9UI.openModal({
      title: `${title()} — ${nameOf(ag)}`, icon: "terminal", maxWidth: "1140px", content: box, closeOnBackdrop: false,
      onClose: () => { pty?.cleanup(); window.Z9StepUp.forget(); },
    });
    pty = mount(box.querySelector(".v56-pty-host"), ag);
    pty.bar.insertAdjacentHTML("beforeend", `
      <button type="button" class="btn xs" id="v69-pty-files" ${ag.joined ? "hidden" : ""}>${ico("folder", 12)} ${esc(t("commonFmTitle", "Files"))}</button>
      <button type="button" class="btn xs" id="v56-pty-stop" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("rdWinDisconnect", "Disconnect"))}</button>`);
    pty.bar.querySelector("#v69-pty-files").addEventListener("click", () => window.Z9FileManager.open(ag));
    pty.bar.querySelector("#v56-pty-stop").addEventListener("click", () => window.Z9UI.closeModal(win));
    if (!ag.joined) window.Z9ProcessPanel.attach(box.querySelector(".v74-pt-term"), pty.bar, ag, pty.fit);
  }

  window.Z9WebTerminal = { open, mount };
})();
