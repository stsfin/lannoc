# Guest Wi-Fi & QR Posters

Rotate a guest Wi-Fi password on your router, generate offline QR posters and lobby infoscreens, and optionally print or push them to a signage server.

## Where it is in the UI

- *Tools → Daily Guest Wi-Fi & QR* — configure SSID, password style, router integration, rotation schedule, printing, and FTP/SFTP signage delivery.
- Direct links shown on the card:
  - `/api/v47/guest-wifi/poster?lang=<lang>` — printable HTML poster (41 languages).
  - `/api/v47/guest-wifi/poster.pdf?lang=<lang>` — vector A4 PDF poster.
  - `/guest-wifi/screen?lang=<lang>&theme=<dark|light>` — full-screen lobby infoscreen (auto-refreshes every 30–3600 seconds, default 300 s).
  - `/guest-wifi/qr.svg` and `/guest-wifi/qr.png` — branded poster or pure QR (`?qr_only=1`).

## What it does

- **Router-first rotation**: When a router type other than *Manual / Local QR Only* is selected, Z9 pushes the new password to the router first and reads it back (up to 15 tries, 2 s apart) to confirm. If the router rejects the change or does not confirm it, the old password stays on the card, posters, and infoscreen, and the failure is recorded.
- **Supported routers**: Manual / Local QR Only, ASUS (`asuswrt`), UniFi (`unifi`), OpenWrt (`/ubus`), TP-Link Omada, MikroTik RouterOS (REST or API `:8728`/`:8729`; refuses if the security profile is shared with another SSID), FRITZ!Box (TR-064 SOAP), Zyxel Nebula (uses saved Nebula settings), and standalone Zyxel AP (SSH CLI; refuses if the security profile is shared). If the card's router URL is blank, Z9 falls back to the first matching enabled device in *Settings → Hardware → Network devices*.
- **Password styles**: Readable (`Word-Word-123`) or Strong (14-character ASCII alphanumeric). Passwords must be 8–63 printable ASCII characters (unless security is `nopass`). Keeps the last 14 rotations in history.
- **Schedules**: Background scheduler wakes every 25 seconds. Supports `manual`, `daily` (at `HH:MM`), `weekly` (day 1–7 at `HH:MM`), or `schedule` (follows the cron / `HH:MM` delivery schedule). Missed daily/weekly rotations are caught up after a restart.
- **Offline QR & posters**: Generated locally in pure Python (ISO/IEC 18004 Byte mode, ECC-L, Versions 1–6, up to 134 UTF-8 bytes) — no external web service is called.
- **Printing & signage delivery**: Print via IPP (`:631`), raw TCP (`:9100`), Linux/macOS `lp`/`lpr`, or Windows `Start-Process -Verb Print` (`pdf`, `ps`, or `png`). Push `png`, `svg`, or `both` to a signage server over FTP, FTPS, or SFTP. Optionally notify a webhook URL on rotation.

## Where the data is kept

- `v47_guest_wifi.json` in the data folder — SSID, password, rotation schedule, history, router credentials, webhook, and delivery settings.
- Reads white-label branding and fallback router/Nebula credentials from `settings.json`.
- Router and FTP/SFTP passwords are masked on read and hidden from non-administrators.

## Permissions

- Saving settings, rotating the password, printing, and pushing to FTP/SFTP require an administrator (an account with the right `settings:write`). No step-up confirmation is required; *Rotate* asks for confirmation in the browser.
- `/guest-wifi/screen`, `/guest-wifi/qr.svg`, and `/guest-wifi/qr.png` are **public by default** (`publicInfoscreen: true`). Turning that off requires a valid session token (`X-Z9-Token` or `?token=`), otherwise those URLs return `404`.

## Limits and what is not supported

- **Tested on real routers**: ASUS and UniFi only. OpenWrt, TP-Link Omada, MikroTik RouterOS, FRITZ!Box, Zyxel Nebula, and standalone Zyxel AP have only been tested with synthetic responses (the UI shows a warning when selected).
- **Untested on real printers and signage servers**: IPP, raw 9100, CUPS, Windows printing, and FTP/FTPS/SFTP signage push have not been verified against real printers or signage servers.
- **Character limits**: The PNG poster uses an ASCII-only 5×7 bitmap font (non-ASCII letters render as spaces) with English headings. PDF and PostScript posters use Latin-1 encoding (non-Latin scripts become `?`). HTML, SVG, and the Infoscreen support full UTF-8.
- **QR size limit**: The `WIFI:...` payload is limited to 134 UTF-8 bytes.

## Program files

- `modules/map/z9_guest_wifi.py`: Guest Wi-Fi: changes the password by hand or on a schedule, on the router first, and then tells, prints and uploads it
- `modules/map/z9_guest_wifi_settings.py`: The settings of the guest Wi-Fi: reading, checking and saving them, what each role gets to see, and new passwords
- `modules/map/z9_guest_wifi_posters.py`: The posters and pictures of the guest Wi-Fi: web page, SVG, PNG, PDF, PostScript and the page for a screen in the lobby, in all languages
- `modules/map/z9_guest_wifi_delivery.py`: Printing the guest Wi-Fi poster, and sending its pictures to a signage server
- `modules/integrations/z9_guest_password.py`: Gives a guest Wi-Fi network a new password on the router itself
