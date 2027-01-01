# MSP Billing & Endpoint Backup State

Multi-Tenant MSP Billing counts billable seats per customer every month, calculates monthly totals using configurable unit prices, saves end-of-month snapshots, and exports UTF-8 CSV reports.

## Where It Lives
- **Billing summary, rates & CSV export**: the *MSP* page, section *Multi-Tenant MSP Billing & Asset Seat Summary*.
- **Per-endpoint backup state**: *RMM → an endpoint → Overview → Security → Backups*.

## What It Does
- **Billable categories per customer**:
  - **Servers** and **Workstations**: counted from active (non-revoked) RMM endpoints by `device_role` (or OS name containing *Server*).
  - **Network Gear**: counted from map devices of type `router`, `switch`, `firewall`, `ap`, `access_point`, `gateway`, `modem`, or `core_switch`.
  - **MDM**: counted from synced Microsoft Intune and Workspace ONE devices linked to or assigned to each customer.
  - **Backups**: counted from active RMM endpoints whose effective backup state is active.
- **Endpoint backup state detection & override**:
  - In **Auto** mode (default), Z9 checks each endpoint's reported software inventory and services for known backup agents (Veeam, Acronis, BorgBackup, Restic, Duplicati, Backblaze, Macrium Reflect, UrBackup, Kopia, Cove, Datto, Synology Active Backup, Nakivo, and Windows Server Backup). The backup service that every Windows has (`wbengine`) does not count.
  - In *RMM → an endpoint → Overview → Security*, admins with `rmm_agent_admin` can switch an endpoint between **Auto**, **Backed up**, and **Not backed up** (manual overrides take precedence over auto-detection).
- **Monthly snapshots & CSV export**: The background loop records the current month's billing snapshot hourly (up to 36 months) so past months remain viewable and exportable with their historical seat counts and prices.

## Where Data Is Stored
- `v61_billing_rates.json` in the data folder: currency and monthly unit prices (`server`, `workstation`, `network_gear`, `mdm_device`, `backup_agent`).
- `msp_billing_history.json` in the data folder: monthly billing snapshots (up to 36 months).
- Per-endpoint manual `backup_enabled` / `backup_provider` fields are stored on each agent record in the RMM state store.

## Limitations & Notes
- Automatic backup detection checks whether a known backup agent is installed or listed as a service; it does not verify backup job success or offsite retention inside third-party backup tools.
- Past-month snapshots saved before the *Backups* column was added display `0` in the *Backups* column.

## Program files

- `modules/rmm/z9_msp_billing.py`: MSP billing: billable seats per customer, the prices and the CSV export
- `modules/rmm/z9_psa_billing.py`: Working time on tickets, contracts per endpoint and the invoices made from them, and the summary for the page
- `modules/rmm/z9_msp_contracts.py`: Customer contracts (SLA target, renewal date) and the wider MSP summary: renewals, open tickets and the patch level
