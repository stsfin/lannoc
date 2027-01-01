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
- **CMDB from what Z9 already has** *(2027)*: *exists*: devices of the map, endpoints of RMM, warranty and serial numbers, racks, the cable book, IP addresses, a change log, and a comparison with NetBox, Snipe-IT and JSM Assets ([manual](manual/cmdb-sync.md)). Cables have a lasting ID and a QR code. *To do*: connect these parts instead of building a new store. One page for each item, whether device, cable, rack or endpoint, with a lasting ID, what it is connected to, what depends on it, and its history. The cable book and the cables of the map become one list. A missing or doubled ID is shown.

### rmm
- **System icons in the endpoint list** *(2027)*: *exists*: the page of an endpoint shows the logo of its system, and TrueNAS hosts have theirs in a badge in the list. *To do*: every row of the list gets an icon in front of the name: Windows, Linux, macOS, TrueNAS or network probe. All have the same width, so that the names stay in line.

### tickets

The [ticket desk](manual/ticket-desk.md) has a list, a page for each ticket and a page for new ones. The model for the next steps is Zammad ([tickets](https://user-docs.zammad.org/en/latest/basics/ticket-basics.html)).

- **Alerts for technicians while Z9 is closed** *(2027)*: *exists*: alerts about new tickets, and about notes that name you. While Z9 is closed, only administrators get them, on a paired phone or in the browser. *To do*: the same for technicians, limited to the tickets that they may see.
- **Own texts for the e-mails to customers** *(2027)*: *exists*: when an e-mail opens a ticket, the customer gets an automatic answer with the number, and another e-mail when the ticket is completed. Both can be turned off, but their text is fixed ([manual](manual/tickets-by-email.md)). *To do*: change the texts in the settings, with placeholders for the number, the title and the name of the customer, a preview, and a way back to the text of Z9. Also an e-mail with a text of its own when a technician enters a ticket for somebody who called, if the ticket has an e-mail address. On the page for a new ticket, a checkbox *Don't send notifications to the customer*: that ticket then sends neither this e-mail nor the one when it is completed. It can be changed later in the ticket.
- **HTML e-mails with a company logo** *(2027)*: *exists*: answers from a ticket go out as plain text, with the [signature](manual/tickets-by-email.md#answering) of the person who writes. *To do*: send them as HTML too, with the plain text beside it for programs that show no HTML. A signature for the whole company with a logo, colours and links, in which each person's name and phone number are filled in. The logo goes inside the e-mail, so that it shows without loading anything from the internet.
- **Text with formatting in tickets** *(2027, with the HTML e-mails)*: *exists*: notes and answers are plain text, and the page shows an e-mail that came in as text only. *To do*: an editor that shows the text as it will look (WYSIWYG), with bold, lists, links and pictures. The same formatting in the e-mail to the customer, and in the ticket when somebody reads it. E-mails that come in are shown with their formatting, but without scripts, and pictures from the internet load only when asked.
- **How the AI writes to customers** *(2027)*: *exists*: *Role and rules for the AI* guides the chat, flows, reports, summaries and drafts, but not the writing tools in tickets, whose texts go to customers. *To do*: a field of its own for those texts, such as the name of the company, a formal or informal tone, and words to use or avoid. Also a field for how long Z9 waits for the AI, which only the API can set now, and a button that brings back the standard text of the role.
- **Knowledge base** *(2027)*: *exists*: the runbook wiki under *RMM*, with instructions for technicians that can belong to a customer or a device, tags, a search and an encrypted field for a password. *To do*: make it a knowledge base: categories, pictures, and a link from a ticket to the article that solved it. An article is a draft, for technicians only, or for customers. Customers read theirs in the customer portal, each only what is meant for them, and a technician puts one into an answer with a click. Passwords in an article never reach a customer.

### packaging
- **Move from the Microsoft Store version to a server** *(2027)*: *exists*: the Store version runs only while somebody is signed in to Windows and can't run as a service ([manual](manual/microsoft-store.md)). The installer from GitHub can, and it copies the data of an ordinary installation, but not that of the Store version ([manual](manual/windows-server.md)). *To do*: a guided move that takes map, accounts and settings along. On the same computer, the installer finds the data of the Store version and offers to copy it. For another computer, Z9 makes one file that the new server takes at its first start. At the end it says what is left to do: point agents and phones to the new address, and remove the Store version.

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
