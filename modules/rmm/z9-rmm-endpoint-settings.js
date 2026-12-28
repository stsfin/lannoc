/* Z9 Control Center — Tab of an endpoint: its place, policy folder and which drives are watched. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, fmtBytes } = window.LanMapCore;
  const { S, custOptions, renderRmmTabView, rmmHeaders } = window.LanMapRmmStore;
  const { agentLocation, paneHid } = window.LanMapRmmFacts;

  // A server can keep the updates of its site.
  function cachePart(sel, tel) {
    if (sel.device_role !== "server") return "";
    const own = sel.update_cache || {}, now = tel.update_cache || {}, size = (n) => fmtBytes(Number(n) || 0);
    const state = !own.enabled ? "" : now.error ? `<span style="color:var(--danger,#ef4444)">${esc(t("updCacheFault", "It does not run: {e}", { e: now.error }))}</span>`
      : now.running ? esc(t("updCacheState", "Uses {a}. Since the agent started: {b} from the cache, {c} from the internet.", { a: size(now.used_bytes), b: size(now.from_cache_bytes), c: size(now.from_internet_bytes) }))
        : esc(t("updCacheWait", "Starts at the next check-in."));
    const mac = own.enabled && now.apple;  // a Mac server also keeps the updates of Apple devices
    const apple = !mac ? "" : mac.running ? esc(t("updCacheApple", "Apple updates: uses {a}. {b} went to Apple devices, {c} came from the internet.", { a: size(mac.used_bytes), b: size(mac.to_clients_bytes), c: size(mac.from_internet_bytes) }))
      : esc(t("updCacheAppleOff", "Apple updates are not kept. {e}", { e: mac.error || "" }));
    return `<div class="ep-sec" style="margin-bottom:12px">
      <div class="ep-sec-h">${ico("download", 14)} ${esc(t("updCacheTitle", "Update cache for this site"))}</div>
      <p class="hint" style="margin:0 0 8px;font-size:11.5px">${esc(t("updCacheHint", "Keeps the updates that the Windows, Debian and Ubuntu endpoints with the same customer and site download, so that they come from the internet only once. A Mac also keeps those of Apple devices. Uses port 80 of this server."))}</p>
      <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:12px">
        <label class="check-row"><input type="checkbox" id="v90-cache-on" ${own.enabled ? "checked" : ""} /> ${esc(t("updCacheOn", "Keep updates on this server"))}</label>
        <label style="display:flex;gap:6px;align-items:center">${esc(t("updCacheMax", "Uses at most (GB)"))} <input type="number" id="v90-cache-gb" min="5" max="4000" step="1" value="${Number(own.max_gb) || 50}" style="width:90px" /></label>
        <button type="button" class="btn xs primary" id="v90-cache-save">${ico("save", 12)} ${esc(t("save", "Save"))}</button>
      </div>
      ${[state, apple].filter(Boolean).map((line) => `<div class="hint" style="margin:8px 0 0;font-size:11.5px">${line}</div>`).join("")}
    </div>`;
  }

  function settingsPane(ep) {
    const { sel, tel, disks } = ep;
    return `<div class="ep-pane" data-ep-pane="settings" ${paneHid("settings")}>${(() => {
      const L = agentLocation(sel);
      const own = sel.location || {};
      const fld = (id, lbl, key, ph) => `<label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(lbl)}</span><input id="${id}" type="text" maxlength="64" value="${esc(own[key] || "")}" placeholder="${esc(L[key].src === "map" ? `${L[key].v} (${t("v76LocFromMap", "from the map")})` : ph)}" /></label>`;
      return `<div class="ep-sec" style="margin-bottom:12px">
        <div class="ep-sec-h">${ico("map", 14)} ${esc(t("v76Location", "Location"))}</div>
        <p class="hint" style="margin:0 0 8px;font-size:11.5px">${esc(L.node ? t("v76LocHintMap", "Empty fields use the linked map device ({0}). Values set here apply to this endpoint.").replace("{0}", L.node.label || L.node.id) : t("v76LocHintNoMap", "This endpoint is not on the map. Set its location here."))}</p>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;align-items:end">
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(t("v75Customer", "Customer"))}</span><select id="v76-loc-cust">${custOptions(sel.customer_id || "", sel.customer_name || "")}</select></label>
          <label style="display:flex;flex-direction:column;gap:4px;font-size:12px"><span>${esc(t("v75Site", "Site"))}${L.site.src === "map" ? ` <span class="hint" style="font-size:10.5px">(${esc(t("v76LocFromMap", "from the map"))}: ${esc(L.site.v)})</span>` : ""}</span><select id="v76-loc-site"></select></label>
          ${fld("v76-loc-building", t("v76LocBuilding", "Building"), "building", t("v76LocBuildingPh", "e.g. Main House"))}
          ${fld("v76-loc-room", t("v76LocRoom", "Room / Zone"), "room", t("v76LocRoomPh", "e.g. Office"))}
          ${fld("v76-loc-floor", t("v76LocFloor", "Floor / Level"), "floor", t("v76LocFloorPh", "e.g. 1F, 2F, B1"))}
          <button type="button" class="btn primary" id="v76-loc-save" style="justify-self:start;white-space:nowrap">${ico("save", 12)} ${esc(t("v76LocSave", "Save location"))}</button>
        </div>
      </div>
      <div class="ep-sec" style="margin-bottom:12px">
        <div class="ep-sec-h">${ico("shield", 14)} ${esc(t("v271TabPol", "Policy Tree"))}</div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <select id="v76-pol-folder" style="min-width:220px"><option value="">—</option></select>
          <button type="button" class="btn xs primary" id="v76-pol-save">${ico("save", 12)} ${esc(t("save", "Save"))}</button>
        </div>
      </div>`;
    })()}${cachePart(sel, tel)}<div class="ep-sec">
      <div class="ep-sec-h">${ico("hardDrive", 14)} ${esc(t("v56RmmDiskCfgTitle", "Drive / Mount Monitoring Config (Fixed Drives & Manual Paths)"))}</div>
      ${sel.os === "windows" ? (() => {
        const dc = sel.disk_config || {};
        const savedDrv = new Set((dc.win_drives || []).map((x) => String(x).toUpperCase()));
        const detectedDrv = new Set((tel.disks_found || disks.map((dk) => dk.mount)).map((m) => String(m || "").toUpperCase().replace(/[\\/]+$/, "")));
        const letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("");
        return `<div style="margin-top:8px;display:flex;flex-direction:column;gap:8px;font-size:12px">
          <div class="hint" style="margin:0">${esc(t("v56RmmWinDrvHint", "Check specific drive letters to monitor (including A: or B: if used for fixed drives), or leave all unchecked for automatic fixed-drive detection (excludes removable USB & CD/DVD)."))}</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(54px,1fr));gap:5px">
            ${letters.map((L) => {
              const dl = `${L}:`;
              const chk = savedDrv.has(dl) ? "checked" : "";
              const detStyle = detectedDrv.has(dl) ? "border-color:var(--accent,#38bdf8)" : "";
              return `<label class="check-row" style="padding:4px 6px;border:1px solid var(--border);${detStyle};border-radius:6px;background:var(--panel);justify-content:center;font-family:monospace;font-size:11.5px"><input type="checkbox" class="v56-rmm-drv-cb" value="${dl}" ${chk} /> ${dl}</label>`;
            }).join("")}
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn xs primary" id="v56-rmm-save-disk">${ico("save", 12)} ${esc(t("v56RmmSaveDiskBtn", "Save Drive Config"))}</button>
            <button type="button" class="btn xs" id="v56-rmm-auto-disk">${esc(t("v56RmmAutoDiskBtn", "Reset to Auto (All Fixed Drives)"))}</button>
          </div>
        </div>`;
      })() : (() => {
        const dc = sel.disk_config || {};
        return `<div style="margin-top:8px;display:flex;flex-direction:column;gap:8px;font-size:12px">
          <div class="hint" style="margin:0">${esc(t("v56RmmLinMntHint", "All local non-removable fixed filesystems are auto-detected (excluding USB, CD/DVD & tmpfs). Add extra manual mount paths (e.g. /mnt/data, /srv/nfs) or exclude paths below."))}</div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px">
            <label style="display:flex;flex-direction:column;gap:4px">
              <span class="hint" style="margin:0">${esc(t("v56RmmExtraMntLbl", "Manual Extra Mount Paths (comma-separated)"))}</span>
              <input id="v56-rmm-extra-mnt" type="text" value="${esc((dc.extra_mounts || []).join(", "))}" placeholder="/mnt/data, /srv/backups" style="font-family:monospace;font-size:11.5px" />
            </label>
            <label style="display:flex;flex-direction:column;gap:4px">
              <span class="hint" style="margin:0">${esc(t("v56RmmExclMntLbl", "Exclude Mount Paths (optional)"))}</span>
              <input id="v56-rmm-excl-mnt" type="text" value="${esc((dc.exclude_mounts || []).join(", "))}" placeholder="/boot/firmware" style="font-family:monospace;font-size:11.5px" />
            </label>
          </div>
          <div>
            <button type="button" class="btn xs primary" id="v56-rmm-save-disk">${ico("save", 12)} ${esc(t("v56RmmSaveDiskBtn", "Save Drive Config"))}</button>
          </div>
        </div>`;
      })()}
    </div></div>`;
  }

  function wireSettings(view, sel) {
    window.LanMapSites?.mountPicker(view.querySelector("#v76-loc-site"), sel.site || "", null, [
      ...S.customers.flatMap((c) => c.sites || []),
      ...S.agents.map((a) => a.site),
    ]);
    view.querySelector("#v76-loc-save")?.addEventListener("click", async () => {
      const val = (id) => String(view.querySelector(id)?.value || "").trim();
      try {
        await fetchJson("/api/v56/rmm-agent/location", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id, customer_id: val("#v76-loc-cust"), site: val("#v76-loc-site"), building: val("#v76-loc-building"), room: val("#v76-loc-room"), floor: val("#v76-loc-floor") }),
        });
        toast(t("v76LocSaved", "Location saved."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelector("#v90-cache-save")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/update-cache", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id, enabled: view.querySelector("#v90-cache-on").checked, max_gb: Number(view.querySelector("#v90-cache-gb").value) }),
        });
        toast(t("v61Saved", "Saved"));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    const polSel = view.querySelector("#v76-pol-folder");
    if (polSel) {
      fetchJson("/api/v56/policies", { headers: rmmHeaders() }).then((pd) => {
        const assigned = (pd.agent_assignments || {})[sel.agent_id] || "";
        const own = window.LanMapRmmRedraw.edited(polSel) ? polSel.value : null; // chosen and not saved yet
        polSel.innerHTML = `<option value="">—</option>` + (pd.folders || []).map((f) => `<option value="${esc(f.id)}" ${f.id === assigned ? "selected" : ""}>${esc(f.name || f.id)}</option>`).join("");
        window.LanMapRmmRedraw.settled(polSel);
        if (own != null) polSel.value = own;
      }).catch((e) => toast(e.message, "err"));
      view.querySelector("#v76-pol-save")?.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/policies/assign", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, folder_id: polSel.value }),
          });
          toast(t("v61Saved", "Saved"));
        } catch (e) { toast(e.message, "err"); }
      });
    }
    view.querySelector("#v56-rmm-save-disk")?.addEventListener("click", async () => {
      try {
        const payload = { agent_id: sel.agent_id };
        if (sel.os === "windows") {
          payload.win_drives = Array.from(view.querySelectorAll(".v56-rmm-drv-cb:checked")).map((cb) => cb.value);
        } else {
          payload.extra_mounts = String(view.querySelector("#v56-rmm-extra-mnt")?.value || "").split(",").map((s) => s.trim()).filter(Boolean);
          payload.exclude_mounts = String(view.querySelector("#v56-rmm-excl-mnt")?.value || "").split(",").map((s) => s.trim()).filter(Boolean);
        }
        await fetchJson("/api/v56/rmm-agent/disk-config", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify(payload),
        });
        toast(t("v56RmmDiskSavedToast", "Drive / mount monitoring config saved (applies on next check-in)."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelector("#v56-rmm-auto-disk")?.addEventListener("click", async () => {
      try {
        await fetchJson("/api/v56/rmm-agent/disk-config", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id, win_drives: [] }),
        });
        toast(t("v56RmmDiskSavedToast", "Drive / mount monitoring config saved (applies on next check-in)."));
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
  }

  window.LanMapRmmSettings = { settingsPane, wireSettings };
})();
