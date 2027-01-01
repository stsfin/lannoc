# Checks and actions on one endpoint

What the tabs *Services*, *Security*, *Activity* and *Software* of an RMM endpoint do, and *Ops & Radars → Docker / Podman Fleet*.

## How an action runs

Every button sends a signed command. The page follows it: first *Queued*, then *Running*, then the result. Only the result changes what the page shows. If the endpoint could not do it, you see its own error message.

A command to an endpoint that is offline waits, and the command history shows until when:

| Command | Waits |
|---|---|
| Scripts, updates and other actions | 7 days |
| Restart, Safe Mode | 1 hour |
| Isolation, USB blocking, uninstalling the agent | until the endpoint is back |

After that it is not sent, and the history says so. A schedule keeps only its newest run waiting for each endpoint.

The endpoint needs **remote execution** to be on. The role needs *Scripting* for logs, services, registry, isolation, canary and containers, and *Agent admin* for local accounts.

## Checks that repeat by themselves

| Check | How often | When |
|---|---|---|
| Watched services | every 5 minutes | the endpoint, its group or its policy has services to watch |
| Watched files | every hour | after the first *FIM Check* |
| Canary file | every 5 minutes | after *Deploy Canary Files* |
| Isolation on Linux and macOS | after a restart | a restart removes the firewall rules, so Z9 sets them again |

These stay out of the command history. Only the latest failure is shown there, until the check works again.

## Services

- A watched service that stops gives one alert, which goes away when the service runs again.
- *Finished* (a Linux service that did its job) is not an alarm.
- Names with a dollar sign work, for example `MSSQL$SQLEXPRESS`. A name that cannot be a service name is refused, and the page says which one.

## Watched files

- The first check is the baseline, also for a file that is not there. Later a change, a deletion or a new file is reported once.
- The report goes away when the file is back as it was, or when you accept the change.
- Only the checksum of password files, private keys and tokens leaves the endpoint (for example `/etc/shadow`, `id_ed25519`, `*.key`, `.env`). For other files the first 16,000 characters are kept, to show what changed.

## Administrators and local accounts

- The inventory scan lists the administrators: the *Administrators* group on Windows, and `root`, the sudo groups and the sudoers files on Linux and macOS.
- The first scan is the baseline. A new administrator gives an alert until you accept it or the rights are taken away. *Accept as Baseline* accepts only the ones the page shows: one found since then stays an alert.
- *Unlock*, *Enable*, *Disable* and *Reset Password* fail with a reason when the account does not exist.

## Registry (Windows)

You can browse, add, change and delete values. Types that can be written: `String`, `ExpandString`, `DWord` and `QWord`. A number can be written as `31` or `0x1F`. Other types are shown and can be deleted.

## Isolating an endpoint

*Isolate Host Now* closes the firewall in both directions, IPv4 and IPv6. The endpoint reaches only the Z9 servers in its agent's own settings, the DNS servers it uses, and DHCP (also for IPv6) to keep its addresses.

- If it cannot reach Z9 afterwards, the script puts the network back and the page says that the isolation failed.
- *Restore Network* brings back the earlier firewall settings.
- Windows uses its own firewall, Linux `nftables` or else `iptables`, and macOS `pf`.
- A Windows computer whose firewall is set by group policy cannot be isolated; the page says so.

## Containers

- *Look for containers* lists the Docker or Podman containers of the chosen endpoint.
- Endpoints that were not looked at show the running containers of their last check-in.
- *Pull & Update* fetches the image and replaces the container when it was made with Docker Compose. Other containers are not replaced, because their settings would be lost; the page says so.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Services, watched files and their baseline, alerts, BitLocker recovery keys | `rmm_agents.json` |
| macOS FileVault recovery keys and posture | `rmm_filevault_escrow.json` |
| Articles of the Knowledge Base and their passwords | `runbook_wiki.json` |
| Encryption key for recovery keys and runbook secrets | `.z9_secrets.key` (legacy plaintext entries are encrypted automatically on startup) |
| Logs, administrators' baseline, containers | `rmm_fleet_ops.json`, until the endpoint is deleted |
| Isolation, canary, *What changed* | `z9_security_ops.json` |

## Not tested

The macOS scripts have not been run on a real Mac.

## Program files

- `modules/rmm/z9_rmm_services.py`: Services and scheduled tasks of endpoints, and the alert when a watched service stops
- `modules/rmm/z9_rmm_processes.py`: The processes of an endpoint: listing them, ending one, and starting or stopping a service
- `modules/rmm/z9_rmm_file_integrity.py`: File integrity checks of RMM endpoints: the script that hashes the watched files, and the report
- `modules/rmm/z9_local_admins.py`: Who is an administrator on an endpoint, new ones since the accepted list, and the scripts that change a local account
- `modules/rmm/z9_endpoint_logs.py`: The event log or journal of an endpoint: the script that reads it, the lines it sent last, and an explanation of one
- `modules/rmm/z9_rmm_inventory.py`: What is installed on an endpoint, its disks and encryption: the scans, removing an app, and the recovery key
- `modules/rmm/z9_rmm_endpoint_checks.py`: The checks that repeat by themselves on endpoints with remote execution on
- `modules/security/z9_host_isolation.py`: The firewall scripts behind *Isolate host* and *Restore network*
- `modules/rmm/z9_rmm_power.py`: Restarting an endpoint, Safe Mode, waking a device through an endpoint (Wake-on-LAN), and blinking the lights of one
- `modules/security/z9_security_ops.py`: Ransomware canary, which endpoints are isolated, and the "What changed?" history of a device
- `modules/rmm/z9_endpoint_snapshots.py`: The last log lines, containers and accepted administrators of each endpoint
