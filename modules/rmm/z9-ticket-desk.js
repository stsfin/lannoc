/* Z9 Control Center — The ticket desk, a tab of the window "Enterprise Ops": Z9's own tickets. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, postJson, drawCard, press, askDelete } = window.LanMapCore;

  async function render(box, again, fresh) {
    const tickets = (await fetchJson("/api/v57/tickets")).tickets || [];
    const states = { open: t("spStateOpen", "Open"), in_progress: t("v47StInProgress", "In Progress"), resolved: t("spStateResolved", "Resolved"), closed: t("spStateClosed", "Closed") };
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("fileText", 14)} ${esc(t("v57TabTickets", "Ticket Desk"))} (${tickets.length})</h4>
            <div style="display:grid;grid-template-columns:1fr 120px 130px;gap:6px">
              <input id="v57-tkt-title" type="text" placeholder="${esc(t("v57TicketTitlePh", "Ticket title"))}" />
              <select id="v57-tkt-prio">
                <option value="low">${esc(t("v69MobPrLow", "Low"))}</option>
                <option value="medium" selected>${esc(t("v69MobPrMed", "Medium"))}</option>
                <option value="high">${esc(t("v69MobPrHigh", "High"))}</option>
                <option value="critical">${esc(t("v69MobPrCrit", "Critical"))}</option>
              </select>
              <button type="button" class="btn primary xs" id="v57-tkt-create">${esc(t("v57TicketCreateBtn", "Create ticket"))}</button>
            </div>
            <textarea id="v57-tkt-desc" rows="2" placeholder="${esc(t("v34GroupDescPh", "Description"))}"></textarea>
          </div>
          <div style="display:flex;flex-direction:column;gap:6px">
            ${tickets.map((tk) => `<div data-ops-item="${esc(tk.id)}" style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
                <span><b>${esc(tk.title || tk.id)}</b> <span class="badge">${esc({ low: t("v69MobPrLow", "Low"), medium: t("v69MobPrMed", "Medium"), high: t("v69MobPrHigh", "High"), critical: t("v69MobPrCrit", "Critical") }[tk.priority || "medium"] || tk.priority)}</span> <span class="hint">${esc(tk.id)}</span></span>
                <span style="display:inline-flex;gap:4px;align-items:center">
                  <select class="v57-tkt-st" aria-label="${esc(t("v259ColStatus", "Status"))}" data-id="${esc(tk.id)}" style="font-size:11px;padding:2px 4px">
                    ${Object.entries(states).map(([st, label]) => `<option value="${st}" ${(tk.status || "open") === st ? "selected" : ""}>${esc(label)}</option>`).join("")}
                  </select>
                  <button type="button" class="btn xs" data-tkt-del="${esc(tk.id)}" title="${esc(t("deleteBtn", "Delete"))}" aria-label="${esc(t("deleteBtn", "Delete"))}">✕</button>
                </span>
              </div>
              ${tk.description ? `<div class="hint" style="white-space:pre-wrap;margin-top:4px">${esc(tk.description)}</div>` : ""}
            </div>`).join("") || `<div class="hint">${esc(t("v57TicketEmpty", "No tickets yet."))}</div>`}
          </div>
    `, fresh);

    const $ = (id) => box.querySelector(`#v57-tkt-${id}`);
    press($("create"), async () => {
      const title = $("title").value.trim();
      if (!title) { $("title").focus(); return; }
      await postJson("/api/v57/tickets/create", { title, priority: $("prio").value, description: $("desc").value });
      await again(true);
    });
    box.querySelectorAll(".v57-tkt-st").forEach((sel) => sel.addEventListener("change", async () => {
      const tk = tickets.find((x) => x.id === sel.dataset.id);
      sel.disabled = true;
      try {
        await postJson("/api/v57/tickets/update", { id: tk.id, status: sel.value });
        tk.status = sel.value;
        [...sel.options].forEach((o) => { o.defaultSelected = o.value === tk.status; });
        toast(t("v61Saved", "Saved"), "ok");
      } catch (e) {
        sel.value = tk.status || "open";
        toast(window.LanMapCore.trMsg(e.message), "err");
      }
      sel.disabled = false;
    }));
    box.querySelectorAll("[data-tkt-del]").forEach((b) => press(b, async () => {
      if (!(await askDelete(tickets.find((x) => x.id === b.dataset.tktDel)?.title || b.dataset.tktDel))) return;
      await postJson("/api/v57/tickets/delete", { id: b.dataset.tktDel });
      await again();
    }));
    window.LanMapOpsWindow.showWanted(box);
  }

  window.LanMapOpsWindow.addTab("tickets", () => t("v57TabTickets", "Ticket Desk"), render);
})();
