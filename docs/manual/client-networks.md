# Client networks

Gives each network that you look after its own map and settings, and switches the server between them.

## Where in the UI

- *Settings → Business Mode (SQL Multi-User) → List of client networks*

## What it does today

- **Add and rename**: a network has a name and, if you like, its IT Glue organization ID. A new one starts with an empty map.
- **Switch**: after a question, the server works with the map and settings of that network. It stays so after a restart.
- **Sign-in**: accounts, single sign-on and Business Mode settings are the same in every network. They go along at each switch.
- **Delete**: ✕ deletes a network with its map and settings. The open one and the main one have no ✕.
- **Open pages**: a page that still shows another network loads the new map by itself. If it has unsaved changes, it keeps them and says so; they can't be saved over the map of the other network.

## Before you switch

- The switch is for the whole server and everybody who uses it.
- Alerts, flows, schedules and integrations are part of the settings. Those of the other networks don't run until you switch back.
- Endpoints, tickets, histories and logs are shared by all networks.

## Where data is stored

In the data directory:

- `workspaces/index.json`: the list. `workspaces/active.json`: which one is open.
- `workspaces/<id>/topology.json` and `settings.json`: the map and settings of one network. The backup to Google Drive includes them.
- The main network keeps its own `topology.json` and `settings.json`.

## Limits

- Two networks can't be open at the same time. Run a second Z9 server for that and [link it](federation-sso.md).
- It does not work in Business Mode, where the map is in the database.

## Program files

- `modules/core/z9_client_networks.py`: Client networks: each has its own map and settings file, and the server works with those of one of them
- `modules/core/business_mode.py`: Business Mode: accounts, security groups and sessions in a database, and saving the map without overwriting each other
