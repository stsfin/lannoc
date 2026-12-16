/* LAN NOC v4.5 — Phase 4 Next-Wave NOC & Homelab UI
 * 1. Local DNS / Reverse-Proxy Route Map (NPM, Traefik, Caddy, Cloudflare, Manual)
 * 2. Smart Power-Off / Graceful Shutdown Sequencer (UPS Low-Battery Playbook)
 * 3. Synthetic Endpoint & API Watchdog (HTTP + JSON + Keyword Assertions)
 * 4. Interactive Physical Patch-Panel & Wall-Jack Cable Book (+ Printable Labels)
 * 5. Local AI / Ollama NOC Copilot (100% Local + Dedicated Settings Box)
 * 6. Firewall Rule & VLAN Matrix Visualizer
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const trMsg = (s) => (window.LanMapI18n?.translateMsg?.(String(s || "")) || String(s || ""));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = localStorage.getItem("lanmap_admin_token_v1")
        || sessionStorage.getItem("lanmap_auth_token_v1")
        || (window.LanMapApp?.getAuthToken?.() || "")
        || sessionStorage.getItem("lanmap_admin_token");
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  }

  async function fetchJson(url, opts) {
    const r = await fetch(url, opts);
    const txt = await r.text();
    let j = null;
    try { j = txt ? JSON.parse(txt) : {}; } catch (_) {}
    if (!r.ok) throw new Error((j && (j.error || j.message)) || `HTTP ${r.status}`);
    return j || {};
  }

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

  // ── 1. Local AI / Ollama NOC Copilot — Settings Box & Chat Modal ──────────
  let _aiChatHistory = [];

  async function openAiCopilotModal() {
    const m = openModal("v45-ai-modal", `🤖 ${esc(t("v45AiModalTitle", "Local AI / Ollama NOC Copilot"))}`, `
      <div class="hint" style="margin-bottom:8px">${esc(t("v45AiModalHint", "100% local AI assistant powered by your Ollama or OpenAI-compatible endpoint with live topology, events, and monitor context."))}</div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <button type="button" class="btn xs v45-ai-chip" data-q="Which devices are currently offline or have failing watchdogs/dangling routes?">🔴 ${esc(t("v45AiChipOffline", "Offline & Alerts"))}</button>
        <button type="button" class="btn xs v45-ai-chip" data-q="Summarize exposed open ports and highlight any potential security risks.">🛡️ ${esc(t("v45AiChipPorts", "Open Ports Audit"))}</button>
        <button type="button" class="btn xs v45-ai-chip" data-q="Explain the most recent network events and suggest next steps.">📜 ${esc(t("v45AiChipEvents", "Recent Events"))}</button>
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
        const botBadge = `<span style="display:inline-flex;align-items:center;gap:4px"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="var(--accent,#38bdf8)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="7.5" y1="9" x2="16.5" y2="9"/><line x1="6.8" y1="10.8" x2="11" y2="17.2"/><line x1="17.2" y1="10.8" x2="13" y2="17.2"/><circle cx="6" cy="9" r="2.3"/><circle cx="18" cy="9" r="2.3"/><circle cx="12" cy="18.5" r="2.3"/></svg>NOC Copilot</span>`;
        return `<div style="align-self:${isUser ? "flex-end" : "flex-start"};max-width:88%;padding:8px 11px;border-radius:10px;font-size:12.5px;line-height:1.45;background:${isUser ? "rgba(56,189,248,.18)" : "var(--panel)"};border:1px solid ${isUser ? "rgba(56,189,248,.4)" : "var(--border)"}"><div style="font-size:10px;font-weight:700;color:var(--muted);margin-bottom:3px">${isUser ? esc(t("v45AiYou", "You")) : botBadge}</div><div style="white-space:pre-wrap">${esc(msg.content)}</div></div>`;
      }).join("");
      logEl.scrollTop = logEl.scrollHeight;
    };
    renderLog();

    const sendPrompt = async (q) => {
      const prompt = String(q || inpEl?.value || "").trim();
      if (!prompt) return;
      if (inpEl) inpEl.value = "";
      _aiChatHistory.push({ role: "user", content: prompt });
      renderLog();
      if (metaEl) {
        const thinkTxt = t("v45AiThinking", "Thinking locally...").replace(/^⏳\s*/, "");
        metaEl.innerHTML = `<span style="display:inline-flex;align-items:center;gap:6px"><svg class="ln-spin" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="var(--accent,#38bdf8)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-6.219-8.56"/></svg>${esc(thinkTxt)}</span>`;
      }
      try {
        const res = await fetchJson("/api/v45/ai/chat", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ prompt, messages: _aiChatHistory.slice(-8), lang: window.LanMapI18n?.getLang?.() || "en" }),
        });
        if (!res.ok) throw new Error(res.error || "AI error");
        _aiChatHistory.push({ role: "assistant", content: res.reply || "" });
        renderLog();
        if (metaEl) metaEl.textContent = `✓ ${res.provider || "ollama"} · ${res.model || ""} · ${res.latencyMs || 0} ms`;
      } catch (e) {
        _aiChatHistory.push({ role: "assistant", content: "❌ " + trMsg(e.message) });
        renderLog();
        if (metaEl) metaEl.textContent = "❌ " + trMsg(e.message);
      }
    };

    m.querySelector("#v45-ai-send")?.addEventListener("click", () => sendPrompt());
    inpEl?.addEventListener("keydown", (e) => { if (e.key === "Enter") sendPrompt(); });
    m.querySelectorAll(".v45-ai-chip").forEach((b) => b.addEventListener("click", () => sendPrompt(b.dataset.q)));
    setTimeout(() => inpEl?.focus(), 40);
  }

  async function mountAiSettingsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v45-ai-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v45-ai-card";
      card.dataset.v26Cat = "ai";
      grid.appendChild(card);
    }
    let cfg = { enabled: false, provider: "ollama", baseUrl: "http://127.0.0.1:11434", model: "llama3.2", includeContext: true, systemPrompt: "" };
    try {
      const r = await fetchJson("/api/v45/ai/config");
      if (r.config) cfg = r.config;
    } catch (_) {}
    let nb = { enabled: true, sidecarUrl: "", minConfidence: 60 };
    try {
      const r = await fetchJson("/api/v52/netbrain/config");
      if (r.config) nb = r.config;
    } catch (_) {}

    const DEFAULT_EN_SYS = "You are LAN NOC Copilot, a concise local network operations assistant. Answer using the provided live LAN topology, events, and monitor context.";
    const locDefaultSys = t("v45AiDefaultSysPrompt", DEFAULT_EN_SYS);
    const displaySys = (!cfg.systemPrompt || cfg.systemPrompt.trim() === DEFAULT_EN_SYS) ? locDefaultSys : cfg.systemPrompt;
    const aiLangOpts = [
      ["auto", `🌐 ${t("v45AiLangAuto", "Auto (Match UI Language)")}`],
      ["en", "🇬🇧 English"], ["fi", "🇫🇮 Suomi"], ["sv", "🇸🇪 Svenska"], ["de", "🇩🇪 Deutsch"],
      ["fr", "🇫🇷 Français"], ["es", "🇪🇸 Español"], ["pt", "🇵🇹 Português"], ["it", "🇮🇹 Italiano"],
      ["nl", "🇳🇱 Nederlands"], ["da", "🇩🇰 Dansk"], ["nb", "🇳🇴 Norsk"], ["is", "🇮🇸 Íslenska"],
      ["pl", "🇵🇱 Polski"], ["cs", "🇨🇿 Čeština"], ["sk", "🇸🇰 Slovenčina"], ["sl", "🇸🇮 Slovenščina"],
      ["hu", "🇭🇺 Magyar"], ["et", "🇪🇪 Eesti"], ["lv", "🇱🇻 Latviešu"], ["lt", "🇱🇹 Lietuvių"],
      ["el", "🇬🇷 Ελληνικά"], ["bg", "🇧🇬 Български"], ["uk", "🇺🇦 Українська"], ["sr", "🇷🇸 Српски"],
      ["sq", "🇦🇱 Shqip"], ["ga", "🇮🇪 Gaeilge"], ["mt", "🇲🇹 Malti"], ["hi", "🇮🇳 हिन्दी"],
      ["th", "🇹🇭 ไทย"], ["ko", "🇰🇷 한국어"], ["ja", "🇯🇵 日本語"],
    ];
    const curAiLang = cfg.responseLanguage || "auto";
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🤖 ${esc(t("v45AiCardTitle", "Local AI / Ollama NOC Copilot"))}</h2>
        <div style="display:flex;gap:6px">
          <button type="button" class="btn xs" id="v45-ai-open-btn">💬 ${esc(t("v45AiOpenBtn", "Open Copilot"))}</button>
          <button type="button" class="btn xs primary" id="v45-ai-save-btn">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
      </div>
      <p class="hint">${esc(t("v45AiCardHint", "Connect LAN NOC to a local Ollama or OpenAI-compatible server to query live topology, offline hosts, open ports, and network events in plain language. 100% private — no cloud calls unless you configure an external endpoint."))}</p>
      <label class="chk" style="margin:4px 0 8px">
        <input type="checkbox" id="v45-ai-enabled" ${cfg.enabled ? "checked" : ""} />
        <span>${esc(t("v45AiEnableLbl", "Enable Local AI / Ollama NOC Copilot"))}</span>
      </label>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <select id="v45-ai-provider" class="btn xs" style="min-width:190px">
          <option value="ollama" ${cfg.provider === "ollama" ? "selected" : ""}>🦙 Ollama (100% Local)</option>
          <option value="openai" ${cfg.provider === "openai" ? "selected" : ""}>🔌 OpenAI-Compatible API</option>
        </select>
        <input id="v45-ai-url" type="text" value="${esc(cfg.baseUrl || "http://127.0.0.1:11434")}" placeholder="http://127.0.0.1:11434" style="flex:1;min-width:210px" />
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-ai-model" type="text" value="${esc(cfg.model || "llama3.2")}" placeholder="llama3.2 / qwen2.5:7b / mistral" style="flex:1;min-width:160px" />
        <button type="button" class="btn xs" id="v45-ai-list-models">🔍 ${esc(t("v45AiListModelsBtn", "List Models"))}</button>
        <input id="v45-ai-key" type="password" value="" placeholder="${esc(cfg.hasApiKey ? (cfg.apiKeyMasked + " (saved)") : t("v45AiKeyPh", "API Key (optional, or ${ENV:VAR})"))}" style="flex:1;min-width:170px" />
      </div>
      <div id="v45-ai-models-slot" style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:6px"></div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap;align-items:center">
        <label for="v45-ai-lang" class="hint" style="margin:0;white-space:nowrap">🌐 ${esc(t("v45AiLangLbl", "AI Response Language"))}</label>
        <select id="v45-ai-lang" style="flex:1;min-width:200px">
          ${aiLangOpts.map(([code, lbl]) => `<option value="${esc(code)}" ${curAiLang === code ? "selected" : ""}>${esc(lbl)}</option>`).join("")}
        </select>
      </div>
      <label class="chk" style="margin:2px 0 8px">
        <input type="checkbox" id="v45-ai-ctx" ${cfg.includeContext !== false ? "checked" : ""} />
        <span>${esc(t("v45AiIncludeCtx", "Attach live topology, open ports & recent events context"))}</span>
      </label>
      <label class="chk" style="margin:2px 0 2px">
        <input type="checkbox" id="v68-ai-sumterm" ${cfg.summarizeTerminalSessions ? "checked" : ""} />
        <span>${esc(t("v68AiSumAutoLbl", "Write an AI summary when a Web Terminal session ends"))}</span>
      </label>
      <p class="hint" style="margin:0 0 8px;font-size:11px">${esc(t("v68AiSumAutoHint", "The summary appears in the RMM session log and the Terminal usage report. The session transcript (typed passwords are masked, but output is not) is sent to the AI server above, so use a local server if sessions may show sensitive data."))}</p>
      <textarea id="v45-ai-sys" rows="2" style="width:100%;font-size:11.5px" placeholder="${esc(t("v45AiSysPromptPh", "System prompt..."))}">${esc(displaySys)}</textarea>
      <div id="v45-ai-msg" class="hint" style="margin-top:6px"></div>
      <div id="v68-nb-settings" style="margin-top:12px;padding-top:10px;border-top:1px solid var(--border);display:flex;flex-direction:column;gap:6px">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <h3 class="settings-subhead" style="margin:0;font-size:13px">🧠 ${esc(t("v68NbSecTitle", "Edge NPU sidecar (NetBrain on the Audit tab)"))}</h3>
          <button type="button" class="btn xs primary" id="v68-nb-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        </div>
        <p class="hint" style="margin:0">${esc(t("v68NbSecHint", "Suggests a type for unknown and randomised-MAC devices and flags latency and availability anomalies on the Audit tab. Uses an Edge NPU sidecar if you run one, else the Local AI server above (when enabled), else built-in rules."))}</p>
        <label class="chk" style="margin:0">
          <input type="checkbox" id="v68-nb-enabled" ${nb.enabled ? "checked" : ""} />
          <span>${esc(t("v68NbEnableLbl", "Enable NetBrain on the Audit tab"))}</span>
        </label>
        <div class="v24-row" style="flex-wrap:wrap;align-items:center">
          <input id="v68-nb-url" type="text" value="${esc(nb.sidecarUrl || "")}" placeholder="${esc(t("v54NbUrlPh", "Optional Edge NPU Sidecar URL (e.g. http://192.168.0.50:8090)"))}" style="flex:1;min-width:220px" />
          <label class="hint" for="v68-nb-conf" style="margin:0;white-space:nowrap">${esc(t("v68NbMinConf", "Minimum confidence %"))}</label>
          <input id="v68-nb-conf" type="number" min="30" max="99" value="${esc(String(nb.minConfidence || 60))}" style="width:70px" />
        </div>
        <div id="v68-nb-msg" class="hint" style="margin:0"></div>
      </div>
    `;
    card.querySelector("#v68-nb-save")?.addEventListener("click", async () => {
      const m = card.querySelector("#v68-nb-msg");
      try {
        await fetchJson("/api/v52/netbrain/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: !!card.querySelector("#v68-nb-enabled")?.checked,
            sidecarUrl: (card.querySelector("#v68-nb-url")?.value || "").trim(),
            minConfidence: Number(card.querySelector("#v68-nb-conf")?.value || 60),
          }),
        });
        if (m) m.textContent = "✓ " + t("v68NbSaved", "NetBrain settings saved.");
      } catch (e) {
        if (m) m.textContent = "❌ " + e.message;
      }
    });

    const msgEl = card.querySelector("#v45-ai-msg");
    card.querySelector("#v45-ai-open-btn")?.addEventListener("click", openAiCopilotModal);

    card.querySelector("#v45-ai-list-models")?.addEventListener("click", async () => {
      if (msgEl) msgEl.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v45/ai/models", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            provider: card.querySelector("#v45-ai-provider")?.value,
            baseUrl: card.querySelector("#v45-ai-url")?.value?.trim(),
            apiKey: card.querySelector("#v45-ai-key")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error || "Failed");
        const slot = card.querySelector("#v45-ai-models-slot");
        const list = res.models || [];
        if (slot) {
          slot.innerHTML = list.slice(0, 12).map((m) => `<button type="button" class="btn xs v45-pick-model" data-m="${esc(m)}">${esc(m)}</button>`).join("");
          slot.querySelectorAll(".v45-pick-model").forEach((b) => {
            b.addEventListener("click", () => { const inp = card.querySelector("#v45-ai-model"); if (inp) inp.value = b.dataset.m; });
          });
        }
        if (msgEl) msgEl.textContent = `✅ ${list.length} ${t("v45AiModelsFound", "model(s) found")}`;
      } catch (e) {
        if (msgEl) msgEl.textContent = "❌ " + trMsg(e.message);
      }
    });

    card.querySelector("#v45-ai-save-btn")?.addEventListener("click", async () => {
      if (msgEl) msgEl.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v45/ai/config", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({
            enabled: Boolean(card.querySelector("#v45-ai-enabled")?.checked),
            provider: card.querySelector("#v45-ai-provider")?.value || "ollama",
            baseUrl: card.querySelector("#v45-ai-url")?.value?.trim() || "http://127.0.0.1:11434",
            model: card.querySelector("#v45-ai-model")?.value?.trim() || "llama3.2",
            apiKey: card.querySelector("#v45-ai-key")?.value?.trim() || "",
            includeContext: Boolean(card.querySelector("#v45-ai-ctx")?.checked),
            summarizeTerminalSessions: Boolean(card.querySelector("#v68-ai-sumterm")?.checked),
            responseLanguage: card.querySelector("#v45-ai-lang")?.value || "auto",
            systemPrompt: card.querySelector("#v45-ai-sys")?.value?.trim() || "",
          }),
        });
        if (!res.ok) throw new Error(res.error || "Save failed");
        if (msgEl) msgEl.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (e) {
        if (msgEl) msgEl.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  // ── 2. Reverse-Proxy Route Map (Stats Card) ───────────────────────────────
  async function mountProxyRoutesCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v45-proxy-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "v45-proxy-card";
      grid.appendChild(card);
    }
    let data = { routes: [], total: 0, dangling: 0 };
    try { data = await fetchJson("/api/v45/proxy-routes"); } catch (_) {}
    const rows = (data.routes || []).map((r) => {
      const badge = r.dangling
        ? `<span class="badge" style="background:rgba(239,68,68,.18);color:#f87171">⚠ ${esc(t("v45Dangling", "Dangling"))}</span>`
        : (r.portOk === true ? `<span class="badge ok">✓ ${r.latencyMs ?? 0}ms</span>` : `<span class="badge">•</span>`);
      const tlsTxt = r.tls ? (typeof r.tlsDaysLeft === "number" ? `🔒 ${r.tlsDaysLeft}d` : "🔒 TLS") : "HTTP";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid ${r.dangling ? "rgba(239,68,68,.45)" : "var(--border)"};border-radius:8px;font-size:12px">
        <div style="min-width:0;flex:1">
          <b>${esc(r.hostname)}</b> <span class="hint">→ ${esc(r.targetIp)}:${esc(r.targetPort)}</span>
          ${r.nodeLabel ? `<span class="badge" style="margin-left:4px">${esc(r.nodeLabel)}</span>` : ""}
          <span class="hint" style="margin-left:4px">[${esc(r.provider || "manual")} · ${tlsTxt}]</span>
        </div>
        <div style="display:flex;gap:5px;align-items:center">${badge}
          <button type="button" class="btn xs danger v45-pr-del" data-id="${esc(r.id)}">✕</button>
        </div>
      </div>`;
    }).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🌐 ${esc(t("v45ProxyTitle", "Reverse-Proxy Route Map"))}</h3>
        <div style="display:flex;gap:5px">
          <button type="button" class="btn xs" id="v45-pr-probe">🔄 ${esc(t("v45ProbeAllBtn", "Probe All"))}</button>
        </div>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-pr-host" type="text" placeholder="ha.lan / app.domain.com" style="flex:1.2;min-width:140px" />
        <input id="v45-pr-ip" type="text" placeholder="192.168.0.50" style="width:115px" />
        <input id="v45-pr-port" type="number" value="8123" style="width:68px" />
        <select id="v45-pr-prov" class="btn xs">
          <option value="npm">NPM</option><option value="traefik">Traefik</option><option value="caddy">Caddy</option><option value="cloudflare">Cloudflare</option><option value="manual">Manual</option>
        </select>
        <button type="button" class="btn xs primary" id="v45-pr-add">＋</button>
      </div>
      <details style="margin-bottom:6px"><summary class="hint" style="cursor:pointer;display:inline-flex;align-items:center;gap:5px">${window.LanMapIcons?.svg?.("download", 12) || ""} ${esc(t("v45ProxyImportSum", "Auto-Import from NPM / Traefik / Caddy API"))}</summary>
        <div class="v24-row" style="margin-top:5px;flex-wrap:wrap">
          <select id="v45-pri-prov" class="btn xs"><option value="npm">NPM</option><option value="traefik">Traefik</option><option value="caddy">Caddy</option></select>
          <input id="v45-pri-url" type="text" placeholder="http://192.168.0.10:81" style="flex:1;min-width:140px" />
          <input id="v45-pri-tok" type="password" placeholder="Bearer token (optional)" style="flex:1;min-width:120px" />
          <button type="button" class="btn xs primary" id="v45-pri-go">⬇ ${esc(t("v45ImportBtn", "Import"))}</button>
        </div>
      </details>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:240px;overflow:auto">${rows || `<div class="hint">${esc(t("v45ProxyEmpty", "No reverse-proxy routes mapped yet."))}</div>`}</div>
      <div id="v45-pr-msg" class="hint" style="margin-top:5px"></div>
    `;

    const msg = card.querySelector("#v45-pr-msg");
    card.querySelector("#v45-pr-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v45/proxy-routes", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            hostname: card.querySelector("#v45-pr-host")?.value?.trim(),
            targetIp: card.querySelector("#v45-pr-ip")?.value?.trim(),
            targetPort: Number(card.querySelector("#v45-pr-port")?.value || 80),
            provider: card.querySelector("#v45-pr-prov")?.value || "manual",
            tls: true,
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountProxyRoutesCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v45-pr-probe")?.addEventListener("click", async () => {
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try { await fetchJson("/api/v45/proxy-routes/probe", { method: "POST", headers: adminHeaders(), body: "{}" }); mountProxyRoutesCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v45-pri-go")?.addEventListener("click", async () => {
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchJson("/api/v45/proxy-routes/import", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            provider: card.querySelector("#v45-pri-prov")?.value,
            baseUrl: card.querySelector("#v45-pri-url")?.value?.trim(),
            token: card.querySelector("#v45-pri-tok")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountProxyRoutesCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelectorAll(".v45-pr-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/proxy-routes/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountProxyRoutesCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    }));
  }

  // ── 3. Synthetic Endpoint & API Watchdog (Stats Card) ─────────────────────
  async function mountWatchdogCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v45-watchdog-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "v45-watchdog-card";
      grid.appendChild(card);
    }
    let data = { watchdogs: [] };
    try { data = await fetchJson("/api/v45/watchdogs"); } catch (_) {}
    const rows = (data.watchdogs || []).map((w) => {
      const spark = (w.history || []).slice(-12).map((h) =>
        `<span title="${h.ms}ms (${h.status})" style="display:inline-block;width:5px;height:${Math.max(4, Math.min(18, Math.round((h.ms || 10) / 25)))}px;border-radius:2px;background:${h.ok ? "#22c55e" : "#ef4444"}"></span>`
      ).join("");
      const st = w.lastOk === true
        ? `<span class="badge ok">✓ ${w.lastStatus} · ${w.lastLatencyMs}ms</span>`
        : (w.lastOk === false ? `<span class="badge" style="background:rgba(239,68,68,.18);color:#f87171">✕ ${esc(w.lastError || w.lastStatus)}</span>` : `<span class="badge">•</span>`);
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="min-width:0;flex:1">
          <b>${esc(w.name)}</b> <span class="hint">${esc(w.url)}</span>
          ${w.keyword ? `<span class="badge" style="margin-left:4px">kw:${esc(w.keyword)}</span>` : ""}
          ${w.jsonPath ? `<span class="badge" style="margin-left:4px">json:${esc(w.jsonPath)}</span>` : ""}
        </div>
        <div style="display:flex;gap:4px;align-items:flex-end">${spark}</div>
        <div style="display:flex;gap:5px;align-items:center">${st}
          <button type="button" class="btn xs danger v45-wd-del" data-id="${esc(w.id)}">✕</button>
        </div>
      </div>`;
    }).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🩺 ${esc(t("v45WatchdogTitle", "Synthetic Endpoint & API Watchdog"))}</h3>
        <button type="button" class="btn xs" id="v45-wd-run">▶ ${esc(t("v45RunChecksBtn", "Run Checks"))}</button>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-wd-name" type="text" placeholder="Home Assistant / Grafana" style="flex:1;min-width:120px" />
        <input id="v45-wd-url" type="text" placeholder="http://192.168.0.50:8123/api/" style="flex:1.4;min-width:160px" />
        <input id="v45-wd-status" type="number" value="200" style="width:62px" title="Expected HTTP Status" />
        <input id="v45-wd-kw" type="text" placeholder="${esc(t("v45WdKwPh", "Keyword (opt)"))}" style="width:110px" />
        <input id="v45-wd-json" type="text" placeholder="json.key=ok" style="width:105px" />
        <button type="button" class="btn xs primary" id="v45-wd-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:240px;overflow:auto">${rows || `<div class="hint">${esc(t("v45WatchdogEmpty", "No synthetic HTTP/JSON watchdogs configured yet."))}</div>`}</div>
      <div id="v45-wd-msg" class="hint" style="margin-top:5px"></div>
    `;

    const msg = card.querySelector("#v45-wd-msg");
    card.querySelector("#v45-wd-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v45/watchdogs", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v45-wd-name")?.value?.trim(),
            url: card.querySelector("#v45-wd-url")?.value?.trim(),
            expectedStatus: Number(card.querySelector("#v45-wd-status")?.value || 200),
            keyword: card.querySelector("#v45-wd-kw")?.value?.trim(),
            jsonPath: card.querySelector("#v45-wd-json")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountWatchdogCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v45-wd-run")?.addEventListener("click", async () => {
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try { await fetchJson("/api/v45/watchdogs/run", { method: "POST", headers: adminHeaders(), body: "{}" }); mountWatchdogCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelectorAll(".v45-wd-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/watchdogs/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountWatchdogCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    }));
  }

  // ── 4. Firewall Rule & VLAN Matrix Visualizer (Audit Card) ────────────────
  async function mountFwMatrixCard() {
    const grid = document.getElementById("audit-grid");
    if (!grid) return;
    let card = document.getElementById("v45-fw-matrix-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "v45-fw-matrix-card";
      grid.appendChild(card);
    }
    let data = { vlans: [], rules: [], warnings: [] };
    try { data = await fetchJson("/api/v45/fw-matrix"); } catch (_) {}
    const vlans = data.vlans || [];
    const rules = data.rules || [];
    const ruleMap = new Map();
    rules.forEach((r) => ruleMap.set(`${r.srcVlan}|||${r.dstVlan}`, r));

    const headerCells = vlans.map((v) => `<th style="padding:5px;border:1px solid var(--border);font-size:11px">${esc(v)}</th>`).join("");
    const matrixRows = vlans.map((src) => {
      const cells = vlans.map((dst) => {
        if (src === dst) return `<td style="padding:5px;border:1px solid var(--border);text-align:center;color:var(--muted);font-size:11px">—</td>`;
        const r = ruleMap.get(`${src}|||${dst}`) || ruleMap.get(`ANY|||${dst}`) || ruleMap.get(`${src}|||ANY`) || ruleMap.get("ANY|||ANY");
        if (!r) return `<td style="padding:5px;border:1px solid var(--border);text-align:center;font-size:10.5px;color:var(--muted)">·</td>`;
        const col = r.action === "allow" ? "rgba(34,197,94,.22);color:#4ade80" : (r.action === "limited" ? "rgba(245,158,11,.22);color:#fbbf24" : "rgba(239,68,68,.20);color:#f87171");
        return `<td title="${esc(r.ports || "")} ${esc(r.note || "")}" style="padding:5px;border:1px solid var(--border);text-align:center;font-size:10.5px;font-weight:700;background:${col}">${esc(r.action.toUpperCase())}${r.ports && r.ports !== "ANY" && r.ports !== "ALL" ? `<div style="font-weight:400;font-size:9.5px">${esc(r.ports)}</div>` : ""}</td>`;
      }).join("");
      return `<tr><th style="padding:5px;border:1px solid var(--border);text-align:left;font-size:11px">${esc(src)}</th>${cells}</tr>`;
    }).join("");

    const warnHtml = (data.warnings || []).length
      ? `<div style="margin-bottom:8px;padding:7px 10px;border:1px solid #ef4444;border-radius:8px;background:rgba(239,68,68,.12);color:#fca5a5;font-size:11.5px">⚠️ ${(data.warnings || []).map(esc).join(" · ")}</div>`
      : "";
    const ruleList = rules.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;padding:4px 7px;border:1px solid var(--border);border-radius:6px">
        <span><b>${esc(r.srcVlan)}</b> → <b>${esc(r.dstVlan)}</b> · <span class="badge">${esc(r.action.toUpperCase())}</span> ${esc(r.ports || "")} <span class="hint">${esc(r.note || "")}</span></span>
        <button type="button" class="btn xs danger v45-fw-del" data-id="${esc(r.id)}">✕</button>
      </div>`).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🧱 ${esc(t("v45FwMatrixTitle", "Firewall Rule & VLAN Matrix"))}</h3>
        <button type="button" class="btn xs" id="v45-fw-seed">⚡ ${esc(t("v45FwSeedBtn", "Auto-Seed VLANs"))}</button>
      </div>
      ${warnHtml}
      <div style="overflow:auto;margin-bottom:8px">
        <table style="width:100%;border-collapse:collapse"><thead><tr><th style="padding:5px;border:1px solid var(--border);font-size:10.5px;color:var(--muted)">SRC ↓ / DST →</th>${headerCells}</tr></thead><tbody>${matrixRows}</tbody></table>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-fw-src" type="text" placeholder="Source VLAN / ANY" style="flex:1;min-width:110px" />
        <input id="v45-fw-dst" type="text" placeholder="Dest VLAN / ANY" style="flex:1;min-width:110px" />
        <select id="v45-fw-act" class="btn xs"><option value="allow">ALLOW</option><option value="limited">LIMITED</option><option value="block">BLOCK</option></select>
        <input id="v45-fw-ports" type="text" placeholder="TCP 443 / ANY" style="width:110px" />
        <button type="button" class="btn xs primary" id="v45-fw-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:4px;max-height:150px;overflow:auto">${ruleList || `<div class="hint">${esc(t("v45FwEmpty", "No inter-VLAN rules defined yet. Click Auto-Seed VLANs or add a rule above."))}</div>`}</div>
      <div id="v45-fw-msg" class="hint" style="margin-top:4px"></div>
    `;

    const msg = card.querySelector("#v45-fw-msg");
    card.querySelector("#v45-fw-seed")?.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/fw-matrix/seed", { method: "POST", headers: adminHeaders(), body: "{}" }); mountFwMatrixCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelector("#v45-fw-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v45/fw-matrix", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            srcVlan: card.querySelector("#v45-fw-src")?.value?.trim(),
            dstVlan: card.querySelector("#v45-fw-dst")?.value?.trim(),
            action: card.querySelector("#v45-fw-act")?.value,
            ports: card.querySelector("#v45-fw-ports")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountFwMatrixCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelectorAll(".v45-fw-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/fw-matrix/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountFwMatrixCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    }));
  }

  // ── 5. Physical Patch-Panel & Wall-Jack Cable Book (Tools -> QR & Cable Print Studio)
  async function mountCableBookCard() {
    const grid = document.getElementById("v47-studio-cable-book-host");
    if (!grid) return;
    let card = document.getElementById("v45-cable-book-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.style.margin = "0";
      card.id = "v45-cable-book-card";
      grid.appendChild(card);
    }
    let data = { entries: [] };
    try { data = await fetchJson("/api/v45/cable-book"); } catch (_) {}
    const rows = (data.entries || []).map((e) => `
      <tr>
        <td style="padding:5px;border-bottom:1px solid var(--border)"><b>${esc(e.wallJack)}</b> <span class="hint">${esc(e.room)}</span></td>
        <td style="padding:5px;border-bottom:1px solid var(--border);font-family:ui-monospace,Consolas,monospace;font-size:11px">${esc(e.patchPanel)} / ${esc(e.patchPort)}</td>
        <td style="padding:5px;border-bottom:1px solid var(--border);font-family:ui-monospace,Consolas,monospace;font-size:11px">${esc(e.switchName)} ${esc(e.switchPort)}</td>
        <td style="padding:5px;border-bottom:1px solid var(--border)">${esc(e.deviceLabel || "—")} <span class="badge">${esc(e.cableType)}</span></td>
        <td style="padding:5px;border-bottom:1px solid var(--border);text-align:right"><button type="button" class="btn xs danger v45-cb-del" data-id="${esc(e.id)}">✕</button></td>
      </tr>`).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🔌 ${esc(t("v45CableBookTitle", "Patch-Panel & Wall-Jack Cable Book"))}</h3>
        <a href="/api/v45/cable-book/labels?lang=${encodeURIComponent(window.LanMapI18n?.getLang?.() || "en")}" target="_blank" class="btn xs" style="text-decoration:none">🖨️ ${esc(t("v45PrintLabelsBtn", "Print Labels"))}</a>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-cb-jack" type="text" placeholder="Wall Jack (LR-01)" style="width:110px" />
        <input id="v45-cb-room" type="text" placeholder="${esc(t("v47RoomLbl", "Room"))}" style="width:90px" />
        <input id="v45-cb-pp" type="text" placeholder="PP-01 / P04" style="width:100px" />
        <input id="v45-cb-sw" type="text" placeholder="Switch / Gi1/0/4" style="flex:1;min-width:120px" />
        <input id="v45-cb-dev" type="text" placeholder="${esc(t("v47DeviceLbl", "Device"))}" style="width:110px" />
        <select id="v45-cb-type" class="btn xs"><option>Cat6A</option><option>Cat6</option><option>SFP+ DAC</option><option>OM4 Fiber</option></select>
        <button type="button" class="btn xs primary" id="v45-cb-add">＋</button>
      </div>
      <div style="overflow:auto;max-height:220px">
        <table style="width:100%;border-collapse:collapse;font-size:11.5px">
          <thead><tr style="color:var(--muted);text-align:left"><th style="padding:4px">${esc(t("v47WallJackLbl", "Wall Jack"))}</th><th style="padding:4px">${esc(t("v47PatchPanelLbl", "Patch Panel"))}</th><th style="padding:4px">${esc(t("v47SwitchPortLbl", "Switch Port"))}</th><th style="padding:4px">${esc(t("v47DeviceLbl", "Device"))}</th><th></th></tr></thead>
          <tbody>${rows || `<tr><td colspan="5" class="hint" style="padding:8px">${esc(t("v45CableBookEmpty", "No physical cable traces recorded yet."))}</td></tr>`}</tbody>
        </table>
      </div>
      <div id="v45-cb-msg" class="hint" style="margin-top:4px"></div>
    `;

    const msg = card.querySelector("#v45-cb-msg");
    card.querySelector("#v45-cb-add")?.addEventListener("click", async () => {
      try {
        const ppRaw = (card.querySelector("#v45-cb-pp")?.value || "").trim();
        const [pp, pport] = ppRaw.includes("/") ? ppRaw.split("/").map((s) => s.trim()) : ["PP-01", ppRaw];
        const swRaw = (card.querySelector("#v45-cb-sw")?.value || "").trim();
        const [sw, swp] = swRaw.includes("/") ? swRaw.split("/").map((s) => s.trim()) : [swRaw, ""];
        const res = await fetchJson("/api/v45/cable-book", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            wallJack: card.querySelector("#v45-cb-jack")?.value?.trim(),
            room: card.querySelector("#v45-cb-room")?.value?.trim(),
            patchPanel: pp, patchPort: pport, switchName: sw, switchPort: swp,
            deviceLabel: card.querySelector("#v45-cb-dev")?.value?.trim(),
            cableType: card.querySelector("#v45-cb-type")?.value || "Cat6A",
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountCableBookCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelectorAll(".v45-cb-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/cable-book/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountCableBookCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + trMsg(e.message); }
    }));
  }

  // ── 6. Smart Power-Off / Graceful Shutdown Sequencer (Settings Automation) ─
  async function mountShutdownSeqCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v45-shutdown-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v45-shutdown-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    let data = { sequences: [] };
    try { data = await fetchJson("/api/v45/shutdown-seqs"); } catch (_) {}
    const rows = (data.sequences || []).map((s) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:7px 9px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div><b>🔋 ${esc(s.name)}</b> <span class="badge">&lt; ${esc(s.upsThresholdPct)}% UPS</span>
          <div class="hint" style="font-size:11px">${(s.steps || []).map((x) => esc(`${x.label} (${x.method})`)).join(" → ")}</div>
        </div>
        <div style="display:flex;gap:5px">
          <button type="button" class="btn xs v45-sd-dry" data-id="${esc(s.id)}">🧪 ${esc(t("v45DryRunBtn", "Dry-Run"))}</button>
          <button type="button" class="btn xs danger v45-sd-live" data-id="${esc(s.id)}" data-name="${esc(s.name)}">⏻</button>
          <button type="button" class="btn xs danger v45-sd-del" data-id="${esc(s.id)}">✕</button>
        </div>
      </div>`).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔋 ${esc(t("v45ShutdownTitle", "Graceful Shutdown Sequencer (UPS Playbook)"))}</h2>
      </div>
      <p class="hint">${esc(t("v45ShutdownHint", "Order dependency power-off steps (e.g. Proxmox VMs → TrueNAS → Core Switches) for UPS low-battery events. Test safely with Dry-Run before executing live."))}</p>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-sd-name" type="text" placeholder="UPS Critical Shutdown" style="flex:1;min-width:150px" />
        <input id="v45-sd-pct" type="number" min="5" max="90" value="20" style="width:68px" title="UPS Threshold %" />
        <input id="v45-sd-hosts" type="text" placeholder="192.168.0.10, 192.168.0.20 (ordered hosts)" style="flex:1.5;min-width:190px" />
        <button type="button" class="btn xs primary" id="v45-sd-add">＋ ${esc(t("v24SaveBtn", "Save"))}</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:6px">${rows || `<div class="hint">${esc(t("v45ShutdownEmpty", "No graceful shutdown playbooks saved yet."))}</div>`}</div>
      <pre id="v45-sd-out" class="hint" style="margin-top:6px;white-space:pre-wrap;font-size:11px"></pre>
    `;

    const out = card.querySelector("#v45-sd-out");
    card.querySelector("#v45-sd-add")?.addEventListener("click", async () => {
      try {
        const hosts = (card.querySelector("#v45-sd-hosts")?.value || "").split(",").map((s) => s.trim()).filter(Boolean);
        const steps = hosts.map((h, i) => ({ label: h, method: "ssh", host: h, delaySec: i === 0 ? 0 : 10, command: "sudo shutdown -h now" }));
        const res = await fetchJson("/api/v45/shutdown-seqs", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v45-sd-name")?.value?.trim(),
            upsThresholdPct: Number(card.querySelector("#v45-sd-pct")?.value || 20),
            steps,
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountShutdownSeqCard();
      } catch (e) { if (out) out.textContent = "❌ " + trMsg(e.message); }
    });
    card.querySelectorAll(".v45-sd-dry").forEach((b) => b.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v45/shutdown-seqs/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id, dryRun: true }) });
        if (out) out.textContent = (res.steps || []).map((s) => `#${s.step} [${s.status}] ${s.detail}`).join("\n");
      } catch (e) { if (out) out.textContent = "❌ " + trMsg(e.message); }
    }));
    card.querySelectorAll(".v45-sd-live").forEach((b) => b.addEventListener("click", async () => {
      if (!confirm(`Execute LIVE shutdown sequence "${b.dataset.name}"?`)) return;
      try {
        const res = await fetchJson("/api/v45/shutdown-seqs/run", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id, dryRun: false }) });
        if (out) out.textContent = (res.steps || []).map((s) => `#${s.step} [${s.status}] ${s.label}: ${s.detail}`).join("\n");
      } catch (e) { if (out) out.textContent = "❌ " + trMsg(e.message); }
    }));
    card.querySelectorAll(".v45-sd-del").forEach((b) => b.addEventListener("click", async () => {
      try { await fetchJson("/api/v45/shutdown-seqs/delete", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountShutdownSeqCard(); }
      catch (e) { if (out) out.textContent = "❌ " + trMsg(e.message); }
    }));
  }

  function refreshAll() {
    mountAiSettingsCard();
    mountShutdownSeqCard();
    mountProxyRoutesCard();
    mountWatchdogCard();
    mountFwMatrixCard();
    mountCableBookCard();
  }

  window.LanMapV45 = { openAiCopilotModal, mountCableBookCard, refreshAll, refreshLanguage: refreshAll };

  function boot() {
    setTimeout(refreshAll, 500);
    document.getElementById("tab-settings")?.addEventListener("click", () => { mountAiSettingsCard(); mountShutdownSeqCard(); });
    document.getElementById("tab-stats")?.addEventListener("click", () => { mountProxyRoutesCard(); mountWatchdogCard(); });
    document.getElementById("tab-audit")?.addEventListener("click", () => { mountFwMatrixCard(); });
    document.getElementById("tab-tools")?.addEventListener("click", () => setTimeout(mountCableBookCard, 120));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
