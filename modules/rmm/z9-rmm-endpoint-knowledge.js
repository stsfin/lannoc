/* Z9 Control Center — Linked tickets, KB articles, and similar-fix suggestions on an RMM endpoint page. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson } = window.Z9Core;
  const { S, rmmHeaders } = window.Z9RmmStore;

  const reasonLabel = (r) => ({
    alert: t("epKnowReasonAlert", "Alert / service"),
    model: t("epKnowReasonModel", "Model / OS"),
    software: t("epKnowReasonSoftware", "Software"),
  }[r] || r);

  function knowledgePane(ep) {
    return `<div class="ep-pane" data-ep-pane="knowledge" ${S.epTab === "knowledge" ? "" : "hidden"}>
      <div id="ep-knowledge-slot" style="display:grid;gap:12px">
        <div class="hint" style="margin:0">${esc(t("commonLoading", "Loading…"))}</div>
      </div>
    </div>`;
  }

  function wireKnowledge(view, sel) {
    const slot = view.querySelector("#ep-knowledge-slot");
    if (!slot || !sel) return;
    let loaded = false;
    const load = async () => {
      if (loaded) return;
      loaded = true;
      try {
        const d = await fetchJson(`/api/rmm/endpoint-knowledge?agentId=${encodeURIComponent(sel.agent_id)}`, { headers: rmmHeaders() });
        if (!slot.isConnected) return;
        const tickets = d.tickets || [];
        const articles = d.articles || [];
        const simT = d.similarTickets || [];
        const simA = d.similarArticles || [];
        const badges = (reasons, terms) => (reasons || []).map((r) => `<span class="badge" style="font-size:10px">${esc(reasonLabel(r))}</span>`).join(" ")
          + (terms && terms.length ? ` <span class="hint" style="margin:0;font-size:11px">(${esc(terms.join(", "))})</span>` : "");

        slot.innerHTML = `
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:12px">
            <section class="settings-card" style="margin:0;gap:8px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
                <h3 style="margin:0;font-size:14px">${ico("ticket", 14)} ${esc(t("epKnowLinkedTickets", "Linked tickets"))} (${tickets.length})</h3>
                <button type="button" class="btn xs primary" id="ep-know-new-tkt">${ico("plus", 12)} ${esc(t("mobNewTkt", "New ticket"))}</button>
              </div>
              ${tickets.length ? `<div style="display:grid;gap:5px">${tickets.map((x) => `<button type="button" class="btn xs" data-ek-tkt="${esc(x.id)}" style="justify-content:space-between;text-align:left;white-space:normal">
                <span><strong>${esc(x.title)}</strong></span>
                <span class="badge" style="font-size:10px">${esc(x.status)}</span>
              </button>`).join("")}</div>` : `<div class="hint" style="margin:0">${esc(t("epKnowNoTickets", "No tickets linked to this endpoint yet."))}</div>`}
            </section>

            <section class="settings-card" style="margin:0;gap:8px">
              <h3 style="margin:0;font-size:14px">${ico("book", 14)} ${esc(t("epKnowLinkedArticles", "Linked KB articles"))} (${articles.length})</h3>
              ${articles.length ? `<div style="display:grid;gap:5px">${articles.map((a) => `<button type="button" class="btn xs" data-ek-art="${esc(a.id)}" style="justify-content:space-between;text-align:left;white-space:normal">
                <span>${ico("book", 12)} ${esc(a.title)}</span>
                ${a.category ? `<span class="badge" style="font-size:10px">${esc(a.category)}</span>` : ""}
              </button>`).join("")}</div>` : `<div class="hint" style="margin:0">${esc(t("epKnowNoArticles", "No knowledge base articles linked to this endpoint yet."))}</div>`}
            </section>
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:12px">
            <section class="settings-card" style="margin:0;gap:8px">
              <h3 style="margin:0;font-size:14px">${ico("search", 14)} ${esc(t("epKnowSimTickets", "Similar tickets (possible known fixes)"))}</h3>
              ${simT.length ? `<div style="display:grid;gap:6px">${simT.map((x) => `<button type="button" class="btn xs" data-ek-tkt="${esc(x.id)}" style="flex-direction:column;align-items:flex-start;gap:3px;text-align:left;white-space:normal">
                <div style="display:flex;justify-content:space-between;width:100%;gap:6px"><strong>${esc(x.title)}</strong><span class="badge" style="font-size:10px">${esc(x.status)}</span></div>
                <div>${badges(x.reasons, x.matchedTerms)}</div>
              </button>`).join("")}</div>` : `<div class="hint" style="margin:0">${esc(t("epKnowNoSimTickets", "No similar tickets found by alert, model, or software."))}</div>`}
            </section>

            <section class="settings-card" style="margin:0;gap:8px">
              <h3 style="margin:0;font-size:14px">${ico("book", 14)} ${esc(t("epKnowSimArticles", "Suggested KB articles"))}</h3>
              ${simA.length ? `<div style="display:grid;gap:6px">${simA.map((a) => `<button type="button" class="btn xs" data-ek-art="${esc(a.id)}" style="flex-direction:column;align-items:flex-start;gap:3px;text-align:left;white-space:normal">
                <strong>${esc(a.title)}</strong>
                <div>${badges(a.reasons, a.matchedTerms)}</div>
              </button>`).join("")}</div>` : `<div class="hint" style="margin:0">${esc(t("epKnowNoSimArticles", "No matching KB articles found for this endpoint's alerts, model, or software."))}</div>`}
            </section>
          </div>`;

        slot.querySelector("#ep-know-new-tkt")?.addEventListener("click", () => {
          window.Z9Features.open("sidebar", () => window.Z9TicketPage?.newTicket({
            customer_id: sel.customer_id || "",
            agent_id: sel.agent_id,
            items: [{ key: `endpoint:${sel.agent_id}`, name: sel.hostname || sel.agent_id, customerId: sel.customer_id || "" }],
          }));
        });
        slot.querySelectorAll("[data-ek-tkt]").forEach((b) => b.addEventListener("click", () => window.Z9TicketLink?.go(b.dataset.ekTkt)));
        slot.querySelectorAll("[data-ek-art]").forEach((b) => b.addEventListener("click", () => window.Z9Features.open("sidebar", () => window.Z9KbPage?.openArticle(b.dataset.ekArt))));
      } catch (e) {
        slot.innerHTML = `<div class="hint" style="color:var(--bad,#ef4444)">${esc(e.message || String(e))}</div>`;
      }
    };

    if (S.epTab === "knowledge") load();
    view.querySelector('[data-ep-tab="knowledge"]')?.addEventListener("click", load);
  }

  window.Z9RmmKnowledge = { knowledgePane, wireKnowledge };
})();
