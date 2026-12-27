/* Z9 Control Center — How many backups of the map to keep, in the settings card of the backups. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, redrawCard } = window.LanMapCore;

  let fillMaxBackups = () => {};

  function mountBackupRetentionControl() {
    const list = document.getElementById("backups-list");
    if (!list || document.getElementById("v28-backup-retention-row")) return;
    const row = document.createElement("div");
    row.id = "v28-backup-retention-row";
    row.className = "v24-row";
    row.style.marginTop = "10px";
    row.innerHTML = `
      <label for="v28-max-backups" style="font-size:12px;font-weight:600">🗄 ${esc(t("v28MaxBackupsLbl", "Max Auto-Backups to Keep"))}</label>
      <input id="v28-max-backups" type="number" min="3" max="100" value="10" style="width:72px" />
      <button type="button" class="btn xs primary" id="v28-save-max-backups" disabled>💾 ${esc(t("v24SaveBtn", "Save"))}</button>
      <span class="hint" id="v28-max-backups-msg"></span>
    `;
    list.before(row);

    fillMaxBackups = () => fetchJson("/api/settings").then((s) => {
      if (s.maxBackups) row.querySelector("#v28-max-backups").value = s.maxBackups;
      row.querySelector("#v28-save-max-backups").disabled = false;
    }).catch((e) => { row.querySelector("#v28-max-backups-msg").textContent = `⚠ ${e.message}`; });
    fillMaxBackups();

    row.querySelector("#v28-save-max-backups")?.addEventListener("click", async () => {
      const msg = row.querySelector("#v28-max-backups-msg");
      const val = Math.max(3, Math.min(100, Number(row.querySelector("#v28-max-backups")?.value) || 10));
      try {
        await fetchJson("/api/settings", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ maxBackups: val }),
        });
        row.querySelector("#v28-max-backups").value = val;
        if (msg) msg.textContent = t("v24SavedOk", "✓ Saved.");
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message}`;
      }
    });
  }

  function boot() {
    mountBackupRetentionControl();
    window.addEventListener("lanmap:signed-in", () => fillMaxBackups());
    window.addEventListener("lanmap:langchange", () => redrawCard("v28-backup-retention-row", mountBackupRetentionControl));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 220));
  else setTimeout(boot, 220);
})();
