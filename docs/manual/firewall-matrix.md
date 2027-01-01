# Firewall Rule & VLAN Matrix

The Firewall Matrix lets you document intended inter-VLAN traffic rules and compare them against live rules read directly from OPNsense, pfSense, UniFi, and MikroTik RouterOS devices configured under *Settings → Hardware*.

## Where It Lives
*Audit → Firewall Rule & VLAN Matrix*.

## What It Does
- **Documented VLAN notes**: Add expected `Allow`, `Limited`, or `Block` rules between source and destination VLANs (or `ANY`), and view them as a color-coded matrix. Flags overly broad `ANY` allow rules and `Guest → LAN/Server/Mgmt` allow rules as warnings.
- **Read live rules from firewalls**: Click **Read from Firewall** to query every enabled OPNsense, pfSense, UniFi, and MikroTik RouterOS device configured in *Settings → Hardware*:
  - **OPNsense**: Reads enabled filter rules via `/api/firewall/filter/searchRule` (or `/api/firewall/filter_base/searchRule`).
  - **pfSense**: Reads enabled rules via `/api/v2/firewall/rules` (or `/api/v1/firewall/rule`).
  - **UniFi**: Resolves network IDs via `rest/networkconf` and reads enabled rules from `rest/firewallrule`.
  - **MikroTik RouterOS**: Reads enabled `forward` chain filter rules via REST (`/rest/ip/firewall/filter`) or Binary API (`/ip/firewall/filter/print`).
- **Notes vs. Live Comparison**: Switches between **Notes**, **Live Firewall**, and **Compare** views, showing:
  - **Matches**: Live firewall action matches your note.
  - **Mismatches**: Live firewall action differs from your note (for example, your note says *Block* but the firewall says *Allow*).
  - **Missing on firewall**: Documented in your notes, but no matching rule was found on the firewall.
  - **Undocumented on firewall**: Present on the firewall, but not yet documented in your notes.

## Where Data Is Stored
- `v45_fw_matrix.json` in the data folder: your documented VLAN notes.
- `v45_fw_matrix_live.json` in the data folder: last synced live rules and per-firewall sync status.

## Limitations & Notes
- Reading firewall rules is strictly read-only; Z9 never modifies firewall rules.
- Comparison matches normalized VLAN/zone names (for example, `VLAN 20`, `vlan20`, and `20`). Interface aliases or custom address groups that do not share a name with your notes will appear as undocumented/missing until named consistently.
- Tested with synthetic API responses for all four platforms; live verification against real OPNsense, pfSense, UniFi, and MikroTik hardware depends on each device's enabled REST/API plugin and permissions.

## Program files

- `modules/security/z9_firewall_matrix.py`: The firewall matrix: your VLAN notes compared against live rules read from OPNsense, pfSense, UniFi, and MikroTik RouterOS
