/* Z9 Control Center — HP iLO and Dell iDRAC: the settings card, the test and the sync. */
(() => {
  "use strict";

  const { serverText, fillFields, onSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  const card = window.LanMapIntegrationCard;

  onSettings((res) => {
    const il = res?.ilo;
    if (il) {
      fillFields({
        "set-ilo-enabled": il.enabled, "set-ilo-host": il.host, "set-ilo-port": il.port || 443, "set-ilo-user": il.user || "Administrator",
        "set-ilo-pass": "", "set-ilo-verify-ssl": il.verifySsl, "set-ilo-autoscan": il.autoSyncOnScan,
      });
      if (byId("btn-ilo-clear-pw")) byId("btn-ilo-clear-pw").disabled = !il.hasPassword;
    }
    card.badge("set-ilo-badge", il, il?.health);
  });

  card.setup({
    id: "ilo", section: "ilo", card: "settings-ilo-card", name: "HP iLO", api: "/api/ilo", secrets: ["set-ilo-pass"], clearBtn: "btn-ilo-clear-pw", clear: "clearPassword",
    savedKey: "iloSaved", savedText: "HP iLO settings saved.",
    read: () => {
      const out = {
        enabled: Boolean(byId("set-ilo-enabled")?.checked),
        host: (byId("set-ilo-host")?.value || "").trim(),
        port: Number(byId("set-ilo-port")?.value || 443) || 443,
        user: (byId("set-ilo-user")?.value || "Administrator").trim() || "Administrator",
        verifySsl: Boolean(byId("set-ilo-verify-ssl")?.checked),
        autoSyncOnScan: Boolean(byId("set-ilo-autoscan")?.checked),
      };
      const pw = byId("set-ilo-pass")?.value || "";
      if (pw) out.password = pw;
      return out;
    },
    tested: (res) => `${serverText("connectedLabel", "Connected")}: ${[res.model, res.iloVersion, res.powerState, res.health, res.powerWatts != null ? `${res.powerWatts} W` : ""].filter(Boolean).join(" · ")}`,
    synced: (res) => {
      const sn = res.snapshot || {};
      return `${serverText("swosSyncedWord", "Synced")}: ${[sn.model, sn.health, sn.inletTempC != null ? `${serverText("inletWord", "Inlet")} ${sn.inletTempC} °C` : "", sn.powerWatts != null ? `${sn.powerWatts} W` : ""].filter(Boolean).join(" · ")}${card.importedText(res)}`;
    },
  });
})();
