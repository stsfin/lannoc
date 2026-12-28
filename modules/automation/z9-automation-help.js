/* Z9 Control Center — The help topics of the Automation tab and of the Operations Suite. They are here and not with their
 * features, which load when they are opened: the search in the help finds them before that. */
(() => {
  "use strict";

  const { registerTopic } = window.LanMapHelp;

  registerTopic("flows", "v90HelpTFlows", "Automation: flow builder", [["v54HelpFlows1", "Click blocks in the left palette to add them, drag to arrange, and wire green (OK) or red (Fail) branches."], ["v54HelpFlows2", "Use AI Build to generate workflows from natural language, or click { } JSON to edit the flow JSON directly."], ["v54HelpFlows3", "Use Inbound Flow Webhooks below the canvas to trigger flows from Home Assistant, Grafana, or NUT."]]);
  registerTopic("vault", "v90HelpTVault", "SSH key vault", [["v90HelpVault1", "Generate an Ed25519 key pair or import a private key you already have. Private keys are stored on the server with 0600 permissions and are never sent back to the browser."], ["v90HelpVault2", "The quick remote console can use these keys to sign in to your devices."]]);
  registerTopic("console", "v90HelpTConsole", "Quick remote console", [["v90HelpConsole1", "Run Bash or PowerShell over SSH on a host, or PowerShell on the Z9 Control Center server itself. Presets such as Linux Health fill in common commands."], ["v90HelpConsole2", "For computers with the Z9 Control Center agent, the Web Terminal on the RMM endpoint page needs no open SSH port."]]);
  registerTopic("nocsuite", "v90HelpTNocSuite", "Operations Suite", [["v59HelpNocSuite1", "Deep Scan & Latency: Run full 1–65,535 TCP port scans on a device (or all online devices), inspect latency/jitter sparklines, and poll SNMP IF-MIB bandwidth counters."], ["v59HelpNocSuite2", "Rogue MAC, Maintenance & Uptime: Acknowledge or quarantine unknown MACs, schedule alert mute windows, and view 7d/30d uptime percentages."], ["v59HelpNocSuite3", "UPS/Proxmox/Configs, Syslog & Views: Probe UPS units (with explicit APC safety confirmation), pull Proxmox/config diffs, capture Syslog/SNMP traps, and manage Kiosk/Guest links or Custom UI String Overrides."]]);
  registerTopic("wol", "v90HelpTWol", "Wake-on-LAN & boot sequences", [["v90HelpWol1", "Wake a device by its MAC address with Wake."], ["v90HelpWol2", "A boot sequence wakes devices in order, for example the NAS before the hypervisor. A step can wait until an IP answers before the next one starts."]]);
})();
