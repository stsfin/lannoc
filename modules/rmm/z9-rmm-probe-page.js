/* Z9 Control Center — The page of a network probe: what it reports, plus the customer, site and notes set here. */
(() => {
  "use strict";

  const { t, esc, ico, toast, fetchJson, authHeaders } = window.Z9Core;
  const { S, custOptions, hasRmmPerm, probeCustomer, renderRmmTabView } = window.Z9RmmStore;

  // A network probe's own page: what it reports, plus a site and notes that can be set here.
  function probePageHtml(p) {
    const ts = (v) => (v ? esc(window.Z9I18n?.formatTs?.(v) || String(v)) : "—");
    const row = (lbl, val) => `<div style="display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid var(--border)"><span class="hint" style="margin:0">${esc(lbl)}</span><span style="text-align:right">${val}</span></div>`;
    return `
      <div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap">
        <button type="button" class="btn xs primary" id="v76-probe-back">← ${esc(t("epPageBack", "All endpoints"))}</button>
      </div>
      <div class="settings-card ep-page" style="margin:0;gap:14px">
        <div class="ep-head">
          <div class="ep-osicon">${ico("cpu", 26)}</div>
          <div class="ep-id">
            <h2>
              ${esc(p.name || p.hostname || p.id)}
              <span class="v24-pill ${p.online ? "ok" : "warn"}" style="font-size:11px">${esc(p.online ? t("commonOnlineLbl", "Online") : t("commonOfflineLbl", "Offline"))}</span>
              <span class="badge" style="font-size:10px">${esc(t("probePageOnlyBadge", "Probe Only"))}</span>
              ${p.agentVersion ? `<span class="badge" style="font-size:10px">${esc(/^v/i.test(p.agentVersion) ? p.agentVersion : `v${p.agentVersion}`)}</span>` : ""}
            </h2>
            <div class="hint" style="margin:4px 0 0">${esc(p.os || "—")} · <code>${esc(p.sourceIp || "—")}</code> · ${esc(t("probePageRole", "network probe"))}</div>
            <div class="hint" style="margin:2px 0 0">${esc(t("probePageOnlyDesc", "network discovery only (no RMM endpoint control)"))}</div>
          </div>
        </div>
        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:12px">
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("info", 14)} ${esc(t("probePageDetails", "Details"))}</div>
            ${row(t("probePageSubnet", "Subnet"), `<code>${esc(p.subnet || "—")}</code>`)}
            ${row(t("probePageHostsLbl", "Hosts found"), esc(String(p.hostCount || 0)))}
            ${row(t("probePageOnlineHosts", "Hosts online"), esc(String(p.onlineCount || 0)))}
            ${row(t("probePageOnMap", "Matched to map devices"), esc(String(p.matchedCount || 0)))}
            ${row(t("probePageNotOnMap", "Not on the map yet"), esc(String(p.unmatchedCount || 0)))}
            ${row(t("probePageScanTime", "Last scan took"), p.scanDurationMs ? esc(`${(p.scanDurationMs / 1000).toFixed(1)} s`) : "—")}
            ${row(t("probePageEnrolled", "Enrolled"), ts(p.enrolledAt))}
            ${row(t("probePageColSeen", "Last seen"), ts(p.lastSeen))}
            ${row("ID", `<code>${esc(p.id)}</code>`)}
          </div>
          <div class="ep-sec">
            <div class="ep-sec-h">${ico("map", 14)} ${esc(t("probePageCustSiteNotes", "Customer, site and notes"))}</div>
            <p class="hint" style="margin:0 0 8px;font-size:11.5px">${esc(t("probePageSiteHint", "The site set here replaces the one the probe was installed with."))}</p>
            ${hasRmmPerm("rmm_agent_admin") ? `
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("commonCustomer", "Customer"))}</span><select id="v76-probe-cust">${custOptions(p.customerId || "")}</select></label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("commonSite", "Site"))}</span><select id="v76-probe-site"></select></label>
            <label style="display:flex;flex-direction:column;gap:4px;font-size:12px;margin-bottom:8px"><span>${esc(t("commonProbeNotes", "Notes"))}</span><textarea id="v76-probe-notes" rows="5" maxlength="4000" placeholder="${esc(t("probePageNotesPh", "e.g. where it is plugged in, who to call, what it watches"))}" style="resize:vertical">${esc(p.notes || "")}</textarea></label>
            <button type="button" class="btn primary" id="v76-probe-save" style="justify-self:start;align-self:flex-start;white-space:nowrap">${ico("save", 12)} ${esc(t("probePageSave", "Save"))}</button>` : `
            ${row(t("commonCustomer", "Customer"), esc(probeCustomer(p) || "—"))}
            ${row(t("commonSite", "Site"), esc(p.siteName || "—"))}
            <div style="white-space:pre-wrap;margin-top:8px">${esc(p.notes || "")}</div>`}
          </div>
        </div>
      </div>`;
  }

  function wireProbePage(view, selProbe) {
    view.querySelector("#v76-probe-back")?.addEventListener("click", () => { S.probeId = ""; renderRmmTabView(true); });
    window.Z9Sites?.mountPicker(view.querySelector("#v76-probe-site"), selProbe.siteName || "", null, [
      ...S.customers.flatMap((c) => c.sites || []),
      ...S.agents.map((a) => a.site),
    ]);
    view.querySelector("#v76-probe-save")?.addEventListener("click", async () => {
      try {
        const res = await fetchJson("/api/v52/probe/update", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ probeId: selProbe.id, customerId: String(view.querySelector("#v76-probe-cust")?.value || ""), siteName: String(view.querySelector("#v76-probe-site")?.value || "").trim(), notes: String(view.querySelector("#v76-probe-notes")?.value || "") }),
        });
        const cached = S.probes.find((x) => x.id === selProbe.id);
        if (cached && res) { cached.siteName = res.siteName || ""; cached.notes = res.notes || ""; cached.customerId = res.customerId || ""; }
        toast(t("probePageSaved", "Probe saved."));
        renderRmmTabView(true);
      } catch (e) { toast(e.message, "err"); }
    });
  }

  window.Z9RmmProbePage = { probePageHtml, wireProbePage };
})();
