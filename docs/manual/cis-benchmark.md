# CIS Level 1 Benchmark & NIS2 Hardening Score

Z9 Control Center evaluates seven CIS Level 1 security controls per enrolled endpoint, scores each endpoint and the fleet (with NIS2 grades A–D), and dispatches lockout-safe one-click remediations with Step-Up confirmation.

## Where It Lives
*Audit → CIS Level 1 & NIS2 Hardening Score*.

## What It Does
- **On-demand scan (**Scan**)**: Dispatches a read-only PowerShell (Windows) or Bash (Linux/macOS) check script (requires Step-Up confirmation) and stores the boolean results on the endpoint record.
- **Evaluated controls**:
  - **Windows**: Host Firewall (`9.1`), SMBv1 Disabled (`18.4`), RDP NLA (`18.10`), UAC Enabled (`2.3.17`), Disk Encryption / BitLocker (`18.10.9`).
  - **Linux**: Host Firewall (`9.1` via `ufw` or `firewalld`), SSH Root Login Disabled (`5.2.8`), Unattended Security Upgrades (`1.9`).
  - **macOS**: Application Firewall (`9.1`), Disk Encryption / FileVault (`18.10.9`).
- **One-click lockout-safe fixes (**Fix all safe items**)**:
  - **Windows**: Enables Domain/Public/Private firewall profiles, disables SMBv1, enables RDP NLA, and enables UAC.
  - **macOS**: Enables Application Firewall (`socketfilterfw`).
  - **Linux firewall**: Detects active SSH port(s) via `sshd -T` (defaulting to `22`) and allows them in `ufw` (or `firewalld`) **before** enabling the firewall.
  - **Linux SSH root login**: Checks `/etc/group` (`sudo` and `wheel`) to verify at least one non-root admin user exists before writing `PermitRootLogin no`, validates the configuration with `sshd -t` (rolling back if invalid), and reloads `sshd`. Refuses cleanly if no other admin user exists.
  - **Linux unattended-upgrades**: Installs and configures `unattended-upgrades` on Debian/Ubuntu.
  - Re-runs the CIS audit script immediately after remediation so the card updates automatically.

## Where Data Is Stored
- Per-endpoint `cis_audit` and `cis_scanned_at` fields are stored in the RMM state store.
- Scan and remediation events are appended to the audit log.

## Limitations & Notes
- **Disk encryption (`disk_encryption`) is never enabled unattended** to avoid locking out endpoints or losing recovery keys; it remains manual.
- Linux firewall and SSH root login fixes have been verified with synthetic script checks and `bash -n` syntax validation; live execution on physical Debian/Ubuntu/RHEL hosts has not been verified yet.
