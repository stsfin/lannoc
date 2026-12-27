/* Z9 Control Center — The sign-in of this page: its token, requests that carry it, and whether the page is read-only. */
(() => {
  "use strict";

  const AUTH_TOKEN_KEY = "lanmap_auth_token_v1";
  let authToken = "";
  try { authToken = sessionStorage.getItem(AUTH_TOKEN_KEY) || ""; } catch {}

  function getAuthToken() {
    if (authToken) return authToken;
    try {
      return sessionStorage.getItem(AUTH_TOKEN_KEY) || localStorage.getItem("lanmap_admin_token_v1") || "";
    } catch { return ""; }
  }
  function setAuthToken(tok) {
    authToken = tok ? String(tok) : "";
    try {
      if (authToken) {
        sessionStorage.setItem(AUTH_TOKEN_KEY, authToken);
        localStorage.setItem("lanmap_admin_token_v1", authToken);
      } else {
        sessionStorage.removeItem(AUTH_TOKEN_KEY);
        localStorage.removeItem("lanmap_admin_token_v1");
      }
    } catch {}
  }
  function isReadOnly() {
    return window.LanMapViewLock.isReadOnly();
  }
  function authFetch(url, opts = {}) {
    const nextOpts = Object.assign({}, opts);
    const headers = new Headers(opts.headers || undefined);
    const tok = getAuthToken();
    if (tok && !headers.has("X-LanMap-Token")) {
      headers.set("X-LanMap-Token", tok);
    }
    // Read-only guest links (?guest=…): the server lets a guest read the map, history, racks and branding.
    try {
      const guest = new URLSearchParams(window.location.search).get("guest");
      if (guest && !headers.has("X-Guest-Token")) headers.set("X-Guest-Token", guest);
    } catch (_) {}
    nextOpts.headers = headers;
    return fetch(url, nextOpts);
  }

  function apiBase() {
    return location.protocol.startsWith("http") ? "" : "http://127.0.0.1:8765";
  }

  // The files of the map page hand their functions to each other here. Other features use window.LanMapApp.
  window.LanMapPage = { getAuthToken, setAuthToken, isReadOnly, authFetch, apiBase };
})();
