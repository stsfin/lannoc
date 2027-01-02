/* Z9 Control Center — The settings card for switching a smart plug off and on again, and the plugs linked to devices. */
(() => {
  "use strict";

  const { t, esc, authHeaders, fetchJson, postJson, sendUnlessLocked } = window.Z9Core;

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
        <h2>🔌 ${esc(t("powerCycleTitle", "Smart Plug Power-Cycle Automation"))}</h2>
      </div>
      <p class="hint">${esc(t("powerCycleHint", "Safely hard power-cycle a hung modem, ONT, or server via a Shelly Gen1/Gen2 smart plug IP or a Home Assistant switch entity."))}</p>
      <div class="v24-row">
        <select id="v33-pwr-kind" style="width:155px">
          <option value="shelly">Shelly Smart Plug (IP)</option>
          <option value="ha">Home Assistant (switch.*)</option>
        </select>
        <input id="v33-pwr-target" type="text" placeholder="192.168.1.42 / switch.modem_plug" style="flex:1;min-width:160px" />
        <input id="v33-pwr-delay" type="number" min="2" max="30" value="5" style="width:62px" title="${esc(t("plugSecondsOff", "Seconds without power"))}" />
        <button type="button" class="btn xs primary" id="v33-pwr-go">⚡ ${esc(t("powerCycleBtn", "Power-Cycle"))}</button>
      </div>
      <div class="hint" id="v33-pwr-msg" style="margin-top:6px"></div>
      <div style="margin-top:14px;padding-top:12px;border-top:1px solid var(--border)">
        <div style="font-weight:700;font-size:12px;margin-bottom:4px">🔒 ${esc(t("plugLinksHeading", "Powered device links"))}</div>
        <p class="hint" style="margin:0 0 8px">${esc(t("plugLinksHint", "Link a smart plug to the map device it powers so a War Room lock on that device also blocks power-cycling its plug."))}</p>
        <div class="v24-row">
          <input id="v33-plug-link-target" type="text" placeholder="${esc(t("plugLinksTargetPh", "Plug IP or switch.*"))}" style="flex:1;min-width:130px" />
          <select id="v33-plug-meter-kind" style="width:140px">
            <option value="kasa">Kasa (TCP 9999)</option>
            <option value="klap">Kasa / Tapo (KLAP)</option>
          </select>
          <select id="v33-plug-link-node" style="flex:1;min-width:150px"></select>
          <button type="button" class="btn xs primary" id="v33-plug-link-save">${esc(t("plugLinksAddBtn", "Link"))}</button>
          <button type="button" class="btn xs" id="v33-plug-meter-read">⚡ ${esc(t("plugMeterReadBtn", "Read Meter"))}</button>
        </div>
        <div class="v24-row" style="margin-top:6px;align-items:center;flex-wrap:wrap;gap:6px">
          <label style="display:inline-flex;align-items:center;gap:4px;font-size:12px"><input id="v33-meter-auto" type="checkbox" checked /> ${esc(t("plugMeterAutoLbl", "Auto-poll every"))}</label>
          <input id="v33-meter-interval" type="number" min="1" max="1440" value="5" style="width:56px" />
          <span class="hint">min</span>
          <input id="v33-klap-user" type="text" placeholder="${esc(t("plugKlapUserPh", "TP-Link email (for KLAP)"))}" style="flex:1;min-width:140px" />
          <input id="v33-klap-pass" type="password" placeholder="${esc(t("plugKlapPassPh", "TP-Link password"))}" style="width:140px" />
          <button type="button" class="btn xs" id="v33-meter-cfg-save">${esc(t("save", "Save"))}</button>
        </div>
        <div id="v33-plug-links-list" style="margin-top:8px"></div>
        <div id="v33-plug-meters-unlinked" style="margin-top:6px"></div>
        <div class="hint" id="v33-plug-links-msg" style="margin-top:4px"></div>
      </div>
    `;
    const renderSparkline = (hist) => {
      const pts = (Array.isArray(hist) ? hist : []).filter((h) => h && typeof h.watts === "number");
      if (pts.length < 2) return "";
      const ws = pts.map((p) => p.watts);
      const min = Math.min(...ws), max = Math.max(...ws), span = Math.max(0.1, max - min);
      const avg = ws.reduce((a, b) => a + b, 0) / ws.length;
      const poly = pts.map((p, i) => `${((i / (pts.length - 1)) * 120).toFixed(1)},${(22 - ((p.watts - min) / span) * 18).toFixed(1)}`).join(" ");
      return `<div style="display:flex;align-items:center;gap:8px;margin-top:4px;font-size:11px;color:var(--muted)">
        <svg width="120" height="24" viewBox="0 0 120 24" style="background:rgba(148,163,184,.08);border-radius:4px"><polyline fill="none" stroke="var(--accent,#38bdf8)" stroke-width="1.5" points="${poly}"/></svg>
        <span>min ${min.toFixed(1)} W · avg ${avg.toFixed(1)} W · max ${max.toFixed(1)} W (${pts.length})</span>
      </div>`;
    };
    const inRoom = (m) => (m.room ? ` <span>· ${esc(m.room)}</span>` : "");
    let cfgLoaded = false;  // without it the boxes show defaults, which must not be saved over the real ones
    const refreshPlugLinks = async () => {
      const sel = card.querySelector("#v33-plug-link-node");
      const listEl = card.querySelector("#v33-plug-links-list");
      const unlinkedEl = card.querySelector("#v33-plug-meters-unlinked");
      const msgEl = card.querySelector("#v33-plug-links-msg");
      const nodes = (window.Z9App?.getData?.()?.nodes || window.topologyData?.nodes || []).filter((n) => n && n.id);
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
        const cfg = mres && mres.config;
        cfgLoaded = !!cfg;
        if (cfg) {
          const autoEl = card.querySelector("#v33-meter-auto");
          const intEl = card.querySelector("#v33-meter-interval");
          const uEl = card.querySelector("#v33-klap-user");
          const pEl = card.querySelector("#v33-klap-pass");
          if (autoEl) autoEl.checked = cfg.enabled !== false;
          if (intEl) intEl.value = String(cfg.intervalMinutes || 5);
          if (uEl && !uEl.value) uEl.value = cfg.klapUser || "";
          if (pEl && cfg.hasKlapPassword && !pEl.value) pEl.placeholder = "••••••••";
        }
        const links = (res && typeof res.plugLinks === "object" && res.plugLinks) ? res.plugLinks : {};
        const meters = (mres && mres.meters) || [];
        const meterByPlug = new Map(meters.map((m) => [String(m.plugId).toLowerCase(), m]));
        const entries = Object.entries(links);
        if (!entries.length) {
          listEl.innerHTML = `<div class="hint">${esc(t("plugLinksEmpty", "No smart plug links saved yet."))}</div>`;
        } else {
          listEl.innerHTML = entries.map(([tgt, nid]) => {
            const m = meterByPlug.get(String(tgt).toLowerCase());
            const meterBadge = m && (m.watts != null || m.kwhTotal != null)
              ? ` <span class="badge">${m.watts != null ? `${esc(m.watts)} W` : ""}${m.watts != null && m.kwhTotal != null ? " · " : ""}${m.kwhTotal != null ? `${esc(m.kwhTotal)} kWh` : ""}</span> <span class="hint">${esc(window.Z9I18n?.formatDateTime?.(m.updatedAt) || m.updatedAt)}</span>`
              : "";
            const name = m && m.label && m.label !== tgt ? `<strong>${esc(m.label)}</strong>${inRoom(m)} ` : "";
            const spark = m ? renderSparkline(m.history) : "";
            return `
            <div style="padding:5px 7px;border:1px solid var(--border);border-radius:6px;margin-bottom:4px;font-size:12px">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
                <span>${name}<code>${esc(tgt)}</code> → <strong>${esc(nodeLabel.get(String(nid)) || nid)}</strong>${meterBadge}</span>
                <button type="button" class="btn xs" data-unlink-plug="${esc(tgt)}">${esc(t("plugLinksRemoveBtn", "Unlink"))}</button>
              </div>
              ${spark}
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
                if (msgEl) msgEl.textContent = "❌ " + (window.Z9I18n?.translateMsg?.(e.message) || e.message);
              }
            });
          });
        }
        if (unlinkedEl) {
          const linkedSet = new Set(entries.map(([tgt]) => String(tgt).toLowerCase()));
          const unlinked = meters.filter((m) => !linkedSet.has(String(m.plugId).toLowerCase()))
            .sort((a, b) => !a.room - !b.room || String(a.room || "").localeCompare(String(b.room || "")) || String(a.label).localeCompare(String(b.label)));
          unlinkedEl.innerHTML = unlinked.length
            ? unlinked.map((m) => `<div style="padding:5px 7px;border:1px dashed var(--border);border-radius:6px;margin-bottom:4px;font-size:12px">
                <div><strong>${esc(m.label || m.plugId)}</strong>${inRoom(m)} <span class="badge">${esc(m.source || "meter")}</span> ${m.watts != null ? `<span class="badge">${esc(m.watts)} W</span>` : ""} ${m.kwhTotal != null ? `<span class="badge">${esc(m.kwhTotal)} kWh</span>` : ""} <span class="hint">${esc(window.Z9I18n?.formatDateTime?.(m.updatedAt) || m.updatedAt)}</span></div>
                ${renderSparkline(m.history)}
              </div>`).join("")
            : "";
        }
      } catch (e) {
        listEl.innerHTML = `<div class="hint">${esc(window.Z9I18n?.translateMsg?.(e.message) || e.message)}</div>`;
      }
    };
    card.querySelector("#v33-meter-cfg-save")?.addEventListener("click", async () => {
      const msgEl = card.querySelector("#v33-plug-links-msg");
      if (!cfgLoaded) { await refreshPlugLinks(); return; }
      const payload = {
        enabled: !!card.querySelector("#v33-meter-auto")?.checked,
        intervalMinutes: Number(card.querySelector("#v33-meter-interval")?.value || 5),
        klapUser: (card.querySelector("#v33-klap-user")?.value || "").trim(),
      };
      const pw = card.querySelector("#v33-klap-pass")?.value || "";
      if (pw) payload.klapPassword = pw;
      try {
        await postJson("/api/v62/smart-plugs/meter-config", payload, authHeaders());
        if (card.querySelector("#v33-klap-pass")) card.querySelector("#v33-klap-pass").value = "";
        if (msgEl) msgEl.textContent = "✓ " + t("saved", "Saved");
        await refreshPlugLinks();
      } catch (e) {
        if (msgEl) msgEl.textContent = "❌ " + (window.Z9I18n?.translateMsg?.(e.message) || e.message);
      }
    });
    card.querySelector("#v33-plug-meter-read")?.addEventListener("click", async () => {
      const host = (card.querySelector("#v33-plug-link-target")?.value || card.querySelector("#v33-pwr-target")?.value || "").trim();
      const kind = (card.querySelector("#v33-plug-meter-kind")?.value || "kasa").trim();
      const nodeId = (card.querySelector("#v33-plug-link-node")?.value || "").trim();
      const msgEl = card.querySelector("#v33-plug-links-msg");
      if (!host) { if (msgEl) msgEl.textContent = t("errFillIn", "Fill in the field first."); return; }
      if (msgEl) msgEl.textContent = t("commonLoading", "Loading…");
      try {
        const body = { kind, host, nodeId };
        if (kind === "klap") {
          const u = (card.querySelector("#v33-klap-user")?.value || "").trim();
          const p = card.querySelector("#v33-klap-pass")?.value || "";
          if (u) body.username = u;
          if (p) body.password = p;
        }
        const r = await postJson("/api/v62/smart-plugs/meter-read", body, authHeaders());
        if (msgEl) msgEl.textContent = `✓ ${r.label || host}: ${r.watts != null ? `${r.watts} W` : "—"}${r.kwhTotal != null ? ` · ${r.kwhTotal} kWh` : ""} (${r.historyCount || 1} ${t("plugMeterSamples", "samples")})`;
        await refreshPlugLinks();
      } catch (e) {
        if (msgEl) msgEl.textContent = "❌ " + (window.Z9I18n?.translateMsg?.(e.message) || e.message);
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
        if (msgEl) msgEl.textContent = "❌ " + (window.Z9I18n?.translateMsg?.(e.message) || e.message);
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
      if (!(await window.Z9UI.confirm(`${t("powerCycleConfirm", "Power-cycle")} ${target} (${delaySec} s)?`, { danger: true }))) return;
      if (msg) msg.textContent = t("commonLoading", "Loading…");
      try {
        const res = await sendUnlessLocked((extra) => postJson("/api/v33/power-cycle", { kind, target, delaySec, ...extra }, authHeaders()));
        if (!res) { if (msg) msg.textContent = ""; return; }
        if (msg) msg.textContent = `✅ ${t("powerCycleOk", "Power-cycle triggered")} (${res.kind}, ${res.delaySec}s)`;
      } catch (e) {
        if (msg) msg.textContent = "❌ " + (window.Z9I18n?.translateMsg?.(e.message) || e.message);
      }
    });
  }

  function boot() {
    mountPowerCycleCard();
    document.getElementById("tab-settings")?.addEventListener("click", mountPowerCycleCard);
    window.addEventListener("z9:langchange", mountPowerCycleCard);
  }

  boot();
})();
