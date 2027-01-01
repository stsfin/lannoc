# Support with a PIN

Remote Desktop on a Windows computer or a Mac that has no agent. The user opens a page, starts a small program and reads you a PIN. Nothing is installed.

Off by default. An administrator turns it on under *Settings → MSP & RMM → Support with a PIN*.

## How it works

1. The user opens `https://<your Z9 address>/sos` and downloads the support program.
2. They open the file. On a Mac they first have to [allow it](#on-a-mac). The page shows a PIN of 6 digits, and they read it to you.
3. You press *RMM → Support with a PIN*, type the PIN, and confirm with your PIN or password, a passkey or single sign-on.
4. The user is asked on their screen and allows the session. This question cannot be skipped.
5. When the session ends, the program closes. On Windows it deletes itself; on a Mac the page asks the user to move it to the Trash.

A PIN is valid for 15 minutes and for one session.

## What you need

- **An address the user can reach.** From outside your network this means a public address with a valid certificate. The program connects to the address that the user typed.
- **The support programs of agent 6.0.0 or newer.** The server downloads them from the release that your agents are updated to, checks their checksums and keeps a copy in `sos` in the data folder. The card shows for Windows and Mac whether they are ready. The one for Macs can join a release some hours later. A server without internet access cannot get it.
- **The permission *Remote Desktop*.** A role or account limited to some customers cannot use a PIN, because such a computer belongs to no customer.

## On a Mac

macOS blocks a program that Apple has not checked, and only a person at the Mac can allow it. Two things need your help. Z9 shows you the steps, so you can read them out on the phone.

**Before the program runs.** Type the PIN as soon as the user has read it to you. While the program is still blocked, you see these steps, and so does the user on the page:

1. Open the downloaded file, then *Z9 Support*.
2. macOS says that it cannot check the program. Close the message, and do not choose *Move to Trash*.
3. Open *System Settings → Privacy & Security*.
4. Scroll down to *Z9 Support*, click *Open Anyway* and confirm with the password of the Mac.

The session goes on by itself once the program runs.

**After the user has agreed to the session.** macOS also has to allow *Screen Recording* and *Accessibility* for *Z9 Support*. The Remote Desktop window shows the steps and which one is still missing. If macOS closes the program and opens it again, the session goes on.

The user needs the name and password of an administrator of the Mac. On a Mac managed by a company, its rules can forbid *Open Anyway*.

## What the user sees

- **A warning of Windows.** The program is not signed, so SmartScreen may show *Windows protected your PC*. *More info → Run anyway* starts it. A virus scanner or a company rule can still block it. The [signed version from the Microsoft Store](microsoft-store.md) is Z9 Control Center itself; this small program is not in the Store.
  - *Why no signature?* No thanks to the code signing world, where a signature for a 100% free app can cost 500-2,000 USD. That's why Windows warns you about this one. (Hi to PD from you know where)
- **A warning on the page** to go on only if they know who is helping. Tell your users that you never call first and ask for this page. That is how fraud works.
- *End the session* on the page stops it at any time.

## What is different from an endpoint with an agent

- The program has the rights of the user. On Windows, windows that ask for administrator rights cannot be seen or clicked, and *Ctrl+Alt+Del* does not work.
- There are no terminals, no files, no process list and no *Reconnect*. After a restart of the computer the user starts again on the page.
- It works on Windows and macOS, not on Linux, phones or tablets.

The session is in the *Session log*, and it is [recorded](live-sessions.md#recording-remote-desktop) when recording is on. The audit log has each request, each wrong PIN and each start.

## Safety

- The page needs no sign-in. While it is on, everybody who reaches the server can open it and download the program.
- After 5 wrong PINs a technician waits 10 minutes. One address can ask for 10 PINs in 15 minutes.
- Each downloaded program holds a key for one request only. It is of no use afterwards.

## When it does not work

| What you see | What to do |
|---|---|
| *No computer is waiting with this PIN* | The program has to be running on the computer. Check the digits, or let the user reload the page for a new PIN. |
| Still no picture from a Mac after everything is allowed | Let the user open *Z9 Support* once more. It goes on with the same session. |
| *The support program is not ready yet* | Look at the card in the settings. It says why. |
| *Z9 cannot be reached* on the user's computer | A firewall or proxy between them and the server, or a certificate the computer does not trust. |

## Program files

- `modules/rmm/z9_sos.py`: Support with a PIN: Remote Desktop on a Windows computer or a Mac that has no agent
