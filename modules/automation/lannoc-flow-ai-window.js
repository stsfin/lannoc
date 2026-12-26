/* Z9 Control Center — The window that makes a flow from a description, with the local AI. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, errorText } = window.LanMapCore;

  // onFlow(flow, line): what to do with the flow, and the line for its log.
  function open(onFlow) {
    document.getElementById("v41-ai-build-modal")?.remove();
    const modal = document.createElement("div");
    modal.id = "v41-ai-build-modal";
    modal.className = "modal-backdrop open";
    modal.innerHTML = `
      <div class="modal-card" style="max-width:560px;width:95vw">
        <div class="modal-head">
          <h3>🧠 ${esc(t("v51AiBuildFlow", "AI Build"))}</h3>
          <button type="button" class="btn xs" id="v41-aib-x">✕</button>
        </div>
        <div style="padding:14px;display:flex;flex-direction:column;gap:10px">
          <div class="hint" style="font-size:12px;line-height:1.45">${esc(t("v51AiBuildPrompt", "Describe the automation flow in plain language (e.g. 'Daily pull IT Glue expiring items, AI triage, and open Zendesk ticket'):"))}</div>
          <textarea id="v41-aib-txt" rows="4" style="width:100%;padding:9px 11px;font-size:12.5px;line-height:1.45;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:8px;resize:vertical" placeholder="${esc(t("v51AiBuildPrompt", "Describe the automation flow in plain language..."))}"></textarea>
          <div id="v41-aib-status" class="hint" style="min-height:18px;font-size:12px"></div>
          <div style="display:flex;justify-content:flex-end;gap:8px">
            <button type="button" class="btn xs" id="v41-aib-cancel">${esc(t("cancelBtn", "Cancel"))}</button>
            <button type="button" class="btn xs primary" id="v41-aib-go" style="border-color:#a855f7">🧠 ${esc(t("v51AiBuildFlow", "AI Build"))}</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(modal);
    window.LanMapIcons?.applyIcons?.();
    const close = () => modal.remove();
    const txtEl = modal.querySelector("#v41-aib-txt");
    const stEl = modal.querySelector("#v41-aib-status");
    const goBtn = modal.querySelector("#v41-aib-go");
    const runBuild = async () => {
      const prompt = (txtEl?.value || "").trim();
      if (!prompt) { txtEl?.focus(); return; }
      if (goBtn) goBtn.disabled = true;
      if (txtEl) txtEl.disabled = true;
      const t0 = Date.now();
      const thinkTxt = t("v45AiThinking", "Thinking locally...").replace(/^⏳\s*/, "");
      if (stEl) {
        stEl.innerHTML = `<span style="display:inline-flex;align-items:center;gap:6px"><svg class="ln-spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent,#38bdf8)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-6.219-8.56"/></svg>${esc(thinkTxt)} <b id="v41-aib-sec">(0s)</b></span>`;
      }
      const progTimer = setInterval(() => {
        const secEl = modal.querySelector("#v41-aib-sec");
        if (secEl) secEl.textContent = `(${Math.floor((Date.now() - t0) / 1000)}s)`;
      }, 1000);
      try {
        const curLang = window.LanMapI18n?.getLang?.() || "en";
        const res = await fetchJson("/api/v51/ai/build-flow", { method: "POST", headers: authHeaders(), body: JSON.stringify({ prompt, lang: curLang }) });
        clearInterval(progTimer);
        if (res.flow && Array.isArray(res.flow.nodes)) {
          const noAi = String(res.source || "").startsWith("fallback")
            ? `${t("aiBuiltPlain", "Built without AI, from the words in your description.")} ${res.aiError ? errorText(res.aiError) : t("aiErrOff", "The local AI is not set up or did not answer. Check it in Settings.")}` : "";
          onFlow(res.flow, { ts: new Date().toTimeString().slice(0, 8), label: res.flow.name, branch: "ok", detail: `${noAi || res.source || "AI"} (${res.flow.nodes.length}). ${t("flDraftOff", "This flow is still turned off. Check every block and fill in what is empty, then turn it on.")}` });
          if (stEl) stEl.innerHTML = `<span style="color:var(--green,#22c55e);font-weight:600">✓ ${esc(res.flow.name)} (${res.flow.nodes.length}${noAi ? "" : ` · ${esc(res.source || "AI")}`})</span>${noAi ? `<div class="hint" style="margin-top:4px">${esc(noAi)}</div>` : ""}`;
          setTimeout(close, noAi ? 8000 : 900);
        } else {
          throw new Error(res.error || t("errFlowJson", "This is not a flow that Z9 can read."));
        }
      } catch (err) {
        clearInterval(progTimer);
        if (goBtn) goBtn.disabled = false;
        if (txtEl) txtEl.disabled = false;
        if (stEl) stEl.innerHTML = `<span style="color:var(--danger-text,#f87171)">✕ ${esc(trMsg(err.message || String(err)))}</span>`;
      }
    };
    modal.querySelector("#v41-aib-x")?.addEventListener("click", close);
    modal.querySelector("#v41-aib-cancel")?.addEventListener("click", close);
    modal.querySelector("#v41-aib-go")?.addEventListener("click", runBuild);
    modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
    txtEl?.addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") runBuild(); });
    setTimeout(() => txtEl?.focus(), 40);
  }
  window.LanMapFlowAi = { open };
})();
