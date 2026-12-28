# Android Companion split plan

How the Android Companion app (`android-app/`) gets split into files with one topic each, audited for security and reliability, and covered by unit tests on the way. The server and web UI have [MODULE-SPLIT-PLAN.md](MODULE-SPLIT-PLAN.md); the Rust and Python agents have [AGENT-SPLIT-PLAN.md](AGENT-SPLIT-PLAN.md).

Written 2026-12-27 for v5.39.1. Line counts are from that day; measure again before starting a batch.

## Progress

| Batch | Status |
|---|---|
| 1 Safety net (Gradle unit tests + CI lint/test) | Done (JUnit 4 + `ManifestContractTest` + `:app:testReleaseUnitTest` & APK/AAB size summary in CI). |
| 2 Security: TLS pinning, storage and App Lock | Done (audited all 4 stores, normalized/constant-time pin matching, added JVM unit tests). |
| 3 `CompanionService.kt` (SSE, notifications, backoff) | Done (extracted `service/SseParser.kt` & `service/NotificationHelper.kt`, fixed re-pair worker reload, added JVM tests). |
| 4 `MainActivity.kt` (tabs, pairing, alerts, mobile WebView, lock UI) | Done (split 907 lines → 160-line coordinator + 5 focused classes, hardened QR & WebView). |
| 5 `ApprovalConfirmActivity.kt` & `ActionReceiver.kt` (approvals & 2FA sign-in) | Done (extracted `service/ApprovalClient.kt`, restricted `ActionReceiver` to deny-only). |
| 6 Layout XML (`activity_main.xml`) & string resources | Done (split `activity_main.xml` 467 lines → 145-line shell + 4 `<include>` layouts, zero view-ID changes). |

## 1. Where we are

| Component | What it is for | Size |
|---|---|---|
| Kotlin source (`android-app/app/src/main/java/fi/z9/companion/`) | Direct-SSE companion app, alerts, approvals, 2FA sign-in, `/mobile` WebView | 9 files, 2,029 lines |
| Layout XML (`android-app/app/src/main/res/layout/`) | Main screen (all tabs + lock overlay) and list items | 3 files, 611 lines |
| Build & manifest (`android-app/app/`) | Gradle Kotlin DSL, permissions, exported receivers | 2 files, 117 lines |

**One Kotlin file and one layout file carry most of the app:**

| File | Lines | What is mixed in it |
|---|---|---|
| `MainActivity.kt` | 907 | Tab navigation, paired servers list, QR pairing, Alerts inbox & acknowledgement, `/mobile` WebView (with SSL pin check), App Lock PIN/biometrics gate & setup dialog, Active Hours dialog, battery optimization prompt |
| `activity_main.xml` | 467 | Top bar, 3 tab views (Servers, Alerts, Mobile), bottom navigation, and the full-screen App Lock PIN overlay in one XML file |
| `CompanionService.kt` | 390 | Foreground service lifecycle, per-instance SSE threads, reconnect backoff, notification channels, alert notifications, approval notifications, active-times suppression |
| `ApprovalConfirmActivity.kt` | 210 | Biometric / device-lock confirmation for flow approvals, step-up confirmations, and 2FA sign-in number matching |
| `AlertStore.kt` | 187 | Alert inbox persistence, mute toggle, active-times schedule evaluation |

**Nothing runs Kotlin unit tests.** `android-app/app/src/test/` does not exist, and `.github/workflows/android-companion-release.yml` only runs `:app:assembleRelease :app:bundleRelease` — it runs neither `:app:testReleaseUnitTest` nor `:app:lintRelease`. Security-critical code (`PinnedHttp.kt`, `AppLockStore.kt`, `AlertStore.kt` active-times window math, QR payload parsing) has zero automated JVM tests today.

**Server-side tests do not cover the Android code.** `tests/test_android_companion.py` and `tests/test_android_sign_in_approval.py` test the Z9 server routes (`/api/v64/android/*`, `/api/v34/business/login/approval-*`), not the Kotlin client.

## 2. Target layout of `android-app/`

One APK / AAB and one package (`fi.z9.companion`), as now. Manifest-declared classes (`MainActivity`, `CompanionService`, `ApprovalConfirmActivity`, `ActionReceiver`, `BootReceiver`) keep their exact package and class names so Android updates, launcher shortcuts, and pending intents never break on installed phones.

