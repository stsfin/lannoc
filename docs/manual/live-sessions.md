# Remote Desktop, web terminal and files

The buttons *Remote Desktop*, *Web Terminal* and *Files* of an RMM endpoint, and *RMM → Session log & recordings*.

## Where it works

| | Windows | macOS | Linux |
|---|---|---|---|
| Remote Desktop | yes | yes, with the native agent | no |
| Web terminal | Command Prompt, PowerShell | shell, needs Python 3 | shell, needs Python 3 |
| Files | yes | yes | yes |

The endpoint needs **remote execution** to be on, and an agent of version 5.10.7 or newer. The role needs *Remote Desktop* or *Scripting*. Each session asks for the Admin PIN, a passkey or single sign-on first.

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

- **Tabs**: *Desktop*, *Command Prompt* and *PowerShell* (on a Mac *Terminal*) are in the same window.
- **Status**: beside the name you see how the picture comes, for example *JPEG · WS* (whole pictures through Z9), *Tiles · WS* (only what changed) or *WebRTC* (straight from the endpoint).
- **Several screens**: pick one from *Monitor*, from the small pictures below, or with *Ctrl+Alt+1…9*.
- **Quality and FPS**: *Balanced* and 30 at first. Your browser remembers what you pick. When three pictures in a row are slow, Z9 takes the quality one step down for this session. Pictures (*JPEG* and *Tiles*) come up to 30 times a second when the screen is active. Hardware-encoded H.264/VP8/VP9 video (up to 60 FPS) requires `ffmpeg` installed on the endpoint (on Windows, on the **System `PATH`** so the `SYSTEM` helper finds it; on macOS, in `/opt/homebrew/bin/ffmpeg`, `/usr/local/bin/ffmpeg`, or `PATH`). Without `ffmpeg`, Remote Desktop automatically uses *Tiles* (for small changes) and *JPEG* (for large changes).
- **Fit / 1:1** fits the picture to the window or shows it in its own size. *Fullscreen* has the same buttons at the top.
- **Clipboard: ON** puts text that is copied on the endpoint on your clipboard too. If the browser does not allow it, a button copies it.
- **Send Ctrl+Alt+Del** works on Windows when the helper on the endpoint runs as SYSTEM. If it does not, Z9 says so.
- *Privacy* blanks the screen and locks the keyboard and mouse of a Windows endpoint. The button shows *ON* when the endpoint has confirmed it. Macs do not have it.
- Drop a file on the picture to copy it: up to 12 KB it goes to the desktop (on Windows the one all users share), a larger one through the file manager. If the desktop has a file with that name, the new one gets a number.
- Ctrl+V types the text of your clipboard, up to 100,000 characters. Z9 tells you when it was longer.
- *Chat* writes with the user of the endpoint. A message that could not be sent stays in the field.
- *Task Manager* (on Macs and Linux *Processes*) shows the processes beside the picture or terminal, and can end one. Ending needs the *Scripting* right.
- *Fix Headless Display* appears on Windows when the picture stays black. It installs a virtual display when there is no monitor, and moves a disconnected user session to the console.
- **Reconnecting**: when the endpoint restarts or its connection breaks, Z9 connects again by itself. If your confirmation is older than 5 minutes, press *Reconnect Now* and confirm.
- **Direct connection (WebRTC)** is off by default: *Settings → MSP & RMM*. Today, smooth persistent 30–60 FPS H.264 video streaming only runs over WebRTC (without WebRTC, video mode encodes one keyframe per `ffmpeg` process). To find the way, browser and endpoint ask a public STUN server of Cloudflare or Google, which sees your public IP address. You can enter your own. Without a direct connection within about 4 seconds, the picture comes through Z9 as usual. It also does so when the direct connection breaks.

### When there is no picture

| What Z9 says | What to do |
|---|---|
| Nobody to approve | Nobody is signed in, or the screen is locked. Ask the user to sign in, and open a new session. |
| Windows does not draw this session | The user works over RDP, and that window is closed, minimized or locked. Close the RDP connection or use *Fix Headless Display*, then connect again. |
| The user of the Mac has to allow Z9 | See below. |
| Black picture on a computer without a monitor | *Fix Headless Display* |
| Z9 was updated since this page was opened | *Reload page* |

**Macs** need two permissions that only somebody at the Mac can give, under *System Settings → Privacy & Security*: *Screen Recording* and *Accessibility*, both for *LAN NOC Agent*. If macOS offers to quit and reopen, choose *Later*. An older entry `lannoc-agent` no longer counts. After an update of the agent, macOS may ask again.

**Macs with OpenCore Legacy Patcher** (an older Mac on a newer macOS than Apple supports): macOS may never ask for *Screen Recording*, and *LAN NOC Agent* is then missing from the list. Add it by hand:

1. Open *System Settings → Privacy & Security → Screen Recording* (*Screen & System Audio Recording* on newer versions).
2. Press **+**, then **Cmd+Shift+G**, and type `/Library/Application Support/LAN-NOC/LAN NOC Agent.app`. It is not in the *Applications* folder. Click *Open*.
3. Switch it on, choose *Later* if macOS offers to quit and reopen, and start Remote Desktop again.

## Files

- The left side is your computer, the right side the endpoint. To see all drives of your computer, install the [Tech Companion](tech-companion.md). Without it you can open one folder over HTTPS, or choose files.
- Copies in both directions, and makes folders. Nothing is deleted. Z9 asks before a file with the same name is replaced.
- The files go to the folder that was open when the copying began, also if you open another one meanwhile.
- A file is written under the name `<name>.lannoc-part` and takes the place of the old one when it is complete. If you close the window before that, the half copy is deleted.
- On Linux and macOS a replaced file keeps its owner and rights, and a link still points to the same file.
- A folder with more than 5,000 items shows the first 5,000, and says how many there are.

## What is stored

`session_log.json` in the data folder: who, which endpoint, when, how long, the reason, how it ended and which files were copied. Web terminal sessions are recorded in `session_recordings` and can be played back. The picture of Remote Desktop is not recorded.

## Not supported

- Remote Desktop on Linux.
- Two technicians in one session.
- Choosing between several signed-in Windows users: no agent reports them yet.
- The consent question and the chat window title follow the language of the browser page that starts the session; the chat buttons on Windows and endpoint-side messages remain in English.
