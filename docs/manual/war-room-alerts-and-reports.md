# War Room, Alert Routing & Scheduled Reports

Coordinate outages with shared notes and device action locks, route alerts to chat or push channels with quiet hours and persistent retries, and email scheduled PDF/XML/CSV reports with animated outage replay clips.

## Where it is in the UI

- **Live Incident War Room**: *Audit → Live Incident War Room (Multi-User)* (also shows a floating banner on *Map* whenever an incident is active or any device lock is held).
- **Webhook Alerts & Network Digest**: *Settings → Alerts, Backups & Reports → Webhook Alerts*.
- **Alert Routing & Quiet Hours**: *Settings → Alerts, Backups & Reports → Alert Routing, Quiet Hours & Native Presets*.
- **Mobile Push Notifications**: *Settings → Alerts, Backups & Reports → Mobile Push Notifications (ntfy / Gotify)*.
- **Digest Preview**: *Settings → Alerts, Backups & Reports → Speedtest, Fiber & Audit Digest Preview*.
- **Browser Alerts**: the menu with your name, top right → *Notifications*. (For background Web Push and the Android app, see [Web Push](web-push.md) and [Android Companion app](android-companion.md).)
- **Automated Reports, Report Library & Schedules**: *Settings → Alerts, Backups & Reports → Automated Reports (PDF / XML)* (includes *Report library & schedules*).
- **Mail account**: *Settings → Email*. Reports, flows and tickets send with it. See [Tickets by email](tickets-by-email.md#the-mail-account).
- **Incident Replay Clip Attachments**: *Settings → Alerts, Backups & Reports → Incident Replay Clip Attachments*.

## What it does

- **Live Incident War Room**:
  - Open an incident with a title. You become its owner; whoever clicks *Claim Ownership* takes it over. Pin notes, general or linked to a map node (the newest 60 are kept; clicking a note on the map overlay selects that device). Resolve the incident when it is over (archives to history and releases all locks).
  - **Device Action Collision Locks**: *Lock (5m)* locks a device for 5 minutes. Over the API it can be 30–1,800 seconds. Reboot/power routes return `409` unless explicitly overridden (logged to audit); automation flows and self-healing skip locked devices. Smart plugs linked to a locked device are also protected.
  - Export an active or recently resolved incident as a Markdown or printable HTML post-mortem.
- **Webhook Alerts, Alert Routing & Digest**:
  - Primary webhook supports Discord, Slack, Pushover, Telegram, Home Assistant, and Generic JSON with cooldown (1–1,440 min) and per-event toggles. *Send Digest* sends a localized summary of online/offline devices, WAN latency, unhealthy pools, and expiring certificates.
  - **Alert Routing** adds a routed channel with native presets (`slack`, `teams`, `ntfy`, `gotify`, `discord`, `generic`), overnight-capable Quiet Hours with *Bypass for critical*, and an on-disk retry queue (up to 50 items) that survives restarts for HTTP 429/5xx and network failures.
- **Mobile Push Notifications (ntfy / Gotify)**:
  - Sends alerts to the ntfy or Gotify app on your phone. For ntfy, enter the server (`https://ntfy.sh` if you change nothing), a topic, and a token if the server needs one. For Gotify, enter the address and the token of the app.
  - Everybody who knows a topic on `ntfy.sh` can read its messages. Choose a name that is hard to guess, or use a server of your own.
  - *Send Test Push* saves the card and sends a test to these two servers.
  - Which events are sent, and the quiet hours, are set on the *Alert Routing* card.
  - Phones with [Z9 Companion](android-companion.md) and [browsers](web-push.md) follow what each person has chosen, with the same quiet hours.
- **Digest Preview**:
  - *Preview Digest* shows the newest speed test, the state of the fibre line if one is set up, and how many new entries the Business Mode audit log has (up to 10, if you may read that log). It only shows them. Nothing is sent or stored.
- **Open-Page Browser Alerts**:
  - Stores the last 25 events server-side and shows those that you have [chosen](web-push.md#which-alerts-you-get) as browser `Notification` popups while a Z9 tab is open (polled every 30 s).
- **Automated Reports, Report Library & Schedules**:
  - Sends reports via SMTP, SMTPS, Gmail OAuth2, or Microsoft 365 OAuth2 (`executive`, `full`, `inventory`, `changes` as `pdf`, `xml`, or `both`).
  - **Report Library** generates on-demand HTML/CSV for the [ticket report](#the-ticket-report), 7 RMM reports (patch summary, SMART disk health, encryption, OS EOL, customer executive summary, RMM audit, 30-day terminal usage), 7 network reports/exports, and 2 browser-only reports (Health Report, Runbook Binder).
  - **Schedules**: `daily`, `weekly`, or `monthly` at a UTC hour (UI shows local equivalent), up to 12 report types and 10 recipients per schedule, optional customer filter for RMM reports and the ticket report. Failed sends retry once per hour.
- **Incident Replay Clip Attachments**:
  - Generates an 8-second looping animated SVG (`840×420`, up to 60 nodes and 200 timeline ticks covering the last 1, 6, 12, or 24 hours) and attaches it to network report emails when enabled.

## The ticket report

Choose *Ticket report* in the report library, the customer, and the last 7, 30 or 90 days. Or tick it in a schedule: each day it covers the day before, each week the last whole week from Monday, and each month the last whole month, in UTC. *Send now* uses the same period.

| Number | What is counted |
|---|---|
| Opened, Completed | Tickets that were opened, or resolved or closed, in the period |
| Open now | Tickets that are open when the report is made |
| Over their time limit | Tickets whose time limit passed in the period before they were completed, or that are still open |
| Hours until the first answer | The average for tickets by e-mail, from the customer portal and from the tray icon, as in the [overview of the ticket desk](ticket-desk.md#overview) |
| Hours until completion | The average for the tickets that were completed in the period, from when they were opened |

Below the numbers it shows how the new tickets came in, and a list of all tickets in the period. The CSV file has that list. Duplicates and spam count nowhere. The names of technicians are in the list, so look at it before you send it to a customer.

The report is in the language of the page when you open it. In an e-mail it has the language of the reports of this server. A technician who is limited to some customers gets only their tickets.

## Where the data is kept

- `v53_war_room.json` — active incident, notes, locks, engineers, history, and smart-plug lock links.
- `alert_routing_retry_queue.json` and `alerts_retry_queue.json` — routed alerts and webhook alerts waiting for retry.
- `mobile_push_v60.json` — ntfy and Gotify settings, with the tokens as plain text. After a change of the server address, enter the token again.
- `v57_enterprise.json` — `report_schedules` and `report_history` (last 50 runs).
- `settings.json` — `alerts`, `alertRouting`, `v43Push`, `mail` (the mail account, with password or sign-in), `reports` (report settings and last send status), and `multiWan` (`attachReplayClip`, `replayClipHours`).

## Permissions

- Managing War Room incidents/notes/locks, configuring/testing alerts and routing, and managing/sending reports require an administrator (an account with the right `settings:write`).
- Saving, deleting, or running report schedules also requires RMM `settings_access` for non-admin groups. Reading mail settings requires admin; non-admins do not see scheduled report recipients.
- War Room core routes are gated by the `audit` module switch. No step-up confirmation is required.

## Limits and what is not supported

- **War Room actor name**: The name is the one of your account. After signing in with an emergency code it comes from the *Engineer* input stored in browser `localStorage` (`z9_wr_actor`).
- **OS EOL report**: Uses a built-in static table of common Windows, Ubuntu, Debian, and CentOS support dates; unlisted operating systems show as `Unknown`.
- **New report schedules**: The first automated send happens in the next period after creation (use *Send now* to send immediately).
- **Replay clip in email clients**: Many email clients block inline SVG animations, so the clip is sent as an `.svg` file attachment to open in a browser; capped at 60 nodes and 24 hours.

## Program files

- `modules/automation/z9_warroom.py`: The war room: who leads an outage, notes on devices, and device locks
- `modules/automation/z9_warroom_report.py`: The post-mortem of a war room incident as a Markdown file, or as a page to print
- `modules/automation/z9_alert_routing.py`: Alert routing: one channel for alerts, with quiet hours and presets for known services
- `modules/map/z9_alert_routes.py`: The addresses of the map alerts (`/api/alerts/*`)
- `modules/map/z9_alerts.py`: Webhook alerts of Z9 Control Center: Discord, Slack, Pushover, Telegram, Home Assistant and generic JSON
- `modules/automation/z9_digest.py`: The network digest: the state of the map in numbers and names
- `modules/core/z9_scheduled_reports.py`: Reports about the endpoints and the schedules that e-mail them
- `modules/core/z9_report_mail_routes.py`: The network report, and sending it by e-mail
- `modules/rmm/z9_ticket_report.py`: The ticket desk as a report: what was opened and completed in a time, what took too long, and how the tickets came in
- `modules/automation/z9_mobile_push.py`: Alerts on the phone through ntfy, Gotify and the Android app
