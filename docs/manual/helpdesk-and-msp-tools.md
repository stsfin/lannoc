# Helpdesk, IT Glue, Checkmk, Syncro and Datto

Connect Z9 to the service tools you already use: open tickets, copy device data to IT Glue, and see the devices and alarms of other systems.

## Where in the UI

- *Settings → MSP & RMM → Ticketing System Integrations (Zendesk / Jira / Zoho / Zammad)*
- *Settings → MSP & RMM → IT Glue MSP Documentation Sync*
- *Settings → MSP & RMM → Syncro MSP & Datto RMM (API v2)*, and the card *Syncro MSP & Datto RMM* on *Stats*
- *Settings → Telemetry & Metrics → Checkmk REST API v1*

## What it does

### Tickets

- **Setup**: choose the provider (Zendesk, Jira Service Management, Zoho Desk or Zammad), enter its address and token, and press *Save*. *Test Connection* uses the saved settings, so save first.
- **What the fields mean** depends on the provider:

| Provider | *Agent Email / User* | *API Token* | *Project Key / Dept / Group* |
|---|---|---|---|
| Zendesk | E-mail of the agent | API token | Not used |
| Jira | E-mail of the account | API token | Project key. Empty means `NOC` |
| Zoho Desk | Not used | OAuth token | One value, used as organization ID and as department ID |
| Zammad | E-mail of the customer | API token | Group. Empty means `Users` |

- **Auto-create on outage**: opens a ticket when the internet, a critical device or a monitored service goes down.
- **Auto-resolve on recovery**: closes that ticket when the device is back and none of its services is down. It closes only tickets that Z9 opened for an outage.
- **Deduplicate open tickets**: a ticket with the same device and subject that is still open is counted up. No second one is made.
- **Create Ticket**: opens a ticket by hand, with a subject and a description.
- **The list** shows the newest tickets. ↗ opens the ticket in the helpdesk, and ✓ closes it in both places.
- With *Enabled* off, tickets are only written to the list in Z9. If the helpdesk refuses a ticket, it stays in the list with the reason.

### IT Glue

- Choose the region, enter the API key and the organization ID, and press *Save*.
- *Preview Sync* only counts what would be sent. *Sync Now* sends every device of the map as a configuration: name, IP address, MAC address, serial number, and a note with the VLAN.
- A device that was sent before is updated. If somebody deleted it in IT Glue, it is made again.
- With *Enabled* on, the sync repeats by itself, every 5 to 1,440 minutes (60 if you change nothing).
- *Test Connection*, *Preview Sync* and *Sync Now* save the card first.

### Checkmk

- Enter the address, the site, and the name and secret of an automation user.
- The card counts hosts, hosts that are down, and critical and warning services. Below it lists up to 12 problems, the worst first.
- *Ack* marks a problem as taken care of. *1h Downtime* plans a downtime of one hour, starting now.

### Syncro and Datto RMM

- Enter the address and key of one or both. Datto needs an API key and an API secret key. Only `https` addresses are accepted.
- The card on *Stats* appears when one of them is set up. It lists the devices with customer, address and state, and up to 30 active alerts. For Datto it also shows which devices wait for a restart.
- The answers are kept for one minute. *Refresh* asks again.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Settings, tokens and keys | `settings.json` (`v48Ticketing`, `v48ItGlue`, `checkmk`, `syncroMsp`, `dattoRmm`) |
| Tickets, the newest 300 | `v48_tickets.json` |
| Which device is which entry in IT Glue | `v48_itglue_links.json` |

Tokens and keys are stored as plain text. The page never shows them again. For the ticket token and the IT Glue key you can enter a [secret reference](ssh-console-wol-and-secrets.md) instead. The other keys do not support this.

## Who can use it

- An administrator: an account with the right to change settings.
- RMM roles that are limited to some customers do not see the Syncro and Datto list.

## What is not supported

- A ticket that is closed in the helpdesk stays open in Z9.
- A ticket that the helpdesk refused is not sent again.
- Jira tickets always have the type *Incident*, so the project needs that type. The priority is not sent to Jira or Zammad.
- The token of Zoho is not renewed by Z9. Enter a new one when it expires.
- IT Glue gets everything in one organization. A device that you remove from the map stays there.
- Checkmk hosts are not put on the map, and Z9 sends no alerts about them.
- Syncro and Datto are only read. Their devices are not put on the map.
- For the tickets inside the RMM, see [Enterprise Ops](msp-hub-and-deep-control.md). For NetBox, Snipe-IT and JSM Assets, see [CMDB sync](cmdb-sync.md).

## Program files

- `modules/integrations/z9_helpdesk.py`: Tickets in an outside helpdesk: Zendesk, Jira, Zoho and Zammad
- `modules/integrations/z9_itglue.py`: IT Glue sync: devices of the map become configurations there
- `modules/integrations/checkmk_client.py`: Checkmk: states of hosts and services, acknowledging, and downtime
- `modules/integrations/rmm_client.py`: Reads devices and alerts from Syncro and Datto RMM
