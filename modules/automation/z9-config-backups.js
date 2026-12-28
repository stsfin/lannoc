/* Z9 Control Center — Backups of the configuration of switches and routers: now, on a schedule, and what changed between two of them. */
(() => {
  "use strict";

  const { t, esc, press, askDelete, errorText } = window.Z9Core;
  const { addBox, boxHead, redText, loadingText, get, post, fillOut, allNodes, nodeOptions } = window.Z9NocSuite;
  const BACKUPS = "/api/noc/config-backups";
  const SCHEDULES = "/api/noc/config-schedules";
  const HOURS = [6, 12, 24, 72, 168];

  const when = (sec) => window.Z9I18n.formatTs(sec);
  const everyText = (h) => t("everyHoursOpt", "Every {h}h", { h });

  function schedState(s) {
    if (s.lastError) return `<span style="color:var(--red)">${esc(t("cfgSchedFailed", "Failed (×{n}): {why}", { n: s.failCount || 1, why: errorText(s.lastError) }))}</span>`;
    if (!s.lastOkTs) return `<span class="hint">${esc(t("cfgSchedNotYet", "Not run yet"))}</span>`;
    return `<span style="color:var(--green)">✓ ${esc(when(s.lastOkTs))}</span>`;
  }

  const schedRow = (s, i) => `<tr data-idx="${i}" ${s.enabled ? "" : 'style="opacity:.6"'}>
    <td>${esc(s.label || s.nodeId)}<div class="hint">${esc(s.ip)}</div></td>
    <td>${esc(everyText(s.intervalHours))}${s.enabled ? "" : ` · ${esc(t("paused", "Paused"))}`}</td>
    <td>${schedState(s)}${s.lastChangeTs ? `<div class="hint">${esc(t("cfgSchedChanged", "Last change: {when}", { when: when(s.lastChangeTs) }))}</div>` : ""}</td>
    <td>${s.nextRunTs ? esc(when(Math.max(s.nextRunTs, Date.now() / 1000))) : "–"}</td>
    <td style="white-space:nowrap">
      <button type="button" class="btn xs" data-act="run">${esc(t("v56RmmRunNowBtn", "Run Now"))}</button>
      <button type="button" class="btn xs" data-act="toggle">${esc(s.enabled ? t("cfgBackupTmPause", "Pause") : t("cfgBackupTmResume", "Resume"))}</button>
      <button type="button" class="btn xs" data-act="edit">${esc(t("dnsCtlEditProv", "Edit"))}</button>
      <button type="button" class="btn xs danger" data-act="delete">${esc(t("deleteBtn", "Delete"))}</button>
    </td></tr>`;

  const formHtml = () => `
    ${boxHead("save", t("configBackupTitle", "Switch / Router Config Backups & Diffs"), t("configBackupDesc", "Pull running-config snapshots from MikroTik RouterOS or SSH-enabled switches, compare diffs, and alert on unexpected configuration drift."))}
    <div class="nocp-row">
      <select id="nocp-cfg-node"><option value="">${esc(t("selectDeviceOpt", "-- Select device --"))}</option>${nodeOptions()}</select>
      <select id="nocp-cfg-kind">
        <option value="routeros_rest">MikroTik RouterOS (REST)</option>
        <option value="routeros">MikroTik RouterOS (SSH)</option>
        <option value="ssh">${esc(t("optGenericSsh", "Generic SSH (running-config)"))}</option>
      </select>
      <input type="text" id="nocp-cfg-user" placeholder="admin" style="width:100px" />
      <input type="password" id="nocp-cfg-pass" autocomplete="new-password" placeholder="${esc(t("passwordPh", "Password"))}" style="width:110px" />
      <input type="number" id="nocp-cfg-port" value="22" min="1" max="65535" title="${esc(t("portPh", "Port"))} (SSH)" aria-label="${esc(t("portPh", "Port"))} (SSH)" style="width:70px" />
      <button type="button" class="btn primary xs" id="nocp-cfg-snap">${esc(t("snapshotNowBtn", "Snapshot Now"))}</button>
    </div>
    <div class="nocp-row">
      <select id="nocp-cfg-every">${HOURS.map((h) => `<option value="${h}" ${h === 24 ? "selected" : ""}>${esc(everyText(h))}</option>`).join("")}</select>
      <label class="hint" style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="nocp-cfg-alert" checked /> ${esc(t("cfgSchedAlert", "Alert me when the configuration changes"))}</label>
      <label class="hint" style="display:inline-flex;align-items:center;gap:5px"><input type="checkbox" id="nocp-cfg-key" /> ${esc(t("cfgSchedUseKey", "Sign in with the SSH key of the Z9 server instead of a password"))}</label>
      <button type="button" class="btn xs" id="nocp-cfg-sched">${esc(t("cfgSchedSave", "Save schedule"))}</button>
    </div>
    <div id="nocp-cfg-out"></div>
    <div style="font-weight:600;margin:10px 0 2px">${esc(t("cfgSchedTitle", "Scheduled backups"))}</div>
    <div class="hint" style="font-size:11.5px;margin-bottom:6px">${esc(t("cfgSchedHint", "A failed backup is alerted too, when alerts are turned on."))}</div>
    <div id="nocp-cfg-list">${loadingText()}</div>
  `;

  function draw(box) {
    box.innerHTML = formHtml();
    const q = (sel) => box.querySelector(sel);
    const sel = q("#nocp-cfg-node"), pass = q("#nocp-cfg-pass"), useKey = q("#nocp-cfg-key"), out = q("#nocp-cfg-out");
    const nodeId = () => sel.selectedOptions[0]?.dataset.nid || "";
    // Runs a button's work; what goes wrong stands under the form.
    const act = (btn, work) => press(btn, async () => { try { await work(); } catch (e) { out.innerHTML = redText(e.message); } });
    const form = () => ({
      nodeId: nodeId(), ip: sel.value, kind: q("#nocp-cfg-kind").value,
      username: q("#nocp-cfg-user").value.trim() || "admin",
      password: useKey.checked ? "" : pass.value,
      port: Number(q("#nocp-cfg-port").value) || 22,
    });

    // The saved backups of the chosen device, two of which can be compared.
    async function showFiles() {
      const id = nodeId();
      if (!id) { out.innerHTML = ""; return; }
      out.innerHTML = loadingText();
      const files = (await get(`${BACKUPS}?nodeId=${encodeURIComponent(id)}`)).files || [];
      if (id !== nodeId()) return;  // another device was chosen meanwhile
      const options = (chosen) => files.map((f, i) => `<option ${i === chosen ? "selected" : ""}>${esc(f)}</option>`).join("");
      out.innerHTML = files.length
        ? `<div class="nocp-row"><select id="nocp-diff-a">${options(0)}</select><select id="nocp-diff-b">${options(1)}</select><button type="button" class="btn xs" id="nocp-diff-btn">${esc(t("compareDiffBtn", "Compare Diff"))}</button></div><div id="nocp-diff-view"></div>`
        : `<span class="hint">${esc(t("noConfigBackups", "No config snapshots saved for this device yet."))}</span>`;
      const btn = q("#nocp-diff-btn");
      if (btn) btn.onclick = () => fillOut(q("#nocp-diff-view"), async () => {
        const d = await post(BACKUPS, { action: "diff", nodeId: id, fileA: q("#nocp-diff-a").value, fileB: q("#nocp-diff-b").value });
        return `<pre class="nocp-diff">${esc(d.same ? t("cfgDiffSame", "No differences") : d.diff)}</pre>`;
      }, btn);
    }
    const refreshFiles = () => showFiles().catch((e) => { out.innerHTML = redText(e.message); });
    sel.onchange = () => { pass.placeholder = t("passwordPh", "Password"); refreshFiles(); };
    useKey.onchange = () => { pass.disabled = useKey.checked; };

    act(q("#nocp-cfg-snap"), async () => {
      if (!sel.value) { sel.focus(); return; }
      out.innerHTML = loadingText();
      await post(BACKUPS, { action: "backup", ...form() });
      await showFiles();
    });

    function edit(s) {
      const opt = [...sel.options].find((o) => o.dataset.nid === s.nodeId) || [...sel.options].find((o) => o.value === s.ip);
      if (opt) opt.selected = true;
      q("#nocp-cfg-kind").value = s.kind;
      q("#nocp-cfg-user").value = s.username;
      q("#nocp-cfg-port").value = s.port;
      pass.value = "";
      pass.placeholder = s.hasPassword ? t("commonSecTokSavedPh", "saved, leave empty to keep it") : t("passwordPh", "Password");
      useKey.checked = !s.hasPassword;
      useKey.onchange();
      const every = q("#nocp-cfg-every");
      if (![...every.options].some((o) => Number(o.value) === s.intervalHours)) every.add(new Option(everyText(s.intervalHours), s.intervalHours));
      every.value = s.intervalHours;
      q("#nocp-cfg-alert").checked = s.alertOnDrift;
      refreshFiles();
    }

    const ACTS = {
      edit,
      run: async (s) => { showSchedules(await post(SCHEDULES, { action: "run", id: s.id })); await showFiles(); },
      toggle: async (s) => showSchedules(await post(SCHEDULES, { action: "save", schedule: { id: s.id, enabled: !s.enabled } })),
      delete: async (s) => { if (await askDelete(s.label || s.ip)) showSchedules(await post(SCHEDULES, { action: "delete", id: s.id })); },
    };

    function showSchedules(d) {
      const list = d.schedules || [];
      const el = q("#nocp-cfg-list");
      el.innerHTML = list.length
        ? `<table class="nocp-table"><thead><tr><th>${esc(t("colDevice", "Device"))}</th><th></th><th>${esc(t("colStatus", "Status"))}</th><th>${esc(t("v56RmmNextRun", "Next run"))}</th><th></th></tr></thead><tbody>${list.map(schedRow).join("")}</tbody></table>`
        : `<span class="hint">${esc(t("cfgSchedNone", "No scheduled backups yet."))}</span>`;
      el.querySelectorAll("[data-act]").forEach((btn) => act(btn, () => ACTS[btn.dataset.act](list[Number(btn.closest("tr").dataset.idx)])));
    }

    act(q("#nocp-cfg-sched"), async () => {
      if (!sel.value) { sel.focus(); return; }
      const d = await post(SCHEDULES, { action: "save", schedule: {
        ...form(), label: allNodes().find((n) => n.id === nodeId())?.label || "", clearPassword: useKey.checked,
        intervalHours: Number(q("#nocp-cfg-every").value), alertOnDrift: q("#nocp-cfg-alert").checked, enabled: true,
      } });
      pass.value = "";
      out.innerHTML = "";
      showSchedules(d);
    });
    get(SCHEDULES).then(showSchedules).catch((e) => { q("#nocp-cfg-list").innerHTML = redText(e.message); });
  }

  addBox("infra", 30, draw);
})();
