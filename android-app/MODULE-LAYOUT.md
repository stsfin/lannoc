# Z9 Android Companion — Module & File Sorting Guide

How the Android Companion app (`android-app/`) is organized after completing [docs/ANDROID-SPLIT-PLAN.md](../docs/ANDROID-SPLIT-PLAN.md).

---

## 1. Kotlin Source Layout (`android-app/app/src/main/java/fi/z9/companion/`)

One APK / Google Play AAB and one root package (`fi.z9.companion`). Manifest-declared components stay in the root package so upgrades over already-paired phones never break shortcuts, PendingIntents, or persisted preferences.

| Package / Folder | What Belongs Here | Current Files |
|---|---|---|
| `fi.z9.companion` (root) | Manifest entry points (thin coordinators) and core singletons kept at root for stable package identity. | `MainActivity.kt` (tab shell & insets), `CompanionService.kt` (foreground service lifecycle & worker map), `ApprovalConfirmActivity.kt` (biometric/2FA number-match gate), `ActionReceiver.kt` (notification Decline receiver), `BootReceiver.kt` (boot restart), `PinnedHttp.kt`, `AppLockStore.kt`, `InstanceStore.kt`, `AlertStore.kt` |
| `fi.z9.companion.pairing` | Pure-Kotlin QR pairing payload parser and validator (testable on the JVM without Android APIs). | `QrPairingParser.kt` |
| `fi.z9.companion.scan` | The scan of the local network, Wi-Fi radar, Wake-on-LAN, and the speed test (M-Lab after consent, or a paired Z9 server). Addresses, packets, port checks, WoL magic packets, device classification, SSDP/UPnP XML parsing, deep banner parsing, the answers of M-Lab and Z9 to a speed test, and channel arithmetic are plain Kotlin tested on the JVM; only `LanScanner.kt`, `SsdpDiscovery.kt`, `DeepScanner.kt`, `SpeedTest.kt`, `WakeOnLan.kt`, `HostPrefsStore.kt`, and `WifiRadar.kt` need Android. Own code, no scanner library. | `ScanRange.kt`, `ScanPackets.kt`, `TcpProbe.kt`, `LanScanner.kt`, `SsdpDiscovery.kt`, `HostKind.kt`, `HostPrefsStore.kt`, `DeepScanner.kt`, `SpeedTest.kt` (runs one test at a time), `MlabSpeedTest.kt`, `Z9SpeedTest.kt`, `WakeOnLan.kt`, `WifiChannels.kt`, `WifiRadar.kt`, `MapCompare.kt` (asks a paired server about the devices) |
| `fi.z9.companion.security` | App Lock overlay, PIN/biometric unlock flow, `FLAG_SECURE`, and 30-second background grace timer. | `AppLockController.kt` |
| `fi.z9.companion.service` | SSE stream parsing, backoff calculation, notification channel/builder helpers, and shared approval HTTP client. | `SseParser.kt`, `NotificationHelper.kt`, `ApprovalClient.kt` |
| `fi.z9.companion.ui` | One controller per tab of `MainActivity`. | `ServersTabController.kt`, `AlertsTabController.kt`, `MobileTabController.kt`, `ScanTabController.kt`, `ScanSettingsDialog.kt`, `HostDetailDialog.kt`, `SpeedTestController.kt`, `MlabConsent.kt` (asks before anything goes to M-Lab), `WifiRadarController.kt`, `MapCompareController.kt`, and the two charts `ChannelGraphView.kt` and `ChannelBarsView.kt` |

---

## 2. Layout XML (`android-app/app/src/main/res/layout/`)

`activity_main.xml` is a thin shell (~145 lines) containing the header bar, bottom navigation bar, and `<include>` tags for each tab and overlay:

- `activity_main.xml` — top bar, tab container, bottom bar
- `tab_servers.xml` — Servers tab (QR scan/paste, App Lock button, paired server list)
- `tab_alerts.xml` — Alerts tab (off-call mute, active hours, ack/clear buttons, alert inbox)
- `tab_mobile.xml` — Mobile tab (server switcher, reload button, `/mobile` WebView)
- `tab_scan.xml` — Scan tab (scan button, status, device list, settings gear), with `scan_radar.xml` for the Wi-Fi radar and `scan_speed.xml` for the speed test
- `overlay_app_lock.xml` — full-screen PIN & biometric lock screen
- `item_instance.xml`, `item_alert.xml`, `item_host.xml`, `dialog_host_detail.xml` — reusable card and detail dialog layouts

---

## 3. JVM Unit Tests (`android-app/app/src/test/java/fi/z9/companion/`)

Run automatically by `.github/workflows/android-companion-release.yml` (`:app:testReleaseUnitTest`) before assembling the release APK and Play Store AAB:

- `ManifestContractTest.kt` — guards `allowBackup="false"`, manifest component names, `exported="false"` flags, `foregroundServiceType="specialUse"`, and zero Firebase/Play Services dependencies.
- `SecurityAndAlertStoreTest.kt` — tests `PinnedHttp` SPKI/cert SHA-256 matching, `AppLockStore` salted PIN hashing & 30 s monotonic lockout, and `AlertStore` daytime/overnight active-hours windows.
- `SseParserTest.kt` — tests SSE comments/pings, single & multi-line `data:`, `id:`/`event:`, stop-on-revoked, truncated streams, and backoff cap.
- `LanScanTest.kt` — tests the address range, ping, DNS and NetBIOS packets (also damaged ones), and open and refused ports.
- `HostKindTest.kt` — tests device icon classification from roles, open ports, hostnames, Z9 map categories, and local overrides.
- `DeepScannerTest.kt` — tests banner cleaning, HTTP status/Server extraction, web URL building, and OS hint estimation.
- `SsdpDiscoveryTest.kt` — tests SSDP `LOCATION` extraction, UPnP XML manufacturer/model/friendly-name parsing, Google Cast port classification, and HTML `<title>` extraction.
- `MlabSpeedTestTest.kt` — tests M-Lab Locate v2 JSON parsing and NDT7 `TCPInfo` download/upload Mbps & MinRTT calculation.
- `Z9SpeedTestTest.kt` — tests how the answer of a Z9 server to a speed test is read.
- `WakeOnLanTest.kt` — tests 102-byte WoL magic packet construction and invalid MAC rejection.
- `MapMessagesTest.kt` — tests what is sent to the server for the comparison with the map, and how its answer is read.
- `WifiChannelsTest.kt` — tests bands, channels, their load, the proposed channel and the part of the band that the graph shows.
- `QrPairingParserTest.kt` — tests valid HTTP/HTTPS pairing payloads and rejects malformed JSON, unsafe schemes (`javascript:`, `file:`), and invalid TLS pins.

---

## 4. Rules When Changing Android Code

1. **Zero outside push services.** Never add Firebase, FCM, or Google Play Services dependencies (enforced by `ManifestContractTest`).
2. **Never rename manifest components or SharedPreferences keys.** Existing paired phones must upgrade cleanly without losing servers, PINs, alert history, or active-hours schedules.
3. **Keep `ApprovalConfirmActivity` as the only Approve path.** `ActionReceiver` only accepts `decision == "deny"`; approving a flow, step-up confirmation, or 2FA sign-in must always go through biometric/device-lock confirmation.
4. **Keep pure logic JVM-testable.** Put parsers, pin checks, schedule math, and protocol framing into pure Kotlin helpers with JUnit tests in `app/src/test/`.
5. **Keep files focused.** Aim for at most ~400 lines per Kotlin file and ~200 lines per XML layout.
