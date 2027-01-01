# MSP Dashboard, Enterprise Ops & Deep Control

Manage multi-customer MSP health, billing, contracts, policy folders, custom fields, internal runbooks, tickets, and advanced endpoint Deep Control actions. (For duplicate computers, see [Merging duplicate endpoints](merging-endpoints.md); for the two tabs with pages of their own, [Rules, probes and Quick Jobs](rules-probes-and-quick-jobs.md) and [Docker and Podman on endpoints](endpoint-containers.md). For basic endpoint enrollment, patching, scripts, and roles, see [Enrolling endpoints](enrolling-endpoints.md), [The endpoint list, updates and scripts](managing-endpoints.md), and [Customers, groups, schedules, log alerts and roles](rmm-customers-groups-roles.md).)

## Where it is in the UI

- *MSP* page — **MSP Command Dashboard** (per-customer health cards, **Multi-Tenant MSP Billing & Asset Seat Summary** with rates and CSV export, and **Renewals, Open Tickets & Patch Level**). It is hidden at first. Turn it on under *Settings → Customization & Modules → Default Home View*.
- *RMM → Ops & Radars* — *Maintenance Windows*, *Canary Patch Rings*, *TLS Cert Radar*, *Docker / Podman Fleet*, *WAN Speedtest & SLA*, and *Rules, Probes & Quick Jobs*.
- *RMM → Policies & PSA* — *Policy Tree*, *PSA & Invoicing*, *Customer Portal*, *Custom Fields*, *M365 & EDR*, and *Rules, Probes & Quick Jobs*.
- *RMM → Deep Control & Apps* (modal) — *File Browser*, *Registry / Config*, *App Store*, *USB Guard*, *macOS FileVault*, and *Network scan by a server* ([its own page](network-probes.md)).
- *Audit → Ask / Wiki / Storm* (**Enterprise Ops** modal) — *Ask My Network*, *Knowledge Base*, *Ticket Desk*, *Configuration Rules*, *Status Pages & Helpdesk*, *Time travel & QR labels*, and *Packet Storm & Exposure* ([packet storms](packet-storms.md)).

## What it does

- **MSP Dashboard, Billing & Contracts**:
  - Aggregates per-customer endpoint health (percentages count only endpoints that reported each metric), SLA targets, contract renewal dates, billable seats, rate cards, and monthly billing CSV exports.
