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

### core
- **Help button: missing topics and links to the manual** *(2027)*: *exists*: the **?** button shows a short guide for the tab, settings category, window or device you are looking at, in every language. *To do*: compare the guides with everything that has come since, write the missing ones and correct those that are out of date. Every guide gets a link to its page in the [manual](manual/README.md).

### rmm
- **System icons in the endpoint list** *(2027)*: *exists*: the page of an endpoint shows the logo of its system, and TrueNAS hosts have theirs in a badge in the list. *To do*: every row of the list gets an icon in front of the name: Windows, Linux, macOS, TrueNAS or network probe. All have the same width, so that the names stay in line.

### tickets

The [ticket desk](manual/tickets-by-email.md) shows every ticket with its whole conversation and a field for an answer, one below the other. With many tickets that is hard to read, and it is easy to write into the wrong one. These items change that. The model is Zammad ([tickets](https://user-docs.zammad.org/en/latest/basics/ticket-basics.html)).

- **List of tickets, and one page for each** *(2027, first)*: *exists*: queues such as *My tickets* and *Unassigned*, state, priority, *Assigned to*, and the AI summary beside each ticket. *To do*:
  - The list shows only number, title, customer, state, priority, who has it, last contact and created. The queues with their counts stand on the left. Columns can be sorted, and there are pages.
  - Tick several tickets to assign them, or to close them with a reason such as spam or duplicate. The reason stays in the ticket.
  - A click opens one ticket on its own page: the conversation in the middle, its fields on the right, the answer below. Only there can you write. Text that isn't sent yet stays with its ticket, and Z9 asks before it is thrown away.
- **New ticket on its own page** *(2027, with the list)*: *exists*: a title, a priority and a description above the list. The ticket gets the customer that is chosen in the sidebar. *To do*: a page with customer and site, needed for billing, and with endpoint, requester, priority and assignee. For a chosen customer it shows the open tickets, so that none is opened twice.
- **How a ticket came in** *(2027, with the new page)*: *exists*: e-mails, the customer portal, alerts, flows and *support request* in the tray icon of the Windows agent open tickets. The tray's request has the customer of that computer. *To do*: show and filter by the way in: phone (they called, or we did), e-mail, tray, portal, alert, in person. For a new ticket you choose it. *Send e-mail* sends the first message to the customer.
- **Merge, split and link tickets** *(2027, after the page of a ticket)*: *to do*:
  - [Merge](https://user-docs.zammad.org/en/latest/advanced/ticket-actions/merge.html): a duplicate gives its messages to the other ticket and is closed with a link to it. Later e-mails to the duplicate go to the other one. Tickets of two customers can't be merged.
  - [Split](https://user-docs.zammad.org/en/latest/advanced/ticket-actions/split.html): one message starts a new ticket for a second problem, with a link both ways.
  - [Link](https://user-docs.zammad.org/en/latest/advanced/ticket-actions/link.html): related tickets, or one above others, for example for an outage that many report.
- **Checklists with templates** *(2027, after the page of a ticket)*: *to do*: templates come first: build a list once, such as for a new employee, a new server or a monthly visit, and add it to any ticket. A flow or a kind of ticket can add one by itself. In the ticket, tick items off, add, rename and sort them; who ticked what and when is kept. An item can be another ticket and is done when that one is closed. The list of tickets shows the progress, such as 3 of 7, and Z9 asks before it closes a ticket with open items ([example](https://user-docs.zammad.org/en/latest/extras/checklist.html)).
- **Ticket dashboard** *(2027, after the list)*: *to do*: my numbers beside the average of everybody: time until the first answer, tickets I have, in progress, over their time limit, and reopened. Also tickets by the way they came in, and a list of what happened last. Z9 must first keep when a ticket was answered, closed and reopened.
- **Pending until, tags and mentions** *(2027, after the page of a ticket)*: *exists*: the state *pending*, without a date. *To do*: a date on which the ticket comes back or closes by itself, tags with suggestions, and *@name* in a note, which tells that person.
- **More AI help in tickets** *(2027, last)*: *exists*: summary, open questions, upcoming events, mood, writing help and better titles with the local AI. *To do*, after [Zammad's](https://user-docs.zammad.org/en/latest/extras/ai-features.html): suggest pages of the wiki that fit the ticket, draft a wiki page from a solved ticket for a person to check, and writing tools with your own instructions.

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
