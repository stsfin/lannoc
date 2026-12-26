# Client Networks (Isolated Maps & Settings)

Switch between separate client networks, each with its own map (`topology.json`), devices, and integration settings.

## Where in the UI

- *Settings → Customization & Modules → Client Networks / Workspaces*

## What it does today

- **Create & Rename**: add a client network with a name and optional IT Glue Org ID.
- **Switch**: clicking *Switch* swaps the server's active `topology.json` and `settings.json` to that client network's own folder (`workspaces/<id>/`) while keeping your active sign-in and authentication settings intact.
- **Device count & active badge**: each network shows its own device count and an *Active* badge on the currently loaded one.
- **Safe deletion**: the active network cannot be deleted until you switch to another network (such as *Primary Network*).

## Where data is stored

- `workspaces/index.json` and `workspaces/active.json` in the data directory.
- Primary network (`default`): `topology.json` and `settings.json` in the data directory.
- Additional client networks: `workspaces/<id>/topology.json` and `workspaces/<id>/settings.json`.

## Limits

- Switching changes the active network for the server instance (single-server active context); concurrent multi-user viewing of two different client networks at the exact same time is not supported yet.
