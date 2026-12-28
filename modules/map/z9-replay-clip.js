/* Z9 Control Center — Replay clip: a moving picture (SVG) of the outages of the last hours, to download or to add to the reports by e-mail. */
(() => {
  "use strict";

  const { t, esc, ico, trMsg, postJson, fetchJson, authHeaders, saveFile, newSettingsCard, drawCard, loadOrSay, keepCard } = window.Z9Core;

  async function mountCard(fresh) {
    const card = newSettingsCard("v55-replay-report-card", "backups");
    if (!card) return;
    const title = `${ico("camera", 16)}${esc(t("replayClipRepClipTitle", "Incident Replay Clip Attachments"))}`;
    const cfg = (await loadOrSay(card, title, "/api/v55/multi-wan", mountCard))?.config;  // saved together with the internet lines
    if (!cfg) return;
    drawCard(card, `
      <div class="settings-card-head">
        <h3 style="margin:0;display:inline-flex;align-items:center">${title}</h3>
        <label class="check-row"><input type="checkbox" id="v55-rep-clip-en" ${cfg.attachReplayClip ? "checked" : ""}/> ${esc(t("commonPlugEnable", "Enable"))}</label>
      </div>
      <p class="hint" style="margin-bottom:8px">${esc(t("repClipHint", "Adds a moving picture (SVG) of the outages and recoveries of the last hours to each network report that Automated Reports & Email sends. Open the file in a browser to play it."))}</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
        <select id="v55-rep-clip-hrs" style="width:110px">
          ${[1, 6, 12, 24].map((h) => `<option value="${h}" ${cfg.replayClipHours === h ? "selected" : ""}>${h}h</option>`).join("")}
        </select>
        <button type="button" class="btn xs primary" id="v55-rep-clip-save">${ico("save", 13)}${esc(t("commonSave", "Save"))}</button>
        <button type="button" class="btn xs" id="v55-rep-clip-dl">${ico("download", 13)}${esc(t("replayClipRepClipDl", "Download Animated Clip (.svg)"))}</button>
        <span id="v55-rep-clip-msg" class="hint" style="font-size:11.5px"></span>
      </div>
    `, fresh);
    const hours = () => Number(card.querySelector("#v55-rep-clip-hrs").value);
    const run = (sel, work) => card.querySelector(sel).addEventListener("click", async () => {
      let text;
      try { text = await work(); } catch (e) { text = `✕ ${trMsg(e.message)}`; }
      const msg = card.querySelector("#v55-rep-clip-msg");
      if (msg) msg.textContent = text;
    });
    run("#v55-rep-clip-save", async () => {
      await postJson("/api/v55/multi-wan/config", { attachReplayClip: card.querySelector("#v55-rep-clip-en").checked, replayClipHours: hours() }, authHeaders());
      await mountCard(true);
      return t("commonSavedTick", "✓ Saved.");
    });
    run("#v55-rep-clip-dl", async () => {
      const r = await fetchJson(`/api/v55/replay-clip?hours=${hours()}`, { headers: authHeaders() });
      saveFile(r.filename, new Blob([r.svg], { type: "image/svg+xml;charset=utf-8" }));
      return "";
    });
  }

  keepCard(mountCard);
})();
