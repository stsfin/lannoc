(() => {
  "use strict";

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const t = (k, fb) => window.LanMapI18n?.t?.("ui." + k, fb) || fb;
  const adminHeaders = () => {
    const h = { "Content-Type": "application/json" };
    try {
      const tok = sessionStorage.getItem("lanmap_auth_token_v1") || localStorage.getItem("lanmap_admin_token_v1") || "";
      if (tok) h["X-LanMap-Token"] = tok;
    } catch (_) {}
    return h;
  };
  const fetchJson = async (url, opts) => {
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok || d.ok === false) throw new Error(d.error || `HTTP ${r.status}`);
    return d;
  };

  function ensureCardVisibility(card) {
    if (!card) return;
    let cur = "hub";
    try { cur = localStorage.getItem("lanmap_settings_subtab_v1") || "hub"; } catch (_) {}
    const cat = card.dataset.settingsCat || card.dataset.v26Cat || "";
    if (cur !== "all" && cur !== cat) card.classList.add("hidden");
  }

  let _lastTokenInfo = null;

  async function renderRemoteProbesCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("v54-remote-probes-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "v54-remote-probes-card";
      card.className = "settings-card";
      card.dataset.settingsCat = "network";
      card.dataset.v26Cat = "network";
      ensureCardVisibility(card);
      grid.appendChild(card);
    }

    let data = { probes: [], activeEnrollTokens: [] };
    try {
      data = await fetchJson("/api/v52/probe/list");
    } catch (_) {}

    const origin = window.location.origin;
    const probes = data.probes || [];
    const onlineCount = probes.filter((p) => p.online).length;

    const tokenBox = _lastTokenInfo ? (() => {
      const siteArg = _lastTokenInfo.siteName ? ` --site "${_lastTokenInfo.siteName}"` : "";
      const subArg = _lastTokenInfo.subnet ? ` --subnet "${_lastTokenInfo.subnet}"` : "";
      const cmd = `curl -fsSL "${origin}/api/v52/probe/script" -o lannoc-agent.py && python3 lannoc-agent.py --server "${origin}" --enroll "${_lastTokenInfo.enrollToken}"${siteArg}${subArg}`;
      return `
        <div style="margin:10px 0;padding:10px;border:1px solid var(--accent,#38bdf8);border-radius:8px;background:rgba(56,189,248,.07)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px">
            <strong style="font-size:12px">${esc(t("v52EnrollReady", "One-Time Enrollment Command (valid 15 min)"))}</strong>
            <button type="button" class="btn xs primary" id="v54-copy-cmd">${esc(t("v52CopyCmd", "Copy Command"))}</button>
          </div>
          <code id="v54-cmd-text" style="display:block;font-size:11px;word-break:break-all;padding:6px 8px;border-radius:6px;background:var(--surface,#0b1120);border:1px solid var(--border)">${esc(cmd)}</code>
        </div>
      `;
    })() : "";

    const probeRows = probes.length ? probes.map((p) => {
      const stCol = p.revoked ? "#ef4444" : (p.online ? "#22c55e" : "#94a3b8");
      const stTxt = p.revoked ? t("v52Revoked", "Revoked") : (p.online ? t("onlineWord", "online") : t("offlineWord", "offline"));
      const unm = Number(p.unmatchedCount || 0);
      return `
        <div style="padding:8px 10px;border:1px solid var(--border);border-radius:8px;margin-top:8px;background:var(--surface,var(--panel-2))">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
              <strong style="font-size:12.5px">${esc(p.name)}</strong>
              <span class="badge">${esc(p.siteName || "Remote Site")}</span>
              ${p.subnet ? `<span class="badge">${esc(p.subnet)}</span>` : ""}
              <span class="badge" style="color:${stCol};border-color:${stCol}">${esc(stTxt)}</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${unm > 0 ? `<button type="button" class="btn xs primary v54-probe-import" data-pid="${esc(p.id)}">${esc(t("nebulaImportBtn", "Import {n} device(s)").replace("{n}", unm))}</button>` : ""}
              ${!p.revoked ? `<button type="button" class="btn xs danger v54-probe-revoke" data-pid="${esc(p.id)}">${esc(t("v52RevokeBtn", "Revoke"))}</button>` : ""}
              <button type="button" class="btn xs v54-probe-del" data-pid="${esc(p.id)}">${esc(t("deleteBtn", "Delete"))}</button>
            </div>
          </div>
          <div class="hint" style="font-size:11px;margin-top:4px">
            ${esc(t("v52HostsSummary", "{online}/{total} hosts online · {matched} matched · {unmatched} new").replace("{online}", p.onlineCount).replace("{total}", p.hostCount).replace("{matched}", p.matchedCount).replace("{unmatched}", unm))}
            ${p.lastSeen ? ` · ${esc((p.lastSeen || "").replace("T", " ").slice(0, 19))}` : ""}
          </div>
        </div>
      `;
    }).join("") : `<div class="hint" style="margin-top:8px">${esc(t("v52NoProbes", "No remote probes enrolled yet. Generate a one-time enrollment token above and run lannoc-agent.py on any Linux/Pi/Windows host."))}</div>`;

    card.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:6px">
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
          <h2>📡 ${esc(t("v52ProbeTitle", "Remote Network Probes (Multi-Site / CGNAT)"))}</h2>
          <span class="badge ${onlineCount ? "ok" : ""}">${onlineCount}/${probes.length} ${esc(t("onlineWord", "online"))}</span>
        </div>
        <button type="button" class="btn xs" id="v54-probe-ref">↻</button>
      </div>
      <p class="hint">${esc(t("v52ProbeSub", "Deploy the single-file, read-only lannoc-agent.py probe on branch offices, Raspberry Pis, or remote subnets behind CGNAT. Outbound-only HTTPS with short-lived enrollment tokens and instant revocation."))}</p>
      <div class="settings-grid-2" style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0">
        <div class="field">
          <label>${esc(t("v52SiteLabel", "Remote Site Name"))}</label>
          <input type="text" id="v54-site-in" placeholder="${esc(t("v52SitePh", "e.g. Branch Office"))}" />
        </div>
        <div class="field">
          <label>${esc(t("v52SubnetLabel", "Subnet CIDR (optional)"))}</label>
          <input type="text" id="v54-subnet-in" placeholder="${esc(t("v52SubnetPh", "Auto-detect if blank (e.g. 192.168.10.0/24)"))}" />
        </div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <button type="button" class="btn primary" id="v54-gen-tok">🔑 ${esc(t("v52GenTokBtn", "Generate Enrollment Token"))}</button>
        <a class="btn" href="/api/v52/probe/script" download="lannoc-agent.py" style="text-decoration:none">⬇ ${esc(t("v52DownloadBtn", "Download lannoc-agent.py"))}</a>
      </div>
      ${tokenBox}
      <div id="v54-probe-msg" class="hint" style="margin-top:6px;font-size:11.5px"></div>
      ${probeRows}
    `;

    card.querySelector("#v54-probe-ref")?.addEventListener("click", renderRemoteProbesCard);
    card.querySelector("#v54-gen-tok")?.addEventListener("click", async () => {
      const msg = card.querySelector("#v54-probe-msg");
      try {
        const siteName = (card.querySelector("#v54-site-in")?.value || "").trim();
        const subnet = (card.querySelector("#v54-subnet-in")?.value || "").trim();
        _lastTokenInfo = await fetchJson("/api/v52/probe/enroll-token", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ siteName, subnet }),
        });
        renderRemoteProbesCard();
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message || String(err)}`;
      }
    });
    card.querySelector("#v54-copy-cmd")?.addEventListener("click", (ev) => {
      const txt = card.querySelector("#v54-cmd-text")?.textContent || "";
      if (!txt) return;
      navigator.clipboard?.writeText(txt).catch(() => {});
      const b = ev.currentTarget;
      const orig = b.textContent;
      b.textContent = "✓";
      setTimeout(() => { b.textContent = orig; }, 1400);
    });
    card.querySelectorAll(".v54-probe-import").forEach((b) => b.addEventListener("click", async () => {
      const msg = card.querySelector("#v54-probe-msg");
      try {
        const res = await fetchJson("/api/v52/probe/import", {
          method: "POST",
          headers: adminHeaders(),
          body: JSON.stringify({ probeId: b.dataset.pid }),
        });
        if (res.topology && window.LanMapApp?.applyLiveTopology) window.LanMapApp.applyLiveTopology(res.topology);
        if (msg) msg.textContent = `✓ ${t("v52ImportedOk", "Imported {n} remote device(s) onto the map.").replace("{n}", res.imported || 0)}`;
        renderRemoteProbesCard();
      } catch (err) {
        if (msg) msg.textContent = `⚠ ${err.message || String(err)}`;
      }
    }));
    card.querySelectorAll(".v54-probe-revoke").forEach((b) => b.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/probe/revoke", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ probeId: b.dataset.pid, delete: false }) });
        renderRemoteProbesCard();
      } catch (_) {}
    }));
    card.querySelectorAll(".v54-probe-del").forEach((b) => b.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v52/probe/revoke", { method: "POST", headers: adminHeaders(), body: JSON.stringify({ probeId: b.dataset.pid, delete: true }) });
        renderRemoteProbesCard();
      } catch (_) {}
    }));
  }

  window.LanMapV54 = { renderRemoteProbesCard, refreshLanguage: renderRemoteProbesCard };

  function boot() {
    setTimeout(renderRemoteProbesCard, 600);
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(renderRemoteProbesCard, 150));
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
