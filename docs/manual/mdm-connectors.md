# MDM Connectors (Microsoft Intune & Workspace ONE)

Z9 Control Center syncs managed Windows, macOS, iOS, and Android devices from Microsoft Intune (Graph API) and Omnissa Workspace ONE UEM, links them to enrolled RMM endpoints and customers, and includes them in per-customer MSP billing.

## Where It Lives
*Settings → MSP & RMM → Microsoft Intune & Omnissa Workspace ONE UEM* (billing totals appear under *MSP → Billing*).

## What It Does
- **Scheduled & manual sync**: Enabled connectors sync automatically every 6 hours, or immediately with **Sync Now**.
- **Automatic endpoint linking**: During each sync, Z9 matches synced MDM devices to enrolled RMM endpoints by serial number, Wi-Fi MAC address, or unambiguous hostname. When a linked endpoint belongs to a customer, the MDM device inherits that customer automatically.
- **Manual linking & customer assignment**: Each synced device row has **Linked endpoint** and **Customer** selectors so you can link or unlink an endpoint or assign standalone phones and tablets directly to a customer. Manual assignments are preserved across subsequent MDM syncs.
- **Per-customer billing & scoping**: Assigned MDM devices are counted under that customer's **MDM** column in *MSP → Billing* (and CSV export). Unassigned MDM devices remain under *No customer* and stay hidden from customer-scoped RMM roles.

## Where Data Is Stored
- `mdm_connectors.json` in the data folder: connector credentials and enable switches.
- `mdm_devices.json` in the data folder: synced MDM devices, endpoint links, and customer assignments.
- `mdm_sync_state.json` in the data folder: last sync timestamps and error state per provider.

## Limitations & Notes
- Disconnecting a connector (clearing its Tenant ID or API URL) removes that provider's synced devices from `mdm_devices.json` so they are no longer billed.
- Syncing against live Microsoft Graph and Workspace ONE endpoints is tested with synthetic API payloads; real tenant permissions (`DeviceManagementManagedDevices.Read.All` in Entra ID) are required on live deployments.

## Program files

- `modules/integrations/z9_mdm_connectors.py`: MDM connectors: the devices managed in Microsoft Intune and Omnissa Workspace ONE UEM
