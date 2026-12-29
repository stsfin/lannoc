/* Z9 Control Center — Support with a PIN, for a Windows computer or a Mac without an agent: the technician types the PIN that the user
 * reads from the page /sos (z9_sos.py). macOS blocks the program until the user allows it, so the technician gets the steps to read out. */
(() => {
  "use strict";

  const { t, esc, toast, fetchJson, postJson, rmmHeaders } = window.Z9Core;
  const look = (pin) => postJson("/api/v56/rmm-agent/sos/look", { pin });

  // Until the program runs on the Mac. False when the technician closes the window or the PIN is no longer valid.
  function helpMac(pin) {
    const steps = [
      t("sosMac1", "Open the downloaded file, then “Z9 Support”. Nothing is installed."),
      t("sosMac2", "macOS blocks it the first time. Close that message, and do not move the program to the Trash."),
      t("rdNoPicGuide1", "Open the Apple menu > System Settings > Privacy & Security (on macOS 12 and older: System Preferences > Security & Privacy > Privacy)."),
      t("sosMac3", "Scroll down to “Z9 Support”, click “Open Anyway” and confirm with the password of the Mac."),
    ];
    return new Promise((done) => {
      let open = true;
      const id = window.Z9UI.openModal({
        title: t("rdNoPicGuideTitle", "The Mac user has to allow Z9 Control Center once"), icon: "shield",
        content: `<div style="margin-bottom:8px">${esc(t("sosMacHelp", "Talk the user through these steps, for example on the phone. It goes on by itself once the program is running."))}</div>
          <ol style="margin:0 0 0 18px;padding:0;line-height:1.55">${steps.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>`,
        closeOnBackdrop: false,
        onClose: () => { open = false; done(false); },
      });
      (async () => {
        while (open) {
          await new Promise((r) => setTimeout(r, 3000));
          if (!open) return;
          try {
            if ((await look(pin)).ready) done(true);
            else continue;
          } catch (e) {
            if (!e.status) continue; // the connection was gone for a moment
            toast(e.message, "err");
          }
          window.Z9UI.closeModal(id);
        }
      })();
    });
  }

  async function open() {
    try {
      const cfg = await fetchJson("/api/v56/rmm-agent/sos/config", { headers: rmmHeaders() });
      if (!cfg.enabled) { toast(t("sosErrOff", "Support with a PIN is turned off in the settings."), "err"); return; }
    } catch (e) { toast(e.message, "err"); return; }
    const pin = await window.Z9UI.prompt(t("sosAskPin", "The user opens {url} and reads a PIN of 6 digits to you. Type it here:", { url: `${location.origin}/sos` }), "", { title: t("sosBtn", "Support with a PIN") });
    if (!pin) return;
    let os = "";
    try {
      const found = await look(pin);
      os = found.os;
      if (!found.ready && !(await helpMac(pin))) return;
    } catch (e) { toast(e.message, "err"); return; }
    await window.Z9Features.load("desktop");
    window.Z9RemoteDesktop.open({ sos: pin, hostname: "PIN", os });
  }

  window.Z9Sos = { open };
})();
