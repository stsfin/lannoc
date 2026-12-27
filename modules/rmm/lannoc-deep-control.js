/* Z9 Control Center — The window "Deep Control" for one endpoint or many: its tabs come from the files of their features (addTab).
 * Here are what they share (the lists of endpoints and groups, sending a command and waiting for it), the file browser and the
 * guide to probes. */
(() => {
  "use strict";

  const { t, esc, ico, toast, rmmHeaders, fetchJson, postConfirmed, saveFile, tabWindow, escapeCloses, drawCard, trMsg } = window.LanMapCore;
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
  const roleName = (r) => (r === "server" ? t("v75RoleServer", "Server") : t("v75RoleWorkstation", "Workstation"));
  const agentOpt = (a, sel) => { const id = a.agent_id || a.id; return `<option value="${esc(id)}" ${id === sel ? "selected" : ""}>${esc(a.hostname || id)} (${esc(a.os || "OS")} · ${esc(roleName(a.device_role))})</option>`; };
  // The search leaves the chosen endpoint in the list: a click must not go to another one.
  const withChosen = (sel) => { const rows = filteredAgents(); const own = agentOf(sel); return own && !rows.includes(own) ? [own, ...rows] : rows; };
  const buildAgentOpts = () => withChosen(chosen).map((a) => agentOpt(a, chosen)).join("") || `<option value="">${esc(t("v74DcNoAgents", "No agents"))}</option>`;
  const buildGroupTargetOpts = () => {
    const q = agentFilterQ.trim().toLowerCase();
    const fa = withChosen(target);
    const builtinGrps = [
      ["os:windows", t("v74DcGrpAllWindows", "Group: All Windows")],
      ["os:linux", t("v74DcGrpAllLinux", "Group: All Linux")],
      ["os:macos", t("dcGrpAllMacs", "Group: All macOS")],
      ["role:server", t("v74DcGrpAllServers", "Group: All Servers")],
      ["role:workstation", t("v74DcGrpAllWorkstations", "Group: All Workstations")],
    ].filter(([v, lbl]) => !q || v === target || lbl.toLowerCase().includes(q));
    const customGrps = groups.filter((g) => !q || target === `grp:${g.group_id || g.id}` || String(g.name || g.group_id || "").toLowerCase().includes(q));
    return [
      (!q || target === "__all__" ? `<option value="__all__">${esc(t("v74DcAllEnrolled", "All Enrolled Endpoints ({n})").replace("{n}", agents.length))}</option>` : ""),
      (builtinGrps.length || customGrps.length) ? `<optgroup label="${esc(t("v74DcGroupsOsFilters", "Groups & OS Filters"))}">${
        builtinGrps.map(([v, l]) => `<option value="${v}">${esc(l)}</option>`).join("") +
        customGrps.map((g) => `<option value="grp:${esc(g.group_id || g.id)}">${esc(t("v74DcGroupPrefix", "Group:"))} ${esc(g.name || g.group_id)}</option>`).join("")
      }</optgroup>` : "",
      fa.length ? `<optgroup label="${esc(t("v74DcSpecificEndpoint", "Specific Endpoint ({n})").replace("{n}", fa.length))}">${fa.map((a) => agentOpt(a, target)).join("")}</optgroup>` : "",
      groupsFault ? `<option value="" disabled>⚠️ ${esc(trMsg(groupsFault))}</option>` : "",
    ].filter(Boolean).join("") || `<option value="">${esc(t("v74DcNoMatchEndpoints", "No matching endpoints or groups"))}</option>`;
  };

  const agentSelect = (id) => `<select id="${id}" data-dc-agent aria-label="${esc(t("v74RmmColEndpoint", "Endpoint"))}" style="min-width:220px">${buildAgentOpts()}</select>`;
  const targetSelect = (id) => `<select id="${id}" data-dc-target aria-label="${esc(t("v41CfgTarget", "Target"))}" style="min-width:240px">${buildGroupTargetOpts()}</select>`;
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
      if (line) { line.textContent = msg; line.style.color = bad ? "var(--danger,#ef4444)" : ""; }
      if (bad && !line?.isConnected) toast(msg, "err"); // another tab is open by now
    };
    const EP = window.LanNocEpTools;
    const busy = [...box.querySelectorAll("button")].filter((b) => !b.disabled);
    busy.forEach((b) => { b.disabled = true; });
    try {
      const sent = await postConfirmed(url, body, label);
      if (!sent) return null;
      say(EP.stageText("queued"));
      const res = await EP.follow(sent.command?.agent_id || body.agent_id, sent.command_id, (s) => say(EP.stageText(s)));
      if (!res || !res.ok) { say(EP.failText(res), true); return null; }
      say(t("v87Done", "Done."));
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
    const win = tabWindow(WINDOW, `${ico("shield", 16)} ${esc(t("v59DeepControlTitle", "RMM Deep Endpoint Control & Fleet App Store"))}`, ORDER.filter((id) => tabs[id]).map((id) => tabs[id]), tab, {
      width: 880,
      above: `<div style="padding:8px 14px 0"><input id="v59-dc-search" type="search" placeholder="${esc(t("v68MgSearchAgents", "Search endpoints…"))}" aria-label="${esc(t("v68MgSearchAgents", "Search endpoints…"))}" style="width:100%;max-width:300px;font-size:11.5px;padding:3px 8px" /></div>`,
    });
    win.querySelector("#v59-dc-search").addEventListener("input", (ev) => { agentFilterQ = ev.target.value; refreshSelects(); });
    win.addEventListener("change", (e) => {
      if (e.target.matches("[data-dc-target]")) target = e.target.value;
      if (!e.target.matches("[data-dc-agent]")) return;
      chosen = e.target.value;
      win.querySelector("[data-win-body]").firstElementChild.agentChanged?.();
    });
  }

  addTab("files", () => t("v74DcTabFiles", "File Browser"), (box) => {
    const label = t("v59FilesTitle", "Remote File Browser & Transfer");
    const startPath = () => (/^win/i.test(agentOf(chosen)?.os || "") ? "C:\\" : "/var/log");
    drawCard(box, `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("folder", 14)} ${esc(t("v59FilesTitle", "Remote File Browser & Transfer"))}</h4>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              ${agentSelect("v59-fl-agent")}
              <input id="v59-fl-path" type="text" value="${esc(startPath())}" placeholder="${esc(t("v74DcRemotePathPh", "Remote path (e.g. C:\\Logs or /var/log)"))}" style="flex:1;min-width:200px" />
              <button type="button" class="btn xs primary" id="v59-fl-ls">${esc(t("v74DcListDir", "List Directory"))}</button>
              <button type="button" class="btn xs" id="v59-fl-dl">${esc(t("v74DcDownloadFile", "Download File"))}</button>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
              <input id="v59-fl-up-file" type="file" style="font-size:12px" />
              <button type="button" class="btn xs" id="v59-fl-up">${esc(t("v74DcUploadRemote", "Upload to Remote Path"))}</button>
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
      if (!file) { toast(t("v74DcToastSelectFile", "Select a file first"), "warn"); return; }
      const reader = new FileReader();
      reader.onerror = () => toast(reader.error.message, "err");
      reader.onload = () => fileOp("upload", { dest_path: $("path").value, file_name: file.name, content_b64: reader.result.split(",")[1] || "" });
      reader.readAsDataURL(file);
    });
  });

  addTab("probe", () => t("v74DcProbeGuideTitle", "Probe vs. Server Agent Guide"), (box) => {
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px;font-size:12.5px">
            <h4 style="margin:0">${ico("radio", 14)} ${esc(t("v74DcProbeGuideTitle", "Probe vs. Server Agent Guide"))}</h4>
            <p style="margin:0">${esc(t("dcProbeNote", "The agent does not scan the network around it yet. To see the devices of another network, install a network probe there. One per network is enough."))}</p>
            <div><button type="button" class="btn xs primary" id="v59-pr-open">${esc(t("v58RmmOpenProbes", "Standalone Remote Probes ↗"))}</button></div>
          </div>
    `;
    box.querySelector("#v59-pr-open").addEventListener("click", () => {
      document.getElementById(WINDOW).remove();
      document.getElementById("tab-settings")?.click();
      setTimeout(() => {
        window._openSettingsCategory?.("discovery");
        setTimeout(() => document.getElementById("v54-remote-probes-card")?.scrollIntoView({ behavior: "smooth", block: "center" }), 120);
      }, 80);
    });
  });

  // The two buttons in the bar of the RMM page (modules/rmm/lannoc-rmm-console.js), which is drawn again all the time.
  document.addEventListener("click", (ev) => {
    const btn = ev.target.closest?.("#v59-rmm-apps-btn, #v59-rmm-deep-btn");
    if (btn) open(btn.id === "v59-rmm-apps-btn" ? "apps" : "files");
  });

  escapeCloses(WINDOW, () => document.getElementById(WINDOW).remove());
  window.LanMapDeepControl = { open, addTab, agentOf, chosen: () => chosen, target: () => target, agentSelect, targetSelect, statusLine, refreshSelects, runOnAgent, roleName };
})();
