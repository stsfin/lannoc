# Microsoft Store version

Z9 Control Center for Windows as a signed app from the [Microsoft Store](https://apps.microsoft.com/detail/9PKNHV8DW20V). It is free there too, and has been in the Store since version 6.0.4. A new version appears there a little later than on GitHub, because Microsoft checks it first.

## Which download is right for me?

> **Do you need a signed program?** Then take this one from the Microsoft Store: **<https://apps.microsoft.com/detail/9PKNHV8DW20V>**. Microsoft checks and signs it, so Windows can prove that nobody has changed it, and shows no warning. The installer (`Z9-Setup-X.Y.Z.exe`) on GitHub is **not signed**. You can only compare it with the SHA-256 checksums of its release.

| | Microsoft Store | Installer from GitHub |
|---|---|---|
| Download | [Microsoft Store](https://apps.microsoft.com/detail/9PKNHV8DW20V) | [Latest release](https://github.com/stsfin/lannoc/releases/latest) |
| Signed | Yes, by Microsoft | No, Windows may warn about it |
| Updates | The Store installs them, some time after the release, because Microsoft checks each one | *Update Now* in Z9 |
| Data | `%USERPROFILE%\Z9 Control Center` | `%LOCALAPPDATA%\Z9 Control Center` |
| Start with Windows | When you sign in, if you [turn it on](#start-with-windows-and-other-computers) | When you sign in, or as a server before anybody does |
| Other computers can open it | If you [turn it on](#start-with-windows-and-other-computers), while you are signed in to Windows | Yes, as a [server](windows-server.md), always |

Both are the same program with the same features. For a team, or to manage other computers with agents, we strongly recommend the installer with the choice of a [server](windows-server.md), or [Docker](https://github.com/stsfin/lannoc#docker-recommended-on-linux).

**The agent is something else.** The Store version covers Z9 Control Center itself, the program with the map. The agent for the computers you look after, *Z9 Support* and the Tech Companion are not in the Store and are not signed.

## Start with Windows, and other computers

*Settings → Security & API → Microsoft Store App* has two switches. Both are off at first, and only an administrator of Z9 can change them. They are there from version 6.2.0 on.

- **Start Z9 when I sign in to Windows**: Z9 then runs in the background and does not open the browser. Open it from the start menu. The switch is the entry *Z9 Control Center* among the startup apps of Windows. If you turn it off there, in Task Manager, only you can turn it on again there: Windows does not let Z9 do it.
- **Let other computers connect**: computers, phones and agents can then open Z9 at the address that the card shows. It works at once. Without it, Z9 answers only on its own computer.

What to know about the second one:

- It runs only while you are signed in to Windows. Signing out or shutting down stops Z9, and agents can't reach it meanwhile. For a team or a company we strongly recommend the [server](windows-server.md) or [Docker](https://github.com/stsfin/lannoc#docker-recommended-on-linux).
- The firewall of Windows lets in only private and company networks. If Windows treats your network as public, *Business Mode* and *Deploy / Enroll Agent* say so, with what to change.
- The app opens port 8765 in the firewall, and port 8443 for [HTTPS](https-and-tls-monitoring.md). If you choose another port for HTTPS, or want to receive syslog, SNMP traps or NetFlow, an administrator of Windows must allow those ports.
- Turning it off also cuts the connections that are open. If you do it from another computer, you lose your own. Turn it on again on the computer where Z9 runs.

## Moving from the installer to the Store version

1. Make a backup, and quit Z9 Control Center. If it is still running, the Store version only opens that one.
2. Install the Store version and start it. The first start copies the data of the installed program: map, accounts and settings.
3. Look whether everything is there, then uninstall the old program. Its data folder is not changed, and from now on the two have separate data.

The copy is made only once, when `%USERPROFILE%\Z9 Control Center` does not exist yet.

## Moving from the Store version to a server

Open *Settings → Security & API → Microsoft Store App* and click **Move to a server…** for a guided walkthrough, or follow one of the two paths below. Both need version 6.2.1 or newer, of the Store version and of the installer. The Store gets each version a little later than GitHub.

### On the same computer

1. Quit the Microsoft Store version of Z9 Control Center.
2. Download and run `Z9-Setup-X.Y.Z.exe` from the [latest GitHub release](https://github.com/stsfin/lannoc/releases/latest) and choose **Server for the whole network**.
3. Leave the box on the page *Microsoft Store data found* ticked. The installer then copies the whole data folder to `%ProgramData%\Z9 Control Center`. The page appears only if the server has no map yet and `%USERPROFILE%\Z9 Control Center` has one. For unattended installs, pass `/SERVER=1 /COPYSTORE=1`.
4. The Store data folder is left untouched as a backup until you remove it yourself.

### On another computer, Linux or Docker

1. In the Store version, open *Settings → Security & API → Microsoft Store App → Move to a server…*.
2. Under **On another computer**, enter a passphrase of at least 8 characters and confirm with your PIN or password. Z9 downloads one encrypted `.z9bak` file with its whole data folder: map, accounts and PINs, settings, endpoints, tickets, articles, pictures, certificates and keys. Left out are sessions, logs, older backups and the two switches of the Store version.
3. Quit the Store version, so that two servers don't read the same mailbox or send the same alerts.
4. Start the new Z9 server (Windows service, Linux or Docker) and open its first-start page.
5. Click **Moving from another Z9?**, choose the file, and enter its passphrase and the [setup token](first-setup-and-tour.md#create-your-account) of the new server.
6. Z9 starts again with the moved data. This can take a minute. Then sign in with your old account.

The new server needs the same version as the Store version, or a newer one. Only a server without an account takes the file.

The file can have 90 MB at most. With more data, quit Z9 on both computers and copy the content of `%USERPROFILE%\Z9 Control Center` into the data folder of the new server.

### What is left to do afterwards

- Point existing RMM agents and paired phones to the new server address. The agents keep trusting Z9, because its signing key moves along.
- Check that your map, accounts and endpoints work on the new server.
- Uninstall the Microsoft Store version under *Windows settings → Apps* so nobody opens the old copy by mistake. Its data folder stays. Delete `%USERPROFILE%\Z9 Control Center` yourself once the new server works, and the move file too: both contain the passwords and keys of your network.

Neither way has been tried with a real Microsoft Store installation yet. Both are tested with synthetic data.

## Uninstalling

Your data stays in `%USERPROFILE%\Z9 Control Center`, and a new installation from the Store finds it again. Delete the folder yourself if you want everything gone. It contains passwords and keys of your network.

## An emergency code

If nobody can sign in any more, open *Z9 emergency code* in the start menu, or type this in a terminal:

```powershell
z9 --break-glass
```

Both show a [break-glass code](break-glass.md). Do it as the Windows user that Z9 runs as.

## Program files

- `modules/core/z9_store_app.py`: the two switches, and the download of the move file
- `modules/core/z9_server_move.py`: making the move file, and taking it in on the new server
- `modules/core/z9_admin_pin_routes.py`: the first-start page that receives the move file
