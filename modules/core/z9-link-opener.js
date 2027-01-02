/* Z9 Control Center — Addresses that open one thing, such as /?ticket=12 or /?item=DEV-1A2B3C4D: after the sign-in, if one is needed. */
(() => {
  "use strict";

  // param: the name in the address. open(wanted): opens it, and returns false while the server still refuses.
  // Returns whether the page was opened with such an address.
  function open(param, show) {
    const { fetchJson, authHeaders } = window.Z9Core;
    const key = `z9_open_${param}`; // a sign-in loads the page anew, and single sign-on comes back without the address
    let wanted = new URLSearchParams(location.search).get(param) || "";
    try {
      if (wanted) {
        sessionStorage.setItem(key, wanted);
        history.replaceState(null, "", location.pathname); // loading the page again later is not to open it again
      } else wanted = sessionStorage.getItem(key) || "";
    } catch (_) { /* no storage: it works without a sign-in only */ }

    async function attempt() {
      const door = await fetchJson("/api/v37/security/require-login", { headers: authHeaders() }).catch(() => null);
      if (!door || (door.requireLogin && !door.authenticated)) return false; // a locked page has a session, but shows nothing yet
      if (!(await show(wanted))) return false;
      try { sessionStorage.removeItem(key); } catch (_) { /* nothing was kept */ }
      return true;
    }
    // Without a sign-in the server refuses. Then it waits until there is another one.
    async function start() {
      const token = window.Z9Page.getAuthToken();
      if (await attempt()) return;
      const timer = setInterval(() => { if (window.Z9Page.getAuthToken() !== token) { clearInterval(timer); start(); } }, 1000);
    }
    if (wanted) window.addEventListener("load", () => setTimeout(start, 500));
    return Boolean(wanted);
  }

  window.Z9LinkOpener = { open };
})();
