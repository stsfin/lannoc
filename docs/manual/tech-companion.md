# Tech Companion

A small program on your own computer that shows its drives in the file manager of an RMM endpoint. Your computer does not become an RMM endpoint.

Browsers can only open a folder that you pick, and only when Z9 is opened over HTTPS. With the companion the left side of the file manager shows all drives, also over plain HTTP.

## Where in the UI

- *RMM → an endpoint → Files*, the companion button on the side of this computer. It shows the install command.

## Install

1. Open the window above and copy the command for your system.
2. Run it in a terminal as **your own user**. No administrator rights are needed, and it refuses to run as root or SYSTEM.
3. Open *Files* again. The left side now shows *This PC* and the drives.

The command also works when Z9 uses its own certificate: it then accepts only that one.

## What it does

- It lists folders and copies files between them and the endpoint. It can open what your account can open.
- It listens only on this computer, at `127.0.0.1:17945`. Other computers can't reach it.
- It answers only the pages of the Z9 address that you installed it from and requires a per-server shared secret (`X-Z9-Companion-Secret`) written to a user-private file during installation (`%LOCALAPPDATA%\LAN-NOC-Companion\secret` on Windows, `~/.config/z9-companion/secret` with mode `0600` on macOS/Linux). If that address changes, run the command again.
- When a file with the same name is already there, Z9 asks before it is replaced. The old file stays until the new one is complete.

## Where it is kept

| System | Program | Started by |
|---|---|---|
| Windows | `%LOCALAPPDATA%\LAN-NOC-Companion\lannoc-companion.exe` | `LANNOCCompanion` in the user's `Run` registry key, at every sign-in |
| macOS | `~/.local/bin/lannoc-companion` | `~/Library/LaunchAgents/fi.z9.tech-companion.plist`, at every sign-in |
| Linux | `~/.local/bin/lannoc-companion` | `~/.config/autostart/z9-tech-companion.desktop`, at every sign-in to the desktop |

Z9 stores the shared companion secret in `tech_companion_secret.json` in its data folder (mode `0600`).

## Remove it

End the program `lannoc-companion`, then delete the program and what starts it from the table above.

## What to know

- **Shared computers**: the installer protects the shared secret file with user-only permissions (`icacls` on Windows, `0600` on Linux/macOS) and passes it via `--secret-file` rather than on the command line, so other local users and unrelated local programs cannot call `127.0.0.1:17945`. Existing installations from before this change keep working without it; re-run the install command to enable the shared secret. Each install command works once and for 10 minutes. After that it installs nothing and says so.
- If you close the window while a file is being copied to this computer, a half file named `<name>.lannoc-part` can stay behind. You can delete it.

## Not supported

- Running it as root or SYSTEM.
- One companion for two different Z9 servers.

## Program files

- `modules/rmm/z9_file_relay.py`: Remote file manager: browse an endpoint's files and copy files to and from it
