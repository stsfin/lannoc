/* Z9 Control Center — The card Reverse-Proxy Route Map on the Stats page. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchOk, loadCard, askDelete } = window.LanMapCore;

  async function mountProxyRoutesCard() {
    const grid = document.getElementById("stats-grid");
    if (!grid) return;
    let card = document.getElementById("v45-proxy-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "stats-chart-card";
      card.id = "v45-proxy-card";
      grid.appendChild(card);
    }
    let data = { routes: [], total: 0, dangling: 0 };
    data = await loadCard(card, "/api/v45/proxy-routes", data);
    if (!data) return;
    const rows = (data.routes || []).map((r) => {
      const badge = r.dangling
        ? `<span class="badge" style="background:rgba(239,68,68,.18);color:var(--red)">⚠ ${esc(t("v45Dangling", "Dangling"))}</span>`
        : (r.portOk === true ? `<span class="badge ok">✓ ${r.latencyMs ?? 0}ms</span>` : `<span class="badge">•</span>`);
      const tlsTxt = r.tls ? (typeof r.tlsDaysLeft === "number" ? `🔒 ${r.tlsDaysLeft}d` : "🔒 TLS") : "HTTP";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid ${r.dangling ? "rgba(239,68,68,.45)" : "var(--border)"};border-radius:8px;font-size:12px">
        <div style="min-width:0;flex:1">
          <b>${esc(r.hostname)}</b> <span class="hint">→ ${esc(r.targetIp)}:${esc(r.targetPort)}</span>
          ${r.nodeLabel ? `<span class="badge" style="margin-left:4px">${esc(r.nodeLabel)}</span>` : ""}
          <span class="hint" style="margin-left:4px">[${esc(r.provider || "manual")} · ${tlsTxt}]</span>
        </div>
        <div style="display:flex;gap:5px;align-items:center">${badge}
          <button type="button" class="btn xs danger v45-pr-del" data-id="${esc(r.id)}" data-name="${esc(r.hostname)}">✕</button>
        </div>
      </div>`;
    }).join("");

    card.innerHTML = `
      <div class="settings-card-head">
        <h3>🌐 ${esc(t("v45ProxyTitle", "Reverse-Proxy Route Map"))}</h3>
        <div style="display:flex;gap:5px">
          <button type="button" class="btn xs" id="v45-pr-probe">🔄 ${esc(t("v45ProbeAllBtn", "Probe All"))}</button>
        </div>
      </div>
      <div class="v24-row" style="margin-bottom:6px;flex-wrap:wrap">
        <input id="v45-pr-host" type="text" placeholder="ha.lan / app.domain.com" style="flex:1.2;min-width:140px" />
        <input id="v45-pr-ip" type="text" placeholder="192.168.0.50" style="width:115px" />
        <input id="v45-pr-port" type="number" value="8123" style="width:68px" />
        <select id="v45-pr-prov" class="btn xs">
          <option value="npm">NPM</option><option value="traefik">Traefik</option><option value="caddy">Caddy</option><option value="cloudflare">Cloudflare</option><option value="manual">Manual</option>
        </select>
        <label class="chk" style="margin:0"><input type="checkbox" id="v45-pr-tls" checked /><span>HTTPS</span></label>
        <button type="button" class="btn xs primary" id="v45-pr-add">＋</button>
      </div>
      <details style="margin-bottom:6px"><summary class="hint" style="cursor:pointer;display:inline-flex;align-items:center;gap:5px">${window.LanMapIcons?.svg?.("download", 12) || ""} ${esc(t("v45ProxyImportSum", "Auto-Import from NPM / Traefik / Caddy API"))}</summary>
        <div class="v24-row" style="margin-top:5px;flex-wrap:wrap">
          <select id="v45-pri-prov" class="btn xs"><option value="npm">NPM</option><option value="traefik">Traefik</option><option value="caddy">Caddy</option></select>
          <input id="v45-pri-url" type="text" placeholder="http://192.168.0.10:81" style="flex:1;min-width:140px" />
          <input id="v45-pri-tok" type="password" placeholder="${esc(t("v24LblToken", "Bearer Token (optional)"))}" style="flex:1;min-width:120px" />
          <button type="button" class="btn xs primary" id="v45-pri-go">⬇ ${esc(t("v45ImportBtn", "Import"))}</button>
        </div>
      </details>
      <div style="display:flex;flex-direction:column;gap:5px;max-height:240px;overflow:auto">${rows || `<div class="hint">${esc(t("v45ProxyEmpty", "No reverse-proxy routes mapped yet."))}</div>`}</div>
      <div id="v45-pr-msg" class="hint" style="margin-top:5px"></div>
    `;

    const msg = card.querySelector("#v45-pr-msg");
    card.querySelector("#v45-pr-add")?.addEventListener("click", async () => {
      try {
        const res = await fetchOk("/api/v45/proxy-routes", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            hostname: card.querySelector("#v45-pr-host")?.value?.trim(),
            targetIp: card.querySelector("#v45-pr-ip")?.value?.trim(),
            targetPort: Number(card.querySelector("#v45-pr-port")?.value || 80),
            provider: card.querySelector("#v45-pr-prov")?.value || "manual",
            tls: Boolean(card.querySelector("#v45-pr-tls")?.checked),
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountProxyRoutesCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    });
    card.querySelector("#v45-pr-probe")?.addEventListener("click", async () => {
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try { await fetchOk("/api/v45/proxy-routes/probe", { method: "POST", headers: authHeaders(), body: "{}" }); mountProxyRoutesCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    });
    card.querySelector("#v45-pri-go")?.addEventListener("click", async () => {
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await fetchOk("/api/v45/proxy-routes/import", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({
            provider: card.querySelector("#v45-pri-prov")?.value,
            baseUrl: card.querySelector("#v45-pri-url")?.value?.trim(),
            token: card.querySelector("#v45-pri-tok")?.value?.trim(),
          }),
        });
        if (!res.ok) throw new Error(res.error);
        mountProxyRoutesCard();
      } catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    });
    card.querySelectorAll(".v45-pr-del").forEach((b) => b.addEventListener("click", async () => {
      if (!(await askDelete(b.dataset.name))) return;
      try { await fetchOk("/api/v45/proxy-routes/delete", { method: "POST", headers: authHeaders(), body: JSON.stringify({ id: b.dataset.id }) }); mountProxyRoutesCard(); }
      catch (e) { if (msg) msg.textContent = "❌ " + e.message; }
    }));
  }

  function boot() {
    mountProxyRoutesCard();
    document.getElementById("tab-stats")?.addEventListener("click", mountProxyRoutesCard);
    window.addEventListener("lanmap:signed-in", mountProxyRoutesCard);
    window.addEventListener("lanmap:langchange", mountProxyRoutesCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 500));
  else setTimeout(boot, 500);
})();
