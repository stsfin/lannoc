# Status pages and customer portal

Share a live service status page (`/status/<slug>`) or a password-protected customer portal (`/portal/<slug>`) with customers without giving them a Z9 account. Both pages follow the visitor's browser language (`Accept-Language`) in all 31 languages.

## Where in the UI

- **Status pages**: *Enterprise Ops* window → *Status Pages & Helpdesk*.
- **Customer portals**: no page yet. They are created and changed through the API: `POST /api/v60/portals/save` with `slug`, `customer_id`, `brand_name`, `password`, `enabled` and `allow_ticket_submit`.

## What it does

- **Status pages (`/status/<slug>`)**: shows overall status (Operational / Partial Degradation / Service Outage), monitored endpoints, active incidents, and scheduled maintenance windows, with all headings and states translated into the visitor's language. Password-protected pages accept POST login and rate-limit wrong passwords (10 tries per 15 minutes per address).
- **Customer portal (`/portal/<slug>`)**: shows the customer's managed endpoints (Online / Offline), support tickets (with translated ticket states), invoices (with translated invoice states), and — when `allow_ticket_submit` is on — a **New Support Ticket** form that creates a ticket in Z9 (and forwards it to a configured external helpdesk). The form works for one hour after signing in; a new password ends it at once.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Status page definitions and password hashes | `v57_enterprise.json` (`status_pages`) |
| Customer portal definitions and password hashes | `customer_portals.json` |
| Tickets submitted from the portal | `v57_enterprise.json` (`tickets`) |

## What is not supported

- Custom notice text, ticket titles, and maintenance window names are displayed as entered by the admin rather than machine-translated.