| Package / folder under `fi/z9/companion/` | What goes there |
|---|---|
| `fi.z9.companion` (root) | `MainActivity`, `CompanionService`, `ApprovalConfirmActivity`, `ActionReceiver`, `BootReceiver` (manifest entry points only — thin coordinators) |
| `security/` | `PinnedHttp` (TLS cert/SPKI SHA-256 pinning), `AppLockStore` (PBKDF2/SHA-256 PIN hashing, 30 s grace timer, biometric preference), `AppLockController` (lock overlay & BiometricPrompt flow) |
| `data/` | `InstanceStore` (paired servers), `AlertStore` (inbox, ack state, active-hours schedule), `QrPairingParser` (strict validation of scanned/pasted pairing JSON) |
| `service/` | `SseConnection` (single-instance SSE reader, backoff, ping/event parsing), `NotificationHelper` (channels, alert/approval/sign-in notifications, PendingIntents) |
| `ui/` | `ServersTabController` (paired list, test alert, revoke, QR pairing), `AlertsTabController` (alert list, ack, active-hours dialog), `MobileTabController` (server picker, WebView + pinned SSL handling) |
| `res/layout/` | `activity_main.xml` (shell + `<include>`), `tab_servers.xml`, `tab_alerts.xml`, `tab_mobile.xml`, `overlay_app_lock.xml`, `item_alert.xml`, `item_instance.xml` |

- Files are named by topic, never by phase or version. Aim for at most 400 lines per Kotlin file and 200 lines per XML layout.
- Keep zero Google Play Services / Firebase / FCM dependencies (direct SSE only, matching the privacy promise in [docs/manual/android-companion.md](manual/android-companion.md)).

## 3. Rules for every batch

- **Read first.** Every line of a file is read before it moves. Bugs or security flaws found are fixed in commits of their own, before the move.
- **No behaviour changes inside a move.** No SharedPreferences file name, preference key, notification channel ID, broadcast action string, or `AndroidManifest.xml` component name changes — an update over an already-paired phone must keep all paired servers, PINs, alert history, and active-hours settings intact.
- **Protocol compatibility.** The app must stay compatible with the server APIs (`/api/v64/android/pair`, `/api/v64/android/stream`, `/api/v64/android/approve`, `/api/v64/android/alerts/ack`, `/api/v34/business/login/approval-*`) on both older and newer Z9 servers.
- **Local JVM tests + CI gate.** Pure-logic code (TLS pin matching, active-hours wrap-around midnight, PIN hash/grace window, QR JSON parsing, SSE event framing) must be testable with JUnit on the JVM (`:app:testReleaseUnitTest`) without an Android emulator.
- **Tried on a real Android phone.** QR pairing, HTTPS TLS pinning (match + mismatch), foreground-service reconnect over VPN, WebView `/mobile`, App Lock 30 s grace window, and biometric approval cannot be fully verified by JVM tests alone. What was not tried on a real phone is written down.
- Every batch is noted here with what moved, what was fixed, how it was checked, and what was not tried.

## 4. The batches

- [x] *Batch 1, safety net*
  - Added JUnit 4 (`testImplementation("junit:junit:4.13.2")`) to `android-app/app/build.gradle.kts`.
  - Updated `.github/workflows/android-companion-release.yml` to run `:app:testReleaseUnitTest` before assembling the APK/AAB and report APK/AAB sizes to `$GITHUB_STEP_SUMMARY`.
  - Added `android-app/app/src/test/java/fi/z9/companion/ManifestContractTest.kt` verifying `allowBackup="false"`, manifest component names, `exported="false"` on non-launcher components, `foregroundServiceType="specialUse"`, and zero Firebase/Play Services dependencies.
  - *Not tried locally*: Gradle JVM unit tests (no local Android SDK on this Windows host — verified via GitHub Actions `Build Android Companion APK`).
- [x] *Batch 2, security: TLS pinning, storage and App Lock* (`PinnedHttp.kt`, `AppLockStore.kt`, `InstanceStore.kt`, `AlertStore.kt`)
  - Read every line of all 4 files: verified `AppLockStore` already uses a 16-byte random salt + 10,000-round SHA-256 + constant-time `MessageDigest.isEqual` + monotonic `SystemClock.elapsedRealtime()` 30 s brute-force lockout, and `InstanceStore` never logs tokens.
  - Hardened `PinnedHttp.matches()` with `normalizePin()` (strips colons/whitespace, lowercases) and constant-time `MessageDigest.isEqual` comparison.
  - Extracted pure-logic helpers (`PinnedHttp.matchesRaw`, `AppLockStore.computeWaitSeconds`, `AlertStore.isMutedAt`) and added `android-app/app/src/test/java/fi/z9/companion/SecurityAndAlertStoreTest.kt` covering SPKI/cert pinning, pin mismatch/malformed rejection, salted PIN hashing, 5-try 30 s lockout & reboot handling, and daytime/overnight active-hours windows.
  - *Not tried locally*: Gradle JVM tests (verified via GitHub Actions `Build Android Companion APK`) and physical phone HTTPS pin-mismatch test.
