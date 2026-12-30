/* Session log: Web Terminal recordings (playback), manual script runs, Remote Desktop access and file copies. */
(() => {
  "use strict";
  const { t, esc, ico, toast, rmmHeaders, fetchJson } = window.Z9Core;

  async function open(opts = {}) {
    const kindLbl = { pty: t("slogPtyTitle", "Web Terminal"), script: t("slogScripts", "Scripts"), rd: t("slogRd", "Remote Desktop"), files: t("commonFmTitle", "Files") };
    // How a session or script ended, or where it is.
    const statusText = (st) => ({
      active: t("commonRunning", "Running"), queued: t("commonCmdStQueued", "queued"), completed: t("commonCmdStCompleted", "completed"), ended: t("slogEnded", "Ended"),
      failed: t("commonStFailed", "Failed"), cancelled: t("commonCmdStCancelled", "cancelled"), timed_out: t("helpAiErrTimedOut", "timed out"),
      denied: t("rdDenied", "Denied by user"), locked: t("rdLockedPill", "Nobody to approve"),
      pending_consent: t("slStConsent", "Waiting for the user's permission"), connecting: t("slogPtyConnecting", "Connecting…"),
      idle_timeout: t("slogPtyIdle", "Closed after inactivity"), window_closed: t("slStWindow", "Ended: its window was closed"),
      no_answer: t("slStNoAnswer", "Ended: the user did not answer"), not_connected: t("liveErrNoConnect", "The endpoint did not connect in time. It may be offline."),
      connection_lost: t("slStLost", "Ended: connection to the endpoint lost"),
    }[st] || st || "");
    const statusCls = (st) => (/^(completed|ended|active)$/.test(st) ? "ok" : (/failed|denied|timed_out|locked|not_connected|lost/.test(st) ? "err" : "warn"));
    const fmtDur = (sec) => {
      if (sec == null) return "";
      const n = Math.round(Number(sec));
      return n >= 3600 ? `${Math.floor(n / 3600)} h ${Math.round((n % 3600) / 60)} min` : (n >= 60 ? `${Math.floor(n / 60)} min ${n % 60} s` : `${n} s`);
    };
    const fmtTs = (iso) => (window.Z9I18n?.formatTs?.(iso, { seconds: true }) ?? String(iso || "").replace("T", " ").replace("Z", "").slice(0, 19));
    const state = { kind: opts.kind || "", q: "", page: 1, agentId: opts.agentId || "" };
    let player = null;

    const wrap = document.createElement("div");
    wrap.style.cssText = "width:100%;max-width:860px;min-width:0;box-sizing:border-box;white-space:normal";
    wrap.innerHTML = `
      <p class="hint" style="font-size:12px;margin:0 0 8px">${esc(t("slogIntro", "Who did what on which endpoint: Web Terminal sessions are recorded and can be played back, manual script runs are kept with their output, and Remote Desktop access is logged with user, time and duration."))}</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
        ${[["", t("slogAll", "All")], ["pty", kindLbl.pty], ["script", kindLbl.script], ["rd", kindLbl.rd], ["files", kindLbl.files]].map(([k, l]) => `<button type="button" class="btn xs" data-kind="${k}">${esc(l)}</button>`).join("")}
        <input type="search" id="v68-log-q" placeholder="${esc(t("slogSearch", "Search host, user, script…"))}" style="flex:1;min-width:160px" />
      </div>
      <div id="v68-log-list" class="hint" style="white-space:normal;margin:0">${esc(t("slogLoading", "Loading…"))}</div>
      <div id="v68-log-detail" style="display:none;white-space:normal"></div>`;
    window.Z9UI?.openModal?.({ title: t("slogTitle", "Session log & recordings"), content: wrap });
    const listEl = wrap.querySelector("#v68-log-list");
    const detEl = wrap.querySelector("#v68-log-detail");

    const stopPlayer = () => { if (player) { player.stop(); player = null; } };

    async function loadList() {
      stopPlayer();
      detEl.style.display = "none";
      listEl.style.display = "";
      wrap.querySelectorAll("[data-kind]").forEach((b) => b.classList.toggle("primary", b.dataset.kind === state.kind));
      let r;
      try {
        const qs = new URLSearchParams({ kind: state.kind, q: state.q, page: String(state.page), per_page: "15", agent_id: state.agentId });
        r = await fetchJson(`/api/v56/rmm-agent/session-log?${qs}`, { headers: rmmHeaders() });
      } catch (e) { listEl.textContent = e.message; return; }
      if (!r.total) { listEl.innerHTML = `<div class="hint" style="padding:10px 0">${esc(t("slogEmpty", "Nothing logged yet. Web Terminal sessions, manual script runs and Remote Desktop sessions appear here."))}</div>`; return; }
      listEl.innerHTML = r.entries.map((e) => `
        <button type="button" data-entry="${esc(e.id)}" style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 10px;align-items:center;width:100%;height:auto;min-height:0;line-height:1.35;margin:0;text-align:start;padding:7px 8px;border:0;border-bottom:1px solid var(--border);border-radius:0;background:transparent;color:inherit;cursor:pointer;font-size:12px;box-shadow:none">
          <span style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
            <span class="badge" style="font-size:10px">${esc(kindLbl[e.kind] || e.kind)}</span>
            <strong>${esc(e.hostname || e.agent_id)}</strong>
            <span>${esc(e.operator || "")}</span>
            ${e.kind === "script" ? `<span class="hint" style="margin:0">${esc(e.script_name || "")}</span>` : ""}
            ${e.kind === "rd" && e.reason ? `<span class="hint" style="margin:0">${esc(e.reason)}</span>` : ""}
            <span class="v24-pill ${statusCls(e.status || "")}" style="font-size:10px">${esc(statusText(e.status))}</span>
            ${e.has_recording ? `<span class="badge" style="font-size:10px">${ico("play", 10)} ${esc(t("slogRecording", "recording"))}</span>` : ""}
            ${e.has_summary ? `<span class="badge" style="font-size:10px">${esc(t("slogAiSumBadge", "AI summary"))}</span>` : ""}
          </span>
          <span class="hint" style="margin:0;font-size:11px;white-space:nowrap">${esc(fmtTs(e.started_at))}${e.duration_sec != null ? ` · ${esc(fmtDur(e.duration_sec))}` : ""}</span>
        </button>`).join("") + (r.pages > 1 ? `
        <div style="display:flex;justify-content:center;align-items:center;gap:8px;margin-top:8px;font-size:12px">
          <button type="button" class="btn xs" data-pg="${r.page - 1}" ${r.page <= 1 ? "disabled" : ""}>‹ ${esc(t("slogHistNewer", "Newer"))}</button>
          <span class="hint" style="margin:0">${esc(t("slogHistPage", "Page {p} of {n}").replace("{p}", String(r.page)).replace("{n}", String(r.pages)))}</span>
          <button type="button" class="btn xs" data-pg="${r.page + 1}" ${r.page >= r.pages ? "disabled" : ""}>${esc(t("slogHistOlder", "Older"))} ›</button>
        </div>` : "");
      listEl.querySelectorAll("[data-pg]").forEach((b) => b.addEventListener("click", () => { state.page = Number(b.dataset.pg); loadList(); }));
      listEl.querySelectorAll("[data-entry]").forEach((b) => b.addEventListener("click", () => openEntry(b.dataset.entry)));
    }

    const canJoin = (e) => e.status === "active" && (e.kind === "rd" || e.kind === "pty");
    // Another technician's session in a window of its own, to watch it and, when they allow it, use it.
    async function join(e) {
      try {
        const joined = await window.Z9LiveGuests.join(e);
        if (!joined) return;
        const endpoint = { agent_id: joined.agent_id, hostname: joined.hostname, os: joined.os, joined };
        if (e.kind === "rd") {
          await window.Z9Features.load("desktop");
          window.Z9RemoteDesktop.open(endpoint);
        } else {
          await window.Z9Features.load("terminal");
          window.Z9WebTerminal.open(endpoint);
        }
      } catch (err) { toast(err.message, "err"); }
    }

    async function openEntry(id) {
      let r;
      try {
        r = await fetchJson(`/api/v56/rmm-agent/session-log/entry?id=${encodeURIComponent(id)}`, { headers: rmmHeaders() });
        if ((r.recording || []).length || r.has_recording) await window.Z9Features.load("playback");
      } catch (e) { toast(e.message, "err"); return; }
      const e = r.entry;
      listEl.style.display = "none";
      detEl.style.display = "";
      const row = (k, v) => (v || v === 0) ? `<div><span class="hint" style="margin:0;display:inline-block;min-width:120px">${esc(k)}</span> ${esc(String(v))}</div>` : "";
      const meta = `
        <div style="display:grid;gap:3px;font-size:12px;margin-bottom:8px">
          ${row(t("slogEndpoint", "Endpoint"), e.hostname || e.agent_id)}
          ${row(t("slogUser", "User"), e.operator)}
          ${row(t("slogStarted", "Started"), fmtTs(e.started_at))}
          ${e.kind === "rd" ? row(t("slogConnected", "Connected"), fmtTs(e.connected_at)) : ""}
          ${row(t("slogEnded", "Ended"), fmtTs(e.ended_at))}
          ${row(t("slogDuration", "Duration"), fmtDur(e.duration_sec))}
          ${row(t("slogStatus", "Status"), statusText(e.status))}
          ${e.kind === "rd" ? row(t("slogReason", "Reason"), e.reason) : ""}
          ${e.kind === "rd" ? row(t("slogConsent", "User consent asked"), e.require_consent ? t("slogYes", "yes") : t("slogNo", "no (unattended)")) : ""}
          ${e.kind === "script" ? row(t("slogScript", "Script"), `${e.script_name || ""} (${e.shell || ""})`) : ""}
          ${e.kind === "script" && e.exit_code != null ? row(t("slogExit", "Exit code"), e.exit_code) : ""}
          ${e.kind === "pty" && e.commands != null ? row(t("slogCommands", "Commands typed"), e.commands) : ""}
          ${e.kind === "files" ? row(t("slogFmCopies", "Copied"), `⬆ ${e.uploads || 0} · ⬇ ${e.downloads || 0} · ${Math.round((e.bytes || 0) / 1024)} KB`) : ""}
        </div>`;
      const pre = (txt) => `<pre style="margin:4px 0 8px;padding:8px;border-radius:6px;background:var(--panel2);border:1px solid var(--border);overflow:auto;max-height:240px;font-size:11px;white-space:pre-wrap">${esc(txt)}</pre>`;
      let body = "";
      if (e.kind === "files") {
        body = (e.files || []).length ? `<strong style="font-size:12px">${esc(t("slogFmFileList", "Files copied"))}</strong>${pre(e.files.join("\n"))}` : "";
      } else if (e.kind === "script") {
        body = `<strong style="font-size:12px">${esc(t("slogScript", "Script"))}</strong>${pre(e.script || "")}`
          + ((e.stdout || e.stderr) ? `<strong style="font-size:12px">${esc(t("slogOutput", "Output"))}</strong>${pre((e.stdout || "") + (e.stderr ? `\n[stderr]\n${e.stderr}` : ""))}` : "");
      } else if (e.kind === "pty") {
        const rec = r.recording || [];
        body = rec.length ? `
          <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
            <button type="button" class="btn xs primary" id="v68-pl-play">${ico("play", 11)} ${esc(t("slogPlPlay", "Play"))}</button>
            <select id="v68-pl-speed" class="btn xs"><option value="1">1×</option><option value="4" selected>4×</option><option value="16">16×</option></select>
            <input type="range" id="v68-pl-seek" min="0" max="1000" value="0" style="flex:1;min-width:120px" />
            <span class="hint" id="v68-pl-time" style="margin:0;font-size:11px"></span>
          </div>
          <div id="v68-pl-term" style="height:340px;background:#090d16;border-radius:8px;overflow:hidden"></div>
          ${rec.some((f) => f.i != null) ? `<details style="margin-top:8px;font-size:12px"><summary>${esc(t("slogCommands", "Commands typed"))}</summary>${pre(rec.filter((f) => f.i != null).map((f) => `[${fmtDur(f.t)}] ${f.i}`).join("\n"))}</details>` : ""}`
          : `<div class="hint">${esc(t("slogNoRecording", "No recording was kept for this session."))}</div>`;
      } else {
        body = r.has_recording ? `<div id="z9-rd-playback"></div>` : `<div class="hint" style="font-size:11.5px">${esc(t("slogNoRecording", "No recording was kept for this session."))}</div>`;
        if (e.recording_stopped) body += `<div class="hint" style="font-size:11.5px">${esc(t("rdRecStopped", "The recording is not complete: the server had no room for it or could not write it."))}</div>`;
      }
      const canSum = e.kind === "script" || (e.kind === "pty" && (r.recording || []).length);
      const sumHtml = !canSum ? "" : `
        <div style="margin:0 0 10px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);font-size:12px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong>${esc(t("slogAiSumTitle", "AI summary"))}</strong>
            <button type="button" class="btn xs ${e.ai_summary ? "" : "primary"}" id="v68-sum-btn">${esc(e.ai_summary ? t("slogAiSumRedo", "Write again") : t("slogAiSumBtn", "Summarise with AI"))}</button>
          </div>
          ${e.ai_summary ? `<div style="white-space:pre-wrap;margin-top:6px;line-height:1.45">${esc(e.ai_summary)}</div>
            <div class="hint" style="margin:4px 0 0;font-size:10.5px">${esc(t("slogAiSumMeta", "Written by {m} on {d} ({by}). AI summaries can be wrong: the recording is the record.").replace("{m}", e.ai_summary_model || "AI").replace("{d}", fmtTs(e.ai_summary_at)).replace("{by}", e.ai_summary_by || ""))}</div>`
            : `<div class="hint" style="margin:4px 0 0;font-size:11px">${esc(t("slogAiSumNone", "No summary yet. The transcript is sent to the AI server set in Settings › Local AI & Copilot."))}</div>`}
          <div class="hint" id="v68-sum-msg" style="margin:4px 0 0;font-size:11px"></div>
        </div>`;
      detEl.innerHTML = `<button type="button" class="btn xs" id="v68-log-back" style="margin-bottom:8px">‹ ${esc(t("slogBack", "Back to the list"))}</button>${canJoin(e) ? `<button type="button" class="btn xs primary" id="z9-log-join" style="margin:0 0 8px 6px">${ico("users", 11)} ${esc(t("lgJoin", "Join"))}</button>` : ""}${meta}${sumHtml}${body}`;
      detEl.querySelector("#v68-log-back").addEventListener("click", loadList);
      detEl.querySelector("#z9-log-join")?.addEventListener("click", () => join(e));
      detEl.querySelector("#v68-sum-btn")?.addEventListener("click", async (ev) => {
        const btn = ev.currentTarget;
        const msg = detEl.querySelector("#v68-sum-msg");
        btn.disabled = true;
        if (msg) msg.innerHTML = `<span class="v68-indet" style="display:inline-block;width:120px;vertical-align:middle"></span> ${esc(t("slogAiSumWorking", "Writing the summary… this can take a minute."))}`;
        try {
          await fetchJson("/api/v56/rmm-agent/session-log/summarize", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ id: e.id }) });
          stopPlayer();
          openEntry(e.id);
        } catch (err) {
          btn.disabled = false;
          if (msg) msg.textContent = "❌ " + err.message;
        }
      });
      if (e.kind === "pty" && (r.recording || []).length) player = makePlayer(r.recording);
      if (e.kind === "rd" && r.has_recording) player = window.Z9RdPlayback.mount(detEl.querySelector("#z9-rd-playback"), e.id);
    }

    function makePlayer(rec) {
      const host = detEl.querySelector("#v68-pl-term");
      const out = rec.filter((f) => f.o != null);
      const total = Math.max(0.1, ...rec.map((f) => Number(f.t) || 0));
      let term = null, idx = 0, pos = 0, timer = null, playing = false;
      const playBtn = detEl.querySelector("#v68-pl-play");
      const seek = detEl.querySelector("#v68-pl-seek");
      const timeEl = detEl.querySelector("#v68-pl-time");
      const reset = () => {
        try { term?.dispose(); } catch (_) {}
        host.innerHTML = "";
        term = window.Z9Term.create(host, { onData: () => {} });
        try { term?.fit?.(); } catch (_) {}
        idx = 0;
      };
      const renderTo = (tPos) => {
        if (tPos < pos) reset();
        while (idx < out.length && Number(out[idx].t) <= tPos) { term?.write(out[idx].o); idx += 1; }
        pos = tPos;
        seek.value = String(Math.round((pos / total) * 1000));
        timeEl.textContent = `${fmtDur(pos)} / ${fmtDur(total)}`;
      };
      const pause = () => { playing = false; clearInterval(timer); timer = null; playBtn.innerHTML = `${ico("play", 11)} ${esc(t("slogPlPlay", "Play"))}`; };
      const play = () => {
        if (pos >= total) renderTo(0);
        playing = true;
        playBtn.textContent = t("rmmGrpPlPause", "Pause");
        let last = performance.now();
        timer = setInterval(() => {
          const now = performance.now();
          const sp = Number(detEl.querySelector("#v68-pl-speed")?.value || 4);
          renderTo(Math.min(total, pos + ((now - last) / 1000) * sp));
          last = now;
          if (pos >= total) pause();
        }, 50);
      };
      playBtn.addEventListener("click", () => (playing ? pause() : play()));
      seek.addEventListener("input", () => { pause(); renderTo((Number(seek.value) / 1000) * total); });
      reset();
      // Let the terminal take its size first, then show the start of the session.
      requestAnimationFrame(() => { try { term?.fit?.(); } catch (_) {} idx = 0; pos = 0; renderTo(0); });
      return { stop: () => { pause(); try { term?.dispose(); } catch (_) {} } };
    }

    wrap.querySelectorAll("[data-kind]").forEach((b) => b.addEventListener("click", () => { state.kind = b.dataset.kind; state.page = 1; loadList(); }));
    let qTimer = null;
    wrap.querySelector("#v68-log-q").addEventListener("input", (ev) => {
      clearTimeout(qTimer);
      qTimer = setTimeout(() => { state.q = ev.target.value; state.page = 1; loadList(); }, 250);
    });
    loadList();
  }

  window.Z9SessionLog = { open };
})();
