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
      card.className = "settings-card";
      card.dataset.v26Cat = "security";
      card.dataset.settingsCat = "security";
      card.style.display = "none";
      grid.appendChild(card);
    }
    let st = { initialized: false, certs: [] };
    try { st = await fetchJson("/api/v62/ca/status"); } catch (_) {}
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("lock", 16)} Internal Private CA &amp; LAN SSL/TLS Auto-Cert Manager</h3>
        <span class="badge ${st.initialized ? "ok" : ""}">${st.initialized ? "Active CA" : "Not Initialized"}</span>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">Mint and track internal HTTPS certificates for switches, iLO, Proxmox, NAS, and printers alongside Let's Encrypt ACME.</div>
      ${!st.initialized ? `
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="v62-ca-cn" type="text" value="LAN NOC Internal Root CA" style="flex:1;min-width:200px" />
          <button type="button" class="btn xs primary" id="v62-ca-init">Initialize Root CA</button>
        </div>
      ` : `
        <div class="hint" style="font-size:11.5px;margin-bottom:8px">Root CA: <strong>${esc(st.root_cn)}</strong> · Serial <code>${esc(st.serial)}</code> · Expires ${esc((st.expires_at || "").slice(0, 10))}</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">
          <input id="v62-crt-cn" type="text" placeholder="CN (e.g. proxmox.lan.local)" style="flex:1;min-width:170px" />
          <input id="v62-crt-sans" type="text" placeholder="SANs (comma-sep IPs/DNS)" style="flex:1;min-width:170px" />
          <button type="button" class="btn xs primary" id="v62-crt-issue">Issue Cert</button>
        </div>
        <div style="display:flex;flex-direction:column;gap:4px">
          ${(st.certs || []).slice(0, 8).map((c) => `
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px">
              <div><strong>${esc(c.common_name)}</strong> <span class="badge ${c.status === "active" ? "ok" : "err"}">${esc(c.status)}</span> <span class="hint">exp ${esc((c.expires_at || "").slice(0, 10))}</span></div>
              ${c.status === "active" ? `<button type="button" class="btn xs v62-crt-rev" data-cid="${esc(c.cert_id)}">Revoke</button>` : ""}
            </div>`).join("") || `<div class="hint" style="font-size:11.5px">No internal certificates issued yet.</div>`}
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
      card.className = "settings-card";
      card.dataset.v26Cat = "rmm";
      card.dataset.settingsCat = "rmm";
      card.style.display = "none";
      grid.appendChild(card);
    }
    let pol = { enabled: true, apps: [] };
    try { pol = await fetchJson("/api/v62/app-patching/policy"); } catch (_) {}
    card.innerHTML = `
      <div class="settings-card-head">
        <h3>${ico("download", 16)} Third-Party App Auto-Patching (winget / apt / brew)</h3>
        <label class="check-row" style="font-size:12px"><input type="checkbox" id="v62-ap-en" ${pol.enabled ? "checked" : ""} /> Enabled</label>
      </div>
      <div class="hint" style="font-size:12px;margin-bottom:8px">Automatically keep common third-party apps updated across endpoints with per-app Allow/Block rules and CVE urgency badges.</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:6px;margin-bottom:8px">
        ${(pol.apps || []).map((a) => `
          <label class="check-row" style="padding:5px 8px;border:1px solid var(--border);border-radius:7px;font-size:11.5px;justify-content:space-between">
            <span><input type="checkbox" class="v62-ap-cb" data-aid="${esc(a.id)}" ${a.rule !== "block" ? "checked" : ""} /> ${esc(a.name)}</span>
            <span class="badge ${a.cve_urgency === "high" ? "err" : ""}" style="font-size:9.5px">${esc(a.cve_urgency || "med")}</span>
          </label>`).join("")}
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v62-ap-save">Save App Policy</button>
        <button type="button" class="btn xs" id="v62-ap-dry">Preview Patch Commands (Dry-Run)</button>
      </div>
    `;
    card.querySelector("#v62-ap-save")?.addEventListener("click", async () => {
      const rules = {};
      card.querySelectorAll(".v62-ap-cb").forEach((cb) => { rules[cb.dataset.aid] = cb.checked ? "allow" : "block"; });
      try {
        await fetchJson("/api/v62/app-patching/policy", { method: "POST", headers: authHeaders(), body: JSON.stringify({ enabled: Boolean(card.querySelector("#v62-ap-en")?.checked), rules }) });
        toast("Third-party app patching policy saved");
      } catch (e) { toast(e.message); }
    });
    card.querySelector("#v62-ap-dry")?.addEventListener("click", async () => {
      try {
        const r = await fetchJson("/api/v62/app-patching/run", { method: "POST", headers: authHeaders(), body: JSON.stringify({ os: "windows", dry_run: true }) });
        toast(`Ready: ${r.allowed_count} allowed app(s), ${r.blocked_count} blocked`);
      } catch (e) { toast(e.message); }
    });
  }

  // 20.15 IPAM Subnet Calculator, Stale-IP Reclamation & DNS Zone Export (IPAM tab)
  function renderIpamToolsPanel() {
    const view = document.getElementById("ipam-view");
    if (!view || document.getElementById("v62-ipam-tools")) return;
    const box = document.createElement("div");
    box.id = "v62-ipam-tools";
    box.className = "ipam-card";
    box.style.cssText = "margin-bottom:14px";
    box.innerHTML = `
      <div class="settings-card-head" style="margin-bottom:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("grid", 15)} CIDR Subnet Calculator, Stale-IP Reclamation &amp; DNS Zone Export</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=bind" download="lan.zone">BIND Zone</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=pihole" download="pihole-dnsmasq.conf">Pi-hole / dnsmasq</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=adguard" download="adguard-rewrites.txt">AdGuard</a>
          <a class="btn xs" href="/api/v62/ipam/export-dns?format=csv" download="dhcp-dns-export.csv">CSV</a>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <input id="v62-cidr-in" type="text" value="192.168.0.0/24" style="width:170px;font-family:monospace" />
        <input id="v62-cidr-split" type="number" min="8" max="30" placeholder="Split /prefix (e.g. 26)" style="width:160px" />
        <button type="button" class="btn xs primary" id="v62-cidr-go">Calculate</button>
        <button type="button" class="btn xs" id="v62-stale-go">Find Stale IPs (&gt;60d)</button>
      </div>
      <div id="v62-ipam-out" class="hint" style="margin-top:8px;font-size:12px"></div>
    `;
    view.prepend(box);
    box.querySelector("#v62-cidr-go")?.addEventListener("click", async () => {
      const cidr = box.querySelector("#v62-cidr-in")?.value || "192.168.0.0/24";
      const sp = box.querySelector("#v62-cidr-split")?.value || "";
      try {
        const r = await fetchJson(`/api/v62/ipam/calc?cidr=${encodeURIComponent(cidr)}&split=${encodeURIComponent(sp)}`);
        box.querySelector("#v62-ipam-out").innerHTML = `<strong>${esc(r.cidr)}</strong> · Mask <code>${esc(r.netmask)}</code> · Usable: <code>${esc(r.first_usable)} – ${esc(r.last_usable)}</code> (${r.usable_hosts} hosts)${r.subnets?.length ? `<div style="margin-top:4px">Subnets (${r.subnets.length}): <code>${esc(r.subnets.slice(0, 16).join(", "))}</code></div>` : ""}`;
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
    const wrap = document.createElement("div");
    wrap.style.cssText = "min-width:min(560px,88vw);display:flex;flex-direction:column;gap:12px";
    wrap.innerHTML = `
      <div>
        <div style="font-size:12px;font-weight:700;margin-bottom:6px">Visual WAN Traceroute &amp; Hop Bottleneck Detector</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:6px">
          <input id="v62-tr-tgt" type="text" value="1.1.1.1" style="width:180px;font-family:monospace" />
          <button type="button" class="btn xs primary" id="v62-tr-run">Run WAN Traceroute</button>
        </div>
        <div id="v62-tr-out" class="hint" style="font-size:11.5px">Pinpoint where latency spikes start (LAN vs ISP First Hop vs IXP/Transit vs Destination).</div>
      </div>
      <div style="border-top:1px solid var(--border);padding-top:10px">
        <div style="font-size:12px;font-weight:700;margin-bottom:6px">Agent-Assisted Live Packet Capture (PCAP)</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <input id="v62-pcap-aid" type="text" placeholder="Agent ID" style="width:140px" />
          <input id="v62-pcap-bpf" type="text" placeholder="BPF filter (e.g. port 443)" style="flex:1;min-width:150px;font-family:monospace" />
          <input id="v62-pcap-dur" type="number" value="20" min="10" max="60" style="width:70px" title="Seconds (10-60)" />
          <button type="button" class="btn xs primary" id="v62-pcap-go">Queue PCAP Capture</button>
        </div>
        <div id="v62-pcap-out" class="hint" style="font-size:11.5px;margin-top:6px"></div>
      </div>
    `;
    window.LanMapUI?.openModal?.({ title: "Visual WAN Traceroute & Live PCAP", icon: "activity", content: wrap });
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

  function renderToolsV62Panel() {
    const body = document.getElementById("v47-tools-body");
    if (!body || document.getElementById("v62-tools-panel")) return;
    // Mount inside the 4-column NOC Utilities launcher grid so it matches every other tool card
    const grid = body.querySelector("div[style*='grid-template-columns']") || body;
    const card = document.createElement("div");
    card.id = "v62-tools-panel";
    card.className = "settings-card";
    card.style.cssText = "margin:0;display:flex;flex-direction:column;justify-content:space-between;gap:8px";
    card.innerHTML = `
      <div>
        <div style="font-weight:700;font-size:13px;display:inline-flex;align-items:center;gap:6px;margin-bottom:6px">${ico("activity", 15)} Visual WAN Traceroute &amp; Live PCAP</div>
        <div class="v26-links-row" style="font-size:11px;margin-bottom:6px;color:var(--muted)">
          Links: <a href="#settings-network" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">Routers, Modems &amp; DNS ↗</a>
          <a href="#settings-rmm" class="badge" onclick="document.getElementById('tab-settings')?.click();return false">MSP &amp; RMM ↗</a>
        </div>
        <div class="hint" style="font-size:11.5px">Pinpoint ISP hop latency spikes with visual WAN traceroute and trigger time-boxed BPF packet captures on any RMM agent.</div>
      </div>
      <div>
        <button type="button" class="btn xs primary" id="v62-open-tr-pcap">↗ Open Modal</button>
      </div>
    `;
    grid.appendChild(card);
    card.querySelector("#v62-open-tr-pcap")?.addEventListener("click", openWanTracePcapModal);
  }

  function init() {
    renderPrivateCaCard();
    renderAppPatchingCard();
    document.getElementById("tab-settings")?.addEventListener("click", () => setTimeout(() => { renderPrivateCaCard(); renderAppPatchingCard(); }, 160));
    document.getElementById("tab-ipam")?.addEventListener("click", () => setTimeout(renderIpamToolsPanel, 150));
    document.getElementById("tab-tools")?.addEventListener("click", () => setTimeout(renderToolsV62Panel, 150));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(init, 260));
  else setTimeout(init, 260);
})();
