# USB Guard

Blocks USB drives on a Windows or Linux endpoint, turns off all USB ports of a server, and keeps a log of the USB devices. **On a Mac only the log works**: blocking is not supported there.

## Where it is

*RMM → Deep Control & Apps → USB Guard*. Choose the endpoint at the top. The line below it says what the endpoint has confirmed, and whether something is still waiting for it.

## Block USB drives

| Button | What happens |
|---|---|
| *Disable USB Removable Storage* | USB sticks, disks and card readers no longer work. Keyboards, mice and printers do. |
| *Grant Temp USB Access (30 min)* | Drives work for 30 minutes. Then the endpoint blocks them again by itself, also after a restart. |
| *Re-Enable USB Storage* | Drives work again, and all ports that were turned off are on again. |

- **Windows**: the two drivers of USB drives (`USBSTOR` and `UASPStor`) are switched off. A drive that is in use keeps working until it is taken out.
- **Linux**: the drivers `usb-storage` and `uas` are blocked. A mounted drive has to be unmounted first. It does not work when the driver is built into the kernel; Z9 then says so.
- **macOS**: not supported until further notice. Z9 says so when you press one of the buttons, and sends nothing to the Mac. If the MDM that manages your Macs can restrict external drives, use that.

## Turn off all USB ports

*Disable ALL USB Ports* is for servers that nobody sits at. USB keyboards and mice stop working too. The endpoint must have the [role *Server*](enrolling-endpoints.md#server-or-workstation), and you have to tick the box.

The ports stay off after a restart, on Windows and on Linux. This covers what is plugged in already.

On Linux, Z9 refuses when it would cut the server off:

- a USB drive is mounted, for example the one the system runs from (many Raspberry Pis)
- a network connection runs over USB
- the system has no systemd, which turns the ports off again at every start

**To undo it**, press *Re-Enable USB Storage*. If the server no longer reaches Z9, sign in over the network: on Linux, run `systemctl disable z9-usb-off` and restart; on Windows, enable the devices under *Universal Serial Bus controllers* in the Device Manager. Do this also **before you remove the agent**, as nothing turns the ports on again afterwards.

## Log of USB devices

Tick *Keep a log of USB devices*. It is off at first, and set for each endpoint. It needs agent 6.0.0.

You then see what is plugged in now, and the last 50 events: *plugged in* and *taken out*. Each has the name, the maker and product number, and the serial number if the device has one.

- The agent looks every 10 seconds. Something that was plugged in for a shorter time can be missed.
- Z9 also notices what changed while the endpoint was off. The time is then that of the next report.
- What is plugged in when you turn the log on is not an event.
- The log says which devices a person uses. Tell the people who use the computer, and check the rules of your country and company.

## Where it is kept

| What | Where |
|---|---|
| Events, the last 500 of all endpoints | `rmm_usb_events.json` in the data folder |
| What is plugged in now | `rmm_usb_devices.json` in the data folder; deleted when you turn the log off |
| Linux: block, ports off | `/etc/modprobe.d/lannoc-usb-block.conf`, `/etc/systemd/system/z9-usb-off.service` |

## Permissions

Seeing the state needs the permission *RMM Read-Only* of your RMM role. Changing it needs *Agent Admin*, and blocking or allowing also asks for a confirmation: your PIN or password, a passkey or single sign-on. Every change is in the audit log.

## Program files

- `modules/rmm/z9_rmm_usb_guard.py`: USB guard: block and allow USB storage on an endpoint, and the server / workstation role it depends on
