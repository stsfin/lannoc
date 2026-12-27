/* Z9 Control Center — The bar at the top of the IPAM page: how full each network is, the next free address, NetBox CSV. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson } = window.LanMapCore;

  async function refreshIpamProBar() {
    const view = document.getElementById("ipam-view");
    if (!view) return;
    let bar = document.getElementById("v38-ipam-pro-bar");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "v38-ipam-pro-bar";
      bar.className = "settings-card";
      bar.style.cssText = "max-width:1240px;margin:0 auto 14px;box-sizing:border-box";
      view.prepend(bar);
    }
    try {
      const d = await fetchJson("/api/v38/ipam/summary");
      const subs = d.subnets || [];
      const conflicts = d.conflicts || [];
      const flaps = d.macFlaps || [];
      const subHtml = subs.map((s) => `
        <div style="flex:1;min-width:220px;padding:8px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface)">
          <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px">
            <b>${esc(s.cidr)}</b>
            <span>${s.used}/${s.size ?? 254} (${s.pct}%)</span>
          </div>
          <div style="height:6px;border-radius:99px;background:rgba(148,163,184,.2);overflow:hidden;margin-bottom:6px">
            <div style="height:100%;width:${Math.min(100, s.pct)}%;background:${s.pct > 85 ? "#ef4444" : s.pct > 65 ? "#f59e0b" : "#22c55e"}"></div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;font-size:11px">
            <span class="hint">${esc(t("v38IpamNextFree", "Next free"))}: <code>${esc(s.nextFreeIp || "—")}</code></span>
            ${s.nextFreeIp ? `<button type="button" class="btn xs v38-ipam-alloc" data-ip="${esc(s.nextFreeIp)}">⚡ ＋</button>` : ""}
          </div>
        </div>
      `).join("");
      const warnHtml = (conflicts.length || flaps.length)
        ? `<div style="margin-top:8px;font-size:11.5px;color:var(--amber)">⚠️ ${conflicts.length ? `${esc(t("v38IpamConflicts", "IP Conflicts"))}: ${conflicts.map((c) => `${esc(c.ip)} (${esc(c.devices.join(", "))})`).join(" · ")}` : ""} ${flaps.length ? `${esc(t("v38IpamMacFlaps", "Duplicate MACs"))}: ${flaps.map((f) => `${esc(f.mac)} → ${esc(f.ips.join("/"))}`).join(" · ")}` : ""}</div>`
        : "";
      bar.innerHTML = `
        <div class="settings-card-head" style="margin-bottom:8px">
          <h2>🔢 ${esc(t("v38IpamProTitle", "IPAM Pro — Utilization, Next Free IP & NetBox CSV"))}</h2>
          <div style="display:flex;gap:6px">
            <a href="/api/v38/ipam/netbox.csv" class="btn xs" style="text-decoration:none">⬇ NetBox CSV</a>
            <button type="button" class="btn xs" id="v38-ipam-imp">⬆ ${esc(t("v38IpamImpBtn", "Import CSV"))}</button>
            <input type="file" id="v38-ipam-file" accept=".csv,text/csv" style="display:none" />
          </div>
        </div>
        <div style="display:flex;gap:10px;flex-wrap:wrap">${subHtml || `<span class="hint">—</span>`}</div>
        ${warnHtml}
        <div class="hint" id="v38-ipam-msg" style="margin-top:4px"></div>
      `;
      bar.querySelectorAll(".v38-ipam-alloc").forEach((b) => {
        b.addEventListener("click", () => {
          const ip = b.dataset.ip;
          if (navigator.clipboard) navigator.clipboard.writeText(ip).catch(() => {});
          const m = bar.querySelector("#v38-ipam-msg");
          if (m) m.textContent = `⚡ ${t("v38IpamCopied", "Next free IP copied")}: ${ip}`;
        });
      });
      const fileIn = bar.querySelector("#v38-ipam-file");
      bar.querySelector("#v38-ipam-imp")?.addEventListener("click", () => fileIn?.click());
      fileIn?.addEventListener("change", async () => {
        const f = fileIn.files?.[0];
        if (!f) return;
        const txt = await f.text();
        const m = bar.querySelector("#v38-ipam-msg");
        if (m) m.textContent = t("v24Loading", "Loading…");
        try {
          const res = await fetchJson("/api/v38/ipam/import-csv", { method: "POST", headers: authHeaders(), body: JSON.stringify({ csv: txt }) });
          const done = `${t("addedWord", "added")}: ${res.added} · ${t("updatedWord", "updated")}: ${res.updated}`;
          if (m) m.textContent = `✅ ${done}`;
          await refreshIpamProBar();
          const m2 = document.getElementById("v38-ipam-msg");
          if (m2) m2.textContent = `✅ ${done}`;
        } catch (e) {
          if (m) m.textContent = "❌ " + e.message;
        }
      });
    } catch (e) {
      bar.innerHTML = `<div class="hint">❌ ${esc(e.message)}</div>`;
    }
  }

  function boot() {
    document.getElementById("tab-ipam")?.addEventListener("click", refreshIpamProBar);
    window.addEventListener("lanmap:langchange", refreshIpamProBar);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
