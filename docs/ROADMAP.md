# Roadmap

New features for Z9: what is planned, what is on hold, and what will not come. An item moves to the [changelog](../CHANGELOG.md) when it ships; its UI text and manual page change in the same commit.

What is built but still has to be tried on real devices is in [TO-TEST.md](TO-TEST.md).

## Planned

### map
- **DYMO printers without DYMO Connect** *(January 2027)*: *exists*: the print studio prints on a LabelWriter through the *DYMO Connect* app on the computer where the browser runs ([manual](manual/rack-designer-and-cables.md)). *To do*: the Z9 server sends the label to the printer itself, so that printing works from any browser, also on Linux and on a phone. [dymon](https://github.com/minlux/dymon) (MIT licence) shows how:
  - LabelWriter Wireless: over the network, TCP port 9100. The label goes there as a picture with a few short commands around it, so Z9 needs no extra package. The connection is not encrypted.
  - LabelWriter 550: the same commands over USB, but the printer must then be connected to the Z9 server. It still takes only rolls made by DYMO.
  - LabelWriter 450: slightly different commands.
- **Guest Wi-Fi vouchers on a label printer** *(2027, after the DYMO printers above)*: *exists*: one guest password for everybody, with a poster and a QR code ([manual](manual/guest-wifi.md)). *To do*: a voucher for each guest, with a time limit, made by a UniFi controller with a guest portal, and printed as a small label: network, code and how long it is valid. One click in Z9 makes and prints it, so the front desk needs no access to the controller. A real button next to the printer could come later. The idea is from a [Raspberry Pi with a button and a LabelWriter 450](https://community.ui.com/questions/RPI-Dashbutton-Turn-RaspberryPI-with-Dymo-LabelWriter-into-a-Vouchermachine/64f32ca7-2f1c-4362-a3cd-0b811ea142cb). Its code has no licence and is ten years old, so only the idea is of use.
- **IT asset management (ITAM)** *(2027)*: *exists*: a page for each item in the CMDB with its owner and lifecycle stage ([manual](manual/cmdb.md)), serial number, price, purchase date and end of warranty for devices on the map, with a replacement forecast and a CSV export ([manual](manual/asset-register.md)), warranty dates of computers from their maker ([manual](manual/hardware-warranty.md)), and the list of installed programs on each endpoint. *To do*:
  - Who has it: a person, or a customer and site, with the dates it was handed out and returned, and a history.
  - A heading of its own in the sidebar, below the CMDB.
  - Status from purchase to disposal: the stage is set by hand today, without a date. A device deleted from the map takes its entry with it. A retired one has to stay, with the date and how it was disposed of.
  - Things without a network address, such as monitors, docks, phones and spare parts, and how many are in stock.
  - Software licenses: how many were bought, until when, what they cost and who has one, compared with the programs found on the endpoints. Z9 warns before a license ends and when more are in use than bought.
  - Depreciation: the value today, from the price, the purchase date and the years of use.
  - One set of dates: the asset register takes over the warranty that was looked up at the maker. Today it has to be entered there by hand.

- **Everything links to everything** *(2027)*: *exists*: the page of an item in the CMDB shows its tickets, incidents, articles, owner, dependencies and history ([manual](manual/cmdb.md)). *To do*: the same links on every page that is about the item: the endpoint in RMM, the device on the map, the rack, and the article in the knowledge base, which should list the items that link to it.

### automation
- **Blocks for the CMDB in flows** *(2027)*: *exists*: flows can open tickets, and the CMDB has an API ([manual](manual/cmdb.md#permissions)). *To do*: blocks that create and update items: owner, stage, specifications, configuration and dependencies. And one that looks an item up, so that later blocks can use its details, for example to open a ticket for its owner.

### core
- **Live sync to the standby server** *(2027)*: *exists*: the main server sends an encrypted copy of the map, the endpoints, the tickets, the golden templates and the accounts every 15 minutes, or when somebody presses the button ([manual](manual/backups-and-standby-ha.md)). What changed since the last copy is lost if the main server fails. *To do*:
  - Send each change within seconds, and only what changed. If the standby server was away, it catches up by itself, and the full copy on a schedule stays as a check.
  - Also send what is missing today: racks, the cable book, the CMDB, the knowledge base with its files, files of tickets, incidents and the settings. Passwords and keys in them have to be readable on the standby server.
  - Show on both servers how far behind the copy is, and alert when it stops.
  - Make clear which server is in charge. Only that one scans, sends alerts and e-mails and runs flows, so that nothing happens twice.
  - The way back: when the main server returns, it first gets what changed on the standby server, and doesn't overwrite it with its older data.
  - Try it with two real servers. So far the copy has been tested with synthetic data only.

### rmm
- **Tickets and articles on the page of an endpoint** *(2027)*: *exists*: the tickets of an endpoint are on its page in the CMDB. *To do*: show them, and the articles linked to it, on its page in RMM. Below them similar tickets and articles, by the alert, the model or the program, to help find a fix that is already known.
- **System icons in the endpoint list** *(2027)*: *exists*: the page of an endpoint shows the logo of its system, and TrueNAS hosts have theirs in a badge in the list. *To do*: every row of the list gets an icon in front of the name: Windows, Linux, macOS, TrueNAS or network probe. All have the same width, so that the names stay in line.

## Deferred

Items deliberately on hold until a prerequisite, certificate, or user demand arrives.

- **Sign-in for the web versions of Claude, ChatGPT and Gemini** *(core)*: *exists*: AI programs that can send a header, such as Claude Code, read Z9 over MCP with an API token ([manual](manual/mcp-server.md)). *To do*: a sign-in over OAuth for AI services that run on the web. They also need an address with HTTPS that can be reached from the internet, so this is off unless somebody turns it on, and it must not open the rest of Z9. Check first what each of the three asks for.
- **The same for iPhone** *(automation)*: Apple lets an app wait for alerts in the background only over its own push service, and apps can't simply be installed from a file. To be thought about after the Android app.
- **Stop publishing the agents as `lannoc-agent-*`** *(packaging, deferred until notice)*: *exists*: since v5.33.0 every release has the agents as `z9-agent-*` and, with the same content, as `lannoc-agent-*` (`.github/workflows/rust-agent-release.yml`). Servers and installers since v5.33.0 take the new name; older ones only know the old one. *To do*: drop the old name when no server older than v5.33.0 is left.
- **Signed Windows and macOS agent builds** *(packaging)*: *exists*: the Windows installer workflow signs the installer and `Z9.exe` when a certificate is set; the agent builds are not signed. *To do*: sign the Windows agent. Sign and notarise the macOS agent with a Developer ID (`notarytool`), so macOS keeps privacy permissions across updates; that waits on buying the certificate.
- **Move installed servers and endpoints to the new names** *(packaging and rmm, from batch 7 of the [rename plan](RENAME-PLAN.md))*: *exists*: new servers get the new folder and service names, older ones keep theirs ([manual](manual/old-names.md)). *To do*: a move of `/opt/lannoc`, `/var/lib/lannoc` and `LAN NOC`, tried on each system. The agents come last: the service `LANNOCAgent`, the folders `LAN-NOC-Agent` and `/etc/lannoc-agent`, and *Name of the Mac app* below. A new endpoint still gets the old names, because the removal, the update and the server look for them.
- **Name of the Mac app** *(rmm, together with signed macOS agent builds)*: rename *LAN NOC Agent* to Z9: the app folder, its question to the user, the lists in the system settings, and the steps in the Remote Desktop guide. Installed Macs need a move from the old folder. macOS may then ask for *Screen Recording* and *Accessibility* again on every Mac, so do it once, best together with a signed agent.
- **USB Guard on a Mac** *(rmm)*: blocking USB drives is written in the agent and the server, but switched off (`MAC_BLOCK`) until it has been tried on a real Mac. The log of USB devices works there ([manual](manual/usb-guard.md)).
- **Delete the files of releases before 6.0.0** *(packaging, not before spring 2027)*: *exists*: 206 releases with about 2.5 GB of files that get no fixes any more. *To do*: a workflow, started by hand, that first lists what it would delete. Release texts and git tags stay. Keep the files of 5.36.0 (WinGet), 5.40.0 and 5.42.0 (upgrade tests in the builds), or change those first. It can't be undone, and nobody can go back to such a version afterwards.

- **Labels on Brother printers** *(map)*: *exists*: the print studio prints labels for devices and cables on paper and on a DYMO LabelWriter ([manual](manual/rack-designer-and-cables.md)). A DYMO needs an app on the computer where the browser runs. *To do*: Brother QL and PT printers. Those in the network can get the label straight from the Z9 server, so printing works from any browser, also on Linux and on a phone, and with Z9 in Docker. Tape of the PT series suits cables. [brother-label](https://pypi.org/project/brother-label/) knows 22 models, over the network and USB. To decide first: it is under the GPL and Z9 under the MIT licence, so it can't simply be shipped with Z9. Either the user installs it and Z9 starts it as a program of its own, or Z9 speaks the printers' language itself, from Brother's documentation.
- **Send 3D tags straight to a Prusa printer** *(map and iot)*: *exists*: *3D Tags* makes 3MF and STL files, and the PrusaLink card uploads G-code and starts a print. *To do*: the step between them, slicing. The button shows only when a PrusaLink printer is set up, and starting the print is a choice of its own with a question. What we found out:
  - PrusaSlicer without its window, installed on the Z9 server, with settings exported by the user: the best way so far, and it knows several filaments.
  - A link that opens the file in PrusaSlicer (`prusaslicer://open?file=…`): PrusaSlicer takes it only from websites that Prusa has approved, so not from somebody's own Z9 server.
  - [3D-Printer-Slicer-API](https://github.com/hajdu-patrik/3D-Printer-Slicer-API) runs PrusaSlicer and OrcaSlicer behind a web API. Its licence is proprietary, so it can't be part of Z9 and its code can't be copied. It also turns every file into one STL first, so the second filament is lost.
  - [PySLM](https://github.com/drlukeparry/pyslm) is made for metal printers with a laser. It gives layers and laser paths, not G-code for a filament printer.

## Not planned

Possible, but nobody works on it until someone needs it.

- **Update cache for sites without internet** *(rmm)*: everything would have to be downloaded in advance, which is a much bigger job. The cache keeps only what somebody has asked for. Waits until someone needs it.

## Not possible

As far as we know from what the makers document.

- **Update cache for Alpine** *(rmm)*: `apk` knows one address for each repository, so updates would fail whenever the cache is off. The agent does not run there either, because it needs systemd.
- **Update cache for Snap and RHEL** *(rmm)*: Snap talks only to Canonical's store, which has a proxy of its own, and the packages of RHEL need the certificate of a subscription.
- **Apple updates from a Windows or Linux server** *(rmm)*: Apple devices find a cache through Apple's own servers, where only the *Content Caching* of a Mac registers. A Mac with the role server does it ([manual](manual/update-cache.md)).
