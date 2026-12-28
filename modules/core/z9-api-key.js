/* Z9 Control Center — Legacy API key controls + Scoped multi-API token management in Settings → Security & API. */
(() => {
  "use strict";

  const { t, trMsg, esc, ico, toast, errorFrom, serverText, onSettings, fetchJson, postJson, authHeaders, newSettingsCard, keepCard, drawCard, press } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  onSettings((res) => {
    if (!res.security) return;
    const revBtn = byId("btn-revoke-api-key");
    if (revBtn) revBtn.disabled = !res.security.hasApiKey;
    const akMsg = byId("set-apikey-msg");
    if (akMsg && res.security.hasApiKey && akMsg.classList.contains("hidden")) {
      akMsg.classList.remove("hidden");
      const tpl = t("ui.apiKeyActivePrefix", "🔑 Active API Key prefix: {prefix} (stored hashed on server)");
      akMsg.textContent = tpl.replace("{prefix}", res.security.apiKeyPrefix || "lm_...");
    }
  });

  byId("btn-gen-api-key")?.addEventListener("click", async () => {
    const msgEl = byId("set-apikey-msg");
    if (!byId("btn-revoke-api-key")?.disabled && !(await window.LanMapUI.confirm(serverText("apiKeyNewAsk", "Create a new API key? The current one stops working at once."), { danger: true }))) return;
    try {
      const resp = await fetch("/api/auth/api-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "generate" })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
      if (msgEl) {
        msgEl.classList.remove("hidden");
        msgEl.innerHTML = `🔑 <b>${esc(t("ui.apiKeyCopyNow", "Copy your new API Key now (shown once):"))}</b> <code>${esc(res.apiKey)}</code>`;
      }
      const revBtn = byId("btn-revoke-api-key");
      if (revBtn) revBtn.disabled = false;
      mountApiTokensCard(true);
    } catch (err) {
      if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = `⚠ ${trMsg(err.message)}`; }
    }
  });
  byId("btn-revoke-api-key")?.addEventListener("click", async () => {
    const msgEl = byId("set-apikey-msg");
    if (!(await window.LanMapUI.confirm(serverText("apiKeyRevokeAsk", "Revoke the API key? Programs that use it lose access at once."), { danger: true }))) return;
    try {
      const resp = await fetch("/api/auth/api-key", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "revoke" })
      });
      const res = await resp.json().catch(() => ({}));
      if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
      if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = t("ui.apiKeyRevoked", "🗑 API Key revoked."); }
      const revBtn = byId("btn-revoke-api-key");
      if (revBtn) revBtn.disabled = true;
      mountApiTokensCard(true);
    } catch (err) {
      if (msgEl) { msgEl.classList.remove("hidden"); msgEl.textContent = `⚠ ${trMsg(err.message)}`; }
    }
  });

  // Scoped Multi-API Tokens card (Settings -> Security & API)
  const AREAS = [
    ["map", "tokAreaMap", "Map & assets"],
    ["power", "tokAreaPower", "Wake & power"],
    ["scans", "tokAreaScans", "Scans & probes"],
    ["rmm", "tokAreaRmm", "RMM"],
    ["flows", "tokAreaFlows", "Flows & Ansible"],
    ["settings", "tokAreaSettings", "Settings"],
  ];

  async function mountApiTokensCard(fresh) {
    const card = newSettingsCard("settings-v65-api-tokens-card", "security");
    if (!card) return;
    const title = `${ico("key", 16)} ${esc(t("tokCardTitle", "API Tokens & Scoped Access"))}`;
    let data = { tokens: [], expiring_count: 0 };
    try {
      data = await fetchJson("/api/v65/api-tokens", { headers: authHeaders() });
    } catch (e) {
      drawCard(card, `<div class="settings-card-head"><h3>${title}</h3></div><p class="hint" style="margin:0">${esc(e.message)}</p>`, fresh);
      return;
    }

    const tokens = data.tokens || [];
    const shownSecret = card.dataset.lastSecret || "";
    const rowsHtml = tokens.length ? tokens.map((tok) => {
      const scopes = tok.read_only ? [t("tokReadOnly", "read-only")] : (tok.areas || []);
      const expBadge = tok.expired
        ? `<span class="v24-pill err">${esc(t("tokExpired", "Expired"))} (${esc(tok.expires_at)})</span>`
        : tok.expiring_soon
          ? `<span class="v24-pill warn">${esc(t("tokExpiringSoon", "Expires in {d}d").replace("{d}", tok.days_left))} (${esc(tok.expires_at)})</span>`
          : tok.expires_at ? `<span class="v24-pill">${esc(tok.expires_at)}</span>` : "";
      const lastUsed = tok.last_used_at
        ? `${esc(window.LanMapI18n?.formatTs?.(tok.last_used_at) || tok.last_used_at)} · ${esc(tok.last_used_ip || "—")} · <code>${esc(tok.last_used_route || "")}</code>`
        : esc(t("tokNeverUsed", "Never used"));
      return `
        <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--panel2);display:flex;flex-direction:column;gap:4px;font-size:12px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <div>
              <strong>${esc(tok.name)}</strong>
              <code style="margin-left:6px;font-size:11px;opacity:.8">${esc(tok.prefix)}…</code>
              ${tok.allow_step_up ? `<span class="v24-pill warn" style="margin-left:4px">${esc(t("tokStepUpOn", "step-up allowed"))}</span>` : ""}
              ${expBadge}
            </div>
            <div style="display:flex;gap:6px">
              <button type="button" class="btn xs v65-tok-rot" data-id="${esc(tok.id)}">${esc(t("tokRenewBtn", "Renew"))}</button>
              <button type="button" class="btn xs danger v65-tok-rev" data-id="${esc(tok.id)}">${esc(t("tokRevokeBtn", "Revoke"))}</button>
            </div>
          </div>
          ${tok.note ? `<div class="hint" style="margin:0">${esc(tok.note)}</div>` : ""}
          <div style="display:flex;flex-wrap:wrap;gap:4px;align-items:center">
            ${scopes.map((s) => `<span class="badge" style="font-size:10px">${esc(s)}</span>`).join("")}
            ${(tok.customer_ids || []).length ? `<span class="badge" style="font-size:10px">${esc(t("tokCustLimit", "Customers"))}: ${esc(tok.customer_ids.join(", "))}</span>` : ""}
            ${(tok.allowed_ips || []).length ? `<span class="badge" style="font-size:10px">IP: ${esc(tok.allowed_ips.join(", "))}</span>` : ""}
            ${tok.rate_limit_rpm ? `<span class="badge" style="font-size:10px">${tok.rate_limit_rpm} req/min</span>` : ""}
          </div>
          <div class="hint" style="margin:0;font-size:11px">${esc(t("tokLastUsed", "Last used"))}: ${lastUsed}</div>
        </div>`;
    }).join("") : `<div class="hint" style="margin:0">${esc(t("tokNone", "No API tokens created yet."))}</div>`;

    drawCard(card, `
      <div class="settings-card-head">
        <h3>${title}</h3>
        <span class="v24-pill ${data.expiring_count ? "warn" : "ok"}">${tokens.length} ${esc(t("tokActiveCount", "active"))}</span>
      </div>
      <p class="hint" style="margin:0 0 8px">${esc(t("tokCardDesc", "Create individual API tokens with read-only or area-scoped permissions, optional expiry dates, IP/CIDR allowlists, and rate limits. Secrets are shown once and stored hashed."))}</p>
      ${shownSecret ? `<div id="v65-tok-secret-box" style="margin-bottom:8px;padding:10px;border:1px solid var(--accent,#22d3ee);border-radius:8px;background:var(--panel2);font-size:12px">🔑 <strong>${esc(t("ui.apiKeyCopyNow", "Copy your new API Key now (shown once):"))}</strong> <code style="user-select:all;word-break:break-all">${esc(shownSecret)}</code></div>` : ""}
      <div style="display:flex;flex-direction:column;gap:6px;margin-bottom:10px">${rowsHtml}</div>

      <details id="v65-tok-add-box" style="border:1px solid var(--border);border-radius:9px;padding:8px 12px;background:var(--panel2)">
        <summary style="cursor:pointer;font-weight:600;font-size:12px;list-style:none;display:flex;justify-content:space-between;align-items:center">
          <span>+ ${esc(t("tokCreateTitle", "Create API token"))}</span>
          <span class="hint" style="margin:0;font-size:11px;font-weight:400">${esc(t("v62ClickExpand", "Click to expand"))} ▾</span>
        </summary>
        <div style="margin-top:8px;display:flex;flex-direction:column;gap:8px;font-size:12px">
          <div style="display:grid;grid-template-columns:1fr 1.4fr;gap:8px">
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("tokNameLbl", "Token name"))}</span><input id="v65-tok-name" type="text" maxlength="80" placeholder="Grafana / CI / Backup" /></label>
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("tokNoteLbl", "Note (what uses it)"))}</span><input id="v65-tok-note" type="text" maxlength="240" placeholder="Nightly topology sync" /></label>
          </div>
          <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center">
            <label class="check-row"><input type="checkbox" id="v65-tok-ro" checked /> ${esc(t("tokReadOnly", "Read-only"))}</label>
            <span style="opacity:.4">|</span>
            ${AREAS.map(([val, k, fb]) => `<label class="check-row"><input type="checkbox" class="v65-tok-area" value="${val}" disabled /> ${esc(t(k, fb))}</label>`).join("")}
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:8px">
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("tokExpiryLbl", "Expires (optional)"))}</span><input id="v65-tok-exp" type="date" /></label>
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("tokIpsLbl", "Allowed IPs / CIDRs"))}</span><input id="v65-tok-ips" type="text" placeholder="192.0.2.10, 198.51.100.0/24" /></label>
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("tokRpmLbl", "Rate limit (req/min, 0 = none)"))}</span><input id="v65-tok-rpm" type="number" min="0" max="10000" value="0" /></label>
            <label style="display:flex;flex-direction:column;gap:2px"><span class="hint" style="margin:0">${esc(t("tokCustsLbl", "RMM customer IDs (optional)"))}</span><input id="v65-tok-custs" type="text" placeholder="cust_1, cust_2" /></label>
          </div>
          <label class="check-row"><input type="checkbox" id="v65-tok-stepup" /> ${esc(t("tokAllowStepUp", "Allow actions that normally require fresh confirmation (step-up)"))}</label>
          <div>
            <button type="button" class="btn xs primary" id="v65-tok-create">+ ${esc(t("tokCreateBtn", "Create token"))}</button>
          </div>
        </div>
      </details>
    `, fresh);

    const ro = card.querySelector("#v65-tok-ro");
    const syncAreas = () => {
      const dis = Boolean(ro?.checked);
      card.querySelectorAll(".v65-tok-area").forEach((cb) => { cb.disabled = dis; if (dis) cb.checked = false; });
    };
    ro?.addEventListener("change", syncAreas);
    syncAreas();

    press(card.querySelector("#v65-tok-create"), async () => {
      const name = (card.querySelector("#v65-tok-name")?.value || "").trim();
      const read_only = Boolean(ro?.checked);
      const areas = read_only ? ["read"] : [...card.querySelectorAll(".v65-tok-area:checked")].map((x) => x.value);
      const custRaw = (card.querySelector("#v65-tok-custs")?.value || "").trim();
      const res = await postJson("/api/v65/api-tokens/create", {
        name,
        note: (card.querySelector("#v65-tok-note")?.value || "").trim(),
        read_only,
        areas,
        expires_at: card.querySelector("#v65-tok-exp")?.value || "",
        allowed_ips: (card.querySelector("#v65-tok-ips")?.value || "").trim(),
        rate_limit_rpm: Number(card.querySelector("#v65-tok-rpm")?.value || 0),
        customer_ids: custRaw ? custRaw.split(",").map((s) => s.trim()).filter(Boolean) : [],
        allow_step_up: Boolean(card.querySelector("#v65-tok-stepup")?.checked),
      });
      card.dataset.lastSecret = res.token || "";
      toast(t("tokCreatedToast", "API token created."), "ok");
      await mountApiTokensCard(true);
    });

    card.querySelectorAll(".v65-tok-rot").forEach((b) => press(b, async () => {
      if (!(await window.LanMapUI.confirm(t("tokRenewAsk", "Generate a new secret for this token? The previous secret stops working immediately."), { danger: true }))) return;
      const res = await postJson("/api/v65/api-tokens/rotate", { id: b.dataset.id });
      card.dataset.lastSecret = res.token || "";
      toast(t("tokRenewedToast", "API token renewed."), "ok");
      await mountApiTokensCard(true);
    }));

    card.querySelectorAll(".v65-tok-rev").forEach((b) => press(b, async () => {
      if (!(await window.LanMapUI.confirm(t("tokRevokeAsk", "Revoke this API token? Programs using it lose access immediately."), { danger: true }))) return;
      await postJson("/api/v65/api-tokens/revoke", { id: b.dataset.id });
      delete card.dataset.lastSecret;
      toast(t("tokRevokedToast", "API token revoked."), "ok");
      await mountApiTokensCard(true);
    }));
  }

  keepCard(mountApiTokensCard);
})();
