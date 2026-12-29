/* Z9 Control Center — Support with a PIN, for a Windows computer without an agent: the technician types the PIN that the user reads from
 * the page /sos (z9_sos.py). */
(() => {
  "use strict";

  const { t, toast, fetchJson, rmmHeaders } = window.Z9Core;

  async function open() {
    try {
      const cfg = await fetchJson("/api/v56/rmm-agent/sos/config", { headers: rmmHeaders() });
      if (!cfg.enabled) { toast(t("sosErrOff", "Support with a PIN is turned off in the settings."), "err"); return; }
    } catch (e) { toast(e.message, "err"); return; }
    const pin = await window.Z9UI.prompt(t("sosAskPin", "The user opens {url} and reads a PIN of 6 digits to you. Type it here:", { url: `${location.origin}/sos` }), "", { title: t("sosBtn", "Support with a PIN") });
    if (!pin) return;
    await window.Z9Features.load("desktop");
    window.Z9RemoteDesktop.open({ sos: pin, hostname: "PIN", os: "windows" });
  }

  window.Z9Sos = { open };
})();
