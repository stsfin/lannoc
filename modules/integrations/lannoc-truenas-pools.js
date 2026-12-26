/* Z9 Control Center — The card TrueNAS Storage Pools & ZFS Health on the Stats page. */
(() => {
  "use strict";

  const { t, esc, trMsg, fetchJson, ico } = window.LanMapCore;

  function fmtBytes(b) {
    const n = Number(b) || 0;
    if (n >= 1e12) return `${(n / 1e12).toFixed(2)} TB`;
    if (n >= 1e9) return `${(n / 1e9).toFixed(1)} GB`;
    if (n >= 1e6) return `${(n / 1e6).toFixed(0)} MB`;
    return `${n} B`;
  }

  function mountZfsCard() {
    const statsGrid = document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v29-zfs-card")) return;
    const card = document.createElement("div");
    card.id = "v29-zfs-card";
    card.className = "v24-card hidden";
    card.innerHTML = `
      <div class="v24-head">
        <h3>${ico("hardDrive", 16)} ${esc(t("v29ZfsTitle", "TrueNAS Storage Pools & ZFS Health"))}</h3>
        <button type="button" class="btn xs" id="v29-zfs-refresh">${ico("refresh", 12)} ${esc(t("v24RefreshBtn", "Refresh"))}</button>
      </div>
      <div id="v29-zfs-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);
    card.querySelector("#v29-zfs-refresh")?.addEventListener("click", loadZfsPools);
  }

  async function loadZfsPools() {
    const card = document.getElementById("v29-zfs-card");
    const body = document.getElementById("v29-zfs-body");
    if (!card || !body) return;
    try {
      const j = await fetchJson("/api/v29/truenas-pools");
      if (!j.configured) {
        card.classList.add("hidden");
        return;
      }
      card.classList.remove("hidden");
      if (!j.ok) {
        body.innerHTML = `<div class="v24-pill warn">⚠ ${esc(trMsg(j.error || "Unavailable"))}</div>`;
        return;
      }
      const pools = j.pools || [];
      if (!pools.length) {
        body.innerHTML = `<div class="hint">${esc(t("v29ZfsEmpty", "No ZFS pools reported."))}</div>`;
        return;
      }
      const trZfs = (raw) => {
        const up = String(raw || "").trim().toUpperCase();
        if (up === "ONLINE") return t("v29ZfsOnline", "ONLINE");
        if (up === "DEGRADED") return t("v29ZfsDegraded", "DEGRADED");
        if (up === "FAULTED") return t("v29ZfsFaulted", "FAULTED");
        if (up === "OFFLINE") return t("v29ZfsOffline", "OFFLINE");
        if (up === "FINISHED") return t("v29ZfsFinished", "FINISHED");
        if (up === "SCANNING") return t("v29ZfsScanning", "SCANNING");
        return String(raw || "");
      };
      body.innerHTML = pools.map((p) => {
        const col = !p.healthy || p.status !== "ONLINE" ? "#ef4444" : p.usedPct >= 85 ? "#f59e0b" : "#34d399";
        const pillCls = p.healthy && p.status === "ONLINE" ? "ok" : "err";
        return `
          <div style="padding:8px 10px;border-radius:8px;border:1px solid rgba(148,163,184,0.18);background:var(--panel2);margin-bottom:8px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <strong>${esc(p.name)}</strong>
              <span class="v24-pill ${pillCls}">${esc(trZfs(p.status))}</span>
            </div>
            <div style="height:7px;border-radius:999px;background:rgba(148,163,184,0.2);overflow:hidden;margin:6px 0">
              <div style="height:100%;width:${Math.min(100, p.usedPct)}%;background:${col}"></div>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--muted,#94a3b8)">
              <span>${fmtBytes(p.usedBytes)} / ${fmtBytes(p.sizeBytes)} (${p.usedPct}%)</span>
              <span>${esc(t("v29ZfsFree", "Free"))}: ${fmtBytes(p.freeBytes)}${p.scrubState ? ` · ${esc(t("v29ZfsScrub", "Scrub"))}: ${esc(trZfs(p.scrubState))}` : ""}</span>
            </div>
          </div>
        `;
      }).join("");
    } catch (e) {  // before the first answer it isn't known whether there is a TrueNAS at all
      if (!card.classList.contains("hidden")) body.textContent = `⚠ ${trMsg(e.message)}`;
    }
  }

  function boot() {
    mountZfsCard();
    loadZfsPools();
    window.addEventListener("lanmap:signed-in", loadZfsPools);
    window.addEventListener("lanmap:langchange", () => {
      document.getElementById("v29-zfs-card")?.remove();
      mountZfsCard();
      loadZfsPools();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
