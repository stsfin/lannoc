/* Z9 Control Center — The window "Enterprise Ops": its tabs come from the files of their features (addTab), and two are here: the
 * questions to Ask Z9, and time travel with the QR labels. Opened from Audit (z9-ops-button.js) and from Search All. */
(() => {
  "use strict";

  const { t, esc, ico, press, tabWindow, escapeCloses } = window.LanMapCore;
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
            <div style="display:flex;gap:8px">
              <input id="v60-ask-q" type="text" placeholder="${esc(t("v60AskPh", "e.g. {example}", { example: "windows server bitlocker off" }))}" style="flex:1" />
              <button type="button" class="btn primary xs" id="v60-ask-go">${esc(t("v60AskBtn", "Ask"))}</button>
            </div>
            <div id="v60-ask-out" style="font-size:12px"><span class="hint">${esc(t("askExamples", "Try: Windows servers under 15 % disk or waiting for a restart · endpoints without BitLocker · what is wrong with SRV-01 · restart the service Spooler on SRV-01"))}</span></div>
          </div>
        `;
    const input = box.querySelector("#v60-ask-q"), go = box.querySelector("#v60-ask-go");
    press(go, () => window.LanMapAsk.answer(box.querySelector("#v60-ask-out"), input.value.trim(), () => document.getElementById(WINDOW)?.remove()));
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") go.click(); });
    input.focus();
  });

  // The same view as Tools → Topology Time-Travel (modules/map/z9-time-travel.js).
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

  escapeCloses(WINDOW, () => document.getElementById(WINDOW).remove());
  window.LanMapOpsWindow = { open, addTab, showWanted };
})();
