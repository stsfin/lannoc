/* Z9 Control Center — The button in the header of the Audit page that loads and opens the window "Enterprise Ops". */
(() => {
  "use strict";

  const { t, esc, ico, press } = window.Z9Core;

  // modules/core/z9-card-visibility.js draws the header.
  window.addEventListener("z9:audit-header", (ev) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "v60-ent-open-btn";
    btn.className = "btn xs primary";
    btn.innerHTML = `${ico("search", 12)} ${esc(t("opsAuditBtn", "Ask / Wiki / Storm"))}`;
    press(btn, async () => {
      await window.Z9Features.load("ops");
      window.Z9OpsWindow.open();
    });
    ev.detail.prepend(btn);
  });
})();
