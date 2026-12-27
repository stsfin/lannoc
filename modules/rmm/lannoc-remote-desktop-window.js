/* Z9 Control Center — Remote Desktop, the window: its buttons, fullscreen with the bar at the top, and the size of the picture.
 *
 * The files lannoc-remote-desktop-*.js each add one part: a function(rd) that wires its own elements and may return
 * { apply(answer, ms), connected(), reset(), close() }. rd is made in lannoc-remote-desktop.js.
 */
(() => {
  "use strict";

  const { t, esc, ico } = window.LanMapCore;

  const QUALITIES = [["low", () => t("v65RdQLow", "Low · fastest")], ["balanced", () => t("v65RdQBalanced", "Balanced")], ["high", () => t("v65RdQHigh", "High")], ["full", () => t("v65RdQFull", "Full resolution · slowest")]];
  const pick = (cls, label, options = "", hint = "") => `<label class="v69-rd-qlbl" style="font-size:11.5px" title="${esc(hint)}"><span>${esc(label)}</span><select class="${cls}">${options}</select></label>`;
  const monitorPick = () => pick("v56-rd-mon", t("v78RdMonitor", "Monitor")).replace("<label", "<label hidden").replace('class="v69-rd-qlbl"', 'class="v69-rd-qlbl v78-rd-mon-wrap"');
  const qualityPick = () => pick("v56-rd-q", t("v65RdQuality", "Quality"), QUALITIES.map(([v, text]) => `<option value="${v}">${esc(text())}</option>`).join(""),
    t("v65RdQualityTip", "Higher quality sends a sharper, larger picture: smoother on a fast network, slower on a weak one."));
  const chatButton = (id) => `<button type="button" class="btn xs" id="${id}" title="${esc(t("v2516ChatBtnTip", "Open live support chat with the end user on this endpoint"))}">${ico("messageSquare", 12)} ${esc(t("v2516ChatBtn", "Chat"))} <span class="v24-pill ok v2516-rd-chat-badge" style="display:none;font-size:9.5px;padding:0 5px;margin-left:3px">0</span></button>`;

  function markup({ ag, isMac, sess }) {
    const files = (ag.features || []).includes("fs-helper");
    const noMac = isMac ? 'style="display:none"' : "";
    return `
      <style>.v69-rd-qlbl{display:inline-flex!important;flex-direction:row!important;align-items:center;gap:5px;margin:0!important;padding:0;line-height:1;white-space:nowrap}.v69-rd-qlbl[hidden]{display:none!important}.v69-rd-qlbl span{margin:0}.v69-rd-qlbl select,#v56-rd-ovl .btn{margin:0!important;height:26px;box-sizing:border-box;font-size:12px;vertical-align:middle}.v69-rd-qlbl select{padding:0 6px;width:auto}</style>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
        <div style="display:flex;align-items:center;gap:8px">
          <strong>${esc(ag.hostname)}</strong>
          <span class="v24-pill warn" id="v56-rd-status">${esc(sess.require_consent ? t("v56RdWaiting", "Waiting for user consent on endpoint…") : t("v56RdConnecting", "Connecting (Unattended Server)…"))}</span>
          <span class="v24-pill" id="v78-rd-codec-pill" style="display:none;font-size:10.5px"></span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
          <button type="button" class="btn xs primary" id="v56-rd-clip" style="display:none">${esc(t("v56RdClipBtn", "Copy remote clipboard"))}</button>
          <label class="v69-rd-qlbl v258-rd-wts-wrap" hidden style="font-size:11.5px"><span>${esc(t("v258RdSession", "Session"))}</span><select class="v258-rd-wts"></select></label>
          ${monitorPick()}
          <button type="button" class="btn xs" id="v258-rd-privacy" ${noMac} title="${esc(t("v258RdPrivacyTip", "Blank remote screen and lock user keyboard & mouse during sensitive admin work"))}">${ico("lock", 12)} ${esc(t("v258RdPrivacyOff", "Privacy: OFF"))}</button>
          ${qualityPick()}
          ${pick("v88-rd-fps", t("v88RdFpsLbl", "FPS"), `<option value="10">${esc(t("v88RdFps10", "10 FPS · Low-BW"))}</option><option value="30">${esc(t("v88RdFps30", "30 FPS · Default"))}</option><option value="60">${esc(t("v88RdFps60", "60 FPS · Smooth"))}</option>`,
    t("v88RdFpsTip", "Target frame rate for hardware-accelerated H.264/VP8 Remote Desktop streaming (30 FPS default)"))}
          <button type="button" class="btn xs" id="v78-rd-zoom" title="${esc(t("v78RdZoomTip", "Toggle Fit to Window vs 1:1 native pixel zoom"))}">${esc(t("v78RdZoomFit", "Fit"))}</button>
          <button type="button" class="btn xs primary" id="v78-rd-clipsync" title="${esc(t("v78RdClipSyncTip", "Toggle automatic bidirectional clipboard sync"))}">${esc(t("v78RdClipSyncOn", "Clipboard: ON"))}</button>
          <button type="button" class="btn xs" id="v56-rd-fs">${ico("monitor", 12)} ${esc(t("v56RdFullscreen", "Fullscreen"))}</button>
          <button type="button" class="btn xs" id="v69-rd-files" ${files ? "" : "disabled"} title="${esc(files ? t("v69FmBtnTip", "Browse this endpoint's files and copy files to and from it (requires Step-Up Admin PIN verification).") : t("v69FmNeedsUpdate", "This agent has no file manager yet. Update the agent first."))}">${ico("folder", 12)} ${esc(t("v69FmTitle", "Files"))}</button>
          ${chatButton("v2516-rd-chat-btn")}
          <button type="button" class="btn xs v56-rd-cad" ${noMac}>${esc(t("v56RdCad", "Send Ctrl+Alt+Del"))}</button>
          <button type="button" class="btn xs" id="v56-rd-fix-headless" style="display:none" title="${esc(t("v56RdFixHeadlessTip", "Attach disconnected RDP session to Console (tscon) and install Virtual Display Driver if no monitor is detected"))}">${ico("monitor", 12)} ${esc(t("v56RdFixHeadless", "Fix Headless Display"))}</button>
          <button type="button" class="btn xs" id="v56-rd-stop" style="color:var(--danger,#ef4444);border-color:var(--danger,#ef4444)">${esc(t("v56RdDisconnect", "Disconnect"))}</button>
        </div>
      </div>
      <div style="display:flex;gap:8px;align-items:stretch;min-height:360px">
      <div id="v56-rd-stage" tabindex="0" style="flex:1;min-width:0;position:relative;background:#090d16;border:1px solid var(--border);border-radius:8px;min-height:360px;display:flex;align-items:center;justify-content:center;overflow:hidden;outline:none">
        <div id="v56-rd-ovl" style="display:none;position:absolute;top:0;left:50%;transform:translateX(-50%);z-index:3;padding:6px 10px 8px;border-radius:0 0 10px 10px;background:rgba(15,23,42,.88);color:#e2e8f0;font-size:12px;gap:8px;align-items:center;flex-wrap:nowrap;white-space:nowrap;opacity:0;transition:opacity .2s">
          ${monitorPick()}
          ${qualityPick()}
          <button type="button" class="btn xs v56-rd-cad" ${noMac}>${esc(t("v56RdCad", "Send Ctrl+Alt+Del"))}</button>
          ${chatButton("v2516-rd-ovl-chat")}
          <button type="button" class="btn xs" id="v56-rd-ovl-exit">${esc(t("v65RdExitFs", "Exit fullscreen"))}</button>
        </div>
        <img id="v56-rd-img" alt="" draggable="false" style="cursor:default;display:none;user-select:none;-webkit-user-drag:none;object-fit:contain;transition:opacity .2s" />
        <video id="v88-rd-video" autoplay playsinline muted style="display:none;object-fit:contain"></video>
        <div id="v78-rd-stale-ovl" style="display:none;position:absolute;inset:0;z-index:2;background:rgba(9,13,22,0.52);align-items:center;justify-content:center;padding:16px">
          <div style="background:rgba(15,23,42,0.94);border:1px solid var(--warn,#f59e0b);border-radius:10px;padding:12px 18px;color:#fbbf24;font-size:13px;font-weight:600;text-align:center;box-shadow:0 12px 32px rgba(0,0,0,0.45);display:flex;flex-direction:column;align-items:center;gap:8px">
            <div>${esc(t("v78RdStaleBanner", "Connection lost — the remote computer may be rebooting or offline…"))}</div>
            <div id="v78-rd-stale-hint" style="font-size:11.5px;font-weight:400;color:#cbd5e1"></div>
            <button type="button" class="btn xs primary" id="v78-rd-reconnect">${ico("refresh", 12)} ${esc(t("v78RdReconnectBtn", "Reconnect Now"))}</button>
          </div>
        </div>
        <div id="v86-rd-drop-ovl" style="display:none;position:absolute;inset:8px;z-index:4;border:2px dashed var(--accent,#38bdf8);border-radius:10px;background:rgba(15,23,42,0.84);align-items:center;justify-content:center;flex-direction:column;gap:6px;pointer-events:none;color:#e0f2fe">
          <div style="font-size:15px;font-weight:700">${esc(t("v86RdDropTitle", "Drop file to upload to remote endpoint"))}</div>
          <div style="font-size:11.5px;opacity:.8">${esc(t("v87RdDropSub", "Files up to 12 KB go straight to the remote Desktop; larger files open the file manager."))}</div>
        </div>
        <div id="v86-rd-mon-strip" style="display:none;position:absolute;left:10px;right:10px;bottom:8px;z-index:3;gap:6px;align-items:center;justify-content:center;flex-wrap:wrap;pointer-events:auto"></div>
        <div id="v56-rd-ph" class="hint" style="margin:24px">${esc(t("v56RdWaitingHint", "Waiting for endpoint frame stream (outbound HTTPS relay, zero inbound RDP ports) — this may take up to 20–30 seconds…"))}</div>
      </div>
      </div>
      <div id="v56-rd-capnote" class="hint" style="display:none;margin:0;font-size:11.5px;color:var(--warn,#f59e0b)"></div>
      <div id="v76-rd-macguide" style="display:none;padding:10px 12px;border:1px solid var(--warn,#f59e0b);border-radius:10px;background:var(--panel-2);font-size:12.5px;line-height:1.45"></div>
      <div class="hint" style="font-size:11px">${esc(t("v56RdKeysHint", "Click the remote screen and type: keys go straight to the remote computer. Ctrl+V pastes your clipboard there; text copied on the remote computer comes back to your clipboard."))}</div>`;
  }

  function wire(rd) {
    const { $, stage, img, video } = rd;
    const bar = $("v56-rd-ovl"), zoomBtn = $("v78-rd-zoom");
    const isFull = () => document.fullscreenElement === stage;
    let oneToOne = false, barTimer = 0;

    // The size of the picture, the same for the image and the video.
    function layout() {
      const full = isFull();
      const size = oneToOne ? { width: "auto", height: "auto", maxWidth: "none", maxHeight: "none", margin: "auto", flexShrink: "0" }
        // Fill the screen: the frame may be smaller than the monitor (large screens are sent at half size).
        : full ? { width: "100%", height: "100%", maxWidth: "none", maxHeight: "none", margin: "", flexShrink: "" }
          : { width: "", height: "", maxWidth: "100%", maxHeight: "68vh", margin: "", flexShrink: "" };
      Object.assign(img.style, size);
      Object.assign(video.style, size);
      Object.assign(stage.style, {
        overflow: oneToOne ? "auto" : "hidden", maxHeight: oneToOne && !full ? "68vh" : "",
        // Centred by its margins then: a flex box cuts off the left and the top of what is larger than itself.
        alignItems: oneToOne ? "flex-start" : "center", justifyContent: oneToOne ? "flex-start" : "center",
        borderRadius: full ? "0" : "8px", borderWidth: full ? "0" : "1px",
      });
      zoomBtn.textContent = oneToOne ? "1:1" : t("v78RdZoomFit", "Fit");
      bar.style.display = full ? "flex" : "none";
      if (full) showBar();
    }
    function showBar() {
      if (!isFull()) return;
      bar.style.opacity = "1";
      clearTimeout(barTimer);
      barTimer = setTimeout(() => { if (!bar.matches(":hover") && !bar.contains(document.activeElement)) bar.style.opacity = "0"; }, 2500);
    }
    rd.showBar = showBar;

    stage.addEventListener("focus", () => { stage.style.borderColor = "var(--accent,#3b82f6)"; });
    stage.addEventListener("blur", () => { stage.style.borderColor = "var(--border)"; });
    stage.addEventListener("mousemove", (ev) => { if (ev.clientY - stage.getBoundingClientRect().top < 48) showBar(); });
    bar.addEventListener("mouseleave", showBar);
    zoomBtn.addEventListener("click", () => { oneToOne = !oneToOne; layout(); });
    $("v56-rd-fs").addEventListener("click", () => stage.requestFullscreen?.().then(rd.focus).catch(() => {}));
    $("v56-rd-ovl-exit").addEventListener("click", () => document.exitFullscreen?.().catch(() => {}));
    document.addEventListener("fullscreenchange", layout);
    layout();
    return { close: () => document.removeEventListener("fullscreenchange", layout) };
  }

  window.LanMapRemoteDesktopParts = { markup, window: wire };
})();
