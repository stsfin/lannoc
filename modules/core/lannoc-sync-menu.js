/* Z9 Control Center — The Sync menu lists an integration once it is set up in Settings. */
(() => {
  "use strict";

  const { onSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  onSettings((res) => {
    const show = {
      "btn-asus-sync": res.asus?.configured,
      "btn-sagemcom-toolbar-sync": res.sagemcom?.configured,
      "btn-dirigera-toolbar-sync": res.dirigera?.configured,
      "btn-hue-toolbar-sync": res.hue?.configured,
      "btn-ha-toolbar-sync": res.homeAssistant?.configured,
    };
    for (const [id, on] of Object.entries(show)) {
      const b = byId(id);
      if (b && on !== undefined) b.classList.toggle("hidden", !on);
    }
  });
})();
