/* Z9 Control Center — Tab of an endpoint: what needs attention, hardware, disks, warranty, notes and coming runs. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, authHeaders } = window.Z9Core;
  const { alertText, lastRunText, sevLabel, svcStatusText } = window.Z9RmmWords;
  const { hasRmmPerm, renderRmmTabView, rmmHeaders } = window.Z9RmmStore;
  const { agentLocation, deviceType, epBar, gb, kv, latestAgentVer, locText, mapNodeForAgent, paneHid, pctLvl, secPill } = window.Z9RmmFacts;

  function overviewPane(ep) {
    const { sel, tel, execOn, disks, svcs, evts, inv0, updOpen, updSec, badSvcs, sec, agentOutdated } = ep;
    const attention = [];
    if (tel.reboot_pending === true) attention.push({ lvl: "warn", txt: t("epOverAttReboot", "Restart pending to finish installing updates"), sub: (tel.reboot_reasons || []).join(", "), act: execOn && hasRmmPerm("rmm_scripting") ? "reboot" : "", lbl: t("commonRebootBtn", "Restart") });
    if (updSec > 0) attention.push({ lvl: "err", txt: updSec === 1 ? t("epOverAttSecUpd1", "1 security update waiting") : t("epOverAttSecUpd", "{n} security updates waiting").replace("{n}", updSec), act: "tab:patching", lbl: t("epOverAttView", "View") });
    else if (updOpen > 0) attention.push({ lvl: "warn", txt: updOpen === 1 ? t("epOverAttUpd1", "1 update waiting") : t("epOverAttUpd", "{n} updates waiting").replace("{n}", updOpen), act: "tab:patching", lbl: t("epOverAttView", "View") });
    disks.filter((d) => Number(d.used_pct) >= 85).forEach((d) => attention.push({ lvl: Number(d.used_pct) >= 95 ? "err" : "warn", txt: t("epOverAttDisk", "{m} is {p}% full").replace("{m}", d.mount).replace("{p}", Math.round(Number(d.used_pct))), sub: d.total_gb ? t("epPageDiskFree", "{f} GB free of {t} GB").replace("{f}", gb(Number(d.total_gb) * (100 - Number(d.used_pct)) / 100)).replace("{t}", gb(Number(d.total_gb))) : "" }));
    if (badSvcs.length) attention.push({ lvl: "err", txt: badSvcs.length === 1 ? t("epOverAttSvc1", "1 service is not running") : t("epOverAttSvc", "{n} services not running").replace("{n}", badSvcs.length), sub: badSvcs.slice(0, 4).map((s) => s.name).join(", ") });
    if (sec.av === false) attention.push({ lvl: "err", txt: t("epOverAttAv", "Antivirus protection is off") });
    if (sec.enc === false) attention.push({ lvl: "warn", txt: t("epOverAttEnc", "Disk encryption is off") });
    if (agentOutdated && !sel.revoked) attention.push({ lvl: "warn", txt: t("epOverAttAgent", "Agent v{cur} is out of date (latest v{new})").replace("{cur}", String(sel.agent_version || "?").replace(/^v/i, "")).replace("{new}", latestAgentVer()), act: hasRmmPerm("rmm_agent_admin") ? "agent-upd" : "", lbl: t("epOverAttUpdate", "Update") });
    return `<div class="ep-pane" data-ep-pane="overview" ${paneHid("overview")}>
      <div class="ep-grid">
        <div class="ep-col">
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("alert", 14)} ${esc(t("epOverAttention", "Needs attention"))}${attention.length ? ` <span class="badge" style="font-size:10px">${attention.length}</span>` : ""}</div>
            ${attention.length ? attention.map((a) => `<div class="ep-att ${a.lvl}"><i></i><div class="ep-att-t"><strong>${esc(a.txt)}</strong>${a.sub ? `<div>${esc(a.sub)}</div>` : ""}</div>${a.act ? `<button type="button" class="btn xs" data-ep-act="${esc(a.act)}">${esc(a.lbl)}</button>` : ""}</div>`).join("")
              : `<div class="ep-ok">${ico("check", 14)} ${esc(t("epOverAllGood", "Nothing needs attention right now."))}</div>`}
          </div>

          <div class="ep-sec">
            <div class="ep-sec-h">${ico("hardDrive", 14)} ${esc(t("epOverStorage", "Storage"))} <span class="badge" style="font-size:10px">${disks.length}</span><button type="button" class="btn xs ep-sp" data-ep-act="tab:settings">${esc(t("epOverStorageCfg", "Choose drives"))}</button></div>
            ${disks.length ? disks.map((d) => { const hasPct = d.used_pct != null && d.used_pct !== "" && Number.isFinite(Number(d.used_pct)); const p = hasPct ? Number(d.used_pct) : 0; const tot = Number(d.total_gb) || 0; const fc = (sel.disk_forecast || []).find((x) => x.mount === d.mount); const showFc = fc && fc.days_until_full != null && (fc.days_until_full <= 30 || (hasPct && p >= 50 && fc.days_until_full <= 90)); const fcHtml = showFc ? `<span class="v24-pill ${fc.days_until_full <= 14 ? "err" : "warn"}" style="font-size:9.5px" title="${esc(t("rmmDiskFullIn", "Full in about {d} days (+{p} % a day)").replace("{d}", Math.round(fc.days_until_full)).replace("{p}", fc.pct_per_day))}">~${Math.round(fc.days_until_full)}d</span>` : ""; return `<div class="ep-disk"><code title="${esc(d.mount)}">${esc(d.mount)}</code>${hasPct ? epBar(p) : ""}<span class="ep-disk-fc">${fcHtml}</span><span class="ep-disk-p ${hasPct ? pctLvl(p) : ""}">${hasPct ? `${Math.round(p)}%` : "—"}</span><span class="ep-disk-s">${tot && hasPct ? `${gb(tot * p / 100)} / ${gb(tot)} GB` : (tot ? `${gb(tot)} GB` : "")}</span></div>`; }).join("")
              : `<div class="hint" style="margin:0">${esc(t("epOverNoDisks", "No drives reported yet."))}</div>`}
          </div>

          <div class="ep-sec" id="v74-upc-det">
            <div class="ep-sec-h">${ico("clock", 14)} ${esc(t("epOverUpcTitle", "Upcoming scheduled runs (next 14 days)"))} <span class="badge" id="v74-upc-n" style="font-size:10px">…</span></div>
            <div id="v74-upc-body"><span class="hint" style="margin:0">${esc(t("epOverUpcLoading", "Loading…"))}</span></div>
          </div>

          ${(svcs.length || evts.length) ? `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px">
            ${svcs.length ? `<div class="ep-sec"><div class="ep-sec-h">${ico("services", 14)} ${esc(t("epOverSvcHead", "Monitored services"))}</div>${svcs.slice(0, 12).map((s) => { const ok = String(s.status || "").toLowerCase() === "running"; return `<div style="display:flex;justify-content:space-between;gap:8px;align-items:center"><code>${esc(s.name)}</code><span class="v24-pill ${ok ? "ok" : "err"}" style="font-size:10px">${esc(svcStatusText(s.status))}</span></div>`; }).join("")}</div>` : ""}
            ${evts.length ? `<div class="ep-sec"><div class="ep-sec-h">${ico("alert", 14)} ${esc(t("epOverEventsHead", "Recent Critical Events"))}</div>${evts.slice(0, 6).map((e) => `<div style="font-family:monospace;margin-bottom:3px;word-break:break-word">${esc(e)}</div>`).join("")}</div>` : ""}
          </div>` : ""}

          ${(() => {
            const cfields = sel.custom_fields || {};
            const cfKeys = Object.keys(cfields);
            const alerts = sel.alerts || [];
            const arts = sel.artifacts || [];
            if (!cfKeys.length && !alerts.length && !arts.length) return "";
            return `<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px">
              ${alerts.length ? `<div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);font-size:12px">
                <div style="font-weight:700;margin-bottom:6px">${esc(t("epOverAlertsHead", "Script Alerts"))} (${alerts.length})</div>
                ${alerts.slice(0, 6).map((al) => `<div style="display:flex;justify-content:space-between;gap:6px;align-items:center;margin-bottom:4px">
                  <span><span class="v24-pill ${al.severity === "critical" ? "err" : "warn"}" style="font-size:10px;margin-inline-end:4px">${esc(sevLabel(al.severity))}</span><strong>${esc(alertText(al, "title"))}</strong>${al.message ? ` — ${esc(alertText(al, "message"))}` : ""}</span>
                  <button type="button" class="btn xs v56-rmm-clr-al" data-alid="${esc(al.id)}">✕</button>
                </div>`).join("")}
              </div>` : ""}
              ${cfKeys.length ? `<div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);font-size:12px">
                <div style="font-weight:700;margin-bottom:6px">${esc(t("epOverFieldsHead", "Custom Asset Fields"))}</div>
                ${cfKeys.map((k) => `<div><code>${esc(k)}</code>: <strong>${esc(cfields[k])}</strong></div>`).join("")}
              </div>` : ""}
              ${arts.length ? `<div style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--panel2);font-size:12px">
                <div style="font-weight:700;margin-bottom:6px">${esc(t("epOverArtsHead", "Diagnostic Artifacts"))}</div>
                ${arts.slice(0, 5).map((ar) => `<details style="margin-bottom:4px"><summary style="cursor:pointer"><code>${esc(ar.name)}</code></summary><pre style="margin:4px 0 0;padding:6px;border-radius:6px;background:var(--panel);border:1px solid var(--border);overflow:auto;max-height:120px;font-size:10.5px">${esc(ar.content)}</pre></details>`).join("")}
              </div>` : ""}
            </div>`;
          })()}
        </div>

        <div class="ep-col">
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("shield", 14)} ${esc(t("epPageSecurity", "Security"))}</div>
            <dl class="ep-kv">
              ${kv(t("epOverAntivirus", "Antivirus"), secPill(sec.av, t("commonOn", "On"), t("commonOff", "Off")))}
              ${kv(sec.encMethod || t("commonEncryption", "Disk encryption"), secPill(sec.enc, t("commonOn", "On"), t("commonOff", "Off")))}
              ${(() => {
                const bs = sel.backup_state || {};
                const curVal = sel.backup_enabled === true ? "true" : (sel.backup_enabled === false ? "false" : "auto");
                const pill = bs.backed_up
                  ? `<span class="v24-pill ok" style="font-size:10px">${esc(bs.provider || t("commonOn", "On"))}</span>`
                  : `<span class="v24-pill" style="font-size:10px">${esc(t("commonOff", "Off"))}</span>`;
                const ctrl = !sel.revoked && hasRmmPerm("rmm_agent_admin")
                  ? ` <select id="v56-rmm-backup-state" class="btn xs" style="font-size:10.5px;padding:1px 4px;margin-inline-start:4px"><option value="auto" ${curVal === "auto" ? "selected" : ""}>${esc(t("epOverBakAuto", "Auto"))}</option><option value="true" ${curVal === "true" ? "selected" : ""}>${esc(t("epOverBakOn", "Backed up"))}</option><option value="false" ${curVal === "false" ? "selected" : ""}>${esc(t("epOverBakOff", "Not backed up"))}</option></select>`
                  : "";
                return kv(t("billBackups", "Backups"), pill + ctrl);
              })()}
              ${kv(t("epOverRemoteMode", "Remote control"), `<span class="v24-pill ${execOn ? "warn" : ""}" style="font-size:10px">${execOn ? esc(t("epOverModeExec", "Remote Exec Opt-In")) : esc(t("epOverModeRo", "Read-Only Telemetry"))}</span>`)}
              ${sel.os === "windows" && !sel.revoked ? kv(t("epOverConsent", "User consent"), sel.device_role === "server" && sel.capabilities?.allow_unattended_rd && hasRmmPerm("rmm_remote_unattended")
                ? `<label class="check-row" style="font-size:11px;justify-content:flex-end" title="${esc(t("epOverRdConsentToggleTip", "Default ON. Uncheck only for unattended headless Server administration."))}"><input type="checkbox" id="v56-rmm-rd-consent" ${sel.rd_require_consent !== false ? "checked" : ""} /> ${esc(t("epOverRdConsentLbl", "Require Consent"))}</label>`
                : `<span title="${esc(t("epOverRdConsentLockedTip", "User consent is strictly enforced ON for Workstations and standard installs."))}">${esc(t("epOverRdConsentLocked", "Consent: Always ON"))}</span>`) : ""}
              ${tel.reboot_pending === true ? kv(t("commonRebootPending", "Reboot pending"), `<span class="v24-pill warn" style="font-size:10px">${esc(t("epOverYes", "Yes"))}</span>`) : ""}
            </dl>
          </div>

          <div class="ep-sec">
            <div class="ep-sec-h">${ico("info", 14)} ${esc(t("epOverDetails", "Details"))}</div>
            <dl class="ep-kv">
              ${kv(t("epOverOs", "Operating system"), esc(sel.os_version || sel.os || ""))}
              ${kv(t("epOverBuild", "Build"), esc(inv0.os_build || ""))}
              ${kv(t("commonIp", "IP address"), `<code>${esc(sel.ip || sel.source_ip || "—")}</code>`)}
              ${kv(t("commonCustomer", "Customer"), esc(sel.customer_name || ""))}
              ${(() => { const L = agentLocation(sel); const fm = (x) => (x.src === "map" ? ` <span class="hint" style="font-size:10.5px">(${esc(t("epOverLocFromMap", "from the map"))})</span>` : ""); return kv(t("commonSite", "Site"), L.site.v ? esc(L.site.v) + fm(L.site) : "") + kv(t("epOverLocation", "Location"), locText(L) ? esc(locText(L)) + ([L.building, L.room, L.floor].some((x) => x.src === "map") ? fm({ src: "map" }) : "") : ""); })()}
              ${kv(t("epOverManufacturer", "Manufacturer"), esc(sel.manufacturer || ""))}
              ${kv(t("netDevType", "Device type"), esc(deviceType(sel)))}
              ${kv(t("epOverModel", "Model"), esc(sel.model || ""))}
              ${kv(t("epOverSerial", "Serial number"), esc(sel.serial_number || sel.serial || ""))}
              ${(() => {
                const w = sel.warranty && typeof sel.warranty === "object" ? sel.warranty : null;
                const mfgLow = String(sel.manufacturer || "").toLowerCase();
                const detectedV = mfgLow.includes("dell") || mfgLow.includes("alienware") ? "Dell"
                  : (mfgLow === "hp" || mfgLow.startsWith("hp ") || mfgLow.includes("hewlett") || mfgLow.includes("hpe")) ? "HP"
                  : mfgLow.includes("lenovo") ? "Lenovo"
                  : (w && w.needs_api_key ? String(w.vendor || "") : "");
                const recheckBtn = (sel.serial_number || sel.serial)
                  ? ` <button type="button" class="btn xs" id="v78-warranty-recheck" title="${esc(t("epOverWarrantyRecheck", "Re-check warranty"))}" style="padding:1px 5px;font-size:10px;margin-inline-start:4px">${ico("refresh", 10)}</button>`
                  : "";
                if (w && w.warranty_end) {
                  const cls = w.status === "expired" ? "err" : (w.status === "expiring_soon" ? "warn" : "ok");
                  const tier = w.support_tier ? ` · ${esc(w.support_tier)}` : "";
                  const portal = w.portal_url && /^https?:\/\//i.test(w.portal_url) ? ` <a href="${esc(w.portal_url)}" target="_blank" rel="noopener noreferrer" style="font-size:10.5px">${esc(t("warrantyPortal", "Portal"))} ↗</a>` : "";
                  return kv(t("commonWarranty", "Warranty"), `<span class="v24-pill ${cls}" style="font-size:10.5px">${esc(w.warranty_end)}</span>${tier}${portal}${recheckBtn}`);
                }
                if (detectedV && w && w.needs_api_key && (sel.serial_number || sel.serial)) {
                  const msg = t("epOverWarrantyNeedsApi", "{vendor} detected — please configure API credentials in Settings").replace("{vendor}", detectedV);
                  const portal = w && w.portal_url && /^https?:\/\//i.test(w.portal_url) ? ` · <a href="${esc(w.portal_url)}" target="_blank" rel="noopener noreferrer" style="font-size:10.5px">${esc(t("warrantyPortal", "Portal"))} ↗</a>` : "";
                  return kv(t("commonWarranty", "Warranty"), `<a href="#" id="v77-warranty-settings-link" style="color:var(--warn,#f59e0b);text-decoration:underline;font-size:11.5px">${esc(msg)}</a>${portal}${recheckBtn}`);
                }
                if (!w && detectedV && recheckBtn) return kv(t("commonWarranty", "Warranty"), `—${recheckBtn}`);
                if (w && w.portal_url && /^https?:\/\//i.test(w.portal_url)) {
                  return kv(t("commonWarranty", "Warranty"), `<a href="${esc(w.portal_url)}" target="_blank" rel="noopener noreferrer" style="font-size:11.5px">${esc(w.vendor || "")} ${esc(t("warrantyPortal", "Portal"))} ↗</a>${recheckBtn}`);
                }
                return "";
              })()}
              ${(() => {
                const eol = sel.os_eol && typeof sel.os_eol === "object" ? sel.os_eol : null;
                if (!eol || !eol.eol_date || eol.status === "unknown") return "";
                if (eol.status === "eol") {
                  return kv(t("epOverOsSupportLbl", "OS Support"), `<span class="v24-pill err" style="font-size:10.5px">EOL · ${esc(eol.eol_date)}</span> <span class="hint" style="font-size:10.5px">${esc(t("epOverEolExpiredDesc", "End of Life — no longer receives OS security updates"))}</span>`);
                }
                if (eol.status === "soon") {
                  return kv(t("epOverOsSupportLbl", "OS Support"), `<span class="v24-pill warn" style="font-size:10.5px">EOL &lt;6m · ${esc(eol.eol_date)}</span> <span class="hint" style="font-size:10.5px">${esc(t("epOverEolSoonDesc", "Approaching End of Life — plan an OS upgrade"))}</span>`);
                }
                return kv(t("epOverOsSupportLbl", "OS Support"), `<span class="v24-pill ok" style="font-size:10.5px">${esc(t("epOverEolSupportedUntil", "Supported until {d}").replace("{d}", eol.eol_date))}</span>`);
              })()}
              ${(() => {
                const svcExact = new Set(["defaultaccount", "wdagutilityaccount", "wsiaccount", "system", "local service", "network service", "anonymous logon", "iusr", "iwam", "aspnet", "sqldebugger", "sshd", "inteltelemetryagent", "defaultapppool", "iis_iusrs", "nobody", "daemon"]);
                const svcPfx = ["dwm-", "umfd-", "iusr_", "iwam_", "nt authority\\", "nt service\\", "font driver host\\", "window manager\\", "healthmailbox", "sm_", "mssql", "sql", "sshd_", "__vmware", "inteltelemetry"];
                const isSvc = (n) => {
                  const s = String(n || "").trim();
                  if (!s || s.endsWith("$")) return true;
                  const l = s.toLowerCase();
                  return svcExact.has(l) || svcPfx.some((p) => l.startsWith(p));
                };
                const raw = Array.isArray(tel.user_accounts) && tel.user_accounts.length ? tel.user_accounts : (tel.logged_in_users || []);
                const seen = new Set();
                const clean = [];
                for (const u of raw) {
                  const name = typeof u === "string" ? u.trim() : String(u?.name || u?.user || "").trim();
                  if (!name || isSvc(name) || seen.has(name.toLowerCase())) continue;
                  seen.add(name.toLowerCase());
                  clean.push({ name, disabled: Boolean(typeof u === "object" && u && u.disabled) });
                }
                if (!clean.length) return "";
                const disTip = t("epOverDisabledAccount", "Disabled account");
                const html = clean.map((u) => u.disabled
                  ? `<span style="color:var(--red)" title="${esc(disTip)}">${esc(u.name)}</span>`
                  : `<span>${esc(u.name)}</span>`
                ).join(", ");
                return kv(t("epOverUserAccounts", "User accounts"), html);
              })()}
              ${kv(t("epOverBattery", "Battery"), inv0.hardware_health?.battery_pct != null ? `${Number(inv0.hardware_health.battery_pct)}%` : "")}
              ${(() => { const _mn = mapNodeForAgent(sel); const _lbl = sel.linked_topology_node_label || _mn?.label || sel.linked_topology_node_id || ""; return kv(t("epOverLanMap", "LAN map device"), _mn ? `<a href="#" id="v79-rmm-map-link" data-map-nid="${esc(_mn.id)}" style="color:var(--accent,#38bdf8);text-decoration:none;font-weight:600" title="${esc(t("epPageShowOnMapTip", "Switch to the Network Map tab, center on this linked device, and open its inspector."))}">${esc(_lbl)} →</a>` : (_lbl ? esc(_lbl) : "")); })()}
              ${kv(t("epOverAgentId", "Agent ID"), `<code style="font-size:10.5px">${esc(sel.agent_id)}</code>`)}
            </dl>
          </div>

          ${hasRmmPerm("rmm_agent_admin") || sel.notes ? `<div class="ep-sec">
            <div class="ep-sec-h">${ico("fileText", 14)} ${esc(t("commonProbeNotes", "Notes"))}</div>
            ${hasRmmPerm("rmm_agent_admin") ? `<textarea id="z9-ep-notes" rows="4" maxlength="4000" aria-label="${esc(t("commonProbeNotes", "Notes"))}" style="resize:vertical;width:100%;box-sizing:border-box;margin-bottom:8px">${esc(sel.notes || "")}</textarea>
            <button type="button" class="btn xs primary" id="z9-ep-notes-save" style="align-self:flex-start">${ico("save", 12)} ${esc(t("save", "Save"))}</button>`
    : `<div style="white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px">${esc(sel.notes)}</div>`}
          </div>` : ""}
        </div>
      </div>
    </div>`;
  }

  function wireOverview(view, sel) {
    view.querySelector("#v78-warranty-recheck")?.addEventListener("click", async () => {
      if (!sel) return;
      const btn = view.querySelector("#v78-warranty-recheck");
      if (btn) btn.disabled = true;
      try {
        const r = await fetchJson("/api/v60/warranties/lookup", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            device_id: sel.agent_id,
            hostname: sel.hostname || sel.agent_id,
            vendor: "auto",
            manufacturer: sel.manufacturer || "",
            serial: sel.serial_number || sel.serial || "",
          }),
        });
        toast(r.item?.warranty_end ? `${t("commonWarranty", "Warranty")}: ${r.item.warranty_end}` : (r.note_key
          ? t(r.note_key, r.api_note).replace(/\{(\w+)\}/g, (m, k) => (r.note_params && k in r.note_params ? String(r.note_params[k]) : m))
          : t("epOverWarrantyRechecked", "Warranty status refreshed")));
        renderRmmTabView(false);
      } catch (e) {
        toast(e.message, "err");
        if (btn) btn.disabled = false;
      }
    });

    view.querySelector("#v77-warranty-settings-link")?.addEventListener("click", (e) => {
      e.preventDefault();
      window.Z9SettingsCards.open("settings-v60-warranty-card");
    });
    view.querySelector("#v56-rmm-rd-consent")?.addEventListener("change", async (ev) => {
      try {
        await fetchJson("/api/v56/rmm-agent/rd/consent", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id, require_consent: !!ev.target.checked }),
        });
        toast(ev.target.checked ? t("epOverRdConsentOnToast", "User consent required for Remote Desktop.") : t("epOverRdConsentOffToast", "Unattended Server Remote Desktop enabled (Step-Up PIN still required)."));
        renderRmmTabView(false);
      } catch (e) {
        ev.target.checked = true;
        toast(e.message, "err");
      }
    });
    view.querySelector("#z9-ep-notes-save")?.addEventListener("click", async () => {
      const box = view.querySelector("#z9-ep-notes");
      try {
        const r = await fetchJson("/api/v56/rmm-agent/notes", { method: "POST", headers: rmmHeaders(), body: JSON.stringify({ agent_id: sel.agent_id, notes: box.value }) });
        sel.notes = box.value = r.notes;
        window.Z9RmmRedraw.settled(box);
        toast(t("commonSaved", "Saved"), "ok");
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelector("#v56-rmm-backup-state")?.addEventListener("change", async (ev) => {
      const v = ev.target.value;
      const enabled = v === "true" ? true : (v === "false" ? false : null);
      try {
        await fetchJson("/api/v56/rmm-agent/backup-state", {
          method: "POST",
          headers: rmmHeaders(),
          body: JSON.stringify({ agent_id: sel.agent_id, backup_enabled: enabled }),
        });
        toast(t("commonSaved", "Saved"), "ok");
        renderRmmTabView(false);
      } catch (e) { toast(e.message, "err"); }
    });
    view.querySelectorAll(".v56-rmm-clr-al").forEach((b) => {
      b.addEventListener("click", async () => {
        try {
          await fetchJson("/api/v56/rmm-agent/alerts/clear", {
            method: "POST",
            headers: rmmHeaders(),
            body: JSON.stringify({ agent_id: sel.agent_id, alert_id: b.getAttribute("data-alid") || "" }),
          });
          renderRmmTabView(false);
        } catch (e) { toast(e.message, "err"); }
      });
    });
    (async () => {
      const box = view.querySelector("#v74-upc-body");
      const nEl = view.querySelector("#v74-upc-n");
      if (!box) return;
      try {
        const r = await fetchJson(`/api/v56/rmm-agent/upcoming?agent_id=${encodeURIComponent(sel.agent_id)}`, { headers: rmmHeaders() });
        const items = r.items || [];
        if (nEl) nEl.textContent = String(items.length);
        const kindLbl = { script: t("epOverUpcScript", "Script"), flow: t("epOverUpcFlow", "Automation flow"), patch: t("epOverUpcPatch", "OS updates"),
          app_patch: t("epOverUpcAppPatch", "App updates"), log_scan: t("epOverUpcLogScan", "Log-file scan"), maintenance: t("commonUpcMaint", "Maintenance window") };
        const every = (m) => (!m ? "" : m % 10080 === 0 ? t("epOverUpcEveryW", "every {n} wk").replace("{n}", m / 10080)
          : m % 1440 === 0 ? t("epOverUpcEveryD", "every {n} d").replace("{n}", m / 1440)
          : m % 60 === 0 ? t("epOverUpcEveryH", "every {n} h").replace("{n}", m / 60) : t("epOverUpcEveryM", "every {n} min").replace("{n}", m));
        const when = (ts) => window.Z9I18n?.formatTs?.(new Date(ts * 1000).toISOString()) || new Date(ts * 1000).toLocaleString();
        box.innerHTML = items.length ? `<table class="inv-table" style="font-size:12px"><thead><tr>
            <th>${esc(t("epOverUpcColWhen", "Next run"))}</th><th>${esc(t("epOverUpcColWhat", "What"))}</th><th>${esc(t("epOverUpcColType", "Type"))}</th><th>${esc(t("epOverUpcColRepeat", "Repeats"))}</th><th>${esc(t("epOverUpcColVia", "Via"))}</th>
          </tr></thead><tbody>${items.map((i) => `<tr>
            <td style="white-space:nowrap">${esc(when(i.next_ts))}${i.kind === "maintenance" ? ` – ${String(i.until_hour).padStart(2, "0")}:00` : ""}</td>
            <td><strong>${esc(i.kind === "app_patch" ? t("epOverUpcAppPatchName", "Third-party app updates") : i.name)}</strong>${i.last_run_summary ? `<div class="hint" style="margin:0;font-size:11px">${esc(t("epOverUpcLast", "Last run"))}: ${esc(lastRunText(i))}</div>` : ""}</td>
            <td><span class="badge" style="font-size:10px">${esc(kindLbl[i.kind] || i.kind)}</span></td>
            <td>${esc(every(i.interval_min))}</td>
            <td>${esc(i.via_folder ? t("polUpcVia", "policy folder") : i.via ? t("epOverUpcGroup", "group {name}").replace("{name}", i.via) : t("epOverUpcDirect", "this endpoint"))}</td>
          </tr>`).join("")}</tbody></table>`
          : `<span class="hint" style="margin:0">${esc(t("epOverUpcNone", "Nothing scheduled for this endpoint in the next 14 days. Schedules are set up under Asset Groups & Scheduled Runs."))}</span>`;
      } catch (e) {
        if (nEl) nEl.textContent = "!";
        box.innerHTML = `<span class="hint" style="margin:0;color:var(--danger,#ef4444)">${esc(e.message)}</span>`;
      }
    })();
  }

  window.Z9RmmOverview = { overviewPane, wireOverview };
})();
