/* Z9 Control Center — The settings card for switching a smart plug off and on again, and the plugs linked to devices. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, sendUnlessLocked } = window.LanMapCore;

  function mountPowerCycleCard() {
    const grid = document.querySelector("#settings-view .settings-grid");
    if (!grid) return;
    let card = document.getElementById("settings-v33-power-card");
    if (!card) {
      card = document.createElement("div");
      card.className = "settings-card";
      card.id = "settings-v33-power-card";
      card.dataset.v26Cat = "automation";
      grid.appendChild(card);
    }
    card.innerHTML = `
      <div class="settings-card-head">
        <h2>🔌 ${esc(t("v33PowerTitle", "Smart Plug Power-Cycle Automation"))}</h2>
      </div>
      <p class="hint">${esc(t("v33PowerHint", "Safely hard power-cycle a hung modem, ONT, or server via a Shelly Gen1/Gen2 smart plug IP or a Home Assistant switch entity."))}</p>
      <div class="v24-row">
        <select id="v33-pwr-kind" style="width:155px">
          <option value="shelly">Shelly Smart Plug (IP)</option>
          <option value="ha">Home Assistant (switch.*)</option>
        </select>
        <input id="v33-pwr-target" type="text" placeholder="192.168.1.42 / switch.modem_plug" style="flex:1;min-width:160px" />
        <input id="v33-pwr-delay" type="number" min="2" max="30" value="5" style="width:62px" title="${esc(t("plugSecondsOff", "Seconds without power"))}" />
        <button type="button" class="btn xs primary" id="v33-pwr-go">⚡ ${esc(t("v33PowerBtn", "Power-Cycle"))}</button>
      </div>
      <div class="hint" id="v33-pwr-msg" style="margin-top:6px"></div>
      <div style="margin-top:14px;padding-top:12px;border-top:1px solid var(--border)">
        <div style="font-weight:700;font-size:12px;margin-bottom:4px">🔒 ${esc(t("plugLinksHeading", "Powered device links"))}</div>
        <p class="hint" style="margin:0 0 8px">${esc(t("plugLinksHint", "Link a smart plug to the map device it powers so a War Room lock on that device also blocks power-cycling its plug."))}</p>
        <div class="v24-row">
          <input id="v33-plug-link-target" type="text" placeholder="${esc(t("plugLinksTargetPh", "Plug IP or switch.*"))}" style="flex:1;min-width:140px" />
          <select id="v33-plug-link-node" style="flex:1;min-width:160px"></select>
          <button type="button" class="btn xs primary" id="v33-plug-link-save">${esc(t("plugLinksAddBtn", "Link"))}</button>
          <button type="button" class="btn xs" id="v33-plug-meter-read">⚡ ${esc(t("plugMeterReadBtn", "Read Kasa Meter"))}</button>
        </div>
        <div id="v33-plug-links-list" style="margin-top:8px"></div>
        <div class="hint" id="v33-plug-links-msg" style="margin-top:4px"></div>
      </div>
    `;
    const refreshPlugLinks = async () => {
      const sel = card.querySelector("#v33-plug-link-node");
      const listEl = card.querySelector("#v33-plug-links-list");
      const msgEl = card.querySelector("#v33-plug-links-msg");
      const nodes = (window.LanMapApp?.getData?.()?.nodes || window.topologyData?.nodes || []).filter((n) => n && n.id);
      const nodeLabel = new Map(nodes.map((n) => [String(n.id), String(n.label || n.name || n.id)]));
      if (sel) {
        const cur = sel.value;
        sel.innerHTML = `<option value="">${esc(t("plugLinksSelectDev", "Choose powered device…"))}</option>` +
          nodes.slice().sort((a, b) => String(a.label || a.id).localeCompare(String(b.label || b.id)))
            .map((n) => `<option value="${esc(n.id)}">${esc(n.label || n.name || n.id)}${n.ip || (n.ips && n.ips[0]) ? ` (${esc(n.ip || n.ips[0])})` : ""}</option>`).join("");
        if (cur) sel.value = cur;
      }
      if (!listEl) return;
      try {
        const [res, mres] = await Promise.all([
          fetchJson("/api/v53/warroom/plug-links", { headers: authHeaders() }),
          fetchJson("/api/v62/smart-plugs/meters", { headers: authHeaders() }).catch(() => ({ meters: [] })),
        ]);
        const links = (res && typeof res.plugLinks === "object" && res.plugLinks) ? res.plugLinks : {};
        const meterByPlug = new Map(((mres && mres.meters) || []).map((m) => [String(m.plugId), m]));
        const entries = Object.entries(links);
        if (!entries.length) {
          listEl.innerHTML = `<div class="hint">${esc(t("plugLinksEmpty", "No smart plug links saved yet."))}</div>`;
        } else {
          listEl.innerHTML = entries.map(([tgt, nid]) => {
            const m = meterByPlug.get(String(tgt));
            const meterBadge = m && (m.watts != null || m.kwhTotal != null)
              ? ` <span class="badge">${m.watts != null ? `${esc(m.watts)} W` : ""}${m.watts != null && m.kwhTotal != null ? " · " : ""}${m.kwhTotal != null ? `${esc(m.kwhTotal)} kWh` : ""}</span> <span class="hint">${esc(window.LanMapI18n?.formatDateTime?.(m.updatedAt) || m.updatedAt)}</span>`
              : "";
            return `
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:4px 6px;border:1px solid var(--border);border-radius:6px;margin-bottom:4px;font-size:12px">
              <span><code>${esc(tgt)}</code> → <strong>${esc(nodeLabel.get(String(nid)) || nid)}</strong>${meterBadge}</span>
              <button type="button" class="btn xs" data-unlink-plug="${esc(tgt)}">${esc(t("plugLinksRemoveBtn", "Unlink"))}</button>
            </div>`;
          }).join("");
          listEl.querySelectorAll("[data-unlink-plug]").forEach((btn) => {
            btn.addEventListener("click", async () => {
              const tgt = btn.getAttribute("data-unlink-plug") || "";
              try {
                await postJson("/api/v53/warroom/plug-links", { target: tgt, nodeId: "" }, authHeaders());
                if (msgEl) msgEl.textContent = "";
                await refreshPlugLinks();
              } catch (e) {
                if (msgEl) msgEl.textContent = "❌ " + (window.LanMapI18n?.translateMsg?.(e.message) || e.message);
              }
            });
          });
        }
      } catch (e) {
        listEl.innerHTML = `<div class="hint">${esc(window.LanMapI18n?.translateMsg?.(e.message) || e.message)}</div>`;
      }
    };
    card.querySelector("#v33-plug-meter-read")?.addEventListener("click", async () => {
      const host = (card.querySelector("#v33-plug-link-target")?.value || card.querySelector("#v33-pwr-target")?.value || "").trim();
      const nodeId = (card.querySelector("#v33-plug-link-node")?.value || "").trim();
      const msgEl = card.querySelector("#v33-plug-links-msg");
      if (!host) { if (msgEl) msgEl.textContent = t("errFillIn", "Fill in the field first."); return; }
      if (msgEl) msgEl.textContent = t("v24Loading", "Loading…");
      try {
        const r = await postJson("/api/v62/smart-plugs/meter-read", { kind: "kasa", host, nodeId }, authHeaders());
        if (msgEl) msgEl.textContent = `✓ ${r.label || host}: ${r.watts != null ? `${r.watts} W` : "—"}${r.kwhTotal != null ? ` · ${r.kwhTotal} kWh` : ""} (${r.historyCount || 1} ${t("plugMeterSamples", "samples")})`;
        await refreshPlugLinks();
      } catch (e) {
        if (msgEl) msgEl.textContent = "❌ " + (window.LanMapI18n?.translateMsg?.(e.message) || e.message);
      }
    });
    card.querySelector("#v33-plug-link-save")?.addEventListener("click", async () => {
      const tgtInput = card.querySelector("#v33-plug-link-target");
      const target = (tgtInput?.value || card.querySelector("#v33-pwr-target")?.value || "").trim();
      const nodeId = (card.querySelector("#v33-plug-link-node")?.value || "").trim();
      const msgEl = card.querySelector("#v33-plug-links-msg");
      if (!target || !nodeId) {
        if (msgEl) msgEl.textContent = t("plugLinksPick", "Enter the plug and choose the device it powers.");
        return;
      }
      try {
        await postJson("/api/v53/warroom/plug-links", { target, nodeId }, authHeaders());
        if (tgtInput) tgtInput.value = "";
        if (msgEl) msgEl.textContent = "";
        await refreshPlugLinks();
      } catch (e) {
        if (msgEl) msgEl.textContent = "❌ " + (window.LanMapI18n?.translateMsg?.(e.message) || e.message);
      }
    });
    refreshPlugLinks();
    card.querySelector("#v33-pwr-go")?.addEventListener("click", async () => {
      const target = card.querySelector("#v33-pwr-target")?.value?.trim() || "";
      const kind = card.querySelector("#v33-pwr-kind")?.value || "shelly";
      const delaySec = Number(card.querySelector("#v33-pwr-delay")?.value || 5);
      const msg = card.querySelector("#v33-pwr-msg");
      if (!target) {
        if (msg) msg.textContent = t("errFillIn", "Fill in the field first.");
        return;
      }
      if (!(await window.LanMapUI.confirm(`${t("v33PowerConfirm", "Power-cycle")} ${target} (${delaySec} s)?`, { danger: true }))) return;
      if (msg) msg.textContent = t("v24Loading", "Loading…");
      try {
        const res = await sendUnlessLocked((extra) => postJson("/api/v33/power-cycle", { kind, target, delaySec, ...extra }, authHeaders()));
        if (!res) { if (msg) msg.textContent = ""; return; }
        if (msg) msg.textContent = `✅ ${t("v33PowerOk", "Power-cycle triggered")} (${res.kind}, ${res.delaySec}s)`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + (window.LanMapI18n?.translateMsg?.(e.message) || e.message);
      }
    });
  }

  function boot() {
    mountPowerCycleCard();
    document.getElementById("tab-settings")?.addEventListener("click", mountPowerCycleCard);
    window.addEventListener("lanmap:langchange", mountPowerCycleCard);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
