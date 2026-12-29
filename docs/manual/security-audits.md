# Network Security Audits

Inspect your local network for ARP spoofing, rogue DHCP servers, DNSBL listings, newly opened ports, VLAN segmentation issues, weak TLS/SSH ciphers, known firmware CVEs, and documented firewall rules. (For decoy ports, config drift, and quarantine, see [Decoy ports](decoy-ports.md), [Configuration drift](config-drift.md), and [Quarantine](quarantine.md).)

## Where it is in the UI

- *Audit* top-level tab:
  - **ARP Spoof Guard**
  - **Network Intelligence: DHCP/ARP, SNMP Traps, NetFlow & VLAN Audit** (DHCP & ARP Guard + Switch Port/VLAN Audit)
  - **BGP / ASN, DNSBL & Mailhost Blacklist Audit** (optional MXToolbox key under *Settings → Security & API*)
  - **Port-Change & New-Service Diff** (Port Baseline)
  - **VLAN Segmentation & Exposed Ports Audit**
  - **SSL/TLS & SSH Weak-Cipher Scanner** (Crypto Audit)
  - **Firmware & CVE Vulnerability Radar**
  - **Firewall Rule & VLAN Matrix**
- *Stats* top-level tab: **Public IP, ASN & DNSBL Monitor**.

## What it does

- **ARP Spoof Guard**: Reads the Z9 server's live ARP table (`arp -a` on Windows, `ip neigh`, `arp -an` or `/proc/net/arp` elsewhere, 4 s timeout) and compares IP → MAC bindings against your approved baseline (or the topology map until approved).
- **DHCP & ARP Guard**: Detects near-full DHCP pools (85%), unknown/rogue DHCP servers, and gateway MAC address changes. It looks for unknown DHCP servers only when it has a list of the allowed ones. The card has no field for that list yet, so it is set through the API (`authorized_dhcp_servers`).
- **BGP / ASN, DNSBL & Mailhost Blacklist Audit**: Checks your public IP and configured mail hosts against 3 public DNSBL zones (`zen.spamhaus.org`, `bl.spamcop.net`, `b.barracudacentral.org`) and watches for ASN/provider changes. A blocklist that does not answer is reported as unreachable, not clean.
- **Port-Change & New-Service Diff**: Compares currently open ports on topology devices against a saved baseline snapshot to surface newly opened ports.
- **VLAN Segmentation & Exposed Ports Audit**: Groups the devices by VLAN or subnet, and lists risky open ports on devices and the port forwards of the router.
- **Switch Port/VLAN Audit** (on the *Network Intelligence* card): Lists links that cross VLANs, and switch ports that have been down for more than 30 days.
- **SSL/TLS & SSH Weak-Cipher Scanner**: Probes TLS and SSH endpoints on map devices for old TLS versions, weak TLS ciphers (`RC4`, `DES`, `3DES`, `MD5`, `NULL`, `EXPORT`, `ANON`, `CBC`), and weak SSH algorithms (`diffie-hellman-group1-sha1`, `diffie-hellman-group14-sha1`, `ssh-rsa`, `ssh-dss`, `arcfour`, `3des-cbc`, `aes128-cbc`).
- **Firmware & CVE Vulnerability Radar**: Matches topology device vendor, type, firmware, and open ports against a built-in static list of 11 known CVEs.
- **Firewall Rule & VLAN Matrix**: A table of which VLANs or networks may reach which. You fill it in by hand, and can read the live rules of your firewalls to compare. See [Firewall matrix](firewall-matrix.md).

## Where the data is kept

- `settings.json` — `v42ArpBaseline` (approved ARP IP → MAC baseline).
- `dhcp_arp_guard.json` — DHCP & ARP Guard configuration and state.
- `dnsbl_audit_config.json` and `dnsbl_audit_state.json` — DNSBL configuration and results.
- `port_baseline.json` — saved open-port baseline snapshot.
- `switch_port_down_since.json` — timestamps of when switch ports first went down.
- `v45_fw_matrix.json` — manually entered Firewall Rule & VLAN Matrix entries.
- `v45_fw_matrix_live.json` — the rules last read from your firewalls.
- VLAN Audit, Crypto Audit, CVE Radar, and Stats Net Intel compute on request without separate data files.

## Permissions

- Viewing audit results requires sign-in (some routes are gated by the `audit` module switch).
- Approving the ARP baseline, saving/running DHCP/ARP or DNSBL audits, saving the port baseline, and adding/deleting Firewall Matrix entries require an administrator (an account with the right `settings:write`). No step-up confirmation is required.

## Limits and what is not supported

- **ARP Spoof Guard scope**: Sees only the Layer-2 broadcast domain visible in the Z9 server's own ARP table (not routed remote VLANs).
- **Firmware & CVE Vulnerability Radar for network devices is a static 11-CVE list**: It matches device metadata heuristically against 11 built-in CVEs. The software of RMM endpoints is checked by the [CVE scanner](cve-scanner.md), which has live feeds.
- **Firewall Matrix reads, it does not write**: *Read from Firewall* fetches the live rules of OPNsense, pfSense, UniFi and MikroTik; Z9 changes nothing on the firewall. When a firewall does not answer, its rules of the last read stay.
- **DNSBL public resolver limits**: Only 3 DNSBL zones are queried (`zen.spamhaus.org`, `bl.spamcop.net`, `b.barracudacentral.org`). Public DNS resolvers (such as `1.1.1.1` or `8.8.8.8`) are frequently rate-limited by Spamhaus ZEN.
