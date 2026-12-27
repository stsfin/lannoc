# Mobile Page (`/mobile`)

A lightweight, phone-sized web view of Z9 Control Center designed for adding to a phone's home screen (PWA) or embedding inside the Android Companion app's **Mobile** tab.

## Where it lives
- **Address**: `/mobile` (or `/mobile.html`), linked from *Settings → Alerts, Backups & Reports → Mobile page & browser alerts → Open /mobile*.
- **Header controls**: **Sign in / Account / Admin** button, **Refresh** (`↻`), and **Desktop** (`/`).

## What it does today
- **Overview tab**:
  - Live KPI tiles (*Online*, *Offline*, *Unknown*, *Agents online*) — tapping a tile jumps straight to the matching list.
  - **Check now** triggers a quick reachability scan (`/api/quick-scan`).
  - **Needs attention** lists urgent items ordered by priority: packet storms awaiting isolation approval (with inline *Approve isolation*), offline infrastructure devices, critical or SLA-breached tickets, and online RMM endpoints with active issues.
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
  - Supports **Admin PIN** (`/api/auth/unlock`), **Business Mode username + password + optional 2FA TOTP** (`/api/v34/business/login`), and **OIDC / SSO** (`/api/v35/oidc/login?next=/mobile`).
  - Detects cookie-backed SSO sessions automatically via `/api/v34/business/me`.
  - Signing out calls `/api/v34/business/logout` (for accounts) or `/api/auth/lock` (for Admin PIN) with `credentials: "same-origin"`, removes stored tokens, and clears all in-memory devices, endpoints, tickets, flows, and alerts from the screen.
  - If a stored token expires or is revoked (`401`), `/mobile` clears the stale token automatically so the sign-in button resets cleanly.

## Storage
- Browser `localStorage` / `sessionStorage`:
  - `lanmap_lang_v1`: chosen UI language (shared with the desktop page).
  - `lanmap_admin_token_v1`, `lanmap_auth_token_v1`, `lanmap_auth_user_v1`: active sign-in session (shared with the desktop page, cleared on sign-out or `401`).
  - `z9_browser_alerts_seen`: last alert ID shown as a browser notification while `/mobile` is open.
- All devices, tickets, flows, and alerts are read live from the Z9 server every 20 seconds while the tab is visible.

## Limitations
- Read-only / quick-action view: editing map layout, device settings, or running Remote Desktop / Web Terminal requires the full desktop page (`/`).
- Browser notifications on `/mobile` only fire while the page is open unless Web Push (over HTTPS) or the Android Companion app is set up.
- Opening `/api/v60/cable-qr-labels` in a new tab relies on browser cookies or an unlocked server when *Require sign-in* is enabled.
