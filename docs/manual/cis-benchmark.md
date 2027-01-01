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
  - **Windows**: Enables Domain/Public/Private firewall profiles, disables SMBv1, enables RDP NLA, enables UAC, and enables **BitLocker** on the system drive only after verifying TPM readiness (`TpmPresent` and `TpmReady`), creating a 48-digit recovery password, and receiving HTTP 200 confirmation that Z9 has encrypted and escrowed the recovery key at rest (aborting before encryption if escrow fails).
  - **macOS**: Enables Application Firewall (`socketfilterfw`).
  - **Linux firewall**: Detects active SSH port(s) via `sshd -T` (defaulting to `22`) and allows them in `ufw` (or `firewalld`) **before** enabling the firewall. On a computer that runs Z9 itself, the ports of Z9 are allowed too. Other services are closed from outside until you add a rule for them.
  - **Linux SSH root login**: Checks the groups `sudo` and `wheel` to verify at least one non-root admin user exists before writing `PermitRootLogin no`, validates the configuration with `sshd -t` (rolling back if invalid), and reloads `sshd`. Refuses cleanly if no other admin user exists.
  - **Linux unattended-upgrades**: Installs and configures `unattended-upgrades` on Debian/Ubuntu.
  - Re-runs the CIS audit script immediately after remediation. The card does not refresh by itself: press **Check now** or open *Audit* again after a moment to see the new result.

## Where Data Is Stored
- Per-endpoint `cis_audit` and `cis_scanned_at` fields are stored in the RMM state store.
- Scan and remediation events are appended to the audit log.

## Limitations & Notes
- **macOS FileVault (`disk_encryption` on macOS) is never enabled unattended** because macOS needs the password of a user for it. [Mac security and FileVault](mac-security-and-filevault.md) turns it on at the next sign-in of the user.
- Windows BitLocker pre-escrow remediation and Linux firewall / SSH root login fixes have been verified with synthetic script checks; live execution on physical TPM-equipped Windows and Linux hosts has not been verified yet.

## Program files

- `modules/security/z9_cis_benchmark.py`: CIS Level 1 Benchmark & NIS2 Hardening Score
