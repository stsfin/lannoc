# Android Companion App

Receive Z9 alerts, automation flow approvals, and step-up confirmations directly on an Android phone without Google Firebase (FCM), Mozilla, or Apple push relays.

## Where it lives
- **Z9 UI**: *Settings → Alerts, Backups & Reports → Mobile page & browser alerts → Android Companion app*.
- **APK & Google Play AAB**: Built by GitHub Actions (`.github/workflows/android-companion-release.yml`, targeting Android 15 / API 35) and attached to each release as `z9-companion-android.aab` (Google Play Console App Bundle) and `z9-companion-android.apk` (direct sideload), with `.sha256` checksums. Set `ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, and `ANDROID_KEY_PASSWORD` in GitHub repository secrets to sign with your persistent Play upload key.

## How it works
- **Direct persistent connection**: The Android app runs a foreground service (with a permanent low-priority status notification) that holds a Server-Sent Events (SSE) stream (`GET /api/v64/android-companion/stream`) open to each paired Z9 server over your LAN or VPN.
- **QR code pairing & certificate pinning**: Clicking **Pair Android App** in Z9 (requires a fresh step-up confirmation) generates a single-use, 5-minute QR code containing the server URL and a one-time pairing code. With a self-signed or privately issued certificate it also holds the SHA-256 fingerprint of its key, and the app refuses any other certificate at that address. A new self-signed certificate keeps its key, so phones stay paired; after importing another certificate, pair them again. A certificate that phones trust by themselves, such as one from Let's Encrypt or on a proxy in front of Z9, is not pinned: the app checks it as a browser does.
- **Multiple Z9 instances**: One app can hold several paired Z9 servers (for example across sites or customers). Each server is added with its own QR code, gets its own revocable device key, and every alert/approval notification is prefixed with `[Instance Name]`. Removing one instance leaves the others untouched.
- **Which alerts**: The same ones that go to your phone over ntfy, Gotify and Web Push: the events ticked under *Alerts*, with the same quiet hours and the same pause between repeats. After a break in the connection the phone gets what it missed in the last 15 minutes.
- **Alerts inbox, off-call mute, active hours & Mobile view tabs**: The app has three tabs — **Servers** (pair/manage multiple Z9 instances), **Alerts** (collects up to 100 recent alerts, flow approvals, and step-up confirmations across all paired servers with unread badge, a **Push Alerts: ON / MUTED (Off-Call)** toggle, an **Active Alert Hours** schedule window supporting both daytime and overnight shifts while still logging silenced alerts in the inbox and always delivering your own step-up confirmations, per-item *Acknowledge*, *Acknowledge All*, *Clear Acknowledged*, and inline *Approve* / *Decline*), and **Mobile** (embedded `/mobile` view with a server switcher for multi-instance setups).
- **App Lock (PIN & Biometrics)**: Optional app lock on the **Servers** tab protects Z9 Companion with a 4–12 digit PIN code (stored as a salted 10,000-round SHA-256 hash) and/or Android biometrics/device lock. It locks on cold start and whenever the app has been in the background for more than **30 seconds** (allowing quick app-switching while keeping servers, alerts, and `/mobile` private if the phone is lost). After 5 wrong PINs each further try costs 30 seconds, and the list of recent apps shows no picture of the app. If biometrics are allowed, the lock of the phone itself opens the app too.
- **Approvals with phone lock**: Flow approvals and step-up confirmations arrive with **Approve** and **Decline** buttons. Tapping **Approve** requires unlocking the phone (biometrics or device PIN/pattern) before the decision is sent to Z9.
- **Immediate revocation**: Revoking a device in Z9 immediately sends `event: revoked`, closes its SSE stream, and rejects further requests with `401`.

## Storage
- Paired device metadata and SHA-256 hashes of device bearer tokens are stored in `android_companion_devices.json` inside the Z9 data directory. Plaintext bearer tokens are only returned once during pairing and are never written to disk on the server.
- On the Android phone, paired instance entries (`z9_companion_prefs`), recent alerts / mute / active hours (`z9_companion_alerts`), and the salted App Lock PIN hash (`z9_companion_lock`) are stored locally in private app preferences (`SharedPreferences`).

## Limitations & hardware testing
- Because there is no third-party push relay, the phone must be able to reach your Z9 server directly (LAN or VPN), Android displays a permanent foreground-service notification, and keeping a socket open uses some battery.
- Allow the app to run without battery optimization (it offers to open the list after pairing). Otherwise Android cuts its connection while the phone lies unused, and alerts arrive late.
- Over plain HTTP nothing is encrypted, not even the key of the phone. Use HTTPS, or a VPN.
- Removing a server in the app doesn't revoke the phone in Z9. Revoke it there too.
- The app itself is in English only.
- Without your own signing key in the repository secrets, every build is signed with a new one, and Android refuses to install it over the old app: remove the app first and pair again.
- The backend pairing, SSE stream, step-up approval, and revocation paths are verified with automated tests (`tests/test_android_companion.py`). QR pairing and live test alert delivery have been verified on a real Android phone; HTTPS certificate pinning (and mismatch rejection), multiple Z9 instances, VPN reconnects, and biometric lock approval prompts on real hardware remain tracked in `docs/ROADMAP.md` under *Tests on other devices and live services*.
