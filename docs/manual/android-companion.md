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
- **Without administrator rights**: everybody with an account can pair their own phone, once 2FA is on. Accounts with single sign-on can't. Such a phone approves the sign-ins of its owner and gets the alerts about [tickets](ticket-desk.md#tell-a-person) that the owner may see. It gets no other alerts, and can't answer flows or confirm protected actions. A phone that was paired earlier need not be paired again. Its owner sees and removes only their own phones.
- **Multiple Z9 instances**: One app can hold several paired Z9 servers (for example across sites or customers). Each server is added with its own QR code, gets its own revocable device key, and every alert/approval notification is prefixed with `[Instance Name]`. Removing one instance leaves the others untouched.
- **Which alerts**: the ones you have [chosen for yourself](web-push.md#which-alerts-you-get), with the quiet hours of the *Alert Routing* card. After a break in the connection the phone gets what it missed in the last 15 minutes.
- **Four tabs**:
  - **Scan**: [devices](#scan-the-network), [Wi-Fi](#wi-fi-radar), [speed](#speed-test), [trace](#traceroute) and [wake](#wake-on-lan). It needs no server, and the app opens here until one is paired. After that it opens on *Alerts*.
  - **Alerts**: what waits for your answer is at the top, with the time that is left. Below are up to 100 alerts of all paired servers. *Acknowledge* one or all, and clear the acknowledged ones. The number of new ones is on the tab. A tap on a notification opens the app at its entry. Questions about a sign-in or a protected action expire after 2 minutes.
  - **Mobile**: the `/mobile` page of a paired server, with a choice between several. It is limited to the address of that server, has no access to files, and checks the pinned certificate on Android 10 and newer. It asks only for [your PIN](accounts.md#your-pin), if you have one and paired the phone with your account.
  - **Servers**: the paired servers and whether they are connected. Tap one for its details or to remove it.
- **Mute or set hours**: *Alerts → Mute or set hours* silences alerts, always or outside the hours you set, also over midnight. They are still saved in the list. Your own confirmations and sign-in approvals always come through.
- **App lock**: *Settings → App lock* protects the app with a PIN of 4 to 12 digits (stored as a salted hash) and/or the fingerprint or lock of the phone. It locks when the app starts, and after more than **30 seconds** in the background. After 5 wrong PINs each further try costs 30 seconds, and the list of recent apps shows no picture of the app. If biometrics are allowed, the lock of the phone itself opens the app too.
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

After a scan, *Compare* sends the list to a paired server. With several servers, the app asks which one.

- **Each device** then says *On the map* or *Not on the map*. Devices on the map get their name from there.
- **Maker and MAC address** come from the map, and from what the server itself sees in its network. The server asks nobody outside for them.
- **Add new** puts all devices on the map that it does not know, as *not approved*. Check them there, like [any new device](adding-devices.md). The audit log says who added them.
- **Is this network on the map?** Many networks use the same addresses. The server compares by itself only if the phone reaches it straight from the Wi-Fi it has scanned. Over a VPN, through a proxy or with Docker's own network it can't tell, and the app asks you. Say yes only if the map is about the place where you are.
- **Who can add devices**: only the phone of an administrator. The phone of any other account that may see the map compares and reads, with everything the map says about a device. This also goes for phones that were paired before only to approve sign-ins.
- **An account with limits** sees only the devices of its customers and sites. For everything else the app says *Not on the map, or not for your account*. The server decides this for each question, so a changed limit counts at once. See [which devices belong to an account](accounts.md#devices-of-the-map-on-a-phone).
- A device without a MAC address on the server is found by its IP address only. If that has changed, it counts as new.
- The server has to be as new as this feature.

### Scan a label

*Scan → Devices → Scan a label* reads the QR code on a printed label and opens the page of that device. After a network scan it is the QR sign beside the buttons. It needs a paired server with 6.0.4 or newer, and no sign-in in the browser. The camera opens in a small window that turns with the phone; tap beside it to close it.

- **Labels**: those for cables and racks, and the stickers from *Tools → QR & Cable Print Studio* or from the panel of a device. Old ones work too. A label of an endpoint that is only in RMM shows what RMM knows about it, if your RMM role allows it; the server has to be 6.1.0 or newer.
- **What it shows**: state, addresses, maker, model, customer and site, building, floor, room and rack, serial number, end of the warranty, notes, what each port is connected to, and the state of the endpoint. Tap a line to copy it. *Wake* works in the same network.
- **Several servers**: the app asks the one whose address is on the label. If none has it, for example because the labels were printed under another address, you choose the server, and the page reminds you to check: the same id can exist on two servers.
- **Technicians** see the devices that [their account may see](accounts.md#devices-of-the-map-on-a-phone), and the endpoint only if their RMM role allows it.
- The app never opens the address on a label. Anybody can print one.

### The page of a device

Tap a device to open its page. The list has a box to filter by address, name, kind, maker or port.

- **Icon**: the app guesses what a device is from its name, maker, model, open ports and, after a comparison, its category on the map. It knows phones, tablets, computers, laptops, servers, storage (NAS), Raspberry Pis, routers, access points, switches, printers, 3D printers, cameras, TVs and media players, speakers, game consoles, smart home devices, lamps, plugs, sensors and UPSs. Everything else gets a plain icon.
- **What it shows**: address, name, maker, model, response time and the likely system. After a comparison with the map also the MAC address, room and notes. Tap a line to copy it.
- **Rename** and **Icon** change what you see. They stay on the phone and belong to the IP address: in another network with the same addresses they show on other devices.
- **Open web**, for devices with a web page.
- **Wake** and **Add to the map** come after a comparison: the first needs the MAC address from Z9, the second is for a device that is not on the map.
- **Start Deep Scan** tries 54 TCP ports, and your own from the settings. Each port has a small square that fills when it is checked, and open ones are listed below. Tap a port with a web page to open it. The app reads the greeting of services such as SSH, FTP or a web server, and guesses the system from that and from the ping (TTL). The guess can be wrong. Leaving the page stops the scan. A new network scan forgets the results.

## Settings

The gear at the top of each tab. Each choice counts at once and stays on the phone.

- **Scan when the app opens**: the first time you see the *Scan* tab after the app has started.
- **More ports for the Deep Scan**, separated by commas.
- **Who measures** the speed, and **Allow tests with M-Lab**: see [Speed test](#speed-test).
- **Theme**: *Dark* (at first), *Light*, or *Auto*, which goes with the dark mode of the phone.
- **Language**: the app follows the phone. Choose one of 41 languages here if you want another one for this app only. Android 13 and newer show the same choice in the settings of the phone.
- **App lock**: see above.
- **Help and about**: this manual, the spelling alphabet (Alpha, Bravo, Charlie), the community on Discord, the place to report a problem, the version, the [privacy policy](https://z9.fi/privacy.html#android) and the licences.

## Speed test

*Scan → Speed* measures download, upload and latency. Choose under *Settings → Who measures*:

| | This phone, with M-Lab | Your Z9 server |
|---|---|---|
| Measures | the Wi-Fi or mobile connection of the phone | the internet line of the server, **not** the phone |
| Needs | your consent, see below | a server with 6.0.3 or newer, and a phone that an administrator has paired |
| Who gets data | M-Lab, which **publishes your public IP address**, the time and the result | Cloudflare sees the server's IP address, or your own Speedtest Tracker makes the test |
| Result is kept | by M-Lab, for an unlimited time | in the history of your server, see [WAN monitoring](wan-and-isp-monitoring.md) |

- **M-Lab is off until you agree.** The first time you press *Start speed test*, the app says what [Measurement Lab](https://www.measurementlab.net/) gets and publishes, and asks. With a paired server, *Use my Z9 server* is there too.
- **To turn it off again**, turn off *Allow tests with M-Lab* in the settings. Tests that are already published stay published; the [privacy policy of M-Lab](https://www.measurementlab.net/privacy/) says whom to ask.
- **Last 10 results**: below the numbers, to compare. An icon shows what was measured: the Wi-Fi, the mobile connection, a cable, or a server. They are kept on this phone only. *Clear* removes them.
- **Data use**: ten seconds each way. On a fast connection that is more than 1 GB.
- **M-Lab allows 40 tests a day** from one address. After that the app says so.
- **Stop** ends a test with M-Lab. A server finishes a test that it has started, and keeps the result.
- **If the chosen server is no longer paired**, the app asks you to choose again. It never switches to M-Lab by itself.

## Wi-Fi radar

*Scan → Wi-Fi* shows the Wi-Fi networks where you stand. Walk around with it to find weak spots or a quiet channel. The server has [a radar too](wifi-presence-and-cameras.md), but hears only what the server and your access points hear.

- **Graph**: one curve for each network. The higher, the stronger the signal; the wider, the more channels it uses. Curves that overlap disturb each other. A network has the same colour in the list. Where names would cover each other, only the stronger one is written.
- **How busy each channel is**: the signals of all networks that reach into a channel, added up. The quietest is green. On 2.4 GHz only 1, 6 and 11 are proposed, because the others overlap. On 5 GHz, 149 to 161 are proposed only if somebody near you uses them, because not every country allows them.
- **List**: name, signal, channel, width and the address of the access point.
- **2.4, 5 and 6 GHz**: 6 GHz only shows networks if your phone has it.
- **Every 30 seconds** it listens anew while it is open. Android allows an app no more than four scans in two minutes.

**It asks for your location.** Android shows Wi-Fi networks only to apps that may know the precise location, and only while location is turned on. Z9 Companion does not read, store or send your location. Without the permission everything else in the app works.

## Traceroute

*Scan → Trace* shows the routers between the phone and an address, and how long each takes to answer. It works on Wi-Fi and mobile data, without a server.

- **Type a name or an IPv4 address**, such as `example.com`. With a VPN on, you see the way through the VPN.
- **The largest delay** is marked, if one stands out. That is the first place to look when a connection is slow.
- **No answer** is no fault by itself: many routers ignore a ping but still pass everything on.
- **If the address itself doesn't answer**, it may still work: some servers and firewalls ignore a ping. After ten stations in a row without an answer the app gives up, and it never looks further than 30.
- **It sends pings** to the address and to the routers on the way, and asks the DNS server of the phone for their names.

## Wake on LAN

*Scan → Wake* starts a computer that is off or asleep, by its MAC address. It needs no server and no scan before.

- **Type the MAC address** with colons, dashes, dots or nothing in between.
- **Used before** keeps the last 20, on this phone only. Tap one to name or remove it.
- **The phone has to be in the Wi-Fi of the computer.** The packet doesn't leave that network, and a guest Wi-Fi often blocks it.
- **The computer has to allow it**: turn on Wake on LAN in its BIOS and in its network card. Most need a network cable.
- **Nobody answers such a packet**, so the app can only say that it was sent.

## Storage
- Paired device metadata and SHA-256 hashes of device bearer tokens are stored in `android_companion_devices.json` inside the Z9 data directory. Plaintext bearer tokens are only returned once during pairing and are never written to disk on the server.
- On the Android phone, paired instance entries (`z9_companion_prefs`), recent alerts / mute / active hours (`z9_companion_alerts`), the salted App Lock PIN hash (`z9_companion_lock`), and names and icons of devices, scan settings, the consent to M-Lab, the last 10 speed results and the MAC addresses you have woken (`z9_scan_prefs`) are stored locally in private app preferences (`SharedPreferences`).

## Limitations & hardware testing
- **MAC addresses without a Z9 server**: Android 11+ blocks apps from reading `/proc/net/arp` and local neighbor MAC tables, so standalone scans cannot pull MAC addresses or OUI vendors directly on the phone (for Wake on LAN you type it in). Standalone scans instead identify devices via SSDP/UPnP, mDNS, NetBIOS, open ports, service banners, and ICMP TTL; tapping **Compare** fills in real MAC addresses and OUI vendors from your Z9 server.
- Because there is no third-party push relay, the phone must be able to reach your Z9 server directly (LAN or VPN), Android displays a permanent foreground-service notification, and keeping a socket open uses some battery.
- Allow the app to run without battery optimization (it offers to open the list after pairing). Otherwise Android cuts its connection while the phone lies unused, and alerts arrive late.
- Over plain HTTP nothing is encrypted, not even the key of the phone. Use HTTPS, or a VPN.
- Removing a server in the app doesn't revoke the phone in Z9. Revoke it there too.
- **Language**: alerts, questions about a sign-in and error messages come from the server, in the words of the server. The names of services and systems in a Deep Scan are in English. If a translation reads badly, [tell us](https://github.com/stsfin/lannoc/issues).
- Without your own signing key in the repository secrets, every build is signed with a new one, and Android refuses to install it over the old app: remove the app first and pair again.
- **How often a phone is asked**: at most five sign-ins in ten minutes, and only the newest one can be approved. After *Decline* or a wrong number the phone is not asked for ten minutes. The authenticator code always works.
- Turning an account off, or deleting it, unpairs its phones. When the account is turned on again, pair them again. An account that is no longer an administrator is not asked on its phone.
- Sign-in with Microsoft, Google or another provider does not work in the **Mobile** tab: use the browser of the phone for it.
- The backend pairing, SSE stream, step-up approval, 2FA sign-in approval, and revocation paths are verified with automated server tests (`tests/test_android_companion.py`, `tests/test_android_sign_in_approval.py`), and Android client logic (manifest security flags, TLS pin matching, PIN lockout, active-hours wrap-around, SSE stream framing, and QR validation) is verified by JVM unit tests in CI (`:app:testReleaseUnitTest`). Version 6.0.3 of the app has been tested on a real Android phone too: pairing, alerts, approvals with the phone lock, several servers, a wrong certificate, reconnecting over a VPN, the network scan and its comparison with the map, the Wi-Fi radar, the speed test, and the colours. The new look, the traceroute and waking by MAC address came after that and still wait for such a test.

## Program files

- `modules/automation/z9_android_companion.py`: The server side of the Android app
- `modules/automation/z9_companion_device.py`: The device behind a printed QR label, for Z9 Companion
- `modules/automation/z9_companion_scan.py`: What the network scan of Z9 Companion found, compared with the map
- `modules/automation/z9_companion_speedtest.py`: The speed test of Z9 Companion, made by this server
- `modules/automation/z9_mobile_push.py`: Alerts on the phone through ntfy, Gotify and the Android app
- `modules/map/z9_cable_labels.py`: Printable cable and rack labels: a QR code per device that opens it in the mobile view
