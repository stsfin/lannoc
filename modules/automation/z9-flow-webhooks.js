/* Z9 Control Center — The addresses under the flow builder that start a flow from outside. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, toast, copyText, serverText } = window.LanMapCore;

  const guard = (fn) => async (ev) => { try { await fn(ev); } catch (e) { toast(e.message, "err"); } };

  let _whRenderSeq = 0;
  async function renderFlowWebhooksCard() {
    const view = document.getElementById("flows-view");
    const host = document.getElementById("v41-sub-host");
    // Only render on the Visual Flow Builder sub-tab (never on Self-Heal, Ansible, Vault, Console, WoL)
    if (!view || !host || !document.getElementById("v41-canvas")) {
      document.getElementById("v43-flow-webhooks-card")?.remove();
      return;
    }
    const seq = ++_whRenderSeq;
    const ensureCard = () => {
      if (!document.getElementById("v41-canvas")) return null;
      const h = document.getElementById("v41-sub-host");
      if (!h) return null;
      let c = document.getElementById("v43-flow-webhooks-card");
      if (!c) {
        c = document.createElement("div");
        c.id = "v43-flow-webhooks-card";
        c.className = "stats-chart-card";
        c.style.cssText = "max-width:1540px;margin:14px auto 0";
      }
      if (!c.isConnected || c.parentElement !== h) {
        h.appendChild(c);
      }
      return c;
    };
    let card = ensureCard();
    if (!card) return;
    try {
      const d = await fetchJson("/api/v43/flow-webhooks", { headers: authHeaders() });
      if (seq !== _whRenderSeq) return;
      card = ensureCard();
      if (!card) return;
      const origin = window.location.origin;
      const rows = (d.webhooks || []).map((w) => {
        const fullUrl = `${origin}${w.endpoint}`;
        const curlCmd = `curl -X POST "${fullUrl}" -H "X-Webhook-Secret: ${w.secret}" -H "Content-Type: application/json" -d '{"source":"homeassistant","event":"trigger"}'`;
        return `
          <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin-bottom:8px;background:var(--surface,var(--panel-2))">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:5px">
              <div style="display:flex;align-items:center;gap:8px">
                <b style="font-size:12.5px">⚡ ${esc(w.flowName)}</b>
                <span class="badge" style="color:${w.webhookEnabled ? "var(--green)" : "var(--muted)"};border-color:${w.webhookEnabled ? "var(--green)" : "var(--border)"}">${w.webhookEnabled ? esc(t("v43WhActive", "Active")) : esc(t("v43WhPaused", "Paused"))}</span>
              </div>
              <div style="display:${w.secret ? "flex" : "none"};gap:5px;flex-wrap:wrap">
                <button type="button" class="btn xs v43-wh-copy-url" data-val="${esc(fullUrl)}">📋 ${esc(t("v43WhCopyUrl", "Copy URL"))}</button>
                <button type="button" class="btn xs v43-wh-copy-curl" data-val="${esc(curlCmd)}">${window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon("terminal", 13, false) : ""}${esc(t("v43WhCopyCurl", "Copy cURL"))}</button>
                <button type="button" class="btn xs v43-wh-test" data-fid="${esc(w.flowId)}" data-sec="${esc(w.secret)}">▶ ${esc(t("v43WhTest", "Test"))}</button>
                <button type="button" class="btn xs v43-wh-toggle" data-fid="${esc(w.flowId)}" data-en="${w.webhookEnabled ? "0" : "1"}">${w.webhookEnabled ? "⏸" : "▶"}</button>
                <button type="button" class="btn xs v43-wh-rotate" data-fid="${esc(w.flowId)}" title="${esc(t("v43WhRotate", "Rotate Secret"))}">🔑</button>
                <button type="button" class="btn xs danger v43-wh-del" data-fid="${esc(w.flowId)}" title="${esc(t("v24DelBtn", "Delete"))}">🗑</button>
              </div>
            </div>
            <div style="font-family:ui-monospace,Consolas,monospace;font-size:11px;color:var(--muted);word-break:break-all">
              POST ${esc(fullUrl)} · <span style="color:var(--accent)">X-Webhook-Secret:</span> ${esc((w.secret || "").slice(0, 8))}••••••••
            </div>
          </div>`;
      }).join("") || `<div class="hint">${esc(t("v43WhEmpty", "Create a Visual Flow above to generate its inbound webhook trigger URL."))}</div>`;

      const removed = (d.removed || []).map((w) => `
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;font-size:12px"><span class="hint">${esc(w.flowName)}</span>
          <button type="button" class="btn xs v43-wh-toggle" data-fid="${esc(w.flowId)}" data-en="1">＋ ${esc(t("v43WhRestore", "Create webhook"))}</button></div>`).join("");
      const logRows = (d.log || []).slice(0, 6).map((l) => `
        <div style="display:flex;justify-content:space-between;gap:8px;padding:3px 0;border-bottom:1px solid var(--border);font-size:11px">
          <span><b>${esc(l.flowName)}</b> · <span class="hint">${esc(l.event)} (${esc(l.sourceIp || "local")})</span>${l.dryRun ? ` <span class="badge">${esc(t("v45DryRunBtn", "Dry-Run"))}</span>` : ""}</span>
          <span class="hint">${l.ok === false ? "⚠ " : ""}${esc(serverText("v43WhSteps", "Steps: {n}", { n: l.steps }))} · ${esc((window.LanMapI18n?.formatTs?.(l.ts, { seconds: true }) ?? (l.ts || "").replace("T", " ").slice(0, 19)))}</span>
        </div>`).join("");

      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🪝 ${esc(t("v43WhTitle", "Inbound Flow Webhooks & Event Trigger Bus"))}</h3>
          <button type="button" class="btn xs" id="v43-wh-ref">↻</button>
        </div>
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v43WhSub", "Trigger Z9 Control Center Visual Flows automatically from Home Assistant, UPS NUT, Grafana Alerts, Zabbix, or Uptime Kuma using per-flow secret tokens."))}</div>
        ${removed && !(d.webhooks || []).length ? "" : rows}${removed}
        <div id="v43-wh-msg" class="hint" style="font-size:11.5px;margin:4px 0"></div>
        ${logRows ? `<div style="margin-top:8px"><div class="hint" style="font-weight:700;margin-bottom:4px">📜 ${esc(t("v43WhRecent", "Recent Inbound Triggers"))}</div>${logRows}</div>` : ""}
      `;
      card.querySelector("#v43-wh-ref")?.addEventListener("click", renderFlowWebhooksCard);
      card.querySelectorAll(".v43-wh-copy-url,.v43-wh-copy-curl").forEach((b) => b.addEventListener("click", () => copyText(b.dataset.val)));
      card.querySelectorAll(".v43-wh-rotate").forEach((b) => b.addEventListener("click", guard(async () => {
        if (!(await window.LanMapUI.confirm(t("v43WhRotateAsk", "Make a new secret for this webhook? Whatever uses the old one stops working until it gets the new one."), { danger: true }))) return;
        await fetchJson("/api/v43/flow-webhooks/rotate", { method: "POST", headers: authHeaders(), body: JSON.stringify({ flowId: b.dataset.fid }) });
        renderFlowWebhooksCard();
      })));
      card.querySelectorAll(".v43-wh-toggle").forEach((b) => b.addEventListener("click", guard(async () => {
        await fetchJson("/api/v43/flow-webhooks/toggle", { method: "POST", headers: authHeaders(), body: JSON.stringify({ flowId: b.dataset.fid, enabled: b.dataset.en === "1" }) });
        renderFlowWebhooksCard();
      })));
      card.querySelectorAll(".v43-wh-del").forEach((b) => b.addEventListener("click", guard(async () => {
        if (!(await window.LanMapUI.confirm(t("v43WhDelConfirm", "Remove this inbound webhook trigger? (The Visual Flow itself is kept.)"), { danger: true }))) return;
        await fetchJson("/api/v43/flow-webhooks/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ flowId: b.dataset.fid }) });
        renderFlowWebhooksCard();
      })));
      card.querySelectorAll(".v43-wh-test").forEach((b) => b.addEventListener("click", async () => {
        const msg = card.querySelector("#v43-wh-msg");
        try {
          const r = await fetchJson(`/api/v41/flows/webhook/${encodeURIComponent(b.dataset.fid)}`, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-Webhook-Secret": b.dataset.sec },
            body: JSON.stringify({ source: "ui-test", event: "dry-run-test", dryRun: true }),
          });
          await renderFlowWebhooksCard();  // draws the message line again too
          const line = document.getElementById("v43-wh-msg");
          if (line) line.textContent = `✓ ${r.flowName}: ${serverText("v43WhSteps", "Steps: {n}", { n: (r.trace || []).length })}`;
        } catch (e) {
          if (msg) msg.textContent = `⚠ ${trMsg(e.message)}`;
        }
      }));
    } catch (err) {
      if (seq !== _whRenderSeq) return;
      card = ensureCard();
      if (!card) return;
      card.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:6px">
          <h3>🪝 ${esc(t("v43WhTitle", "Inbound Flow Webhooks & Event Trigger Bus"))}</h3>
          <button type="button" class="btn xs" id="v43-wh-ref">↻</button>
        </div>
        <div class="hint" style="font-size:11.5px;color:var(--danger-text,#f87171)">⚠ ${esc(trMsg(err?.message || ""))}</div>
      `;
      card.querySelector("#v43-wh-ref")?.addEventListener("click", renderFlowWebhooksCard);
    }
  }

  window.LanMapFlowWebhooks = { mount: renderFlowWebhooksCard };

  function boot() {
    setTimeout(renderFlowWebhooksCard, 500);
    window.addEventListener("lanmap:langchange", renderFlowWebhooksCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
