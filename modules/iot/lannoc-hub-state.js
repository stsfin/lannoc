/**
 * Z9 Control Center: the state texts of smart-home devices ("On · 80% · Batt 88%") in the user's language.
 * The hub clients on the server write them in English.
 */
(function () {
  "use strict";

  // the English word -> [key, English text]
  const WORDS = {
    on: ["v75On", "On"], off: ["v75Off", "Off"], open: ["envOpen", "Open"], closed: ["envClosed", "Closed"],
    connected: ["connected", "Connected"], unreachable: ["shStUnreach", "Unreachable"], unavailable: ["shStUnreach", "Unreachable"], unknown: ["unknown", "Unknown"], motion: ["shStMotion", "Motion"],
    clear: ["shStNoMotion", "No motion"], "leak detected": ["shStLeak", "Water leak"], blinds: ["shStBlinds", "Blinds"],
    fan: ["shStFan", "Fan"], target: ["shStTarget", "Target"], batt: ["batteryLabel", "Battery"],
    "battery low": ["lowBatteryLabel", "Low battery"], heating: ["shStHeating", "Heating"], cooling: ["shStCooling", "Cooling"],
    idle: ["shStIdle", "Idle"], auto: ["autoWord", "auto"], low: ["lowWord", "low"], medium: ["v25RiskMed", "Medium"], high: ["v25RiskHigh", "High"]
  };
  const FIND = new RegExp(`(?<![\\p{L}\\p{N}])(${Object.keys(WORDS).sort((a, b) => b.length - a.length).join("|")})(?![\\p{L}\\p{N}])`, "giu");

  function text(state) {
    return String(state ?? "").replace(FIND, (word) => {
      const [key, english] = WORDS[word.toLowerCase()];
      return window.LanMapI18n?.t?.(`ui.${key}`, english) || english;
    });
  }

  window.LanMapHubState = { text };

  const _regHelp = (k, tk, tf, b) => window.LanMapHelp ? window.LanMapHelp.registerTopic(k, tk, tf, b) : (window.__LanMapHelpQueue = window.__LanMapHelpQueue || []).push({ key: k, titleKey: tk, titleFallback: tf, bullets: b });
  _regHelp("zigbee", ...["v90HelpTIot", "IoT", [["v61HelpZigbee1", "View smart-home sensors and Zigbee/Matter devices synced from IKEA Dirigera, Philips Hue, Homey or Home Assistant."], ["v61HelpZigbee2", "Battery and state come from the last sync; Inspect opens the device on its Zigbee or Matter sub-map."]]]);
})();
