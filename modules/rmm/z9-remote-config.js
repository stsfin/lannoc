/* Z9 Control Center — A tab of the window "Deep Control": reads and writes one registry value, sysctl or /etc/ file of an endpoint, with
 * a snapshot of each change to go back to. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, fetchJson, drawCard, moreRows } = window.Z9Core;
  const { addTab, agentOf, chosen, agentSelect, statusLine, runOnAgent } = window.Z9DeepControl;

  async function render(box, again, fresh) {
    const snaps = await fetchJson("/api/v59/config-snapshots", { headers: rmmHeaders() });
    const label = t("remCfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor");
    const snapState = (s) => (s.rolled_back ? t("remCfgStRolledBack", "Rolled Back") : s.state === "failed" ? t("commonStFailed", "Failed") : s.state === "queued" ? t("commonOpWaiting", "Queued: waiting for the endpoint to pick it up…") : "");
    drawCard(box, `
          <div class="settings-card" style="margin:0 0 10px;gap:8px">
            <h4 style="margin:0">${ico("wrench", 14)} ${esc(t("remCfgTitle", "Remote Registry / Sysctl / /etc/ Config Editor"))}</h4>
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:8px">
              ${agentSelect("v59-cf-agent")}
              <select id="v59-cf-kind">
                <option value="registry">${esc(t("remCfgKindRegistry", "Windows Registry (HKLM:\\...)"))}</option>
                <option value="sysctl">Linux/macOS sysctl</option>
                <option value="etc_file">${esc(t("remCfgKindEtcFile", "Linux/macOS /etc/ File"))}</option>
              </select>
              <input id="v59-cf-key" type="text" placeholder="${esc(t("remCfgKeyPathPh", "Key or /etc/ path"))}" />
              <input id="v59-cf-valname" type="text" placeholder="${esc(t("remCfgValNamePh", "Registry Value Name (optional)"))}" />
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
              <textarea id="v59-cf-old" rows="2" placeholder="${esc(t("remCfgOldValPh", "Previous value (for diff & rollback)"))}"></textarea>
              <textarea id="v59-cf-new" rows="2" placeholder="${esc(t("remCfgNewValPh", "New value to apply"))}"></textarea>
            </div>
            <div style="display:flex;gap:8px">
              <button type="button" class="btn xs" id="v59-cf-read">${esc(t("remCfgReadCurrent", "Read Current"))}</button>
              <button type="button" class="btn xs primary" id="v59-cf-write">${esc(t("remCfgApplySnapshot", "Apply + Save Snapshot"))}</button>
            </div>
            ${statusLine}
            <div class="hint" style="font-size:12px">${esc(t("dcCfgHint", "A sysctl value lasts until the endpoint restarts. A file is first copied next to itself as .lannoc.bak."))}</div>
          </div>
          <div class="settings-card" style="margin:0;gap:6px">
            <h4 style="margin:0">${esc(t("remCfgSnapshotsTitle", "Recent Before/After Snapshots & 1-Click Rollback"))}</h4>
            ${(snaps.snapshots || []).slice(0, 8).map((s) => `
              <div style="padding:6px 8px;border:1px solid var(--border);border-radius:8px;font-size:11.5px;display:flex;justify-content:space-between;align-items:center;gap:8px">
                <div style="min-width:0;overflow-wrap:anywhere"><b>${esc(agentOf(s.agent_id)?.hostname || s.agent_id)}</b> <code>${esc(s.key_or_path)}</code> ${s.value_name ? `[${esc(s.value_name)}]` : ""} · <span class="hint">${esc(window.Z9EpTools.when(s.created_at))}${snapState(s) ? ` · ${esc(snapState(s))}` : ""}</span></div>
                ${snapState(s) ? "" : `<button type="button" class="btn xs" data-v59-rb="${esc(s.id)}" data-aid="${esc(s.agent_id)}">${esc(t("remCfgRollback", "Rollback"))}</button>`}
              </div>
            `).join("") || `<div class="hint">${esc(t("remCfgNoSnapshots", "No config change snapshots yet."))}</div>`}${moreRows((snaps.snapshots || []).length, 8)}
          </div>
    `, fresh);
    const $ = (id) => box.querySelector(`#v59-cf-${id}`);
    const fitKind = () => {
      const kind = $("kind"), win = /^win/i.test(agentOf(chosen())?.os || "");
      [...kind.options].forEach((o) => { o.disabled = (o.value === "registry") !== win; });
      if (kind.selectedOptions[0]?.disabled) kind.value = win ? "registry" : "etc_file";
    };
    fitKind();
    box.agentChanged = fitKind;
    const what = () => ({ agent_id: chosen(), target_kind: $("kind").value, key_or_path: $("key").value, value_name: $("valname").value });
    const change = async (path, body, name) => {
      if (!(await runOnAgent(box, path, body, name))) return;
      toast(t("commonDone", "Done."), "ok");
      await again(path.endsWith("write"));
    };
    $("read").addEventListener("click", async () => {
      const r = await runOnAgent(box, "/api/v59/config/read", what(), label);
      if (r) $("old").value = r.output;
    });
    $("write").addEventListener("click", () => change("/api/v59/config/write", { ...what(), old_value: $("old").value, new_value: $("new").value }, label));
    box.querySelectorAll("[data-v59-rb]").forEach((b) => b.addEventListener("click", () => change("/api/v59/config/rollback", { snapshot_id: b.dataset.v59Rb, agent_id: b.dataset.aid }, t("remCfgRollback", "Rollback"))));
  }

  addTab("config", () => t("remCfgTabConfig", "Registry / Config"), render);
})();
