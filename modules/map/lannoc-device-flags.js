/* Z9 Control Center — Critical and mobile devices: the ticks in the side panel, and the settings card that marks many devices at once. */
(() => {
  "use strict";

  const { t, trMsg, esc, fetchJson, askServer } = window.LanMapCore;
  const byId = (id) => document.getElementById(id);

  window.LanMapDevicePanel.add("top", 10, {
    html(node) {
      const awayBannerHtml = (node.mobileDevice && node.online === false)
        ? `<div class="kv-box" style="border-color:rgba(56,189,248,.45);background:rgba(14,165,233,.08)"><div class="kv-row"><span style="color:var(--accent);font-weight:700">${esc(t("ui.mobileAwayBadge", "Away"))}</span><span class="hint">${esc(node.lastSeen ? window.LanMapI18n?.formatDateTime?.(node.lastSeen) || node.lastSeen : "—")}</span></div></div>`
        : "";
      return `
      ${awayBannerHtml}
      <label class="check-row"><input id="f-critical" type="checkbox" ${node.critical ? "checked" : ""}/> ${esc(t("ui.markCriticalDev", "Mark as Critical Device (alert if offline)"))}</label>
      <label class="check-row"><input id="f-mobile-dev" type="checkbox" ${node.mobileDevice ? "checked" : ""}/> ${esc(t("ui.markMobileDev", "Mobile device (can leave premises — show as Away, no offline alarms)"))}</label>
      `;
    },
    bind(q, { id }) {
      const critChk = q("f-critical");
      if (critChk) {
        critChk.addEventListener("change", (e) => {
          const node = window.LanMapApp.getNode(id); // the map may have been loaded again since the panel was drawn
          if (!node) return;
          if (window.LanMapApp?.isReadOnly?.()) { e.target.checked = Boolean(node.critical); return; }
          window.LanMapApp?.pushUndoState?.(t("markCriticalDev", "Mark as Critical Device (alert if offline)"));
          if (e.target.checked) node.critical = true;
          else delete node.critical;
          window.LanMapApp?.saveData();
          window.LanMapApp?.render();
        });
      }
      const mobChk = q("f-mobile-dev");
      if (mobChk) {
        mobChk.addEventListener("change", (e) => {
          const node = window.LanMapApp.getNode(id); // the map may have been loaded again since the panel was drawn
          if (!node) return;
          if (window.LanMapApp?.isReadOnly?.()) { e.target.checked = Boolean(node.mobileDevice); return; }
          window.LanMapApp?.pushUndoState?.(t("markMobileDev", "Mobile device (can leave premises — show as Away, no offline alarms)"));
          if (e.target.checked) node.mobileDevice = true;
          else delete node.mobileDevice;
          window.LanMapApp?.saveData();
          window.LanMapApp?.render();
          window.LanMapApp?.renderInspector?.();
        });
      }
    },
  });

  let _mobileDevicesState = { mobileIds: new Set(), suggestions: [] };

  const _mobileTicked = new Set(); // kept while the filter hides a device

  function renderMobileDevicesCard() {
    const badge = byId("mobile-bulk-badge");
    const sugBox = byId("mobile-bulk-suggestions");
    const sugAllBtn = byId("btn-mobile-mark-all-suggested");
    const listBox = byId("mobile-bulk-list");
    const filterVal = String(byId("mobile-bulk-filter")?.value || "").trim().toLowerCase();
    const nodes = (window.LanMapApp?.getData?.()?.nodes || []).filter(n => n && n.id);
    const mobileSet = new Set(_mobileDevicesState.mobileIds);
    nodes.forEach(n => { if (n.mobileDevice) mobileSet.add(String(n.id)); });
    if (badge) badge.textContent = String(mobileSet.size);

    if (sugBox) {
      const sugs = Array.isArray(_mobileDevicesState.suggestions) ? _mobileDevicesState.suggestions : [];
      if (sugAllBtn) sugAllBtn.classList.toggle("hidden", sugs.length === 0);
      if (!sugs.length) {
        sugBox.innerHTML = `<div class="hint" style="padding:6px 4px">${esc(t("ui.mobileBulkNoSuggestions", "No frequent departures detected yet."))}</div>`;
      } else {
        sugBox.innerHTML = sugs.map(s => `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px;border-bottom:1px solid var(--border)">
            <div>
              <strong>${esc(s.label || s.id)}</strong>
              <span class="hint" style="margin-left:6px">${esc(s.ip || "")} · ${Number(s.transitions || 0)}×</span>
            </div>
            <button type="button" class="btn" data-mobile-accept="${esc(s.id)}">${esc(t("ui.mobileBulkBadge", "Mobile"))}</button>
          </div>
        `).join("");
        sugBox.querySelectorAll("[data-mobile-accept]").forEach(btn => {
          btn.addEventListener("click", () => applyMobileBulk([btn.getAttribute("data-mobile-accept")], true));
        });
      }
    }

    if (listBox) {
      const filtered = nodes
        .filter(n => {
          if (!filterVal) return true;
          const hay = `${n.label || ""} ${n.id || ""} ${(n.ips || []).join(" ")} ${n.ip || ""} ${n.category || ""}`.toLowerCase();
          return hay.includes(filterVal);
        })
        .sort((a, b) => Number(mobileSet.has(String(b.id))) - Number(mobileSet.has(String(a.id))) || String(a.label || a.id).localeCompare(String(b.label || b.id)));
      listBox.innerHTML = filtered.map(n => {
        const nid = String(n.id);
        const isMob = mobileSet.has(nid);
        const ip = (Array.isArray(n.ips) && n.ips[0]) || n.ip || "";
        return `
          <label class="check-row" style="padding:5px 8px;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:8px">
            <input type="checkbox" data-mobile-node="${esc(nid)}" ${_mobileTicked.has(nid) ? "checked" : ""}/>
            <span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(n.label || nid)} <span class="hint">${esc(ip)}</span></span>
            ${isMob ? `<span class="badge ok">${esc(t("ui.mobileBulkBadge", "Mobile"))}</span>` : ""}
          </label>
        `;
      }).join("");
      listBox.querySelectorAll("input[data-mobile-node]").forEach(el => {
        el.addEventListener("change", () => _mobileTicked[el.checked ? "add" : "delete"](el.dataset.mobileNode));
      });
    }
  }

  async function loadMobileDevicesCard() {
    if (!byId("settings-mobile-devices-card")) return;
    try {
      const res = await fetchJson("/api/map/mobile-devices");
      if (res && res.ok) {
        _mobileDevicesState = {
          mobileIds: new Set((res.mobileNodeIds || []).map(String)),
          suggestions: Array.isArray(res.suggestions) ? res.suggestions : [],
        };
      }
    } catch (_err) { /* non-fatal; render from current topology */ }
    renderMobileDevicesCard();
  }

  async function applyMobileBulk(nodeIds, mobile) {
    const msgEl = byId("set-mobile-bulk-msg");
    const ids = (nodeIds || []).map(x => String(x || "").trim()).filter(Boolean);
    if (!ids.length) {
      if (msgEl) { msgEl.className = "settings-msg warn"; msgEl.textContent = t("ui.mobileBulkSelectFirst", "Select at least one device first."); }
      return;
    }
    try {
      const res = await askServer("/api/map/mobile-devices", { nodeIds: ids, mobile: Boolean(mobile) });
      const data = window.LanMapApp?.getData?.();
      const idSet = new Set(res.updated || ids);
      if (data && Array.isArray(data.nodes)) {
        data.nodes.forEach(n => {
          if (n && idSet.has(String(n.id))) {
            if (mobile) n.mobileDevice = true;
            else delete n.mobileDevice;
          }
        });
      }
      ids.forEach(id => _mobileTicked.delete(id));
      window.LanMapApp?.render?.();
      window.LanMapApp?.renderInspector?.();
      if (msgEl) {
        msgEl.className = "settings-msg ok";
        msgEl.textContent = t("ui.mobileBulkUpdated", "Updated {count} device(s).").replace("{count}", String(res.count ?? ids.length));
      }
      await loadMobileDevicesCard();
    } catch (err) {
      if (msgEl) {
        msgEl.className = "settings-msg err";
        msgEl.textContent = trMsg(err.message);
      }
    }
  }

  byId("btn-mobile-bulk-refresh")?.addEventListener("click", () => loadMobileDevicesCard());
  byId("mobile-bulk-filter")?.addEventListener("input", () => renderMobileDevicesCard());
  byId("btn-mobile-mark-all-suggested")?.addEventListener("click", () => {
    const ids = (_mobileDevicesState.suggestions || []).map(s => s.id).filter(Boolean);
    applyMobileBulk(ids, true);
  });
  byId("btn-mobile-bulk-mark")?.addEventListener("click", () => applyMobileBulk([..._mobileTicked], true));
  byId("btn-mobile-bulk-unmark")?.addEventListener("click", () => applyMobileBulk([..._mobileTicked], false));

  window.addEventListener("lanmap:tab", (e) => { if (e.detail === "settings") loadMobileDevicesCard(); });
})();
