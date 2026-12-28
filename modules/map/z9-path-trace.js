/* Z9 Control Center — The window that shows the way between two devices, or to an address outside. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, nodeIp, openModal } = window.Z9Core;

  function openPathTracerModal() {
    const nodes = window.Z9App?.getData?.()?.nodes || [];
    const opts = nodes.map((n) => `<option value="${esc(n.id)}">${esc(n.label || n.id)}${nodeIp(n) ? ` (${esc(nodeIp(n))})` : ""}</option>`).join("");
    const m = openModal("v42-pt-modal", `📡 ${esc(t("commonPathTracer", "Visual Path & Hop Tracer"))}`, `
      <div class="v24-row">
        <select id="v42-pt-a" style="flex:1">${opts}</select>
        <span>→</span>
        <select id="v42-pt-b" style="flex:1">${opts}</select>
        <button type="button" class="btn xs primary" id="v42-pt-go">📡 ${esc(t("pathTraceBtn", "Trace"))}</button>
      </div>
      <div class="v24-row">
        <input id="v42-pt-ext" type="text" placeholder="${esc(t("pathTraceExtTracePh", "Or external traceroute (e.g. 1.1.1.1)"))}" style="flex:1" />
        <button type="button" class="btn xs" id="v42-pt-ext-go">🌐 ${esc(t("pathTraceExtTraceBtn", "External Trace"))}</button>
      </div>
      <div id="v42-pt-out" class="hint">${esc(t("pathTracePtHint", "Pick two topology nodes or enter an external IP/domain."))}</div>
    `);
    const out = m.querySelector("#v42-pt-out");
    const trace = async (body) => {
      try { return await fetchJson("/api/v42/path-trace", { method: "POST", headers: authHeaders(), body: JSON.stringify(body) }); } catch (e) { out.textContent = `❌ ${trMsg(e.message)}`; return null; }
    };
    m.querySelector("#v42-pt-go")?.addEventListener("click", async () => {
      out.textContent = t("pathTraceTracingMsg", "Tracing…");
      const res = await trace({ fromId: m.querySelector("#v42-pt-a").value, toId: m.querySelector("#v42-pt-b").value });
      if (!res) return;
      out.innerHTML = res.reachable
        ? `<div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">${(res.hops || []).map((h, i) => `${i ? "<span>→</span>" : ""}<span class="badge ok">${esc(h.label)}</span>`).join("")}</div>`
        : `<div style="color:var(--amber)">${esc(t("pathTracePtNoPath", "No connected L2/L3 edge path found between those nodes."))}</div>`;
    });
    m.querySelector("#v42-pt-ext-go")?.addEventListener("click", async () => {
      out.textContent = t("pathTraceRunningTraceMsg", "Running traceroute…");
      const res = await trace({ externalHost: m.querySelector("#v42-pt-ext").value.trim() || " " });
      if (!res) return;
      out.innerHTML = (res.hops || []).map((h) => `<div style="font-size:12px">${h.hop}. <code>${esc(h.ip)}</code>${h.ms === "*" ? "" : ` (${esc(h.ms)} ms)`}</div>`).join("") || `<div class="hint">${esc(t("pathTracePtNoHops", "No hops returned."))}</div>`;
    });
  }

  window.Z9PathTrace = { open: openPathTracerModal };
})();
