/* Z9 Control Center — The card Port-Change & New-Service Diff on the Audit page. */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, ico, serverText } = window.LanMapCore;

  function mountPortDiffCard() {
    const statsGrid = document.getElementById("audit-grid") || document.getElementById("stats-grid") || document.getElementById("stats-view");
    if (!statsGrid || document.getElementById("v29-portdiff-card")) return;
    const card = document.createElement("div");
    card.id = "v29-portdiff-card";
    card.className = "v24-card";
    card.innerHTML = `
      <div class="v24-head">
        <h3>${ico("search", 16)} ${esc(t("v29PortDiffTitle", "Port-Change & New-Service Diff"))}</h3>
        <div class="v24-row" style="margin:0">
          <button type="button" class="btn xs primary" id="v29-port-save">${ico("pin", 12)} ${esc(t("v29PortSaveBase", "Save Baseline"))}</button>
          <button type="button" class="btn xs" id="v29-port-refresh" title="${esc(t("v24RefreshBtn", "Refresh"))}">${ico("refresh", 12)}</button>
        </div>
      </div>
      <div id="v29-portdiff-body" class="hint">${esc(t("v24Loading", "Loading…"))}</div>
    `;
    statsGrid.appendChild(card);
    card.querySelector("#v29-port-refresh")?.addEventListener("click", loadPortDiff);
    card.querySelector("#v29-port-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v29/port-baseline", { method: "POST", headers: authHeaders(), body: "{}" });
        loadPortDiff();
      } catch (err) {
        (window.LanMapUI ? window.LanMapUI.alert : alert)(trMsg(err.message || err));
      }
    });
  }

  async function loadPortDiff() {
    const body = document.getElementById("v29-portdiff-body");
    if (!body) return;
    try {
      const j = await fetchJson("/api/v29/port-baseline");
      if (!j.hasBaseline) {
        body.innerHTML = `<div class="hint">${esc(t("v29PortNoBase", "No port baseline saved yet. Press Save Baseline to track newly opened or closed ports across your LAN."))} ${esc(serverText("portTracked", "Devices with known ports: {n}", { n: j.trackedDevices || 0 }))}</div>`;
        return;
      }
      const changes = j.changes || [];
      if (!changes.length) {
        body.innerHTML = `<div class="v24-pill ok">✓ ${esc(t("v29PortClean", "No port changes detected since baseline"))} (${esc((window.LanMapI18n?.formatTs?.(j.savedAt) ?? (j.savedAt || "").slice(0, 16).replace("T", " ")))})</div>`;
        return;
      }
      body.innerHTML = changes.map((c) => {
        const add = (c.addedPorts || []).map((p) => `<span class="v24-pill warn">+${p}</span>`).join(" ");
        const rem = (c.removedPorts || []).map((p) => `<span class="v24-pill" style="opacity:0.7">-${p}</span>`).join(" ");
        return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 0;border-bottom:1px solid rgba(148,163,184,0.14);font-size:12px"><span><b>${esc(c.label)}</b> <small class="hint">${esc(c.ip)}${c.state === "new" ? ` · ${esc(t("portNew", "new since the baseline"))}` : c.state === "gone" ? ` · ${esc(t("portGone", "no longer on the map"))}` : ""}</small></span><div>${add} ${rem}</div></div>`;
      }).join("");
    } catch (err) {
      body.textContent = `⚠ ${trMsg(err.message || err)}`;
    }
  }

  function boot() {
    mountPortDiffCard();
    loadPortDiff();
    window.addEventListener("lanmap:signed-in", loadPortDiff);
    window.addEventListener("lanmap:langchange", () => {
      document.getElementById("v29-portdiff-card")?.remove();
      mountPortDiffCard();
      loadPortDiff();
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => setTimeout(boot, 260));
  else setTimeout(boot, 260);
})();
