# Deployment profiles and module switches

Choose a deployment profile (*Home Lite*, *SMB IT*, or *Enterprise MSP*) or toggle individual modules on and off. Turning a module off hides its tabs and cards in the UI and closes its API routes on the server with HTTP `403` (`moduleDisabled`).

## Where in the UI

- *Settings → Customization & Modules → Deployment Profiles & Modules*

## What it does

- **Profiles**: *Home Lite*, *SMB IT*, and *Enterprise MSP* set a matching group of module switches in one click. Toggling an individual switch switches the profile to `custom`.
- **UI & API enforcement**: when a module switch (`rack_ipam`, `iot`, `services_view`, `stats`, `audit`, `flows`, `rmm`, `remote_desktop`, `patching`, `ops_radars`, `psa_billing`, `portal`, `integrations`, `dns_zones`, `devices`) is off, its tabs/cards hide and every routed API owned by that module answers HTTP `403` (`moduleDisabled`) without executing the handler.
- **Core map always stays on**: `map` cannot be turned off.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Active profile and per-module switches | `z9_modules.json` |

## What is not supported

- Routes declared as always-on (`module: None`, such as sign-in, settings, backups, and the map itself) stay available regardless of module switches.
