# Privacy Policy — Z9 Companion (Android)

**Last updated:** 2026-12-30  
**Package ID:** `fi.z9.companion`  
**Publisher:** Z9 Control Center (`stsfin/lannoc`)

## Overview
Z9 Companion is an open-source mobile companion app for your own self-hosted **Z9 Control Center** server. Z9 Companion does **not** run any cloud backend, analytics, telemetry, crash reporting, or advertising SDKs, and does **not** collect, sell, or share any personal data with the developer or any third party. The one exception that you can allow is the speed test with M-Lab, which is off until you agree to it (see [Speed test](#speed-test)).

## Data Handled by the App
This data stays strictly between your Android device and the self-hosted Z9 Control Center server(s) you explicitly pair:
- **Server connection details**: Server URL, pairing token, optional TLS certificate SHA-256 pin, and server label are stored locally on your device in app-private storage (`android:allowBackup="false"`).
- **Alerts & approvals**: Real-time alerts and step-up/sign-in approval requests are received directly from your paired Z9 server over HTTPS/HTTP Server-Sent Events (SSE) and stored locally in app-private storage.
- **Local network scan results**: When you run a scan in the **Scan** tab, discovered hosts stay on your device and are compared with or added to your paired Z9 server's map only when you explicitly choose to do so. The scan runs when you start it, or when you open the tab after turning on the automatic scan. Names and icons that you give to devices are stored on the phone only.
- **Speed results and Wake on LAN**: The last 10 results of the speed test and the MAC addresses that you have woken are kept on the phone only. You can remove both in the app.

## Speed test
From version 6.0.3 on, the app has a speed test. It runs only when you tap **Start speed test**, and you choose who makes it:
- **Your phone, with Measurement Lab (M-Lab): off until you agree.** The app explains what happens and asks before the first test. Without your consent, nothing is sent. After it, M-Lab, an open research project in the USA, gets the public IP address of your connection, the date and time, and the measured values. **M-Lab publishes them for everybody and keeps them for an unlimited time.** The app sends no name, no account, nothing about your Z9 servers and nothing about the devices in your network. The [privacy policy of M-Lab](https://www.measurementlab.net/privacy/) applies.
- **Your own Z9 server.** The phone asks a paired server to measure the server's internet line. Nothing goes to M-Lab. The server tests with speed.cloudflare.com, which sees the public IP address of the server, or with your own Speedtest Tracker.

**To withdraw your consent**, turn off *Allow tests with M-Lab* in the **Settings**. From then on the app sends nothing to M-Lab. Tests that are already published are held by M-Lab: ask privacy@measurementlab.net. M-Lab says that it makes data anonymous on request, after proof that the IP address was yours.

## Traceroute
When you start a traceroute, the phone sends pings to the address you typed and to the routers on the way, and asks the DNS server of your network for their names. The app stores none of it and sends it to nobody else.

## Device Permissions
- **Network access (`INTERNET`, `ACCESS_NETWORK_STATE`)**: Used to connect directly to your paired Z9 server(s) over LAN, VPN, or HTTPS, and to scan devices on your current local subnet in the **Scan** tab, and for a speed test that you start.
- **Wi-Fi & Location for Wi-Fi Radar (`ACCESS_WIFI_STATE`, `CHANGE_WIFI_STATE`, `ACCESS_COARSE_LOCATION`, `ACCESS_FINE_LOCATION`)**: Used solely on demand in **Scan → Wi-Fi** to list nearby Wi-Fi networks and display the channel graph. Android requires location permission before returning Wi-Fi scan results; Z9 Companion never reads GPS coordinates, never accesses location in the background, and never stores or transmits location or Wi-Fi scan data to the developer or any third party.
- **Camera (`android.permission.CAMERA`)**: Used solely on demand when you tap **Scan QR Code** to scan the pairing QR code displayed on your Z9 Control Center web interface. Camera frames are processed locally on the device and are never saved or transmitted.
- **Biometric / Device Lock (`android.permission.USE_BIOMETRIC`)**: Used solely on-device via Android's `BiometricPrompt` to optionally lock the app and confirm approval prompts. Biometric data never leaves the Android OS.
- **Notifications & Foreground Service (`POST_NOTIFICATIONS`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_SPECIAL_USE`, `RECEIVE_BOOT_COMPLETED`)**: Used solely to maintain a direct connection to your own Z9 server(s) (including reconnecting after reboot) and display local notifications for network/RMM alerts and approval requests without relying on third-party push relays.

## Data Sharing & Retention
- **Third-party sharing**: None, unless you allow the speed test with M-Lab. Otherwise Z9 Companion communicates only with the Z9 server URLs you configure during a scan with the devices of your network, and during a traceroute with the address you typed and the routers on the way.
- **Deletion**: Removing a server in the **Servers** tab or uninstalling the app permanently deletes all locally stored pairing tokens and alert history.

## Contact
Questions or privacy requests can be opened at: https://github.com/stsfin/lannoc/issues
