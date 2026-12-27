/* Z9 Control Center — PrusaLink 3D printer: the card on the Stats tab, the box in the map's side panel and the lines in the
 * map's hover box. All three show the same answer of /api/v50/prusa/status; the server says which device on the map it is.
 */
(() => {
  "use strict";

  const core = () => window.LanMapCore;
  const esc = (s) => core().esc(s);
  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const fetchJson = (url, opts) => core().fetchJson(url, opts);
  const adminHeaders = () => core().authHeaders({ "Content-Type": "application/json" });
  const ask = async (msg) => (window.LanMapUI?.confirm ? window.LanMapUI.confirm(msg, { danger: true }) : window.confirm(msg));
  const onClick = (el, fn) => el?.addEventListener("click", async (ev) => {
    try { await fn(ev); } catch (e) { core().toast(e.message, "err"); }
  });
  const REFRESH_MS = 15000;

  let last = null;     // the latest answer about the printer
  let asked = 0;       // when it was asked for
  let pending = null;
  let panel = null;    // { body, node } of the open side panel

  function fmtSec(sec) {
    const s = Math.max(0, Math.round(Number(sec || 0)));
    if (!s) return "—";
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
    return h ? `${h}h ${m}m` : `${m}m`;
  }

  const isPrinter = (node) => Boolean(last?.active && last.nodeId && node && String(node.id) === last.nodeId);

  function renderLive(view, d) {
    const live = view.querySelector(".prusa-live");
    const small = view.classList.contains("kv-box");
    const pr = (d.details && d.details.printer) || d.details || {};
    const jSt = (d.details && d.details.job) || {};
    const jInfo = d.jobInfo || {};
    const hasJob = Boolean(jInfo.fileName || jInfo.progress != null || jSt.progress != null);
    const state = d.ok ? String(pr.state || jInfo.state || t("onlineUpper", "ONLINE")) : t("offline", "Offline");
    const stCol = state === "PRINTING" ? "var(--accent)" : (d.ok ? "var(--green)" : "var(--red)");
    const noz = pr.temp_nozzle != null ? `${Math.round(pr.temp_nozzle)}° / ${Math.round(pr.target_nozzle || 0)}°C` : "—";
    const bed = pr.temp_bed != null ? `${Math.round(pr.temp_bed)}° / ${Math.round(pr.target_bed || 0)}°C` : "—";
    const spd = pr.speed != null ? `${pr.speed}% / ${pr.flow ?? 100}%` : "—";
    const zVal = pr.axis_z != null ? `${Number(pr.axis_z).toFixed(1)} mm` : "—";
    const rawProg = jInfo.progress != null ? jInfo.progress : jSt.progress;
    const prog = rawProg != null ? Math.max(0, Math.min(100, Number(rawProg))) : null;
    const remSec = jInfo.timeRemaining != null ? jInfo.timeRemaining : jSt.time_remaining;
    const elapSec = jInfo.timePrinting != null ? jInfo.timePrinting : jSt.time_printing;
    const etaStr = remSec ? new Date(Date.now() + Number(remSec) * 1000).toTimeString().slice(0, 5) : "—";
    const jobId = jInfo.id != null ? jInfo.id : jSt.id;
    const isPaused = state.toUpperCase() === "PAUSED";
    const isPrinting = state.toUpperCase() === "PRINTING";
    const sizeStr = jInfo.fileSize ? (jInfo.fileSize > 1048576 ? `${(jInfo.fileSize / 1048576).toFixed(1)} MB` : `${Math.round(jInfo.fileSize / 1024)} KB`) : "";
    const move = live.querySelector(".stats-move-btns");  // the ◀ ▶ that the Stats tab adds to every card
    live.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div class="ln-head-left" style="display:flex;align-items:center;gap:6px;min-width:0">
          <h3${small ? ' style="font-size:12px"' : ""}>🖨️ ${esc(t("v50PrusaTitle", "PrusaLink 3D Printer"))}</h3>
          <span class="badge" style="color:${stCol};border-color:${stCol};font-weight:700">${esc(state)}</span>
        </div>
        <div class="ln-head-right" style="display:flex;gap:4px">
          ${d.ok ? `<button type="button" class="btn xs" data-prusa="files">📂 ${esc(t("v50PrusaFilesBtn", "Files"))}</button>` : ""}
          ${d.url ? `<a class="btn xs" href="${esc(d.url)}" target="_blank" rel="noopener" title="${esc(d.host)}">↗</a>` : ""}
          <button type="button" class="btn xs" data-prusa="refresh">↻</button>
        </div>
      </div>
      ${d.ok ? `
        <div style="display:grid;grid-template-columns:repeat(${small ? 2 : 4},1fr);gap:6px;text-align:center;margin-bottom:8px">
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v50PrusaNozzle", "Nozzle"))}</div><b>${esc(noz)}</b></div>
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v50PrusaBed", "Bed"))}</div><b>${esc(bed)}</b></div>
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">${esc(t("v50PrusaSpeed", "Speed/Flow"))}</div><b>${esc(spd)}</b></div>
          <div style="padding:5px;border:1px solid var(--border);border-radius:8px"><div class="hint">Z</div><b>${esc(zVal)}</b></div>
        </div>
        ${hasJob ? `
          ${jInfo.fileName ? `<div style="font-size:12px;font-weight:700;margin-bottom:4px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(jInfo.fileName)}">📄 ${esc(jInfo.fileName)} ${sizeStr ? `<span class="hint">(${esc(sizeStr)})</span>` : ""}</div>` : ""}
          <div style="margin-bottom:4px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:11.5px">
            <span><b>${prog != null ? prog.toFixed(1) + "%" : "—"}</b> ${esc(t("v50PrusaProgress", "Print Progress"))}</span>
            <span class="hint">⏳ ${esc(t("v50PrusaElapsed", "Elapsed"))}: ${esc(fmtSec(elapSec))} · ⏱ ${esc(fmtSec(remSec))} ${esc(t("v50PrusaLeft", "left"))} · ${esc(t("v50PrusaEta", "ETA"))} ${esc(etaStr)}</span>
          </div>
          ${prog != null ? `<div style="height:8px;background:rgba(148,163,184,.16);border-radius:999px;overflow:hidden;margin-bottom:8px"><div style="height:100%;width:${prog}%;background:#38bdf8;transition:width .3s"></div></div>` : ""}
          ${jobId != null ? `
            <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
              ${isPrinting ? `<button type="button" class="btn xs v50-pr-act" data-act="pause" title="${esc(t("v50PrusaPauseTip", "Pause running job (can be resumed later)"))}">⏸ ${esc(t("v50PrusaPause", "Pause"))}</button>` : ""}
              ${isPaused ? `<button type="button" class="btn xs primary v50-pr-act" data-act="resume" title="${esc(t("v50PrusaResumeTip", "Resume paused job"))}">▶ ${esc(t("v50PrusaResume", "Resume"))}</button>` : ""}
              <button type="button" class="btn xs v50-pr-act" data-act="stop" style="border-color:var(--red);color:var(--red)" title="${esc(t("v50PrusaStopTip", "Stop job permanently (cannot be resumed)"))}">⏹ ${esc(t("v50PrusaStop", "Stop"))}</button>
            </div>
          ` : ""}
        ` : `<div class="hint" style="font-size:11.5px">${esc(d.host)} · ${esc(t("v50PrusaIdle", "No active print job."))}</div>`}
      ` : `<div class="hint" style="color:var(--red);font-size:11.5px">${esc(d.host)}${d.offline ? "" : ` · ${esc(d.error || "")}`}</div>`}
    `;
    if (move) live.querySelector(".ln-head-right").appendChild(move);
    live.querySelector('[data-prusa="refresh"]')?.addEventListener("click", refresh);
    live.querySelector('[data-prusa="files"]')?.addEventListener("click", () => toggleFiles(view.querySelector(".prusa-files")));
    live.querySelectorAll(".v50-pr-act").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const act = btn.dataset.act;
        if (act === "stop" && !(await ask(t("v50PrusaStopConfirm", "Stop this print job permanently? It cannot be resumed.")))) return;
        btn.disabled = true;
        try {
          await fetchJson("/api/v50/prusa/job-action", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ action: act, jobId }) });
          setTimeout(refresh, 600);
        } catch (err) {
          btn.disabled = false;
          core().toast(err.message, "err");
        }
      });
    });
  }

  function toggleFiles(dr) {
    if (dr.style.display === "block") { dr.style.display = "none"; return; }
    dr.style.display = "block";
    let curStorage = "usb";
    let curPath = "";
    const renderDrawer = async () => {
      dr.innerHTML = `<div class="hint" style="font-size:11px">${esc(t("v24Loading", "Loading…"))}</div>`;
      const stRes = await fetchJson("/api/v50/prusa/storage").catch((e) => ({ error: e.message }));
      const storages = stRes.storage_list || [];
      if (storages.length && !storages.some((s) => (s.path || "").replace(/^\/+|\/+$/g, "") === curStorage)) {
        curStorage = (storages[0].path || "usb").replace(/^\/+|\/+$/g, "") || "usb";
      }
      const fRes = await fetchJson(`/api/v50/prusa/files?storage=${encodeURIComponent(curStorage)}&path=${encodeURIComponent(curPath)}`).catch((e) => ({ error: e.message }));
      const items = fRes.children || [];
      const fmtB = (b) => b > 1073741824 ? `${(b / 1073741824).toFixed(1)} GB` : (b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.round((b || 0) / 1024)} KB`);
      dr.innerHTML = `
        <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
          <select data-prusa="stor" style="padding:2px 6px;font-size:11px">
            ${(storages.length ? storages : [{ path: "/usb", name: "USB" }]).map((s) => {
              const sid = (s.path || "usb").replace(/^\/+|\/+$/g, "") || "usb";
              const freeTxt = s.free_space != null ? ` (${core().t("v50PrusaFree", "{size} free", { size: fmtB(s.free_space) })})` : "";
              return `<option value="${esc(sid)}" ${sid === curStorage ? "selected" : ""}>💾 ${esc(s.name || sid)}${esc(freeTxt)}</option>`;
            }).join("")}
          </select>
          ${curPath ? `<button type="button" class="btn xs" data-prusa="up">⬆ ..</button>` : ""}
          <label class="btn xs primary" style="cursor:pointer;margin-left:auto">📤 ${esc(t("v50PrusaUploadBtn", "Upload G-Code"))}<input data-prusa="upfile" type="file" accept=".gcode,.bgcode,.gco" style="display:none" /></label>
          <label style="font-size:11px;display:inline-flex;align-items:center;gap:3px"><input type="checkbox" data-prusa="pau" /> ${esc(t("v50PrusaPrintAfter", "Auto-print"))}</label>
        </div>
        <div data-prusa="upmsg" class="hint" style="font-size:11px;margin-bottom:4px">${curPath ? `/${esc(curStorage)}/${esc(curPath)}` : `/${esc(curStorage)}/`}</div>
        <div style="max-height:160px;overflow:auto;display:flex;flex-direction:column;gap:3px;font-size:11.5px">
          ${items.length ? items.map((it) => {
            const isDir = String(it.type || "").toUpperCase() === "FOLDER";
            const name = it.display_name || it.name || "";
            const fullP = curPath ? `${curPath}/${it.name}` : it.name;
            return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:3px 0;border-bottom:1px solid var(--border)">
              <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${isDir ? "📁" : "📄"} ${isDir ? `<a href="#" class="v50-pr-dir" data-p="${esc(fullP)}" style="color:var(--accent)">${esc(name)}</a>` : esc(name)} ${it.size ? `<span class="hint">(${fmtB(it.size)})</span>` : ""}</span>
              ${!isDir ? `<button type="button" class="btn xs v50-pr-print" data-p="${esc(fullP)}">▶</button>` : ""}
            </div>`;
          }).join("") : `<div class="hint">${esc(fRes.error ? core().serverText(fRes.error_key, fRes.error, fRes.error_params) : t("v50PrusaNoFiles", "No files in this folder."))}</div>`}
        </div>
      `;
      dr.querySelector('[data-prusa="stor"]')?.addEventListener("change", (e) => { curStorage = e.target.value; curPath = ""; renderDrawer(); });
      dr.querySelector('[data-prusa="up"]')?.addEventListener("click", () => { curPath = curPath.split("/").slice(0, -1).join("/"); renderDrawer(); });
      dr.querySelectorAll(".v50-pr-dir").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); curPath = a.dataset.p; renderDrawer(); }));
      dr.querySelectorAll(".v50-pr-print").forEach((b) => onClick(b, async () => {
        if (!(await ask(core().t("v50PrusaAskStart", "Start printing {name}?", { name: b.dataset.p })))) return;
        await fetchJson("/api/v50/prusa/start-print", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ storage: curStorage, path: b.dataset.p }) });
        setTimeout(refresh, 700);
      }));
      dr.querySelector('[data-prusa="upfile"]')?.addEventListener("change", (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        const upmsg = dr.querySelector('[data-prusa="upmsg"]');
        const maxMb = 11;  // the server takes 16 MB, and a file grows by a third on the way
        if (file.size > maxMb * 1048576) {
          if (upmsg) upmsg.textContent = `✕ ${core().t("v50PrusaTooBig", "The file is too large: {max} MB at most.", { max: maxMb })}`;
          return;
        }
        if (upmsg) upmsg.textContent = `⏳ ${file.name}`;
        const fr = new FileReader();
        fr.onload = async () => {
          try {
            const b64 = String(fr.result || "").split(",")[1] || "";
            const targetPath = curPath ? `${curPath}/${file.name}` : file.name;
            await fetchJson("/api/v50/prusa/upload", {
              method: "POST", headers: adminHeaders(),
              body: JSON.stringify({ storage: curStorage, path: targetPath, contentBase64: b64, printAfterUpload: Boolean(dr.querySelector('[data-prusa="pau"]')?.checked) }),
            });
            core().toast(`✓ ${file.name}`, "ok");
            renderDrawer();
          } catch (err) {
            if (upmsg) upmsg.textContent = `✕ ${err.message}`;
          }
        };
        fr.readAsDataURL(file);
      });
    };
    renderDrawer();
  }

  // The files stay open while the values above them are renewed.
  function fillView(view) {
    if (!view.querySelector(".prusa-live")) {
      view.dataset.prusaView = "1";
      view.innerHTML = '<div class="prusa-live"></div><div class="prusa-files" style="display:none;margin-top:8px;padding-top:8px;border-top:1px solid var(--border)"></div>';
    }
    renderLive(view, last);
  }

  function mountStatsCard() {
    let card = document.getElementById("v50-prusa-stats-card");
    const grid = document.getElementById("stats-grid");
    if (!last?.active) { card?.remove(); return; }
    if (!card && grid) {
      card = document.createElement("div");
      card.id = "v50-prusa-stats-card";
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    if (card) fillView(card);
  }

  function mountPanel() {
    if (!panel?.body?.isConnected || !isPrinter(panel.node)) return;
    let box = panel.body.querySelector("[data-prusa-view]");
    if (!box) {
      box = document.createElement("div");
      box.className = "kv-box";
      const diag = panel.body.querySelector('[data-panel="diagnostics"]');
      if (diag) diag.before(box);
      else panel.body.appendChild(box);
    }
    fillView(box);
  }

  function bindInspector(body, node) {
    panel = { body, node };
    mountPanel();
    if (isPrinter(node)) refreshIfOld();
  }

  function hoverHtml(node) {
    if (!isPrinter(node)) return "";
    const pr = last.details?.printer || last.details || {}, job = last.details?.job || {};
    const row = (label, value) => `<div style="display:flex;justify-content:space-between;gap:10px;margin-top:3px;font-size:11px"><span style="color:var(--muted,#94a3b8)">${esc(label)}</span><b>${esc(value)}</b></div>`;
    const deg = (now, goal) => `${Math.round(now)}° / ${Math.round(goal || 0)}°C`;
    const progress = last.jobInfo?.progress ?? job.progress, left = last.jobInfo?.timeRemaining ?? job.time_remaining;
    let rows = row(t("printerStateLbl", "Printer State"), last.ok ? String(pr.state || last.jobInfo?.state || t("onlineUpper", "ONLINE")) : t("offline", "Offline"));
    if (last.ok && pr.temp_nozzle != null) rows += row(t("v50PrusaNozzle", "Nozzle"), deg(pr.temp_nozzle, pr.target_nozzle));
    if (last.ok && pr.temp_bed != null) rows += row(t("v50PrusaBed", "Bed"), deg(pr.temp_bed, pr.target_bed));
    if (last.ok && progress != null) rows += row(t("v50PrusaProgress", "Print Progress"), `${Math.round(progress)}%${left ? ` · ${fmtSec(left)} ${t("v50PrusaLeft", "left")}` : ""}`);
    refreshIfOld();
    return `<div class="prusa-hover">${rows}</div>`;
  }

  function refreshIfOld() {
    if (Date.now() - asked > REFRESH_MS) refresh();
  }

  function refresh() {
    if (pending) return pending;
    asked = Date.now();
    pending = fetchJson("/api/v50/prusa/status").then((d) => {
      last = d;
      mountStatsCard();
      mountPanel();
      const hover = document.querySelector(".prusa-hover");
      if (hover && last.nodeId) hover.outerHTML = hoverHtml({ id: last.nodeId });
    }).catch(() => {}).finally(() => { pending = null; });
    return pending;
  }

  const inSight = () => !document.hidden && [...document.querySelectorAll("[data-prusa-view]")].some((v) => v.offsetParent !== null);

  function boot() {
    refresh();
    setInterval(() => { if (inSight()) refreshIfOld(); }, REFRESH_MS / 3);
    document.getElementById("tab-stats")?.addEventListener("click", refresh);
    document.querySelectorAll(".btn-save-integ-alias").forEach((b) => b.addEventListener("click", () => setTimeout(refresh, 800)));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);

  window.LanMapPrusa = {
    refresh, isPrinter, hoverHtml, bindInspector,
    refreshLanguage: () => {
      document.querySelectorAll("[data-prusa-view]").forEach((v) => { v.innerHTML = ""; });
      if (last) { mountStatsCard(); mountPanel(); }
    },
  };
})();
