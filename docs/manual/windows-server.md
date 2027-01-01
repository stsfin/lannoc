# Z9 on a Windows server

Z9 Control Center as a Windows service that other computers open in their browser, and that agents can reach. Without it, the Windows program answers only on the computer it runs on. That is also so in [Business Mode](business-mode.md).

## Where in the UI

- The installer `Z9-Setup-X.Y.Z.exe` from the [latest release](https://github.com/stsfin/lannoc/releases/latest) → *Where will Z9 be used?* → **Server for the whole network**
- If other computers can't reach Z9, *Settings → Business Mode* and *RMM → Deploy / Enroll Agent* say so.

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
- **Firewall**: the installer lets in private and company networks, not public ones. Windows often calls the network of a new server public. Then nobody reaches Z9 until you change it under *Windows settings → Network & internet*.
- **Start menu**: *Z9 Control Center* opens the page of the service. It never starts a second Z9.
- **Updates**: run the new installer on the server. It keeps the service, its port and the data. *Update Now* isn't there, because the service has no right to install programs.
- **Uninstalling** removes the service and the firewall rule. The data stays.

For sign-ins over the network, turn on [HTTPS](https-and-tls-monitoring.md).

## From an installation that only you use

The installer copies its map, accounts and settings to the server, once, if the server has no map yet. The old data stays as it is. Afterwards, remove the old program under *Windows settings → Apps*, so that nobody opens it by mistake.

Data of the [Microsoft Store version](microsoft-store.md) isn't copied. Make a backup there and restore it on the server.

## Where data is stored

- `%ProgramData%\Z9 Control Center`. Only administrators and the service can open it. Its log is `z9.log`.
- Address and port: the registry value `Environment` in `HKLM\SYSTEM\CurrentControlSet\Services\Z9ControlCenter`, with the lines `HOST` and `PORT`. Restart the service after a change.

## Not supported

- The Microsoft Store version can't run as a service.
