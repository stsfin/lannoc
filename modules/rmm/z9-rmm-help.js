/* Z9 Control Center — The help topics of the RMM pages. They are here and not with their features, which load when they are opened:
 * the search in the help finds them before that. */
(() => {
  "use strict";

  const { registerTopic } = window.Z9Help;

  registerTopic("rmm", "rmmHelpTRmm", "RMM endpoints", [["rmmHelpRmm1", "The table lists every managed computer. Search, filter (Online, Offline, Updates, Alerts), sort by a column and choose columns with Columns. Click a row to open the endpoint."], ["rmmHelpRmm2", "To add a computer, open Deploy / Enroll Agent, pick the system and run the one-line installer as Administrator or root."], ["rmmHelpRmm3", "Manage Customers & Sites, Role-Based Onboarding Automations, Custom Log/Event Alerts, and User-Group RBAC using the sub-tabs at the top."]]);
  registerTopic("rmmep", "rmmHelpTRmmEp", "RMM endpoint page", [["rmmHelpEp1", "The cards at the top show CPU, memory, disk, pending updates, services and uptime. The tabs below are Overview, Software, Patching, Scripts, Activity and Settings."], ["rmmHelpEp2", "Refresh asks the agent for a new inventory and update scan now. It also works when remote execution is off."], ["rmmHelpEp3", "Web Terminal, Files, Restart and Remote Desktop (Windows and macOS) need Allow Remote Exec on the endpoint and may ask for your PIN again. Without it the agent only reports."], ["rmmHelpEp4", "The Settings tab has the location (customer, site, building, room, floor) and the drive choice. Delete & Uninstall removes the agent; Revoke cuts it off until it enrolls again."], ["rmmHelpEp5", "Use the ‹ › arrows next to All endpoints to go through the endpoints without going back to the list."], ["rmmHelpEp6", "Identify Host (Linux, under Software) blinks Raspberry Pi / chassis LEDs and flashes the primary NIC port LED for 30 seconds to locate physical hardware. FIM Check hashes critical config files and alerts with a diff on changes. On Windows, Safe Mode registers LANNOCAgent for Safe Mode with Networking or reboots into / out of Safe Mode for server maintenance."]]);
  registerTopic("rmmprobe", "rmmHelpTRmmProbe", "Network probe", [["rmmHelpProbe1", "A probe scans its own network for Z9 Control Center and reports the devices it finds there."], ["rmmHelpProbe2", "Use the probe page for notes and to set its customer and site; a site set here overrides the one the probe reports."]]);
  registerTopic("rmmdeploy", "rmmHelpTRmmDeploy", "Deploy / enroll agent", [["rmmHelpDeploy1", "Pick Windows, Linux or macOS and Server or Workstation, then copy the one-line installer and run it as Administrator (Windows) or root (Linux, macOS)."], ["rmmHelpDeploy2", "A normal token works once. A reusable token enrolls many computers until it expires, and one that never expires is meant for Autopilot or other MDM."], ["rmmHelpDeploy3", "Remote control stays off unless you allow remote execution, either here or later on the endpoint."]]);
  registerTopic("rmmgroups", "rmmHelpTRmmGroups", "Asset groups & scheduled runs", [["rmmHelpGroups1", "Put endpoints in groups and schedule scripts, patching or app installs for a group. The next runs show on each endpoint's Overview."]]);
  registerTopic("rmmcustomers", "rmmHelpTRmmCustomers", "Customers & onboarding", [["rmmHelpCustomers1", "Create customers and their sites. Endpoints, devices and user groups can be limited to a customer."], ["rmmHelpCustomers2", "Onboarding automations run scripts or install apps by themselves when a new endpoint of the chosen role enrolls."]]);
  registerTopic("rmmalerts", "rmmHelpTRmmAlerts", "Log & event alerts", [["rmmHelpAlerts1", "Get an alert when a line in an endpoint's event log or system log matches a rule, for example repeated failed sign-ins or disk errors."]]);
  registerTopic("rmmrbac", "rmmHelpTRmmRbac", "User groups (RBAC)", [["rmmHelpRbac1", "A user group decides what a technician may do in RMM (look, run scripts, remote access, patching) and which customers they see."], ["rmmHelpRbac2", "The Role menu at the top right shows RMM the way that group would see it."]]);
  registerTopic("rmmapps", "rmmHelpTRmmApps", "App Store", [["rmmHelpApps1", "Install apps on an endpoint or a group with winget, Chocolatey or apt, from the catalogue or by package name."]]);
  registerTopic("rmmdeep", "rmmHelpTRmmDeep", "Deep Control & Apps", [["rmmHelpDeep1", "Advanced controls for one endpoint. High-risk actions ask for your PIN again and are written to the RMM audit log."]]);
  registerTopic("rd", "rmmHelpTRd", "Remote Desktop", [["rmmHelpRd1", "The person at the computer is asked to allow the session unless consent is turned off. You may be asked for your PIN first."], ["rmmHelpRd2", "The toolbar has the quality setting, Ctrl+Alt+Del, the clipboard and full screen. The side panel with the running processes opens from the toolbar and can refresh by itself."], ["rmmHelpRd3", "On a Mac the user has to allow Screen Recording and Accessibility for the Z9 Control Center agent once; the guide on screen shows where. A black screen on a server without a monitor usually needs the virtual display option."], ["rmmHelpRd4", "The Command Prompt and PowerShell tabs open an administrator (SYSTEM) shell on the same Windows computer."]]);
  registerTopic("term", "rmmHelpTTerm", "Web Terminal", [["rmmHelpTerm1", "A shell on the endpoint through the agent: root on Linux and macOS, and Command Prompt or PowerShell as SYSTEM on Windows. Nothing has to be opened in the endpoint's firewall."], ["rmmHelpTerm2", "The process panel (Task Manager or top) shows what is running; tick auto refresh to keep it up to date."]]);
  registerTopic("files", "rmmHelpTFiles", "Files", [["rmmHelpFiles1", "Browse the endpoint's drives, download files to your computer and upload files to the endpoint."], ["rmmHelpFiles2", "Files go through the Z9 Control Center server over the agent's own outbound connection."]]);
  registerTopic("msp", "rmmHelpTMsp", "MSP dashboard", [["rmmHelpMsp1", "This is your morning health check: see at a glance what % of endpoints need OS patches, how many are offline/stale (>7 days), and whether Antivirus & BitLocker/FileVault are turned on."], ["rmmHelpMsp2", "Click any Customer Health Card to jump straight into that customer's endpoints in RMM, or scroll down to export monthly billable seat counts as CSV."], ["rmmHelpMsp3", "Want this as your first page on login? Go to Settings → Customization & Modules → Default Home View and pick MSP Command Dashboard."]]);
  registerTopic("rmmsessions", "rmmHelpTRmmSessions", "Session log & recordings", [["rmmHelpSessions1", "Every remote session (Remote Desktop, terminal, files) with who, when and for how long, and the recording if recording was on."]]);
  registerTopic("rmmmerge", "rmmHelpTRmmMerge", "Merge / link endpoints", [["rmmHelpMerge1", "Join two records of the same computer (for example after a reinstall), or link an endpoint to its device on the map so both show the same details."]]);
  registerTopic("rmm_maint", "rmmHelpTabMaint", "Maintenance Windows", [
    ["rmmHelpMaint1", "Schedule recurring or one-off maintenance windows scoped to All, a Customer, a Site, an Asset Group, or a single endpoint."],
    ["rmmHelpMaint2", "During an active window, outage and reboot alerts are silenced and a maintenance banner appears on public Status Pages."],
  ]);
  registerTopic("rmm_rings", "ringTabRings", "Canary Patch Rings", [
    ["rmmHelpRings1", "Roll OS and software updates to a Pilot group first, then evaluate Pilot health (stopped watched services, failed installs, crash events) over the soak window."],
    ["rmmHelpRings2", "Promote to Production once the Pilot ring is healthy, or Halt immediately if regressions appear."],
  ]);
  registerTopic("rmm_containers", "contFleetTabContainers", "Docker / Podman Fleet", [
    ["rmmHelpCont1", "View Docker and Podman containers reported across all RMM hosts in one searchable table, including CPU/RAM and restart-loop warnings."],
    ["rmmHelpCont2", "Use Logs, Restart, or Pull & Update to send a signed command directly to the host running that container."],
  ]);
  registerTopic("rmm_policies", "rmmHelpTabPol", "Policy Tree", [
    ["rmmHelpPol1", "Create parent and child Policy Folders (for example Base → Customer → Servers) so child folders inherit patching, watched services, tray branding, and disk thresholds from their parent."],
    ["rmmHelpPol2", "Use a folder's ID in Auto-Assignment Rules to assign matching endpoints automatically."],
  ]);
  registerTopic("rmm_psa", "psaTabPsa", "PSA & Invoicing", [
    ["rmmHelpPsa1", "Track billable/non-billable time entries on tickets, manage per-customer Recurring Contracts, and generate monthly invoices."],
    ["rmmHelpPsa2", "Repeated RMM alerts are deduplicated into a single open ticket with SLA status tracking."],
  ]);
  registerTopic("rmm_portal", "portalTabPortal", "Customer Portal", [
    ["rmmHelpPortal1", "Generate a customer-scoped portal token so a client can view only their own managed endpoints and invoices via /api/v56/portal/view."],
    ["rmmHelpPortal2", "Copy the token once when created and revoke it anytime if access is no longer needed."],
  ]);
  registerTopic("rmm_fields", "custFieldTabFields", "Custom Fields", [
    ["rmmHelpFields1", "Define custom Asset or Customer fields (Text, Encrypted secret, Number, Checkbox) to store extra metadata such as rack IDs, warranty dates, or tenant codes."],
    ["rmmHelpFields2", "Custom fields can be referenced as typed runtime variables in RMM scripts."],
  ]);
  registerTopic("rmm_tls", "tlsRadarTabTls", "TLS Cert Radar", [
    ["rmmHelpTls1", "Probe HTTPS, LDAPS, Proxmox, iDRAC, switch, or custom host:port endpoints to track certificate expiry dates and self-signed chains."],
    ["rmmHelpTls2", "The status changes 30, 14 and 7 days before expiry. The radar checks only when you start a scan and sends no alerts. For alerts, add the name to the certificate renewals on the Audit tab."],
  ]);
  registerTopic("rmm_wan", "wanTestTabWan", "WAN Speedtest & SLA", [
    ["rmmHelpWan1", "Run on-demand or scheduled WAN throughput and loaded-latency tests to track download/upload Mbps, jitter, and Bufferbloat grade (A+ to F)."],
    ["rmmHelpWan2", "Compare measured speeds against your contracted ISP SLA to spot slowdowns over time."],
  ]);
  registerTopic("rmm_integrations", "rmmHelpTabInt", "M365 & EDR", [
    ["m365Help", "Z9 reads the users, two-factor sign-in, licences and open security alerts of the tenant every hour. It changes nothing there."],
    ["m365EdrHelp", "Z9 reads the open incidents every hour. New ones with the severity high or critical send an alert. Those of Microsoft Defender come with the Microsoft 365 tenant."],
  ]);
  registerTopic("rmm_nocpro", "nocProTabPro", "Rules, Probes & Quick Jobs", [["rmmHelpNocPro1", "Auto-assignment rules give endpoints a policy folder and services to watch, by operating system, host name, software, service or IP prefix. They run when an endpoint checks in. A folder you gave by hand stays."], ["nocProProbeHint", "TCP: host:port. HTTP: the full URL. A probe that stays past a threshold for the sustained minutes, or gets no answer, opens a ticket that closes when it is OK again."], ["rmmHelpNocPro3", "Quick Jobs run one script on the endpoints you pick. An endpoint that is offline runs it when it comes back; until then you can cancel it."]]);
})();
