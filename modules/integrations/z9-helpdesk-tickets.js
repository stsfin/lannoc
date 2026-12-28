/* Z9 Control Center — The settings card for the helpdesk (Zendesk, Jira, Zoho Desk, Zammad): its address and rules, and the tickets Z9 has opened there. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, safeHttpUrl, fetchJson, postJson, newSettingsCard, keepCard, drawCard, loadOrSay, press, moreRows } = window.Z9Core;

  const PRIORITIES = [["urgent", "prioUrgent", "Urgent"], ["high", "mobPrHigh", "High"], ["normal", "rackDesSimNormBtn", "Normal"], ["low", "mobPrLow", "Low"]];
  const STATES = { open: ["incidentOpen", "Open"], resolved: ["incidentResolved", "Resolved"], closed: ["incidentClosed", "Closed"] };
  const field = (key, english, html) => `<label style="font-size:11.5px;display:flex;flex-direction:column;gap:3px"><span>${esc(t(key, english))}</span>${html}</label>`;

  async function mountHelpdeskCard(fresh) {
    const card = newSettingsCard("settings-v48-ticketing-card", "rmm");
    if (!card) return;
    const title = `${ico("inbox", 15)} ${esc(t("helpdeskTitle", "Ticketing System Integrations (Zendesk / Jira / Zoho / Zammad)"))}`;
    const c = await loadOrSay(card, title, "/api/v48/ticketing/config", mountHelpdeskCard);
    if (!c) return;
    const options = (rows, now) => rows.map(([v, label]) => `<option value="${v}" ${v === now ? "selected" : ""}>${esc(label)}</option>`).join("");
    const check = (id, key, english, on) => `<label style="display:inline-flex;align-items:center;gap:4px"><input type="checkbox" id="${id}" ${on ? "checked" : ""} /> ${esc(t(key, english))}</label>`;
    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <button type="button" class="btn xs" id="v48-tk-test">${ico("plug", 13)} ${esc(t("commonTestConn", "Test Connection"))}</button>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("helpdeskDesc", "Opens a helpdesk ticket when the internet, a critical device or a monitored service goes down, and closes it when it is back. Automation flows can open tickets too. The token can be a secret such as ${ENV:VAR}."))}</p>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:8px">
        ${field("helpdeskProv", "Provider", `<select id="v48-tk-prov">${options([["zendesk", "Zendesk"], ["jira", "Jira Service Management"], ["zoho", "Zoho Desk"], ["zammad", "Zammad"]], c.provider || "zendesk")}</select>`)}
        ${field("helpdeskUrl", "Base URL", `<input id="v48-tk-url" type="text" value="${esc(c.baseUrl || "")}" placeholder="https://company.zendesk.com" />`)}
        ${field("helpdeskEmail", "Agent Email / User", `<input id="v48-tk-email" type="text" value="${esc(c.email || "")}" placeholder="noc@company.com" />`)}
        ${field("helpdeskToken", "API Token", `<input id="v48-tk-tok" type="password" autocomplete="new-password" placeholder="${esc(c.apiTokenMasked || "")}" />`)}
        ${field("helpdeskProj", "Project Key / Dept / Group", `<input id="v48-tk-proj" type="text" value="${esc(c.projectKey || "")}" placeholder="NOC / Users / OrgID" />`)}
        ${field("helpdeskPrio", "Default Priority", `<select id="v48-tk-prio">${options(PRIORITIES.map(([v, key, english]) => [v, t(key, english)]), c.defaultPriority || "high")}</select>`)}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;font-size:11.5px">
        ${check("v48-tk-en", "commonEnabled", "Enabled", c.enabled)}
        ${check("v48-tk-auto", "helpdeskAutoCreate", "Auto-create on outage", c.autoCreateOnOutage !== false)}
        ${check("v48-tk-res", "helpdeskAutoResolve", "Auto-resolve on recovery", c.autoResolveOnRecovery !== false)}
        ${check("v48-tk-dedup", "helpdeskDedup", "Deduplicate open tickets", c.deduplicateOpen !== false)}
      </div>
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-bottom:8px">
        <button type="button" class="btn xs primary" id="v48-tk-save">${ico("save", 13)} ${esc(t("commonSave", "Save"))}</button>
        <span class="hint" id="v48-tk-status" role="status" style="font-size:11px"></span>
      </div>
      <details id="v48-tk-newbox" style="margin-bottom:8px;font-size:11.5px" ${card.querySelector("#v48-tk-newbox")?.open ? "open" : ""}>
        <summary style="cursor:pointer">${esc(t("helpdeskCreateManual", "Create Ticket"))}</summary>
        <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px">
          <input id="v48-tk-subj" type="text" maxlength="200" placeholder="${esc(t("flowBlkCfgSubject", "Subject"))}" aria-label="${esc(t("flowBlkCfgSubject", "Subject"))}" />
          <textarea id="v48-tk-desc" rows="2" placeholder="${esc(t("bizUserGroupDescPh", "Description"))}" aria-label="${esc(t("bizUserGroupDescPh", "Description"))}"></textarea>
          <div><button type="button" class="btn xs" id="v48-tk-new">${ico("plus", 13)} ${esc(t("helpdeskCreateManual", "Create Ticket"))}</button></div>
        </div>
      </details>
      <div id="v48-tk-list" style="max-height:190px;overflow:auto;font-size:11.5px;border-top:1px solid var(--border);padding-top:6px"></div>
    `, fresh);

    const $ = (id) => card.querySelector(`#v48-tk-${id}`);
    const status = (text) => { const el = document.getElementById("v48-tk-status"); if (el) el.textContent = text; };
    const work = (id, fn) => press($(id), async () => { try { await fn(); } catch (e) { status(`✕ ${trMsg(e.message)}`); } });

    async function loadTickets() {
      const box = $("list");
      let rows;
      try { rows = (await fetchJson("/api/v48/ticketing/tickets")).tickets || []; } catch (e) {
        box.innerHTML = `<div class="hint">⚠️ ${esc(trMsg(e.message))}</div>`;
        return;
      }
      box.innerHTML = rows.slice(0, 50).map((tk) => `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
          <div style="min-width:0;overflow-wrap:anywhere">
            <span class="badge" style="color:${tk.status === "open" ? "var(--amber)" : "var(--green)"}">${esc(STATES[tk.status] ? t(...STATES[tk.status]) : tk.status)}</span>
            <b>${esc(tk.subject)}</b> ${tk.remoteId ? `<span class="hint">#${esc(tk.remoteId)}</span>` : ""}
            <div class="hint" style="font-size:10.5px">${esc([tk.provider, tk.nodeIp || (tk.source === "manual" ? "" : tk.source), tk.note].filter(Boolean).join(" · "))}</div>
          </div>
          <div style="display:flex;gap:4px;flex-shrink:0">
            ${safeHttpUrl(tk.remoteUrl) ? `<a class="btn xs" href="${esc(safeHttpUrl(tk.remoteUrl))}" target="_blank" rel="noopener" aria-label="${esc(t("commonOpenLinkBtn", "Open"))}">↗</a>` : ""}
            ${tk.status === "open" ? `<button type="button" class="btn xs v48-tk-resbtn" data-id="${esc(tk.id)}" title="${esc(t("incidentResolved", "Resolved"))}" aria-label="${esc(t("incidentResolved", "Resolved"))}">✓</button>` : ""}
          </div>
        </div>`).join("") + moreRows(rows.length, 50) || `<div class="hint">${esc(t("helpdeskEmpty", "No tickets logged yet."))}</div>`;
      box.querySelectorAll(".v48-tk-resbtn").forEach((b) => press(b, async () => {
        try {
          const r = await postJson("/api/v48/ticketing/resolve", { id: b.dataset.id });
          status(r.remote === false ? `⚠ ${t("helpdeskRemoteOpen", "Closed here, but still open in the helpdesk.")} ${r.ticket?.note || ""}` : "");
        } catch (e) { status(`✕ ${trMsg(e.message)}`); }
        await loadTickets();
      }));
    }
    loadTickets();

    work("save", async () => {
      await postJson("/api/v48/ticketing/config", {
        enabled: $("en").checked, provider: $("prov").value, baseUrl: $("url").value, email: $("email").value, apiToken: $("tok").value, projectKey: $("proj").value,
        defaultPriority: $("prio").value, autoCreateOnOutage: $("auto").checked, autoResolveOnRecovery: $("res").checked, deduplicateOpen: $("dedup").checked,
      });
      await mountHelpdeskCard(true);
      status(t("commonSavedOk", "Saved ✓"));
    });
    work("test", async () => {
      status(t("commonTesting", "Testing…"));
      const r = await postJson("/api/v48/ticketing/test", {});
      status(`✓ ${r.provider}: ${r.identity}`);
    });
    work("new", async () => {
      const subject = $("subj").value.trim();
      if (!subject) { $("subj").focus(); return; }
      status(t("commonLoading", "Loading…"));
      await postJson("/api/v48/ticketing/create", { subject, description: $("desc").value, source: "manual" });
      $("subj").value = $("desc").value = "";
      status("");
      await loadTickets();
    });
  }

  keepCard(mountHelpdeskCard);
})();
