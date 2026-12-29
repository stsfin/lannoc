/* Z9 Control Center — The card with the fleet's scorecard in Settings → MSP & RMM. Its tabs for update rules and the ComStore come from their own
 * files (addTab); the scorecard itself and the audit log are here. */
(() => {
  "use strict";

  const { t, esc, ico, rmmHeaders, fetchJson, newSettingsCard, keepCard, loadOrSay, moreRows, tabView } = window.Z9Core;
  const URL = "/api/v82/overview", ORDER = ["scorecard", "patch", "comstore", "audit"], RECORDS = 6;
  const tabs = {};
  let current = "scorecard", refresh = null, loaded = null;

  // render(box, data, again, fresh): data is what the server answers on /api/v82/overview
  const addTab = (id, name, render) => {
    tabs[id] = {
      id, name,
      render: async (box, again, fresh) => {
        if (id === current) refresh = again;
        const data = loaded || await fetchJson(URL, { headers: rmmHeaders() });
        loaded = null;
        await render(box, data, again, fresh);
      },
    };
  };

  async function mount() {
    const card = newSettingsCard("z9-phase29-card", "rmm");
    if (!card) return;
    const title = `${ico("building", 16)} ${esc([t("scoreTabScorecard", "Scorecard"), t("scoreTabPatch", "Patch Policies"), t("comstoreTabComStore", "ComStore"), t("scoreAirgapLog", "Audit log")].join(" · "))}`;
    const data = await loadOrSay(card, title, URL, mount, rmmHeaders());
    if (!data) return;
    loaded = data;
    const shown = ORDER.filter((id) => id !== "audit" || data.compliance_audit);  // only for those who may read it
    const key = [window.Z9I18n?.getLang?.(), ...shown].join();
    if (card.dataset.drawn === key) { refresh?.(); return; }
    card.dataset.drawn = key;
    card.innerHTML = `
      <div class="settings-card-head"><h2 style="display:inline-flex;align-items:center;gap:6px">${title}</h2></div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px"></div>
      <div></div>`;
    tabView(card.children[1], card.children[2], shown.map((id) => tabs[id]), current, (id) => { current = id; });
  }

    const pct = (v) => (v == null ? "—" : `${v}%`);  // a value no endpoint has reported is not 100%

  const gradeColor = (g) => (/^[AB]/.test(g || "") ? "var(--green)" : /^[CD]/.test(g || "") ? "var(--amber)" : g ? "var(--red)" : "var(--muted)");

  addTab("scorecard", () => t("scoreTabScorecard", "Scorecard"), (box, data) => {
    const sc = data.scorecard || {};
    box.innerHTML = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin-bottom:10px">
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
          <div class="hint" style="font-size:11px">${esc(t("scoreGradeLbl", "Executive Grade"))}</div>
          <div style="font-size:20px;font-weight:700;color:${gradeColor(sc.grade)}">${esc(sc.grade || "—")}${sc.composite_score == null ? "" : ` (${esc(sc.composite_score)})`}</div>
        </div>
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
          <div class="hint" style="font-size:11px">${esc(t("scorePatchPctLbl", "Patch Compliance"))}</div>
          <div style="font-size:18px;font-weight:700">${esc(pct(sc.patch_compliance_pct))}</div>
        </div>
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
          <div class="hint" style="font-size:11px">${esc(t("commonMobOnline", "Online"))}</div>
          <div style="font-size:18px;font-weight:700">${esc(pct(sc.sla_uptime_pct))}</div>
        </div>
        <div style="padding:8px;border:1px solid var(--border);border-radius:8px;text-align:center">
          <div class="hint" style="font-size:11px">${esc(t("scoreEncPctLbl", "Encryption"))}</div>
          <div style="font-size:18px;font-weight:700">${esc(pct(sc.encryption_pct))}</div>
        </div>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <a class="btn xs primary" href="/api/v82/scorecard?format=html" target="_blank" rel="noopener">${esc(t("scoreExportScorecard", "Open Printable Scorecard"))}</a>
        <span class="hint" style="font-size:11.5px;align-self:center">${esc(t("scoreLifecycleCount", "Hardware lifecycle flags"))}: ${(sc.lifecycle_flags || []).length}</span>
      </div>`;
  });

  addTab("audit", () => t("scoreAirgapLog", "Audit log"), (box, data) => {
    const aud = data.compliance_audit || { chain_valid: true, total_records: 0, records: [] };
    const rows = (aud.records || []).slice(0, RECORDS).map((r) =>
      `<div style="font-size:11.5px;padding:4px 6px;border-bottom:1px solid var(--border)"><code>#${esc(r.seq)}</code> <b>${window.Z9People.tag(r.actor)}</b> · ${esc(r.action)} · ${esc(r.target)} <span class="hint">${esc(String(r.hash || "").slice(0, 10))}…</span></div>`
    ).join("") || `<div class="hint" style="font-size:11.5px">${esc(t("scoreNoAuditRecs", "No compliance chain entries recorded yet."))}</div>`;
    box.innerHTML = `
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:8px">
        <span class="v24-pill ${aud.chain_valid ? "ok" : "err"}" style="font-size:11px">${aud.chain_valid ? esc(t("scoreChainValid", "SHA-256 Audit Chain Verified")) : esc(t("scoreChainBroken", "Audit Chain Integrity Warning"))} (${esc(aud.total_records || 0)})</span>
      </div>
      <div>${rows}${moreRows(Number(aud.total_records || 0), RECORDS)}</div>`;
  });

  keepCard(mount);
  window.Z9FleetScorecard = { addTab };
})();
