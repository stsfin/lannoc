/* LAN NOC v5.1 — Phase 10 Deeper Local AI / Self-Hosted Ollama Integration UI:
 * 1. Opt-In AI Automation & Reporting Preferences (Settings → ai)
 * 2. AI Incident Write-Up & Full Client-Ready Report Author (Audit — MD / Branded PDF / Ticket Push)
 * 3. AI Config-Drift Diff & CVE Remediation Explainer (Audit)
 * 4. AI Executive NOC Narrative (Stats)
 * 5. AI-Assisted CSV/JSON Import & Fuzzy CMDB Device Matcher Modal (Tools)
 * 6. Natural-Language Topology Map Query & Highlighting Modal (Tools)
 */
(() => {
  "use strict";

  const t = (key, fb) => (window.LanMapI18n?.t?.(`ui.${key}`, fb) || fb);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const curLang = () => (window.LanMapI18n?.getLang?.() || "en");

  function adminHeaders() {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = (sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1")) || sessionStorage.getItem("lanmap_admin_token");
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

  function ensureCard(gridId, cardId) {
    const grid = document.getElementById(gridId);
    if (!grid) return null;
    let card = document.getElementById(cardId);
    if (!card) {
      card = document.createElement("div");
      card.id = cardId;
      card.className = "stats-chart-card";
      grid.appendChild(card);
    }
    return card;
  }

  // ── 1. Opt-In AI Preferences (Settings → ai) ─────────────────────────────

  function mountAiOptsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v51-ai-opts-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v51-ai-opts-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "ai";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🧠 ${esc(t("v51AiOptsTitle", "Deeper Local AI Features (Opt-In)"))}</h3>
        <span class="badge" id="v51-ai-badge">Local Ollama</span>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("v51AiOptsDesc", "100% optional, local-only AI capabilities using your configured Ollama / OpenAI-compatible server for Flows, Executive Reports, Incident Write-Ups, and Fuzzy Import Matching."))}</p>
      <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px;font-size:12px">
        <label class="chk"><input type="checkbox" id="v51-opt-inc" /><span>${esc(t("v51OptInc", "Auto-offer AI Incident Write-Ups & Client-Ready Reports"))}</span></label>
        <label class="chk"><input type="checkbox" id="v51-opt-exec" checked /><span>${esc(t("v51OptExec", "Include AI Narrative in Executive NOC Reports"))}</span></label>
        <label class="chk"><input type="checkbox" id="v51-opt-flow" checked /><span>${esc(t("v51OptFlow", "Enable AI Triage / Decision Node in Visual Flows"))}</span></label>
      </div>
      <div style="display:flex;gap:8px;align-items:center">
        <button type="button" class="btn xs primary" id="v51-opt-save">💾 ${esc(t("v24SaveBtn", "Save"))}</button>
        <span class="hint" id="v51-opt-st" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fetchJson("/api/v51/ai/options").then((c) => {
      card.querySelector("#v51-opt-inc").checked = !!c.autoDraftIncidents;
      card.querySelector("#v51-opt-exec").checked = c.includeInExecReports !== false;
      card.querySelector("#v51-opt-flow").checked = c.enableFlowTriage !== false;
      const b = card.querySelector("#v51-ai-badge");
      if (b) b.textContent = c.aiConfigured ? `✓ ${c.model}` : t("v51AiFallback", "Heuristic Fallback");
    }).catch(() => {});

    card.querySelector("#v51-opt-save")?.addEventListener("click", async () => {
      await fetchJson("/api/v51/ai/options", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({
          autoDraftIncidents: card.querySelector("#v51-opt-inc").checked,
          includeInExecReports: card.querySelector("#v51-opt-exec").checked,
          enableFlowTriage: card.querySelector("#v51-opt-flow").checked,
          defaultLang: curLang(),
        }),
      });
      card.querySelector("#v51-opt-st").textContent = t("v48SavedOk", "Saved ✓");
    });
  }

  // ── 2. AI Incident Write-Up & Full Client-Ready Report Author (Audit) ────

  function mountAiIncidentCard() {
    const card = ensureCard("audit-grid", "v51-ai-incident-card");
    if (!card) return;
    let lastReport = null;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🧠 ${esc(t("v51IncTitle", "AI Incident Write-Up & Report Author"))}</h3>
        <button type="button" class="btn xs primary" id="v51-inc-draft">✨ ${esc(t("v51IncDraftBtn", "Draft Incident Report"))}</button>
      </div>
      <div style="display:grid;grid-template-columns:1.3fr 1fr 72px;gap:6px;margin-bottom:6px">
        <input id="v51-inc-t" type="text" placeholder="${esc(t("v51IncTitlePh", "Incident title (e.g. Core Switch Outage)"))}" style="font-size:11.5px" />
        <input id="v51-inc-dev" type="text" placeholder="${esc(t("v49PmNodePh", "Device / IP"))}" style="font-size:11.5px" />
        <input id="v51-inc-dur" type="number" min="1" value="15" style="font-size:11.5px" title="Duration (min)" />
      </div>
      <textarea id="v51-inc-notes" rows="2" placeholder="${esc(t("v51IncNotesPh", "Optional operator notes, symptoms, or root-cause clues…"))}" style="width:100%;box-sizing:border-box;font-size:11.5px;margin-bottom:6px"></textarea>
      <div id="v51-inc-actions" style="display:none;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <button type="button" class="btn xs" id="v51-inc-md">⬇ MD</button>
        <button type="button" class="btn xs" id="v51-inc-pdf">🖨️ PDF</button>
        <button type="button" class="btn xs primary" id="v51-inc-tk">🎫 ${esc(t("v51IncPushTk", "Push to Ticket"))}</button>
        <span class="hint" id="v51-inc-src" style="font-size:10.5px;margin-left:auto"></span>
      </div>
      <pre id="v51-inc-out" style="display:none;max-height:200px;overflow:auto;white-space:pre-wrap;font-size:11px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2));margin:0"></pre>
    `;
    card.querySelector("#v51-inc-draft")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-inc-out");
      const acts = card.querySelector("#v51-inc-actions");
      out.style.display = "block";
      out.textContent = "Drafting incident report…";
      try {
        lastReport = await fetchJson("/api/v51/ai/incident-report", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({
            title: card.querySelector("#v51-inc-t").value || "Network Incident Report",
            device: card.querySelector("#v51-inc-dev").value || "Core Gateway",
            durationMin: Number(card.querySelector("#v51-inc-dur").value || 15),
            notes: card.querySelector("#v51-inc-notes").value || "",
            lang: curLang(),
          }),
        });
        out.textContent = lastReport.markdown || "";
        acts.style.display = "flex";
        card.querySelector("#v51-inc-src").textContent = `${lastReport.source} · SLA -${lastReport.slaImpactPct}%`;
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v51-inc-md")?.addEventListener("click", () => {
      if (!lastReport) return;
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([lastReport.markdown || ""], { type: "text/markdown;charset=utf-8" }));
      a.download = `${lastReport.id || "incident-report"}.md`;
      a.click();
    });
    card.querySelector("#v51-inc-pdf")?.addEventListener("click", () => {
      if (!lastReport) return;
      const w = window.open("", "_blank");
      if (w) { w.document.write(lastReport.html || ""); w.document.close(); setTimeout(() => w.print(), 250); }
    });
    card.querySelector("#v51-inc-tk")?.addEventListener("click", async () => {
      if (!lastReport) return;
      const r = await fetchJson("/api/v48/ticketing/create", {
        method: "POST", headers: adminHeaders(),
        body: JSON.stringify({ subject: lastReport.title, description: lastReport.markdown, nodeIp: lastReport.ip, source: "ai_incident" }),
      });
      card.querySelector("#v51-inc-src").textContent = `🎫 ${r.ticket?.id || "Created"} ✓`;
    });
  }

  // ── 3. AI Config-Drift Diff & CVE Remediation Explainer (Audit) ──────────

  function mountAiExplainerCard() {
    const card = ensureCard("audit-grid", "v51-ai-explainer-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>🛡️ ${esc(t("v51ExpTitle", "AI Config-Drift & CVE Explainer"))}</h3>
        <div style="display:flex;gap:4px">
          <select id="v51-exp-kind" style="font-size:11px;padding:2px 5px"><option value="diff">Config Diff</option><option value="cve">CVE / Advisory</option></select>
          <button type="button" class="btn xs primary" id="v51-exp-go">🧠 ${esc(t("v51ExpBtn", "Explain & Draft Fix"))}</button>
        </div>
      </div>
      <textarea id="v51-exp-in" rows="2" placeholder="${esc(t("v51ExpPh", "Paste a router/switch config diff or CVE advisory…"))}" style="width:100%;box-sizing:border-box;font-size:11.5px;margin-bottom:6px"></textarea>
      <pre id="v51-exp-out" style="display:none;max-height:180px;overflow:auto;white-space:pre-wrap;font-size:11px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2));margin:0"></pre>
    `;
    card.querySelector("#v51-exp-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-exp-out");
      out.style.display = "block";
      out.textContent = "Analyzing…";
      try {
        const r = await fetchJson("/api/v51/ai/explain", {
          method: "POST", headers: adminHeaders(),
          body: JSON.stringify({ kind: card.querySelector("#v51-exp-kind").value, content: card.querySelector("#v51-exp-in").value, lang: curLang() }),
        });
        out.textContent = r.explanation || "";
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 4. AI Executive NOC Narrative (Stats) ────────────────────────────────

  function mountAiExecCard() {
    const card = ensureCard("stats-grid", "v51-ai-exec-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>📊 ${esc(t("v51ExecTitle", "AI Executive NOC Narrative"))}</h3>
        <button type="button" class="btn xs primary" id="v51-exec-go">✨ ${esc(t("v51ExecBtn", "Generate Summary"))}</button>
      </div>
      <div id="v51-exec-out" class="hint" style="font-size:11.5px;white-space:pre-wrap">${esc(t("v51ExecHint", "Generate a concise executive health, risk, and action summary in your active UI language using Local Ollama."))}</div>
    `;
    card.querySelector("#v51-exec-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-exec-out");
      out.textContent = "Generating executive narrative…";
      try {
        const r = await fetchJson("/api/v51/ai/exec-summary", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ lang: curLang() }) });
        out.textContent = r.narrative || "";
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 5. AI Fuzzy Data Import & CMDB Matcher Modal ─────────────────────────

  function openFuzzyImportModal() {
    document.getElementById("v51-fuzzy-modal")?.remove();
    const bd = document.createElement("div");
    bd.id = "v51-fuzzy-modal";
    bd.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.82);display:flex;align-items:center;justify-content:center;padding:16px";
    bd.innerHTML = `
      <div class="modal-card" style="width:min(820px,95vw);max-height:88vh;display:flex;flex-direction:column">
        <div class="modal-head">
          <h3>🔀 ${esc(t("v51FuzzyTitle", "AI-Assisted Import Mapper & Fuzzy CMDB Matcher"))}</h3>
          <button type="button" class="btn xs" id="v51-fz-x">✕</button>
        </div>
        <div style="padding:14px;overflow:auto;display:flex;flex-direction:column;gap:8px">
          <div class="hint" style="font-size:11.5px">${esc(t("v51FuzzyHint", "Paste CSV or JSON rows (e.g. from IT Glue, NetBox, Snipe-IT, or spreadsheets) to auto-map columns and fuzzy-match against live LAN NOC devices."))}</div>
          <textarea id="v51-fz-in" rows="5" placeholder="Host,IPAddr,SerialNo&#10;Core-SW1,192.168.0.2,SN12345" style="width:100%;box-sizing:border-box;font-family:monospace;font-size:11.5px"></textarea>
          <button type="button" class="btn xs primary" id="v51-fz-run" style="align-self:flex-start">🧠 ${esc(t("v51FuzzyRun", "Map & Match Devices"))}</button>
          <div id="v51-fz-out" style="font-size:11.5px"></div>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    bd.querySelector("#v51-fz-x")?.addEventListener("click", () => bd.remove());
    bd.addEventListener("click", (e) => { if (e.target === bd) bd.remove(); });
    bd.querySelector("#v51-fz-run")?.addEventListener("click", async () => {
      const out = bd.querySelector("#v51-fz-out");
      out.textContent = "Matching…";
      try {
        const r = await fetchJson("/api/v51/ai/fuzzy-match", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ rawText: bd.querySelector("#v51-fz-in").value }) });
        const cmap = Object.entries(r.columnMap || {}).map(([k, v]) => `<code>${esc(k)}</code> → <b>${esc(v)}</b>`).join(" · ");
        const rows = (r.matches || []).map((m) => `
          <div style="display:flex;justify-content:space-between;gap:8px;padding:5px 0;border-bottom:1px solid var(--border)">
            <span><b>${esc(m.imported.name || m.imported.ip || "Row")}</b> <span class="hint">${esc(m.imported.ip || "")}</span></span>
            <span>${m.matchedNodeId ? `→ <b>${esc(m.matchedLabel)}</b> <span class="badge" style="color:#22c55e">${m.confidencePct}%</span>` : `<span class="badge">New</span>`} <span class="hint">${esc(m.reason)}</span></span>
          </div>
        `).join("");
        out.innerHTML = `<div style="margin-bottom:6px">Columns: ${cmap || "default"}</div>${rows}`;
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  // ── 6. Natural-Language Map Filter & Search Modal ────────────────────────

  function openNlMapQueryModal() {
    document.getElementById("v51-nlq-modal")?.remove();
    const bd = document.createElement("div");
    bd.id = "v51-nlq-modal";
    bd.style.cssText = "position:fixed;inset:0;z-index:9980;background:rgba(5,10,20,.82);display:flex;align-items:center;justify-content:center;padding:16px";
    bd.innerHTML = `
      <div class="modal-card" style="width:min(640px,94vw)">
        <div class="modal-head">
          <h3>🔍 ${esc(t("v51NlqTitle", "Natural-Language Map Filter"))}</h3>
          <button type="button" class="btn xs" id="v51-nlq-x">✕</button>
        </div>
        <div style="padding:14px;display:flex;flex-direction:column;gap:8px">
          <input id="v51-nlq-in" type="text" placeholder="${esc(t("v51NlqPh", "e.g. Show offline devices, Highlight VLAN 20, Find all switches…"))}" style="width:100%;box-sizing:border-box" />
          <button type="button" class="btn xs primary" id="v51-nlq-go" style="align-self:flex-start">🧠 ${esc(t("v51NlqBtn", "Query & Highlight on Map"))}</button>
          <div id="v51-nlq-out" class="hint" style="font-size:12px"></div>
        </div>
      </div>
    `;
    document.body.appendChild(bd);
    bd.querySelector("#v51-nlq-x")?.addEventListener("click", () => bd.remove());
    bd.addEventListener("click", (e) => { if (e.target === bd) bd.remove(); });
    bd.querySelector("#v51-nlq-go")?.addEventListener("click", async () => {
      const out = bd.querySelector("#v51-nlq-out");
      out.textContent = "Querying topology…";
      try {
        const r = await fetchJson("/api/v51/ai/map-query", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ query: bd.querySelector("#v51-nlq-in").value }) });
        out.innerHTML = `<b>${esc(r.summary)}</b><br/>${(r.matchedIds || []).slice(0, 15).map((id) => `<span class="badge" style="margin:2px">${esc(id)}</span>`).join("")}`;
        if ((r.matchedIds || []).length) {
          document.getElementById("tab-map")?.click();
          const set = new Set(r.matchedIds);
          document.querySelectorAll("[data-node-id]").forEach((el) => {
            el.style.opacity = set.has(el.getAttribute("data-node-id")) ? "1" : "0.22";
          });
        }
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  function boot() {
    mountAiOptsCard();
    mountAiIncidentCard();
    mountAiExplainerCard();
    mountAiExecCard();
    document.getElementById("tab-audit")?.addEventListener("click", () => {
      mountAiIncidentCard();
      mountAiExplainerCard();
    });
    document.getElementById("tab-stats")?.addEventListener("click", mountAiExecCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 290));
  else setTimeout(boot, 290);

  window.LanMapV51 = {
    openFuzzyImportModal,
    openNlMapQueryModal,
    refreshLanguage: () => { mountAiIncidentCard(); mountAiExplainerCard(); mountAiExecCard(); },
  };
})();
