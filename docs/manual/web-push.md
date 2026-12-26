# Web Push Notifications (VAPID & RFC 8291)

## Where in the UI

- *Settings → Alerts, Backups & Reports → Mobile page & browser alerts*
- `/mobile` (when installed as a PWA on a phone over HTTPS)

## What it does today

- **VAPID key pair (RFC 8292)**: On first request to `GET /api/v62/webpush/vapid-key`, Z9 generates a NIST P-256 VAPID key pair in pure Python (no external packages) and stores the private key encrypted at rest.
- **Per-user / per-device subscriptions**: Clicking **Enable Browser Alerts** on an HTTPS Z9 address (or `localhost`) subscribes the browser's `PushManager` with Z9's VAPID public key and registers the subscription via `POST /api/v62/webpush/subscribe`. Expired subscriptions that return HTTP `404` or `410` from the push service are pruned automatically.
- **Encrypted delivery (RFC 8291 `aes128gcm`)**: Outbound push notifications are encrypted end-to-end with ECDH P-256, HKDF-SHA256, and AES-128-GCM in pure Python and signed with a short-lived ES256 VAPID JWT.
- **Alert integration**: Whenever at least one Web Push subscription is saved, alerts routed through Z9's mobile push path (and **Send Test Push**) deliver to all subscribed browsers/phones in addition to any configured ntfy or Gotify server.
- **Approve / Deny from the notification**: When an automation flow reaches an approval gate, Z9 sends a Web Push notification with **Approve** and **Deny** action buttons and a short-lived HMAC-signed action token. Tapping either button sends the decision straight from `sw.js` to `POST /api/v62/webpush/action` and resumes (or denies) the flow without opening the page.

## Where data is stored

- VAPID key pair (private key encrypted with `.z9_secrets.key`): `webpush_vapid.json` in the data directory.
- Browser push subscriptions (auth secrets encrypted at rest, redacted on `GET /api/v62/webpush/subscriptions`): `webpush_subscriptions.json` in the data directory.

## Limits & untested paths

- Browsers require HTTPS (with a trusted certificate) to register a service worker and Web Push subscription on a phone; plain HTTP works only on `localhost`.
- RFC 8291 encryption/decryption is verified against the official RFC 8291 Appendix A test vector and a local mock push service; delivery through live Apple APNs / Mozilla Autopush / Google FCM push services has not yet been tested on a real phone.
