/* Z9 Control Center — The window "Enterprise Ops": its tabs come from the files of their features (addTab), and two are here: the
 * keyword search over devices and endpoints, and time travel with the QR labels. Opened from Audit and from Search All. */
(() => {
  "use strict";

  const { t, esc, ico, fetchJson, press, tabWindow, escapeCloses } = window.LanMapCore;
  const WINDOW = "v60-ent-modal";
  const ORDER = ["ask", "wiki", "tickets", "compliance", "status_psa", "timemachine", "storm"];
  const tabs = {};
  let wanted = "";  // the entry that Search All opened the window for

  const addTab = (id, name, render) => { tabs[id] = { id, name, render }; };

  function open(tab = "ask", itemId = "") {
    wanted = itemId;
    tabWindow(WINDOW, `${ico("shield", 16)} ${esc(t("v60EntSuiteTitle", "Enterprise Ops, Ask My Network & Security Tools"))}`, ORDER.filter((id) => tabs[id]).map((id) => tabs[id]), tab);
  }

  // Marks the wanted entry (data-ops-item) in a tab that has just been drawn.
  function showWanted(box) {
    const row = wanted && [...box.querySelectorAll("[data-ops-item]")].find((x) => x.dataset.opsItem === wanted);
    wanted = "";
    if (row) { row.style.outline = "2px solid var(--accent, #0ea5e9)"; row.scrollIntoView({ block: "center" }); }
  }

  addTab("ask", () => t("v60TabAsk", "Ask My Network"), (box) => {
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("search", 14)} ${esc(t("v60AskTitle", "Natural-Language Search — \"Ask My Network\""))}</h4>
            <div style="padding:7px 10px;border:1px solid rgba(56,189,248,.4);border-radius:8px;background:rgba(56,189,248,.08);font-size:11.5px">
              ℹ ${esc(t("v60AskLangNotice", "This search understands English keywords only, and does not use Local AI: offline, switch, router, windows, linux, macos, server, agent, bitlocker off, antivirus off, >N patches, or part of a device name."))}
            </div>
            <div style="display:flex;gap:8px">
              <input id="v60-ask-q" type="text" placeholder="${esc(t("v60AskPh", "e.g. {example}", { example: "windows server bitlocker off" }))}" style="flex:1" />
              <button type="button" class="btn primary xs" id="v60-ask-go">${esc(t("v60AskBtn", "Ask"))}</button>
            </div>
            <div id="v60-ask-out" class="hint" style="font-size:12px">${esc(t("v60AskTry", "Try: {examples}", { examples: '"offline", "switch", "windows server", "bitlocker off", "linux agent", ">5 patches"' }))}</div>
          </div>
        `;
    const input = box.querySelector("#v60-ask-q"), go = box.querySelector("#v60-ask-go");
    const kind = (cat) => window.LanMapApp?.categoryLabel?.(cat) || cat;
    press(go, async () => {
      const out = box.querySelector("#v60-ask-out");
      out.textContent = t("v24Loading", "Loading…");
      let r;
      try { r = await fetchJson(`/api/v60/ask?q=${encodeURIComponent(input.value)}`); } catch (e) {
        out.textContent = "❌ " + window.LanMapCore.trMsg(e.message);
        return;
      }
      const rows = [
            ...(r.matched_agents || []).map((a) => `<div><b>[${esc(t("v60AskAgent", "Agent"))}] ${esc(a.hostname)}</b> (${esc(a.os)}) · ${esc(t("v60AskUpdates", "Updates: {n}", { n: a.pending_updates }))} · BitLocker: ${esc(a.bitlocker_active === true ? t("v60AskOn", "On") : (a.bitlocker_active === false ? t("v60AskOff", "Off") : "—"))}</div>`),
            ...(r.matched_nodes || []).map((n) => `<div><b>[${esc(t("v60AskDevice", "Device"))}] ${esc(n.label)}</b> (${esc(kind(n.category))}) · ${esc(n.online === true ? t("v60AskOnline", "Online") : (n.online === false ? t("v60AskOffline", "Offline") : t("unknown", "Unknown")))}</div>`),
      ];
      out.innerHTML = rows.join("") || esc(t("v60AskNone", "No matching devices or agents found."));
    });
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") go.click(); });
    input.focus();
  });

  // The same view as Tools → Topology Time-Travel (modules/map/lannoc-time-travel.js).
  addTab("timemachine", () => t("timeTravelTabBtn", "Time travel & QR labels"), async (box) => {
    box.innerHTML = `
          <div class="settings-card" style="margin:0;gap:10px">
            <h4 style="margin:0">${ico("clock", 14)} ${esc(t("timeTravelTitle", "Topology time travel"))}</h4>
            <div id="v60-tm-view"></div>
            <div><a class="btn xs" href="/api/v60/cable-qr-labels?title=${encodeURIComponent(t("timeTravelQrLabels", "Print cable & rack QR labels"))}" target="_blank" rel="noopener">${esc(t("timeTravelQrLabels", "Print cable & rack QR labels"))} ↗</a></div>
            ${/^(localhost|127\.|\[::1\])/.test(location.hostname) ? `<div class="hint" style="color:var(--warn,#f59e0b);font-size:11.5px">${esc(t("timeTravelQrLocal", "The codes open the address you are using now, {host}, which no phone can reach. Open Z9 Control Center at its network address before you print.", { host: location.host }))}</div>` : ""}
          </div>
        `;
        await window.LanMapTimeTravel.render(box.querySelector("#v60-tm-view"));
  });

  // The button in the header of the Audit page, which modules/core/lannoc-card-visibility.js draws.
  window.addEventListener("lanmap:audit-header", (ev) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "v60-ent-open-btn";
    btn.className = "btn xs primary";
    btn.innerHTML = `${ico("search", 12)} ${esc(t("v60AuditBtn", "Ask / Wiki / Storm"))}`;
    btn.addEventListener("click", () => open());
    ev.detail.prepend(btn);
  });

  escapeCloses(WINDOW, () => document.getElementById(WINDOW).remove());
  window.LanMapOpsWindow = { open, addTab, showWanted };
  window.LanMapHelp.registerTopic("msp", "v90HelpTMsp", "MSP dashboard", [["v61HelpMsp1", "This is your morning health check: see at a glance what % of endpoints need OS patches, how many are offline/stale (>7 days), and whether Antivirus & BitLocker/FileVault are turned on."], ["v61HelpMsp2", "Click any Customer Health Card to jump straight into that customer's endpoints in RMM, or scroll down to export monthly billable seat counts as CSV."], ["v61HelpMsp3", "Want this as your first page on login? Go to Settings → Appearance & Map → Default Home View and pick MSP Command Dashboard."]]);
})();
