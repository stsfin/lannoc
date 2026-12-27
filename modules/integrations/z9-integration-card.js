/* Z9 Control Center — What the settings cards of iLO, Nebula, Aruba Central, SNMP and Homey share: save, test, sync, and adding found devices to the map. */
(() => {
  "use strict";

  const { t, serverText, showBoxMsg, askServer, problemsText, cardButton, clearButton, fieldLabel, refreshSettings, saveSettings } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  // Off, connected, failing (the reason as a tooltip) or just set up
  function badge(id, s, details, ready = "") {
    const b = byId(id);
    if (!b || !s) return;
    const failing = s.enabled && !s.connected && s.lastError;
    b.className = `badge${!s.enabled || !(s.configured || s.connected || ready) ? "" : failing ? " err" : " ok"}`;
    b.title = failing ? (s.lastProblems?.length ? problemsText(s.lastProblems) : s.lastError) : "";
    b.textContent = !s.enabled ? t("disabledLabel", "Disabled")
      : failing ? t("errorLabel", "Error")
        : ready || (s.connected ? `${t("connectedLabel", "Connected")}${details ? ` (${details})` : ""}`
          : s.configured ? t("configuredLabel", "Configured") : t("notConfiguredLabel", "Not Configured"));
  }

  const importedText = (res) => (res.imported ? ` · ${serverText("cliImported", "{n} imported", { n: res.imported })}` : "");
  const errorsText = (res) => (res.errorList?.length
    ? ` · ${res.errorList.length} ${serverText("snmpErrorsSuffix", "error(s)")}: ${problemsText(res.errorList)}` : "");
  const showOnMap = (res) => { if (res.topology && window.LanMapApp?.applyLiveTopology) window.LanMapApp.applyLiveTopology(res.topology); };
  const importPrompt = (msgElId, res, onImport) => {
    const el = byId(msgElId);
    const n = Number(res.unmatched || 0);
    if (!el || n <= 0) return;
    const wrap = document.createElement("div");
    wrap.style.cssText = "margin-top:8px;display:flex;flex-wrap:wrap;align-items:center;gap:8px";
    const sp = document.createElement("span");
    sp.textContent = serverText("genericImportPrompt", "{n} device(s) are not on your map yet. Import them now?", { n });
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn xs primary";
    btn.textContent = serverText("nebulaImportBtn", "Import {n} device(s)", { n });
    window.LanMapCore.press(btn, onImport);
    wrap.append(sp, btn);
    el.appendChild(wrap);
    if (res.unmatchedSample?.length) {
      const ul = document.createElement("div");
      ul.className = "hint";
      ul.style.cssText = "margin-top:6px;font-size:11px;line-height:1.5;white-space:pre-line";
      ul.textContent = res.unmatchedSample.map((s) => `• ${s.name || s.model || "?"}${s.model && s.name ? ` (${s.model})` : ""}${s.mac ? ` · ${s.mac}` : ""}${s.ip ? ` · ${s.ip}` : ""}`).join("\n");
      el.appendChild(ul);
    }
  };
  // The buttons that iLO, Nebula and Aruba Central share: save, clear the saved secret, test and sync.
  const setup = ({ id, card, section, name, api, secrets, clearBtn, clear, savedKey, savedText, read, tested, synced }) => {
    const msgId = `set-${id}-msg`;
    const show = (kind, text) => showBoxMsg(msgId, kind, text);
    cardButton(`btn-${id}-save`, msgId, async () => {
      await saveSettings(card, { [section]: read() });
      show("ok", serverText(savedKey, savedText));
    });
    clearButton(clearBtn, msgId, () => `${name} · ${fieldLabel(secrets[0])}`, { [section]: { [clear]: true } });
    cardButton(`btn-${id}-test`, msgId, async () => show("ok", tested(await askServer(`${api}/test`, { [section]: read() }))), ["testingBtn", "⏳ Testing…"]);
    const sync = async (importUnmatched = false) => {
      show("info", serverText("syncingBtn", "⏳ Syncing..."));
      try {
        const res = await askServer(`${api}/sync`, { importUnmatched });
        showOnMap(res);
        show("ok", synced(res));
        importPrompt(msgId, res, () => sync(true));
      } finally { refreshSettings().catch(() => {}); }
    };
    cardButton(`btn-${id}-sync`, msgId, () => sync());
  };

  window.LanMapIntegrationCard = { badge, importedText, errorsText, showOnMap, setup };
})();
