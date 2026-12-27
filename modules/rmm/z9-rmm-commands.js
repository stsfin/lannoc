/* Z9 Control Center — Follows a command that the RMM page sent to an endpoint until it has ended, and says how it went. */
(() => {
  "use strict";

  const { t, toast } = window.LanMapCore;
  const { opStageText } = window.LanMapRmmWords;
  const { S, reloadRmmPage, renderRmmTabView } = window.LanMapRmmStore;

  // Draws the page again after a command, when the endpoint it was for is still shown. What is typed stays.
  const redrawAgent = (agentId) => { if (S.sub === "endpoints" && S.selId === agentId) renderRmmTabView(false, true); };

  async function trackRmmOp(agentId, cmdId, kind) {
    S.opTrack = { agentId, cmdId, kind, stage: "queued" };
    redrawAgent(agentId);
    const { follow, failText } = window.LanNocEpTools;
    const res = await follow(agentId, cmdId, (stage) => {
      if (S.opTrack?.cmdId !== cmdId) return;
      S.opTrack.stage = stage;
      const el = document.getElementById("v68-op-stage");
      if (el) el.textContent = opStageText(stage);
    });
    if (S.opTrack?.cmdId !== cmdId) return;
    S.opTrack = null;
    if (res?.ok) toast(t("v68OpDone", "Scan finished: the results are shown below."));
    else toast(failText(res), "err");
    redrawAgent(agentId);
  }

  // The same for a search for updates and for installing them.
  async function trackRmmUpdates(agentId, cmdId, label) {
    if (!cmdId) return;
    S.updTrack = { agentId, cmdId, label, stage: "queued" };
    redrawAgent(agentId);
    const { follow, failText } = window.LanNocEpTools;
    const res = await follow(agentId, cmdId, (stage) => {
      if (S.updTrack?.cmdId !== cmdId) return;
      S.updTrack.stage = stage;
      const el = document.getElementById("v56-rmm-upd-prog-stage");
      if (el) el.textContent = opStageText(stage);
    }, 60);
    if (S.updTrack?.cmdId !== cmdId) return;
    S.updTrack = null;
    if (res?.ok) toast(t("v87Done", "Done."));
    else toast(failText(res), "err");
    redrawAgent(agentId);
  }

  // Follows a command by toast: true when the endpoint did it. The page then shows the new data, unless refresh is false.
  async function followRmmToast(agentId, cmdId, done = "", refresh = true) {
    const { follow, failText } = window.LanNocEpTools;
    const res = await follow(agentId, cmdId);
    if (!res?.ok) { toast(failText(res), "err"); return false; }
    toast(done || t("v87Done", "Done."));
    if (refresh && S.selId === agentId) await reloadRmmPage(true);
    return true;
  }

  window.LanMapRmmCommands = { followRmmToast, redrawAgent, trackRmmOp, trackRmmUpdates };
})();
