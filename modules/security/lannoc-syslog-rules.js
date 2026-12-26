/* Z9 Control Center — The card on Audit with the rules that turn log messages into tickets or flows. */
(() => {
  "use strict";

  const { t, esc, ico, authHeaders, fetchJson, toast, statsCard, drawCard, askDelete } = window.LanMapCore;

  const FIELD = "padding:4px 8px;font-size:11.5px;background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:7px";

  async function mountSyslogRulesCard(fresh) {
    const card = statsCard("audit-grid", "v50-syslog-rules-card");
    if (!card) return;
    let d = {}, flows = [], problem = "";
    try {
      [d, flows] = await Promise.all([fetchJson("/api/v50/syslog-rules"), (window.Z9_ENABLED_MODULES || {}).flows === false ? [] : fetchJson("/api/v41/flows").then((r) => r.flows || [])]);
    } catch (e) { problem = e.message; }
    const rules = d.rules || [];
    const flowName = (id) => flows.find((f) => f.id === id)?.name || id;
    const when = (ts) => window.LanMapI18n?.formatTs?.(ts) || ts || "";
    const ticket = t("v41BlkTicket", "Create Ticket");
    const rows = rules.map((r) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border);font-size:11.5px">
        <label style="min-width:0;display:inline-flex;gap:6px;align-items:flex-start"><input type="checkbox" class="v50-sr-on" data-id="${esc(r.id)}" ${r.enabled === false ? "" : "checked"} />
          <span><b>${esc(r.name)}</b> <code style="font-size:10.5px;overflow-wrap:anywhere">${esc(r.pattern)}</code> → <span class="badge">${esc(r.action === "ticket" ? ticket : flowName(r.flowId))}</span>
          ${r.hits?.count ? `<br/><span class="hint">${esc(t("v50SrHits", "Matched {count}×, last {time}", { count: r.hits.count, time: when(r.hits.last) }))}</span>` : ""}
          ${r.hits?.error ? `<br/><span class="hint">⚠️ ${esc(r.hits.error)}</span>` : ""}</span></label>
        <button type="button" class="btn xs v50-sr-del" data-id="${esc(r.id)}" data-name="${esc(r.name)}">✕</button>
      </div>
    `).join("");
    drawCard(card, `
      <div class="settings-card-head" style="margin-bottom:6px">
        <h3>${ico("radio", 15)} ${esc(t("v50SyslogRulesTitle", "Syslog / SNMP Trap Flow Trigger Rules"))}</h3>
      </div>
      ${rules.length && d.receiverRunning === false ? `<p class="hint" style="margin:0 0 6px;font-size:11.5px">⚠️ ${esc(t("v50SrStopped", "The syslog and SNMP trap receivers are off, so no rule can run."))}</p>` : ""}
      <form id="v50-sr-form" style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">
        <input name="name" id="v50-sr-name" type="text" maxlength="60" placeholder="${esc(t("v74AppsColName", "Name"))}" aria-label="${esc(t("v74AppsColName", "Name"))}" style="flex:1;min-width:110px;${FIELD}" />
        <input name="pattern" id="v50-sr-pattern" type="text" required maxlength="160" placeholder="${esc(t("v50SrPattern", "Search text (regex)"))}: LINK-3-UPDOWN" aria-label="${esc(t("v50SrPattern", "Search text (regex)"))}" style="flex:2;min-width:150px;${FIELD}" />
        <select name="flowId" id="v50-sr-flow" style="${FIELD};max-width:190px"><option value="">${esc(ticket)}</option>${flows.map((f) => `<option value="${esc(f.id)}">⚡ ${esc(f.name)}</option>`).join("")}</select>
        <button type="submit" class="btn xs primary">＋ ${esc(t("addBtn", "Add"))}</button>
      </form>
      <div style="max-height:180px;overflow:auto">${problem ? `<div class="hint">✕ ${esc(problem)}</div>` : (rows || `<div class="hint">${esc(t("v50SyslogRulesEmpty", "Add regex rules to auto-trigger Visual Flows or open tickets from Syslog / SNMP traps."))}</div>`)}</div>
    `, fresh === true);
    const send = async (body) => {
      try {
        await fetchJson("/api/v50/syslog-rules", { method: "POST", headers: authHeaders(), body: JSON.stringify(body) });
      } catch (e) { toast(e.message, "err"); return false; }
      mountSyslogRulesCard("action" in body && !body.id);  // a new rule: the form is empty again
      return true;
    };
    card.querySelector("#v50-sr-form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      const f = Object.fromEntries(new FormData(ev.target));
      send({ ...f, action: f.flowId ? "flow" : "ticket" });
    });
    card.querySelectorAll(".v50-sr-on").forEach((c) => c.addEventListener("change", async () => {
      const { hits, ...rule } = rules.find((r) => r.id === c.dataset.id);
      if (!(await send({ ...rule, enabled: c.checked }))) c.checked = !c.checked;
    }));
    card.querySelectorAll(".v50-sr-del").forEach((b) => b.addEventListener("click", async () => {
      if (await askDelete(b.dataset.name)) send({ deleteId: b.dataset.id });
    }));
  }

  function boot() {
    mountSyslogRulesCard();
    document.getElementById("tab-audit")?.addEventListener("click", mountSyslogRulesCard);
    window.addEventListener("lanmap:signed-in", mountSyslogRulesCard);
    window.addEventListener("lanmap:langchange", mountSyslogRulesCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
