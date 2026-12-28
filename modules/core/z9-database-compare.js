/* Z9 Control Center — A window that compares PostgreSQL with the built-in SQLite, for whoever has to choose one. */
(() => {
  "use strict";

  const { t, esc, openModal } = window.Z9Core;

  const boxHtml = ({ border, back, color }, name, pros, cons) => `
    <div style="padding:12px;border:1px solid ${border};border-radius:10px;background:${back};font-size:12.5px;line-height:1.5">
      <div style="font-weight:700;margin-bottom:6px;color:${color}">${name}</div>
      <div><b>✅ ${esc(t("dbComparePros", "Pros"))}:</b> ${esc(pros)}</div>
      <div style="margin-top:4px"><b>⚠️ ${esc(t("dbCompareCons", "Cons"))}:</b> ${esc(cons)}</div>
    </div>`;

  function open() {
    const m = openModal("v43-db-compare-modal", `❓ ${esc(t("bizDbCmpTitle", "PostgreSQL vs. Bundled SQLite — Pros & Cons"))}`,
      boxHtml({ border: "#22c55e", back: "rgba(34,197,94,.07)", color: "var(--green)" }, `🐘 ${esc(t("bizDbBmOptPg", "PostgreSQL (External SQL — Recommended)"))}`,
        t("dbComparePgPros", "True multi-host / Docker / Kubernetes concurrency, high write throughput, accessible over the network, enterprise backups & replication, ideal for teams and production."),
        t("dbComparePgCons", "Requires running or hosting an external PostgreSQL server."))
      + boxHtml({ border: "#f59e0b", back: "rgba(245,158,11,.07)", color: "var(--amber)" }, `📦 ${esc(t("bizDbBmOptSqlite", "Bundled SQLite (Windows / RDS Fallback)"))}`,
        t("dbCompareSqPros", "Zero setup (bundled with Z9 Control Center), single database file, full RBAC, sessions, audit log, and optimistic locking on a single Windows or RDS host."),
        t("dbCompareSqCons", "Single-host file locking only (WAL mode is not safe over SMB/NFS network shares), lower concurrent write throughput, not intended for multi-node or high-availability deployments.")));
    m.style.zIndex = "10050"; // also over the setup wizard
  }

  window.Z9DatabaseCompare = { open };
})();
