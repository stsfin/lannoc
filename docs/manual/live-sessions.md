# Remote Desktop, web terminal and files

The buttons *Remote Desktop*, *Web Terminal* and *Files* of an RMM endpoint, and *RMM → Session log & recordings*.

## Where it works

| | Windows | macOS | Linux |
|---|---|---|---|
| Remote Desktop | yes | yes, with the native agent | no |
| Web terminal | Command Prompt, PowerShell | shell, needs Python 3 | shell, needs Python 3 |
| Files | yes | yes | yes |

The endpoint needs **remote execution** to be on, and an agent of version 5.10.7 or newer (5.13.1 for Remote Desktop on a Mac). The role needs *Remote Desktop* or *Scripting*. Each session asks for your PIN or password, a passkey or single sign-on first.

The agent connects out to Z9, so the endpoint needs no open port.

## Consent

- The user of the endpoint is asked before anything is shown. Until they agree, clicks and keys are refused.
- Without consent is possible only on a server that was enrolled for it, and only for a role with that right.
- If the user says no, or nobody is signed in, the session is over. Open a new one to ask again.
- The question and the chat window use the language in which the user sees Windows or macOS, or English when Z9 does not have it. Agents before 6.0.0 use the language of your page.

## When a session ends

| What happened | After | Shown in the session log as |
|---|---|---|
| You close the window or press *Disconnect* | at once | Ended |
| The browser or its connection is gone | 3 minutes | Ended: its window was closed |
| The user does not answer the question | 15 minutes (on a Mac: 2) | Ended: the user did not answer |
| The endpoint never connects | 5 minutes (files: 3) | The endpoint did not connect in time |
| Nothing is typed or shown in the web terminal | 5 minutes | Closed after inactivity |
| The endpoint falls silent | 15 minutes | Ended: connection to the endpoint lost |
| You sign out or lose the role | about 20 seconds | as when the browser is gone |

A session that ended does not come back. If the endpoint was offline, its start command is taken out of the queue, so nobody is asked later.

## Remote Desktop

- **Tabs**: *Desktop*, *Command Prompt* and *PowerShell* (on a Mac *Terminal*) are in the same window.
- **Status**: beside the name you see how the picture comes, for example *JPEG · WS* (whole pictures through Z9), *Tiles · WS* (only what changed) or *WebRTC* (straight from the endpoint).
- **Several screens**: pick one from *Monitor*, from the small pictures below, or with *Ctrl+Alt+1…9*.
- **Quality and FPS**: *Balanced* and 30 at first. Your browser remembers what you pick. When three pictures in a row are slow, Z9 takes the quality one step down for this session. Pictures (*JPEG* and *Tiles*) come up to 30 times a second when the screen is active. Hardware-accelerated H.264 video (up to 60 FPS) is built into the Windows agent (Media Foundation) and macOS agent (VideoToolbox) with no external `ffmpeg` required, and streams persistently over both WebSocket and WebRTC. If the OS encoder is unavailable, the agent falls back to `ffmpeg` (if installed on `PATH`) and then to *Tiles* / *JPEG*.
- **Fit / 1:1** fits the picture to the window or shows it in its own size. *Fullscreen* has the same buttons at the top.
- **Clipboard: ON** puts text that is copied on the endpoint on your clipboard too. If the browser does not allow it, a button copies it.
- **Send Ctrl+Alt+Del** works on Windows when the helper on the endpoint runs as SYSTEM. If it does not, Z9 says so.
- *Privacy* blanks the screen and locks the keyboard and mouse of a Windows endpoint. The button shows *ON* when the endpoint has confirmed it. Macs do not have it.
- Drop a file on the picture to copy it: up to 12 KB it goes to the desktop (on Windows the one all users share), a larger one, or more than 5 files at once, through the file manager. The limit there is 25 MB for each dropped file. If the desktop has a file with that name, the new one gets a number.
- Ctrl+V types the text of your clipboard, up to 100,000 characters. Z9 tells you when it was longer.
- *Chat* writes with the user of the endpoint. A message that could not be sent stays in the field.
- *Task Manager* (on Macs and Linux *Processes*) shows the processes beside the picture or terminal, and can end one. Ending needs the *Scripting* right.
- *Fix Headless Display* appears on Windows when the picture stays black. It installs a virtual display when there is no monitor, and moves a disconnected user session to the console.
- **Reconnecting**: when the endpoint restarts or its connection breaks, Z9 connects again by itself. If your confirmation is older than 5 minutes, press *Reconnect Now* and confirm.
- **Direct connection (WebRTC)** is off by default: *Settings → MSP & RMM*. To find the way, browser and endpoint ask a public STUN server of Cloudflare or Google, which sees your public IP address. You can enter your own. Without a direct connection within about 4 seconds, the picture comes through Z9 as usual. It also does so when the direct connection breaks. A screen on which nothing moves, such as the lock screen, is sent again every second. Agents up to 6.2.0 showed a black picture there.

