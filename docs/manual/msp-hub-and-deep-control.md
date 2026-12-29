# MSP Dashboard, Enterprise Ops & Deep Control

Manage multi-customer MSP health, billing, contracts, policy folders, custom fields, internal runbooks, tickets, and advanced endpoint Deep Control actions. (For duplicate computers, see [Merging duplicate endpoints](merging-endpoints.md); for the two tabs with pages of their own, [Rules, probes and Quick Jobs](rules-probes-and-quick-jobs.md) and [Docker and Podman on endpoints](endpoint-containers.md). For basic endpoint enrollment, patching, scripts, and roles, see [Enrolling endpoints](enrolling-endpoints.md), [The endpoint list, updates and scripts](managing-endpoints.md), and [Customers, groups, schedules, log alerts and roles](rmm-customers-groups-roles.md).)

## Where it is in the UI

- *MSP* top-level tab — **MSP Command Dashboard** (per-customer health cards, **MSP Billing** rates/CSV export, and **Contract Renewals / Tickets / Patch Level**).
- *RMM → Ops & Radars* — *Patch Rings*, *WAN Speedtest & SLA*, *TLS Cert Radar*, *Maintenance Windows*, *Docker / Podman Fleet*, and *Rules, Probes & Quick Jobs*.
- *RMM → Policies & PSA* — *Policy Folders*, *Billing / PSA*, *Custom Fields*, *Microsoft 365 & EDR*, *Customer Portals*, and *Rules, Probes & Quick Jobs*.
- *RMM → Deep Control & Apps* (modal) — *File Browser*, *Remote Config*, *USB Guard*, *macOS FileVault & Posture*, *App Store*, and *Network scan by a server* ([its own page](network-probes.md)).
- *Audit → Ask / Wiki / Storm* (**Enterprise Ops** modal) — *Ask My Network*, *Runbook Wiki*, *Ticket Desk*, *Configuration Rules*, *Status Pages & Helpdesk*, *Time travel & QR labels*, and *Packet Storm & Exposure*.

## What it does

- **MSP Dashboard, Billing & Contracts**:
  - Aggregates per-customer endpoint health (percentages count only endpoints that reported each metric), SLA targets, contract renewal dates, billable seats, rate cards, and monthly billing CSV exports.
- **Policies, PSA Billing & Custom Fields**:
  - **Policy Folders**: hierarchical folders inherited by assigned endpoints/customers. A folder can also [install updates at a fixed time](policy-folder-updates.md).
  - **PSA Billing**: billable ticket time entries, per-endpoint contracts, and generated invoices (with *Mark as sent*).
  - **Custom Fields**: attach custom key/value fields to endpoints or customers (with encrypted secret field support), delete them after a confirmation, and interpolate them in scripts as `{{asset.key}}` and `{{customer.key}}`.
- **Enterprise Ops**:
  - **Runbook Wiki**: Markdown runbooks scoped to a customer or device, with an optional encrypted secret revealed only after step-up confirmation.
  - **Ticket Desk**: built-in tickets with the person who opened them, the person they are assigned to, and notes, all with name and [picture](my-account.md), plus optional two-way webhook sync to external PSAs (`zammad`, `jira`, `freshdesk`, `halopsa`, `servicenow`, `generic`), alert-ticket deduplication, and auto-close when an alert clears. A list shows one queue at a time: all, your own, those nobody works on, or one state. With the [sidebar](sidebar.md#tickets) it is also a page of its own.
  - **Configuration Rules**: checks saved network device configs for required/forbidden lines and baseline diffs manually or on schedule.
- **Deep Control**:
  - **Remote Config Editor**: reads/writes Windows Registry values (Windows), `sysctl` keys, or files strictly under `/etc/` or `/Library/Preferences/` (Linux/macOS, rejecting `..` traversal), saving pre-change snapshots for rollback.
  - **USB Guard**: blocks or allows USB mass storage on Windows (`USBSTOR`/`UASPStor` registry services) and Linux (`/etc/modprobe.d/lannoc-usb-block.conf` + `modprobe -r`).
  - **macOS FileVault & Posture**: shows the protections of your Macs, turns on FileVault and keeps the recovery keys, see [Mac security and FileVault](mac-security-and-filevault.md).
  - **Fleet App Store**: catalog of apps deployable to one endpoint, a group, or all endpoints.

## Where the data is kept

- `runbook_wiki.json` — Runbook Wiki articles and encrypted secrets.
- `v57_enterprise.json` — Ticket Desk tickets and PSA webhook config (shared with status pages, standby HA, hidden tabs, and report schedules).
- `z9_psa_ext.json` — PSA time entries, contracts, invoices, custom fields, and alert-ticket dedup state.
- `config_compliance_v29.json` — configuration compliance rules and check results.
- `rmm_config_snapshots.json`, `rmm_usb_events.json`, `rmm_filevault_escrow.json`, `rmm_app_catalog.json`, `rmm_app_deployments.json` — Deep Control state.
- `rmm_patch_rings.json`, `rmm_policies.json` — patch rings and policy folders.
- `v61_billing_rates.json`, `msp_billing_history.json`, `msp_contracts.json`, `z9_phase27_ext.json` — MSP billing, contracts, and M365/EDR settings.

## Permissions

- Write actions require an administrator (Admin PIN or Business Mode `settings:write`) plus RMM role permissions where applicable (`rmm_view` for read, `rmm_scripting` for config read, `rmm_agent_admin` for config write/rollback, USB guard, and FileVault, `rmm_updates` for software deploy).
- **Fresh Step-Up confirmation is required** for revealing wiki secrets, deploying software, reading/writing/rolling back remote config, changing USB Guard policy, and revealing FileVault recovery keys.

## Limits and what is not supported

- **Microsoft 365 & EDR is config-only**: Settings are saved to `z9_phase27_ext.json`, but Z9 does not yet connect to or poll Microsoft 365 or EDR APIs.
- **USB Guard does not work on macOS**: Supported on Windows and Linux only. On Linux kernels where `usb-storage` is compiled in (`modules.builtin`), unloading the module is skipped.
- **Untested on live external PSAs**: External PSA webhook sync (Zammad, Jira, Freshdesk, HaloPSA, ServiceNow) and real endpoint Deep Control runs have been verified with synthetic data only.
