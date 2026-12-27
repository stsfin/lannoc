/* Z9 Control Center — The settings card that shows the newest speed test, fibre values and log entries. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, fetchJson, serverText, redrawCard } = window.LanMapCore;

  function mountDigestCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    if (document.getElementById("settings-v35-digest-card")) return;
    const card = document.createElement("div");
    card.className = "settings-card";
    card.id = "settings-v35-digest-card";
    card.dataset.v26Cat = "backups";
    grid.appendChild(card);
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>${ico("barChart", 16)} ${esc(t("v35DigestTitle", "Speedtest, Fiber & Audit Digest Preview"))}</h2>
        <button type="button" class="btn xs primary" id="v35-dig-btn">${esc(t("v35DigestBtn", "Preview Digest"))}</button>
      </div>
      <p class="hint">${esc(t("v35DigestHint", "The latest speed test, the light level of the fibre terminal and the newest audit log entries of Business Mode in one place."))}</p>
      <div id="v35-dig-out" class="hint" style="font-size:11.5px"></div>
    `;
    card.querySelector("#v35-dig-btn")?.addEventListener("click", async () => {
      const out = card.querySelector("#v35-dig-out");
      if (out) out.textContent = t("v24Loading", "Loading…");
      try {
        const d = await fetchJson("/api/v35/digest-preview");
        const parts = [];
        const say = serverText;
        if (d.latestSpeedtest) parts.push(say("digSpeed", "Speed test {ts}: {down} Mbps down, {ping} ms", { ts: window.LanMapI18n.formatDateTime(d.latestSpeedtest.ts), down: d.latestSpeedtest.downMbps, ping: d.latestSpeedtest.pingMs ?? "—" }));
        if (d.fiberOnt && d.fiberOnt.ok) parts.push(say("digFibre", "Fibre: {state}, received light {rx} dBm", { state: d.fiberOnt.linkUp === true ? t("svcUpWord", "up") : d.fiberOnt.linkUp === false ? t("svcDownWord", "down") : d.fiberOnt.ponState || t("v69StUnknown", "Unknown"), rx: d.fiberOnt.rxDbm ?? "—" }));
        if (Array.isArray(d.recentAudit) && d.recentAudit.length) parts.push(say("digAudit", "Audit log entries: {n}", { n: d.recentAudit.length }));
        if (out) out.innerHTML = parts.map((x) => `<div>${esc(x)}</div>`).join("") || esc(t("digNone", "There is no speed test, fibre or audit log data yet."));
      } catch (e) {
        if (out) out.textContent = "❌ " + trMsg(e.message);
      }
    });
  }

  function boot() {
    mountDigestCard();
    window.addEventListener("lanmap:langchange", () => redrawCard("settings-v35-digest-card", mountDigestCard));
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
