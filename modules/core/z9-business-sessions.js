/* Z9 Control Center — Who is signed in with an account, and the audit log of the accounts (Settings). */
(() => {
  "use strict";

  const { t, esc, trMsg, authHeaders, fetchJson, fetchOk, newSettingsCard, press, say } = window.Z9Core;
  const BM = window.Z9Business;
  const ID = "settings-v34-audit-card";
  const el = (id) => document.getElementById(id);
  const when = (ts) => window.Z9I18n.formatDateTime(ts) || String(ts || "");
  let asked = 0;

  async function load() {
    const body = el("v34-sa-body");
    if (!body) return;
    const mine = ++asked;
    if (!BM.config()?.accounts) {
      body.textContent = t("bizUserNoneYet", "Nobody has an account yet. Add one for yourself first and tick Administrators. Until then, everyone signs in with the Admin PIN.");
      return;
    }
    let data;
    try {
      data = await fetchJson("/api/v34/business/sessions", { headers: authHeaders(), ...BM.TIMEOUT });
    } catch (e) {
      if (mine === asked) body.innerHTML = `<span style="color:var(--red)">❌ ${esc(trMsg(e.message))}</span>`;
      return;
    }
    if (mine !== asked) return;
    const { sessions = [], audit = [] } = data;
    body.innerHTML = `
      <div style="font-weight:700;margin-bottom:4px">${esc(t("bizSessActiveSessLbl", "Active Sessions"))} (${sessions.length})</div>
      <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:10px;max-height:160px;overflow:auto">
        ${sessions.map((s) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 8px;border-radius:6px;background:rgba(148,163,184,.08);font-size:11px">
          <span><b>${window.Z9People.tag(s.username)}</b> · ${esc(s.ip_addr || "—")} · ${esc(when(s.created_at))} · <code>${esc(s.token_prefix)}…</code></span>
          <button type="button" class="btn xs v34-s-rev" data-pfx="${esc(s.token_prefix)}" data-name="${esc(s.username)}">${esc(t("bizSessRevokeBtn", "Revoke"))}</button>
        </div>`).join("") || `<div class="hint">—</div>`}
      </div>
      <div style="font-weight:700;margin-bottom:4px">${esc(t("bizSessAuditLbl", "Recent Audit Log"))}</div>
      <div style="display:flex;flex-direction:column;gap:3px;max-height:190px;overflow:auto;font-size:11px">
        ${audit.map((a) => `<div style="padding:3px 6px;border-radius:4px;background:rgba(148,163,184,.06)"><b>${window.Z9People.tag(a.username)}</b> · <code>${esc(a.action)}</code> ${esc(a.target || "")} <span class="hint">${esc(when(a.ts))}</span></div>`).join("") || `<div class="hint">—</div>`}
      </div>`;
    body.querySelectorAll(".v34-s-rev").forEach((b) => press(b, async () => {
      if (!(await window.Z9UI.confirm(t("sessionRevokeAsk", "End this sign-in of {name}? They have to sign in again on that device.", { name: b.dataset.name }), { danger: true }))) return;
      await fetchOk("/api/v34/business/sessions/revoke", { method: "POST", headers: authHeaders(), body: JSON.stringify({ tokenPrefix: b.dataset.pfx }), ...BM.TIMEOUT });
      await load();
    }));
  }

  function mount() {
    const card = newSettingsCard(ID, "business");
    if (!card) return;
    if (!el("v34-sa-body")) {
      card.innerHTML = `
        <div class="settings-card-head"><h2 id="v34-sa-title"></h2><button type="button" class="btn xs" id="v34-sa-refresh">🔄</button></div>
        <div id="v34-sa-body" class="hint">${esc(t("commonLoading", "Loading…"))}</div>`;
      press(el("v34-sa-refresh"), load);
    }
    say("v34-sa-title", `🛡️ ${t("bizSessTitle", "Active Sessions & Audit Log")}`);
    load();
  }

  BM.onConfig((cfg) => { if (cfg) mount(); });
  window.addEventListener("z9:accounts-changed", load);
  window.addEventListener("z9:langchange", () => { if (el("v34-sa-body")) mount(); });
})();
