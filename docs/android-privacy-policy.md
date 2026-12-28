# Privacy Policy — Z9 Companion (Android)

**Last updated:** 2026-12-28  
**Package ID:** `fi.z9.companion`  
**Publisher:** Z9 Control Center (`stsfin/lannoc`)

## Overview
Z9 Companion is an open-source mobile companion app for your own self-hosted **Z9 Control Center** server. Z9 Companion does **not** run any cloud backend, analytics, telemetry, crash reporting, or advertising SDKs, and does **not** collect, sell, or share any personal data with the developer or any third party.

## Data Handled by the App
All data stays strictly between your Android device and the self-hosted Z9 Control Center server(s) you explicitly pair:
- **Server connection details**: Server URL, pairing token, optional TLS certificate SHA-256 pin, and server label are stored locally on your device in app-private storage (`android:allowBackup="false"`).
- **Alerts & approvals**: Real-time alerts and step-up/sign-in approval requests are received directly from your paired Z9 server over HTTPS/HTTP Server-Sent Events (SSE) and stored locally in app-private storage.
- **Camera permission (`android.permission.CAMERA`)**: Used solely on demand when you tap **Pair Server** to scan the QR code displayed on your Z9 Control Center web interface. Camera frames are processed locally on the device and are never saved or transmitted.
- **Biometric / Device Lock (`android.permission.USE_BIOMETRIC`)**: Used solely on-device via Android's BiometricPrompt to optionally lock the app and confirm approval prompts. Biometric data never leaves the Android OS.
- **Notifications & Foreground Service (`POST_NOTIFICATIONS`, `FOREGROUND_SERVICE_SPECIAL_USE`, `RECEIVE_BOOT_COMPLETED`)**: Used solely to maintain a direct connection to your own Z9 server(s) and display local notifications for network/RMM alerts and approval requests without relying on third-party push relays.

## Data Sharing & Retention
- **Third-party sharing**: None. Z9 Companion communicates only with the Z9 server URLs you configure.
- **Deletion**: Removing a server in the **Servers** tab or uninstalling the app permanently deletes all locally stored pairing tokens and alert history.

## Contact
Questions or privacy requests can be opened at: https://github.com/stsfin/lannoc/issues
