/* Z9 Control Center — The help topics of Rack, Services and the wallboard. They are here and not with the pages, which load when they are
 * opened: the search in the help finds them before that. */
(() => {
  "use strict";

  const { registerTopic } = window.Z9Help;

  registerTopic("rack", "pageHelpTRack", "Rack", [["pageHelpRack1", "Drag devices into U-slots and choose Single PDU-A, Single PDU-B, or Dual-PSU A+B power feeds."], ["pageHelpRack2", "Simulate UPS-A or UPS-B failure to highlight single-corded SPOFs in your cabinets."]]);
  registerTopic("services", "pageHelpTServices", "Services", [["pageHelpSvc1", "See the web interfaces, open ports, Docker containers, TrueNAS apps and Kubernetes pods found on each device."], ["pageHelpSvc2", "Probe Services checks the ports again; 'open at last scan' means the port was open then and has not been checked since."]]);
  registerTopic("wallboard", "pageHelpTWallboard", "Wallboard", [["pageHelpWb1", "Use the Site and Slide dropdowns in the bottom bar to switch locations or jump to Map, 2.5D Rooms, Stats, Audit, Rack, IPAM, or 3D Flyby."], ["pageHelpWb2", "Click Kiosk TV for full-screen auto-rotation with live clock, burn-in shift, tall-view auto-scroll, and customizable slide presets."], ["pageHelpWb3", "Bookmark kiosk URLs like #wallboard&site=HQ, #wallboard&kiosk=1, or ?wallboard=1&interval=20 — press Esc anytime to exit."]]);
})();
