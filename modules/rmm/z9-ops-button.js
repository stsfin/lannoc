/* Z9 Control Center — The button in the header of the Audit page that loads and opens the window "Enterprise Ops". */
(() => {
  "use strict";

  const { t, esc, ico, press } = window.LanMapCore;

  // modules/core/z9-card-visibility.js draws the header.
  window.addEventListener("lanmap:audit-header", (ev) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "v60-ent-open-btn";
    btn.className = "btn xs primary";
    btn.innerHTML = `${ico("search", 12)} ${esc(t("v60AuditBtn", "Ask / Wiki / Storm"))}`;
    press(btn, async () => {
      await window.LanMapFeatures.load("ops");
      window.LanMapOpsWindow.open();
    });
    ev.detail.prepend(btn);
  });
})();
