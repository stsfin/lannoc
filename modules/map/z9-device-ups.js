/* Z9 Control Center — Asks a UPS (NUT) for its state, in the side panel of a device. */
(() => {
  "use strict";

  const { t, trMsg, esc, errorFrom } = window.LanMapCore;

  window.LanMapDevicePanel.add("tools", 50, {
    html(node) {
      const upsEligible = (node.ips || []).some((ip) => ip && !String(ip).includes(":")) && ["ups", "server", "router", "switch"].includes(node.category || "");
      return upsEligible ? `
        <div class="kv-box" data-panel="ups">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
            <span style="font-size:11px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:0.4px">${esc(t("ui.upsPowerTitle", "🔋 UPS / Power (NUT)"))}</span>
            <button type="button" class="btn xs" id="btn-fetch-ups">${esc(t("ui.queryNutBtn", "🔋 Query :3493"))}</button>
          </div>
          <div class="diag-output hidden" id="ups-output"></div>
        </div>
      ` : "";
    },
    bind(q, node) {
      const btnUps = q("btn-fetch-ups");
      if (btnUps) btnUps.addEventListener("click", async () => {
        const outEl = q("ups-output");
        const prev = btnUps.textContent;
        btnUps.disabled = true;
        btnUps.textContent = t("ui.queryingBtn", "⏳ Querying…");
        if (outEl) { outEl.classList.remove("hidden"); outEl.innerHTML = `<div class="hint">${esc(t("ui.queryingNutHint", "Querying NUT :3493…"))}</div>`; }
        try {
          const resp = await fetch("/api/ups-status", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ ip: window.LanMapDiagnostics.ip(q, node), port: 3493, upsName: "ups" })
          });
          const res = await resp.json().catch(() => ({}));
          if (!resp.ok || !res.ok) throw errorFrom(res, resp.status);
          const onBatt = String(res.status || "").split(" ").includes("OB");
          const rtMin = res.runtimeSec != null ? `${Math.round(res.runtimeSec / 60)} min` : "—";
          if (outEl) {
            outEl.innerHTML =
              `<div class="kv-row"><span>${esc(t("ui.statusLabel", "Status"))}</span><span style="color:${onBatt ? "var(--red)" : res.status ? "var(--green)" : "var(--muted)"};font-weight:700">${esc(res.status || "—")}</span></div>` +
              `<div class="kv-row"><span>UPS</span><span>${esc([res.ups, res.model].filter(Boolean).join(" · "))}</span></div>` +
              `<div class="kv-row"><span>${esc(t("ui.batteryLabel", "Battery"))}</span><span>${res.chargePct != null ? esc(res.chargePct) + "%" : "—"} · ${esc(rtMin)}</span></div>` +
              `<div class="kv-row"><span>${esc(t("ui.loadPowerLabel", "Load / Power"))}</span><span>${res.loadPct != null ? esc(res.loadPct) + "%" : "—"}${res.realPowerW != null ? " (" + esc(res.realPowerW) + " W)" : ""}</span></div>`;
          }
        } catch (err) {
          if (outEl) outEl.innerHTML = `<div style="color:var(--amber);font-size:11px">${esc(trMsg(err.message))}</div>`;
        } finally {
          if (btnUps.isConnected) { btnUps.disabled = false; btnUps.textContent = prev; }
        }
      });
    },
  });
})();
