/* Z9 Control Center — The settings card for Checkmk: the connection, and its open problems with acknowledge and downtime. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, rmmHeaders, postJson, errorText, newSettingsCard, keepCard, drawCard, loadOrSay, press, moreRows } = window.Z9Core;

  async function mountCheckmkCard(fresh) {
    const card = newSettingsCard("p19-checkmk-card", "telemetry");
    if (!card) return;
    const title = `${ico("activity", 15)} ${esc(t("checkmkTitle", "Checkmk REST API v1"))}`;
    const res = await loadOrSay(card, title, "/api/v59/checkmk/status", mountCheckmkCard, rmmHeaders());
    if (!res) return;
    const c = res.config || {};
    const names = { DOWN: t("offlineWord", "Offline"), UNREACH: t("offlineWord", "Offline"), CRIT: t("logAlertSevCrit", "Critical"), WARN: t("logAlertSevWarn", "Warning"), UNKNOWN: t("commonStUnknown", "Unknown") };
    const live = res.enabled && res.ok;
    const rows = live ? (res.problems || []).slice(0, 12) : [];
    const problems = !live ? esc(res.ok ? "" : errorText(res)) : rows.map((p) => `<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;padding:4px 0;border-bottom:1px solid var(--border)">
            <span style="min-width:0;overflow-wrap:anywhere;${p.acknowledged || p.in_downtime ? "opacity:.6" : ""}"><b style="color:${["DOWN", "CRIT"].includes(p.state_label) ? "var(--red)" : "var(--amber)"}">${esc(names[p.state_label] || p.state_label)}</b> ${esc(p.host_name)}${p.service ? ` / ${esc(p.service)}` : ""}</span>
            <span style="display:flex;gap:4px;flex-shrink:0" data-cmk-host="${esc(p.host_name)}" data-cmk-svc="${esc(p.service)}">
              ${p.acknowledged ? "" : `<button type="button" class="btn xs" data-cmk-do="acknowledge">${esc(t("checkmkAck", "Ack"))}</button>`}
              ${p.in_downtime ? "" : `<button type="button" class="btn xs" data-cmk-do="downtime">${esc(t("checkmkDowntime", "1h Downtime"))}</button>`}
            </span>
          </div>`).join("") || esc(t("checkmkNoProbs", "No active Checkmk problems."));
    drawCard(card, `
      <div class="settings-card-head">
        <h2>${title}</h2>
        <span class="badge" id="p19-cmk-badge">${esc(live ? t("cmkCounts", "Hosts: {hosts} ({down} down) · critical: {crit} · warning: {warn}", res.counts || {}) : t("checkmkBadge", "Monitoring"))}</span>
      </div>
        <p class="hint" style="margin:0 0 8px">${esc(t("checkmkDesc", "Connect to Checkmk Raw / Enterprise / Cloud using an Automation User to sync hosts, live OK/WARN/CRIT service states, acknowledge problems, and schedule downtimes."))}</p>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px">
          <input id="p19-cmk-url" value="${esc(c.url || "")}" placeholder="https://cmk.example.com">
          <input id="p19-cmk-site" value="${esc(c.site || "")}" placeholder="${esc(t("checkmkSitePh", "Site name (e.g. prod)"))}">
          <input id="p19-cmk-user" value="${esc(c.username || "")}" placeholder="${esc(t("checkmkUserPh", "Automation user (e.g. automation)"))}">
          <input id="p19-cmk-sec" type="password" autocomplete="new-password" placeholder="${esc(t("checkmkSecPh", "Automation secret"))}">
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
          <label class="badge" style="cursor:pointer"><input type="checkbox" id="p19-cmk-en" ${c.enabled ? "checked" : ""}> ${esc(t("commonEnabled", "Enabled"))}</label>
          <label class="badge" style="cursor:pointer"><input type="checkbox" id="p19-cmk-insec" ${c.insecure ? "checked" : ""}> ${esc(t("checkmkSkipTls", "Skip TLS verify"))}</label>
          <button type="button" class="btn primary sm" id="p19-cmk-save">${esc(t("commonSave", "Save"))}</button>
          <button type="button" class="btn sm" id="p19-cmk-test">${esc(t("commonTestConn", "Test Connection"))}</button>
          <span id="p19-cmk-msg" class="hint" role="status"></span>
        </div>
        <div id="p19-cmk-problems" class="hint">${problems}${live ? moreRows(res.problem_total || 0, rows.length) : ""}</div>`, fresh);

    const el = (id) => card.querySelector(`#p19-cmk-${id}`);
    const say = (text) => { const line = document.getElementById("p19-cmk-msg"); if (line) line.textContent = text; };
    const work = (id, fn) => press(el(id), async () => {
      say(t("commonLoading", "Loading…"));
      try { say(await fn()); } catch (e) { say(`❌ ${trMsg(e.message)}`); }
    });
    const form = () => ({ enabled: el("en").checked, url: el("url").value.trim(), site: el("site").value.trim(), username: el("user").value.trim(), secret: el("sec").value.trim(), insecure: el("insec").checked });
    work("save", async () => {
      await postJson("/api/v59/checkmk/config", form());
      await mountCheckmkCard(true);
      return t("commonSavedTick", "✓ Saved.");
    });
    work("test", async () => {
      const done = await postJson("/api/v59/checkmk/test", form());
      return t("cmkTestOk", "Connected to Checkmk {version}. Hosts: {n}", { version: done.version, n: done.host_count });
    });
    card.querySelectorAll("[data-cmk-do]").forEach((b) => press(b, async () => {
      const at = b.parentElement.dataset;
      await postJson(`/api/v59/checkmk/${b.dataset.cmkDo}`, { host_name: at.cmkHost, service: at.cmkSvc, duration_min: 60 });
      setTimeout(mountCheckmkCard, 1500);  // Checkmk needs a moment before its lists show it
    }));
  }

  keepCard(mountCheckmkCard);
})();
