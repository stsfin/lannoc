/* Z9 Control Center — The help topics of the Tools pages, My account, the sidebar and the AI chat. They are here and not with the pages, which load when they are opened:
 * the search in the help finds them before that. */
(() => {
  "use strict";

  const { registerTopic } = window.Z9Help;

  registerTopic("account", "acctTitle", "My account", [["acctNameHint", "Others see your name and picture next to what you do, for example in tickets."], ["acctPhoneHint", "Approve a sign-in with a tap on your Android phone instead of typing a code. Phones of administrators also get alerts and can confirm protected actions."], ["acctAlertsHint", "Shows alerts of Z9 as notifications of this computer or phone."], ["acctOthersHint", "Ends your sign-ins in all other browsers, for example after you have lost a device."]]);
  registerTopic("sidebar", "navEdit", "Change menu", [["navEditHint", "Tick what the sidebar shows and move it to its place. This changes only this browser. Tabs that are switched off for everybody or by your role are not listed."]]);
  registerTopic("aichat", "toolsAiModalTitle", "Local AI / Ollama Z9 Copilot", [["aiChatModalHint", "100% local AI assistant powered by your Ollama or OpenAI-compatible endpoint with live topology, events, and monitor context."]]);
  registerTopic("studio", "toolsHelpTStudio", "QR & cable print studio", [["toolsHelpStudio1", "Make printable QR labels for devices, racks and cables, with a live preview of the sheet before you print."]]);
  registerTopic("tags3d", "tag3dTitle", "3D Tags", [["tag3dHint", "Tags for a 3D printer, with a hole for a zip tie. Print the tag light and the raised code dark, or a phone cannot read it."]]);
  registerTopic("guestwifi", "toolsHelpTGuestWifi", "Guest Wi-Fi & QR", [["toolsHelpGuestWifi1", "Create a new guest Wi-Fi password every day or when you want, sent to your router through its API (OpenWrt, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel)."], ["toolsHelpGuestWifi2", "Open Lobby / Print Poster shows the QR code guests scan to join."]]);
})();
