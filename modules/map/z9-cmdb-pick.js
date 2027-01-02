/* Z9 Control Center — The window to choose an item of the CMDB, an article or a ticket, to link it with something. */
(() => {
  "use strict";

  const { t, esc, ico, press, fetchJson } = window.Z9Core;
  const Kinds = window.Z9CmdbKinds;
  const SHOWN = 40;

  // rows: [{icon, name, hint, search, value}]. onPick gets the value; the window closes when it is done.
  function choose(title, rows, onPick, above = "") {
    window.Z9UI.openModal({
      title, icon: "link", maxWidth: "580px",
      bodyHtml: `<div style="display:flex;flex-direction:column;gap:8px">${above}<input type="search" data-find placeholder="${esc(t("cmdbFind", "Search ID, name, serial number, address or port…"))}" aria-label="${esc(title)}" />
        <div data-rows style="display:flex;flex-direction:column;gap:4px;max-height:50vh;overflow:auto"></div></div>`,
      onMount: (bd, close) => {
        const find = bd.querySelector("[data-find]"), list = bd.querySelector("[data-rows]");
        const draw = () => {
          const words = find.value.trim().toLowerCase().split(/\s+/);
          const hits = rows.filter((r) => words.every((w) => `${r.name} ${r.hint} ${r.search || ""}`.toLowerCase().includes(w)));
          list.innerHTML = hits.slice(0, SHOWN).map((r, n) => `<button type="button" class="btn xs" data-pick="${n}" style="text-align:start;justify-content:flex-start;white-space:normal;gap:8px;padding:6px 9px" data-i18n-skip>
            ${ico(r.icon, 14)}<b style="flex:1;overflow-wrap:anywhere">${esc(r.name)}</b><span class="hint" style="margin:0">${esc(r.hint)}</span></button>`).join("")
            + (hits.length > SHOWN ? `<div class="hint">${esc(t("listMore", "+{n} more", { n: hits.length - SHOWN }))}</div>` : "") || `<div class="hint">${esc(t("navNothing", "Nothing found."))}</div>`;
          list.querySelectorAll("[data-pick]").forEach((b) => press(b, async () => { await onPick(hits[Number(b.dataset.pick)].value, bd); close(); }));
        };
        find.addEventListener("input", draw);
        draw();
        setTimeout(() => find.focus(), 20);
      },
    });
  }

  // fits: which items can be chosen.
  async function item(title, fits, onPick, above) {
    const d = await fetchJson("/api/cmdb/items");
    Kinds.setTypes(d.types);
    choose(title, d.items.filter(fits).sort((a, b) => a.name.localeCompare(b.name)).map((i) => {
      const [icon, kind] = Kinds.of(i.kind);
      return { icon, name: i.name, hint: [i.about || kind, i.place].filter(Boolean).join(" · "), search: [i.id, ...(i.otherIds || []), kind, i.serial, i.hostname, ...(i.ips || []), ...(i.macs || [])].join(" "), value: i };
    }), onPick, above);
  }

  // customerId: of this customer's articles and those for everyone. Without it, all that the account may read.
  async function article(customerId, onPick) {
    const { articles = [] } = await fetchJson("/api/v60/wiki");
    choose(t("kbLinkArticle", "Link KB article"), articles.filter((a) => !a.customer_id || !customerId || a.customer_id === customerId)
      .map((a) => ({ icon: "book", name: a.title, hint: a.category || "", search: (a.tags || []).join(" "), value: a })), onPick);
  }

  async function ticket(fits, onPick) {
    const { tickets = [] } = await fetchJson("/api/v57/tickets");
    choose(t("tktLinkAdd", "Link a ticket"), tickets.filter(fits).map((x) => ({ icon: "ticket", name: x.title, hint: [x.id, x.customer_name].filter(Boolean).join(" · "), search: x.hostname, value: x })), onPick);
  }

  window.Z9CmdbPick = { item, article, ticket };
})();
