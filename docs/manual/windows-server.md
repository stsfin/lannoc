# Z9 on a Windows server

Z9 Control Center as a Windows service that other computers open in their browser, and that agents can reach. Without it, the Windows program answers only on the computer it runs on. That is also so in [Business Mode](business-mode.md).

## Where in the UI

- The installer `Z9-Setup-X.Y.Z.exe` from the [latest release](https://github.com/stsfin/lannoc/releases/latest) → *Where will Z9 be used?* → **Server for the whole network**
- If other computers can't reach Z9, *Settings → Business Mode* and *RMM → Deploy / Enroll Agent* say so. So does the setup window when you tick *Enable Business Mode*.

## Install it

1. Run the installer and choose **Server for the whole network**. Windows asks for administrator rights, and the installer starts again with them.
2. At the end, Z9 opens in your browser. On a new server you make the first account there.
3. Other computers open `http://<name or address of the server>:8765/`.

Without questions, from an administrator's terminal:

```powershell
.\Z9-Setup-X.Y.Z.exe /VERYSILENT /ALLUSERS /SERVER=1
```

`/PORT=9000` chooses another port.

## What it does today

- **Service**: *Z9 Control Center* (`Z9ControlCenter`) starts with Windows, before anybody signs in. If it crashes, Windows starts it again.
- **Rights**: it runs as an account of its own, `NT SERVICE\Z9ControlCenter`, which is no administrator.
- **Firewall**: the installer lets in private and company networks, not public ones. Windows often calls the network of a new server public. Then nobody reaches Z9 until you change it under *Windows settings → Network & internet*. On the server itself, the page says so (see [above](#where-in-the-ui)). After the change, the notice goes within a few minutes.
- **Start menu**: *Z9 Control Center* opens the page of the service. It never starts a second Z9.
- **Updates**: see [below](#update-it).
- **Uninstalling** removes the service and the firewall rule. The data stays.

For sign-ins over the network, turn on [HTTPS](https-and-tls-monitoring.md).

## Update it

- **With Update Now**: the service itself has no right to install programs, so the [Windows agent](windows-agent-msi.md) on the same computer does it. It must be online and allowed to run commands. Z9 makes a backup, downloads the new version and checks it. The agent checks it again and installs it. The page is away for about a minute and then loads again by itself.
- **By hand**: run the new installer on the server.

Both keep the service, its port and the data. If *Update Now* doesn't finish, the output of *Update Z9 Control Center* in the command history of the endpoint says why.

## From an installation that only you use

The installer copies the map, accounts and settings of an ordinary per-user installation to the server, once, if the server has no map yet. If it finds data of the [Microsoft Store version](microsoft-store.md) in `%USERPROFILE%\Z9 Control Center`, it asks whether to copy that instead (`/COPYSTORE=1` for silent installs). Only one of the two is copied. The old data stays as it is. Afterwards, point agents and phones to the server address and remove the old program under *Windows settings → Apps*, so that nobody opens it by mistake.

To move from the Microsoft Store version to a server on **another** computer, see [Moving from the Store version to a server](microsoft-store.md#moving-from-the-store-version-to-a-server).

## Where data is stored

- `%ProgramData%\Z9 Control Center`. Only administrators and the service can open it. Its log is `z9.log`.
- Address and port: the registry value `Environment` in `HKLM\SYSTEM\CurrentControlSet\Services\Z9ControlCenter`, with the lines `HOST` and `PORT`. Restart the service after a change.

## Not supported

- The Microsoft Store version can't run as a service. It can [answer other computers](microsoft-store.md#start-with-windows-and-other-computers), but only while somebody is signed in to Windows.

## Program files

- `modules/core/z9_service_update.py`: Updates Z9 when it runs as a Windows service
- `modules/core/z9_windows_network.py`: Whether Windows keeps other computers away from Z9, because it takes the network for a public one