- **Policies, PSA Billing & Custom Fields**:
  - **Policy Tree**: hierarchical folders inherited by assigned endpoints/customers. A folder can also [install updates at a fixed time](policy-folder-updates.md).
  - **PSA & Invoicing**: billable ticket time entries, per-endpoint contracts, and generated invoices (with *Mark as sent*).
  - **Custom Fields**: attach custom key/value fields to endpoints or customers (with encrypted secret field support), delete them after a confirmation, and interpolate them in scripts as <code>{&#123;asset.key}}</code> and <code>{&#123;customer.key}}</code>.
- **Enterprise Ops**:
  - **Knowledge Base**: articles for technicians and customers ([manual](knowledge-base.md)).
  - **Ticket Desk**: built-in tickets with the person who opened them, the person they are assigned to, and notes, all with name and [picture](my-account.md), plus optional two-way webhook sync to external PSAs (`zammad`, `jira`, `freshdesk`, `halopsa`, `servicenow`, `generic`), alert-ticket deduplication, and auto-close when an alert clears. A list shows one queue at a time: all, your own, those nobody works on, or one state. With the [sidebar](sidebar.md#tickets) it is also a page of its own. E-mails can open tickets, and the local AI can help: see [Tickets by email](tickets-by-email.md).
  - **Configuration Rules**: checks saved network device configs for required/forbidden lines and baseline diffs manually or on schedule.
- **Deep Control**:
  - **Registry / Config**: reads/writes Windows Registry values (Windows), `sysctl` keys, or files strictly under `/etc/` or `/Library/Preferences/` (Linux/macOS, rejecting `..` traversal), saving pre-change snapshots for rollback. Press *Read Current* before you change a value: without the old value there is nothing to roll back to.
  - **USB Guard**: blocks USB drives, turns off all USB ports of a server, and logs USB devices, see [USB Guard](usb-guard.md).
  - **macOS FileVault**: shows the protections of your Macs, turns on FileVault and keeps the recovery keys, see [Mac security and FileVault](mac-security-and-filevault.md).
  - **Fleet App Store**: catalog of apps deployable to one endpoint, a group, or all endpoints.

## Where the data is kept

- `runbook_wiki.json` — articles of the Knowledge Base and their encrypted passwords.
- `v57_enterprise.json` — Ticket Desk tickets and PSA webhook config (shared with status pages, standby HA, hidden tabs, and report schedules).
- `z9_psa_ext.json` — PSA time entries, contracts, invoices, custom fields, and alert-ticket dedup state.
- `config_compliance_v29.json` — configuration compliance rules and check results.
- `rmm_config_snapshots.json`, `rmm_usb_events.json`, `rmm_filevault_escrow.json`, `rmm_app_catalog.json`, `rmm_app_deployments.json` — Deep Control state.
- `rmm_patch_rings.json`, `rmm_policies.json` — patch rings and policy folders.
- `v61_billing_rates.json`, `msp_billing_history.json`, `msp_contracts.json`, `z9_phase27_ext.json` — MSP billing, contracts, and M365/EDR settings.

## Permissions

- Write actions require an administrator (an account with the right `settings:write`) plus RMM role permissions where applicable (`rmm_view` for read, `rmm_scripting` for config read, `rmm_agent_admin` for config write/rollback, USB guard, and FileVault, `rmm_updates` for software deploy).
- **Fresh Step-Up confirmation is required** for revealing wiki secrets, deploying software, reading/writing/rolling back remote config, changing USB Guard policy, turning on FileVault, and revealing FileVault recovery keys.

## Limits and what is not supported

- **Microsoft 365 & EDR** has [a page of its own](microsoft-365-and-edr.md).
- **Untested on live external PSAs**: External PSA webhook sync (Zammad, Jira, Freshdesk, HaloPSA, ServiceNow) and real endpoint Deep Control runs have been verified with synthetic data only.

## Program files

- `modules/rmm/z9_msp_dashboard.py`: MSP dashboard: numbers over all endpoints, and a card per customer
- `modules/rmm/z9_msp_contracts.py`: Customer contracts (SLA target, renewal date) and the wider MSP summary: renewals, open tickets and the patch level
- `modules/rmm/z9_fleet_scorecard.py`: The scorecard of all endpoints: updates, online now, encryption and hardware, on the page and as a printable one
- `modules/rmm/z9_policies.py`: The tree of policy folders, and what a folder inherits
- `modules/rmm/z9_registry_editor.py`: The registry of a Windows endpoint: the scripts that read and change it, and the last key that was read
- `modules/rmm/z9_rmm_config_editor.py`: Remote config editor: read and write a registry value, a sysctl key or a file under /etc, with snapshots to roll back
- `modules/rmm/z9_rmm_app_catalog.py`: App catalog: the built-in and own apps, and installing or removing one on many endpoints
- `modules/rmm/z9_rmm_intel.py`: Systems without support, and disks that will soon be full
- `modules/rmm/z9_rmm_usb_guard.py`: USB guard: block and allow USB storage on an endpoint, and the server / workstation role it depends on
- `modules/rmm/z9_rmm_filevault.py`: FileVault recovery keys and the security posture of macOS endpoints
- `modules/rmm/z9_patch_rings.py`: Updates in rings: first a few endpoints, then the rest
- `modules/rmm/z9_msp_billing.py`: MSP billing: billable seats per customer, the prices and the CSV export
- `modules/integrations/z9_m365_edr.py`: Microsoft 365 tenants and antivirus services of the customers: users, two-factor sign-in, licences and open alerts
