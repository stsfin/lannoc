# Exporting and printing the map

Save the map as a picture, a list or a file for another tool, or print it.

## Where in the UI

*Map → Export ▾*

## What it does

| Item | What you get |
|---|---|
| *Export SVG*, *Export PNG* | A picture of the map, with the floor plan if it is shown |
| *Export CSV* | `lan-inventory.csv`: one line per device with addresses, room, vendor, status, services and notes. Excel opens it as it is |
| *Export Markdown* | A report with all devices and what is connected to each switch |
| *Health Report* | A page to print: devices online and offline, and how full the storage pools are |
| *Print Cable Labels* | A label for each confirmed cable, with its [ID](rack-designer-and-cables.md), the device and port at both ends and a QR code that opens the cable. Zigbee, Matter, virtual machines, VPNs and Wi-Fi have none. A Wi-Fi or mesh connection with a port number, or with a switch at one end, counts as a cable |
| *Download JSON* | `topology.json`: the map itself. *Edit → Import JSON* reads it back |
| *Export Bundle (.zip)* | The map with its pictures and history, for another Z9 server |
| *Printable Homelab Binder (PDF)* | A page with devices, racks and notes in a new window. Choose *Save as PDF* when you print it |
| *Ansible Inventory (.ini)* | The devices with an address, in groups, for Ansible |

The lists, reports and pictures show the map in your browser, with changes you have not saved yet. The bundle and the Ansible inventory come from the server.

## Who can use it

Everyone who sees the map. *Export Bundle* needs an administrator.

## What is not supported

- Connections that are not confirmed get no cable label.
- Labels with QR codes are on the *Rack* page, see [Rack designer and cables](rack-designer-and-cables.md).
- The binder opens in a new window. If the browser blocks it, allow pop-ups for Z9.
- Notes are part of the CSV file, the Markdown report and the binder. The binder also has the runbooks. Look through them before you give the file to somebody.

## Program files

- `modules/core/z9_report_files.py`: The network report as a PDF or XML file, without other programs
- `modules/map/z9_cable_labels.py`: Printable cable and rack labels: a QR code per device that opens it in the mobile view
- `modules/map/z9_port_matrix.py`: The port matrix: every cable with both of its ends, with QR codes for the labels
