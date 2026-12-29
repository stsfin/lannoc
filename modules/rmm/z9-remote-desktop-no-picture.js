/* Z9 Control Center — Remote Desktop, why there is no picture: what the user of a Mac has to allow, and what keeps Windows from showing its screen. */
(() => {
  "use strict";

  const { t, esc, ico } = window.Z9Core;
  const MAC = "macos_permission:"; // the agent names what is missing after this: screen, accessibility

  const nameOf = (perm) => (perm === "screen" ? t("rdNoPicPermScreenName", "Screen Recording") : t("rdNoPicPermAxName", "Accessibility"));
  const whatFor = (perm) => (perm === "screen"
    ? t("rdNoPicPermScreen", "Screen Recording: lets Z9 Control Center see the screen.")
    : t("rdNoPicPermAx", "Accessibility: lets Z9 Control Center move the mouse and type."));

  // sos: the program for support with a PIN, which is only downloaded and not installed.
  const macGuide = (missing, sos) => `
    <div style="font-weight:700;margin-bottom:6px">${ico("shield", 13)} ${esc(t("rdNoPicGuideTitle", "The Mac user has to allow Z9 Control Center once"))}</div>
    <div style="margin-bottom:6px">${esc(t("rdNoPicGuideIntro", "macOS only lets a program see the screen and control the mouse after someone at the Mac allows it. Nobody can do this remotely. Talk the user through these steps (on the phone, for example):"))}</div>
    <ol style="margin:0 0 6px 18px;padding:0;line-height:1.55">
      <li>${esc(t("rdNoPicGuide1", "Open the Apple menu > System Settings > Privacy & Security (on macOS 12 and older: System Preferences > Security & Privacy > Privacy)."))}</li>
      ${missing.map((perm) => `<li>${esc(t("rdNoPicGuide2", "Open {0} and switch on {1}.", { 0: nameOf(perm), 1: sos ? "Z9 Support" : "LAN NOC Agent" }))} <span class="hint" style="margin:0">(${esc(whatFor(perm))})</span></li>`).join("")}
      ${sos ? `<li>${esc(t("sosMacPlus", "If {0} is not in the list: click + and pick it in the Downloads folder.", { 0: "Z9 Support" }))}</li>` : `<li>${esc(t("rdNoPicGuide3", "If LAN NOC Agent is not in the list: click +, press Cmd+Shift+G, type /Library/Application Support/LAN-NOC/LAN NOC Agent.app and click Open."))}</li>
      <li>${esc(t("rdNoPicGuideOld", "An entry called lannoc-agent is from an older version and no longer counts: remove it with −."))}</li>`}
      <li>${esc(t("rdNoPicGuide4", "If macOS asks to quit and reopen the app, choose Later. Z9 Control Center notices the change by itself within a few seconds and the picture appears."))}</li>
    </ol>
    ${sos ? "" : `<div style="margin:0 0 6px">${esc(t("rdNoPicGuideStuck", "Everything is switched on but no picture after 30 seconds? Click Disconnect and start Remote Desktop again."))}</div>
    <div class="hint" style="margin:0;font-size:11px">${esc(t("rdNoPicGuideNote", "Still missing: {0}. The agent is not signed by Apple, so macOS may ask again after an agent update. Organisations can pre-approve Accessibility with their own MDM privacy profile, or sign their own build of the agent.", { 0: missing.map(nameOf).join(", ") }))}</div>`}`;

  function reason(p) {
    if (p.as_system === false) return t("rdNoPicCapUser", "The remote helper runs as the signed-in user, so the lock / sign-in screen cannot be shown. Starting it as SYSTEM failed on this computer: see this session's launch command in the endpoint's command history for the reason.");
    if (/BitBlt \(error 5\)/.test(p.capture_error || "")) return t("rdNoPicCapRdp", "Windows does not draw this session right now: it is a Remote Desktop (RDP) session whose window is closed, minimized or covered by the lock screen. Close the RDP connection to this computer, or use Fix Headless Display, then reconnect.");
    return t("rdNoPicCapFail", "The remote screen cannot be captured right now (desktop: {d}). It usually returns when the computer is unlocked.", { d: p.desktop || "?" }) + (p.capture_error ? ` (${p.capture_error})` : "");
  }

  function noPicture(rd) {
    const note = rd.$("v56-rd-capnote"), guide = rd.$("v76-rd-macguide");
    let drawn = "";
    return {
      apply(p) {
        const bad = p.capture_ok === false, why = String(p.capture_error || "");
        const missing = bad && why.startsWith(MAC) ? why.slice(MAC.length).split(",").filter(Boolean) : [];
        guide.style.display = missing.length ? "block" : "none";
        if (missing.length && drawn !== why) guide.innerHTML = macGuide(missing, Boolean(rd.ag.sos));
        if (missing.length) drawn = why;
        if (missing.length && rd.frameSeq <= 0) rd.placeholder(t("rdNoPicWaitPerm", "Waiting for the Mac user to allow screen access…"));
        note.style.display = bad && !missing.length ? "block" : "none";
        note.textContent = bad && !missing.length ? reason(p) : "";
      },
    };
  }

  window.Z9RemoteDesktopParts.noPicture = noPicture;
})();