### When there is no picture

| What Z9 says | What to do |
|---|---|
| Nobody to approve | Nobody is signed in, or the screen is locked. Ask the user to sign in, and open a new session. |
| Windows does not draw this session | The user works over RDP, and that window is closed, minimized or locked. Close the RDP connection or use *Fix Headless Display*, then connect again. |
| The user of the Mac has to allow Z9 | See below. |
| Black picture on a computer without a monitor | *Fix Headless Display* |
| Z9 was updated since this page was opened | *Reload page* |

**Macs** need two permissions that only somebody at the Mac can give, under *System Settings → Privacy & Security*: *Screen Recording* and *Accessibility*, both for *LAN NOC Agent*. If macOS offers to quit and reopen, choose *Later*. An older entry `lannoc-agent` no longer counts. After an update or a new installation of the agent, macOS asks again: the switch of the old version no longer counts, so Z9 resets it. If macOS shows the switch as on and Z9 still reports the permission as missing, install the agent again on that Mac. By hand it is `sudo tccutil reset ScreenCapture com.stsfin.lannoc-agent` in the Terminal.

**Macs with OpenCore Legacy Patcher** (an older Mac on a newer macOS than Apple supports): macOS may never ask for *Screen Recording*, and *LAN NOC Agent* is then missing from the list. Add it by hand:

1. Open *System Settings → Privacy & Security → Screen Recording* (*Screen & System Audio Recording* on newer versions).
2. Press **+**, then **Cmd+Shift+G**, and type `/Library/Application Support/LAN-NOC/LAN NOC Agent.app`. It is not in the *Applications* folder. Click *Open*.
3. Switch it on, choose *Later* if macOS offers to quit and reopen, and start Remote Desktop again.

### Another user of the same Windows

When several people are signed in, such as on a terminal server, the list *Session* shows them. It needs agent 6.0.0, running as SYSTEM.

- If the session asked for consent, the person you pick is asked too, in their own Windows session and language. You see their desktop only after they press *Yes*. No answer within a minute counts as no, and you stay where you are.
- Somebody marked *not at the screen* can't answer. On a server without consent you can still open their desktop, and Windows then moves it to the console.
- If somebody else takes over the screen during a session with consent, that person is asked before you see anything more.
- The next person sees nothing of the chat you had before.

## Several technicians in one session

Another technician can join a Remote Desktop or web terminal session that is running: *RMM → Session log & recordings*, open the entry marked *Running* and press *Join*. This asks for your PIN or password and needs the same permission as starting such a session.

- Who joins **only watches** at first. The technician who started the session sees the name above the picture and can press *Let them use it*, *Only let them watch* or *Send out*.
- With Remote Desktop, the user of the endpoint gets a chat message with the name. All technicians can read and write in the chat.
- The session belongs to the technician who started it. When that window closes, it is over for everybody. Someone who joined can leave without ending it.
- From the first join on, the picture comes through Z9, also when WebRTC is on, because everybody has to see it.
- A terminal has the size of the first technician's window.
- Up to 8 can join. Each join is in the audit log.

