# Off-Hours Power Schedules

Works out what switching devices off outside working hours would save. If you want, Z9 also switches them off and wakes them again.

## Where in the UI

- *Settings → Automation & Power → Off-Hours Power Savings Calculator*

## How it works

- **Savings**: each schedule shows kWh and cost per month and CO₂ per year, from the watts and hours that you type.
- **Automatic switching**: off until you tick *Switch devices automatically* for a schedule. Z9 asks for a fresh confirmation then. Your account needs the right to run scripts in RMM.
- **Switching off**: through the Z9 agent on the computer, with 60 seconds of notice. So it works only for computers with the agent and *Remote Exec* on.
- **Waking**: with Wake-on-LAN. The computer's MAC address must be known, and waking must be allowed in its BIOS and network card.
- **Preview**: shows what would happen to each device now, without switching anything.

To change a schedule, delete it and add it again.

## When a device is left alone

- With *Skip devices in use* ticked: somebody is signed in, or the processor is at 25 % or more. Both come from the agent's last report. A user who left without signing out counts as signed in.
- Somebody has locked the device in the War Room.
- The computer is offline. The command isn't kept for later, so nobody's computer turns off when they start it in the morning.

## Good to know

- Devices are named by MAC address, by their name on the map or by the computer name in RMM.
- Times are the server's local time. Each time runs once a day, up to 10 minutes late if the server was busy or restarting. After that it is skipped until the next chosen day.
- Don't list the computer that Z9 runs on: once it is off, nothing wakes it.
- The days count for both times. A device that goes off on Friday evening and isn't listed for Saturday stays off until the next chosen day.
- Every real run is written to the compliance log.

## Where data is stored

- `v61_green_energy.json` in the data directory.

## Limits

- Tested with synthetic agents, not yet with real computers.

## Program files

- `modules/automation/z9_power_schedule.py`: Off-hours power schedules: the savings, and switching computers off and on
- `modules/automation/z9_wake_schedules.py`: Wake-on-LAN groups and schedules
