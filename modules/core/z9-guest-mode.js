/* Z9 Control Center — The page that a guest link opens (?guest=…): it shows the map and changes nothing. */
(() => {
  "use strict";

  const { t, fetchJson } = window.Z9Core;

  function showBanner(text) {
    const banner = document.createElement("div");
    banner.className = "nocp-ro-banner";
    banner.textContent = text;
    document.body.appendChild(banner);
  }

  // The page of a guest: nothing on it can be changed. The server refuses changes too, whatever the page shows.
  async function initGuestMode() {
    const guest = new URLSearchParams(window.location.search).get("guest");
    if (!guest) return;
    window.Z9ViewLock.setViewReadOnly();
    document.body.classList.add("nocp-readonly");
    let valid = true;
    try { valid = (await fetchJson(`/api/noc/guest/check?guest=${encodeURIComponent(guest)}`)).readOnly !== false; } catch (_) {}
    showBanner(valid ? t("readOnlyGuestBanner", "Read-Only Guest Mode — editing, credentials, and control actions are disabled")
      : t("guestLinkOver", "This guest link has ended or was revoked. Ask for a new one."));
  }
  window.addEventListener("DOMContentLoaded", initGuestMode);

  window.Z9Help.registerTopic("guest", "guestHelpTGuest", "Read-only view", [["guestHelpGuest1", "You opened a read-only link: you can look at the map, its history and the racks, but you cannot change anything."], ["guestHelpGuest2", "Ask whoever runs this Z9 Control Center for an account or the Admin PIN if you need to make changes."]]);
})();