## Files

- The left side is your computer, the right side the endpoint. To see all drives of your computer, install the [Tech Companion](tech-companion.md). Without it you can open one folder over HTTPS, or choose files.
- Copies in both directions, and makes folders. Nothing is deleted. Z9 asks before a file with the same name is replaced.
- The files go to the folder that was open when the copying began, also if you open another one meanwhile.
- A file is written under the name `<name>.lannoc-part` and takes the place of the old one when it is complete. If you close the window before that, the half copy is deleted.
- Programs that use the API (`POST /api/v56/rmm-agent/fs/request`, `op: "write"`) send `"final": true` with the last part. The answer says `"complete": false` as long as it is missing, and the file is not there yet.
- On Linux and macOS a replaced file keeps its owner and rights, and a link still points to the same file.
- A folder with more than 5,000 items shows the first 5,000, and says how many there are.

## What is stored

`session_log.json` in the data folder: who, which endpoint, when, how long, the reason, how it ended and which files were copied. Web terminal sessions are recorded in `session_recordings` and can be played back. The picture of Remote Desktop is recorded only when you turn that on.

## Recording Remote Desktop

Off by default. An administrator turns it on under *Settings → MSP & RMM → Remote Desktop: recording*. From then on every new session is recorded, whoever starts it.

- **Playback**: *RMM → Session log & recordings*, open the session. This needs the permission *Settings & roles*, and each playback is in the audit log.
- **The user is told**: the question for consent says it. Without that question, the note comes as a chat message when the session starts.
- **What is recorded**: the screen, once a second and only when it has changed. No sound, no keys, no clipboard, no chat. Whatever is on the screen is in the recording, also private things. Check what the law and your contracts ask for before you turn it on.
- **Slower picture**: a recorded session uses neither WebRTC nor video, because the server has to see the pictures.
- **How long**: recordings are deleted after the chosen number of days (30), and the oldest ones earlier when all of them take more than the chosen space (10 GB).
- **No room**: with less than 1 GB free on the server, or when the sessions going on take all the space, the recording stops and the session goes on. The entry in the session log says so.
- **Where**: `session_recordings` in the data folder, `<session>.rdrec` and `.rdidx`, not encrypted. They leave with their entry when the session log is full.

## Not supported

- Remote Desktop on Linux.

## Program files

- `modules/rmm/z9_rmm_remote_desktop.py`: Remote Desktop: consent, starting the helper on the endpoint, pictures, input, clipboard and chat
- `modules/rmm/z9_rmm_remote_desktop_webrtc.py`: Remote Desktop over WebRTC: its switch, the servers that help to connect, and passing the offers and answers on
- `modules/rmm/z9_rmm_web_terminal.py`: The web terminal: starting the shell on the endpoint, its output and input, and what is written down of it
- `modules/rmm/z9_win_pty.py`: The web terminal on Windows
- `modules/rmm/z9_file_relay.py`: Remote file manager: browse an endpoint's files and copy files to and from it
- `modules/rmm/z9_rmm_live_sessions.py`: What Remote Desktop, the web terminal and the file manager share: the oldest agent that can do it, and how their start command is sent, taken back or fails
- `modules/rmm/z9_live_guests.py`: Who is in a live session (Remote Desktop, web terminal): the technician who started it, and others who joined
- `modules/rmm/z9_live_session_sweep.py`: Ends live sessions (Remote Desktop, web terminal, file manager) that nobody is behind any more
- `modules/rmm/z9_rd_recording.py`: Recordings of Remote Desktop sessions: off unless an administrator turns them on, then of every session
- `modules/rmm/z9_session_log.py`: Who did what on which endpoint, and when
- `modules/rmm/z9_virtual_display.py`: The virtual screen for Windows computers without a monitor
