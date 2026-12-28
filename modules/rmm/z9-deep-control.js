/* Z9 Control Center — The window "Deep Control" for one endpoint or many: its tabs come from the files of their features (addTab).
 * Here are what they share (the lists of endpoints and groups, sending a command and waiting for it), the file browser and the
 * network scan of a server. */
(() => {
  "use strict";

  const { t, esc, ico, toast, authHeaders, rmmHeaders, fetchJson, postConfirmed, saveFile, tabWindow, escapeCloses, drawCard, trMsg } = window.Z9Core;
  const WINDOW = "v59-rmm-deep-modal";
  const ORDER = ["files", "config", "apps", "usb", "macos", "probe"];
  const tabs = {};

  let lists = null;            // the request for the endpoints and groups, while the window is open
  let agents = [], groups = [];
  let groupsFault = "";
  let chosen = "";             // the endpoint, the same on every tab
  let target = "__all__";      // of the app store: also a group or all endpoints
  let agentFilterQ = "";

  const idOf = (a) => a.agent_id || a.id;
  const agentOf = (id) => agents.find((a) => idOf(a) === id);

  async function load() {
    const [ar, gr] = await Promise.all([
      fetchJson("/api/v56/rmm-agent/list", { headers: rmmHeaders() }),
      fetchJson("/api/v56/rmm-agent/groups", { headers: rmmHeaders() }).catch((e) => ({ fault: e.message })),
    ]);
    agents = (ar.agents || []).filter((a) => !a.revoked);
    groups = gr.groups || [];
    groupsFault = gr.fault || "";
    if (!agentOf(chosen)) chosen = agents.length ? idOf(agents[0]) : "";
    if (target !== "__all__" && !agentOf(target)) target = "";
  }

  const addTab = (id, name, render) => {
    tabs[id] = {
      id, name,
      render: async (box, again, fresh) => {
        lists ||= load();
        try { await lists; } catch (e) { lists = null; throw e; }
        await render(box, again, fresh);
      },
    };
  };

  const filteredAgents = () => {
    const q = agentFilterQ.trim().toLowerCase();
    if (!q) return agents;
    return agents.filter((a) => `${a.hostname || ""} ${a.agent_id || ""} ${a.os || ""} ${a.device_role || ""} ${a.ip || ""}`.toLowerCase().includes(q));
  };
  const roleName = (r) => (r === "server" ? t("epPageRoleServer", "Server") : t("epPageRoleWorkstation", "Workstation"));
  const agentOpt = (a, sel) => { const id = a.agent_id || a.id; return `<option value="${esc(id)}" ${id === sel ? "selected" : ""}>${esc(a.hostname || id)} (${esc(a.os || "OS")} · ${esc(roleName(a.device_role))})</option>`; };
  // The search leaves the chosen endpoint in the list: a click must not go to another one.
  const withChosen = (sel) => { const rows = filteredAgents(); const own = agentOf(sel); return own && !rows.includes(own) ? [own, ...rows] : rows; };
  const buildAgentOpts = () => withChosen(chosen).map((a) => agentOpt(a, chosen)).join("") || `<option value="">${esc(t("deepCtlNoAgents", "No agents"))}</option>`;
  const buildGroupTargetOpts = () => {
    const q = agentFilterQ.trim().toLowerCase();
    const fa = withChosen(target);
    const builtinGrps = [
      ["os:windows", t("deepCtlGrpAllWindows", "Group: All Windows")],
      ["os:linux", t("deepCtlGrpAllLinux", "Group: All Linux")],
      ["os:macos", t("dcGrpAllMacs", "Group: All macOS")],
      ["role:server", t("deepCtlGrpAllServers", "Group: All Servers")],
      ["role:workstation", t("deepCtlGrpAllWorkstations", "Group: All Workstations")],
    ].filter(([v, lbl]) => !q || v === target || lbl.toLowerCase().includes(q));
    const customGrps = groups.filter((g) => !q || target === `grp:${g.group_id || g.id}` || String(g.name || g.group_id || "").toLowerCase().includes(q));
    return [
      (!q || target === "__all__" ? `<option value="__all__">${esc(t("deepCtlAllEnrolled", "All Enrolled Endpoints ({n})").replace("{n}", agents.length))}</option>` : ""),
      (builtinGrps.length || customGrps.length) ? `<optgroup label="${esc(t("deepCtlGroupsOsFilters", "Groups & OS Filters"))}">${
        builtinGrps.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("") +
        customGrps.map((g) => `<option value="grp:${esc(g.group_id || g.id)}">${esc(t("deepCtlGroupPrefix", "Group:"))} ${esc(g.name || g.group_id)}</option>`).join("")
      }</optgroup>` : "",
      fa.length ? `<optgroup label="${esc(t("deepCtlSpecificEndpoint", "Specific Endpoint ({n})").replace("{n}", fa.length))}">${fa.map((a) => agentOpt(a, target)).join("")}</optgroup>` : "",
      groupsFault ? `<option value="" disabled>⚠️ ${esc(trMsg(groupsFault))}</option>` : "",
    ].filter(Boolean).join("") || `<option value="">${esc(t("deepCtlNoMatchEndpoints", "No matching endpoints or groups"))}</option>`;
  };

  const agentSelect = (id) => `<select id="${id}" data-dc-agent aria-label="${esc(t("commonRmmColEndpoint", "Endpoint"))}" style="min-width:220px">${buildAgentOpts()}</select>`;
  const targetSelect = (id) => `<select id="${id}" data-dc-target aria-label="${esc(t("commonCfgTarget", "Target"))}" style="min-width:240px">${buildGroupTargetOpts()}</select>`;
  const statusLine = '<div class="hint" data-dc-status role="status" aria-live="polite" style="margin:0;font-size:12px;overflow-wrap:anywhere"></div>';

  // Only the lists follow the search and a changed role: what is typed in the tab stays.
  function refreshSelects() {
    const win = document.getElementById(WINDOW);
    win?.querySelectorAll("[data-dc-agent]").forEach((sel) => { sel.innerHTML = buildAgentOpts(); });
    win?.querySelectorAll("[data-dc-target]").forEach((sel) => { sel.innerHTML = buildGroupTargetOpts(); sel.value = target; });
  }

  // Sends a command to the chosen endpoint and waits until it has done it. Resolves to { output, sent }, else to null.
  const runOnAgent = async (box, url, body, label) => {
    const line = box.querySelector("[data-dc-status]");
    const say = (msg, bad) => {
      if (line) { line.textContent = msg; line.style.color = bad ? "var(--danger)" : ""; }
      if (bad && !line?.isConnected) toast(msg, "err"); // another tab is open by now
    };
    const EP = window.Z9EpTools;
    const busy = [...box.querySelectorAll("button")].filter((b) => !b.disabled);
    busy.forEach((b) => { b.disabled = true; });
    try {
      const sent = await postConfirmed(url, body, label);
      if (!sent) return null;
      say(EP.stageText("queued"));
      const res = await EP.follow(sent.command?.agent_id || body.agent_id, sent.command_id, (s) => say(EP.stageText(s)));
      if (!res || !res.ok) { say(EP.failText(res), true); return null; }
      say(t("commonDone", "Done."));
      return { output: res.output, sent };
    } catch (e) {
      say(trMsg(e.message), true);
      return null;
    } finally {
      busy.forEach((b) => { b.disabled = false; });
    }
  };

  function open(tab = "files", agentId = "") {
    lists = null;
    agentFilterQ = "";
    chosen = agentId;
    target = agentId || "__all__";
    const win = tabWindow(WINDOW, `${ico("shield", 16)} ${esc(t("deepCtlControlTitle", "RMM Deep Endpoint Control & Fleet App Store"))}`, ORDER.filter((id) => tabs[id]).map((id) => tabs[id]), tab, {
      width: 880,
      above: `<div style="padding:8px 14px 0"><input id="v59-dc-search" type="search" placeholder="${esc(t("deepCtlMgSearchAgents", "Search endpoints…"))}" aria-label="${esc(t("deepCtlMgSearchAgents", "Search endpoints…"))}" style="width:100%;max-width:300px;font-size:11.5px;padding:3px 8px" /></div>`,
    });
    win.querySelector("#v59-dc-search").addEventListener("input", (ev) => { agentFilterQ = ev.target.value; refreshSelects(); });
    win.addEventListener("change", (e) => {
      if (e.target.matches("[data-dc-target]")) target = e.target.value;
      if (!e.target.matches("[data-dc-agent]")) return;
      chosen = e.target.value;
      win.querySelector("[data-win-body]").firstElementChild.agentChanged?.();
    });
  }

  addTab("files", () => t("deepCtlTabFiles", "File Browser"), (box) => {
    const label = t("deepCtlFilesTitle", "Remote File Browser & Transfer");
    const startPath = () => (/^win/i.test(agentOf(chosen)?.os || "") ? "C:\\" : "/var/log");
    drawCard(box, `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("folder", 14)} ${esc(t("deepCtlFilesTitle", "Remote File Browser & Transfer"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              ${agentSelect("v59-fl-agent")}
              <input id="v59-fl-path" type="text" value="${esc(startPath())}" placeholder="${esc(t("deepCtlRemotePathPh", "Remote path (e.g. C:\\Logs or /var/log)"))}" style="flex:1;min-width:200px" />
              <button type="button" class="btn xs primary" id="v59-fl-ls">${esc(t("deepCtlListDir", "List Directory"))}</button>
              <button type="button" class="btn xs" id="v59-fl-dl">${esc(t("deepCtlDownloadFile", "Download File"))}</button>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input id="v59-fl-up-file" type="file" style="font-size:12px" />
              <button type="button" class="btn xs" id="v59-fl-up">${esc(t("deepCtlUploadRemote", "Upload to Remote Path"))}</button>
            </div>
            ${statusLine}
            <pre id="v59-fl-out" style="display:none;margin:0;max-height:300px;overflow:auto;font-size:11.5px;padding:8px;border:1px solid var(--border);border-radius:8px;background:var(--panel2)"></pre>
            <div class="hint" style="font-size:12px">${esc(t("dcFilesHint", "The list or the file appears here once the endpoint has answered. Every step is also in its command history."))}</div>
          </div>
    `);
    const $ = (id) => box.querySelector(`#v59-fl-${id}`);
    let typed = false;
    $("path").addEventListener("input", () => { typed = true; });
    box.agentChanged = () => { if (!typed) $("path").value = startPath(); };
    const fileOp = (op, body) => { $("out").style.display = "none"; return runOnAgent(box, `/api/v59/files/${op}`, { agent_id: chosen, ...body }, label); };
    $("ls").addEventListener("click", async () => {
      const r = await fileOp("list", { path: $("path").value });
      if (!r) return;
      $("out").textContent = r.output || t("dcFolderEmpty", "The folder is empty.");
      $("out").style.display = "";
    });
    $("dl").addEventListener("click", async () => {
      const path = $("path").value;
      const r = await fileOp("download", { path });
      if (r) saveFile(path.split(/[\\/]/).pop() || "file", new Blob([Uint8Array.from(atob(r.output.replace(/\s+/g, "")), (c) => c.charCodeAt(0))]));
    });
    $("up").addEventListener("click", () => {
      const file = $("up-file").files[0];
      if (!file) { toast(t("deepCtlToastSelectFile", "Select a file first"), "warn"); return; }
      const reader = new FileReader();
      reader.onerror = () => toast(reader.error.message, "err");
      reader.onload = () => fileOp("upload", { dest_path: $("path").value, file_name: file.name, content_b64: reader.result.split(",")[1] || "" });
      reader.readAsDataURL(file);
    });
  });

  // A server that scans the networks it is on (modules/rmm/z9_rmm_probe_mode.py). Its finds are those of a network probe.
  let scanServer = "";
  addTab("probe", () => t("nscTitle", "Network scan by a server"), async (box, again) => {
    const servers = (await fetchJson("/api/v59/probe-discoveries", { headers: rmmHeaders() })).servers;
    const own = servers.find((s) => s.agent_id === scanServer) || servers.find((s) => s.agent_id === chosen) || servers[0];
    scanServer = own?.agent_id || "";
    const state = () => {
      if (!own.can) return t("updCacheErrOld", "The agent of this endpoint is too old for this. Update it first.");
      if (!own.enabled) return "";
      if (own.fault === "no-network") return t("nscNoNet", "The server is on no private network that it can scan.");
      if (own.fault === "not-on-network") return t("nscNotOn", "The server is not on the network entered here.");
      if (!own.last_scan) return t("nscWait", "The first scan starts at the next check-in and takes a minute or more.");
      return t("nscState", "Last scan: {when}. {a} devices on {nets}, {b} of them on the map.", { when: window.Z9I18n.formatTs(own.last_scan), a: own.found, nets: own.networks, b: own.matched });
    };
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px;font-size:12.5px">
            <h4 style="margin:0">${ico("radio", 14)} ${esc(t("nscTitle", "Network scan by a server"))}</h4>
            <p class="hint" style="margin:0">${esc(t("nscHint", "A server looks for the devices of the networks it is on and reports them under its site, like a network probe. One server or probe per network is enough."))}</p>
            ${own ? `
            <select id="v59-ns-server" aria-label="${esc(t("epPageRoleServer", "Server"))}" style="align-self:flex-start;min-width:220px">${servers.map((s) => `<option value="${esc(s.agent_id)}" ${s === own ? "selected" : ""}>${esc(s.hostname || s.agent_id)}</option>`).join("")}</select>
            <div style="display:flex;gap:12px;align-items:end;flex-wrap:wrap">
              <label class="check-row"><input type="checkbox" id="v59-ns-on" ${own.enabled ? "checked" : ""} ${own.can ? "" : "disabled"} /> ${esc(t("nscOn", "Scan the networks of this server"))}</label>
              <label style="display:flex;flex-direction:column;gap:4px">${esc(t("nscEvery", "Every (minutes)"))}<input type="number" id="v59-ns-min" min="5" max="1440" step="1" value="${Number(own.every_min)}" style="width:110px" /></label>
              <label style="display:flex;flex-direction:column;gap:4px">${esc(t("nscOnly", "Only this network (optional)"))}<input type="text" id="v59-ns-net" maxlength="18" placeholder="192.168.10.0/24" value="${esc(own.subnet)}" style="width:180px" /></label>
              <button type="button" class="btn xs primary" id="v59-ns-save" ${own.can ? "" : "disabled"}>${ico("save", 12)} ${esc(t("save", "Save"))}</button>
            </div>
            <div class="hint" role="status" style="margin:0">${esc(state())}</div>
            ${own.enabled && own.new ? `<div><button type="button" class="btn xs primary" id="v59-ns-add">${ico("plus", 12)} ${esc(t("nebulaImportBtn", "Import {n} device(s)", { n: own.new }))}</button></div>` : ""}` : `<p style="margin:0">${esc(t("nscNone", "No endpoint has the role Server yet."))}</p>`}
            <div><button type="button" class="btn xs" id="v59-pr-open">${esc(t("rmmDeployOpenProbes", "Standalone Remote Probes ↗"))}</button></div>
          </div>
    `;
    const post = (url, headers, body) => fetchJson(url, { method: "POST", headers, body: JSON.stringify(body) });
    box.querySelector("#v59-ns-server")?.addEventListener("change", (e) => { scanServer = e.target.value; again(); });
    box.querySelector("#v59-ns-save")?.addEventListener("click", async () => {
      try {
        await post("/api/v59/agent-probe/toggle", rmmHeaders(), {
          agent_id: own.agent_id, enabled: box.querySelector("#v59-ns-on").checked,
          every_min: box.querySelector("#v59-ns-min").value, subnet_cidr: box.querySelector("#v59-ns-net").value,
        });
        again();
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelector("#v59-ns-add")?.addEventListener("click", async () => {
      try {
        const res = await post("/api/v52/probe/import", authHeaders(), { probeId: own.probe_id });
        window.Z9App?.applyLiveTopology?.(res.topology);
        toast(t("probeHubImportedOk", "Imported {n} remote device(s) onto the map.", { n: res.imported }), "ok");
        again();
      } catch (e) { toast(e.message, "err"); }
    });
    box.querySelector("#v59-pr-open").addEventListener("click", () => {
      document.getElementById(WINDOW).remove();
      window.Z9SettingsCards.open("v54-remote-probes-card");
    });
  });

  // The two buttons in the bar of the RMM page (modules/rmm/z9-rmm-page.js), which is drawn again all the time.
  document.addEventListener("click", (ev) => {
    const btn = ev.target.closest?.("#v59-rmm-apps-btn, #v59-rmm-deep-btn");
    if (btn) open(btn.id === "v59-rmm-apps-btn" ? "apps" : "files");
  });

  escapeCloses(WINDOW, () => document.getElementById(WINDOW).remove());
  window.Z9DeepControl = { open, addTab, agentOf, chosen: () => chosen, target: () => target, agentSelect, targetSelect, statusLine, refreshSelects, runOnAgent, roleName };
})();
