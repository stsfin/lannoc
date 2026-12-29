# Adding devices and checking what is online

Put devices on the map by hand or from what a scan found, and check which ones answer.

## Where in the UI

- **Map → Edit → Add Device**: a device by hand.
- **Scan** in the top bar: checks what is online.
- **From a phone**: Z9 Companion scans the Wi-Fi it is in and adds what is new. See [its manual](android-companion.md#compare-with-the-map).
- **New Unmapped Devices**: the box on the map that appears after a scan found something new.

## What it does

- **Scan**: checks the known devices in a few seconds and updates their state. It says how many came online or went offline.
- **New Unmapped Devices**: lists what the scan found whose MAC address is not on the map.
  - *Add to Map* puts the device in a free place, guesses its category from the vendor and the host name, and draws a connection to the router marked *New?*. It stays *unapproved* until you confirm it.
  - A device with a random MAC address, usually a phone, goes to the room *Mobile*.
  - *Dismiss* and *Clear* hide devices only until the next scan finds them again.
- **Add Device**: name, category, icon, room, vendor, notes, addresses and the device it is connected to.
  - Several addresses are separated by a space or a comma.
  - The buttons for a Raspberry Pi, a Proxmox VM, a Docker host and a smart plug fill in the usual values.
  - With an uplink, the new device is placed below it and connected with a cable.
- A device that may already be on the map under another MAC address opens a question about merging. See [what follows a device's MAC address](mac-address-binding.md).

Press *Save* afterwards: new devices are changes to the map like any other. See [editing and saving the map](map-editing.md).

## Where it is kept

The devices are in `topology.json`. The list of new devices is not saved in the map: each scan makes it again.

## Who can use it

Only an administrator can add devices. Without that right the page asks you to sign in.

## What is not supported

- A device added by hand has no MAC address, so it does not follow a changed IP address until you add one or a scan finds it.
- A dismissed device cannot be ignored for good.
