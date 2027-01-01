# Z9 Android Companion — Module & File Sorting Guide

How the Android Companion app (`android-app/`) is organized after completing [docs/ANDROID-SPLIT-PLAN.md](../docs/ANDROID-SPLIT-PLAN.md).

---

## 1. Kotlin Source Layout (`android-app/app/src/main/java/fi/z9/companion/`)

One APK / Google Play AAB and one root package (`fi.z9.companion`). Manifest-declared components stay in the root package so upgrades over already-paired phones never break shortcuts, PendingIntents, or persisted preferences.

| Package / Folder | What Belongs Here | Current Files |
|---|---|---|
| `fi.z9.companion` (root) | Manifest entry points (thin coordinators) and core singletons kept at root for stable package identity. | `MainActivity.kt` (tab shell & insets), `CompanionService.kt` (foreground service lifecycle & worker map), `ApprovalConfirmActivity.kt` (biometric/2FA number-match gate), `ActionReceiver.kt` (notification Decline receiver), `BootReceiver.kt` (boot restart), `PinnedHttp.kt`, `AppLockStore.kt`, `InstanceStore.kt`, `AlertStore.kt`, `Texts.kt` (errors and texts in the language of the app, also outside windows) |
| `fi.z9.companion.pairing` | Pure-Kotlin QR pairing payload parser and validator (testable on the JVM without Android APIs). | `QrPairingParser.kt` |
| `fi.z9.companion.scan` | The scan of the local network, Wi-Fi radar, traceroute, Wake-on-LAN, and the speed test (M-Lab after consent, or a paired Z9 server). Addresses, packets, port checks, WoL magic packets, device classification, SSDP/UPnP XML parsing, deep banner parsing, the answers of M-Lab and Z9 to a speed test, and channel arithmetic are plain Kotlin tested on the JVM; only `LanScanner.kt`, `SsdpDiscovery.kt`, `DeepScanner.kt`, `DeepScans.kt`, `SpeedTest.kt`, `Traceroute.kt`, `WakeOnLan.kt`, `HostPrefsStore.kt`, `WifiRadar.kt`, and the stores in `SpeedHistory.kt` and `WakeStore.kt` need Android. Own code, no scanner library. | `ScanRange.kt`, `ScanPackets.kt`, `TcpProbe.kt`, `LanScanner.kt`, `SsdpDiscovery.kt`, `HostKind.kt`, `HostPrefsStore.kt`, `DeviceLabel.kt` (reads printed QR labels and asks a paired server), `DeepScanner.kt`, `DeepScans.kt` (runs one Deep Scan at a time and keeps the results), `TraceLogic.kt`, `Traceroute.kt`, `WakeStore.kt`, `SpeedHistory.kt`, `SpeedTest.kt` (runs one test at a time), `MlabSpeedTest.kt`, `Z9SpeedTest.kt`, `WakeOnLan.kt`, `WifiChannels.kt`, `WifiRadar.kt`, `MapCompare.kt` (asks a paired server about the devices) |
| `fi.z9.companion.security` | App Lock overlay, PIN/biometric unlock flow, `FLAG_SECURE`, and 30-second background grace timer. | `AppLockController.kt` |
| `fi.z9.companion.service` | SSE stream parsing, backoff calculation, notification channel/builder helpers, and shared approval HTTP client. | `SseParser.kt`, `NotificationHelper.kt`, `ApprovalClient.kt`, `PageSignIn.kt` (the Mobile tab needs the PIN only) |
| `fi.z9.companion.ui` | One controller per tab of `MainActivity`, the full pages above the tabs, and small drawn views. | `ServersTabController.kt`, `AlertsTabController.kt`, `MobileTabController.kt`, `ScanTabController.kt`, `SpeedTestController.kt`, `TraceTabController.kt`, `WakeTabController.kt`, `PageHost.kt` (the stack of full pages, and small helpers), `DevicePage.kt`, `SettingsPage.kt`, `HelpPage.kt`, `LabelPage.kt` (the device of a printed QR label), `SpellingPage.kt`, `QrPopupActivity.kt` (the QR scanner in a small window), `AppLanguage.kt` (the languages to choose from), `AppTheme.kt` (dark or light, set before a window is built), `Rows.kt`, `HostKindUi.kt`, `HostNames.kt`, `WebLink.kt`, `MlabConsent.kt` (asks before anything goes to M-Lab), `WifiRadarController.kt`, `MapCompareController.kt`, and the drawn views `ChannelGraphView.kt`, `ChannelBarsView.kt`, `AddressStripView.kt`, `PortCellsView.kt` and `MeterView.kt` |

---

## 2. Layout XML (`android-app/app/src/main/res/layout/`)

`activity_main.xml` is a thin shell containing the bottom navigation bar, the place for full pages, and `<include>` tags for each tab and overlay:

