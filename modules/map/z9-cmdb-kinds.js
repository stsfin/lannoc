/* Z9 Control Center — What kinds of items the CMDB has: those Z9 finds by itself, the ready-made types, and the types people made. Also the stages
 * of an item's life. For the CMDB, the ticket desk and the incident log. */
(() => {
  "use strict";

  const { t } = window.Z9Core;
  let own = []; // the types that people made, as the server sent them last

  const FOUND = () => ({
    device: ["network", t("rmmRoleTabDevices", "Devices")], endpoint: ["monitor", t("rmmGrpSubEndpoints", "Endpoints")],
    rack: ["server", t("cmdbRacks", "Racks")], cable: ["ethernetPort", t("cmdbCables", "Cables")],
  });
  const READY = () => ({
    computer: ["laptop", t("cmdbComputer", "Computer")], monitor: ["monitor", t("rdWinMonitor", "Monitor")], dock: ["plug", t("cmdbDock", "Docking station")],
    phone: ["tabletSmartphone", t("cmdbPhone", "Phone or tablet")], peripheral: ["keyboard", t("cmdbPeripheral", "Accessory")], part: ["cpu", t("cmdbPart", "Spare part")],
    os: ["terminal", t("epOverOs", "Operating system")], application: ["appWindow", t("cmdbApp", "Application")], database: ["database", t("cmdbDb", "Database")],
    service: ["briefcase", t("cmdbService", "Business service")], cloud: ["cloud", t("cmdbCloud", "Cloud resource")], saas: ["globe", "SaaS"],
  });
  const made = () => ({ ...READY(), ...Object.fromEntries(own.map((x) => [x.id, [x.icon, x.name]])) }); // what an item of one's own can be
  const all = () => ({ ...FOUND(), ...made() });

  // The names of the specifications that the form of a new item starts with.
  function fields(kind) {
    const version = t("epSoftColVer", "Version"), vendor = t("mobDevVendor", "Vendor");
    return own.find((x) => x.id === kind)?.fields || { os: [version], application: [version, vendor], database: [version], cloud: [vendor], saas: [vendor] }[kind] || [];
  }

  const STAGES = window.Z9DeviceHistory.STAGES;

  window.Z9CmdbKinds = { all, made, fields, STAGES, of: (kind) => all()[kind] || ["box", kind], types: () => own, setTypes: (types) => { own = types || []; } };
})();
