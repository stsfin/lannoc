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
| Start with Windows | Not by itself | Can be chosen in the installer |
| Other computers can open it | No | Yes, as a [server](windows-server.md) |

Both are the same program with the same features. For a team, or to manage other computers with agents, take the installer and choose the server.

**The agent is something else.** The Store version covers Z9 Control Center itself, the program with the map. The agent for the computers you look after, *Z9 Support* and the Tech Companion are not in the Store and are not signed.

## Moving from the installer to the Store version

1. Make a backup, and quit Z9 Control Center. If it is still running, the Store version only opens that one.
2. Install the Store version and start it. The first start copies the data of the installed program: map, accounts and settings.
3. Look whether everything is there, then uninstall the old program. Its data folder is not changed, and from now on the two have separate data.

The copy is made only once, when `%USERPROFILE%\Z9 Control Center` does not exist yet.

## Uninstalling

Your data stays in `%USERPROFILE%\Z9 Control Center`, and a new installation from the Store finds it again. Delete the folder yourself if you want everything gone. It contains passwords and keys of your network.

## An emergency code

If nobody can sign in any more, open *Z9 emergency code* in the start menu, or type this in a terminal:

```powershell
z9 --break-glass
```

Both show a [break-glass code](break-glass.md). Do it as the Windows user that Z9 runs as.
