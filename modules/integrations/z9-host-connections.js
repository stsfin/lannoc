/* Z9 Control Center — The settings cards of PrusaLink, TrueNAS and Windows Server, and the switch of the internet monitor. */
(() => {
  "use strict";

  const { t, esc, errorFrom, serverText, showBoxMsg, cardButton, clearButton, fieldLabel, fillFields, onSettings, saveSettings, statusBadge } = window.Z9Core;
  const byId = (id) => document.getElementById(id);

  onSettings((res) => {
    const integ = res.integrations || {};
    fillFields({
      "set-wan-monitor": res.wanMonitorEnabled ?? true,
      "set-prusa-enabled": integ.prusaEnabled, "set-prusa-host": integ.prusaHost, "set-prusa-key": "",
      "set-truenas-enabled": integ.truenasEnabled, "set-truenas-host": integ.truenasHost, "set-truenas-key": "",
      "set-windows-enabled": integ.windowsEnabled, "set-win-host": integ.windowsHost, "set-win-port": integ.windowsPort || 22,
      "set-win-user": integ.windowsUser, "set-win-pass": "",
    });
    const prusaKeyEl = byId("set-prusa-key");
    const prusaHintEl = byId("set-prusa-key-hint");
    const clearPrusaBtn = byId("btn-clear-prusa-key");

    const hasPrusaKey = Boolean(integ.hasPrusaApiKey);
    if (prusaKeyEl) {
      prusaKeyEl.placeholder = hasPrusaKey
        ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)")
        : t("ui.prusaKeyPh", "Optional PrusaLink X-Api-Key");
    }
    if (prusaHintEl) {
      prusaHintEl.textContent = hasPrusaKey
        ? t("ui.prusaKeySaved", "PrusaLink API key saved on server (leave blank to keep existing).")
        : t("ui.noPrusaKey", "No PrusaLink API key saved yet.");
    }
    if (clearPrusaBtn) clearPrusaBtn.disabled = !hasPrusaKey;

    const tnKeyEl = byId("set-truenas-key");
    const tnHintEl = byId("set-truenas-key-hint");
    const clearTnBtn = byId("btn-clear-truenas-key");

    const hasTnKey = Boolean(integ.hasTruenasApiKey);
    if (tnKeyEl) {
      tnKeyEl.placeholder = hasTnKey
        ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)")
        : t("ui.truenasKeyPh", "TrueNAS API Bearer token");
    }
    if (tnHintEl) {
      tnHintEl.textContent = hasTnKey
        ? t("ui.truenasKeySaved", "TrueNAS API token saved on server (leave blank to keep existing).")
        : t("ui.noTruenasKey", "No TrueNAS API token saved yet.");
    }
    if (clearTnBtn) clearTnBtn.disabled = !hasTnKey;

    const winPassEl = byId("set-win-pass");
    const winHintEl = byId("set-win-pass-hint");
    const hasWinPass = Boolean(integ.hasWindowsPass);
    if (winPassEl) {
      winPassEl.placeholder = hasWinPass ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)") : t("ui.winSshPassPh", "Windows SSH password");
    }
    if (winHintEl) {
      winHintEl.textContent = hasWinPass ? t("ui.winPassSaved", "Windows password saved on server (leave blank to keep).") : t("ui.noWinPass", "No Windows password saved yet.");
    }
    renderExtraWindowsRows(Array.isArray(integ.windowsServers) ? integ.windowsServers : []);

    statusBadge("set-prusa-badge", Boolean(integ.prusaEnabled), Boolean(integ.prusaHost));
    statusBadge("set-truenas-badge", Boolean(integ.truenasEnabled), Boolean(integ.truenasHost));
    statusBadge("set-windows-badge", Boolean(integ.windowsEnabled), Boolean(integ.windowsHost || (Array.isArray(integ.windowsServers) && integ.windowsServers.length)));
  });

  function appendExtraWinRow(item = {}) {
    const listEl = byId("win-extra-servers-list");
    if (!listEl) return;
    const row = document.createElement("div");
    row.className = "win-extra-row";
    row.style.cssText = "display:grid;grid-template-columns:1.4fr 80px 1fr 1fr auto;gap:8px;align-items:center;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--surface)";
    row.innerHTML = `
      <input type="text" class="win-ex-host" placeholder="${esc(t("ui.winExHostPh", "Host / IP (e.g. 192.168.0.51)"))}" value="${esc(item.host || "")}" autocomplete="off" />
      <input type="number" class="win-ex-port" min="1" max="65535" value="${Number(item.port || 22)}" title="${esc(t("ui.winExPortTitle", "SSH / Exporter Port"))}" />
      <input type="text" class="win-ex-user" placeholder="${esc(t("ui.winExUserPh", "Username"))}" value="${esc(item.user || "")}" autocomplete="off" />
      <input type="password" class="win-ex-pass" placeholder="${esc(item.hasPass ? t("ui.winExPassSavedPh", "•••• (saved)") : t("ui.winExPassPh", "Password"))}" autocomplete="new-password" />
      <button type="button" class="btn danger xs win-ex-del" title="${esc(t("ui.winExRemoveTitle", "Remove server"))}">✕</button>
    `;
    row.querySelector(".win-ex-del")?.addEventListener("click", () => row.remove());
    listEl.appendChild(row);
  }

  const extraRowsText = () => JSON.stringify([...document.querySelectorAll("#win-extra-servers-list input")].map((el) => el.value));

  let extraRowsGiven = null; // the rows as they were drawn or saved; changed ones are not drawn over

  function renderExtraWindowsRows(items) {
    const listEl = byId("win-extra-servers-list");
    if (!listEl || (extraRowsGiven !== null && extraRowsText() !== extraRowsGiven)) return;
    listEl.innerHTML = "";
    for (const item of (items || [])) {
      if (item && typeof item === "object") appendExtraWinRow(item);
    }
    extraRowsGiven = extraRowsText();
  }

  function readExtraWindowsRows() {
    const listEl = byId("win-extra-servers-list");
    if (!listEl) return [];
    const out = [];
    listEl.querySelectorAll(".win-extra-row").forEach(row => {
      const host = (row.querySelector(".win-ex-host")?.value || "").trim();
      if (!host) return;
      const port = Math.max(1, Math.min(65535, parseInt(row.querySelector(".win-ex-port")?.value || "22", 10) || 22));
      const user = (row.querySelector(".win-ex-user")?.value || "").trim();
      const pass = (row.querySelector(".win-ex-pass")?.value || "").trim();
      out.push({ host, port, user, pass });
    });
    return out;
  }

  // Each card saves what it shows and nothing else.
  const text = (id) => (byId(id)?.value || "").trim();
  const on = (id) => Boolean(byId(id)?.checked);
  const secret = (key, id) => (text(id) ? { [key]: text(id) } : {});
  const saveButton = (id, msgId, cardId, read, okKey, okText) => cardButton(id, msgId, async () => {
    await saveSettings(cardId, read());
    showBoxMsg(msgId, "ok", serverText(okKey, okText));
  });
  saveButton("btn-save-integrations", "set-integrations-msg", "settings-wan-wallboard-card", () => ({ wanMonitorEnabled: on("set-wan-monitor") }), "commonSavedTick", "✓ Saved.");
  saveButton("btn-save-prusa", "set-prusa-msg", "settings-prusa-card", () => ({ integrations: {
    prusaEnabled: on("set-prusa-enabled"), prusaHost: text("set-prusa-host"), ...secret("prusaApiKey", "set-prusa-key"),
  } }), "prusaSaved", "✓ PrusaLink settings saved.");
  saveButton("btn-save-truenas", "set-truenas-msg", "settings-truenas-card", () => ({ integrations: {
    truenasEnabled: on("set-truenas-enabled"), truenasHost: text("set-truenas-host"), ...secret("truenasApiKey", "set-truenas-key"),
  } }), "truenasSaved", "✓ TrueNAS settings saved.");
  cardButton("btn-save-win", "set-win-msg", async () => {
    const before = extraRowsGiven;
    extraRowsGiven = extraRowsText();
    try {
      await saveSettings("settings-windows-card", { integrations: {
        windowsEnabled: on("set-windows-enabled"), windowsHost: text("set-win-host"), windowsPort: Number(text("set-win-port")) || 22,
        windowsUser: text("set-win-user"), windowsServers: readExtraWindowsRows(), ...secret("windowsPass", "set-win-pass"),
      } });
    } catch (err) { extraRowsGiven = before; throw err; }
    showBoxMsg("set-win-msg", "ok", serverText("windowsSaved", "✓ Windows Server settings saved."));
  });
  clearButton("btn-clear-prusa-key", "set-prusa-msg", () => fieldLabel("set-prusa-key"), { integrations: { clearPrusaApiKey: true } });
  clearButton("btn-clear-truenas-key", "set-truenas-msg", () => fieldLabel("set-truenas-key"), { integrations: { clearTruenasApiKey: true } });

  byId("btn-win-add-extra")?.addEventListener("click", () => appendExtraWinRow({ port: 22 }));

  async function testIntegrationConn(kind, triggerBtn) {
    const msgId = kind === "prusa" ? "set-prusa-msg" : (kind === "truenas" ? "set-truenas-msg" : "set-win-msg");
    const host = (byId(kind === "prusa" ? "set-prusa-host" : (kind === "truenas" ? "set-truenas-host" : "set-win-host"))?.value || "").trim();
    const apiKey = (byId(kind === "prusa" ? "set-prusa-key" : (kind === "truenas" ? "set-truenas-key" : "set-win-pass"))?.value || "").trim();
    const port = kind === "windows" ? (parseInt(byId("set-win-port")?.value || "22", 10) || 22) : undefined;
    const user = kind === "windows" ? (byId("set-win-user")?.value || "").trim() : undefined;
    const prev = triggerBtn ? [...triggerBtn.childNodes] : [];
    if (triggerBtn) { triggerBtn.disabled = true; triggerBtn.textContent = t("ui.testingBtn", "⏳ Testing…"); }
    showBoxMsg(msgId, "", "");
    try {
      const resp = await fetch("/api/integrations/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind, host, apiKey, port, user })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
      showBoxMsg(msgId, "ok", `✓ ${serverText(res.message_key, res.message, res.message_params)}`);
    } catch (err) {
      const rawErr = String(err?.message || "");
      const errTxt = /failed to fetch/i.test(rawErr)
        ? t("ui.failedToFetch", rawErr)
        : rawErr;
      showBoxMsg(msgId, "err", `⚠ ${errTxt}`);
    } finally {
      if (triggerBtn && triggerBtn.isConnected) {
        triggerBtn.disabled = false;
        triggerBtn.replaceChildren(...prev);
      }
    }
  }
  // An address typed into an empty card switches the card on.
  for (const [host, box] of [["set-prusa-host", "set-prusa-enabled"], ["set-truenas-host", "set-truenas-enabled"], ["set-win-host", "set-windows-enabled"]]) {
    byId(host)?.addEventListener("focus", (e) => { e.target.dataset.wasEmpty = e.target.value.trim() ? "" : "1"; });
    byId(host)?.addEventListener("input", (e) => { if (e.target.dataset.wasEmpty && e.target.value.trim() && byId(box)) byId(box).checked = true; });
  }
  byId("btn-test-prusalink")?.addEventListener("click", (e) => testIntegrationConn("prusa", e.currentTarget));
  byId("btn-test-truenas")?.addEventListener("click", (e) => testIntegrationConn("truenas", e.currentTarget));
  byId("btn-test-windows")?.addEventListener("click", (e) => testIntegrationConn("windows", e.currentTarget));

  byId("btn-win-help")?.addEventListener("click", () => byId("win-help-modal")?.classList.add("open"));
  byId("btn-close-win-help")?.addEventListener("click", () => byId("win-help-modal")?.classList.remove("open"));

  window.addEventListener("keydown", (e) => { if (e.key === "Escape") byId("win-help-modal")?.classList.remove("open"); });
})();
