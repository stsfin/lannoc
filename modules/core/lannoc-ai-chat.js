/* Z9 Control Center — The window of the AI assistant (Copilot). */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk } = window.LanMapCore;

  function openModal(id, titleHtml, bodyHtml, maxW = "760px") {
    let m = document.getElementById(id);
    if (!m) {
      m = document.createElement("div");
      m.id = id;
      m.className = "modal-backdrop";
      document.body.appendChild(m);
    }
    m.innerHTML = `<div class="modal-card" style="max-width:${maxW};width:95vw;max-height:88vh;display:flex;flex-direction:column">
      <div class="modal-head"><h3>${titleHtml}</h3><button type="button" class="btn xs" data-close="1">✕</button></div>
      <div style="padding:14px;overflow:auto;flex:1">${bodyHtml}</div></div>`;
    m.classList.add("open");
    m.querySelector("[data-close]")?.addEventListener("click", () => m.classList.remove("open"));
    m.addEventListener("click", (e) => { if (e.target === m) m.classList.remove("open"); });
    return m;
  }

  let _aiChatHistory = [];
  let _aiAsking = false;

  async function openAiCopilotModal() {
    const m = openModal("v45-ai-modal", `🤖 ${esc(t("v45AiModalTitle", "Local AI / Ollama Z9 Copilot"))}`, `
      <div class="hint" style="margin-bottom:8px">${esc(t("v45AiModalHint", "100% local AI assistant powered by your Ollama or OpenAI-compatible endpoint with live topology, events, and monitor context."))}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <button type="button" class="btn xs v45-ai-chip" data-q="${esc(t("aiAskDown", "Which devices are offline, and which checks are failing?"))}">🔴 ${esc(t("v45AiChipOffline", "Offline & Alerts"))}</button>
        <button type="button" class="btn xs v45-ai-chip" data-q="${esc(t("aiAskPorts", "Which ports are open, and which of them are a security risk?"))}">🛡️ ${esc(t("v45AiChipPorts", "Open Ports Audit"))}</button>
        <button type="button" class="btn xs v45-ai-chip" data-q="${esc(t("aiAskEvents", "What has happened in the network most recently, and what should I do next?"))}">📜 ${esc(t("v45AiChipEvents", "Recent Events"))}</button>
      </div>
      <div id="v45-ai-chat-log" style="background:var(--surface,#0b1120);border:1px solid var(--border);border-radius:10px;padding:10px;min-height:220px;max-height:380px;overflow:auto;display:flex;flex-direction:column;gap:8px;margin-bottom:10px"></div>
      <div style="display:flex;gap:8px">
        <input id="v45-ai-input" type="text" placeholder="${esc(t("v45AiInputPh", "Ask about your LAN topology, offline hosts, open ports, or events..."))}" style="flex:1" />
        <button type="button" class="btn primary" id="v45-ai-send">➤ ${esc(t("v45AiSendBtn", "Ask"))}</button>
      </div>
      <div id="v45-ai-meta" class="hint" style="margin-top:6px"></div>
    `, "820px");

    const logEl = m.querySelector("#v45-ai-chat-log");
    const inpEl = m.querySelector("#v45-ai-input");
    const metaEl = m.querySelector("#v45-ai-meta");

    const renderLog = () => {
      if (!_aiChatHistory.length) {
        logEl.innerHTML = `<div class="hint" style="padding:16px;text-align:center">${esc(t("v45AiEmpty", "Ask a question or click a quick prompt above to query your live NOC state."))}</div>`;
        return;
      }
      logEl.innerHTML = _aiChatHistory.map((msg) => {
        const isUser = msg.role === "user";
        const botBadge = `<span style="display:inline-flex;align-items:center;gap:4px"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--accent,#38bdf8)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="7.5" y1="9" x2="16.5" y2="9"/><line x1="6.8" y1="10.8" x2="11" y2="17.2"/><line x1="17.2" y1="10.8" x2="13" y2="17.2"/><circle cx="6" cy="9" r="2.3"/><circle cx="18" cy="9" r="2.3"/><circle cx="12" cy="18.5" r="2.3"/></svg>Z9 Copilot</span>`;
        return `<div style="align-self:${isUser ? "flex-end" : "flex-start"};max-width:88%;padding:8px 11px;border-radius:10px;font-size:12.5px;line-height:1.45;background:${isUser ? "rgba(56,189,248,.18)" : "var(--panel)"};border:1px solid ${isUser ? "rgba(56,189,248,.4)" : "var(--border)"}"><div style="font-size:10px;font-weight:700;color:var(--muted);margin-bottom:3px">${isUser ? esc(t("v45AiYou", "You")) : botBadge}</div><div style="white-space:pre-wrap">${esc(msg.content)}</div></div>`;
      }).join("");
      logEl.scrollTop = logEl.scrollHeight;
    };
    renderLog();

    const sendPrompt = async (q) => {
      const prompt = String(q || inpEl?.value || "").trim();
      if (!prompt || _aiAsking) return;  // one at a time: the next question goes along with this answer
      _aiAsking = true;
      const busy = (on) => document.querySelectorAll("#v45-ai-send, .v45-ai-chip").forEach((b) => { b.disabled = on; });
      busy(true);
      if (inpEl) inpEl.value = "";
      const before = _aiChatHistory.filter((m) => !m.failed).slice(-8);
      const asked = { role: "user", content: prompt };
      _aiChatHistory.push(asked);
      renderLog();
      if (metaEl) {
        const thinkTxt = t("v45AiThinking", "Thinking locally...").replace(/^⏳\s*/, "");
        metaEl.innerHTML = `<span style="display:inline-flex;align-items:center;gap:6px"><svg class="ln-spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent,#38bdf8)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-6.219-8.56"/></svg>${esc(thinkTxt)}</span>`;
      }
      try {
        const res = await fetchOk("/api/v45/ai/chat", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ prompt, messages: before, lang: window.LanMapI18n?.getLang?.() || "en" }),
        });
        _aiChatHistory.push({ role: "assistant", content: res.reply || "" });
        renderLog();
        if (metaEl) metaEl.textContent = `✓ ${res.provider || "ollama"} · ${res.model || ""} · ${res.latencyMs || 0} ms`;
      } catch (e) {
        asked.failed = true;  // the model never answered it: neither goes along with the next question
        _aiChatHistory.push({ role: "assistant", content: "❌ " + e.message, failed: true });
        renderLog();
        if (metaEl) metaEl.textContent = "❌ " + e.message;
      } finally {
        _aiAsking = false;
        busy(false);
      }
    };

    m.querySelector("#v45-ai-send")?.addEventListener("click", () => sendPrompt());
    inpEl?.addEventListener("keydown", (e) => { if (e.key === "Enter") sendPrompt(); });
    m.querySelectorAll(".v45-ai-chip").forEach((b) => b.addEventListener("click", () => sendPrompt(b.dataset.q)));
    setTimeout(() => inpEl?.focus(), 40);
  }

  window.LanMapCopilot = { open: openAiCopilotModal };
})();