- [x] *Batch 3, `CompanionService.kt`* into `service/`
  - Read every line of `CompanionService.kt` (390 lines) and `BootReceiver.kt` (13 lines).
  - Fixed a bug in `syncWorkers()`: re-pairing an existing server with a new URL, token, or TLS pin now restarts its SSE worker thread instead of leaving the old worker running.
  - Extracted `service/SseParser.kt` (pure-Kotlin SSE stream reader & backoff helper) and `service/NotificationHelper.kt` (channels, service/alert/approval notifications), shrinking `CompanionService.kt` to 240 lines.
  - Updated `docs/manual/android-companion.md` to clarify that both step-up confirmations and 2FA sign-in approvals bypass off-call mute and quiet hours.
  - Added `android-app/app/src/test/java/fi/z9/companion/SseParserTest.kt` covering comments/pings, single & multi-line `data:`, `id:`/`event:`, stop-on-revoked, truncated streams, and exponential backoff cap.
  - *Not tried locally*: Gradle JVM tests (verified via GitHub Actions `Build Android Companion APK`) and live VPN reconnects on a physical Android phone.
- [x] *Batch 4, `MainActivity.kt`* into `ui/`, `pairing/` & `security/AppLockController.kt`
  - Read every line of `MainActivity.kt` (907 lines).
  - Security hardening:
    1. Added strict `http://`/`https://` URL scheme and 64-hex TLS pin validation in `pairing/QrPairingParser.kt` (with `QrPairingParserTest.kt`).
    2. Hardened `/mobile` `WebView` in `ui/MobileTabController.kt`: disabled `allowFileAccess` & `allowContentAccess`, restricted navigation to the active Z9 server's URL, and scoped `onReceivedSslError` pin matching to the active server's origin.
  - Split into `pairing/QrPairingParser.kt`, `security/AppLockController.kt`, `ui/ServersTabController.kt`, `ui/AlertsTabController.kt`, and `ui/MobileTabController.kt`, shrinking `MainActivity.kt` from 907 to 160 lines.
  - *Not tried locally*: Gradle JVM tests (verified via GitHub Actions `Build Android Companion APK`) and live QR pairing / `/mobile` WebView on a physical Android phone.
- [x] *Batch 5, `ApprovalConfirmActivity.kt` & `ActionReceiver.kt`*
  - Read every line of `ApprovalConfirmActivity.kt` (210 lines) and `ActionReceiver.kt` (43 lines).
  - Verified `android:exported="false"` on both components and strict biometric/device-credential gating on every Approve path.
  - Hardened `ActionReceiver.onReceive()` to accept `decision == "deny"` only (approvals must always go through `ApprovalConfirmActivity`).
  - Extracted shared `service/ApprovalClient.kt` deduplicating the `/api/v64/android-companion/action` POST, notification cancellation, `AlertStore.markDecision`, and `BROADCAST_ALERTS`.
- [x] *Batch 6, Layout XML*
  - Split `activity_main.xml` (467 lines) via `<include>` into `tab_servers.xml`, `tab_alerts.xml`, `tab_mobile.xml`, and `overlay_app_lock.xml` (leaving `activity_main.xml` at 145 lines) with zero view-ID changes.
  - *Not tried locally*: Gradle release build & physical Android 14/15 edge-to-edge layout check (verified via GitHub Actions `Build Android Companion APK`).

## 5. What can go wrong

- **Broken upgrade on paired phones**: renaming a `SharedPreferences` file/key or a manifest class (`MainActivity`, `CompanionService`) silently wipes paired servers or crashes existing shortcuts/PendingIntents. Never rename persisted keys or manifest components during a split.
- **WebView SSL pinning**: `onReceivedSslError` is easy to weaken accidentally during a refactor. Every change to `MobileTabController` must preserve strict SHA-256 certificate/SPKI matching against the paired instance's pin and reject mismatches.
- **Android 14/15 foreground service & edge-to-edge**: status-bar overlap (insets) and `FOREGROUND_SERVICE_DATA_SYNC` / `POST_NOTIFICATIONS` rules can only be fully verified on a physical Android 14+ phone.
- **No local Android SDK on Windows build host**: Gradle builds and unit tests run in GitHub Actions (`ubuntu-latest` with JDK 17 + Gradle 8.7). Every batch must go green in CI before moving on.

## 6. Not part of this plan

- New Android app features (iPhone app, Wear OS, Play Store listing changes, multi-language packs). Those go to [ROADMAP.md](ROADMAP.md).
- Server-side Android Companion routes (`modules/automation/z9_android_companion.py`), which are already split and tested.

## 7. Order and size

| Batch | Size |
|---|---|
| 1 Safety net | small |
| 2 Security: TLS pinning, storage and App Lock | medium |
| 3 `CompanionService.kt` | medium |
| 4 `MainActivity.kt` | large |
| 5 `ApprovalConfirmActivity.kt` & `ActionReceiver.kt` | small |
| 6 Layout XML & string resources | small to medium |

Batches 1 and 2 are worth doing even if the rest waits: they put automated JVM tests and CI checks on TLS pinning, App Lock, and active-hours logic before any code moves.
