/* Z9 Control Center — Who else has Z9 open, and the message of the server that somebody saved the map. */
(() => {
  "use strict";

  const { t, authHeaders, fetchJson } = window.LanMapCore;

  const _clientId = "c_" + Math.random().toString(36).slice(2, 10);

  function renderPresencePill(count, users) {
    const bar = document.querySelector(".topbar-right") || document.getElementById("btn-auth-lock")?.parentElement;
    if (!bar) return;
    let pill = document.getElementById("v35-presence-pill");
    if (!pill) {
      pill = document.createElement("span");
      pill.id = "v35-presence-pill";
      pill.className = "badge";
      pill.style.cursor = "default";
      bar.prepend(pill);
    }
    pill.textContent = `👥 ${count} ${t("v35OnlineLbl", "online")}`;
    const who = (u) => u.displayName || u.username || (u.admin ? t("presenceAdmin", "Administrator") : t("presenceGuest", "Guest"));
    const where = (u) => document.getElementById(`tab-${u.tab}`)?.textContent.trim() || u.tab;
    pill.title = (users || []).map((u) => `${who(u)} (${where(u)})`).join("\n");
  }

  async function heartbeatPresence() {
    try {
      const tab = document.querySelector(".tab-btn.active")?.id?.replace("tab-", "") || "map";
      const j = await fetchJson(`/api/v35/presence?clientId=${encodeURIComponent(_clientId)}&tab=${encodeURIComponent(tab)}`, {
        headers: authHeaders(),
      });
      renderPresencePill(j.count || 1, j.users || []);
    } catch (_) {}
  }

  function startSseSync() {
    if (typeof EventSource === "undefined") return;
    try {
      const es = new EventSource("/api/v35/events");
      es.addEventListener("topology_updated", () => window.LanMapApp?.loadNewerMap?.());  // does nothing when this page has that version
      es.onerror = () => {
        try { es.close(); } catch (_) {}
        setTimeout(startSseSync, 6000);
      };
    } catch (_) {}
  }

  function boot() {
    heartbeatPresence();
    setInterval(heartbeatPresence, 15000);
    startSseSync();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
