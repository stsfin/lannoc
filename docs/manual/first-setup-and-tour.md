# First setup, demo and tour

Make your account, start with an empty map, a scan of your network, or a demo, and get to know the pages.

## Where in the UI

- A new server first shows *Create your account*.
- The setup opens by itself after that, as long as the map is empty.
- *Settings → Reset All & Start Setup Wizard* starts again from the beginning.
- *Tools → Interactive Tour* shows the tour again.

## Create your account

Choose a username, a password (at least 8 characters) and a PIN (at least 6). You become the administrator and are signed in. The PIN opens a locked page and confirms risky actions, see [Accounts](accounts.md#your-pin). Accounts for other people come later, under *Settings → Business Mode → Users & Security Groups*.

The page also asks for the **setup token**, a one-time code. It shows that the server is yours: only somebody with access to the computer or container can read it. Until the account is made, the server answers nothing else.

If you already have Z9 elsewhere, click **Moving from another Z9?** and load its move file in place of a new account. See [Moving from the Store version to a server](microsoft-store.md#on-another-computer-linux-or-docker).

| Installed as | Where the token is |
|---|---|
| Docker | `docker logs <container>`, after the line *SETUP REQUIRED*, or `docker exec <container> cat /data/setup-token.txt` |
| Linux package | `journalctl -u z9`, or `/var/lib/z9/setup-token.txt` |
| Windows server | Filled in for you at the end of the installer. Otherwise `%ProgramData%\Z9 Control Center\setup-token.txt`, for administrators |
| Windows program | Filled in for you. Otherwise `%LOCALAPPDATA%\Z9 Control Center\setup-token.txt`, or `%USERPROFILE%\Z9 Control Center\setup-token.txt` with the version from the Microsoft Store |

The token stops working when the account is made. A server that had an Admin PIN asks for that PIN in place of the token, see [Updating](accounts.md#updating-a-server-that-has-an-admin-pin).

## What it does

- **Setup** asks for the language, the theme and your network, and then how to start:
  - *Scan My Network Now*: finds the devices of the network and places them on the map.
  - *Start with Blank Map*: only the internet and the router.
  - *Load Sample Demo Network*: a small network to try things with.
  - *Enterprise Multi-Site Demo*: a head office with three floors and a branch, two customers with their endpoints, tickets in every state, a USB log, past Remote Desktop sessions and a server with an update cache. Nothing of it is real: scripts and Remote Desktop refuse these endpoints. It disappears when you replace the demo map. A server that already has customers, endpoints or tickets only gets the map.
- **Business Mode** can be switched on in the same window. Z9 tests the database before it replaces the map.
- **Demo**: while the sample demo is on the map, a button at the bottom, or `Esc`, opens the setup again.
- **Tour**: after the setup, a few steps show what each page is for. *Skip* ends it.

A map that is replaced is backed up first, see [Backups](backups-and-standby-ha.md).

## Where it is kept

| What | Where |
|---|---|
| That the setup is done, language and theme | `settings.json` |
| That you have seen the tour | This browser only |

## Who can use it

An administrator. *Reset All* also asks you to confirm who you are, and an administrator who is limited to some customers can't use it.

## What is not supported

- *Reset All* deletes all settings, with the sign-ins for your devices and services, and the accounts with their PINs and phones. The server then asks for a new setup token and a new account. Accounts in a [Business Mode](business-mode.md) database stay there. Only the map is backed up: [export the settings](backups-and-standby-ha.md) first if you want them back.
- The scan covers one IPv4 network from /8 to /30.
- A screen that shows the wallboard or the 3D Flyby never opens the setup.

## Program files

- `modules/core/z9_admin_pin_routes.py`: The first setup, the API key, and whether signing in is required
- `modules/core/z9_onboarding_routes.py`: The setup wizard, and the reset of everything
- `modules/core/z9_modules.py`: Deployment profiles, and the switch of each module
- `modules/map/z9_demo_map.py`: The synthetic map of the demo
- `modules/rmm/z9_demo_fleet.py`: The synthetic customers, endpoints and tickets of the demo
