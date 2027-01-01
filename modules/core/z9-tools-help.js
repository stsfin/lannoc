/* Z9 Control Center — The help topics of the Tools pages. They are here and not with the pages, which load when they are opened:
 * the search in the help finds them before that. */
(() => {
  "use strict";

  const { registerTopic } = window.Z9Help;

  registerTopic("studio", "toolsHelpTStudio", "QR & cable print studio", [["toolsHelpStudio1", "Make printable QR labels for devices, racks and cables, with a live preview of the sheet before you print."]]);
  registerTopic("tags3d", "tag3dTitle", "3D Tags", [["tag3dHint", "Tags for a 3D printer, with a hole for a zip tie. Print the tag light and the raised code dark, or a phone cannot read it."]]);
  registerTopic("guestwifi", "toolsHelpTGuestWifi", "Guest Wi-Fi & QR", [["toolsHelpGuestWifi1", "Create a new guest Wi-Fi password every day or when you want, sent to your router through its API (OpenWrt, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel)."], ["toolsHelpGuestWifi2", "Open Lobby / Print Poster shows the QR code guests scan to join."]]);
})();
