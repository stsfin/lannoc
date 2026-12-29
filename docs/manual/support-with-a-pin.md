# Support with a PIN

Remote Desktop on a Windows computer that has no agent. The user opens a page, starts a small program and reads you a PIN. Nothing is installed.

Off by default. An administrator turns it on under *Settings → MSP & RMM → Support with a PIN*.

## How it works

1. The user opens `https://<your Z9 address>/sos` and downloads the support program.
2. They open the file. The page shows a PIN of 6 digits, and they read it to you.
3. You press *RMM → Support with a PIN*, type the PIN, and confirm with your PIN or password, a passkey or single sign-on.
4. The user is asked on their screen and allows the session. This question cannot be skipped.
5. When the session ends, the program closes and deletes itself.

A PIN is valid for 15 minutes and for one session.

## What you need

- **An address the user can reach.** From outside your network this means a public address with a valid certificate. The program connects to the address that the user typed.
- **The agent program 5.43.0 or newer.** The server downloads it from the release that your agents are updated to, checks its checksum and keeps a copy in `sos` in the data folder. The card shows whether it is ready. A server without internet access cannot get it.
- **The permission *Remote Desktop*.** A role or account limited to some customers cannot use a PIN, because such a computer belongs to no customer.

## What the user sees

- **A warning of Windows.** The program is not signed, so SmartScreen may show *Windows protected your PC*. *More info → Run anyway* starts it. A virus scanner or a company rule can still block it.
- **A warning on the page** to go on only if they know who is helping. Tell your users that you never call first and ask for this page. That is how fraud works.
- *End the session* on the page stops it at any time.

## What is different from an endpoint with an agent

- The program has the rights of the user. Windows that ask for administrator rights cannot be seen or clicked, and *Ctrl+Alt+Del* does not work.
- There are no terminals, no files, no process list and no *Reconnect*. After a restart of the computer the user starts again on the page.
- It works only on Windows.

The session is in the *Session log*, and it is [recorded](live-sessions.md#recording-remote-desktop) when recording is on. The audit log has each request, each wrong PIN and each start.

## Safety

- The page needs no sign-in. While it is on, everybody who reaches the server can open it and download the program.
- After 5 wrong PINs a technician waits 10 minutes. One address can ask for 10 PINs in 15 minutes.
- Each downloaded program holds a key for one request only. It is of no use afterwards.

## When it does not work

| What you see | What to do |
|---|---|
| *No computer is waiting with this PIN* | The program has to be running on the computer. Check the digits, or let the user reload the page for a new PIN. |
| *The support program is not ready yet* | Look at the card in the settings. It says why. |
| *Z9 cannot be reached* on the user's computer | A firewall or proxy between them and the server, or a certificate the computer does not trust. |
