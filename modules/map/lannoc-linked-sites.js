/* Z9 Control Center — The card with other Z9 servers and how many of their devices are offline, on Stats. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchOk, statsCard, loadCard, drawCard, askDelete, cardFail, safeHttpUrl } = window.LanMapCore;

  async function mountFederationCard(fresh) {
    const card = statsCard("stats-grid", "v46-fed-card");
    if (!card) return;
    let d = { sites: [] };
    d = await loadCard(card, "/api/v46/federation/sites", d);
    if (!d) return;
    const rows = (d.sites || []).map((s) => `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:12px">
        <div style="min-width:0;flex:1">
          <b>🌍 ${esc(s.name)}</b> <a href="${esc(safeHttpUrl(s.url) || s.url)}" target="_blank" rel="noopener noreferrer" class="hint">${esc(s.url)}</a>
          <div class="hint" style="font-size:11px">${s.online ? `✓ ${s.version ? `v${esc(s.version)} · ` : ""}${s.latencyMs} ms · ${s.devicesTotal == null ? esc(s.keyRefused ? t("v46FedKeyErr", "Online, but it refused the device list. Check the API key.") : (s.lastError || "—")) : `${esc(t("v74TabDevices", "Devices"))}: ${s.devicesTotal} · ${esc(t("v47MobOffline", "Offline"))}: ${s.devicesOffline}`}` : (s.lastError ? `✕ ${esc(trMsg(s.lastError))}` : "—")}</div>
        </div>
        ${String(s.url).startsWith("https:") ? `<label class="hint" style="margin:0;display:flex;gap:4px;align-items:center"><input type="checkbox" class="v46-fed-tls" data-id="${esc(s.id)}" ${s.verifyTls ? "checked" : ""} />${esc(t("hwVerify", "Check the TLS certificate"))}</label>` : ""}
        <button type="button" class="btn xs danger v46-fed-del" data-id="${esc(s.id)}" data-name="${esc(s.name)}">✕</button>
      </div>`).join("");
    drawCard(card, `
      <div class="settings-card-head">
        <h3>🌍 ${esc(t("v46FedTitle", "Multi-Site Federation (NOC of NOCs)"))}</h3>
        <div style="display:flex;gap:5px">
          <a class="btn xs primary" href="/federation/wallboard" target="_blank" rel="noopener">${esc(t("v54WbTitle", "NOC Wallboard"))} ↗</a>
          <button type="button" class="btn xs" id="v46-fed-poll">🔄 ${esc(t("v46PollAllBtn", "Poll Sites"))}</button>
        </div>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v46-fed-name" type="text" placeholder="${esc(t("v259ColName", "Name"))}" style="flex:1;min-width:120px" />
        <input id="v46-fed-url" type="text" placeholder="http://10.8.0.2:8765" style="flex:1.2;min-width:140px" />
        <input id="v46-fed-key" type="password" placeholder="${esc(t("v83ApiKeyPh", "API key"))}" style="width:110px" />
        <button type="button" class="btn xs primary" id="v46-fed-add">＋</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:200px;overflow:auto">${rows || `<div class="hint">${esc(t("v46FedEmpty", "No remote Z9 Control Center sites linked yet."))}</div>`}</div>
    `, fresh);
    card.querySelector("#v46-fed-add")?.addEventListener("click", async () => {
      try {
        await fetchOk("/api/v46/federation/sites", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            name: card.querySelector("#v46-fed-name")?.value?.trim(),
            url: card.querySelector("#v46-fed-url")?.value?.trim(),
            apiKey: card.querySelector("#v46-fed-key")?.value?.trim(),
          }),
        });
        mountFederationCard(true);
      } catch (e) { cardFail(card, e); }
    });
    card.querySelector("#v46-fed-poll")?.addEventListener("click", async () => {
      try { await fetchOk("/api/v46/federation/poll", { method: "POST", headers: authHeaders(), body: "{}" }); mountFederationCard(); } catch (e) { cardFail(card, e); }
    });
    card.querySelectorAll(".v46-fed-tls").forEach((b) => b.addEventListener("change", async () => {
      const s = (d.sites || []).find((x) => x.id === b.dataset.id);
      try {
        await fetchOk("/api/v46/federation/sites", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: s.id, name: s.name, url: s.url, verifyTls: b.checked }) });
        await fetchOk("/api/v46/federation/poll", { method: "POST", headers: authHeaders(), body: "{}" });
        mountFederationCard();
      } catch (e) { b.checked = !b.checked; cardFail(card, e); }
    }));
    card.querySelectorAll(".v46-fed-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v46/federation/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountFederationCard(); } catch (e) { cardFail(card, e); }
    }));
  }

  function boot() {
    mountFederationCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountFederationCard);
    window.addEventListener("lanmap:signed-in", mountFederationCard);
    window.addEventListener("lanmap:langchange", mountFederationCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 650));
  else setTimeout(boot, 650);
})();
