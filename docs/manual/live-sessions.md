# Remote Desktop, web terminal and files

The buttons *Remote Desktop*, *Web Terminal* and *Files* of an RMM endpoint, and *RMM → Session log & recordings*.

## Where it works

| | Windows | macOS | Linux |
|---|---|---|---|
| Remote Desktop | yes | yes, with the native agent | no |
| Web terminal | Command Prompt, PowerShell | shell, needs Python 3 | shell, needs Python 3 |
| Files | yes | yes | yes |

The endpoint needs **remote execution** to be on. The role needs *Remote Desktop* or *Scripting*. Each session asks for the Admin PIN, a passkey or single sign-on first.

The agent connects out to Z9, so the endpoint needs no open port.

## Consent

- The user of the endpoint is asked before anything is shown. Until they agree, clicks and keys are refused.
- Without consent is possible only on a server that was enrolled for it, and only for a role with that right.
- If the user says no, or nobody is signed in, the session is over. Open a new one to ask again.

## When a session ends

| What happened | After | Shown in the session log as |
|---|---|---|
| You close the window or press *Disconnect* | at once | Ended |
| The browser or its connection is gone | 3 minutes | Ended: its window was closed |
| The user does not answer the question | 15 minutes | Ended: the user did not answer |
| The endpoint never connects | 5 minutes (files: 3) | The endpoint did not connect in time |
| The endpoint falls silent | 15 minutes | Ended: connection to the endpoint lost |
| You sign out or lose the role | about 20 seconds | as when the browser is gone |

A session that ended does not come back. If the endpoint was offline, its start command is taken out of the queue, so nobody is asked later.

## Remote Desktop

- *Ctrl+Alt+1…9* switches the screen when there are several.
- *Privacy* blanks the screen and locks the keyboard and mouse of a Windows endpoint. The button shows *ON* when the endpoint has confirmed it. Macs do not have it.
- Drop a file on the picture to copy it: up to 12 KB it goes to the desktop (on Windows the one all users share), a larger one through the file manager.
- **Direct connection (WebRTC)** is off by default: *Settings → MSP & RMM*. Without a direct connection within about 4 seconds, the picture comes through Z9 as usual. It also does so when the direct connection breaks.

## Files

- Copies in both directions, and makes folders. Nothing is deleted.
- A file is written under the name `<name>.lannoc-part` and takes the place of the old one when it is complete. If you close the window before that, the half copy is deleted.
- On Linux and macOS a replaced file keeps its owner and rights, and a link still points to the same file.
- A folder with more than 5,000 items shows the first 5,000, and says how many there are.

## What is stored

`session_log.json` in the data folder: who, which endpoint, when, how long, the reason, how it ended and which files were copied. Web terminal sessions are recorded in `session_recordings` and can be played back. The picture of Remote Desktop is not recorded.

## Not supported

- Remote Desktop on Linux.
- Two technicians in one session.
- The consent question and the chat window on the endpoint are in English.
