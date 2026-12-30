# Android Companion App

Receive Z9 alerts, automation flow approvals, and step-up confirmations directly on an Android phone without Google Firebase (FCM), Mozilla, or Apple push relays.

## Where it lives
- **Pair your phone**: the menu with your name, top right → *Sign-in & security → Phone with Z9 Companion*.
- **Which alerts, and a test alert**: the same menu → *Notifications*.
- **All phones**: *Settings → Alerts, Backups & Reports → Mobile page & browser alerts*.
- **Google Play**: the app is in closed testing there, so only invited testers can install it from the store. Everybody else installs the `.apk` file of a release.
- **APK & Google Play AAB**: Built by GitHub Actions (`.github/workflows/android-companion-release.yml`, targeting Android 16 / API 36) and attached to each release as `z9-companion-android.aab` (Google Play Console App Bundle) and `z9-companion-android.apk` (direct sideload), with `.sha256` checksums. Set `ANDROID_KEYSTORE_B64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, and `ANDROID_KEY_PASSWORD` in GitHub repository secrets to sign with your persistent Play upload key.

## How it works
- **Direct persistent connection**: The Android app runs a foreground service (with a permanent low-priority status notification) that holds a Server-Sent Events (SSE) stream (`GET /api/v64/android-companion/stream`) open to each paired Z9 server over your LAN or VPN.
- **QR code pairing & certificate pinning**: Clicking **Pair Android App** in Z9 (an administrator confirms it with a fresh step-up, everybody else with their password and a 2FA code) generates a single-use, 5-minute QR code containing the server URL and a one-time pairing code. With a self-signed or privately issued certificate it also holds the SHA-256 fingerprint of its key, and the app refuses any other certificate at that address. A new self-signed certificate keeps its key, so phones stay paired; after importing another certificate, pair them again. A certificate that phones trust by themselves, such as one from Let's Encrypt or on a proxy in front of Z9, is not pinned: the app checks it as a browser does.
- **Without administrator rights**: everybody with an account can pair their own phone, once 2FA is on. Accounts with single sign-on can't. Such a phone approves the sign-ins of its owner and nothing else: it gets no alerts and can't confirm protected actions. Its owner sees and removes only their own phones.
- **Multiple Z9 instances**: One app can hold several paired Z9 servers (for example across sites or customers). Each server is added with its own QR code, gets its own revocable device key, and every alert/approval notification is prefixed with `[Instance Name]`. Removing one instance leaves the others untouched.
- **Which alerts**: the ones you have [chosen for yourself](web-push.md#which-alerts-you-get), with the quiet hours of the *Alert Routing* card. After a break in the connection the phone gets what it missed in the last 15 minutes.
- **Alerts inbox, off-call mute, active hours & Mobile view tabs**: The app has four tabs — **Scan** ([devices](#scan-the-network), [Wi-Fi radar](#wi-fi-radar) and [speed test](#speed-test); the app opens here until a server is paired, and on **Alerts** after that), **Alerts** (collects up to 100 recent alerts, flow approvals, step-up confirmations, and 2FA sign-in approvals across all paired servers with unread badge, a **Push Alerts: ON / MUTED (Off-Call)** toggle, an **Active Alert Hours** schedule window supporting both daytime and overnight shifts while still logging silenced alerts in the inbox and always delivering your own step-up confirmations and 2FA sign-in approvals, per-item *Acknowledge*, *Acknowledge All*, *Clear Acknowledged*, and inline *Approve* / *Decline*; unanswered step-up and sign-in requests expire after 2 minutes), **Mobile** (embedded `/mobile` view with a server switcher for multi-instance setups, restricted to the paired server's address with file/content access disabled and pinned TLS checks on Android 10+), and **Servers** (pair/manage multiple Z9 instances).
- **App Lock (PIN & Biometrics)**: Optional app lock on the **Servers** tab protects Z9 Companion with a 4–12 digit PIN code (stored as a salted 10,000-round SHA-256 hash) and/or Android biometrics/device lock. It locks on cold start and whenever the app has been in the background for more than **30 seconds** (allowing quick app-switching while keeping servers, alerts, and `/mobile` private if the phone is lost). After 5 wrong PINs each further try costs 30 seconds, and the list of recent apps shows no picture of the app. If biometrics are allowed, the lock of the phone itself opens the app too.
- **Approvals with phone lock**: Flow approvals and step-up confirmations arrive with **Approve** and **Decline** buttons. Tapping **Approve** requires unlocking the phone (biometrics or device PIN/pattern) before the decision is sent to Z9.
- **Sign-In Approval (2FA push with number matching)**: When 2FA is on for an account that has a paired confirming phone, signing in shows a 2-digit number in the browser and pushes *"Approve this sign-in?"* with 3 number choices to the phone. Tapping the matching number and unlocking the phone completes sign-in automatically; tapping a wrong number denies the request. Your 6-digit authenticator code and emergency codes always remain available when the phone cannot be reached.
- **Sign-in without a password**: with a [PIN for your account](accounts.md#your-pin), your username, a tap on the right number and the PIN are enough in a new browser. At most 5 questions come in 10 minutes, and none for 10 minutes after you said no. Nobody can tell from the page whether an account exists. If a question comes that you did not ask for, press *Decline*.
- **Immediate revocation**: Revoking a device in Z9 immediately sends `event: revoked`, closes its SSE stream, and rejects further requests with `401`.

## Scan the network

*Scan → Devices → Scan this network* shows the devices in the Wi-Fi the phone is in. It works without a Z9 server and without pairing.

- **What it shows**: the address, the name if the device or your router tells it, and which of 22 common ports are open, such as SSH, HTTP, SMB or RDP. Your phone and the router are marked.
- **How it looks**: it pings every address. Where nothing answers, it tries five ports, because some devices don't answer a ping. Then it looks at the ports of the devices it has found. It never signs in anywhere.
- **Names, makers and models** come from the devices themselves (mDNS, NetBIOS and UPnP) and from the DNS server of the network, if that has a private address.
- **With a VPN on**, it still looks in the Wi-Fi. A VPN that blocks everything else also blocks the scan.
- **The list stays on the phone** until you close the app, unless you compare it with your map.

What it can't do:

- **No MAC addresses by itself**, and a maker only if the device tells it: Android 11 and newer hide MAC addresses from apps. A paired server can add them, see below.
- **At most 254 addresses**: in a larger network only those around the phone.
- **IPv4 only**, and no UDP services.
- **Android 17**: the scan works without a question, because the app targets Android 16. Once it targets Android 17, it has to ask for the right to see the local network (`ACCESS_LOCAL_NETWORK`).
- Devices that answer neither a ping nor one of the five ports are missing. In a guest Wi-Fi that keeps devices apart, you see almost nothing.

Only scan networks that are yours or that you may scan. A firewall can report the scan, and so does Z9 when the scan knocks on one of its [decoy ports](decoy-ports.md).

### Compare with the map

After a scan, *Compare with the map of Z9* sends the list to a paired server. With several servers, the app asks which one.

- **Each device** then says *On the map* or *Not on the map*. Devices on the map get their name from there.
- **Maker and MAC address** come from the map, and from what the server itself sees in its network. The server asks nobody outside for them.
- **Add new devices to the map** puts all devices on the map that it does not know, as *not approved*. Check them there, like [any new device](adding-devices.md). The audit log says who added them.
- **Is this network on the map?** Many networks use the same addresses. The server compares by itself only if the phone reaches it straight from the Wi-Fi it has scanned. Over a VPN, through a proxy or with Docker's own network it can't tell, and the app asks you. Say yes only if the map is about the place where you are.
- It needs a phone that an administrator has paired. A phone that only approves sign-ins can't do it.
- A device without a MAC address on the server is found by its IP address only. If that has changed, it counts as new.
- The server has to be as new as this feature.

### The card of a device

Tap a device to open its card. The list has a box to filter by address, name, maker or port, and an icon and the response time for each device.

- **What it shows**: address, name, maker, model and response time. After a comparison with the map also the MAC address, room and notes. Hold a line to copy it.
- **Your own name and icon**: tap the name or the icon. They stay on the phone and belong to the IP address: in another network with the same addresses they show on other devices.
- **Open in browser**, for devices with a web page.
- **Wake on LAN** and **Add to Z9 map** come after a comparison: the first needs the MAC address from Z9, the second is for a device that is not on the map.
- **Start Deep Scan** tries 54 TCP ports, and your own from the settings. It reads the greeting of services such as SSH, FTP or a web server, and guesses the operating system from that and from the ping (TTL). The guess can be wrong. Closing the card stops the scan. A new network scan forgets the results.

### Settings of the scan and the app

*Scan → ⚙*. All of these choices stay on the phone.

- **Auto-scan when Scan tab opens**: the first time after the app has started.
- **Custom Deep Scan ports**, separated by commas.
- **Speed test**: who makes it, and whether [M-Lab is allowed](#speed-test).
- **App Theme**: *Dark* (at first), *Light*, or *Auto (follow phone)*, which goes with the dark mode of the phone.
- **Privacy policy**: opens [the policy](https://z9.fi/privacy.html#android) in the browser of the phone.

## Speed test

*Scan → Speed test* measures download, upload and latency. Choose under *Scan → ⚙* who measures:

| | This phone, with M-Lab | Your Z9 server |
|---|---|---|
| Measures | the Wi-Fi or mobile connection of the phone | the internet line of the server, **not** the phone |
| Needs | your consent, see below | a server with 6.0.3 or newer, and a phone that an administrator has paired |
| Who gets data | M-Lab, which **publishes your public IP address**, the time and the result | Cloudflare sees the server's IP address, or your own Speedtest Tracker makes the test |
| Result is kept | by M-Lab, for an unlimited time | in the history of your server, see [WAN monitoring](wan-and-isp-monitoring.md) |

- **M-Lab is off until you agree.** The first time you press *Start Speed Test*, the app says what [Measurement Lab](https://www.measurementlab.net/) gets and publishes, and asks. With a paired server, *Use my Z9 server* is there too.
- **To turn it off again**, untick *Allow tests with M-Lab* under *Scan → ⚙*. Tests that are already published stay published; the [privacy policy of M-Lab](https://www.measurementlab.net/privacy/) says whom to ask.
- **Data use**: ten seconds each way. On a fast connection that is more than 1 GB.
- **M-Lab allows 40 tests a day** from one address. After that the app says so.
- **Stop** ends a test with M-Lab. A server finishes a test that it has started, and keeps the result.
- **If the chosen server is no longer paired**, the app asks you to choose again. It never switches to M-Lab by itself.

## Wi-Fi radar

*Scan → Wi-Fi radar* shows the Wi-Fi networks where you stand. Walk around with it to find weak spots or a quiet channel. The server has [a radar too](wifi-presence-and-cameras.md), but hears only what the server and your access points hear.

- **Graph**: one curve for each network. The higher, the stronger the signal; the wider, the more channels it uses. Curves that overlap disturb each other. A network has the same colour in the list. Where names would cover each other, only the stronger one is written.
- **How busy each channel is**: the signals of all networks that reach into a channel, added up. The quietest is green. On 2.4 GHz only 1, 6 and 11 are proposed, because the others overlap. On 5 GHz, 149 to 161 are proposed only if somebody near you uses them, because not every country allows them.
- **List**: name, signal, channel, width and the address of the access point.
- **2.4, 5 and 6 GHz**: 6 GHz only shows networks if your phone has it.
- **Every 30 seconds** it listens anew while it is open. Android allows an app no more than four scans in two minutes.

**It asks for your location.** Android shows Wi-Fi networks only to apps that may know the precise location, and only while location is turned on. Z9 Companion does not read, store or send your location. Without the permission everything else in the app works.


## Storage
- Paired device metadata and SHA-256 hashes of device bearer tokens are stored in `android_companion_devices.json` inside the Z9 data directory. Plaintext bearer tokens are only returned once during pairing and are never written to disk on the server.
- On the Android phone, paired instance entries (`z9_companion_prefs`), recent alerts / mute / active hours (`z9_companion_alerts`), the salted App Lock PIN hash (`z9_companion_lock`), and offline per-device icon/name overrides, scan settings and the consent to M-Lab (`z9_scan_prefs`) are stored locally in private app preferences (`SharedPreferences`).

## Limitations & hardware testing
- **MAC addresses without a Z9 server**: Android 11+ blocks apps from reading `/proc/net/arp` and local neighbor MAC tables, so standalone scans cannot pull MAC addresses or OUI vendors directly on the phone (and Wake-on-LAN requires a known MAC). Standalone scans instead identify devices via SSDP/UPnP, mDNS, NetBIOS, open ports, service banners, and ICMP TTL; tapping **Compare with the map of Z9** fills in real MAC addresses and OUI vendors from your Z9 server.
- Because there is no third-party push relay, the phone must be able to reach your Z9 server directly (LAN or VPN), Android displays a permanent foreground-service notification, and keeping a socket open uses some battery.
- Allow the app to run without battery optimization (it offers to open the list after pairing). Otherwise Android cuts its connection while the phone lies unused, and alerts arrive late.
- Over plain HTTP nothing is encrypted, not even the key of the phone. Use HTTPS, or a VPN.
- Removing a server in the app doesn't revoke the phone in Z9. Revoke it there too.
- The app itself is in English only.
- Without your own signing key in the repository secrets, every build is signed with a new one, and Android refuses to install it over the old app: remove the app first and pair again.
- **How often a phone is asked**: at most five sign-ins in ten minutes, and only the newest one can be approved. After *Decline* or a wrong number the phone is not asked for ten minutes. The authenticator code always works.
- Turning an account off, or deleting it, unpairs its phones. When the account is turned on again, pair them again. An account that is no longer an administrator is not asked on its phone.
- Sign-in with Microsoft, Google or another provider does not work in the **Mobile** tab: use the browser of the phone for it.
- The backend pairing, SSE stream, step-up approval, 2FA sign-in approval, and revocation paths are verified with automated server tests (`tests/test_android_companion.py`, `tests/test_android_sign_in_approval.py`), and Android client logic (manifest security flags, TLS pin matching, PIN lockout, active-hours wrap-around, SSE stream framing, and QR validation) is verified by JVM unit tests in CI (`:app:testReleaseUnitTest`). Version 6.0.3 of the app has been tested on a real Android phone too: pairing, alerts, approvals with the phone lock, several servers, a wrong certificate, reconnecting over a VPN, the network scan and its comparison with the map, the Wi-Fi radar, the speed test, and the colours.
