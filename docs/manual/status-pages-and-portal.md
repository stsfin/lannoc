# Status pages and customer portal

Share a live service status page (`/status/<slug>`) or a password-protected customer portal (`/portal/<slug>`) with customers without giving them a Z9 account. Both pages follow the visitor's browser language (`Accept-Language`) in all 41 languages.

## Where in the UI

- **Status pages**: *Audit* → **Ask / Wiki / Storm** opens the *Enterprise Ops* window → *Status Pages & Helpdesk*.
- **Customer portals**: *RMM → Policies & PSA → Customer Portal* lists every customer portal (`/portal/<slug>`), lets you create, edit, and delete portals, set passwords, and toggle new ticket submission.
- **Status page of your own network (`/status`)**: *Settings → Telemetry & Metrics → Built-in Status Page (/status) & Uptime Kuma*, and *Settings → Alerts, Backups & Reports → White-Label Public / Internal Status Page*.

## What it does

- **Status page of your own network (`/status`)**: shows the devices of your map with their state, bars for the last 30 days, the uptime in percent, and planned maintenance.
  - **It is on, and open without signing in, from the start**, also when Z9 itself asks for a sign-in. Everybody who can reach the server can read the names of your devices there. Turn off *Enable /status Page* if you don't want that.
  - With *Allow Public Access (even in Private Mode)* off, visitors must sign in, but only if Z9 itself asks for a sign-in (*Require Login Screen*).
  - You choose the devices: all, only online, only offline, only critical and core devices, or your own selection. *Max* limits how many are listed (100 if you change nothing, 500 at most).
  - IP addresses are hidden. The ⚙ on the page itself can show them. It asks an administrator to sign in, unless you are signed in to Z9 in the same browser.
  - **Uptime Kuma**: turn on *Sync Uptime Kuma*, and enter its address and the slug of one of its status pages. Its monitors then appear on `/status` and in the card *Uptime Kuma* on *Stats*. Z9 only reads that public page and needs no password.
- **Status pages (`/status/<slug>`)**: shows overall status (Operational / Partial Degradation / Service Outage), monitored endpoints, active incidents, and scheduled maintenance windows, with all headings and states translated into the visitor's language. Password-protected pages accept POST login and rate-limit wrong passwords (10 tries per 15 minutes per address).
- **Customer portal (`/portal/<slug>`)**: shows the customer's managed endpoints (Online / Offline), support tickets (with translated ticket states), invoices (with translated invoice states), and — when `allow_ticket_submit` is on — a **New Support Ticket** form that creates a ticket in Z9 (and forwards it to a configured external helpdesk). The form works for one hour after signing in; a new password ends it at once.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Status page definitions and password hashes | `v57_enterprise.json` (`status_pages`) |
| Customer portal definitions and password hashes | `customer_portals.json` |
| Tickets submitted from the portal | `v57_enterprise.json` (`tickets`) |
| Settings of `/status` | `settings.json` (`statusPage`) |
| Daily counts for the 30-day bars | `status_history.json` |

## Who can change `/status`

An administrator: an account with the right to change settings.

## What is not supported

- Choose the customer when you make a status page. Without one, the page shows the endpoints and open tickets of all customers. To change it, save the page again with the same short name.
- `/status` has no password of its own.
- Z9 does not check the certificate of Uptime Kuma.
- Custom notice text, ticket titles, and maintenance window names are displayed as entered by the admin rather than machine-translated.

## Program files

- `modules/core/z9_status_pages.py`: Status pages for customers: public or behind a password
- `modules/map/z9_status_page.py`: The settings of the public status page
- `modules/rmm/z9_customer_portal.py`: Customer portal: a page per customer with its endpoints and tickets, behind its own password
- `modules/rmm/z9_portal_access.py`: Tokens a customer opens the portal with, and what one shows: their endpoints, tickets and invoices
- `modules/core/z9_status_history.py`: Daily up/down samples per device for the /status page and Live Stats (the 30-day bars and uptime %)
