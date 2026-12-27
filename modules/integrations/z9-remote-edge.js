/* Z9 Control Center — Devices of people outside: the settings card, and the ring of dots on the map. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, loadOrSay, drawCard, askDelete, onClick } = window.LanMapCore;

  let _reExpanded = false;
  const RE_COLOR = { wireguard: "#38bdf8", tailscale: "#a78bfa", headscale: "#a78bfa", netbird: "#fb7185", warp: "#fb923c", zerotier: "#facc15" };
  const reDot = (p) => (p.online == null ? "#94a3b8" : p.online ? "#22c55e" : "#ef4444");  // grey: nobody has measured it
  const reFacts = (p) => [p.tunnelIp, p.handshakeSec == null ? "" : `${p.handshakeSec} s`, p.latencyMs == null ? "" : `${p.latencyMs} ms`].filter(Boolean).join(" · ") || "—";

  async function mountRemoteEdgeSettingsCard(fresh) {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v53-remote-edge-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v53-remote-edge-card";
      card.dataset.v26Cat = "network";
      grid.appendChild(card);
    }
    const d = await loadOrSay(card, `🛡️ ${esc(t("v53ReTitle", "Zero-Trust Remote Edge Ring"))}`, "/api/v53/remote-edge", () => mountRemoteEdgeSettingsCard());
    if (!d) return;
    const isAct = Boolean(d.active);
    const peerRows = (d.peers || []).map((p) => {
      const col = RE_COLOR[p.provider] || "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 6px;border:1px solid var(--border);border-radius:6px;font-size:11.5px;margin-bottom:4px">
        <span><b style="color:${reDot(p)}">●</b> <b>${esc(p.name)}</b> <span class="badge" style="font-size:9.5px;border-color:${col};color:${col}">${esc(p.provider)}</span></span>
        <span class="hint">${esc(reFacts(p))} ${!p.auto ? `<button type="button" class="btn xs danger" data-sre-del="${esc(p.id)}" data-name="${esc(p.name)}" style="padding:1px 5px">✕</button>` : ""}</span>
      </div>`;
    }).join("");

    drawCard(card, `
      <div class="settings-card-head">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>🛡️ ${esc(t("v53ReTitle", "Zero-Trust Remote Edge Ring"))}</h2>
          <span class="badge ${isAct ? "ok" : ""}">${esc(isAct ? t("v37TotpOn", "Enabled") : t("notConfiguredLabel", "Not Configured"))}</span>
        </div>
      </div>
      <p class="hint">${esc(t("v53ReSettingsHint", "Display a WireGuard, Tailscale, Cloudflare WARP, or ZeroTier Remote Edge Ring on the Map. Auto-activates when VPN Mesh or Cloudflare is enabled, or manage manual edge peers below."))}</p>
      <label class="chk" style="margin:6px 0 10px"><input type="checkbox" id="v53-sre-en" ${isAct ? "checked" : ""} /><span>${esc(t("v53ReEnable", "Show Remote Edge Ring on Map"))}</span></label>
      <div class="v24-row" style="gap:6px;flex-wrap:wrap;margin-bottom:8px">
        <input id="v53-sre-name" type="text" placeholder="${esc(t("v53ReNamePh", "Peer name"))}" style="flex:1;min-width:110px" />
        <select id="v53-sre-prov" style="width:115px"><option value="wireguard">WireGuard</option><option value="tailscale">Tailscale</option><option value="warp">WARP</option><option value="zerotier">ZeroTier</option></select>
        <input id="v53-sre-ip" type="text" placeholder="${esc(t("v53ReIpPh", "10.8.0.2"))}" style="width:105px" />
        <button type="button" class="btn xs primary" id="v53-sre-add">＋</button>
      </div>
      <div style="max-height:150px;overflow:auto">${peerRows || `<div class="hint" style="font-size:11px">${esc(t("v53ReEmpty", "No WireGuard, Tailscale, WARP, or ZeroTier peers yet."))}</div>`}</div>
      <div class="hint" id="v53-sre-msg"></div>
    `, fresh === true);
    const RM = "#v53-sre-msg";
    const again = async () => { await mountRemoteEdgeSettingsCard(true); await mountRemoteEdgeRing(); };
    card.querySelector("#v53-sre-en")?.addEventListener("change", async (e) => {
      try { await postJson("/api/v53/remote-edge", { enabled: Boolean(e.target.checked) }, authHeaders()); await again(); } catch (err) { e.target.checked = !e.target.checked; card.querySelector(RM).textContent = `❌ ${err.message}`; }
    });
    onClick(card, card.querySelector("#v53-sre-add"), RM, async () => {
      await postJson("/api/v53/remote-edge", {
        name: card.querySelector("#v53-sre-name")?.value?.trim(),
        provider: card.querySelector("#v53-sre-prov")?.value,
        tunnelIp: card.querySelector("#v53-sre-ip")?.value?.trim(),
      }, authHeaders());
      await again();
    });
    card.querySelectorAll("[data-sre-del]").forEach((b) => onClick(card, b, RM, async () => {
      if (!(await askDelete(b.dataset.name))) return;
      await postJson("/api/v53/remote-edge/delete", { id: b.dataset.sreDel }, authHeaders());
      await again();
    }));
  }

  async function mountRemoteEdgeRing() {
    const dock = document.getElementById("bottom-left-dock");
    const mapView = document.getElementById("map-view");
    if (!dock && !mapView) return;
    let d;
    try { d = await fetchJson("/api/v53/remote-edge"); } catch (e) {
      if (e.key !== "moduleDisabled") return;  // not known now: the ring stays as it was
      d = {};
    }
    let host = document.getElementById("v53-remote-edge-widget");
    if (!d.active) {
      if (host) host.remove();
      _reExpanded = false;
      return;
    }
    if (!host) {
      host = document.createElement("div");
      host.id = "v53-remote-edge-widget";
      if (dock) {
        host.style.cssText = "pointer-events:auto;align-self:flex-start;font-size:12px;color:var(--text)";
        dock.insertBefore(host, dock.firstChild);
      } else {
        host.style.cssText = "position:absolute;left:14px;bottom:112px;z-index:28;font-size:12px;color:var(--text)";
        mapView.appendChild(host);
      }
    }
    if (!_reExpanded) {
      host.innerHTML = `<button type="button" id="v53-re-toggle" class="btn xs" style="background:var(--overlay-bg,var(--panel));border:1px solid var(--accent,#38bdf8);color:var(--text);box-shadow:0 4px 14px rgba(0,0,0,.22)">🛡️ ${esc(t("v53RePill", "Remote Edge"))} <span class="badge" style="margin-left:4px;background:${d.onlineCount ? "#16a34a" : "#64748b"};color:#fff">${d.onlineCount}/${d.totalCount}</span></button>`;
      host.querySelector("#v53-re-toggle")?.addEventListener("click", () => { _reExpanded = true; mountRemoteEdgeRing(); });
      return;
    }
    const peers = d.peers || [];
    const cx = 110, cy = 82, rad = 58;
    const svgNodes = peers.slice(0, 12).map((p, idx) => {
      const ang = (idx / Math.max(1, Math.min(12, peers.length))) * Math.PI * 2 - Math.PI / 2;
      const x = cx + Math.cos(ang) * rad;
      const y = cy + Math.sin(ang) * rad;
      const col = p.online ? (RE_COLOR[p.provider] || "#38bdf8") : reDot(p);
      return `<g><title>${esc(p.name)} (${esc(p.provider)} · ${esc(reFacts(p))})</title><line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="${col}" stroke-opacity="0.45" stroke-dasharray="3 3"/>
        <circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="6" fill="${col}"/></g>`;
    }).join("");
    const rows = peers.map((p) => {
      const col = RE_COLOR[p.provider] || "#38bdf8";
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:3px 0;border-bottom:1px solid rgba(148,163,184,.15);font-size:11px">
        <span><b style="color:${reDot(p)}">●</b> <b>${esc(p.name)}</b> <span class="badge" style="font-size:9px;border-color:${col};color:${col}">${esc(p.provider)}</span></span>
        <span class="hint">${esc(reFacts(p))}</span>
      </div>`;
    }).join("");

    host.innerHTML = `
      <div style="width:310px;max-width:90vw;background:var(--overlay-bg,var(--panel));color:var(--text);border:1.5px solid var(--accent,#38bdf8);border-radius:12px;padding:10px 12px;box-shadow:0 16px 40px rgba(0,0,0,.35)">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
          <h3 style="margin:0;font-size:13px;font-weight:700;display:inline-flex;align-items:center">🛡️ ${esc(t("v53ReTitle", "Zero-Trust Remote Edge Ring"))}</h3>
          <button type="button" class="btn xs" id="v53-re-close" title="${esc(t("close", "Close"))}">✕</button>
        </div>
        <div style="text-align:center;margin-bottom:6px">
          <svg width="220" height="164" viewBox="0 0 220 164">
            <circle cx="${cx}" cy="${cy}" r="${rad}" fill="none" stroke="var(--accent,#38bdf8)" stroke-opacity="0.32" stroke-dasharray="4 4"/>
            ${svgNodes}
            <circle cx="${cx}" cy="${cy}" r="18" fill="var(--panel-2,#0f172a)" stroke="var(--accent,#38bdf8)" stroke-width="2"/>
            <text x="${cx}" y="${cy + 4}" text-anchor="middle" fill="var(--text,#e0f2fe)" font-size="9" font-weight="700">LAN</text>
          </svg>
        </div>
        <div style="max-height:130px;overflow:auto;margin-bottom:6px">${rows || `<div class="hint" style="font-size:11px">${esc(t("v53ReEmpty", "No WireGuard, Tailscale, WARP, or ZeroTier peers yet."))}</div>`}</div>
        <div style="display:flex;justify-content:flex-end">
          <button type="button" class="btn xs" id="v53-re-cfg">⚙️ ${esc(t("v53ReConfigBtn", "Configure in Settings"))}</button>
        </div>
      </div>`;
    host.querySelector("#v53-re-close")?.addEventListener("click", () => { _reExpanded = false; mountRemoteEdgeRing(); });
    host.querySelector("#v53-re-cfg")?.addEventListener("click", () => {
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        document.querySelector('#settings-jump-bar [data-cat="network"], .v26-cat-bubble[data-cat="network"]')?.click();
        setTimeout(() => document.getElementById("settings-v53-remote-edge-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 180);
      }, 150);
    });
  }

  function boot() {
    const again = () => { mountRemoteEdgeSettingsCard(); mountRemoteEdgeRing(); };
    again();
    document.getElementById("tab-settings")?.addEventListener("click", mountRemoteEdgeSettingsCard);
    document.getElementById("tab-map")?.addEventListener("click", mountRemoteEdgeRing);
    window.addEventListener("lanmap:signed-in", again);
    window.addEventListener("lanmap:langchange", again);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 900));
  else setTimeout(boot, 900);
})();
