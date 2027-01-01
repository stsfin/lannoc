/* Z9 Control Center — The version at the top of the page, as the server says it. A test version has its own look. */
(() => {
  "use strict";

  const { fetchJson } = window.Z9Core;

  async function updateDevVersionBadge() {
    try {
      const h = await fetchJson("/api/ping");
      const branch = String(h.buildBranch || "").trim();
      const sha = String(h.buildSha || "").trim();
      const ver = String(h.version || "").trim();
      if (!ver) return;
      const isDev = branch === "dev" || (branch && branch !== "main" && branch !== "master" && !/^v?\d+\.\d+/.test(branch) && branch !== "HEAD");
      const badge = document.getElementById("app-version-badge");
      if (badge && !isDev) badge.textContent = `v${ver}`;
      if (badge && isDev) {
        badge.textContent = sha ? `v${ver} ${branch} · ${sha}` : `v${ver} ${branch}`;
        badge.title = `Z9 Control Center v${ver} (${branch}${sha ? ` @ ${sha}` : ""})`;
        badge.style.borderColor = "var(--amber, #f59e0b)";
        badge.style.color = "var(--amber)";
        badge.style.background = "rgba(217, 119, 6, 0.14)";
        badge.style.fontWeight = "700";
        badge.style.opacity = "1";
      }
    } catch (_) {}
  }

  function boot() {
    updateDevVersionBadge();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
