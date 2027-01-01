# Mobile Page (`/mobile`)

A lightweight, phone-sized web view of Z9 Control Center designed for adding to a phone's home screen (PWA) or embedding inside the Android Companion app's **Mobile** tab.

## Where it lives
- **Address**: `/mobile` (or `/mobile.html`), linked from *Settings → Alerts, Backups & Reports → Mobile page & browser alerts → Open Mobile View*.
- **Header controls**: **Sign in / Account / Admin** button, **Refresh** (`↻`), and **Desktop** (`/`).

## What it does today
- **Overview tab**:
  - Live KPI tiles (*Online*, *Offline*, *Unknown*, *Agents online*) — tapping a tile jumps straight to the matching list.
  - **Check now** triggers a quick reachability scan (`/api/quick-scan`).
  - **Needs attention** lists urgent items ordered by priority: [packet storms](packet-storms.md) awaiting isolation approval (*Approve isolation* notes your approval; the port is shut on the computer page or on the switch), offline infrastructure devices, critical or SLA-breached tickets, and online RMM endpoints with active issues.
  - **Recent changes** shows recent online/offline, WAN, and new-device events (tapping a device opens it on the *Devices* tab).
  - **Automation flows** lets you trigger enabled flows on demand (with a confirmation prompt).
- **Devices tab & Subnet calculator**:
  - Searchable device list with *Offline first*, *Infrastructure*, and *All A–Z* filters (shows up to 80 matches at a time).
  - Tapping a device expands its IP, MAC, vendor, room, type, and last-seen time, with one-tap **Wake (WoL)** (when offline and a MAC is known) and **Ticket** (pre-fills a new ticket for that device).
  - Opening `/mobile?device=<id, IP, or MAC>` (used by printed rack and cable QR labels) jumps straight to that device and expands its details.
  - **Subnet calculator**: parses IPv4 `/prefix` or subnet mask (e.g. `10.0.4.17/22` or `10.0.4.17 255.255.252.0`), shows network, mask, wildcard, host range, broadcast, usable host count, how many known map devices fall in that subnet, and up to 5 currently unused addresses.
- **Fleet tab**:
  - Searchable list of enrolled RMM endpoints sorted by issue count, showing online status, IP or last-seen time, OS/customer/site, CPU/RAM/disk usage, antivirus, BitLocker/encryption, pending security updates, and reboot flags.
- **Tickets & Alerts tab**:
  - Create a new *Incident* or *Change request* ticket with priority and description.
  - Lists up to 20 open tickets with SLA-breach / priority badges.
  - **Alerts** shows the 8 most recent mobile alert inbox entries, shows browser notifications while the page is open (once permission is granted), and provides a **Send test** button.
  - **QR labels** links to printable rack, switch, and cable QR labels (`/api/v60/cable-qr-labels`).
- **Signing in & security**:
  - With your username, password and 2FA code (`/api/v34/business/login`), with [your PIN](accounts.md#your-pin) in a browser that knows you, with *Sign in with your phone and PIN* when Z9 offers it (inside Z9 Companion the PIN is enough), or with single sign-on (`/api/v35/oidc/login?next=/mobile`).
  - Signing out ends the session on the server (`/api/auth/lock`). The page forgets the sign-in, and clears the devices, endpoints, tickets, flows, alerts and search fields.
  - When a session has ended by itself or was revoked, the page clears them too and shows **Sign in** again. The text of a ticket you are writing stays.

## Storage
- Browser `localStorage` / `sessionStorage`:
  - `z9_lang_v1`: chosen UI language (shared with the desktop page).
  - `z9_admin_token_v1`, `z9_auth_token_v1`, `z9_auth_user_v1`: active sign-in session (shared with the desktop page, cleared on sign-out or `401`).
  - `z9_browser_alerts_seen`: last alert ID shown as a browser notification while `/mobile` is open.
- All devices, tickets, flows, and alerts are read live from the Z9 server every 20 seconds while the tab is visible.

## Limitations
- Read-only / quick-action view: editing map layout, device settings, or running Remote Desktop / Web Terminal requires the full desktop page (`/`).
- Browser notifications on `/mobile` only fire while the page is open unless Web Push (over HTTPS) or the Android Companion app is set up.

## Program files

- `modules/core/z9_quick_actions.py`: What the phone page shows and offers
- `modules/automation/z9_mobile_push.py`: Alerts on the phone through ntfy, Gotify and the Android app
- `modules/automation/z9_webpush.py`: Sends alerts to browsers that are closed
- `modules/map/z9_cable_labels.py`: Printable cable and rack labels: a QR code per device that opens it in the mobile view
