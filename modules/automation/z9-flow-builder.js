/* Z9 Control Center — The page where flows are put together from blocks, tried and run. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, toast, askDelete, press, copyText } = window.LanMapCore;

  const { PALETTE_INTEG, PALETTE, trStarter, isYes, cfgLabel, nodeIcon, ensureIntegStatus, integrations, nodeColor } = window.LanMapFlowBlocks;
  const tab = window.LanMapAutomationTab;

  let _flows = [];
  let _flowTemplates = [];
  let _flowHistory = [];
  let _curFlowIdx = 0;
  let _selNodeId = null;
  let _connectFrom = null;
  let _jsonMode = false;
  let _traceLog = [];
  let _running = false;  // a flow of the builder runs
  let _showAllBlocks = false;
  const _onServer = new Map();  // flow id → what the server has, to know which flows were changed here

  // Has changes that are not saved. A new flow without a block counts once it got a name.
  const isChanged = (f) => !f.limited && _onServer.get(f.id) !== JSON.stringify(f)
    && (_onServer.has(f.id) || (f.nodes || []).length > 0 || f.name !== t("v41FlowDefaultName", "New Recovery Flow"));

  // Takes the server's list. Flows changed here and not saved yet stay as they are, but not the one with the id done.
  function takeFlows(list, done) {
    const cur = _flows[_curFlowIdx]?.id;
    const mine = new Map(_flows.filter((f) => f.id !== done && isChanged(f)).map((f) => [f.id, f]));
    _onServer.clear();
    list.forEach((f) => _onServer.set(f.id, JSON.stringify(f)));
    _flows = [...[...mine.values()].filter((f) => !_onServer.has(f.id)), ...list.map((f) => mine.get(f.id) || f)];
    _curFlowIdx = Math.max(0, _flows.findIndex((f) => f.id === cur));
  }

  // Shows another flow: the trace, the picked block and a half-made connection belong to the one before.
  function pick(idx) { _curFlowIdx = idx; _selNodeId = null; _traceLog = []; _connectFrom = null; }
  function addFlow(f) { _flows.unshift(f); pick(0); }

  // Throws when this can't be a flow: every block needs its own id, and connections must lead to blocks.
  function checkFlow(p) {
    const ids = new Set((Array.isArray(p?.nodes) ? p.nodes : []).map((n) => n?.id).filter(Boolean));
    const edges = p?.edges ?? [];
    if (!Array.isArray(p?.nodes) || ids.size !== p.nodes.length || !Array.isArray(edges) || edges.some((e) => !ids.has(e?.from) || !ids.has(e?.to))) {
      throw new Error(t("errFlowJson", "This is not a flow that Z9 can read."));
    }
    p.edges = edges;
    return p;
  }

  function makeEmptyFlow() {
    return { id: "flow_" + Date.now().toString(36), name: t("v41FlowDefaultName", "New Recovery Flow"), enabled: true, nodes: [], edges: [] };
  }

  function renderFlowBuilder(host, acts) {
    if (!_flows.length) addFlow(makeEmptyFlow());
    const flow = _flows[_curFlowIdx] || _flows[0];
    if (!flow) return;
    acts.innerHTML = `
      <select id="v41-fl-sel" style="padding:4px 8px;border-radius:7px;background:var(--panel);color:var(--text);border:1px solid var(--border);font-size:12px">
        ${_flows.map((f, i) => `<option value="${i}" ${i === _curFlowIdx ? "selected" : ""}>${esc(trStarter(f.name))}</option>`).join("")}
        <option value="__new__">＋ ${esc(t("v41FlowNew", "New Flow"))}</option>
      </select>
      ${_flowTemplates.length ? `<select id="v41-fl-tpl" style="padding:4px 8px;border-radius:7px;background:var(--panel);color:var(--text);border:1px solid var(--border);font-size:12px" title="${esc(t("v41FlowTemplates", "Load Flow Template"))}">
        <option value="">📚 ${esc(t("v41FlowTemplates", "Templates…"))}</option>
        ${_flowTemplates.map((tp, i) => `<option value="${i}">${esc(trStarter(tp.name))}</option>`).join("")}
      </select>` : ""}
      <button type="button" class="btn xs" id="v41-fl-new">＋ ${esc(t("v41FlowNew", "New Flow"))}</button>
      <button type="button" class="btn xs" id="v41-fl-ai" disabled style="border-color:var(--purple);color:var(--purple);opacity:0.45;cursor:not-allowed" title="${esc(t("v51AiNotConfiguredTip", "Enable Local AI in Settings → Local AI & Copilot to use AI Build"))}">🧠 ${esc(t("v51AiBuildFlow", "AI Build"))}</button>
      <button type="button" class="btn xs" id="v41-fl-dup" title="${esc(t("v41FlowDup", "Duplicate Flow"))}">⎘</button>
      <button type="button" class="btn xs ${_jsonMode ? "primary" : ""}" id="v41-fl-json" title="${esc(t("v54FlowJsonTip", "Toggle Live JSON Editor"))}">{ } ${esc(t("v54FlowJsonBtn", "JSON"))}</button>
      <button type="button" class="btn xs" id="v41-fl-exp" title="${esc(t("v41FlowExport", "Export JSON"))}">⬇</button>
      <button type="button" class="btn xs" id="v41-fl-imp" title="${esc(t("v41FlowImport", "Import JSON"))}">⬆</button>
      <button type="button" class="btn xs" id="v41-fl-del" title="${esc(t("v41FlowDel", "Delete Flow"))}">🗑</button>
      <button type="button" class="btn xs" id="v41-fl-dry" ${_running ? "disabled" : ""}>▶ ${esc(t("v41FlowDry", "Dry-Run"))}</button>
      <button type="button" class="btn xs" id="v41-fl-run" ${_running ? "disabled" : ""} style="border-color:var(--green);color:var(--green)">🚀 ${esc(t("v41FlowLive", "Live Run"))}</button>
      <button type="button" class="btn xs primary" id="v41-fl-save" ${_running ? "disabled" : ""}>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
    `;
    acts.querySelector("#v41-fl-sel")?.addEventListener("change", (e) => {
      if (e.target.value === "__new__") {
        addFlow(makeEmptyFlow());
        renderFlowBuilder(host, acts);
        return;
      }
      pick(Number(e.target.value || 0));
      renderFlowBuilder(host, acts);
    });
    acts.querySelector("#v41-fl-tpl")?.addEventListener("change", (e) => {
      const idx = e.target.value;
      if (idx === "") return;
      const tp = _flowTemplates[Number(idx)];
      if (!tp) return;
      const cloned = JSON.parse(JSON.stringify(tp));
      cloned.id = "flow_" + Date.now().toString(36);
      cloned.enabled = true;
      addFlow(cloned);
      renderFlowBuilder(host, acts);
    });
    acts.querySelector("#v41-fl-new")?.addEventListener("click", () => {
      addFlow(makeEmptyFlow());
      renderFlowBuilder(host, acts);
    });
    const aiBtn = acts.querySelector("#v41-fl-ai");
    if (aiBtn) {
      fetchJson("/api/v51/ai/options").then((opts) => {
        if (opts && opts.aiConfigured) {
          aiBtn.disabled = false;
          aiBtn.style.opacity = "1";
          aiBtn.style.cursor = "pointer";
          aiBtn.title = t("v51AiBuildFlow", "AI Build");
        }
      }).catch(() => {});
    }
    aiBtn?.addEventListener("click", () => {
      if (aiBtn.disabled) return;
      window.LanMapFlowAi.open((made, line) => {
        addFlow(made);
        _traceLog = [line];
        tab.draw(false);
      });
    });
    acts.querySelector("#v41-fl-dup")?.addEventListener("click", () => {
      const copy = JSON.parse(JSON.stringify(flow));
      copy.id = "flow_" + Date.now().toString(36);
      copy.name = `${trStarter(flow.name)} (2)`;
      addFlow(copy);
      renderFlowBuilder(host, acts);
    });
    acts.querySelector("#v41-fl-json")?.addEventListener("click", () => {
      _jsonMode = !_jsonMode;
      renderFlowBuilder(host, acts);
    });
    acts.querySelector("#v41-fl-exp")?.addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(flow, null, 2)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `${flow.id || "flow"}.json`;
      a.click();
    });
    acts.querySelector("#v41-fl-imp")?.addEventListener("click", () => {
      const txt = window.prompt(t("v41FlowImportPrompt", "Paste exported Flow JSON:"), "");
      if (!txt) return;
      try {
        const obj = JSON.parse(txt);
        checkFlow(obj);
        obj.id = "flow_" + Date.now().toString(36);
        addFlow(obj);
        renderFlowBuilder(host, acts);
      } catch (err) { toast(err instanceof SyntaxError ? t("errFlowJson", "This is not a flow that Z9 can read.") : err.message, "err"); }
    });
    press(acts.querySelector("#v41-fl-del"), async () => {
      if (!(await askDelete(trStarter(flow.name)))) return;
      const res = await fetchJson("/api/v41/flows/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: flow.id }) });
      takeFlows(res.flows || [], flow.id);
      pick(0);
      tab.draw(false);
    });
    const saveCur = async () => {
      if (flow.limited) throw new Error(t("errFlowLimited", "Sign in as an administrator to see and change flows."));
      const sent = JSON.stringify(flow);
      const res = await fetchJson("/api/v41/flows", { method: "POST", headers: authHeaders(), body: sent });
      takeFlows(res.flows || [], JSON.stringify(flow) === sent ? flow.id : "");  // changed while it was saved: keep the change
    };
    press(acts.querySelector("#v41-fl-save"), async () => {
      await saveCur();
      _traceLog = [{ ts: new Date().toTimeString().slice(0, 8), label: flow.name, branch: "ok", detail: t("v41FlowSaved", "Flow saved ✓") }];
      tab.draw(false);
    });
    const runFlow = async (dryRun) => {
      const shown = () => tab.isOpen("builder") && _flows[_curFlowIdx]?.id === flow.id;
      const draw = () => { if (tab.isOpen("builder")) tab.draw(false); };
      _running = true;
      draw();
      let trace = [];
      try {
        await saveCur();
        trace = (await fetchJson("/api/v41/flows/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: flow.id, dryRun }) })).trace || [];
        if (shown()) _traceLog = trace;
        fetchJson("/api/v41/flows/history", { headers: authHeaders() }).then((h) => { _flowHistory = h.history || []; draw(); }).catch(() => {});
      } finally {
        _running = false;
        draw();
      }
      if (!dryRun) {
        trace.forEach((tr) => {
          if (tr.audioEvent) {
            window.LanMapAudio?.playChime(tr.audioEvent.kind || "alert");
            if (tr.audioEvent.message) window.LanMapAudio?.speakAlert(tr.audioEvent.message);
          }
        });
      }
      // The blocks light up one after the other
      trace.forEach((tr, i) => {
        setTimeout(() => {
          const el = shown() && document.querySelector(`#flows-view .v41-node[data-nid="${CSS.escape(tr.nodeId || "")}"]`);
          if (el && tr.branch !== "paused") el.classList.add(tr.branch === "fail" ? "run-fail" : "run-ok");
        }, 200 + i * 160);
      });
    };
    press(acts.querySelector("#v41-fl-dry"), () => runFlow(true));
    press(acts.querySelector("#v41-fl-run"), async () => {
      if (await window.LanMapUI.confirm(t("v41LiveConfirm", "Run this flow for real? Its blocks act on your devices."), { danger: true })) await runFlow(false);
    });

    if (!integrations.status) {
      ensureIntegStatus().then(() => { if (integrations.status && tab.isOpen("builder")) tab.draw(false); });
    }
    const integMap = integrations.status || {};
    let _hiddenBlkCount = 0;
    const palHtml = PALETTE.map((g, idx) => {
      if (!window._v41OpenPalGroups) window._v41OpenPalGroups = new Set([PALETTE[0]?.catKey || "v41PalTrig"]);
      const isOpen = window._v41OpenPalGroups.has(g.catKey);
      const visibleItems = g.items.filter((it) => {
        const req = PALETTE_INTEG[it.type];
        if (!req || integMap[req] === undefined || integMap[req]) return true;
        _hiddenBlkCount++;
        return _showAllBlocks;
      });
      if (!visibleItems.length) return "";
      return `
      <details class="v41-pal-group" data-pcat="${esc(g.catKey)}" ${isOpen ? "open" : ""} style="border:1px solid var(--border);border-radius:8px;padding:4px 6px;background:var(--panel-2)">
        <summary class="v41-pal-cat" style="color:${g.color};cursor:pointer;list-style:none;display:flex;align-items:center;justify-content:space-between;padding:4px 3px;margin:0;user-select:none">
          <span>▸ ${esc(t(g.catKey, g.cat))}</span>
          <span class="badge" style="font-size:10px;padding:0 5px">${visibleItems.length}</span>
        </summary>
        <div style="display:flex;flex-direction:column;gap:4px;margin-top:5px">
          ${visibleItems.map((it) => {
            const req = PALETTE_INTEG[it.type];
            const uncfg = req && integMap[req] === false;
            if (uncfg) {
              return `<div style="display:flex;align-items:center;gap:4px;opacity:0.55">
                <button type="button" class="v41-pal-btn" data-add="${esc(it.type)}" style="flex:1" title="${esc(t("v61FlowNotCfg", "Integration not configured yet"))}">${nodeIcon(it.type, 14)}<span>${esc(t(it.labelKey, it.label))}</span></button>
                ${integrations.cards[req] ? `<button type="button" class="btn xs v61-cfg-jump" data-card="${esc(integrations.cards[req])}" title="${esc(t("v61PalCfg", "Set this up"))}" aria-label="${esc(t("v61PalCfg", "Set this up"))}" style="padding:2px 6px;font-size:10px">⚙↗</button>` : ""}
              </div>`;
            }
            return `<button type="button" class="v41-pal-btn" data-add="${esc(it.type)}">${nodeIcon(it.type, 14)}<span>${esc(t(it.labelKey, it.label))}</span></button>`;
          }).join("")}
        </div>
      </details>`;
    }).join("");

    if (_jsonMode) {
      host.innerHTML = `
        <div style="max-width:1540px;margin:0 auto;background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:8px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <div style="display:flex;align-items:center;gap:8px">
              <strong style="font-size:13px">{ } ${esc(t("v54FlowJsonTitle", "Live Flow JSON Editor"))}</strong>
              <span id="v41-json-status" class="badge ok" style="font-size:11px">✓ ${esc(t("v54JsonValid", "Valid JSON"))} (${(flow.nodes || []).length} / ${(flow.edges || []).length})</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              <button type="button" class="btn xs" id="v41-json-fmt">${esc(t("v54JsonFormat", "Format"))}</button>
              <button type="button" class="btn xs" id="v41-json-copy">${esc(t("copyBtn", "Copy"))}</button>
              <button type="button" class="btn xs primary" id="v41-json-apply">${esc(t("v54JsonApply", "Apply to Canvas"))}</button>
              <button type="button" class="btn xs" id="v41-json-visual">${esc(t("v54JsonVisual", "Visual View"))}</button>
            </div>
          </div>
          <textarea id="v41-json-ed" spellcheck="false" style="width:100%;min-height:480px;font-family:ui-monospace,Consolas,monospace;font-size:12px;line-height:1.45;padding:10px;border-radius:8px;border:1px solid var(--border);background:var(--surface,#0b1120);color:var(--text,#e2e8f0);resize:vertical;box-sizing:border-box">${esc(JSON.stringify(flow, null, 2))}</textarea>
        </div>
      `;
      const ed = host.querySelector("#v41-json-ed");
      const st = host.querySelector("#v41-json-status");
      const validate = () => {
        try {
          const parsed = checkFlow(JSON.parse(ed.value));
          if (st) {
            st.className = "badge ok";
            st.style.color = "";
            st.textContent = `✓ ${t("v54JsonValid", "Valid JSON")} (${parsed.nodes.length} / ${(parsed.edges || []).length})`;
          }
          return parsed;
        } catch (err) {
          if (st) {
            st.className = "badge";
            st.style.color = "var(--danger-text,var(--red))";
            st.textContent = `✕ ${err instanceof SyntaxError ? err.message : trMsg(err.message)}`;
          }
          return null;
        }
      };
      ed?.addEventListener("input", validate);
      host.querySelector("#v41-json-fmt")?.addEventListener("click", () => {
        const p = validate();
        if (p && ed) ed.value = JSON.stringify(p, null, 2);
      });
      host.querySelector("#v41-json-copy")?.addEventListener("click", () => copyText(ed.value));
      host.querySelector("#v41-json-apply")?.addEventListener("click", () => {
        const p = validate();
        if (!p) return;
        p.id = flow.id || p.id || ("flow_" + Date.now().toString(36));
        _flows[_curFlowIdx] = p;
        _selNodeId = null;
        _jsonMode = false;
        renderFlowBuilder(host, acts);
      });
      host.querySelector("#v41-json-visual")?.addEventListener("click", () => {
        _jsonMode = false;
        renderFlowBuilder(host, acts);
      });
      window.LanMapFlowWebhooks.mount();
      return;
    }

    const selNode = (flow.nodes || []).find((n) => n.id === _selNodeId) || null;
    host.innerHTML = `
      <div class="v41-flow-shell">
        <div class="v41-panel">
          <div class="v41-panel-title" style="display:flex;align-items:center;justify-content:space-between;gap:6px">
            <span style="display:inline-flex;align-items:center;gap:5px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("box", 15, true) : ""}<span>${esc(t("v41PaletteTitle", "Node Palette"))}</span></span>
            <button type="button" class="btn xs" id="v61-pal-toggle" style="font-size:10px;padding:2px 7px" title="${esc(t("v61PalToggleTip", "Show only blocks for configured integrations, or show all blocks"))}">${_showAllBlocks ? esc(t("v61PalReadyOnly", "Ready Only")) : esc(t("v61PalShowAll", "Show All")) + (_hiddenBlkCount ? ` (+${_hiddenBlkCount})` : "")}</button>
          </div>
          <div class="hint" style="font-size:11px">${esc(t("v41PaletteHint", "Click a block to add it to the canvas, drag to position, and click 🔗 to wire branches."))}</div>
          ${palHtml}
        </div>
        <div class="v41-canvas-wrap">
          <div class="v41-canvas-inner" id="v41-canvas">
            <svg class="v41-svg" id="v41-wires"></svg>
          </div>
        </div>
        <div class="v41-panel">
          <div class="v41-panel-title">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("settings", 15, true) : ""}<span>${esc(t("v41InspectorTitle", "Inspector & Live Trace"))}</span></div>
          <label class="hint" style="font-size:11px">${esc(t("v41FlowNameLbl", "Flow Name"))}</label>
          <input id="v41-fl-name" type="text" value="${esc(trStarter(flow.name))}" />
          <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px"><input id="v41-fl-en" type="checkbox" ${flow.enabled === false ? "" : "checked"} /> ${esc(t("v48Enabled", "Enabled"))}</label>
          <div id="v41-node-insp" style="border-top:1px solid var(--border);padding-top:8px"></div>
          <div style="border-top:1px solid var(--border);padding-top:8px;margin-top:auto">
            <div class="v41-panel-title" style="font-size:11.5px;margin-bottom:4px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("fileText", 13, true) : ""}<span>${esc(t("v41TraceTitle", "Execution Trace"))}</span></div>
            <div id="v41-trace-box" style="max-height:190px;overflow:auto;display:flex;flex-direction:column;gap:4px;font-size:11px">
              ${_running ? `<div class="hint">⏳ ${esc(t("v41ConRunning", "Running…"))}</div>` : _traceLog.length ? _traceLog.map((tr) => `
                <div style="padding:4px 6px;border-radius:6px;border:1px solid var(--border);background:var(--surface,var(--panel-2))">
                  <span style="color:${tr.branch === "fail" ? "var(--red)" : (tr.branch === "paused" ? "var(--amber)" : "var(--green)")};font-weight:700">${tr.branch === "fail" ? "✕" : (tr.branch === "paused" ? "⏸" : "✓")}</span>
                  <b>${esc(tr.label)}</b> <span class="hint">${esc(tr.ts || "")}</span><br/>
                  <span class="hint">${esc(window.LanMapCore.serverText(tr.detailKey, tr.detail, tr.detailParams))}</span>
                </div>`).join("") : `<div class="hint">${esc(t("v41TraceEmpty", "Click ▶ Dry-Run or 🚀 Live Run to trace execution."))}</div>`}
            </div>
            ${_flowHistory.length ? `<div style="border-top:1px solid var(--border);margin-top:8px;padding-top:6px">
              <div class="v41-panel-title" style="font-size:11px;margin-bottom:4px">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("clock", 13, true) : ""}<span>${esc(t("v41HistoryTitle", "Recent Runs"))} (${_flowHistory.length})</span></div>
              <div style="max-height:110px;overflow:auto;display:flex;flex-direction:column;gap:3px;font-size:10.5px">
                ${_flowHistory.slice(0, 8).map((h) => `<div style="display:flex;justify-content:space-between;gap:4px"><span style="color:${h.status === "ok" ? "var(--green)" : "var(--amber)"}">●</span><span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(h.failed || "")}">${esc(trStarter(h.flowName))} ${h.dryRun ? `(${esc(t("v41FlowDry", "Dry-Run"))})` : ""}</span><span class="hint">${h.durationMs || 0}ms</span></div>`).join("")}
              </div>
            </div>` : ""}
          </div>
        </div>
      </div>
    `;

    host.querySelector("#v41-fl-name")?.addEventListener("input", (e) => { flow.name = e.target.value; });
    host.querySelector("#v41-fl-en")?.addEventListener("change", (e) => { flow.enabled = e.target.checked; });
    host.querySelector("#v61-pal-toggle")?.addEventListener("click", () => {
      _showAllBlocks = !_showAllBlocks;
      renderFlowBuilder(host, acts);
    });
    host.querySelectorAll(".v61-cfg-jump").forEach((b) => {
      b.addEventListener("click", (ev) => {
        ev.stopPropagation();
        window.LanMapSearchAll.openSettingsCard(b.dataset.card);
      });
    });
    host.querySelectorAll(".v41-pal-group").forEach((det) => {
      det.addEventListener("toggle", () => {
        if (!window._v41OpenPalGroups) window._v41OpenPalGroups = new Set();
        if (det.open) window._v41OpenPalGroups.add(det.dataset.pcat);
        else window._v41OpenPalGroups.delete(det.dataset.pcat);
      });
    });
    host.querySelectorAll("[data-add]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const typ = btn.dataset.add;
        let tmpl = null;
        for (const g of PALETTE) { const f = g.items.find((x) => x.type === typ); if (f) tmpl = f; }
        if (!tmpl) return;
        const idx = (flow.nodes || []).length;
        const nid = "n" + Date.now().toString(36).slice(-4) + idx;
        const node = { id: nid, type: typ, label: t(tmpl.labelKey, tmpl.label), x: 40 + (idx % 4) * 240, y: 40 + Math.floor(idx / 4) * 140, cfg: JSON.parse(JSON.stringify(tmpl.cfg)) };
        flow.nodes.push(node);
        _selNodeId = nid;
        renderFlowBuilder(host, acts);
      });
    });

    const canvas = host.querySelector("#v41-canvas");
    const svg = host.querySelector("#v41-wires");
    const maxX = Math.max(1320, ...(flow.nodes || []).map((n) => (Number(n.x) || 0) + 280));
    const maxY = Math.max(560, ...(flow.nodes || []).map((n) => (Number(n.y) || 0) + 180));
    canvas.style.width = `${maxX}px`;
    canvas.style.height = `${maxY}px`;

    const drawWires = () => {
      const nm = Object.fromEntries((flow.nodes || []).map((n) => [n.id, n]));
      svg.innerHTML = (flow.edges || []).map((e, i) => {
        const a = nm[e.from], b = nm[e.to];
        if (!a || !b) return "";
        const x1 = (a.x || 0) + 200, y1 = (a.y || 0) + (e.branch === "fail" ? 64 : 36);
        const x2 = (b.x || 0), y2 = (b.y || 0) + 42;
        const dx = Math.max(40, Math.abs(x2 - x1) * 0.5);
        const col = e.branch === "fail" ? "#ef4444" : "#22c55e";
        const d = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
        return `<path d="${d}" fill="none" stroke="${col}" stroke-width="2.4" opacity="0.85"/>
          <path class="v41-wire-hit" data-e="${i}" d="${d}" fill="none" stroke="transparent" stroke-width="14" style="pointer-events:stroke;cursor:pointer"><title>${esc(t("v41WireDel", "Click to remove this connection"))}</title></path>`;
      }).join("");
      svg.querySelectorAll(".v41-wire-hit").forEach((p) => p.addEventListener("click", () => {
        flow.edges.splice(Number(p.dataset.e), 1);
        drawWires();
      }));
    };

    (flow.nodes || []).forEach((n) => {
      const el = document.createElement("div");
      el.className = "v41-node" + (n.id === _selNodeId ? " sel" : "");
      el.dataset.nid = n.id;
      el.style.left = (n.x || 20) + "px";
      el.style.top = (n.y || 20) + "px";
      const col = nodeColor(n.type);
      const summary = Object.entries(n.cfg || {}).filter(([k]) => k !== "script").slice(0, 2).map(([k, v]) => `${cfgLabel(k)}: ${v && typeof v === "object" ? JSON.stringify(v) : trStarter(v)}`).join(" · ") || (n.cfg?.script ? `${n.cfg.script.slice(0, 34)}…` : "—");
      el.innerHTML = `
        <div class="v41-node-head" style="border-left:4px solid ${col}">
          <span style="display:inline-flex;align-items:center;gap:5px;min-width:0">${nodeIcon(n.type, 13)}<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(trStarter(n.label))}</span></span>
          <span style="display:flex;gap:3px">
            <button type="button" class="btn xs v41-wire-ok" title="${esc(t("v41WireOkTip", "Wire Success (OK) branch"))}" style="padding:1px 4px;font-size:10px;color:var(--green)">🔗</button>
            <button type="button" class="btn xs v41-wire-fail" title="${esc(t("v41WireFailTip", "Wire Failure branch"))}" style="padding:1px 4px;font-size:10px;color:var(--red)">✕→</button>
          </span>
        </div>
        <div class="v41-node-body">${esc(summary)}</div>
      `;
      el.addEventListener("mousedown", (ev) => {
        if (ev.target.closest("button")) return;
        if (_connectFrom && _connectFrom.id !== n.id) {
          const { id: from, branch } = _connectFrom;
          if (!flow.edges.some((e) => e.from === from && e.to === n.id && e.branch === branch)) flow.edges.push({ from, to: n.id, branch });
          _connectFrom = null;
          renderFlowBuilder(host, acts);
          return;
        }
        _selNodeId = n.id;
        const sx = ev.clientX, sy = ev.clientY, ox = n.x || 0, oy = n.y || 0;
        const onMove = (m) => {
          n.x = Math.max(8, ox + (m.clientX - sx));
          n.y = Math.max(8, oy + (m.clientY - sy));
          el.style.left = n.x + "px";
          el.style.top = n.y + "px";
          drawWires();
        };
        const onUp = () => {
          window.removeEventListener("mousemove", onMove);
          window.removeEventListener("mouseup", onUp);
          renderFlowBuilder(host, acts);
        };
        window.addEventListener("mousemove", onMove);
        window.addEventListener("mouseup", onUp);
      });
      el.querySelector(".v41-wire-ok")?.addEventListener("click", (e) => { e.stopPropagation(); _connectFrom = { id: n.id, branch: "ok" }; });
      el.querySelector(".v41-wire-fail")?.addEventListener("click", (e) => { e.stopPropagation(); _connectFrom = { id: n.id, branch: "fail" }; });
      canvas.appendChild(el);
    });
    drawWires();

    // Node Inspector
    const insp = host.querySelector("#v41-node-insp");
    if (!selNode) {
      insp.innerHTML = `<div class="hint" style="font-size:11.5px">${esc(t("v41SelectNodeHint", "Click a node on the canvas to configure its target, script, SSH key, or delete it."))}</div>`;
    } else {
      const cfg = selNode.cfg || (selNode.cfg = {});
      const isScript = selNode.type === "act_bash_ssh" || selNode.type === "act_powershell";
      const hasMaxRuntime = isScript || selNode.type === "act_ansible" || (selNode.type === "act_plug" && cfg.kind === "ha");  // a Shelly plug keeps the time itself
      const defaultMaxRt = selNode.type === "act_plug" ? 30 : 180;
      const maxRtCap = selNode.type === "act_plug" ? 600 : 3600;
      const keyOpts = `<option value="">${esc(t("v41DefSshKey", "(Default SSH key / agent)"))}</option>` + tab.data.sshKeys.map((k) => `<option value="${esc(k.id)}" ${cfg.keyId === k.id ? "selected" : ""}>🔑 ${esc(k.name)} (${esc(k.keyType)})</option>`).join("");
      insp.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
          <b style="display:inline-flex;align-items:center;gap:6px">${nodeIcon(selNode.type, 15)}<span>${esc(trStarter(selNode.label))}</span></b>
          <button type="button" class="btn xs danger" id="v41-n-del">🗑</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:6px;font-size:11.5px">
          <input id="v41-ni-lbl" type="text" value="${esc(trStarter(selNode.label))}" placeholder="${esc(t("v41NodeLabelPh", "Label"))}" style="width:100%" />
          ${Object.keys(cfg).filter((k) => k !== "script" && k !== "keyId" && k !== "psMode" && k !== "maxRuntimeSec").map((k) =>
            `<label class="hint" style="font-size:10.5px">${esc(cfgLabel(k))}${cfg[k] && typeof cfg[k] === "object"
              ? `<textarea class="v41-ni-json" data-k="${esc(k)}" rows="6" spellcheck="false" style="width:100%;margin-top:2px;font-family:ui-monospace,monospace;font-size:11px">${esc(JSON.stringify(cfg[k], null, 1))}</textarea>`
              : typeof cfg[k] === "boolean" || k === "negate" ? `<input class="v41-ni-yes" data-k="${esc(k)}" type="checkbox" ${isYes(cfg[k]) ? "checked" : ""} style="margin-left:6px;vertical-align:middle" />`
              : `<input class="v41-ni-cfg" data-k="${esc(k)}" type="text" value="${esc(cfg[k])}" style="width:100%;margin-top:2px" />`}</label>`
          ).join("")}
          ${hasMaxRuntime ? `
            <label class="hint" style="font-size:10.5px">${esc(t("v41MaxRuntimeLbl", "Max runtime (seconds)"))}
              <input id="v41-ni-maxrt" type="number" min="3" max="${maxRtCap}" value="${esc(cfg.maxRuntimeSec ?? defaultMaxRt)}" style="width:100%;margin-top:2px" />
            </label>` : ""}
          ${selNode.type === "act_subflow" ? `<div class="hint" style="font-size:10.5px">${esc(t("v85SubflowDepthHint", "Maximum 5 nested sub-flow calls per run; cycles (e.g. A → B → A) are blocked automatically."))}</div>` : ""}
          ${selNode.type === "act_powershell" ? `
            <label class="hint" style="font-size:10.5px">${esc(t("v41ModeLbl", "Mode"))}
              <select id="v41-ni-psmode" style="width:100%;margin-top:2px">
                <option value="powershell_ssh" ${cfg.psMode !== "powershell_local" ? "selected" : ""}>${esc(t("v41PsSshOpt", "PowerShell over SSH (Windows OpenSSH)"))}</option>
                <option value="powershell_local" ${cfg.psMode === "powershell_local" ? "selected" : ""}>${esc(t("v41PsLocalOpt", "Local PowerShell (Windows Host)"))}</option>
              </select>
            </label>` : ""}
          ${isScript ? `
            <label class="hint" style="font-size:10.5px">${esc(t("v41SshKeyLbl", "SSH Vault Key"))}<select id="v41-ni-key" style="width:100%;margin-top:2px">${keyOpts}</select></label>
            <label class="hint" style="font-size:10.5px">${esc(t("v41ScriptLbl", "Script"))} (${selNode.type === "act_bash_ssh" ? "Bash" : "PowerShell"})
              <textarea id="v41-ni-scr" rows="5" style="width:100%;margin-top:2px;font-family:ui-monospace,monospace;font-size:11px">${esc(cfg.script || "")}</textarea>
            </label>` : ""}
        </div>
      `;
      insp.querySelector("#v41-ni-lbl")?.addEventListener("input", (e) => { selNode.label = e.target.value; });
      insp.querySelectorAll(".v41-ni-cfg").forEach((inp) => inp.addEventListener("input", () => { cfg[inp.dataset.k] = inp.value; }));
      insp.querySelectorAll(".v41-ni-yes").forEach((box) => box.addEventListener("change", () => { cfg[box.dataset.k] = box.checked; }));
      insp.querySelectorAll(".v41-ni-json").forEach((ta) => ta.addEventListener("input", () => {
        try { cfg[ta.dataset.k] = JSON.parse(ta.value); ta.style.borderColor = ""; } catch (_) { ta.style.borderColor = "#ef4444"; }  // red: not taken into use
      }));
      insp.querySelector("#v41-ni-key")?.addEventListener("change", (e) => { cfg.keyId = e.target.value; });
      insp.querySelector("#v41-ni-maxrt")?.addEventListener("input", (e) => {
        const n = Number(e.target.value);
        cfg.maxRuntimeSec = n > 0 ? Math.max(3, Math.min(maxRtCap, Math.round(n))) : defaultMaxRt;
      });
      insp.querySelector("#v41-ni-maxrt")?.addEventListener("change", (e) => { e.target.value = cfg.maxRuntimeSec; });  // what is really used
      insp.querySelector("#v41-ni-psmode")?.addEventListener("change", (e) => { cfg.psMode = e.target.value; });
      insp.querySelector("#v41-ni-scr")?.addEventListener("input", (e) => { cfg.script = e.target.value; });
      insp.querySelector("#v41-n-del")?.addEventListener("click", () => {
        flow.nodes = flow.nodes.filter((x) => x.id !== selNode.id);
        flow.edges = flow.edges.filter((e) => e.from !== selNode.id && e.to !== selNode.id);
        _selNodeId = null;
        renderFlowBuilder(host, acts);
      });
    }
    window.LanMapFlowWebhooks.mount();
  }

  tab.pages.builder = renderFlowBuilder;
  tab.onFlows((flows, templates, history) => {
    takeFlows(flows);
    _flowTemplates = templates;
    _flowHistory = history;
  });

  async function openFlow(id) {
    const find = () => _flows.findIndex((f) => f.id === id);
    if (find() < 0) await tab.load();
    if (find() >= 0) pick(find());
    tab.show("builder");
  }
  window.LanMapFlowBuilder = { open: openFlow };

  window.LanMapHelp.registerTopic("flows", "v90HelpTFlows", "Automation: flow builder", [["v54HelpFlows1", "Click blocks in the left palette to add them, drag to arrange, and wire green (OK) or red (Fail) branches."], ["v54HelpFlows2", "Use AI Build to generate workflows from natural language, or click { } JSON to edit the flow JSON directly."], ["v54HelpFlows3", "Use Inbound Flow Webhooks below the canvas to trigger flows from Home Assistant, Grafana, or NUT."]]);
})();
