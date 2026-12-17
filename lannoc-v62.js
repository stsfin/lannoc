/* LAN NOC Phase 20 (v62) UI Module (20.10–20.15):
 * - 20.10 Agent-Assisted Live Packet Capture (Tools tab)
 * - 20.11 Internal Private CA & LAN SSL/TLS Auto-Cert Manager (Settings -> Security)
 * - 20.12 Third-Party App Auto-Patching Policy (Settings -> MSP & RMM)
 * - 20.13 Visual WAN Traceroute & ISP Peering Hop Map (Tools tab)
 * - 20.14 Bufferbloat Grade (A+–F) Monitor (Stats tab)
 * - 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export (IPAM tab)
 */
(() => {
  "use strict";
  const C = window.LanMapCore || {};
  const t = (k, fb) => (C.t ? C.t(k, fb) : (window.LanMapI18n?.t ? window.LanMapI18n.t(k) || fb : fb));
  const esc = (s) => (C.esc ? C.esc(s) : String(s == null ? "" : s).replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m])));
  const ico = (n, sz = 14) => (C.ico ? C.ico(n, sz) : (window.LanMapIcons?.svgIcon ? window.LanMapIcons.svgIcon(n, sz, true) : ""));
  const toast = (msg) => (C.toast ? C.toast(msg) : window.LanMapUI?.toast?.(msg, "ok"));
  const authHeaders = () => (C.authHeaders ? C.authHeaders() : { "Content-Type": "application/json" });
  const fetchJson = async (url, opts = {}) => {
    if (C.fetchJson) return C.fetchJson(url, opts);
    const r = await fetch(url, opts);
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || ("HTTP " + r.status));
    return d;
  };

  // 20.11 Internal Private CA (Settings -> Security)
  async function renderPrivateCaCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v62-ca-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v62-ca-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "security";
      card.dataset.settingsCat = "security";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let st = { initialized: false, certs: [] };
    try { st = await fetchJson("/api/v62/ca/status"); } catch (_) {}
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("lock", 16)} ${esc(t("v71CaTitle", "Internal Private CA & LAN SSL/TLS Auto-Cert Manager"))}</h3>
        <span class="badge ${st.initialized ? "ok" : ""}">${st.initialized ? "Active CA" : "Not Initialized"}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v71CaDesc", "Mint and track internal HTTPS certificates for switches, iLO, Proxmox, NAS, and printers alongside Let's Encrypt ACME."))}</div>
      ${!st.initialized ? `
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="v62-ca-cn" type="text" value="LAN NOC Internal Root CA" style="flex:1;min-width:200px" />
          <button type="button" class="btn xs primary" id="v62-ca-init">${esc(t("v71CaInit", "Initialize Root CA"))}</button>
        </div>
      ` : `
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">Root CA: <strong>${esc(st.root_cn)}</strong> · Serial <code>${esc(st.serial)}</code> · Expires ${esc((st.expires_at || "").slice(0, 10))}</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <input id="v62-crt-cn" type="text" placeholder="CN (e.g. proxmox.lan.local)" style="flex:1;min-width:170px" />
          <input id="v62-crt-sans" type="text" placeholder="SANs (comma-sep IPs/DNS)" style="flex:1;min-width:170px" />
          <button type="button" class="btn xs primary" id="v62-crt-issue">${esc(t("v71CaIssue", "Issue Cert"))}</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px">
          ${(st.certs || []).slice(0, 8).map((c) => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
              <div><strong>${esc(c.common_name)}</strong> <span class="badge ${c.status === "active" ? "ok" : "err"}">${esc(c.status)}</span> <span class="hint">exp ${esc((c.expires_at || "").slice(0, 10))}</span></div>
              ${c.status === "active" ? `<button type="button" class="btn xs v62-crt-rev" data-cid="${esc(c.cert_id)}">Revoke</button>` : ""}
            </div>`).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("v71CaNone", "No internal certificates issued yet."))}</div>`}
        </div>
      `}
    `;
    card.querySelector("#v62-ca-init")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v62/ca/init", { method: "POST", headers: authHeaders(), body: JSON.stringify({ root_cn: card.querySelector("#v62-ca-cn")?.value }) });
        toast("Internal Root CA initialized");
        renderPrivateCaCard();
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-crt-issue")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v62/ca/issue", { method: "POST", headers: authHeaders(), body: JSON.stringify({ common_name: card.querySelector("#v62-crt-cn")?.value, sans: card.querySelector("#v62-crt-sans")?.value }) });
        toast("Internal certificate issued");
        renderPrivateCaCard();
      } catch (e) { toast(e.message); }
    });
    card.querySelectorAll(".v62-crt-rev").forEach((b) => b.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v62/ca/revoke", { method: "POST", headers: authHeaders(), body: JSON.stringify({ cert_id: b.dataset.cid }) });
        renderPrivateCaCard();
      } catch (e) { toast(e.message); }
    }));
  }

  // 20.12 Third-Party App Auto-Patching (Settings -> MSP & RMM)
  async function renderAppPatchingCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v62-apppatch-card");
    if (!card) {
      card = document.createElement("div");
      card.id = "settings-v62-apppatch-card";
      card.className = "settings-card hidden";
      card.dataset.v26Cat = "rmm";
      card.dataset.settingsCat = "rmm";
      grid.appendChild(card);
      window._refreshSettingsHub?.();
    }
    let pol = { enabled: true, apps: [] };
    try { pol = await fetchJson("/api/v62/app-patching/policy"); } catch (_) {}
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("download", 16)} ${esc(t("v71ApTitle", "Third-Party App Auto-Patching (winget / apt / brew)"))}</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v62-ap-en" ${pol.enabled ? "checked" : ""} /> ${esc(t("v74ApEnabled", "Run on schedule"))}</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">${esc(t("v71ApDesc", "Automatically keep common third-party apps updated across endpoints with per-app Allow/Block rules and CVE urgency badges."))}</div>
      <div class="hint" style="font-size:11.5px;margin:0 0 6px">${esc(t("v74ApPerAppHint", "Per app: ticked = updated automatically, unticked = never updated by LAN NOC. A single endpoint can also be left out from its endpoint page (Installed apps)."))}</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px;margin-bottom:8px">
        ${(pol.apps || []).map((a) => `
          <label class="check-row" style="padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px;justify-content:space-between;${a.rule === "block" ? "opacity:.7" : ""}">
            <span><input type="checkbox" class="v62-ap-cb" data-aid="${esc(a.id)}" ${a.rule !== "block" ? "checked" : ""} /> ${esc(a.name)}</span>
            <span style="display:flex;gap:4px;align-items:center">
              <span class="badge" style="font-size:9.5px">${esc(a.rule === "block" ? t("v74ApNever", "never update") : t("v74ApAuto", "auto-update"))}</span>
              <span class="badge ${a.cve_urgency === "high" ? "err" : ""}" style="font-size:9.5px">${esc(a.cve_urgency || "med")}</span>
            </span>
          </label>`).join("")}
      </div>
      <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:8px;font-size:12px">
        <label style="display:flex;align-items:center;gap:6px">${esc(t("v74ApCadence", "Schedule"))}
          <select id="v62-ap-cad"><option value="weekly" ${pol.cadence !== "daily" ? "selected" : ""}>${esc(t("v56RmmInt10080", "Weekly"))}</option><option value="daily" ${pol.cadence === "daily" ? "selected" : ""}>${esc(t("v56RmmInt1440", "Daily"))}</option></select>
        </label>
        <label style="display:flex;align-items:center;gap:6px">${esc(t("v74ApWindow", "Maintenance window (server time)"))}
          <input id="v62-ap-win" type="text" value="${esc(pol.maintenance_window || "Sun 03:00")}" placeholder="Sun 03:00" style="width:110px" />
        </label>
      </div>
      <div class="hint" style="font-size:11.5px;margin-bottom:8px">${esc(t("v74ApHow", "Ticked apps are updated where they are installed (winget on Windows, Homebrew on macOS, apt on Linux), on every online endpoint that allows remote execution. Apps that are not installed are never added."))}
        ${pol.last_run_at ? `<br>${esc(t("v74ApLast", "Last run"))}: ${esc(window.LanMapI18n?.formatTs?.(pol.last_run_at) || pol.last_run_at)}${pol.last_run_result && pol.last_run_result.sent != null ? ` · ${esc(t("v74ApSentTo", "sent to {n} endpoint(s)").replace("{n}", pol.last_run_result.sent))}` : ""}` : ""}</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v62-ap-save">${esc(t("v71ApSave", "Save App Policy"))}</button>
        <button type="button" class="btn xs" id="v62-ap-dry">${esc(t("v74ApPreview", "Preview scripts"))}</button>
        <button type="button" class="btn xs" id="v62-ap-run">${ico("play", 12)} ${esc(t("v74ApRunNow", "Update now"))}</button>
      </div>
      <pre id="v62-ap-out" style="display:none;margin:8px 0 0;max-height:260px;overflow:auto;padding:8px;border-radius:8px;background:var(--panel2);border:1px solid var(--border);font-size:11px;white-space:pre-wrap"></pre>
    `;
    card.querySelector("#v62-ap-save")?.addEventListener("click", async () => {
      const rules = {};
      card.querySelectorAll(".v62-ap-cb").forEach((cb) => { rules[cb.dataset.aid] = cb.checked ? "allow" : "block"; });
      try {
        await fetchJson("/api/v62/app-patching/policy", { method: "POST", headers: authHeaders(), body: JSON.stringify({ enabled: Boolean(card.querySelector("#v62-ap-en")?.checked), rules, cadence: card.querySelector("#v62-ap-cad")?.value || "weekly", maintenance_window: card.querySelector("#v62-ap-win")?.value || "Sun 03:00" }) });
        toast(t("v74ApSaved", "App patching policy saved."));
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-ap-dry")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v62/app-patching/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ dry_run: true }) });
        const out = card.querySelector("#v62-ap-out");
        const sc = r.scripts || {};
        out.textContent = ["windows", "macos", "linux"].map((k) => `# ${k}\n${sc[k] || "(nothing to do)"}`).join("\n\n");
        out.style.display = "block";
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-ap-run")?.addEventListener("click", async () => {
      const ask = t("v74ApRunQ", "Update the ticked apps now on every online endpoint that allows remote execution?");
      const ok = window.LanMapUI?.confirm ? await window.LanMapUI.confirm(ask) : window.confirm(ask);
      if (!ok) return;
      try {
        const r = await fetchJson("/api/v62/app-patching/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ dry_run: false }) });
        toast(t("v74ApSentTo", "sent to {n} endpoint(s)").replace("{n}", r.sent ?? 0));
        renderAppPatchingCard?.();
      } catch (e) { toast(e.message); }
    });
  }

  // 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export (IPAM tab)
  function renderIpamToolsPanel() {
    const t = (k, fb) => (window.LanMapCore ? window.LanMapCore.t(k, fb) : (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb));
    const view = document.getElementById("ipam-view");
    if (!view || document.getElementById("v62-ipam-tools")) return;
    const box = document.createElement("div");
    box.id = "v62-ipam-tools";
    box.className = "ipam-card";
    box.style.cssText = "margin-bottom:14px";
    box.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("network", 15)} ${esc(t("v62IpamTitle", "CIDR Subnet Calculator, Stale-IP Reclamation & DNS Zone Export"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <input id="v62-dns-dom" type="text" value="lan.local" aria-label="DNS domain" title="DNS domain" style="width:110px;font-family:monospace;font-size:11.5px" />
          <input id="v62-dns-ns" type="text" value="" placeholder="ns1 IP" aria-label="ns1 IP" title="ns1 IP" style="width:96px;font-family:monospace;font-size:11.5px" />
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=bind" download="lan.zone">BIND Zone</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=pihole" download="pihole-dnsmasq.conf">Pi-hole / dnsmasq</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=adguard" download="adguard-rewrites.txt">AdGuard</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=csv" download="dhcp-dns-export.csv">CSV</a>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <input id="v62-cidr-in" type="text" value="192.168.0.0/24" style="width:170px;font-family:monospace" />
        <input id="v62-cidr-split" type="number" min="8" max="30" placeholder="${esc(t("v62IpamSplitPh", "Split /prefix (e.g. 26)"))}" style="width:160px" />
        <button type="button" class="btn xs primary" id="v62-cidr-go">${esc(t("v62IpamCalcBtn", "Calculate"))}</button>
        <button type="button" class="btn xs" id="v62-stale-go">${esc(t("v62IpamStaleBtn", "Find Stale IPs (>60d)"))}</button>
      </div>
      <div id="v62-ipam-out" class="hint" style="margin-top:8px;font-size:12px"></div>
    `;
    view.prepend(box);
    // the zone was always lan.local with a name server that had no address
    const nsIn = box.querySelector("#v62-dns-ns");
    if (nsIn && !nsIn.value) nsIn.value = String(window.LanMapApp?.getData?.()?.meta?.gateway || "");
    const syncDnsLinks = () => {
      const dom = encodeURIComponent((box.querySelector("#v62-dns-dom")?.value || "lan.local").trim());
      const ns = encodeURIComponent((nsIn?.value || "").trim());
      box.querySelectorAll('a[href^="/api/v62/ipam/export-dns"]').forEach((a) => {
        const fmt = new URL(a.href, location.origin).searchParams.get("format") || "bind";
        a.href = `/api/v62/ipam/export-dns?format=${fmt}&domain=${dom}&ns=${ns}`;
      });
    };
    box.querySelector("#v62-dns-dom")?.addEventListener("input", syncDnsLinks);
    nsIn?.addEventListener("input", syncDnsLinks);
    syncDnsLinks();
    box.querySelector("#v62-cidr-go")?.addEventListener("click", async () => {
      const cidr = box.querySelector("#v62-cidr-in")?.value || "192.168.0.0/24";
      const sp = box.querySelector("#v62-cidr-split")?.value || "";
      try {
        const r = await fetchJson(`/api/v62/ipam/calc?cidr=${encodeURIComponent(cidr)}&split=${encodeURIComponent(sp)}`);
        box.querySelector("#v62-ipam-out").innerHTML = `<strong>${esc(r.cidr)}</strong> · Mask <code>${esc(r.netmask)}</code> · Usable: <code>${esc(r.first_usable)} – ${esc(r.last_usable)}</code> (${r.usable_hosts} hosts)${r.split_error ? `<div style="margin-top:4px;color:var(--warn,#f59e0b)">${esc(r.split_error)}</div>` : ""}${r.subnets?.length ? `<div style="margin-top:4px">Subnets (${r.subnet_total > r.subnets.length ? `${r.subnets.length} / ${r.subnet_total}` : r.subnets.length}): <code>${esc(r.subnets.slice(0, 16).join(", "))}</code></div>` : ""}`;
      } catch (e) { box.querySelector("#v62-ipam-out").textContent = e.message; }
    });
    box.querySelector("#v62-stale-go")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v62/ipam/stale?days=60");
        box.querySelector("#v62-ipam-out").innerHTML = r.count
          ? `Found <strong>${r.count}</strong> stale offline IP(s) (&gt;60d): ${r.items.slice(0, 10).map((x) => `<code>${esc(x.ip)}</code> (${esc(x.label)}, ${x.days_offline}d)`).join(", ")}`
          : "No stale offline reserved IPs (&gt;60d) found.";
      } catch (e) { box.querySelector("#v62-ipam-out").textContent = e.message; }
    });
  }

  // 20.10 Live PCAP + 20.13 WAN Traceroute (Uniform Launcher Card inside Tools -> NOC Utilities grid)
  function openWanTracePcapModal() {
    const t = (k, fb) => (window.LanMapCore ? window.LanMapCore.t(k, fb) : (window.LanMapI18n?.t?.(`ui.${k}`, fb) || fb));
    const wrap = document.createElement("div");
    wrap.style.cssText = "width:100%;max-width:100%;box-sizing:border-box;display:flex;flex-direction:column;gap:14px";
    wrap.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:8px">
        <div style="font-size:12.5px;font-weight:700">${esc(t("v62WanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"))}</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <input id="v62-tr-tgt" type="text" value="1.1.1.1" style="flex:1;min-width:160px;font-family:monospace" />
          <button type="button" class="btn xs primary" id="v62-tr-run" style="white-space:nowrap">${esc(t("v56RunBtn", "Run"))} WAN Traceroute</button>
        </div>
        <div id="v62-tr-out" class="hint" style="font-size:11.5px;margin:0">${esc(t("v62WanTracePcapDesc", "Pinpoint ISP hop latency spikes with visual WAN traceroute and trigger time-boxed BPF packet captures on any RMM agent."))}</div>
      </div>
      <div style="border-top:1px solid var(--border);padding-top:12px;display:flex;flex-direction:column;gap:8px">
        <div style="font-size:12.5px;font-weight:700">${esc(t("v71PcapTitle", "Live Packet Capture (PCAP)"))}</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px">
          <input id="v62-pcap-aid" type="text" placeholder="Agent ID" />
          <input id="v62-pcap-bpf" type="text" placeholder="BPF (e.g. port 443)" style="font-family:monospace" />
          <input id="v62-pcap-dur" type="number" value="20" min="10" max="60" title="Seconds (10-60)" />
        </div>
        <div>
          <button type="button" class="btn xs primary" id="v62-pcap-go">${esc(t("v71PcapGo", "Queue PCAP Capture"))}</button>
        </div>
        <div id="v62-pcap-out" class="hint" style="font-size:11.5px;margin:0"></div>
      </div>
    `;
    window.LanMapUI?.openModal?.({ title: t("v62WanTracePcapTitle", "Visual WAN Traceroute & Live PCAP"), icon: "activity", maxWidth: "620px", content: wrap });
    wrap.querySelector("#v62-tr-run")?.addEventListener("click", async () => {
      const out = wrap.querySelector("#v62-tr-out");
      out.textContent = "Running traceroute...";
      try {
        const r = await fetchJson("/api/v62/wan-trace/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ target: wrap.querySelector("#v62-tr-tgt")?.value || "1.1.1.1" }) });
        out.innerHTML = (r.hops || []).length
          ? (r.hops || []).map((h) => `<div>#${h.hop} <code>${esc(h.ip)}</code> · <span class="badge">${esc(h.segment)}</span> · ${h.rtt_ms}ms ${h.spike ? '<span class="badge err">SPIKE</span>' : ""}</div>`).join("")
          : "No hops returned.";
      } catch (e) { out.textContent = e.message; }
    });
    wrap.querySelector("#v62-pcap-go")?.addEventListener("click", async () => {
      const out = wrap.querySelector("#v62-pcap-out");
      try {
        const r = await fetchJson("/api/v62/pcap/start", { method: "POST", headers: authHeaders(), body: JSON.stringify({ agent_id: wrap.querySelector("#v62-pcap-aid")?.value || "", bpf_filter: wrap.querySelector("#v62-pcap-bpf")?.value || "", duration_sec: Number(wrap.querySelector("#v62-pcap-dur")?.value || 20) }) });
        out.innerHTML = `Queued <code>${esc(r.capture?.capture_id)}</code>: <code>${esc(r.capture?.command)}</code>`;
      } catch (e) { out.textContent = e.message; }
    });
  }

  window.LanMapV62 = { openWanTracePcapModal };

  function init() {
    renderPrivateCaCard();
    renderAppPatchingCard();
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { renderPrivateCaCard(); renderAppPatchingCard(); }, 160));
    document.getElementById("tab-ipam")?.addEventListener("click", () => setTimeout(renderIpamToolsPanel, 150));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 260));
  else setTimeout(init, 260);
})();
