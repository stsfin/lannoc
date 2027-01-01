# Smart plug power-cycle and powered device links

Hard power-cycle a hung modem, ONT or server through a Shelly Gen1/Gen2 smart plug or Home Assistant `switch.*` entity, and link plugs to the map devices they power so War Room device locks also protect their plugs.

## Where in the UI

- *⚡ Automation → WoL & Boot Sequences → Smart Plug Power-Cycle Automation*

## What it does

- **Power-cycle**: pick Shelly (IP) or Home Assistant (`switch.*`), set the OFF duration (2–30 seconds), and confirm to cycle power.
- **Powered device links**: link any smart plug target (IP or `switch.*`) to a device on the map, or unlink it. When a technician locks that device in the War Room, power-cycling the linked plug (manually, via self-healing, or from an automation flow) is blocked until the lock is released. On the page you can still choose to do it anyway.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Smart plug ↔ map device links | `v53_war_room.json` (`plugLinks`) |
| Optional per-node plug target | `topology.json` (`smartPlugTarget`) |

## What is not supported

- Power-cycling has been tested against synthetic HTTP responses; verify on your real Shelly / Home Assistant plug before relying on it for unattended recovery.

## Program files

- `modules/integrations/z9_smart_plugs.py`: Switching a smart plug off and on again, on a Shelly plug or through Home Assistant
- `modules/integrations/z9_tplink.py`: TP-Link plugs (Kasa and Tapo) and the TP-Link cloud
- `modules/automation/z9_power_actions.py`: Waking and switching devices
