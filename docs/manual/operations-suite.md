# Operations Suite

One window with small tools for looking at the network. They read and measure; what they change is listed below.

## Where

- **Tools → Z9 Control Center Operations Suite**, or **Ctrl+K** and the name of a tab.

## Deep Scan & Latency

- **Deep / Slow TCP Port Scanner**: tries all 65,535 TCP ports of one device, or of every online device in turn. *Slow* uses fewer connections at a time and is gentler on old devices. **Cancel** stops it. The results are gone when Z9 restarts. Only scan devices that you may scan.
- **Latency, Jitter & Packet-Loss**: the last 60 samples of each device, from the ordinary scans.
- **SNMP Interface Bandwidth**: reads the counters of a switch or router. Speeds need two readings, so press **Poll Interfaces** twice.

## Rogue MAC Watchdog

- The devices that are on the map the first time count as known. Every new MAC address after that is listed until you press **Ack**.
- Two devices that are online at the same IP address are listed as a conflict. If the same conflict is gone for an hour and comes back, it is listed again.
- **Quarantine** here only marks the device. To block it in the router or Wi-Fi, see [Quarantine](quarantine.md).

## Maintenance & Uptime

- [Maintenance windows](maintenance-windows.md).
- **Device Uptime**: how much of the last 7 and 30 days each device was reachable. Only time that Z9 has a record of counts.
- **Incident Timeline**: when devices went offline and came back.

## UPS / Proxmox / Configs

- **UPS**: reads battery, runtime and load over NUT, SNMP, apcupsd or the APC Smart Protocol. The last one asks you to confirm first, because a wrong command can damage an APC UPS. Z9 sends it only commands that read.
- **Proxmox**: lists nodes, virtual machines and containers with a read-only API token. For your own certificate, untick *Check the TLS certificate*.
- [Configuration backups](config-backups.md).

## Vendor & IoT APIs

- Reads one router, modem or smart device: TP-Link, ZTE, Netgear, Linksys, FortiGate, Huawei or HomeKit.
- **Save for Auto-Poll** keeps it, and Z9 then asks it every 15 minutes. To add devices for good, [Network devices](network-devices.md) is the better place.

## Syslog & Traps

1. Press **Start Listeners**. The usual ports are UDP 5140 for syslog and 1620 for SNMP traps. In Docker, publish them too.
2. Point your devices at the address of the Z9 server.
3. **Test Event** adds a message, so you see that the list works.

- Messages are matched to devices on the map by their IP address. The list shows the newest 200, and 500 are kept.
- The listeners start again with Z9, until you press **Stop**.
- What should happen on a message is set on the syslog rules card in *Audit*.
- SNMPv3 traps can't be read.

### Rules for messages

*Audit → Syslog / SNMP Trap Flow Trigger Rules* says what happens when a message comes in. The rules also apply to the traps on the [SNMP traps](snmp-traps.md) page.

- Give a name and the text to look for, choose *Create Ticket* or one of your flows, and press **Add**. The text is a regular expression, and capital letters do not matter. For a trap, Z9 looks at its number (OID) and its text.
- The box in front of a rule switches it off and on. Below the rule you see how often it matched since the server started.
- A rule runs at most once a minute for each sender, and 20 times an hour in all.
- While the ticket of a rule and sender is open, no second one is opened.
- If the listeners are off, the card says so: no rule can run then.
- At most 40 rules. Everyone who sees *Audit* can read them, only an administrator can change them.

## Tracer / DHCP / FW

- **Cable Tracer**: the way from a device to the router along the connections on the map, and the UPS that feeds it.
- **IP Conflict & DNS**: addresses and MAC addresses that two devices on the map share, and whether the DNS name of a device leads back to it. It checks up to 60 devices and gives DNS five seconds.
- **Firmware**: compares versions with a short list of old ones. It does not tell whether a version is the newest.

## Views / Kiosk / Guest

- [Saved views, kiosk mode and guest links](wallboard-and-saved-views.md).
- **Custom UI String Overrides**: replaces one text of the page for everybody, in the language you are using. Write its key, for example `ui.nocSuiteTitle`. A key from before 5.41, such as those that begin with `v87`, still works. **Reset to Default** brings the original back.

## Where it is kept

| What | File in the data folder |
|---|---|
| Known MAC addresses and what was listed | `rogue_macs.json` |
| Latency samples | `latency_history.json` |
| Syslog and trap messages | `syslog_traps.json` |
| Ports of the listeners | `syslog_receiver_cfg.json` |
| Rules for messages | `v50SyslogRules` in `settings.json` |

## Program files

- `modules/integrations/z9_ups.py`: Reads UPSes (SNMP, apcupsd, NUT), and knows what hangs on which
- `modules/integrations/z9_proxmox.py`: Reads nodes, virtual machines and containers from Proxmox
- `modules/automation/z9_config_backup.py`: The store for saved configurations of devices
- `modules/rmm/z9_maintenance.py`: Maintenance windows, and the alerts they mute
- `modules/map/z9_saved_views.py`: Saved views of the map
- `modules/core/z9_guest_links.py`: Guest links: somebody opens the map without signing in, to look only
- `modules/map/z9_firmware_age.py`: Devices whose system no longer gets updates
- `modules/security/z9_syslog_traps.py`: Receives syslog and SNMP traps
- `modules/security/z9_rogue_mac.py`: Finds unknown devices, and two devices with one address
- `modules/map/z9_latency.py`: Response time and loss of each device over time
