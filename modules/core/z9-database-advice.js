/* Z9 Control Center — The advice to use an external database, for features where a company writes down what it owns: before one is turned on,
 * and on its page for administrators. */
(() => {
  "use strict";

  const { t, esc, ico } = window.Z9Core;
  const KEY = "z9_database_advice_v1"; // "1": somebody has closed it in this browser
  const text = () => t("dbAdvice", "We strongly recommend an external database before you write down your equipment here: PostgreSQL, MySQL / MariaDB or SQL Server. Without one, everything is in a single file on this server. If you change later, Z9 takes your data along.");
  const closed = () => { try { return localStorage.getItem(KEY) === "1"; } catch (_) { return false; } };
  const setUp = () => window.Z9SettingsCards.open("settings-v34-pg-card", "business");

  // Before a feature is turned on. True: turn it on all the same.
  const ask = () => new Promise((resolve) => {
    window.Z9UI.openModal({
      title: t("dbAdviceTitle", "Use an external database"), icon: "database", maxWidth: "500px", bodyHtml: esc(text()),
      footerHtml: `<button type="button" class="btn xs" data-anyway>${esc(t("dbAdviceAnyway", "Turn on without it"))}</button><button type="button" class="btn xs primary" data-set-up>${esc(t("dbAdviceSetUp", "Set up the database"))}</button>`,
      onClose: () => resolve(false),
      onMount: (bd, close) => {
        bd.querySelector("[data-anyway]").addEventListener("click", () => { resolve(true); close(); });
        bd.querySelector("[data-set-up]").addEventListener("click", () => { close(); setUp(); });
      },
    });
  });

  const html = () => (closed() ? "" : `<div data-db-advice role="note" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:10px 12px;border:1px solid var(--amber);border-radius:8px;font-size:12.5px">
      ${ico("alert", 18)}<span style="flex:1;min-width:220px"><b>${esc(t("dbAdviceTitle", "Use an external database"))}</b><br>${esc(text())}</span>
      <button type="button" class="btn xs primary" data-set-up>${esc(t("dbAdviceSetUp", "Set up the database"))}</button>
      <button type="button" class="btn xs" data-close aria-label="${esc(t("closeBtn", "Close"))}" title="${esc(t("closeBtn", "Close"))}">${ico("close", 12, true)}</button></div>`);

  function bind(box) {
    const note = box.querySelector("[data-db-advice]");
    note?.querySelector("[data-set-up]").addEventListener("click", () => { document.querySelectorAll("#z9-cmdb-window,#z9-itam-window").forEach((w) => w.remove()); setUp(); });
    note?.querySelector("[data-close]").addEventListener("click", () => { try { localStorage.setItem(KEY, "1"); } catch (_) { /* until the next drawing */ } note.remove(); });
  }

  window.Z9DatabaseAdvice = { ask, html, bind };
})();
