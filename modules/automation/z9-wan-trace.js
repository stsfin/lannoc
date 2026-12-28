/* Z9 Control Center — The window for WAN traceroute and packet capture (Tools): the route to a target, a capture on an endpoint, and a
 * capture file read in the browser. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, rmmHeaders, fetchJson, postJson, postConfirmed, errorFrom, serverText, moreRows, press } = window.Z9Core;
  const SEGMENTS = { timeout: ["nocProProbeNoAnswer", "no answer"], Destination: ["commonCfgTarget", "Target"], "ISP First Hop": ["traceIsp", "Provider"], "IXP / Transit": ["traceTransit", "Internet"] };
  const STATES = { queued: ["commonCmdStQueued", "queued"], running: ["rmmWordCmdStRunning", "running"], done: ["commonCmdStCompleted", "completed"], failed: ["rmmWordCmdStFailed", "failed"], cancelled: ["commonCmdStCancelled", "cancelled"], unknown: ["commonStUnknown", "Unknown"] };

  function open() {
    const wrap = document.createElement("div");
    wrap.style.cssText = "width:100%;max-width:100%;box-sizing:border-box;display:flex;flex-direction:column;gap:14px";
    const secs = t("pcapSecs", "Seconds (10–60)");
    const flt = t("pcapFilter", "Filter, for example tcp port 443");
    wrap.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:8px">
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <input id="v62-tr-tgt" type="text" value="1.1.1.1" aria-label="${esc(t("commonCfgTarget", "Target"))}" style="flex:1;min-width:160px;font-family:monospace" />
          <button type="button" class="btn xs primary" id="v62-tr-run" style="white-space:nowrap">${esc(t("traceRun", "Run traceroute"))}</button>
        </div>
        <div id="v62-tr-out" class="hint" role="status" style="font-size:11.5px;margin:0">${esc(t("wanTracePcapDesc", "Pinpoint ISP hop latency spikes with visual WAN traceroute and trigger time-boxed BPF packet captures on any RMM agent."))}</div>
      </div>
      <div style="border-top:1px solid var(--border);padding-top:12px;display:flex;flex-direction:column;gap:8px">
        <div style="font-size:12.5px;font-weight:700">${esc(t("wanTracePcapTitle", "Live Packet Capture (PCAP)"))}</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px">
          <select id="v62-pcap-aid" aria-label="${esc(t("commonRmmColEndpoint", "Endpoint"))}"></select>
          <input id="v62-pcap-bpf" type="text" placeholder="${esc(flt)}" aria-label="${esc(flt)}" title="${esc(flt)}" style="font-family:monospace" />
          <input id="v62-pcap-dur" type="number" value="20" min="10" max="60" title="${esc(secs)}" aria-label="${esc(secs)}" />
        </div>
        <div>
          <button type="button" class="btn xs primary" id="v62-pcap-go">${esc(t("wanTracePcapGo", "Queue PCAP Capture"))}</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin:0">${esc(t("pcapHint", "The file stays on the endpoint. Inspect reads it here, and Files opens its folder. Linux and macOS need tcpdump."))}</div>
        <div id="v62-pcap-err" class="hint" role="alert" style="font-size:11.5px;margin:0;color:var(--warn,#f59e0b)"></div>
        <div id="v62-pcap-out" style="display:flex;flex-direction:column;gap:4px;font-size:11.5px"></div>
      </div>
      <div style="padding-top:10px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:6px">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <strong style="font-size:12px;display:inline-flex;align-items:center;gap:5px">${ico("search", 13)} ${esc(t("pcapInspectTitle", "Inspect Capture in Browser (HTTP / DNS / TLS)"))}</strong>
        <label class="btn xs" style="cursor:pointer">
          <input type="file" id="v62-pcap-file" accept=".pcap,.pcapng,.cap" style="display:none" />
          ${esc(t("pcapInspectPick", "Open .pcap / .pcapng"))}
        </label>
      </div>
      <div id="v62-pcap-insp-out" class="hint" style="font-size:11.5px">${esc(t("pcapInspectHint", "Select a .pcap or .pcapng file to inspect HTTP requests, DNS queries, and TLS SNI handshakes without external tools."))}</div>
      </div>
    `;
    const modal = window.Z9UI.openModal({ title: t("wanTraceWanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"), icon: "activity", maxWidth: "620px", content: wrap });
    const $ = (id) => wrap.querySelector(`#v62-${id}`);
    wireTrace($);
    const inspector = wireInspector(wrap, $);
    wireCapture(wrap, $, () => window.Z9UI.closeModal(modal), inspector);
  }

  function wireTrace($) {
    const segment = (s) => (SEGMENTS[s] ? t(...SEGMENTS[s]) : s === "ISP-CGNAT" ? "CGNAT" : s);
    press($("tr-run"), async () => {
      const out = $("tr-out");
      out.textContent = `${t("commonConRunning", "Running…")} ${t("traceSlow", "This can take up to 45 seconds.")}`;
      try {
        const r = await fetchJson("/api/v62/wan-trace/run", { method: "POST", headers: authHeaders(), timeoutMs: 60000, body: JSON.stringify({ target: $("tr-tgt").value }) });
        out.innerHTML = r.hops.map((h) => `<div>#${h.hop} <code>${esc(h.ip)}</code> · <span class="badge">${esc(segment(h.segment))}</span>${h.ip === "*" ? "" : ` · ${esc(h.rtt_ms)} ms`}${h.loss_pct > 0 && h.loss_pct < 100 ? ` · ${esc(t("traceLoss", "{n}% loss", { n: h.loss_pct }))}` : ""} ${h.spike ? `<span class="badge err">${esc(t("traceSpike", "delay jumps here"))}</span>` : ""}</div>`).join("")
            + (r.reached ? "" : `<div style="margin-top:4px">${esc(t("traceNoReach", "The target did not answer. The last hops may simply ignore the test."))}</div>`);
      } catch (e) { out.textContent = `❌ ${trMsg(e.message)}`; }
    });
  }

  function wireCapture(wrap, $, close, inspector) {
    let agents = [], timer = 0, all = false;
    const fail = (e) => { $("pcap-err").textContent = e ? `⚠️ ${trMsg(e.message)}` : ""; };
    $("pcap-go").disabled = true;
    (async () => {
      const pick = $("pcap-aid");
      pick.innerHTML = `<option value="">${esc(t("commonLoading", "Loading…"))}</option>`;
      try {
        agents = ((await fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() })).agents || []).filter((a) => !a.revoked)
          .sort((a, b) => Number(Boolean(b.online)) - Number(Boolean(a.online)) || String(a.hostname).localeCompare(String(b.hostname)));
      } catch (e) { pick.innerHTML = ""; fail(e); return; }
      pick.innerHTML = agents.map((a) => `<option value="${esc(a.agent_id)}">${esc(a.hostname || a.agent_id)}${a.online ? "" : ` (${esc(t("commonOffline", "offline"))})`}</option>`).join("") || `<option value="">${esc(t("pcapNone", "No endpoints yet."))}</option>`;
      $("pcap-go").disabled = !agents.length;
    })();

    const showCaptures = async () => {
      clearTimeout(timer);
      const out = $("pcap-out");
      let caps;
      try { caps = (await fetchJson("/api/v62/pcap/list", { headers: rmmHeaders() })).captures || []; } catch (e) {
        if (!out.children.length) out.innerHTML = `<div class="hint">⚠️ ${esc(trMsg(e.message))}</div>`;
        return;
      }
      const shown = all ? caps : caps.slice(0, 5);
      out.innerHTML = shown.map((c) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px">
          <div style="min-width:0"><strong>${esc(c.hostname)}</strong> <span class="badge ${c.status === "done" ? "ok" : c.status === "failed" ? "err" : ""}">${esc(t(...(STATES[c.status] || STATES.running)))}</span> <span class="hint">${esc(window.Z9I18n?.formatTs?.(c.created_at) || c.created_at)}${c.size_bytes == null ? "" : ` · ${(c.size_bytes / 1024).toFixed(1)} KB`}</span>
            ${c.status === "done" ? `<div><code style="word-break:break-all">${esc(c.path)}</code></div>` : c.error ? `<div class="hint" style="word-break:break-word">${esc(serverText(c.error_key, c.error, c.error_params))}</div>` : ""}</div>
          ${c.status === "done" ? `<div style="display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end"><button type="button" class="btn xs v62-pcap-insp" data-cid="${esc(c.capture_id)}" style="white-space:nowrap">${ico("search", 12)} ${esc(t("pcapInspectBtn", "Inspect"))}</button><button type="button" class="btn xs v62-pcap-open" data-aid="${esc(c.agent_id)}" data-dir="${esc(c.path.replace(/[\\/][^\\/]*$/, ""))}" style="white-space:nowrap">${ico("folder", 12)} ${esc(t("commonFmTitle", "Files"))}</button></div>` : ""}
        </div>`).join("")
        + (caps.length > shown.length ? `<button type="button" class="btn xs" id="v62-pcap-more" style="align-self:flex-start">${esc(serverText("listMore", "+{n} more", { n: caps.length - shown.length }))}</button>` : "");
      $("pcap-more")?.addEventListener("click", () => { all = true; showCaptures(); });
      out.querySelectorAll(".v62-pcap-insp").forEach((b) => press(b, () => inspector.fromEndpoint(caps.find((c) => c.capture_id === b.dataset.cid))));
      out.querySelectorAll(".v62-pcap-open").forEach((b) => press(b, async () => {
        await window.Z9Features.load("files");
        close();
        window.Z9FileManager.open(agents.find((a) => a.agent_id === b.dataset.aid) || { agent_id: b.dataset.aid }, [], b.dataset.dir);
      }));
      if (caps.some((c) => ["queued", "running"].includes(c.status) || !STATES[c.status])) timer = setTimeout(() => { if (wrap.isConnected) showCaptures(); }, 4000);
    };
    showCaptures();
    press($("pcap-go"), async () => {
      fail();
      try {
        if (await postConfirmed("/api/v62/pcap/start", { agent_id: $("pcap-aid").value, bpf_filter: $("pcap-bpf").value, duration_sec: Number($("pcap-dur").value || 20) }, t("wanTracePcapTitle", "Live Packet Capture (PCAP)"))) await showCaptures();
      } catch (e) { fail(e); }
    });
  }

  // HTTP requests, DNS queries and TLS handshakes of a capture file, read by the server
  function wireInspector(wrap, $) {
    const MAX_MB = 11, ROWS = 80, CONNECT_MS = 180000;
    const section = (title, rows, line) => `
      <div style="margin-top:6px"><strong>${title} (${rows.length})</strong>
        <div style="max-height:140px;overflow:auto;border:1px solid var(--border);border-radius:6px;padding:4px 6px;margin-top:3px;font-family:monospace;font-size:11px">
          ${rows.slice(0, ROWS).map((r) => `<div>${esc(r.src)} → ${esc(r.dst)} · ${line(r)}</div>`).join("") || `<div class="hint">—</div>`}${moreRows(rows.length, ROWS)}
        </div>
      </div>`;
    const show = (name, res) => {
      $("pcap-insp-out").innerHTML = `<div class="hint">${esc(name)} · ${esc(String(res.format || "").toUpperCase())} · ${Number(res.total_packets || 0)} ${esc(t("pcapPacketsWord", "packets"))}</div>`
        + section("HTTP", res.http || [], (r) => `<b>${esc(r.summary || "")}</b> ${r.host ? `(${esc(r.host)})` : ""}`)
        + section("DNS", res.dns || [], (r) => `${esc(r.kind)} <b>${esc(r.name)}</b> [${esc(r.qtype)}] ${esc(r.rcode || "")}`)
        + section("TLS", res.tls || [], (r) => `${esc(r.kind)} (${esc(r.version)}) ${r.sni ? `SNI: <b>${esc(r.sni)}</b>` : ""}`);
    };

    // The server reads the file through a session of the endpoint's file manager, which it ends itself when it is done.
    async function fromEndpoint(cap) {
      const out = $("pcap-insp-out"), FS = "/api/v56/rmm-agent/fs/";
      let sid = "";
      try {
        const sess = await postConfirmed(`${FS}start`, { agent_id: cap.agent_id }, `${t("pcapInspectBtn", "Inspect")} (${cap.hostname})`);
        if (!sess) return;
        sid = sess.session_id;
        out.textContent = t("pcapFetching", "Reading the file from the endpoint…");
        out.scrollIntoView({ block: "nearest" });
        const until = Date.now() + CONNECT_MS;
        let res;
        do {
          res = await fetchJson("/api/v62/pcap/inspect", { method: "POST", headers: rmmHeaders(), timeoutMs: 120000, body: JSON.stringify({ capture_id: cap.capture_id, session_id: sid }) });
        } while (res.pending && wrap.isConnected && Date.now() < until);
        if (!res.ok) throw errorFrom(res);
        show(cap.path.replace(/^.*[\\/]/, ""), res);
        out.scrollIntoView({ block: "nearest" });
      } catch (e) {
        out.textContent = `❌ ${trMsg(e.message)}`;
      } finally {
        if (sid) postJson(`${FS}stop`, { session_id: sid }).catch(() => {});  // already over when it went well
      }
    }

    $("pcap-file").addEventListener("change", async (ev) => {
      const file = ev.target.files[0], out = $("pcap-insp-out");
      if (!file) return;
      out.textContent = t("commonLoading", "Loading…");
      try {
        if (file.size > MAX_MB * 1048576) throw errorFrom({ error_key: "pcapErrFile", error: "This file can't be read. Choose a .pcap or .pcapng file of up to {mb} MB.", error_params: { mb: MAX_MB } }, 400);
        const bytes = new Uint8Array(await file.arrayBuffer());
        ev.target.value = "";  // the same file can be opened again
        let bin = "";
        for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
        const res = await postJson("/api/v62/pcap/inspect", { pcap_b64: btoa(bin) });
        show(file.name, res);
      } catch (e) { out.textContent = `❌ ${trMsg(e.message)}`; }
      ev.target.value = "";
    });
    return { fromEndpoint };
  }

  window.Z9WanTrace = { open };
})();
