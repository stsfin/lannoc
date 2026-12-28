/* Z9 Control Center — Address tools on the IPAM page: a subnet calculator, addresses that have been offline for long, and the DNS export. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, authHeaders, fetchJson, errorFrom, saveFile, drawCard, press } = window.LanMapCore;

  function mountIpamTools() {
    const view = document.getElementById("ipam-view");
    if (!view) return;
    let box = document.getElementById("v62-ipam-tools");
    if (!box) {
      box = document.createElement("div");
      box.id = "v62-ipam-tools";
      box.className = "ipam-card";
      box.style.cssText = "margin-bottom:14px";
      view.prepend(box);
    }
    const gateway = String(window.LanMapApp?.getData?.()?.meta?.gateway || "");
    const network = /^\d+\.\d+\.\d+\.\d+$/.test(gateway) ? gateway.replace(/\d+$/, "0/24") : "";
    drawCard(box, `
      <div class="settings-card-head" style="margin-bottom:8px">
        <h3 style="margin:0;display:inline-flex;align-items:center;gap:6px">${ico("network", 15)} ${esc(t("v62IpamTitle", "CIDR Subnet Calculator, Stale-IP Reclamation & DNS Zone Export"))}</h3>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
          <input id="v62-dns-dom" type="text" value="lan.local" aria-label="${esc(t("ipamDomain", "DNS domain"))}" title="${esc(t("ipamDomain", "DNS domain"))}" style="width:110px;font-family:monospace;font-size:11.5px" />
          <input id="v62-dns-ns" type="text" value="${esc(gateway)}" placeholder="ns1" aria-label="${esc(t("ipamNsIp", "IP address of the name server"))}" title="${esc(t("ipamNsIp", "IP address of the name server"))}" style="width:96px;font-family:monospace;font-size:11.5px" />
          <button type="button" class="btn xs" data-dns="bind" data-file="lan.zone">BIND</button>
          <button type="button" class="btn xs" data-dns="pihole" data-file="pihole-dnsmasq.conf">Pi-hole / dnsmasq</button>
          <button type="button" class="btn xs" data-dns="adguard" data-file="adguard-rewrites.txt">AdGuard</button>
          <button type="button" class="btn xs" data-dns="csv" data-file="dhcp-dns-export.csv">CSV</button>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <input id="v62-cidr-in" type="text" value="${esc(network)}" placeholder="10.0.0.0/24" aria-label="CIDR" style="width:170px;font-family:monospace" />
        <input id="v62-cidr-split" type="number" min="1" max="128" placeholder="${esc(t("v62IpamSplitPh", "Split /prefix (e.g. 26)"))}" style="width:160px" />
        <button type="button" class="btn xs primary" id="v62-cidr-go">${esc(t("v62IpamCalcBtn", "Calculate"))}</button>
        <button type="button" class="btn xs" id="v62-stale-go">${esc(t("v62IpamStaleBtn", "Find Stale IPs (>60d)"))}</button>
      </div>
      <div id="v62-ipam-out" class="hint" role="status" style="margin-top:8px;font-size:12px"></div>
    `);
    const val = (id) => box.querySelector(`#v62-${id}`).value.trim();
    // Runs a button's work and shows its answer, HTML, or what went wrong.
    const work = (el, fn) => press(el, async () => {
      const out = box.querySelector("#v62-ipam-out");
      try { out.innerHTML = await fn(); } catch (e) { out.textContent = `❌ ${trMsg(e.message)}`; }
    });
    box.querySelectorAll("[data-dns]").forEach((b) => work(b, async () => {
      const q = new URLSearchParams({ format: b.dataset.dns, domain: val("dns-dom") || "lan.local", ns: val("dns-ns") });
      const r = await fetch(`/api/v62/ipam/export-dns?${q}`, { headers: authHeaders() });
      if (!r.ok) throw errorFrom(await r.json().catch(() => ({})), r.status);
      saveFile(b.dataset.file, await r.blob());
      return "";
    }));
    work(box.querySelector("#v62-cidr-go"), async () => {
      const r = await fetchJson(`/api/v62/ipam/calc?cidr=${encodeURIComponent(val("cidr-in"))}&split=${encodeURIComponent(val("cidr-split"))}`, { headers: authHeaders() });
      const splitErr = r.split_error ? window.LanMapCore.serverText(r.split_error_key, r.split_error, r.split_error_params) : "";
      return `<strong>${esc(r.cidr)}</strong> · ${esc(t("ipamRange", "Mask {mask} · usable {first} – {last} · {n} hosts", { mask: r.netmask, first: r.first_usable, last: r.last_usable, n: r.usable_text }))}${splitErr ? `<div style="margin-top:4px;color:var(--warn,#f59e0b)">${esc(splitErr)}</div>` : ""}${r.subnets?.length ? `<div style="margin-top:4px">${esc(t("ipamNets", "Subnets: {n}", { n: r.subnet_total }))} · <code>${esc(r.subnets.slice(0, 16).join(", "))}${r.subnet_total > 16 ? ", …" : ""}</code></div>` : ""}`;
    });
    work(box.querySelector("#v62-stale-go"), async () => {
      const r = await fetchJson("/api/v62/ipam/stale?days=60", { headers: authHeaders() });
      return r.count
          ? `${esc(t("ipamStale", "Offline for more than 60 days: {n}", { n: r.count }))} · ${r.items.slice(0, 10).map((x) => `<code>${esc(x.ip)}</code> (${esc(x.label)}, ${esc(t("ipamDays", "{n} days", { n: x.days_offline }))})`).join(", ")}${r.count > 10 ? ", …" : ""}`
          : esc(t("ipamNoStale", "No address has been offline for more than 60 days."));
    });
  }

  mountIpamTools();
  document.getElementById("tab-ipam")?.addEventListener("click", () => setTimeout(mountIpamTools, 150));
  window.addEventListener("lanmap:langchange", () => { if (document.getElementById("v62-ipam-tools")) mountIpamTools(); });
})();
