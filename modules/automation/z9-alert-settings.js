/* Z9 Control Center — The alert settings: where alerts go, which events send one, the test and the digest. */
(() => {
  "use strict";

  const { t, postJson, serverText, showBoxMsg, askServer, cardButton, clearButton, fieldLabel, fillFields, onSettings, saveSettings, settings, statusBadge } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  function updateAlertPlaceholders(provider, alerts) {
    const urlEl = byId("set-alert-url");
    const chatEl = byId("set-alert-chatid");
    const tokEl = byId("set-alert-token");
    if (urlEl) {
      if (alerts?.hasWebhookUrl) {
        urlEl.placeholder = alerts.webhookMasked
          ? `${alerts.webhookMasked} (${t("ui.savedLeaveBlankShort", "saved — leave blank to keep")})`
          : t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)");
      } else {
        const ph = {
          discord: "https://discord.com/api/webhooks/...",
          slack: "https://hooks.slack.com/services/...",
          pushover: t("ui.pushoverUrlPh", "Not needed (enter App Token & User Key below)"),
          telegram: t("ui.telegramWebhookPh", "Optional (leave blank if using Bot Token + Chat ID)"),
          homeassistant: "https://homeassistant.local:8123/api/services/notify/notify",
          generic: "https://example.com/webhook"
        };
        urlEl.placeholder = ph[provider] || ph.generic;
      }
    }
    if (chatEl) {
      chatEl.placeholder = provider === "pushover"
        ? t("ui.pushoverUserPh", "Pushover User Key (e.g. uQiRzpo4DXghDmr9QzzfQu27cmVRsG)")
        : t("ui.telegramChatIdPh", "e.g. 123456789 (Telegram Chat ID)");
    }
    if (tokEl) {
      tokEl.placeholder = alerts?.hasAuthToken
        ? t("ui.savedLeaveBlankPh", "•••••••• (saved — leave blank to keep)")
        : (provider === "telegram"
            ? t("ui.telegramBotTokPh", "Telegram Bot Token (123456:ABC...)")
            : (provider === "pushover"
                ? t("ui.pushoverAppTokPh", "Pushover App Token (e.g. azGDORePK8gMaC0QOYAMyEEuzJnyUi)")
                : t("ui.optionalBearerPh", "Optional Bearer / Auth token")));
    }
  }

  onSettings((res) => {
    const alerts = res.alerts || {};
    fillFields({
      "set-alert-enabled": alerts.enabled,
      "set-alert-provider": alerts.provider || "discord",
      "set-alert-url": "",
      "set-alert-chatid": alerts.telegramChatId,
      "set-alert-token": "",
      "set-alert-newmac": alerts.onNewMac ?? true,
      "set-alert-critical": alerts.onCriticalOffline ?? true,
      "set-alert-wan": alerts.onWanDown ?? true,
      "set-alert-roam": alerts.onRoam,
      "set-alert-svc": alerts.onServiceDown ?? true,
      "set-alert-baseline": alerts.onBaselineDrift,
      "set-alert-cooldown": alerts.cooldownMinutes ?? 15,
      "set-alert-cert-days": alerts.certWarnDays ?? 14,
    });
    const provider = byId("set-alert-provider")?.value || "discord";
    const urlHintEl = byId("set-alert-url-hint");
    const clearUrlBtn = byId("btn-clear-alert-url");
    const tokHintEl = byId("set-alert-token-hint");
    const clearTokBtn = byId("btn-clear-alert-token");
    if (urlHintEl) {
      urlHintEl.textContent = alerts.hasWebhookUrl
        ? t("ui.webhookSavedHint", "Webhook URL saved ({masked} — leave blank to keep existing).").replace("{masked}", alerts.webhookMasked || "masked")
        : t("ui.noWebhookSaved", "No webhook URL saved yet.");
    }
    if (clearUrlBtn) clearUrlBtn.disabled = !alerts.hasWebhookUrl;
    if (tokHintEl) {
      tokHintEl.textContent = alerts.hasAuthToken
        ? t("ui.authTokenSavedHint", "Auth / Bot token saved on server (leave blank to keep existing).")
        : t("ui.noAuthTokenSaved", "No auth / bot token saved yet.");
    }
    if (clearTokBtn) clearTokBtn.disabled = !alerts.hasAuthToken;
    updateAlertPlaceholders(provider, alerts);
    if (res.alerts) statusBadge("set-alerts-badge", alerts.enabled, alerts.hasWebhookUrl || alerts.hasAuthToken);
  });

  function readAlertPayloadFromForm() {
    const provider = byId("set-alert-provider")?.value || "discord";
    const webhookUrl = (byId("set-alert-url")?.value || "").trim();
    const telegramChatId = (byId("set-alert-chatid")?.value || "").trim();
    const authToken = (byId("set-alert-token")?.value || "").trim();
    const cooldownRaw = parseInt(byId("set-alert-cooldown")?.value || "15", 10);
    const cooldownMinutes = Number.isFinite(cooldownRaw) ? Math.max(1, Math.min(1440, cooldownRaw)) : 15;
    const certWarnRaw = parseInt(byId("set-alert-cert-days")?.value || "14", 10);
    const certWarnDays = Number.isFinite(certWarnRaw) ? Math.max(1, Math.min(180, certWarnRaw)) : 14;

    const payload = {
      enabled: Boolean(byId("set-alert-enabled")?.checked),
      provider,
      telegramChatId,
      onNewMac: Boolean(byId("set-alert-newmac")?.checked),
      onCriticalOffline: Boolean(byId("set-alert-critical")?.checked),
      onWanDown: Boolean(byId("set-alert-wan")?.checked),
      onRoam: Boolean(byId("set-alert-roam")?.checked),
      onServiceDown: Boolean(byId("set-alert-svc")?.checked),
      onBaselineDrift: Boolean(byId("set-alert-baseline")?.checked),
      cooldownMinutes,
      certWarnDays
    };
    if (webhookUrl) payload.webhookUrl = webhookUrl;
    if (authToken) payload.authToken = authToken;
    return payload;
  }

  async function saveAlertSettings() {
    await saveSettings("settings-webhooks-card", { alerts: readAlertPayloadFromForm() });
    showBoxMsg("set-alerts-msg", "ok", serverText("alertsSaved", "✓ Webhook alert settings saved."));
  }

  async function testAlertSettings() {
    await askServer("/api/alerts/test", { alerts: readAlertPayloadFromForm() });
    showBoxMsg("set-alerts-msg", "ok", `✓ ${serverText("v43PushTestSent", "Test alert sent")}`);
  }

  async function sendDigest() {
    const btn = byId("btn-send-digest");
    if (btn) btn.disabled = true;
    try {
      const d = (await postJson("/api/alerts/digest", {})).digest;
      const list = (items) => items.slice(0, 8).join(", ") + (items.length > 8 ? ` +${items.length - 8}` : "");
      showBoxMsg("set-alerts-msg", "ok", `${t("ui.digestSentPrefix", "✓ Digest sent:")} ${[
        `${d.online}/${d.total} ${t("ui.onlineWord", "online")}`,
        d.wanMs === null ? "" : `${t("ui.digestWanLatency", "WAN Latency:")} ${d.wanMs} ms (${t("ui.digestLossWord", "loss")} ${d.lossPct}%)`,
        d.offline.length ? `${t("ui.digestOfflineLabel", "Offline:")} ${list(d.offline)}` : "",
        d.pools.length ? `${t("ui.digestPoolWarnings", "Pool Warnings:")} ${list(d.pools)}` : "",
        d.certs.length ? `${t("ui.digestCerts", "Expiring certificates:")} ${list(d.certs)}` : "",
      ].filter(Boolean).join(" | ")}`);
    } catch (err) {
      showBoxMsg("set-alerts-msg", "err", `⚠ ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
    window.LanMapAlertHistory.load();
  }

  byId("set-alert-provider")?.addEventListener("change", (e) => updateAlertPlaceholders(e.target.value, settings()?.alerts));
  cardButton("btn-save-alerts", "set-alerts-msg", saveAlertSettings);
  cardButton("btn-test-alerts", "set-alerts-msg", testAlertSettings, ["testingBtn", "Sending test alert…"]);

  clearButton("btn-clear-alert-url", "set-alerts-msg", () => fieldLabel("set-alert-url"), { alerts: { clearWebhookUrl: true } });
  clearButton("btn-clear-alert-token", "set-alerts-msg", () => fieldLabel("set-alert-token"), { alerts: { clearAuthToken: true } });
  byId("btn-send-digest")?.addEventListener("click", sendDigest);
})();
