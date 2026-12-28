# First setup, demo and tour

Start with an empty map, a scan of your network, or a demo, and get to know the pages.

## Where in the UI

- The setup opens by itself after the first sign-in, as long as the map is empty.
- *Settings → Reset All & Start Setup Wizard* starts again from the beginning.
- *Tools → Interactive Tour* shows the tour again.

## What it does

- **Setup** asks for the language, the theme and your network, and then how to start:
  - *Load Sample Demo Network*: a small network to try things with.
  - *Enterprise Multi-Site Demo*: a head office with three floors and a branch.
  - *Scan My Network Now*: finds the devices of the network and places them on the map.
  - *Start with Blank Map*: only the internet and the router.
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

- *Reset All* deletes all settings, with the sign-ins for your devices and services. Only the map is backed up: [export the settings](backups-and-standby-ha.md) first if you want them back.
- The scan covers one IPv4 network from /8 to /30.
- A screen that shows the wallboard or the 3D Flyby never opens the setup.
