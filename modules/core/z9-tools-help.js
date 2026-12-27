/* Z9 Control Center — The help topics of the Tools pages. They are here and not with the pages, which load when they are opened:
 * the search in the help finds them before that. */
(() => {
  "use strict";

  const { registerTopic } = window.LanMapHelp;

  registerTopic("studio", "v90HelpTStudio", "QR & cable print studio", [["v90HelpStudio1", "Make printable QR labels for devices, racks and cables, with a live preview of the sheet before you print."]]);
  registerTopic("guestwifi", "v90HelpTGuestWifi", "Guest Wi-Fi & QR", [["v90HelpGuestWifi1", "Create a new guest Wi-Fi password every day or when you want, sent to your router through its API (OpenWrt, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel)."], ["v90HelpGuestWifi2", "Open Lobby / Print Poster shows the QR code guests scan to join."]]);
})();
