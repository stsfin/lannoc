/* Z9 Control Center — Tab of an endpoint: the health of its disks (S.M.A.R.T.). */
(() => {
  "use strict";

  const { t, esc, ico } = window.LanMapCore;
  const { hasRmmPerm, renderRmmTabView } = window.LanMapRmmStore;
  const { paneHid } = window.LanMapRmmFacts;

  function smartPane(ep) {
    const { execOn, inv0 } = ep;
    return `<div class="ep-pane" data-ep-pane="smart" ${paneHid("smart")}>${(() => {
      const sd = Array.isArray(inv0.hardware_health?.disks) ? inv0.hardware_health.disks : [];
      const smartColDefs = [
        ["type", t("v78SmartColType", "Type")],
        ["size", t("v78SmartColSize", "Size")],
        ["status", t("v78FimColStatus", "Status")],
        ["life", t("v78SmartColLife", "Life Left")],
        ["temp", t("v78SmartColTemp", "Temp")],
        ["poh", t("v78SmartColPoh", "Power-On")],
        ["errors", t("v78SmartColErr", "Errors")],
      ];
      let smartCols = smartColDefs.map((x) => x[0]);
      try {
        const saved = JSON.parse(localStorage.getItem("lanmap_smart_cols_v1") || "null");
        if (Array.isArray(saved) && saved.length) smartCols = saved;
      } catch (_) {}
      const shownS = new Set(smartCols);
      const actCols = smartColDefs.filter(([k]) => shownS.has(k));
      const rows = sd.map((dk) => {
        const name = dk.model || dk.friendly_name || dk.name || dk.device || "Disk";
        const serial = dk.serial ? `<div class="hint" style="margin:0;font-size:10.5px;font-family:monospace">${esc(dk.serial)}</div>` : "";
        const typeStr = [dk.bus, dk.media || dk.media_type || dk.type].filter(Boolean).join(" · ") || "—";
        const szStr = dk.size_gb ? `${Number(dk.size_gb) >= 1000 ? `${(Number(dk.size_gb) / 1000).toFixed(2)} TB` : `${Number(dk.size_gb)} GB`}` : "—";
        const st = String(dk.health || dk.status || dk.smart_status || t("unknown", "Unknown"));
        const ok = /^(ok|healthy|passed|good)$/i.test(st);
        const bad = /fail|unhealthy|bad|crit|error/i.test(st);
        const life = dk.wear_pct != null ? Math.max(0, Math.min(100, 100 - Number(dk.wear_pct))) : null;
        const lifeCls = life == null ? "" : (life <= 15 ? "err" : (life <= 35 ? "warn" : "ok"));
        const lifeHtml = life != null
          ? `<div style="display:flex;align-items:center;gap:6px;min-width:110px"><div style="flex:1;height:6px;border-radius:99px;background:var(--border);overflow:hidden"><div style="height:100%;width:${life}%;background:${life <= 15 ? "var(--red,#ef4444)" : (life <= 35 ? "var(--amber,#f59e0b)" : "var(--green,#22c55e)")}"></div></div><span class="v24-pill ${lifeCls}" style="font-size:10px">${life}%</span></div>`
          : "—";
        const tempHtml = dk.temp_c != null
          ? `<span class="v24-pill ${Number(dk.temp_c) >= 70 ? "err" : (Number(dk.temp_c) >= 55 ? "warn" : "ok")}" style="font-size:10px">${Number(dk.temp_c)}°C</span>`
          : "—";
        const poh = dk.power_on_hours != null ? `${Number(dk.power_on_hours).toLocaleString()} h (${Math.floor(Number(dk.power_on_hours) / 24)}d)` : "—";
        const errs = (dk.read_errors != null || dk.write_errors != null)
          ? `${Number(dk.read_errors || 0) + Number(dk.write_errors || 0)}`
          : "—";
        const errCls = errs !== "—" && Number(errs) > 0 ? "color:var(--amber,#f59e0b);font-weight:700" : "color:var(--muted)";
        const cellMap = {
          type: `<td style="white-space:nowrap">${esc(typeStr)}</td>`,
          size: `<td style="white-space:nowrap">${esc(szStr)}</td>`,
          status: `<td><span class="v24-pill ${ok ? "ok" : (bad ? "err" : "warn")}" style="font-size:10px">${esc(st)}</span></td>`,
          life: `<td>${lifeHtml}</td>`,
          temp: `<td>${tempHtml}</td>`,
          poh: `<td style="white-space:nowrap;font-size:11.5px;color:var(--muted)">${esc(poh)}</td>`,
          errors: `<td style="text-align:right;font-family:monospace;${errCls}">${esc(errs)}</td>`,
        };
        return `<tr><td><strong>${esc(name)}</strong>${serial}</td>${actCols.map(([k]) => cellMap[k]).join("")}</tr>`;
      }).join("");
      return `<div class="ep-sec" style="display:flex;flex-direction:column;gap:10px">
        <div class="ep-sec-h" style="flex-wrap:wrap;gap:6px">
          ${ico("hardDrive", 14)} ${esc(t("v78SmartHead", "S.M.A.R.T. Physical Drives"))} <span class="badge" style="font-size:10px">${sd.length}</span>
          <div style="margin-left:auto;display:flex;gap:6px;align-items:center">
            <div style="position:relative">
              <button type="button" class="btn xs" id="v78-smart-cols-btn">${ico("layers", 11)} ${esc(t("v74RmmCols", "Columns"))}</button>
              <div id="v78-smart-cols-pop" style="display:none;position:absolute;right:0;top:calc(100% + 4px);z-index:20;background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:8px 10px;flex-direction:column;gap:4px;min-width:170px;box-shadow:0 8px 24px rgba(0,0,0,.35);font-size:12px">
                ${smartColDefs.map(([k, l]) => `<label class="check-row" style="margin:0"><input type="checkbox" class="v78-smart-col-cb" value="${k}" ${shownS.has(k) ? "checked" : ""} /> ${esc(l)}</label>`).join("")}
              </div>
            </div>
            ${hasRmmPerm("rmm_scripting") ? `<button type="button" class="btn xs primary" id="v78-smart-scan" ${!execOn ? "disabled" : ""}>${ico("refresh", 11)} ${esc(t("v74AppsScan", "Scan now"))}</button>` : ""}
          </div>
        </div>
        <div style="overflow-x:auto;border:1px solid var(--border);border-radius:8px">
          <table class="inv-table" style="font-size:12px">
            <thead><tr>
              <th>${esc(t("v78SmartColDrive", "Drive"))}</th>
              ${actCols.map(([k, l]) => `<th${k === "errors" ? ' style="text-align:right"' : ""}>${esc(l)}</th>`).join("")}
            </tr></thead>
            <tbody>${rows || `<tr><td colspan="${actCols.length + 1}" class="hint">${esc(t("v78SmartEmpty", "No S.M.A.R.T. drive data collected yet. Click Scan now (Linux hosts require smartmontools)."))}</td></tr>`}</tbody>
          </table>
        </div>
      </div>`;
    })()}</div>`;
  }

  function wireSmart(view) {
    view.querySelector("#v78-smart-scan")?.addEventListener("click", () => view.querySelector("#v56-ops-inv")?.click());
    view.querySelector("#v78-smart-cols-btn")?.addEventListener("click", (ev) => {
      ev.stopPropagation();
      const pop = view.querySelector("#v78-smart-cols-pop");
      if (pop) pop.style.display = pop.style.display === "flex" ? "none" : "flex";
    });
    view.querySelectorAll(".v78-smart-col-cb").forEach((cb) => cb.addEventListener("change", () => {
      const picked = [...view.querySelectorAll(".v78-smart-col-cb")].filter((x) => x.checked).map((x) => x.value);
      try { localStorage.setItem("lanmap_smart_cols_v1", JSON.stringify(picked)); } catch (_) {}
      renderRmmTabView(false);
    }));
  }

  window.LanMapRmmSmart = { smartPane, wireSmart };
})();
