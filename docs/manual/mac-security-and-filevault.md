# Mac security and FileVault

See which protections of your Macs are on, turn on disk encryption, and keep the recovery keys in Z9.

## Where in the UI

*RMM → Deep Control & Apps → macOS FileVault*

## What it shows

For each Mac with the agent: **FileVault** (disk encryption), **SIP** (System Integrity Protection), **Gatekeeper**, **Firewall** and **MDM**, with the address of the MDM server.

- FileVault is updated at every check-in, the rest with the daily inventory scan. *Installed apps → Scan now* on the endpoint's page does it at once.
- **Unknown** means that the Mac hasn't reported it, or that macOS gave no clear answer, such as for a SIP with custom settings.
- Agents that may run commands need no update for this. Read-only agents need a version newer than 5.40.0.

## Turning on FileVault

1. Press **Turn on FileVault** next to the Mac and confirm with your PIN or password, a passkey or single sign-on.
2. macOS asks for the password at the next sign-in. It asks again at each sign-in until the user agrees, and never keeps anybody out.
3. The disk is encrypted, and macOS makes a recovery key. The agent sends it to Z9 at a following check-in and deletes the file on the Mac that held it.

The line under the Mac shows how far it is. **Cancel** takes it back as long as FileVault is off.

The user doesn't see the recovery key. Z9 tries five times, 15 minutes apart, to collect it. If that fails, the file stays on the Mac, readable by the administrator only: `/Library/Application Support/LAN-NOC/filevault.plist`.

## Recovery keys

- **Enter recovery key**: for a Mac that was already encrypted. macOS never shows such a key again, so Z9 can't fetch it. Use the key that was noted when FileVault was turned on. Z9 can't check whether the key is right.
- **Reveal PRK** shows the key after a confirmation. This is written to the RMM audit log.

A key that is made or changed on the Mac later isn't noticed. Enter the new one.

## Permissions

Everybody with an RMM role that may view endpoints sees the list, for the customers of that role. Turning FileVault on and the recovery keys need the *Agent Admin* permission. Turning on FileVault also needs an agent that may run commands.

## Where data is stored

`rmm_filevault_escrow.json`, with the keys encrypted.

## Limits

- macOS may refuse to turn on FileVault for an agent without *Full Disk Access*, or when an MDM profile controls FileVault. The reason is then shown under the Mac.
- Tested with synthetic answers of macOS, not yet by encrypting a real Mac.

## Program files

- `modules/rmm/z9_rmm_filevault.py`: FileVault recovery keys and the security posture of macOS endpoints
