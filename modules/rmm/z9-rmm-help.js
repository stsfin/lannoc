/* Z9 Control Center — The help topics of the RMM pages. They are here and not with their features, which load when they are opened:
 * the search in the help finds them before that. */
(() => {
  "use strict";

  const { registerTopic } = window.Z9Help;

  registerTopic("rmm", "v90HelpTRmm", "RMM endpoints", [["v90HelpRmm1", "The table lists every managed computer. Search, filter (Online, Offline, Updates, Alerts), sort by a column and choose columns with Columns. Click a row to open the endpoint."], ["v90HelpRmm2", "To add a computer, open Deploy / Enroll Agent, pick the system and run the one-line installer as Administrator or root."], ["v58HelpRmm3", "Manage Customers & Sites, Role-Based Onboarding Automations, Custom Log/Event Alerts, and User-Group RBAC using the sub-tabs at the top."]]);
  registerTopic("rmmep", "v90HelpTRmmEp", "RMM endpoint page", [["v90HelpRmmEp1", "The cards at the top show CPU, memory, disk, pending updates, services and uptime. The tabs below are Overview, Software, Patching, Scripts, Activity and Settings."], ["v90HelpRmmEp2", "Refresh asks the agent for a new inventory and update scan now. It also works when remote execution is off."], ["v90HelpRmmEp3", "Web Terminal, Files, Restart and Remote Desktop (Windows and macOS) need Allow Remote Exec on the endpoint and may ask for the Admin PIN again. Without it the agent only reports."], ["v90HelpRmmEp4", "The Settings tab has the location (customer, site, building, room, floor) and the drive choice. Delete & Uninstall removes the agent; Revoke cuts it off until it enrolls again."], ["v90HelpRmmEp5", "Use the ‹ › arrows next to All endpoints to go through the endpoints without going back to the list."], ["v90HelpRmmEp6", "Identify Host (Linux, under Software) blinks Raspberry Pi / chassis LEDs and flashes the primary NIC port LED for 30 seconds to locate physical hardware. FIM Check hashes critical config files and alerts with a diff on changes. On Windows, Safe Mode registers LANNOCAgent for Safe Mode with Networking or reboots into / out of Safe Mode for server maintenance."]]);
  registerTopic("rmmprobe", "v90HelpTRmmProbe", "Network probe", [["v90HelpRmmProbe1", "A probe scans its own network for Z9 Control Center and reports the devices it finds there."], ["v90HelpRmmProbe2", "Use the probe page for notes and to set its customer and site; a site set here overrides the one the probe reports."]]);
  registerTopic("rmmdeploy", "v90HelpTRmmDeploy", "Deploy / enroll agent", [["v90HelpRmmDeploy1", "Pick Windows, Linux or macOS and Server or Workstation, then copy the one-line installer and run it as Administrator (Windows) or root (Linux, macOS)."], ["v90HelpRmmDeploy2", "A normal token works once. A reusable token enrolls many computers until it expires, and one that never expires is meant for Autopilot or other MDM."], ["v90HelpRmmDeploy3", "Remote control stays off unless you allow remote execution, either here or later on the endpoint."]]);
  registerTopic("rmmgroups", "v90HelpTRmmGroups", "Asset groups & scheduled runs", [["v90HelpRmmGroups1", "Put endpoints in groups and schedule scripts, patching or app installs for a group. The next runs show on each endpoint's Overview."]]);
  registerTopic("rmmcustomers", "v90HelpTRmmCustomers", "Customers & onboarding", [["v90HelpRmmCustomers1", "Create customers and their sites. Endpoints, devices and user groups can be limited to a customer."], ["v90HelpRmmCustomers2", "Onboarding automations run scripts or install apps by themselves when a new endpoint of the chosen role enrolls."]]);
  registerTopic("rmmalerts", "v90HelpTRmmAlerts", "Log & event alerts", [["v90HelpRmmAlerts1", "Get an alert when a line in an endpoint's event log or system log matches a rule, for example repeated failed sign-ins or disk errors."]]);
  registerTopic("rmmrbac", "v90HelpTRmmRbac", "User groups (RBAC)", [["v90HelpRmmRbac1", "A user group decides what a technician may do in RMM (look, run scripts, remote access, patching) and which customers they see."], ["v90HelpRmmRbac2", "The Role menu at the top right shows RMM the way that group would see it."]]);
  registerTopic("rmmapps", "v90HelpTRmmApps", "App Store", [["v90HelpRmmApps1", "Install apps on an endpoint or a group with winget, Chocolatey or apt, from the catalogue or by package name."]]);
  registerTopic("rmmdeep", "v90HelpTRmmDeep", "Deep Control & Apps", [["v90HelpRmmDeep1", "Advanced controls for one endpoint. High-risk actions ask for the Admin PIN again and are written to the RMM audit log."]]);
  registerTopic("rd", "v90HelpTRd", "Remote Desktop", [["v90HelpRd1", "The person at the computer is asked to allow the session unless consent is turned off. You may be asked for the Admin PIN first."], ["v90HelpRd2", "The toolbar has the quality setting, Ctrl+Alt+Del, the clipboard and full screen. The side panel with the running processes opens from the toolbar and can refresh by itself."], ["v90HelpRd3", "On a Mac the user has to allow Screen Recording and Accessibility for the Z9 Control Center agent once; the guide on screen shows where. A black screen on a server without a monitor usually needs the virtual display option."], ["v90HelpRd4", "The Command Prompt and PowerShell tabs open an administrator (SYSTEM) shell on the same Windows computer."]]);
  registerTopic("term", "v90HelpTTerm", "Web Terminal", [["v90HelpTerm1", "A shell on the endpoint through the agent: root on Linux and macOS, and Command Prompt or PowerShell as SYSTEM on Windows. Nothing has to be opened in the endpoint's firewall."], ["v90HelpTerm2", "The process panel (Task Manager or top) shows what is running; tick auto refresh to keep it up to date."]]);
  registerTopic("files", "v90HelpTFiles", "Files", [["v90HelpFiles1", "Browse the endpoint's drives, download files to your computer and upload files to the endpoint."], ["v90HelpFiles2", "Files go through the Z9 Control Center server over the agent's own outbound connection."]]);
  registerTopic("msp", "v90HelpTMsp", "MSP dashboard", [["v61HelpMsp1", "This is your morning health check: see at a glance what % of endpoints need OS patches, how many are offline/stale (>7 days), and whether Antivirus & BitLocker/FileVault are turned on."], ["v61HelpMsp2", "Click any Customer Health Card to jump straight into that customer's endpoints in RMM, or scroll down to export monthly billable seat counts as CSV."], ["v61HelpMsp3", "Want this as your first page on login? Go to Settings → Appearance & Map → Default Home View and pick MSP Command Dashboard."]]);
  registerTopic("rmmsessions", "v90HelpTRmmSessions", "Session log & recordings", [["v90HelpRmmSessions1", "Every remote session (Remote Desktop, terminal, files) with who, when and for how long, and the recording if recording was on."]]);
  registerTopic("rmmmerge", "v90HelpTRmmMerge", "Merge / link endpoints", [["v90HelpRmmMerge1", "Join two records of the same computer (for example after a reinstall), or link an endpoint to its device on the map so both show the same details."]]);
  registerTopic("rmm_maint", "v259TabMaint", "Maintenance Windows", [
    ["v85HelpMaint1", "Schedule recurring or one-off maintenance windows scoped to All, a Customer, a Site, an Asset Group, or a single endpoint."],
    ["v85HelpMaint2", "During an active window, outage and reboot alerts are silenced and a maintenance banner appears on public Status Pages."],
  ]);
  registerTopic("rmm_rings", "v2510TabRings", "Canary Patch Rings", [
    ["v85HelpRings1", "Roll OS and software updates to a Pilot group first, then evaluate Pilot health (stopped watched services, failed installs, crash events) over the soak window."],
    ["v85HelpRings2", "Promote to Production once the Pilot ring is healthy, or Halt immediately if regressions appear."],
  ]);
  registerTopic("rmm_containers", "v2514TabContainers", "Docker / Podman Fleet", [
    ["v85HelpCont1", "View Docker and Podman containers reported across all RMM hosts in one searchable table, including CPU/RAM and restart-loop warnings."],
    ["v85HelpCont2", "Use Logs, Restart, or Pull & Update to send a signed command directly to the host running that container."],
  ]);
  registerTopic("rmm_policies", "v271TabPol", "Policy Tree", [
    ["v85HelpPol1", "Create parent and child Policy Folders (for example Base → Customer → Servers) so child folders inherit patching, watched services, tray branding, and disk thresholds from their parent."],
    ["v85HelpPol2", "Use a folder's ID in Auto-Assignment Rules to assign matching endpoints automatically."],
  ]);
  registerTopic("rmm_psa", "v272TabPsa", "PSA & Invoicing", [
    ["v85HelpPsa1", "Track billable/non-billable time entries on tickets, manage per-customer Recurring Contracts, and generate monthly invoices."],
    ["v85HelpPsa2", "Repeated RMM alerts are deduplicated into a single open ticket with SLA status tracking."],
  ]);
  registerTopic("rmm_portal", "v273TabPortal", "Customer Portal", [
    ["v85HelpPortal1", "Generate a customer-scoped portal token so a client can view only their own managed endpoints and invoices via /api/v56/portal/view."],
    ["v85HelpPortal2", "Copy the token once when created and revoke it anytime if access is no longer needed."],
  ]);
  registerTopic("rmm_fields", "v275TabFields", "Custom Fields", [
    ["v85HelpFields1", "Define custom Asset or Customer fields (Text, Encrypted secret, Number, Checkbox) to store extra metadata such as rack IDs, warranty dates, or tenant codes."],
    ["v85HelpFields2", "Custom fields can be referenced as typed runtime variables in RMM scripts."],
  ]);
  registerTopic("rmm_tls", "tlsRadarTabTls", "TLS Cert Radar", [
    ["v85HelpTls1", "Probe HTTPS, LDAPS, Proxmox, iDRAC, switch, or custom host:port endpoints to track certificate expiry dates and self-signed chains."],
    ["v85HelpTls2", "The status changes 30, 14 and 7 days before expiry. The radar checks only when you start a scan and sends no alerts. For alerts, add the name to the certificate renewals on the Audit tab."],
  ]);
  registerTopic("rmm_wan", "wanTestTabWan", "WAN Speedtest & SLA", [
    ["v85HelpWan1", "Run on-demand or scheduled WAN throughput and loaded-latency tests to track download/upload Mbps, jitter, and Bufferbloat grade (A+ to F)."],
    ["v85HelpWan2", "Compare measured speeds against your contracted ISP SLA to spot slowdowns over time."],
  ]);
  registerTopic("rmm_integrations", "v277TabInt", "M365 & EDR", [
    ["v85HelpInt1", "Store Microsoft 365 / Entra ID tenant credentials and EDR connector settings (Defender, Bitdefender, SentinelOne, Huntress)."],
    ["v85HelpInt2", "Note: these connectors are currently saved-only (not active yet) and secrets are redacted on read."],
  ]);
  registerTopic("rmm_nocpro", "v28TabNocPro", "Rules, Probes & Quick Jobs", [["v85HelpNocPro1", "Auto-assignment rules give endpoints a policy folder and services to watch, by operating system, host name, software, service or IP prefix. They run when an endpoint checks in. A folder you gave by hand stays."], ["v88ProbeHint", "TCP: host:port. HTTP: the full URL. A probe that stays past a threshold for the sustained minutes, or gets no answer, opens a ticket that closes when it is OK again."], ["v85HelpNocPro3", "Quick Jobs run one script on the endpoints you pick. An endpoint that is offline runs it when it comes back; until then you can cancel it."]]);
})();