- `activity_main.xml` — tab container, bottom bar, place for full pages; `nav_item.xml` and `page_title.xml` are its parts
- `tab_servers.xml` — Servers tab (QR scan/paste, paired server list)
- `tab_alerts.xml` — Alerts tab (waiting approvals, mute and hours, alerts)
- `tab_mobile.xml` — Mobile tab (server switcher, reload button, `/mobile` WebView)
- `tab_scan.xml` — Scan tab (the row of five), with `scan_devices.xml`, `scan_radar.xml`, `scan_speed.xml`, `scan_trace.xml` and `scan_wake.xml`
- `page_device.xml` and `page_label.xml` — the page of a scanned device and of one with a printed label, both with `page_device_head.xml`; `page_rows.xml` — settings, and help and about
- `overlay_app_lock.xml` — full-screen PIN & biometric lock screen
- `item_*.xml` — one line or card of a list

---

## 3. JVM Unit Tests (`android-app/app/src/test/java/fi/z9/companion/`)

Run automatically by `.github/workflows/android-companion-release.yml` (`:app:testReleaseUnitTest`) before assembling the release APK and Play Store AAB:

- `ManifestContractTest.kt` — guards `allowBackup="false"`, manifest component names, `exported="false"` flags, `foregroundServiceType="specialUse"`, and zero Firebase/Play Services dependencies.
- `SecurityAndAlertStoreTest.kt` — tests `PinnedHttp` SPKI/cert SHA-256 matching, `AppLockStore` salted PIN hashing & 30 s monotonic lockout, and `AlertStore` daytime/overnight active-hours windows.
- `SseParserTest.kt` — tests SSE comments/pings, single & multi-line `data:`, `id:`/`event:`, stop-on-revoked, truncated streams, and backoff cap.
- `LanScanTest.kt` — tests the address range, ping, DNS and NetBIOS packets (also damaged ones), and open and refused ports.
- `HostKindTest.kt` — tests device icon classification from roles, open ports, hostnames, Z9 map categories, and local overrides.
- `DeepScannerTest.kt` — tests banner cleaning, HTTP status/Server extraction, web URL building, OS hint estimation, and the order of the ports.
- `SsdpDiscoveryTest.kt` — tests SSDP `LOCATION` extraction, UPnP XML manufacturer/model/friendly-name parsing, Google Cast port classification, and HTML `<title>` extraction.
- `MlabSpeedTestTest.kt` — tests M-Lab Locate v2 JSON parsing and NDT7 `TCPInfo` download/upload Mbps & MinRTT calculation.
- `Z9SpeedTestTest.kt` — tests how the answer of a Z9 server to a speed test is read.
- `WakeOnLanTest.kt` — tests 102-byte WoL magic packet construction the ways to write a MAC address, and the list of used ones.
- `TraceLogicTest.kt` — tests how answers to a ping are read, the way that is shown, and the largest delay.
- `TranslationsTest.kt` — tests that every language has every text with the same placeholders, and that the list of languages is the same everywhere.
- `SpeedHistoryTest.kt` — tests that ten results are kept, and how they are saved.
- `DeviceLabelTest.kt` — tests which QR codes are labels of devices, which server is asked, and how its answer is read.
- `MapMessagesTest.kt` — tests what is sent to the server for the comparison with the map, and how its answer is read.
- `WifiChannelsTest.kt` — tests bands, channels, their load, the proposed channel and the part of the band that the graph shows.
- `PageSignInTest.kt`, `QrPairingParserTest.kt` — tests valid HTTP/HTTPS pairing payloads and rejects malformed JSON, unsafe schemes (`javascript:`, `file:`), and invalid TLS pins.

---

## 4. Rules When Changing Android Code

1. **Zero outside push services.** Never add Firebase, FCM, or Google Play Services dependencies (enforced by `ManifestContractTest`).
2. **Never rename manifest components or SharedPreferences keys.** Existing paired phones must upgrade cleanly without losing servers, PINs, alert history, or active-hours schedules.
3. **Keep `ApprovalConfirmActivity` as the only Approve path.** `ActionReceiver` only accepts `decision == "deny"`; approving a flow, step-up confirmation, or 2FA sign-in must always go through biometric/device-lock confirmation.
4. **Keep pure logic JVM-testable.** Put parsers, pin checks, schedule math, and protocol framing into pure Kotlin helpers with JUnit tests in `app/src/test/`.
5. **No text in the code.** Every text that a user sees goes into `res/values/strings.xml` and, in the same commit, into the `strings.xml` of every language. Texts that need no translation have `translatable="false"`. Code without a window uses `appText()`, and errors are a `TextError`. A new language needs its folder, a line in `res/xml/locales_config.xml` and one in `AppLanguage.kt`.
6. **Keep files focused.** Aim for at most ~400 lines per Kotlin file and ~200 lines per XML layout.
