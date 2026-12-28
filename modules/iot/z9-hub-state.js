/**
 * Z9 Control Center: the state texts of smart-home devices ("On · 80% · Batt 88%") in the user's language.
 * The hub clients on the server write them in English.
 */
(function () {
  "use strict";

  // the English word -> [key, English text]
  const WORDS = {
    on: ["commonOn", "On"], off: ["commonOff", "Off"], open: ["envOpen", "Open"], closed: ["envClosed", "Closed"],
    connected: ["connected", "Connected"], unreachable: ["shStUnreach", "Unreachable"], unavailable: ["shStUnreach", "Unreachable"], unknown: ["unknown", "Unknown"], motion: ["shStMotion", "Motion"],
    clear: ["shStNoMotion", "No motion"], "leak detected": ["shStLeak", "Water leak"], blinds: ["shStBlinds", "Blinds"],
    fan: ["shStFan", "Fan"], target: ["shStTarget", "Target"], batt: ["batteryLabel", "Battery"],
    "battery low": ["lowBatteryLabel", "Low battery"], heating: ["shStHeating", "Heating"], cooling: ["shStCooling", "Cooling"],
    idle: ["shStIdle", "Idle"], auto: ["autoWord", "auto"], low: ["lowWord", "low"], medium: ["vlanAuditRiskMed", "Medium"], high: ["vlanAuditRiskHigh", "High"]
  };
  const FIND = new RegExp(`(?<![\\p{L}\\p{N}])(${Object.keys(WORDS).sort((a, b) => b.length - a.length).join("|")})(?![\\p{L}\\p{N}])`, "giu");

  function text(state) {
    return String(state ?? "").replace(FIND, (word) => {
      const [key, english] = WORDS[word.toLowerCase()];
      return window.Z9I18n?.t?.(`ui.${key}`, english) || english;
    });
  }

  window.Z9HubState = { text };

  window.Z9Help.registerTopic("zigbee", "iotHubHelpTIot", "IoT", [["iotHubHelpZigbee1", "View smart-home sensors and Zigbee/Matter devices synced from IKEA Dirigera, Philips Hue, Homey or Home Assistant."], ["iotHubHelpZigbee2", "Battery and state come from the last sync; Inspect opens the device on its Zigbee or Matter sub-map."]]);
})();
