/* Z9 Control Center — Texts written by the AI model: incident reports and explanations on Audit, the summary on Stats, and the settings card that turns them on. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, fetchJson, postJson, serverText, statsCard, redrawCard, errorText, printHtml, saveFile } = window.Z9Core;

  const curLang = () => (window.Z9I18n?.getLang?.() || "en");
  // Who wrote a text: the model's name, or that no model did.
  const whyNoAi = (r) => (r.aiError ? ` ${errorText(r.aiError)}` : "");
  const writtenBy = (source) => (String(source || "").startsWith("fallback") ? "" : serverText("aiWrittenBy", "Written by {model}. Check it before you pass it on.", { model: source }));

  // What the AI does in the ticket desk. The third says that it is a part of the summary.
  const TICKET_TOOLS = () => [
    ["summary", t("tktAiTab", "AI Summary")],
    ["questions", t("tktAiQuestions", "Open questions"), true], ["events", t("tktAiEvents", "Upcoming events"), true], ["mood", t("tktAiMood", "Customer sentiment"), true],
    ["write", t("tktAiWrite", "Writing help (AI)")], ["title", t("tktAiTitle", "Suggest a better title (AI)")],
    ["wiki", t("tktAiWiki", "Knowledge Base: pages that fit (AI)")], ["draft", t("tktAiDraft", "Knowledge Base: draft a page (AI)")],
  ];

  let fillAiOpts = () => {};

  function mountAiOptsCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid || document.getElementById("settings-v51-ai-opts-card")) return;
    const card = document.createElement("div");
    card.id = "settings-v51-ai-opts-card";
    card.className = "settings-card";
    card.dataset.v26Cat = "ai";
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("brain", 16)} ${esc(t("aiReportOptsTitle", "Deeper Local AI Features"))}</h3>
        <span class="badge" id="v51-ai-badge"></span>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("aiReportOptsDesc", "Optional. Flows, executive reports and incident reports can use the AI server you set up above."))}</p>
      <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px;font-size:12px">
        <label class="chk"><input type="checkbox" id="v51-opt-exec" checked /><span>${esc(t("aiReportOptExec", "Include AI Narrative in Executive NOC Reports"))}</span></label>
        <label class="chk"><input type="checkbox" id="v51-opt-flow" checked /><span>${esc(t("aiReportOptFlow", "Enable AI Triage / Decision Node in Visual Flows"))}</span></label>
        <label class="chk"><input type="checkbox" id="v68-ai-sumterm" /><span>${esc(t("aiSetSumAutoLbl", "Write an AI summary when a Web Terminal session ends"))}</span></label>
        <span class="hint" style="margin:0">${esc(t("aiSetSumAutoHint", "The summary appears in the RMM session log and the Terminal usage report. The session transcript (typed passwords are masked, but output is not) is sent to the AI server above, so use a local server if sessions may show sensitive data."))}</span>
        <b style="margin-top:6px">${esc(t("ticketTabTickets", "Ticket Desk"))}</b>
        ${TICKET_TOOLS().map(([id, label, part]) => `<label class="chk"${part ? ' style="margin-inline-start:22px"' : ""}><input type="checkbox" id="ai-tkt-${id}" checked /><span>${esc(label)}</span></label>`).join("")}
        <span class="hint" style="margin:0">${esc(t("tktAiOptHint", "The text of the ticket goes to the AI server set up above. Nothing is saved or sent on its own."))}</span>
      </div>
      <div style="display:flex;gap:8px;align-items:center">
        <button type="button" class="btn xs primary" id="v51-opt-save" disabled>${ico("save", 12)} ${esc(t("commonSave", "Save"))}</button>
        <span class="hint" id="v51-opt-st" style="font-size:11px"></span>
      </div>
    `;
    grid.appendChild(card);

    fillAiOpts = () => fetchJson("/api/v51/ai/options").then((c) => {
      card.querySelector("#v51-opt-exec").checked = c.includeInExecReports !== false;
      card.querySelector("#v51-opt-flow").checked = c.enableFlowTriage !== false;
      card.querySelector("#v68-ai-sumterm").checked = c.summarizeTerminalSessions;
      for (const [id, on] of Object.entries(c.tickets)) card.querySelector(`#ai-tkt-${id}`).checked = on;
      const b = card.querySelector("#v51-ai-badge");
      if (b) b.textContent = c.aiConfigured ? `✓ ${c.model}` : t("notConfiguredLabel", "Not Configured");
      card.querySelector("#v51-opt-save").disabled = false;
      card.querySelector("#v51-opt-st").textContent = "";
    }).catch((e) => { card.querySelector("#v51-opt-st").textContent = `✕ ${e.message}`; });
    fillAiOpts();

    card.querySelector("#v51-opt-save")?.addEventListener("click", async () => {
      const st = card.querySelector("#v51-opt-st");
      try {
        await postJson("/api/v51/ai/options", {
          includeInExecReports: card.querySelector("#v51-opt-exec").checked,
          enableFlowTriage: card.querySelector("#v51-opt-flow").checked,
          summarizeTerminalSessions: card.querySelector("#v68-ai-sumterm").checked,
          tickets: Object.fromEntries(TICKET_TOOLS().map(([id]) => [id, card.querySelector(`#ai-tkt-${id}`).checked])),
          defaultLang: curLang(),
        }, authHeaders());
        st.textContent = t("commonSavedOk", "Saved ✓");
      } catch (e) { st.textContent = `✕ ${e.message}`; }
    });
  }

  function mountAiIncidentCard(again) {
    if (document.getElementById("v51-ai-incident-card") && !again) return;  // what it shows stays when the tab is opened again
    const card = statsCard("audit-grid", "v51-ai-incident-card");
    if (!card) return;
    let lastReport = null;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${ico("fileText", 16)} ${esc(t("aiReportIncTitle", "AI Incident Write-Up & Report Author"))}</h3>
        <button type="button" class="btn xs primary" id="v51-inc-draft">${esc(t("aiReportIncDraftBtn", "Draft Incident Report"))}</button>
      </div>
      <div style="display:grid;grid-template-columns:1.3fr 1fr 72px;gap:6px;margin-bottom:6px">
        <input id="v51-inc-t" type="text" placeholder="${esc(t("aiReportIncTitlePh", "Incident title (e.g. Core Switch Outage)"))}" style="font-size:11.5px" />
        <input id="v51-inc-dev" type="text" placeholder="${esc(t("aiReportPmNodePh", "Device / IP"))}" style="font-size:11.5px" />
        <input id="v51-inc-dur" type="number" min="1" value="15" style="font-size:11.5px" title="${esc(t("psaMinutesPh", "Minutes"))}" />
      </div>
      <textarea id="v51-inc-notes" rows="2" placeholder="${esc(t("aiReportIncNotesPh", "Optional operator notes, symptoms, or root-cause clues…"))}" style="width:100%;box-sizing:border-box;font-size:11.5px;margin-bottom:6px"></textarea>
      <div id="v51-inc-actions" style="display:none;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <button type="button" class="btn xs" id="v51-inc-md">${ico("download", 12)} MD</button>
        <button type="button" class="btn xs" id="v51-inc-pdf">${ico("printer", 12)} PDF</button>
        <button type="button" class="btn xs primary" id="v51-inc-tk">${esc(t("aiReportIncPushTk", "Push to Ticket"))}</button>
        <span class="hint" id="v51-inc-src" style="font-size:10.5px;margin-inline-start:auto"></span>
      </div>
      <pre id="v51-inc-out" style="display:none;max-height:200px;overflow:auto;white-space:pre-wrap;font-size:11px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2));margin:0"></pre>
    `;
    card.querySelector("#v51-inc-draft")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-inc-out");
      const acts = card.querySelector("#v51-inc-actions");
      out.style.display = "block";
      out.textContent = t("loadingWord", "Loading...");
      acts.style.display = "none";
      try {
        lastReport = await postJson("/api/v51/ai/incident-report", {
          title: card.querySelector("#v51-inc-t").value.trim(),
          device: card.querySelector("#v51-inc-dev").value.trim(),
          durationMin: card.querySelector("#v51-inc-dur").value || 15,
          notes: card.querySelector("#v51-inc-notes").value || "",
          lang: curLang(),
        }, authHeaders());
        out.textContent = lastReport.markdown || "";
        acts.style.display = "flex";
        card.querySelector("#v51-inc-src").textContent = `${writtenBy(lastReport.source) || t("aiNoModel", "Written without AI, from what Z9 recorded. Fill in the rest.") + whyNoAi(lastReport)}`;
      } catch (e) { lastReport = null; out.textContent = `✕ ${e.message}`; }
    });
    card.querySelector("#v51-inc-md")?.addEventListener("click", () => {
      if (!lastReport) return;
      saveFile(`${lastReport.id || "incident-report"}.md`, new Blob([lastReport.markdown || ""], { type: "text/markdown;charset=utf-8" }));
    });
    card.querySelector("#v51-inc-pdf")?.addEventListener("click", () => {
      if (!lastReport) return;
      printHtml(lastReport.html);
    });
    card.querySelector("#v51-inc-tk")?.addEventListener("click", async () => {
      if (!lastReport) return;
      const src = card.querySelector("#v51-inc-src");
      try {
        const r = await postJson("/api/v48/ticketing/create", { subject: lastReport.title, description: lastReport.markdown, nodeIp: lastReport.ip, source: "ai_incident" }, authHeaders());
        src.textContent = serverText("aiTicketMade", "Ticket {id} created", { id: r.ticket?.id || "" });
      } catch (e) { src.textContent = `✕ ${e.message}`; }
    });
  }

  function mountAiExplainerCard(again) {
    if (document.getElementById("v51-ai-explainer-card") && !again) return;  // what it shows stays when the tab is opened again
    const card = statsCard("audit-grid", "v51-ai-explainer-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${ico("shield", 16)} ${esc(t("aiReportExpTitle", "AI Config-Drift & CVE Explainer"))}</h3>
        <div style="display:flex;gap:4px">
          <select id="v51-exp-kind" style="font-size:11px;padding:2px 5px"><option value="diff">${esc(t("aiKindDiff", "Configuration change"))}</option><option value="cve">CVE</option></select>
          <button type="button" class="btn xs primary" id="v51-exp-go">${esc(t("aiReportExpBtn", "Explain & Draft Fix"))}</button>
        </div>
      </div>
      <textarea id="v51-exp-in" rows="2" placeholder="${esc(t("aiReportExpPh", "Paste a router/switch config diff or CVE advisory…"))}" style="width:100%;box-sizing:border-box;font-size:11.5px;margin-bottom:6px"></textarea>
      <pre id="v51-exp-out" style="display:none;max-height:180px;overflow:auto;white-space:pre-wrap;font-size:11px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface,var(--panel-2));margin:0"></pre>
    `;
    card.querySelector("#v51-exp-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-exp-out");
      out.style.display = "block";
      out.textContent = t("loadingWord", "Loading...");
      try {
        const r = await postJson("/api/v51/ai/explain", { kind: card.querySelector("#v51-exp-kind").value, content: card.querySelector("#v51-exp-in").value, lang: curLang() }, authHeaders());
        out.textContent = `${r.explanation || ""}\n\n${writtenBy(r.source)}`;
      } catch (e) { out.textContent = `✕ ${e.message}`; }
    });
  }

  function mountAiExecCard(again) {
    if (document.getElementById("v51-ai-exec-card") && !again) return;  // what it shows stays when the tab is opened again
    const card = statsCard("stats-grid", "v51-ai-exec-card");
    if (!card) return;
    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${ico("barChart", 16)} ${esc(t("aiReportExecTitle", "AI Executive NOC Narrative"))}</h3>
        <button type="button" class="btn xs primary" id="v51-exec-go">${esc(t("aiReportExecBtn", "Generate Summary"))}</button>
      </div>
      <div id="v51-exec-out" class="hint" style="font-size:11.5px;white-space:pre-wrap">${esc(t("aiReportExecHint", "A short summary of the state of the network in your language. The local AI writes it when it is set up; without it you get the plain numbers."))}</div>
    `;
    card.querySelector("#v51-exec-go")?.addEventListener("click", async () => {
      const out = card.querySelector("#v51-exec-out");
      out.textContent = t("loadingWord", "Loading...");
      try {
        const r = await postJson("/api/v51/ai/exec-summary", { lang: curLang() }, authHeaders());
        const c = r.counts || {};
        const plain = [serverText("aiExecCounts", "Devices: {total}. Online: {online}. Offline: {offline}. Not checked: {unknown}.", c)];
        if (c.offlineNames?.length) plain.push(serverText("aiExecDown", "Offline now: {names}", { names: c.offlineNames.join(", ") }));
        if (c.watts > 0) plain.push(serverText("aiExecPower", "Power use of the racks: {watts} W", c));
        out.textContent = writtenBy(r.source) ? `${r.narrative}\n\n${writtenBy(r.source)}` : plain.join("\n") + (r.aiError ? `\n\n${whyNoAi(r).trim()}` : "");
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
    document.getElementById("tab-stats")?.addEventListener("click", () => mountAiExecCard());
    window.addEventListener("z9:signed-in", () => fillAiOpts());
    window.addEventListener("z9:langchange", () => {
      mountAiIncidentCard(true);
      mountAiExplainerCard(true);
      mountAiExecCard(true);
      redrawCard("settings-v51-ai-opts-card", mountAiOptsCard);
    });
  }

  boot();
})();
