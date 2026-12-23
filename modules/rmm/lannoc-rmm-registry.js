/* Z9 Control Center — endpoint page, Security tab: the registry of a Windows endpoint. Browse keys, and add, change or
 * delete values.
 */
(function () {
  "use strict";
  const { esc, t, tf, can, isWindows, api, run, statusLine } = window.LanNocEpTools;
  const TYPES = ["String", "ExpandString", "DWord", "QWord"];

  async function mount(box, agent) {
    if (!box || !agent || !isWindows(agent.os)) return;
    const exec = !!agent.capabilities?.remote_exec && can("rmm_scripting");
    const off = exec ? "" : "disabled";
    box.innerHTML = `
      <div class="ep-sec" style="margin-top:10px">
        <div class="ep-sec-h" style="display:flex;flex-wrap:wrap;gap:6px;align-items:center">
          <span>${esc(t("v274RegTitle", "Silent Background Tools: Live Windows Registry Editor"))}</span>
          <select id="v274-hive" style="font-size:11.5px">${["HKLM", "HKCU", "HKU", "HKCR", "HKCC"].map((h) => `<option>${h}</option>`).join("")}</select>
          <input id="v274-sub" type="text" value="SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion" style="flex:1;min-width:180px;font-family:monospace;font-size:11.5px" />
          <button type="button" class="btn xs primary" id="v274-browse" ${off}>${esc(t("v274BrowseBtn", "Browse Key"))}</button>
        </div>
        ${statusLine("v274-line")}
        <div id="v274-out" style="margin-top:6px;font-size:11.5px"></div>
      </div>`;
    const line = box.querySelector(".v274-line");
    const hiveEl = box.querySelector("#v274-hive");
    const subEl = box.querySelector("#v274-sub");
    const out = box.querySelector("#v274-out");
    const buttons = () => [...box.querySelectorAll("button")];

    const browse = async (hive, subkey) => {
      hiveEl.value = hive;
      subEl.value = subkey;
      if (await run(agent.agent_id, "ops/registry", { action: "list", hive, subkey }, { line, buttons: buttons(), done: " " })) await show();
    };
    const change = async (body, what) => {
      if (await run(agent.agent_id, "ops/registry", body, { line, buttons: buttons(), stepUp: what })) await show();
    };
    const more = (shown, total) => (total > shown ? ` <span class="hint">(${esc(tf("shownOf", "{n} of {total} shown", { n: shown, total }))})</span>` : "");

    async function show() {
      let s;
      try { s = (await api(`ops/registry?agent_id=${encodeURIComponent(agent.agent_id)}`)).snapshot || {}; } catch (e) { out.innerHTML = `<div class="hint">${esc(e.message)}</div>`; return; }
      if (!s.hive) { out.innerHTML = `<div class="hint">${esc(t("v274Empty", "Click Browse Key to inspect this registry path silently in the background."))}</div>`; return; }
      hiveEl.value = s.hive;
      subEl.value = s.subkey || "";
      const keys = s.subkeys || [];
      const vals = s.values || [];
      out.innerHTML = `
        <div style="margin-bottom:6px;display:flex;gap:6px;align-items:center;flex-wrap:wrap">
          ${s.subkey ? `<button type="button" class="btn xs" id="v274-up" ${off}>↑ ${esc(t("v69FmUp", "Up"))}</button>` : ""}
          <strong style="font-family:monospace;overflow-wrap:anywhere">${esc(s.hive)}${s.subkey ? `\\${esc(s.subkey)}` : ""}</strong></div>
        ${keys.length ? `<div style="margin-bottom:6px">${esc(t("v83Subkeys", "Subkeys"))}${more(keys.length, Number(s.subkeys_total || 0))}:
          <div style="max-height:150px;overflow:auto;display:flex;flex-wrap:wrap;gap:4px;margin-top:4px">${keys.map((k, i) => `<button type="button" class="btn xs" data-key="${i}" style="font-family:monospace" ${off}>${esc(k)}</button>`).join("")}</div></div>` : ""}
        ${vals.length ? `${more(vals.length, Number(s.values_total || 0))}<div style="max-height:320px;overflow:auto"><table class="v56-tbl" style="width:100%;font-size:11px">
          <thead><tr><th>${esc(t("v74AppsColName", "Name"))}</th><th>${esc(t("v74UpcColType", "Type"))}</th><th>${esc(t("v83ColValue", "Value"))}</th><th></th></tr></thead>
          <tbody>${vals.map((v, i) => `<tr><td><code>${esc(v.name || t("v83RegDefault", "(Default)"))}</code></td><td>${esc(v.kind)}</td>
            <td style="word-break:break-all;white-space:pre-wrap">${esc(v.value)}${v.cut ? ` … <span class="hint">(${esc(t("v90RegCut", "shortened"))})</span>` : ""}</td>
            <td style="white-space:nowrap">${exec && v.name ? `${TYPES.includes(v.kind) && !v.cut ? `<button type="button" class="btn xs" data-edit="${i}">${esc(t("v68MgChange", "Change"))}</button> ` : ""}<button type="button" class="btn xs" data-del="${i}" aria-label="${esc(t("deleteBtn", "Delete"))}" style="color:var(--danger,#ef4444)">✕</button>` : ""}</td></tr>`).join("")}</tbody></table></div>` : ""}
        ${keys.length || vals.length ? "" : `<div class="hint">${esc(t("v90RegEmptyKey", "This key has no subkeys or values."))}</div>`}
        ${exec && s.subkey ? `<form id="v274-form" style="display:flex;flex-wrap:wrap;gap:6px;align-items:flex-start;margin-top:8px">
          <input name="name" required maxlength="255" placeholder="${esc(t("v74AppsColName", "Name"))}" aria-label="${esc(t("v74AppsColName", "Name"))}" style="width:170px;font-family:monospace;font-size:11.5px" />
          <select name="type" aria-label="${esc(t("v74UpcColType", "Type"))}" style="font-size:11.5px">${TYPES.map((k) => `<option>${k}</option>`).join("")}</select>
          <textarea name="value" rows="1" maxlength="8000" placeholder="${esc(t("v83ColValue", "Value"))}" aria-label="${esc(t("v83ColValue", "Value"))}" style="flex:1;min-width:180px;font-family:monospace;font-size:11.5px"></textarea>
          <button type="submit" class="btn xs primary">${esc(t("v90RegSave", "Save value"))}</button></form>` : ""}`;
      const at = (name) => ({ hive: s.hive, subkey: s.subkey || "", ...(name ? { name } : {}) });
      const form = out.querySelector("#v274-form");
      out.querySelector("#v274-up")?.addEventListener("click", () => browse(s.hive, s.subkey.split("\\").slice(0, -1).join("\\")));
      out.querySelectorAll("[data-key]").forEach((b) => b.addEventListener("click", () => browse(s.hive, (s.subkey ? `${s.subkey}\\` : "") + keys[Number(b.dataset.key)])));
      out.querySelectorAll("[data-edit]").forEach((b) => b.addEventListener("click", () => {
        const v = vals[Number(b.dataset.edit)];
        form.elements.name.value = v.name;
        form.elements.type.value = v.kind;
        form.elements.value.value = v.value;
        form.elements.value.focus();
      }));
      out.querySelectorAll("[data-del]").forEach((b) => b.addEventListener("click", async () => {
        const v = vals[Number(b.dataset.del)];
        const key = `${s.hive}\\${s.subkey || ""}`;
        const q = tf("v90RegDelQ", "Delete the value {name} from {key} on {host}? It cannot be brought back.", { name: v.name, key, host: agent.hostname || agent.agent_id });
        if (await window.LanMapUI.confirm(q, { danger: true, confirmText: t("deleteBtn", "Delete") })) change({ action: "delete_value", ...at(v.name) }, `${t("deleteBtn", "Delete")}: ${v.name}`);
      }));
      form?.addEventListener("submit", (ev) => {
        ev.preventDefault();
        const name = form.elements.name.value.trim();
        change({ action: "set", ...at(name), reg_type: form.elements.type.value, value: form.elements.value.value }, `${t("v90RegSave", "Save value")}: ${name}`);
      });
    }

    box.querySelector("#v274-browse").addEventListener("click", () => browse(hiveEl.value, subEl.value.trim().replace(/^\\+|\\+$/g, "")));
    subEl.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && exec) browse(hiveEl.value, subEl.value.trim().replace(/^\\+|\\+$/g, "")); });
    show();
  }

  window.LanNocRegistry = { mount };
})();
