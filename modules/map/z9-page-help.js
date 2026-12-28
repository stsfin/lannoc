/* Z9 Control Center — The help topics of the pages Rack and Services. They are here and not with the pages, which load when they are
 * opened: the search in the help finds them before that. */
(() => {
  "use strict";

  const { registerTopic } = window.LanMapHelp;

  registerTopic("rack", "v90HelpTRack", "Rack", [["v54HelpRack1", "Drag devices into U-slots and choose Single PDU-A, Single PDU-B, or Dual-PSU A+B power feeds."], ["v54HelpRack2", "Simulate UPS-A or UPS-B failure to highlight single-corded SPOFs in your cabinets."]]);
  registerTopic("services", "v90HelpTServices", "Services", [["v61HelpSvc1", "See the web interfaces, open ports, Docker containers, TrueNAS apps and Kubernetes pods found on each device."], ["v61HelpSvc2", "Probe Services checks the ports again; 'open at last scan' means the port was open then and has not been checked since."]]);
})();
