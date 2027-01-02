/* Z9 Control Center — Who else has Z9 open, and the message of the server that somebody saved the map. */
(() => {
  "use strict";

  const { t, authHeaders, fetchJson } = window.Z9Core;

  const _clientId = "c_" + Math.random().toString(36).slice(2, 10);

  let last = null; // what the pill shows

  function renderPresencePill(count, users) {
    last = [count, users];
    const bar = document.querySelector(".topbar-actions");
    if (!bar) return;
    let pill = document.getElementById("v35-presence-pill");
    if (!pill) {
      pill = document.createElement("span");
      pill.id = "v35-presence-pill";
      pill.className = "badge";
      pill.style.cursor = "default";
      bar.prepend(pill);
    }
    pill.textContent = `👥 ${count} ${t("siteAgentOnlineLbl", "online")}`;
    const who = (u) => u.displayName || u.username || (u.admin ? t("presenceAdmin", "Administrator") : t("presenceGuest", "Guest"));
    const where = (u) => document.getElementById(`tab-${u.tab}`)?.textContent.trim() || u.tab;
    pill.title = (users || []).map((u) => `${who(u)} (${where(u)})`).join("\n");
  }

  const notForThem = () => Boolean(window.Z9PageRights?.().only); // the server refuses both to somebody with nothing but the CMDB, ITAM or passwords

  async function heartbeatPresence() {
    if (notForThem()) return;
    try {
      const tab = document.querySelector(".tab-btn.active")?.id?.replace("tab-", "") || "map";
      const j = await fetchJson(`/api/v35/presence?clientId=${encodeURIComponent(_clientId)}&tab=${encodeURIComponent(tab)}`, {
        headers: authHeaders(),
      });
      renderPresencePill(j.count || 1, j.users || []);
    } catch (_) {}
  }

  // A browser has six connections to a server for all its tabs together: a hidden tab gives its own back.
  let events = null, again = 0;
  function listen() {
    clearTimeout(again);
    events?.close();
    events = null;
    if (document.hidden || notForThem() || typeof EventSource === "undefined") return;
    const es = events = new EventSource("/api/v35/events");
    es.addEventListener("topology_updated", () => window.Z9App?.loadNewerMap?.());  // does nothing when this page has that version
    es.onerror = () => {
      es.close();
      if (events === es) again = setTimeout(listen, 6000);
    };
  }

  function boot() {
    heartbeatPresence();
    setInterval(heartbeatPresence, 15000);
    listen();
    document.addEventListener("visibilitychange", listen);
    window.addEventListener("z9:page-rights", listen);
    window.addEventListener("z9:langchange", () => { if (last) renderPresencePill(...last); });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
