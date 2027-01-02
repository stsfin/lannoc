# Deployment profiles and module switches

Choose a deployment profile (*Home Lite*, *SMB IT*, or *Enterprise MSP*) or toggle individual modules on and off. Turning a module off hides its tabs and cards in the UI and closes its API routes on the server with HTTP `403` (`moduleDisabled`).

## Where in the UI

- *Settings → Customization & Modules → Deployment Profile & Modular Features*

## What it does

- **Profiles**: *Home Lite*, *SMB IT*, and *Enterprise MSP* set a matching group of module switches in one click. Toggling an individual switch switches the profile to `custom`.
- **What a switch does**: the module's tab and its cards in Settings go away, and its API routes answer HTTP `403` (`moduleDisabled`).
- **Main menu**: *SMB IT* and *Enterprise MSP* show the [sidebar](sidebar.md), *Home Lite* the tabs in the top bar.
- **Password manager**: with its switch off, one-time links and script tokens stop too. What is saved stays, still encrypted. See [password manager](password-manager.md#turn-it-off).
- **Core map always stays on**: `map` cannot be turned off.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Active profile, the profile chosen last, and per-module switches | `z9_modules.json` |

## What stays on

- The map, signing in, settings and backups.
- What more than one part of Z9 uses: fresh confirmations (step-up), tickets and the helpdesk, IT Glue, CMDB, Proxmox, smart plugs, the cable book, maintenance windows and notes on switch ports. With *PSA & Invoicing* off, IT Glue no longer syncs by itself.
- Shutdown sequences that are armed: a low UPS starts them also with *Automation Flows* off, where their tab is gone.
- With *RMM Agents* off, agents that are installed can't send results or take commands until it is on again. They are not removed. Scheduled scripts, scans, updates and password changes wait. So do flows and self-healing rules with *Automation Flows* off.

## Program files

- `modules/core/z9_modules.py`: Deployment profiles, and the switch of each module
- `modules/core/z9_ui_visibility.py`: Which tabs of the top bar are hidden
