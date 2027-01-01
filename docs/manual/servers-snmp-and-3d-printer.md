# Server hardware, Windows hosts, SNMP and the 3D printer

Read the health of servers and other devices, and show it on the map.

## Where in the UI

- *Settings → Telemetry & Metrics → SNMP Health & Custom Queries*
- *Settings → Servers, NAS & Homelab → HP iLO RESTful API (Redfish)*
- *Settings → Servers, NAS & Homelab → Windows Server Hosts (SSH)*
- *Settings → Servers, NAS & Homelab → PrusaLink 3D Printer*
- The readings are in the side panel of the device on *Map*. The printer also has a card on *Stats*.

## What it does

### SNMP

- Turn on *Enable SNMP Health Polling*, enter the read-only community of your devices, and choose version v2c or v1.
- *Poll All Devices Now* asks the devices. With *Auto-poll SNMP devices during status scans*, every status scan does it too.
- The side panel then shows the name, description and uptime of the device, and how many of its ports are up.
- **Your own values**: choose a device, enter a label, an OID and a unit, and press *+ Add Query*. ▶ tests it. Then press *Save SNMP Settings*. Up to 64 values are possible. One query can have an address or community of its own.
- Z9 asks devices that have a query or that have given SNMP readings before.

### HP iLO and Dell iDRAC

- Enter the address, user and password of the management port. *Test iLO* tries it, and *Sync iLO Now* reads it. Dell iDRAC works in the same card.
- Z9 reads the model, serial number, firmware, health, power state, processors, memory, temperatures, fans and watts.
- The server is found on the map by its serial number, address or name. If it is not there, you can add it.
- A server that is switched off is shown as offline, even if its management port answers.
- *Auto-sync during status scans* repeats this by itself.
- *Verify HTTPS SSL Certificate* is off at first, because most management ports have a certificate of their own making.

### Windows

- Enter the address, user and password. With port 22, Z9 signs in over SSH and reads the load with PowerShell. *Windows Setup Guide* shows how to turn on the SSH server of Windows.
- With port 9182, Z9 reads the program *windows_exporter* on that computer. No password is needed.
- *Add Extra Server* adds more computers, up to 16, each with its own sign-in.
- *Fetch Metrics* in the side panel reads the computer: processor, memory and drives, and the temperature if Windows gives it.
- After that, *Reboot* and *Shutdown* appear below the readings. They ask first, and need the SSH sign-in.
- The password is sent only to the computers on this card.

### 3D printer

- Enter the address of the printer and its PrusaLink key. *Test PrusaLink* tries it.
- You see the state, temperatures, speed, and the progress and time left of the print.
- *Pause*, *Resume* and *Stop* control the print. *Stop* asks first.
- *Files* shows what is stored on the printer. ▶ prints a file after a question. *Upload G-Code* takes files of up to 11 MB (`.gcode`, `.bgcode` or `.gco`). With *Auto-print* on, the print starts right after the upload.

## Where it is kept

| What | Where |
|---|---|
| Settings of SNMP and iLO, with community and password | `settings.json` (`snmp`, `ilo`) |
| Settings of Windows and the printer, with password and key | `settings.json` (`integrations`) |
| The newest readings | With the device, in `topology.json` |

Passwords, keys and the community are stored as plain text, and the page never shows them again. For the key of the printer you can enter a [secret reference](ssh-console-wol-and-secrets.md) instead.

## Who can use it

Everyone who sees the map sees the readings. Settings, tests, syncs, restarts and the buttons of the printer are for an administrator, or an account with the rights for them.

## What is not supported

- SNMP version 3.
- SNMP values have no history and send no alerts.
- One iLO or iDRAC server, and one printer.
- iLO and iDRAC are only read. The card can't switch the server on or off.
- For switches and routers, see [Network devices](network-devices.md). For messages that devices send by themselves, see [SNMP traps](snmp-traps.md). For OID checks in the RMM, see [Rules, probes and Quick Jobs](rules-probes-and-quick-jobs.md).

## Program files

- `modules/integrations/ilo_client.py`: Reads HPE servers over iLO
- `modules/integrations/z9_windows_metrics.py`: The load of a Windows computer: PowerShell over SSH, windows_exporter (port 9182) or LibreHardwareMonitor
- `modules/integrations/z9_node_exporter.py`: The load of a Linux computer from Prometheus Node Exporter (port 9100)
- `modules/integrations/snmp_client.py`: Asks devices over SNMP v1 and v2c
- `modules/integrations/z9_snmp_bandwidth.py`: Traffic and errors of network ports over SNMP
- `modules/iot/z9_prusa.py`: A 3D printer with PrusaLink: its card, and its state for the map
- `modules/integrations/z9_integration_settings.py`: What Settings say about PrusaLink, TrueNAS and Windows: switched on or not, which device on the map it is, and the sign-ins
- `modules/integrations/z9_integration_test.py`: The test button of PrusaLink, TrueNAS and Windows in Settings
