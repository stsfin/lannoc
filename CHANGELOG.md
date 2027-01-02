# Changelog

All notable changes to **Z9 Control Center** *(formerly LAN NOC)* are documented in this file.

## [Unreleased]

### Added & Changed
- **Password Manager**: your own passwords under *My passwords* in the menu with your name, and those of the team under *Team passwords* in the sidebar. Your browser encrypts them, the server cannot read them. It needs HTTPS. Nobody outside the project has checked the encryption yet. See [the manual](docs/manual/password-manager.md).
- **Team Folders**: folders and passwords are in one list, and each folder has rights for groups and people: use, read, edit or manage. Administrators make the folders, and can allow others to, such as a team leader. See [the manual](docs/manual/password-manager.md#team-folders).
- **One-Time Codes, Addresses and Notes**: an entry can have the key of an authenticator app, and then shows its one-time code. It also has the address of the website, notes, older versions and a date for the next change. See [the manual](docs/manual/password-manager.md#the-list).
- **Import of Passwords**: from any CSV file, also of Excel with headings of your own, and from Bitwarden. See [the manual](docs/manual/password-manager.md#import).
- **One-Time Links**: send a secret to somebody without an account. The link works once, or up to five times. See [the manual](docs/manual/password-manager.md#one-time-links).
- **Secrets and Certificates of CMDB Items**: keep passwords, license keys and certificates with their private key at the item they belong to. Only people with a right to their folder can open them. See [the manual](docs/manual/password-manager.md#certificates).
- **Accounts for Passwords Only, and Script Tokens**: somebody in the group *Passwords only* uses the passwords shared with them and sees nothing else of Z9. A script reads chosen folders with a token. See [the manual](docs/manual/password-manager.md#script-tokens).
- **Password Manager Can Be Turned Off**: an administrator does that for everybody under *Settings → Customization & Modules*. Nothing is deleted. See [the manual](docs/manual/password-manager.md#turn-it-off).
- **CMDB Blocks in Flows**: *Flows* now includes *CMDB Lookup Item*, *CMDB Create Item*, and *CMDB Update Item* blocks to look up CMDB details into `{{cmdb.*}}` variables for later blocks (such as opening a ticket for the owner), create items, and update owner, stage, specifications, configuration and dependencies. See [the manual](docs/manual/flow-builder.md).
- **Tickets & Knowledge Base on Endpoint Pages**: *RMM → Endpoints* now has a *Tickets & KB* tab on each endpoint showing its linked tickets and articles, plus suggested similar tickets and KB articles matched by active alerts, hardware model/OS, or installed software. See [the manual](docs/manual/managing-endpoints.md#tickets--kb-on-an-endpoint).
- **CMDB**: one list of all devices, endpoints, racks and cables that Z9 knows, with a page for each and a heading of its own in the sidebar. It shows what the item is connected to, what fails with it, and its history. An endpoint and its device on the map are one item. See [the manual](docs/manual/cmdb.md).
- **Applications, Services, Cloud and Your Own Types**: add operating systems, applications, databases, business services, cloud resources and SaaS to the CMDB, and make types of your own for anything else. See [the manual](docs/manual/cmdb.md#items-and-types-of-your-own).
- **Owner, Stage and Configuration**: every item can have an owner, a technical contact, a team, a lifecycle stage, technical specifications and its configuration, with links to articles in the knowledge base or to web addresses. See [the manual](docs/manual/cmdb.md#owner-stage-specifications-and-configuration).
- **Dependencies**: write down what an item runs on or uses. The page of a server or switch then also shows the databases and services that stop with it. See [the manual](docs/manual/cmdb.md#dependencies).
- **CMDB Items in Tickets**: attach items to a ticket, or start a ticket from the page of an item. The item shows all its tickets and incidents. See [the manual](docs/manual/ticket-desk.md#items-of-the-cmdb).
- **Incidents with Items and Tickets**: attach items to an incident, link it to a ticket or make a ticket from it. See [the manual](docs/manual/incident-log.md#devices-items-and-tickets).
- **IDs That Stay**: every item has an ID that does not change, and a QR code that opens its page. You can give it an ID of your own instead. Double IDs, double serial numbers and links to something that is gone are listed under *To check*. See [the manual](docs/manual/cmdb.md#ids).
- **One List of Cables**: the cables of the map and the cable book are now one list, and you can add wall jack, patch panel, room and notes to a cable of the map. Entries with the same ID or switch port are joined by themselves. See [the manual](docs/manual/cmdb.md#one-list-of-cables).
- **CMDB with the Sidebar**: with the tabs in the top bar, the CMDB is off until you turn it on under *Settings → Customization & Modules*. See [the manual](docs/manual/cmdb.md#where-it-is-in-the-ui).
- **CMDB in the Database**: what you write in the CMDB is kept in the database of Business Mode, or in the SQLite database that comes with Z9. Z9 recommends an external database before you start, and takes the data along when you change to one. See [the manual](docs/manual/cmdb.md#where-the-data-is-kept).
- **CMDB on the Standby Server**: the copy for the standby server now has what you write in the CMDB too.
- **ITAM: Assets, Stock and Licenses**: a new heading in the sidebar for what you own. Hand equipment to a person or a customer, take it back, and see who had it and when. With the tabs in the top bar, it is off until you turn it on. See [the manual](docs/manual/itam.md).
- **Permissions for the CMDB and ITAM**: security groups now decide who may see or change them. Technicians see neither page until you allow it, administrators see both. See [the manual](docs/manual/accounts.md#who-may-use-the-cmdb-and-itam).
- **Accounts for Finance**: somebody in the new group *ITAM* sees equipment, prices, stock and licenses, and nothing else of Z9. The group *CMDB & ITAM* does the same for both pages. With single sign-on, Z9 takes such a group from the sign-in service by its name. See [the manual](docs/manual/itam.md#permissions).
- **Price, Supplier and Value Today**: each item has its price, supplier, invoice number and warranty. Z9 takes an equal part off the price every month and shows what it is worth today. See [the manual](docs/manual/itam.md#value-today).
- **Equipment Without a Network Address**: add computers, monitors, docking stations, phones, accessories and spare parts as items of their own, or count small things such as patch cords in the stock, with a minimum. See [the manual](docs/manual/itam.md#stock).
- **Software Licenses**: how many you bought, until when, and who has one, compared with the programs on the endpoints. Z9 warns 30 and 7 days before a license ends, and when more are in use than you bought. See [the manual](docs/manual/itam.md#software-licenses).
- **Removed Devices Stay on Record**: a device that you delete from the map keeps its entry with price, owner and history until you dispose of it or delete it there. See [the manual](docs/manual/itam.md#what-stays-when-a-device-is-gone).
- **Lifecycle Stages with Dates**: Z9 keeps the date of each change of the stage.
- **Asset Register Uses the Maker's Dates**: the purchase date and warranty that were looked up at the maker no longer have to be entered by hand. See [the manual](docs/manual/asset-register.md).
- **Licenses in the Expiry Calendar**: the calendar also shows the end of software licenses and the warranty of all equipment. The alert switch *SSL Expiry* is now called *Certificates and licenses*.
- **Device Icons in the Endpoint List**: each row shows an icon for the type of device, such as server, virtual machine, laptop or network probe. The icon and the status dot can be turned off under *Columns*. See [the manual](docs/manual/managing-endpoints.md).
- **Label Printers**: the Z9 server now prints on a DYMO LabelWriter by itself: on a Wireless, 550 Turbo or 5XL over the network, and on a 550 or 450 by USB at a Linux server. So labels can be printed from any browser, also on a phone. Not tried with a real printer yet. See [the manual](docs/manual/label-printers.md).
- **Guest Vouchers**: make a code for one guest on your UniFi console and print it as a small label, with the network, the code and how long it is valid. The front desk needs no sign-in of the console. Tested only with a synthetic console so far. See [the manual](docs/manual/guest-wifi.md#guest-vouchers).
- **More in the Device History**: it now also shows changes of the name, serial number and ID.

### Fixed
- **Names and Rooms of Smart Plugs**: the list of plug readings showed IKEA DIRIGERA and Homey plugs without their room, and some only with the name of the product. It now shows the room and the name you gave them, sorted by room. See [the manual](docs/manual/smart-plug-meters.md#what-it-does-today).
- **Device Search in Self-Healing Rules**: the field for the device offered nothing and took only the exact name. It now searches the devices of the map while you type. See [the manual](docs/manual/self-healing.md#add-a-rule).
- **Language Editor**: searching, saving, exporting and importing your own texts under *Settings → Customization & Modules* did nothing. They work again.
- **Cable Book Missing in Off-site Backups**: the off-site backup now also contains the cable book and the history of devices. Make a new backup after the update.
- **Serial Numbers and Prices Lost**: what you saved in the asset register could disappear when another browser with an older copy of the map saved it. That browser now gets the newer map first.
- **Type and Color in the Cable Book**: an entry without a type or color was saved as a blue Cat6A cable. The fields now stay empty.

## [6.2.1] — 2027-01-01

### Added & Changed
- **Files in Tickets**: files that customers attach to their e-mails are now saved with the ticket and can be downloaded there. Before, the ticket had only their names. You can also attach files to answers, notes and new tickets. See [the manual](docs/manual/tickets-by-email.md#answering).
- **Formatting in Tickets**: write with bold text, lists, links and pictures. E-mails of customers show as they were written, without scripts, and pictures on the internet load only when you ask for them.
- **Company Signature with Logo**: e-mails from tickets go out with formatting and one signature for the whole company, in which Z9 fills in each person's name and phone number. Set it under *Settings → Email*. See [the manual](docs/manual/tickets-by-email.md#signature).
- **Own Texts for E-mails to Customers**: change what Z9 writes when a ticket is opened or completed, under *Settings → Email*, with the number, the title and the customer's name filled in. See [the manual](docs/manual/tickets-by-email.md#texts-of-the-e-mails-to-customers).
- **Ticket Number After a Call**: Z9 can also send the customer the number when a technician enters the ticket. It is off until you turn it on.
- **Tickets Without Notifications**: a checkbox on a new ticket, and later at its side, keeps Z9 from sending the customer anything by itself.
- **Tickets in the Reports**: a new report shows opened and completed tickets, those over their time limit, the hours until the first answer and until completion, and how the tickets came in. Open it under *Report library & schedules*, or have it sent each day, week or month, for one customer or all. See [the manual](docs/manual/war-room-alerts-and-reports.md#the-ticket-report).
- **Ticket Alerts for Everybody While Z9 Is Closed**: technicians without administrator rights can now get alerts about tickets in their browser and on their paired phone when no page is open. They get only tickets that they may see. Other alerts stay with administrators. See [the manual](docs/manual/web-push.md#which-alerts-you-get).
- **Knowledge Base**: the Runbook Wiki is now a knowledge base with a page of its own in the sidebar. *Internal* articles are for technicians, and customers read the *Public* ones for them in the customer portal. Articles have categories, pictures and formatted text, and drafts stay with the technicians. See [the manual](docs/manual/knowledge-base.md).
- **Editor for Articles**: articles are written in the editor of the tickets, with pictures in the text, headings and commands. *Paste as Markdown* takes Markdown text or a file with its formatting, tables and lists in lists too. See [the manual](docs/manual/knowledge-base.md#what-it-does).
- **Articles in Tickets**: a technician can put a public article into an answer, or link the article that solved the ticket.
- **Move from the Microsoft Store Version to a Server**: *Move to a server…* on the card *Microsoft Store App* shows the way. On the same computer, the Windows installer offers to copy the data of the Store version. For another computer, Z9 makes one encrypted file with everything, and the new server takes it on its first-start page. See [the manual](docs/manual/microsoft-store.md#moving-from-the-store-version-to-a-server).

### Fixed
- **Sign-in to the Customer Portal**: browsers could not sign in to a customer portal or to a status page with a password, and could not send a ticket from the portal. Z9 refused the form with *Cross-origin request refused*.
- **Empty Space in the Customer Portal**: with many tickets, the other cards of the page became as tall as the list. Each card now has the height of its content, and long lists scroll.
- **Files of Large E-mails**: Z9 read only the first 3 MB of an e-mail, so files behind a large one were missing from the ticket without a word. It now reads 40 MB.
- **Quiet Hours for Ticket Alerts**: alerts about tickets reached phones and browsers also in the quiet hours. They now show only in open pages then.
- **Ticket Alerts Shown Twice**: a browser that gets alerts while Z9 is closed showed ticket alerts twice when a page was open.
- **English Words in Reports and Pages**: texts that the server writes itself, such as reports and e-mails, had single English words in other languages. The server did not read all entries of the language files.
- **Language of the Last E-mail**: the e-mail about a completed ticket went out in the language of the server. It now has the language of the customer, like the one with the ticket number.
- **Sign-In Page Stayed on "Loading…"**: if the browser did not load the page anew after the sign-in, the sign-in page stayed in front. After 2.5 seconds Z9 now goes on without the reload.
- **Map on Small Screens**: at 1280 × 800 the buttons at the bottom of the map lay on each other and on the devices. They now move out of each other's way, and only two links between floors are shown, with the rest behind a button.
- **Arabic and Urdu**: in the side menu the icons lay on the names, and the arrows of closed groups pointed the wrong way.
- **Switching the Language**: the titles under *Language & display* stayed English, and some texts at the top of the page kept the old language until a reload.
- **Update Cache on Linux**: endpoints that were installed without *Remote Exec* and got it later could not change the settings of `apt`, `dnf`, `zypper` and `pacman`. Run the installer on them once more.
- **Remote Exec of an Enrollment Token**: an install link without `exec=1` ignored that its token allows *Remote Exec*. It now does what the token says, and `exec=0` still turns it off.
- **Screen Recording on a Mac**: after the agent had updated itself, macOS showed the permission as on although it no longer counted. The agent now signs its app again and resets the permission, so that macOS asks anew.
- **Writing Files Through the API**: a write without `"final": true` was answered like a finished one, but the file was not there yet. The answer now says so.
- **Black Picture in Remote Desktop**: over the direct connection (WebRTC), a screen on which nothing moves stayed black. The agent now sends a whole picture at the start, and a still one again every second.
- **Decoy Ports and Windows Firewall**: the firewall kept computers in the network from reaching the decoy ports. The agent now adds a rule for just these ports and removes it with them. Where *Remote Exec* is off, the card warns instead.
- **Empty Space in Windows**: some windows, such as the templates of checklists and the draft of an article by the AI, had large gaps between their parts.
- **"What's New" in the Microsoft Store**: the Store still got an old text with 6.2.0, because reading the new draft failed once. The release build now tries several times.

## [6.2.0] — 2027-01-01

### Added & Changed
- **Proxmox Hosts in the Endpoint List**: every node of your Proxmox hosts and clusters is in *RMM → Endpoints*, without an agent. Its page shows the load, storage, disks, updates, failed tasks, virtual machines and containers. A token that can only read is enough. See [the manual](docs/manual/proxmox-hosts.md).
- **Connection for Other AIs (MCP)**: an AI program such as Claude Code can ask Z9 about devices, alerts, outages, tickets, endpoints and hosts. It signs in with an API token, can only read, and every question is in the audit log. It is off until you turn it on under *Settings → Local AI & Copilot*. See [the manual](docs/manual/mcp-server.md).
- **Microsoft Store Version Starts with Windows**: a new switch under *Settings → Security & API* starts Z9 in the background when you sign in. It is off at first. See [the manual](docs/manual/microsoft-store.md#start-with-windows-and-other-computers).
- **Microsoft Store Version Answers Other Computers**: a second switch lets computers, phones and agents in private and company networks connect, while you are signed in to Windows. It is off at first. Before, this version answered only on its own computer.
- **Server Recommended for Teams**: where you turn *Business Mode* on, the ordinary Windows program and the Microsoft Store version now strongly recommend the server installer from GitHub, which can run as a service, or the Docker version, with links. The setup window says it too. Before, it gave no warning.
- **Nine New Manual Pages**: updating Z9, the side panel of a device, sounds and voice alerts, dashboard profiles, the remote edge ring, the asset register, the compliance pack, the start options of the server, and the command line of the agent and the probe. The health score, heat lines and the isometric view are now explained too. See [the manual](docs/manual/README.md).
- **The Manual on z9.fi**: [z9.fi/manual](https://z9.fi/manual/) shows the manual in the look of the web page, with a list of all pages and a search field for it. Before, the links went to the files on GitHub.
- **List of Tickets**: the ticket desk shows all tickets in a short table with customer, state, priority, person and last contact. You can search, sort and filter it. Before, every ticket stood there with its whole conversation, which was hard to read and made it easy to answer in the wrong one. See [the manual](docs/manual/ticket-desk.md).
- **A Page for Each Ticket**: the conversation is in the middle and the facts are on the right, where you can now also change customer, site and e-mail address. Text that isn't sent yet stays with its ticket.
- **Several Tickets at Once**: tick tickets in the list to assign them, or to close them with a reason such as spam or duplicate. For those two, the customer gets no e-mail.
- **New Ticket on Its Own Page**: with customer, site, endpoint, e-mail address, priority and person. Beside it are the customer's open tickets. Before, a new ticket had only a title, a priority and a description.
- **How a Ticket Came In**: each ticket shows whether it came by phone, e-mail, portal, tray icon or alert, and the list can be filtered by it. A ticket can also start with an e-mail from you.
- **Tickets Wait Until a Date**: a waiting ticket can have a date on which it opens again or closes by itself. If the customer wrote meanwhile, it opens in any case.
- **Tags for Tickets**: words of your own, with suggestions, a filter in the list, and for several tickets at once.
- **Mention a Person in a Note**: write `@` and a username in a note of a ticket, and that person is told. Nobody is told of a ticket that their account may not see.
- **Your Own E-mail Signature**: write it in the menu with your name, under *Profile → E-mail signature for tickets*. It goes below the e-mails that you send to customers from a ticket.
- **Alerts for New Tickets**: open pages, paired phones and browsers now tell of new tickets. Turn them off under *My account → Notifications*. While Z9 is closed, they reach administrators only.
- **What's New in the Microsoft Store**: each release now sends its own text. Until now the Store showed the text of 6.0.4 for every version.
- **Overview of the Ticket Desk**: your own numbers beside the average, such as the time until the first answer and tickets over their time limit. Below are how tickets came in, and what happened last.
- **Runbook Wiki Pages That Fit a Ticket**: with Local AI, a button beside the ticket finds pages about the same problem.
- **Runbook Wiki Page from a Solved Ticket**: the local AI drafts a page with the problem, its cause and the steps. You check and change it before it is saved. The Runbook Wiki now has a button above the list of tickets.
- **How the AI Writes to Customers**: A new field in the AI settings has rules for texts to customers, such as plain words and no invented facts. Add the name of your company, your tone, and words to use or avoid. The writing help in tickets follows it, except when it only corrects spelling.
- **Seconds to Wait for the AI**: You can set how long Z9 waits for an answer, from 10 to 600 seconds. Before, only the API could change it, and the chat and the script help ignored it.
- **Back to the Standard Text of the AI**: A button below *Role and rules for the AI* brings back Z9's own text. The hint there now says what the text goes along with.
- **Your Own Writing Tools**: an administrator can add instructions such as "Translate it into English" to the writing menu of tickets, under *Settings → Local AI & Copilot*. One is there from the start: it writes a full e-mail from bullet points.
- **Links to Tickets**: a button on a ticket copies its address, to send to a colleague. Whoever opens it signs in first and then sees the ticket, if the account may.
- **QR Scanner in a Small Window**: in the Android app, the scanner for pairing and for labels no longer fills the screen, and it turns with the phone.
- **Checklists in Tickets**: a ticket can have a list of steps to tick off, with who did it and when. Build templates, such as for a new employee, and add them to any ticket, or let new tickets and flows get them by themselves. See [the manual](docs/manual/ticket-desk.md#checklists).
- **Merge, Split and Link Tickets**: a duplicate goes into another ticket of the same customer, and later e-mails to it follow. One message can start a ticket of its own, and tickets that belong together can be linked. See [the manual](docs/manual/ticket-desk.md#merge-split-and-link).
- **Help Button Links to the Manual**: every guide behind the **?** button now has links to its pages in the manual, and the search there finds manual pages too. New guides cover tickets, the other *Enterprise Ops* tabs, TrueNAS and Proxmox hosts, *My account*, the sidebar, the AI chat, support with a PIN and more tools of an endpoint. Outdated guides were corrected.

### Fixed
- **Answer from the Customer Portal to a Waiting Ticket**: the ticket stayed *Waiting*. It opens now, as it does with an answer by e-mail.
- **Support Requests from the Tray Icon**: a request made with the icon of the agent only raised an alert and never reached the ticket desk. It now opens a ticket there, with the computer, its customer and its site.
- **Help for 3D Tags**: on *Tools → 3D Tags*, the **?** button showed the guide of the Tools page instead of its own.
- **TrueNAS Page on a Phone**: the cards were wider than the screen, so the state of an app or a disk was cut off. They now fit.
- **Version at the Top of the Page**: it said v6.0.0 in 6.0.4 and 6.1.0 too. The endpoint list compares agents with that number, so it did not mark agents older than the server as out of date.
- **Language of the AI's Writing Help**: in tickets, a small model sometimes answered in another language than your text, or turned a short text into a whole letter when asked to shorten it. Both are now much rarer.

## [6.1.0] — 2027-01-01

### Added & Changed
- **Tickets by Email**: Z9 reads a mailbox over IMAP, Gmail or Microsoft 365. A new e-mail opens a ticket, and a reply becomes a note on it. *Reply by email* answers the customer from the ticket. Before, tickets could neither receive nor send e-mails. See [the manual](docs/manual/tickets-by-email.md).
- **Email Has Its Own Settings**: the mail account is now under *Settings → Email*, separate from *Automated Reports*. Reports, flows and tickets use the same account. Your settings are kept. A Gmail or Microsoft 365 account must be reconnected before Z9 can read its mail.
- **AI Summary of a Ticket**: with Local AI, a tab beside each ticket shows what the customer wants, the conversation, open questions, upcoming events and how the customer feels.
- **Writing Help and Better Titles in Tickets**: the local AI can expand, correct, simplify or shorten your text, and suggest a clear title. You see the result before anything is saved or sent. Each tool has its own switch under *Settings → Local AI & Copilot*.
- **Web Terminal Summary Among the AI Features**: its switch moved from the card of the AI server to *Deeper Local AI Features*, where the other AI features are. Your setting is kept. What the Copilot chat gets to see is now set below the role and rules for the AI.
- **Your Own Network First**: the setup of a new server starts with *Scan My Network Now* and *Start with Blank Map*. The two demos come after them, and the choices have line icons like the rest of Z9.
- **Server (VM), Server (HW) and Desktop (VM)**: the column *Device type* in the endpoint list tells virtual servers, real servers and virtual desktops apart, such as those of RDS and AVD. TrueNAS hosts and network probes have a type there too.
- **Boot Pool on the TrueNAS Page**: the tile at the top shows how full the pool of the system itself is. Before, it repeated the fullest storage pool, which is in the card below anyway.
- **Notes for Endpoints**: the page of an endpoint with an agent now has a field for notes under *Details*. Until now only network probes and TrueNAS hosts had one. The search finds what is written there.
- **Virtual Machines and Containers on the TrueNAS Page**: a new card shows those made in TrueNAS itself, with their state, cores and memory. Before, only the apps were listed.
- **Order of the TrueNAS Cards**: the page of a TrueNAS host starts with the pools, the disks and the apps. Alerts come last, with customer, site and notes below them. The list of disks fits its card: long names end in …, and the tooltip shows them whole.
- **NetBrain Has a Card of Its Own**: under *Settings → Local AI & Copilot*, it was at the end of the card of the AI server, although it also works without one.
- **Assign to Me**: a button beside *Assigned to* takes a ticket with one click.
- **Z9 as a Windows Service**: the installer from GitHub can set up Z9 as a server for the whole network. It starts with Windows, and other computers and agents can reach it. Your map, accounts and settings are copied over. See [the manual](docs/manual/windows-server.md).
- **Notice When Nobody Else Can Reach Z9**: on Windows, *Business Mode* and *Deploy / Enroll Agent* say when Z9 answers only on its own computer, or when Windows treats the network of the server as public and blocks the others. They also say how to change that.
- **Emergency Code in the Microsoft Store Version**: open *Z9 emergency code* in the start menu, or type `z9 --break-glass` in a terminal. Before, you needed the installer from GitHub for it.
- **Update Now for the Windows Service**: if the Windows agent runs on the same computer and may run commands, it installs the new version. Otherwise run the new installer yourself. See [the manual](docs/manual/windows-server.md).
- **CPU, Memory and Uptime of a TrueNAS Host**: its page in RMM now starts with the same tiles as a server or workstation. CPU and memory use need TrueNAS 25.04 or newer.
- **Pages and Cards for TrueNAS Hosts**: long lists show 10 rows at a time, and the button *Cards* hides the cards you don't need. TrueNAS hosts also have their own logo.
- **MSI of the Windows Agent**: `z9-agent-windows-x86_64.msi` and `z9-agent-windows-aarch64.msi` for Group Policy, Intune and Configuration Manager, with the address of the server and the token as properties. See [the manual](docs/manual/windows-agent-msi.md).
- **Label for One Asset**: *Tools → QR & Cable Print Studio* finds a device of the map or an endpoint of RMM by name, address or serial number and fills in its label. Before, you had to type everything yourself or print the stickers of all devices. Endpoints that are not on the map get a label too: its code opens them in RMM, and in the Android app once your server has this version.
- **Print Labels on a DYMO Printer**: *Tools → QR & Cable Print Studio* prints the label you see straight on a DYMO LabelWriter, without the print dialog. The printer belongs to the computer where your browser runs, with DYMO's free *DYMO Connect* app. Not tried with a real printer yet.
- **Cable IDs That Stay**: every cable has an ID, made by Z9 or your own such as `SW123` (click a connection, *Cable ID*). It stays the same when you plug the cable in elsewhere. Labels of cables have the ID and a QR code that opens the cable, also those of the cable book.
- **Find a Cable for Its Label**: *Tools → QR & Cable Print Studio* and *3D Tags* find cables of the map and of the cable book by ID, device, port, wall jack or room.
- **Clip-On Cable Sleeves for a 3D Printer**: *Tools → 3D Tags → Shape* makes short tubes that clip onto the cable, for the diameter you enter, with raised or engraved text. More than 200 fit on a bed. The idea comes from a design by Ulrich Bär. Not printed yet.
- **Labels with a Strap for a 3D Printer**: a third shape in *3D Tags*: a flat label for PETG or TPU, with a ribbed strap that goes around the cable and through two slots. The strap comes in three widths. It has your text and, if you want, a QR code. Not printed yet.
- **Text in a Second Filament**: tick *Several filaments* in *3D Tags*, and a printer that changes filaments by itself (Prusa MMU, XL and INDX, Bambu AMS) prints text and codes in another colour. The size of the letters follows your nozzle. Not tried in a slicer yet.
- **See the Model Before You Print**: *3D Tags* shows each tag or sleeve in 3D. Drag it to turn it and look at it from the side.
- **3D-Printed Tags with a QR Code**: *Tools → 3D Tags* makes tags for a 3D printer, with the name, a QR code that opens the device, and a hole for a zip tie. Search for one device or add all that match, enter the size of your print bed once behind the cogwheel, and download the whole bed as one 3MF or STL file. Not printed yet.

### Fixed
- **A Note Appeared in Every Ticket**: text that you had typed in one ticket and not saved was copied into the others when the list was drawn again.
- **Errors on a New Server**: until the first map was saved, the log of a new Windows or Linux installation got an error every 30 seconds, and scheduled jobs didn't run.
- **Opt-In in the Title of the AI Features**: the card *Deeper Local AI Features* called them opt-in, although most are on as soon as Local AI is.
- **TrueNAS and Probes in the Endpoint List**: they stood below all others whatever you sorted by, and the name of a TrueNAS host was out of line. They are now sorted with the rest, and a TrueNAS host without a name of your own shows its hostname in place of its address.
- **Closed Connections in the Log**: each time a browser cut its connection, the log got a long error message. It was harmless and is gone.
- **Headings of Tables**: they stood in the middle of the column, above text that starts at its edge.
- **Ollama AI in Post-Mortems**: the switch had that name also with another AI server, and in every language. It is now called *AI Summary*.
- **Order of the Local AI Cards**: *Deeper Local AI Features* stood before the card of the AI server that it refers to. It now comes after it.
- **Installer of the Agent That Didn't Exist**: the guide in *RMM* named `LAN-NOC-Agent-Setup.exe` for Group Policy and Intune, but it was never published. It now names the MSI.
- **Long Names in the Ports of a Switch**: in *Rack*, they ran over the ports beside them. They now end with "…", and pointing at the port shows the whole name.
- **Label Designer and Preview Have the Same Height**: in *Tools → QR & Cable Print Studio*, the preview was shorter than the form beside it.
- **Tray Icon on the Web Page**: z9.fi promised a tray icon with the Windows installer of Z9. Only the agent has one.
- **Cards Missing on Stats**: with Z9 open in several browser tabs, most cards of *Stats* and the 30-day uptime heatmap stayed away for up to a minute. Tabs that you don't see used up the connections that the browser allows. They now give them back.
- **Stats Loads Its Own Cards First**: *Stats*, *Audit* and *Automation* loaded parts of *Settings* at the same time as their own content. Those now wait until the page is ready.
- **Snapshots on TrueNAS 25.10 and Newer**: the page always showed 0 snapshots, because TrueNAS gave that request a new name. Z9 now uses the new one, and shows "—" when it gets no answer.
- **Pools of the Disks on a TrueNAS Host**: *Disk Health* showed "—" as the pool of every disk. Now each disk shows its pool.
- **No S.M.A.R.T. Column for TrueNAS**: it said "OFF" for every disk, because newer versions of TrueNAS no longer have that switch. Failing disks are in the alerts on the same page.
- **TrueNAS Alerts Are Readable**: alerts on the page of a TrueNAS host under *RMM → Endpoints* showed HTML code such as `<br>`. They are now lines of text, with a list of the disks concerned.
- **Title of the Uptime Card**: it said "24h / 7d", but the card shows 7 and 30 days. The times are now only beside the figures.
- **No Scrollbar Below the Tabs**: in a narrow window, the tabs at the top go on in a second line. *Tools* and *Settings* could be out of sight before.
- **More Room for the Map in Small Windows**: the filters and the view buttons share two lines instead of three. The legend is closed there: point at it to see it, or press its button to keep it open. The small overview map is smaller in a small window and larger in a wide one.
- **Cable Labels Only for Cables**: *Export → Print Cable Labels* also made labels for Zigbee and Matter devices, virtual machines, VPNs and Wi-Fi. They are left out now, and "New?" is no longer printed as the type of a cable.

## [6.0.4] — 2026-12-30

### Added
- **Windows MSIX Package & Microsoft Store Publishing**: The Windows release build now also packs a Microsoft Store-ready MSIX (`Z9-Control-Center-<version>-x64.msix`) and automatically publishes it to the Microsoft Store when Partner Center credentials are configured. The Store version keeps its data in `C:\Users\<name>\Z9 Control Center`, so uninstalling it does not delete your map, and leaves updates to the Store.
- **Traceroute in the Android App**: *Scan → Trace* shows the routers between your phone and an address, and marks where the largest delay is added.
- **Wake on LAN by MAC Address in the Android App**: *Scan → Wake* wakes a computer without a scan and without a server, and remembers the last ones with a name.
- **Last 10 Speed Results in the Android App**: with an icon for Wi-Fi, mobile connection, cable or server, so you can compare.
- **More Device Icons in the Android App**: tablets, laptops, NAS, Raspberry Pi, access points, 3D printers, speakers, game consoles, lamps, plugs, sensors and UPSs are recognised too.
- **31 Languages in the Android App**: it follows the language of the phone, or the one you choose under *Settings → Language*.
- **Spelling Alphabet**: Alpha, Bravo, Charlie, under *Tools* and in the Android app under *Settings → Help and about*, for the moments when somebody on the phone does not understand a name.
- **Ten New Languages**: Romanian, Croatian, Turkish, Brazilian Portuguese, Indonesian, Filipino, Chinese (simplified and traditional), Arabic and Urdu, on the web and in the Android app. Arabic and Urdu are shown from right to left.
- **Map for Technicians in the Android App**: a phone that anybody has paired for their account can compare a scan with the map, not only that of an administrator. It shows name, maker, MAC address, model, room and notes, and can't add devices. An account limited to some customers or sites sees only their devices.
- **Scan a Label in the Android App**: point the camera at a printed QR label of a device, cable or rack, and its page opens: addresses, room, notes, serial number, warranty, cables and the state of its endpoint. No sign-in in the browser is needed.
- **More About New Devices in the Network Scan**: TVs, speakers, printers and smart home devices tell their name, maker and model over UPnP, Bonjour and Google Cast. The scan listens and fills in what is empty. What you wrote stays.

### Changed
- **New Look of the Android App**: larger text and buttons, five tabs under *Scan*, a page for each device instead of a pop-up, and approvals at the top of *Alerts* with the time that is left.
- **Deep Scan in the Android App**: one small square for each port fills as it is checked, and the page no longer jumps.
- **Settings of the Android App**: a page of its own, reached from every tab. The app lock is there now, and *Help and about* with the manual, version and licences.
- **Tapping a Notification of the Android App**: opens *Alerts* at the entry it belongs to and highlights it. Before, a tap on a question about a sign-in or an approval did nothing, only its buttons worked.
- **Question Before a Test with M-Lab**: says how a Z9 server can measure instead.
- **Android App Without a Server**: *Scan* is the first button, and the app opens there until you pair a Z9 server. The network scan, Wi-Fi radar and speed test need no server.
- **Privacy Policy in the Android App**: *Settings → Help and about → Privacy policy* opens it in the browser.

### Fixed
- **Dark Android App on a Light Phone**: names of devices were almost black on the dark page, and the bar at the bottom was white. It happened when the app was dark and the phone itself was not.
- **Signing In on the Mobile Tab of the Android App**: it asks only for your PIN, because the paired phone is already there. *Sign in with your phone and PIN* is gone from it: it sent a number to the same phone. It needs this version of the server and the app.
- **Portuguese**: the texts mixed European and Brazilian words. Each has its own language now.
- **Guest Wi-Fi Cards as PDF**: languages without Latin letters printed question marks. Those texts are in English now.
- **Slovak and Slovenian**: the buttons to acknowledge an alert were in English, and one Slovenian word was wrong.

## [6.0.3] — 2026-12-30

### Added & Changed
- **Android Network Scanner Device Icons, Cards, SSDP & Deep Scan**: Discovered devices in *Scan → Devices* now show category icons, measured latency, and manufacturer/model discovered locally via SSDP/UPnP and Google Cast port checks (even without MAC addresses or a Z9 server). Tapping a device opens its **Device Card** with local details, synced Z9 map info (vendor, MAC, model, room, notes), offline icon and name pickers, and a **Start Deep Scan** button that probes ~50 TCP ports (plus custom ports from *Scan → ⚙*), grabs service banners, reads ICMP TTL, and estimates the OS/firmware.
- **Android M-Lab NDT7 Speed Test, WoL, Filter & Theme**: *Scan → Speed test* measures download, upload and latency of the phone with the nearest server of Measurement Lab (M-Lab). *Scan → Devices* adds a live search filter and a one-tap **Wake on LAN** button inside the Device Card when a MAC is known from Z9, and the *⚙* button adds auto-scan on open, custom Deep Scan ports, and **Dark / Light / Auto** theme selection, where *Auto* follows the dark mode of the phone.
- **M-Lab Only After You Agree**: M-Lab publishes every test with your public IP address. The app therefore explains this and asks before the first test, and sends nothing until then. You can take it back under *Scan → ⚙*.
- **Speed Test by Your Z9 Server**: Choose a paired server in *Scan → ⚙*, and it measures its own internet line instead. Nothing goes to M-Lab. See [the manual](docs/manual/android-companion.md#speed-test).
- **Privacy Policy**: Says what the speed test sends, to whom, and how to turn it off.

### Fixed
- **Light Theme of the Android App**: Titles of alerts, names of servers and the PIN field were white on white. The approval window uses the chosen theme too.
- **Android Speed Test**: A broken connection no longer shows as *finished* without numbers.
- **Android Device Card**: A Deep Scan that was closed half way no longer shows as running for ever.
- **Android Scan**: *Stop* also ends the search for device descriptions, one slow device can't hold up the scan, and names like *monitoring* no longer count as a camera.

## [6.0.2] — 2026-12-29

### Changed
- **About**: A line about the price of code signing, and why Windows warns about Z9.
- **Discord**: Z9 has a [server on Discord](https://discord.gg/Cs68Wfebny). The link is on z9.fi, in the README and under *About*.

### Security
- **Uninstall PIN of the Windows Agent**: Every user of the PC could read its hash in the registry, and a short PIN can be guessed from that. The agent now moves it to a file that only administrators can read, also on PCs that already have the agent. If you use the same PIN elsewhere, change it. It needs agent 6.0.2.
- **Saved Switch and Firewall Configurations** can hold passwords. On Linux, only the account that Z9 runs as can read new ones now.
- **Encrypted Connections** to devices, databases and Z9 itself always need TLS 1.2 or newer, also on an older Python. Only the check for old TLS versions still tries those.
- **Smaller Hardening** after a scan with CodeQL: headers of answers, the time zone list, and the address of Google's sign-in.

### Fixed
- **Removing the Windows Agent under Installed Apps** asks for administrator rights when it was started without them. It needs agent 6.0.2.
- **Inventory as Markdown**: A name with a backslash could break the table.

## [6.0.1] — 2026-12-29

### Security
- **Map Without a Sign-in**: A Z9 server that runs from the source folder could show its map to somebody who was not signed in. Docker and the installers are not affected, unless a map file lies in the program folder. Update soon if such a server can be reached by others.
- **Google Sign-in**: Without *Allowed domain*, anybody with a Google account could sign in and look around. Now only people who have an account already, or are in the list of administrators or engineers, get in. Check *Users & Security Groups* for people you don't know. See [the manual](docs/manual/business-mode.md#single-sign-on).
- **Accounts Limited to Some Customers** still saw a few lists of everybody: patch rings, policy folders, maintenance windows, honeypot sensors, tickets of the outside helpdesk, status pages, and the share links of dashboards. Now they see only their own.
- **Status Pages**: The data behind a public page no longer has the internal ID of a customer or device, or the role of endpoints.
- **Passkeys**: The passkey of another account no longer confirms your risky actions.
- **Saved Passwords of Integrations**: Z9 no longer sends their last four characters to the page.
- **Remote Desktop on a Mac**: Pressing Enter no longer allows the session; the user has to click *Allow*. When nobody answers, Z9 says so. It needs agent 6.0.1.

### Fixed
- **Group *Administrators***: It could lose the right to change settings, and then nobody could manage the server any more. Z9 now refuses that, and every other change of a group that would leave no administrator.
- **UniFi**: Port changes also work when Z9 signs in with a username and password.
- **Sync of Fiber Gateways, Deco, Huawei and Inteno** puts their clients on the map again.
- **Status Page of One Customer**: Choose the customer on the card. Maintenance windows for everybody are shown there too.
- **Revocation List of the Private CA**: Computers can download it. Before, Z9 asked them to sign in.
- **Modules That Are Off**: Scheduled scripts, scans, updates, password changes, flows and self-healing rules now wait until the module is on again. Customer portals and status pages go away with their module.
- **Shutdown at a Low UPS** also works when *Automation Flows* is off.
- **Servers With iLO or iDRAC**: One that is switched off stays offline on the map after a scan.
- **Network Probe**: A device goes offline only after three missed reports in a row, and networks with up to 1,024 addresses are scanned whole.
- **New Devices Without a MAC Address**: Adding one no longer removes the others from the list.
- **Reports**: Technicians and accounts with a limit can make the reports of their customers.
- **Importing a Map Over the Enterprise Demo** also removes the made-up endpoints.
- **Threat Check of DNS Names** works on Windows in every language. It needs agent 6.0.1.
- **Electricity Price**: The hours of tomorrow no longer mix with those of today.
- **Old Names of Menus** in messages are corrected, in all languages.
- **Maintenance Windows by IP Address or Network** did not mute the alerts of the map. Now they do. Windows by name, room or device worked already.
- **Updates by a Policy Folder**: A computer that was off at the planned time could install them days later, and restart in the middle of the day. Now it gets them only if it comes back within an hour. Otherwise it waits for the next time.
- **Migration Bundle**: Racks and Wake-on-LAN schedules were missing. If you moved to another server with an older bundle, make a new one.
- **Pi-hole and AdGuard Home**: When you change the address, Z9 asks for the password again. Before, it sent the saved one to the new address.
- **Helpdesk Webhook**: The secret that you type for incoming webhooks is used now. Before, Z9 made its own without saying so, and the helpdesk was refused.
- **ComStore**: *Enforce Now* says the right number of commands.

### Documentation
- **Manual**: All pages were compared with the program, and about 75 corrected. Most had old names of menus and buttons.
- **[To Test](docs/TO-TEST.md)** is a list of its own now. The [roadmap](docs/ROADMAP.md) is for new features.

## [6.0.0] — 2026-12-29

### Added & Changed
- **Update Cache for openSUSE and Arch Linux**: The update cache of a site now also keeps their packages. When the cache is off, `zypper` and `pacman` go to the internet by themselves. The server and the computers need the new agent. Alpine is not supported; [the manual](docs/manual/update-cache.md) says why.
- **Demo With the New Features**: The *Enterprise Multi-Site Demo* now also has customers, endpoints, tickets, a USB log and past sessions, all made up. They disappear with the demo map. A server that already has endpoints, customers or tickets only gets the map. See [the manual](docs/manual/first-setup-and-tour.md).
- **Switch for Warranty Look-ups**: Z9 sends the serial numbers of computers from Dell, HP, Lenovo and ASUS to the maker to find the end of the warranty. You can turn that off now under *Settings → Security → Outside Lookups & Privacy*. See [the manual](docs/manual/hardware-warranty.md).
- **Privacy Policy for All of Z9**: [The page](https://z9.fi/privacy.html) now also covers the server, the agents and the web site, with every outside service, what it gets and how to turn it off.
- **Release Files Called Z9**: The Windows installer is now `Z9-Setup-X.Y.Z.exe`, and the Helm chart for new installations `z9-X.Y.Z.tgz`. The old names stay in every release, so installed versions go on updating. Keep updating with the chart you installed: `helm upgrade` refuses the other one, because it would delete your data. See [the manual](docs/manual/old-names.md#helm-chart).
- **Restart Command on Kubernetes**: The update page now shows the real name of the deployment, when Z9 was installed with the Helm chart of this version.
- **Microsoft 365 and Antivirus Services**: Z9 now reads what could only be saved before: the users, two-factor sign-in, licences and security alerts of a customer's Microsoft 365, and the open incidents of SentinelOne, Huntress and Bitdefender. New serious ones send an alert. See [the manual](docs/manual/microsoft-365-and-edr.md).
- **Packet Storms From Your Switches**: Z9 reads the broadcast and multicast counters of the switches on the map, and alerts you when a port is flooded. After your approval it can shut that port, and turn it on again. Off by default. See [the manual](docs/manual/packet-storms.md).
- **Log of USB Devices**: See which USB devices are plugged in and taken out on an endpoint. Off by default, and it needs agent 6.0.0. See [the manual](docs/manual/usb-guard.md#log-of-usb-devices).
- **A Trained Model for NetBrain's Sidecar**: The small server for device types now uses a trained model instead of fixed rules. It can learn the devices of your own map, and run with ONNX Runtime or on a Rockchip NPU. See [the manual](docs/manual/health-advisor-and-outages.md#the-sidecar).
- **Several Technicians in One Session**: Join a running Remote Desktop or web terminal session from the session log. You only watch until the technician who started it lets you use it too, and the user is told who joined. See [the manual](docs/manual/live-sessions.md#several-technicians-in-one-session).
- **Remote Desktop in the User's Language**: The question for consent and the chat use the language of the user's own computer. It needs agent 6.0.0. See [the manual](docs/manual/live-sessions.md#consent).
- **Other Users of the Same Windows**: Pick another signed-in user during Remote Desktop. When the session needs consent, that user is asked first. It needs agent 6.0.0. See [the manual](docs/manual/live-sessions.md#another-user-of-the-same-windows).
- **Support With a PIN**: Help on a Windows computer or a Mac that has no agent. The user opens `/sos`, starts a small program and reads you a PIN. Nothing is installed. On a Mac the user has to allow the program first, and Z9 shows you the steps to read out. Off by default, and it needs agent 6.0.0. See [the manual](docs/manual/support-with-a-pin.md).
- **Record Remote Desktop**: Turn it on under *Settings → MSP & RMM*, and every session can be played back in the session log. The user at the endpoint is told, and old recordings are deleted after 30 days or the number you choose. See [the manual](docs/manual/live-sessions.md#recording-remote-desktop).
- **Limits of One Account**: Limit a single account to some customers or sites, or to read-only, under *Users & Security Groups*. The server refuses the rest. See [the manual](docs/manual/accounts.md#limits-of-one-account).
- **Compare the Phone's Scan With the Map**: Z9 Companion can ask a paired server which of the found devices are on the map, shows their makers, and puts the new ones on it as *not approved*. Update the server and the app for it. See [the manual](docs/manual/android-companion.md#compare-with-the-map).
- **Wi-Fi Radar on Your Phone**: Under *Scan → Wi-Fi radar*, Z9 Companion draws the networks around you with their signal and channels, and proposes the quietest channel. Android asks for the location permission for that; the app does not read your location. It comes with the next version of the app. See [the manual](docs/manual/android-companion.md#wi-fi-radar).
- **Scan the Network From Your Phone**: Z9 Companion has a new tab, *Scan*. It shows the devices in the Wi-Fi you are in, with their names and open ports, also without a Z9 server. It comes with the next version of the app. See [the manual](docs/manual/android-companion.md#scan-the-network). ([issue 1](https://github.com/stsfin/lannoc/issues/1))
- **Your Own Choice of Alerts**: Everybody chooses which alerts reach their own phone and browsers, under *your name → Notifications*. The switches on the card *Mobile page & browser alerts* are gone, and a test goes only to yourself. See [the manual](docs/manual/web-push.md#which-alerts-you-get).
- **Turned Off Means Disconnected**: Turning an account off removes its phones and its browsers with alerts, and deleting it does the same. They have to be connected again when the account comes back.
- **The Admin PIN Is Gone**: Everybody signs in with an account of their own. After the update, open Z9 in a browser: it asks for a username, a password and a PIN, and once more for the Admin PIN. The map, agents, alerts and API keys go on working until then. See [the manual](docs/manual/accounts.md#updating-a-server-that-has-an-admin-pin).
- **Servers That Already Have Accounts**: The Admin PIN is deleted when an administrator signs in with an account. Whoever has no PIN of their own is asked to choose one.
- **Way Back to the Older Version**: Before the Admin PIN is deleted, Z9 saves the data folder in `backups/before-accounts-<time>.zip`. If that fails, nothing changes.
- **Scripts That Sign In With the Admin PIN** need an API token now. See [the manual](docs/manual/api-tokens.md).
- **Phones and Browsers Connected With the Admin PIN** go to the account that ends it, and still get alerts. Connect them again to confirm risky actions with them.
- **Emergency Code**: It belongs to no account, so it can't confirm risky actions or set up two-factor sign-in. Set a new password with it and sign in.
- **Sidebar**: With the profiles *SMB IT* and *Enterprise MSP* the main menu is on the left, under headings that fold, and it can shrink to a strip of icons. You choose its entries and their order, or go back to the top bar. See [the manual](docs/manual/sidebar.md).
- **Customer Picker**: Choose a customer or one of its sites on top of the sidebar. The endpoint list and the tickets follow it, and the map when it has that site.
- **Ticket Queues**: See all tickets, your own, those nobody works on, or those with a certain state. With the sidebar, tickets have a page of their own.
- **The First Setup Makes Your Account**: A new server asks for a username, a password and a PIN. See [the manual](docs/manual/first-setup-and-tour.md#create-your-account).
- **Confirm With Your Password**: Risky actions ask for your own PIN, or for your password when you have none.
- **API Key for Administrators With an Account**: They can now make and revoke the key.
- **When the Database Is Down**: The sign-in page says so, and an emergency code opens the settings of the database. See [the manual](docs/manual/business-mode.md#if-the-database-is-down).
- **Reset All** now also removes the accounts of the server, with their PINs and phones.
- **Role of an Endpoint**: Choose *Server* or *Workstation* under *RMM → the endpoint → Settings → Role*. Before, this was hidden in *USB Guard*. See [the manual](docs/manual/enrolling-endpoints.md#server-or-workstation).

### Fixed
- **All USB Ports Off on Linux**: *Disable ALL* now also covers devices that are plugged in, and lasts after a restart. Z9 refuses when the server runs from a USB drive or its network connection is on USB.
- **Blocking USB Drives After All Ports Were Off** left the ports off. They now come back on.
- **Token in Scripts on a Mac**: For a moment, other users of the Mac could see the agent's token while a script or a scan reported to Z9. The scans need agent 6.0.0, your own scripts only the new server.
- **RMM Roles for Technicians**: Accounts that are not administrators were refused nearly every action on endpoints, also when their role allows it. Now the role decides. Check your roles after the update: *Network Engineers* may run scripts and updates, *Operators* may use Remote Desktop with consent. Both can now open and change tickets. See [the manual](docs/manual/rmm-customers-groups-roles.md#roles).
- **Alerts After Losing the Administrator Role**: A browser went on getting alerts when its owner was no longer an administrator, or was turned off or deleted.
- **Collapsible Left Sidebar**: The old switch in the *Campus* view only left an empty margin. The new sidebar takes its place.
- **Open Ports of a Device**: Administrators with an account could not save them, only the Admin PIN could.
- **Settings of the Status Page**: They open without a second sign-in when you are signed in to Z9 in the same browser.
- **NetFlow and SNMP Traps After a Restart of the Receiver**: On Linux, up to a second of packets could be lost when you turned IPv6 support on or off.

## [5.42.0] — 2026-12-28

### Added & Changed
- **Z9 Companion on Google Play**: The Android app is in closed testing there. Until it is open to everybody, install the `.apk` file attached to each release.
- **Android Companion Targets Android 16**: The Android companion app now targets Android 16 (API 36) to meet current Google Play requirements.
- **Accounts Without Business Mode**: Give everybody their own account under *Settings → Business Mode → Users & Security Groups*, also at home and without a database to set up. The Admin PIN goes on working. See [the manual](docs/manual/accounts.md).
- **Sign In With Your Email Address**: An account can have an email address, and you can type it instead of the username.
- **Accounts Move With Business Mode**: Turning it on or off takes the accounts, passwords and groups along.
- **Accounts in Backups and on the Standby Server**: The cloud backup, the encrypted offsite backup and the copy for a standby server contain the accounts too.
- **A PIN of Your Own**: Set one in the menu with your name. It opens a locked page and confirms risky actions, but only in browsers where you have signed in with your password. After 5 wrong tries or 30 days you sign in fully again. See [the manual](docs/manual/accounts.md#your-pin).
- **Lock**: Once you have a PIN, the menu with your name has *Lock*. Your PIN opens the page again.
- **Sign In With Your Phone and PIN**: In a new browser, your username, a tap on the right number in Z9 Companion and your PIN are enough.
- **Sign-In on the Phone Page**: The phone page offers the account first when there are accounts, also with *Require Login* on. The button for single sign-on names Google or Microsoft.
- **Update Cache for Fedora, Docker, Flatpak and Homebrew**: The update cache of a site now also keeps packages for Fedora, CentOS Stream, Rocky Linux and AlmaLinux, from `apt` sources with `https`, from Flathub and for Homebrew. You can add more package servers. Update the agents of the server and the computers first. See [what is supported and what not](docs/manual/update-cache.md).

### Fixed
- **Menu With Your Name**: Nothing happened when you clicked *Profile*, *Settings*, *Help*, *Sign Out* or any other entry. They work again.

## [5.41.0] — 2026-12-28

### Added & Changed
- **User Menu**: The button with your name, top right, replaces the Admin button. It holds your profile, sign-in, language, colours and notifications, and *Sign Out*. The personal settings moved there from *Settings*. See [the manual](docs/manual/my-account.md).
- **Your Name and Picture**: Choose a profile picture. Z9 shows it with your name in tickets, the War Room, and the lists of accounts, sessions and audit entries. Without one it shows your initials.
- **Your Own Password, Phone and Sessions**: Everybody with an account can change their password, sign out other browsers and pair their own phone to approve sign-ins, also without administrator rights.
- **Tickets With People**: The Ticket Desk shows who opened a ticket. You can assign it to somebody, set it to *Waiting* and add notes.
- **Ask Z9**: Press Ctrl+K and ask in your own language, such as *Windows servers under 15 % disk or waiting for a restart*. Z9 shows what it looked for and why each computer is in the list. It works without a model, and with your Local AI. See [the manual](docs/manual/ask-z9.md).
- **What Is Wrong With a Computer**: Ask Z9 lists what an endpoint reports, its most frequent errors and the changes of the last 7 days in one place. With Local AI on, it can put them into a few sentences.
- **Actions You Confirm**: Ask Z9 to restart a service, isolate a computer, start maintenance or open a ticket. It prepares a card, and nothing happens until you press the button and confirm.
- **Inspect a Capture Straight From the Endpoint**: *Inspect* next to a finished packet capture shows its HTTP requests, DNS queries and TLS names, without fetching the file first. See [the manual](docs/manual/packet-capture.md).
- **Security State of Your Macs**: Z9 shows whether SIP, Gatekeeper and the firewall are on and which MDM server manages a Mac. The daily inventory scan reports it. See [the manual](docs/manual/mac-security-and-filevault.md).
- **Turn On FileVault From Z9**: macOS asks the user at the next sign-in, and Z9 stores the recovery key encrypted. For a Mac that is already encrypted, you can enter the key by hand.
- **Update Cache for a Site**: A server can keep the Windows updates and the Debian and Ubuntu packages that its site downloads, so the other computers get them from there instead of the internet. A Mac does the same for Apple devices. You choose how much disk space it may use. See [the manual](docs/manual/update-cache.md).
- **Network Scan by a Server**: A server with the agent can look for the devices of the networks it is on, as often as you choose. They appear under its site, ready to import to the map. Update the agent, then turn it on in *RMM → Deep Control & Apps*. See [the manual](docs/manual/network-probes.md).
- **Updates Planned by Policy Folders**: A policy folder can install updates every day or on one day of the week, at a time you choose. See [the manual](docs/manual/policy-folder-updates.md).
- **Connected Clients From More Gateways**: TP-Link Deco, Huawei 4G/5G and mesh routers, VyOS, Inteno and Zyxel gateways now show their connected devices on the map. See [the manual](docs/manual/network-devices.md).
- **Open Z9 Over IPv6**: With the environment variable `HOST=::`, Z9 can be reached over IPv4 and IPv6, also with HTTPS. Without it nothing changes. Too many wrong passwords from one address make its whole IPv6 network wait. See [the manual](docs/manual/ipv6-and-tunnels.md#opening-z9-over-ipv6) before you turn it on.
- **IPv6 in Address Fields**: You can enter an IPv6 address for smart home hubs, routers, switches, iLO, Proxmox VE, TrueNAS, Docker hosts and printers, and for the certificates that Z9 watches. With a port, write `[2001:db8::10]:8443`.
- **Scans Find IPv6 Addresses**: With *Settings → Discovery & Networks → Enable IPv6 Support* on, a scan finds the IPv6 addresses of the devices on the map by their MAC address and pings them. A device that answers only over IPv6 is shown as online, and one with only an IPv6 address is watched too.
- **New Devices Without IPv4**: With *Enable IPv6 Support* on, a scan also reports devices that have only an IPv6 address, and you can add them to the map.
- **IPv6 Networks in IPAM**: *IPAM → IPv6 Addresses* sorts devices by network, with the names from *Settings*, and shows new devices too.
- **Device Checks Over IPv6**: *Live Diagnostics*, port and service checks, UPS, Docker, power actions, configuration backups and Ansible also work with IPv6 addresses.
- **Syslog, Traps, NetFlow and Decoy Ports Over IPv6**: With *Enable IPv6 Support* on, Z9 also receives these over IPv6, and so do the decoy ports of network probes and servers with an agent. Check first that your router blocks incoming IPv6 connections.
- **SNMP Over IPv6**: SNMP also asks devices that you enter with an IPv6 address.
- **New Names Next to the Old Ones**: Sign-in headers, settings, scripts, Prometheus values and Ansible variables are now called `Z9` too. Everything with an old name goes on working, most of it until 6.0. See [the manual](docs/manual/old-names.md).
- **New Installations Are Called Z9**: The folders, the service and the Windows program of a new installation have the new name. An older installation stays where it is. On Linux, update it with the package that begins with `lannoc`; the one that begins with `z9` is for new installations.
- **New Names of Texts**: The keys of the page's texts are named after their feature, no longer after a version. Texts you have replaced and exported `.lanmap` files go on working.

### Security
- **Isolated Linux Computers and IPv6**: On a Linux computer without `nft`, *Isolate Host Now* closed only IPv4, and IPv6 stayed open. Both are closed now. Isolate such a computer again to close IPv6 there too.
- **Quarantine Blocks IPv6 on MikroTik**: A device that Z9 blocked on a MikroTik router could still go out over IPv6. Z9 now also drops the IPv6 traffic of its MAC address. Block a device again to add this. See [the manual](docs/manual/quarantine.md).

### Fixed
- **Isolated Computers Keep Their IPv6 Address**: An isolated Linux or Mac computer can renew an address from DHCPv6, so it stays reachable for Z9.
- **IPv6 Switch in Every Browser**: *Enable IPv6 Support* was off in a browser that had not been used to turn it on. Now every browser shows the setting of the server.
- **Agents and IPv6 Server Addresses**: An agent whose server address is an IPv6 address without a port now reports the computer's own address.
- **NetFlow and Traps After a Restart of the Receiver**: On Linux, messages could get lost for up to a second after the receiver was started again.
- **Questions With "Without"**: *Ask My Network* found nothing for questions such as *endpoints without BitLocker*.
- **Console Window at Sign-In**: The tray icon of the Windows agent opened a console window when Windows Terminal is the default. Update the agent, and the window stays away from the next sign-in on.
- **Offline Clients Shown as Online**: Devices that OpenWrt, pfSense or Sagemcom only remembered were shown as online, and their names were missing. Both are right now.
- **Deco and Huawei Mesh Routers**: Z9 could not read these at all, even with the right password. Now it can.
- **Buttons That Stayed in English**: *Cancel*, *Delete*, *Edit*, *Scan* and *Sync Router* in a few windows now follow your language.
- **Your Own Texts After Opening the Browser**: Texts you had replaced could show their original until the page was loaded again.
- **Linux Package Updates**: After installing a new `.deb`, the old program went on running until the next restart. It is now restarted, and removing the package stops it.
- **Settings of the Helm Chart**: The network in `values.yaml` had no effect, because the server knows this setting as `SUBNET`. The database settings there did nothing and are gone: choose the database in *Settings → Business Mode*.
- **DNS Check and IPv6**: The DNS check looked up only IPv4, so a device with an IPv6 address could be shown with a wrong name entry.

## [5.40.0] — 2026-12-28

### Added & Changed
- **Faster First Page Load**: Z9 now loads the map first and everything else when you open it: *Rack*, *IPAM*, *IoT*, *Services*, *Stats*, *Audit*, the sections of *Settings*, the wallboard, replay, 3D Flyby, exports and the first setup. The first visit loads less than half of what it did before. If something can't be loaded, the page says so and lets you try again, and what you have opened once also opens when the server can't be reached.
- **Manual Sorted by Category**: The [first page of the manual](docs/manual/README.md) groups its pages by category, and more features have a page of their own.
- **One Style of Icons for Devices**: The map, the device list, the side panel and the window for merging devices now show line icons in the colour of the device's category, where they used to show emoji. The buttons and lists of the map page follow the same style. The device lists of IKEA DIRIGERA and Philips Hue use them too, and a few buttons that never showed their icon do now. An emoji or picture that you chose for a device yourself stays.
- **Windows BitLocker CIS Fix With Pre-Enable Recovery Key Escrow**: *Audit → CIS Level 1 & NIS2 Hardening Score* now includes a safe Windows BitLocker remediation that checks TPM readiness, generates a 48-digit recovery password, escrows it encrypted-at-rest to Z9, and only enables BitLocker after Z9 confirms the key is saved (aborting immediately if escrow fails). macOS FileVault remains manual because it requires an interactive user password.
- **Threat Lists for Endpoint Connections, DNS & File Hashes**: *Audit → Connections to Known Malware Addresses (abuse.ch)* now also pulls URLhaus DNS domains and MalwareBazaar SHA-256 file hashes alongside Feodo Tracker and URLhaus IPs. The Rust and Python RMM agents report established public connections, Windows cached DNS names, and temp executable SHA-256 hashes (cached every 5 minutes), and Z9 alerts on IP, domain, and file-hash matches.
- **Unified Network Devices & Legacy Card Removal**: *Settings → Hardware → Network devices* now supports Nokia SR OS services (with a *Services* modal button on SR OS rows), Aruba Central OAuth2 client secret and refresh token fields, and an *Auto-sync during status scans* toggle for Nokia, Zyxel Nebula, and Aruba Central. Removed the six retired legacy hardware cards (`settings-asus-card`, `settings-v38-fw-card`, `settings-v32-fiber-card`, `settings-nokia-card`, `settings-nebula-card`, and `settings-aruba-central-card`) from the settings page.
- **Lockout-Safe Linux CIS Fixes**: *Audit → CIS Level 1 & NIS2 Hardening Score* now includes lockout-safe one-click fixes for Linux firewalls (detecting active SSH ports via `sshd -T` and allowing them before enabling `ufw` or `firewalld`) and SSH root login (verifying a non-root `sudo`/`wheel` admin user exists and validating with `sshd -t` before reloading). Disk encryption remains manual so recovery keys are never lost.
- **Multi-Country Electricity Spot Prices**: *Stats → Electricity Spot-Price Rack Cost* now lets you choose between *spot-hinta.fi* (Nordic/Baltic), *elecz-api* (40+ countries in their native currency and units), *ENTSO-E Transparency* (European bidding zones with an optional security token), and *Octopus Agile* (Great Britain in pence/kWh). Each price source has its own switch under *Settings → Security → Outside Lookups & Privacy*, and missing or unreadable hours are shown as blank instead of being guessed.
- **Endpoint Backup Tracking & MSP Backup Billing**: Z9 now detects known endpoint backup agents (such as Veeam, Acronis, BorgBackup, Restic, Duplicati, Backblaze, Macrium, UrBackup, Kopia, Cove, Datto, Synology Active Backup, Nakivo, and Windows Server Backup) from reported software and services, lets admins override the state per endpoint under *RMM → an endpoint → Overview → Security*, and restores the *Backups* seat column and unit rate in *MSP → Billing* and its CSV export.
- **MDM Endpoint Linking & Per-Customer Billing**: *Settings → RMM → Microsoft Intune & Omnissa Workspace ONE UEM* now automatically matches synced MDM devices to enrolled RMM endpoints by serial number, MAC address, or hostname and inherits their customer for *MSP → Billing*. Each device row also lets you manually link an endpoint or assign a customer, with manual assignments preserved across syncs and respected by customer-scoped roles.
- **Live Firewall Rules in Firewall Matrix**: *Audit → Firewall Rule & VLAN Matrix* now has a *Read from Firewall* button that fetches live inter-VLAN rules from enabled OPNsense, pfSense, UniFi, and MikroTik RouterOS devices configured under *Settings → Hardware*, and compares them against your VLAN notes to highlight matches, mismatches, rules missing on the firewall, and undocumented live rules.
- **Live CVE Feeds & Linux Distro Security Checks**: *Settings → Security → CVE Radar* now expands its built-in catalog to 34 common applications, syncs the public CISA Known Exploited Vulnerabilities (KEV) feed on a schedule (default every 24 hours, or on demand via *Sync Feeds*), and checks Debian, Ubuntu, Alpine, Rocky Linux, AlmaLinux, and Red Hat endpoints against distribution security trackers via OSV.dev so backported fixes stop causing false positives. Actively exploited CVEs are marked with a *KEV* badge, and confirmed Linux package findings can be patched with one click.
- **Canary Patch Rings Dispatch & Health Gating**: *RMM → Ops & Radars → Canary Patch Rings* now dispatches real OS and third-party updates to online endpoints in the Pilot asset group, monitors dispatched command results and pilot endpoint health in the background during the soak window, halts automatically with an alert if a pilot update fails or a pilot endpoint goes unhealthy, and dispatches updates to the Production group on clean auto-promotion or manual *Promote* (with Step-Up confirmation).
- **TrueNAS SCALE Hosts in RMM**: *RMM → Endpoints* now lists TrueNAS SCALE hosts with a *TrueNAS* tag without requiring an agent. Your primary TrueNAS from *Settings* appears automatically, and you can add additional TrueNAS hosts with *+ TrueNAS*. Opening a host shows its load, ZFS storage pools, apps, active alerts, disk health, snapshots, replication tasks, and editable customer, site, and notes.
- **Scoped Multi-API Token Management**: *Settings → Security & API* now lets you create, renew, and revoke individual named API tokens stored as SHA-256 hashes, with read-only or area-scoped permissions (*Map*, *Wake & power*, *Scans*, *RMM*, *Flows*, *Settings*), optional RMM customer limits, expiry dates with 14-day warnings, IP/CIDR allowlists, per-minute rate limits, last-used tracking, audit logging, and opt-in step-up allowance. Existing single API keys keep working automatically as the first token, customer portal tokens now support expiry dates, and the API reference lists each route's token scope.
- **Android Companion Tab Order**: Reordered the Android Companion bottom bar to *Alerts*, *Mobile*, and *Servers* so push alerts come first, and opened the app directly on *Alerts* once a server is paired.
- **Global Server Currency**: *Settings → Localization Settings* now includes a server-wide currency selector (`EUR`, `USD`, `GBP`, `SEK`, `NOK`, `DKK`, `CHF`, `CAD`, `AUD`, `JPY`, and more). Rack designer defaults, the MSP asset register and CSV export, power cost and 3-year replacement forecast cards, and executive reports follow it, while new contracts, MSP billing rates, off-hours power schedules, and idle resource rates start from it without changing existing records. Nordic and Baltic electricity spot prices remain in euros.
- **Custom Apps & Platform Targeting in App Patching**: *Settings → RMM → Third-Party App Auto-Patching* now lets you add and remove custom applications with `winget`, `apt`, `dnf`, `zypper`, and `brew` package IDs, choose between *Update only (if installed)* and *Install & keep updated* per app, and target specific platforms (Windows, Linux, macOS), roles (Workstations, Servers), or RMM asset groups.
- **Check for RMM Agent Updates Now**: *Settings → RMM Agent Settings & Auto-Update Policy* now has a *Check for updates now* button to pull the latest agent release and checksums from GitHub immediately instead of waiting for the 6-hour background check.
- **Built-In Hardware H.264 for Remote Desktop**: The Windows and macOS agents now include native H.264 video encoding (Windows Media Foundation and macOS VideoToolbox) directly in the agent binary, so endpoints no longer need `ffmpeg` installed or WebRTC enabled for persistent 30–60 FPS H.264 streaming over LAN WebSocket.
- **Sign-In Approval in the Android App**: Business Mode accounts with 2FA enabled and a paired Android Companion phone can now approve sign-ins by matching a 2-digit number on the phone and unlocking it with biometrics or device lock. Authenticator codes and emergency codes remain available whenever the phone cannot be reached.
- **Post-Mortem Delete & Retention Notice**: *Audit → Automated Incident Post-Mortem Generator* now lets you delete individual saved post-mortems with confirmation and displays a notice when the 30-entry limit is reached.
- **Config Snapshot Picker, Delete & Retention**: *Settings → Network → Config Changes* now has *Base* and *Compare* dropdowns to diff any two saved snapshots, a button to delete a selected snapshot, and a per-device retention limit (0 = unlimited, up to 500 snapshots per device). Lowering the limit asks for confirmation with the exact count of older snapshots and devices affected before deleting anything, and always keeps accepted baselines.

### Security
- **Audit Lines in the Digest Preview**: *Settings → Alerts, Backups & Reports → Digest Preview* sent the ten newest lines of the Business Mode audit log to the browser of everyone who could open Z9. It now sends only their number, and only to people who may read the log.
- **Shared Secret for Tech Companion**: The Tech Companion installer now writes a per-server shared secret to a user-private file (`0600` / user-only ACL) and passes it via `--secret-file`, so other local users and programs on a shared computer cannot call `127.0.0.1:17945` without the `X-Z9-Companion-Secret` header.
- **Single-Session Token for Remote Desktop Helper**: Windows and macOS Remote Desktop sessions now issue a short-lived token scoped strictly to that single session instead of passing the endpoint's long-lived agent token on the helper command line. The token stops working as soon as the session ends.
- **Hardened Android Companion App**: Tightened QR pairing validation (requiring `http://` or `https://` URLs and valid 64-character TLS pins), restricted the embedded `/mobile` view from file/content access and third-party navigation, enforced deny-only handling in the notification action receiver, and restarted background SSE workers immediately when a server is re-paired with a new token or certificate pin.
- **Hardened Windows Remote Desktop Helper**: The Windows agent now passes an explicit executable path when launching the elevated Remote Desktop helper, resolves system tools from System32 instead of PATH, and safely quotes arguments during session handovers.

### Fixed
- **Change Feed Up to Date on Audit**: *Audit → Network Change Feed (30d)* reads the list again when you open *Audit*. It did so only when you opened *Stats*.
- **Retired Modem Cards Stay Away**: Changing the language no longer puts two old modem cards back into *Settings*. Modems are under *Settings → Hardware → Network devices*.
- **Safer CIS Fixes**: The Linux firewall fix now also keeps the ports of a Z9 server on that computer open, the SSH root login fix now wins over settings files such as `50-cloud-init.conf`, and BitLocker is not turned on when the agent has no way to save the recovery key in Z9.
- **Firewall Matrix Keeps Rules of a Firewall That Does Not Answer**: *Read from Firewall* no longer replaces the rules of the last read with an empty list.
- **Deleting a Config Snapshot Is Logged**: The audit log now says who deleted which snapshot.
- **Sign-In Approval Cannot Be Used to Pester**: A phone is now asked at most five times in ten minutes, only about the newest sign-in, and not again for ten minutes after a *Decline* or a wrong number; the authenticator code always works. Deleting an account unpairs its phones, the `/mobile` page shows the number too, and a mistyped code no longer ends the wait for the phone.
- **Android Companion Fixes**: Tapping a second approval while one is open now opens the second one, a revoked phone is told once, and links to other websites in the *Mobile* tab now say why they do not open.
- **Remote Desktop Video Over the Relay**: Every video frame since the last key frame now reaches the browser, so a slow connection no longer gives a smeared picture.
- **Windows Agent on Servers and "N" Editions Without Media Foundation**: The agent no longer needs `mfplat.dll` to start. An agent update is now test-started before it replaces the running agent, and the old agent stays when the new one does not start.
- **Tech Companion Install Commands**: Each command now has its own single-use link, a used link installs nothing and says so, and a companion installed before the shared secret still works.
- **API Token Limits Hold Everywhere**: A token limited to customers or areas is now held to them on every RMM route, a read-only token can no longer change anything over a connection that stays open, and a token can no longer create one with more rights than its own. Renewing the older single API key now really ends the old key.
- **Canary Patch Rings Wait for a Tested Pilot**: Production no longer gets updates after a pilot command that timed out, was cancelled or vanished, or when no pilot endpoint got an update at all. A pilot that restarts for its updates no longer halts the rollout.
- **Debian & Ubuntu Packages Wrongly Shown as Clean**: *CVE Radar* asked OSV.dev for the installed package name, which lists nothing for packages such as `libssl3` and `openssh-server`. It now asks for the source package. Wrong entries in the built-in list were corrected, made-up CVSS scores are gone, and *Outside Lookups & Privacy* has a switch for the feeds.
- **Backups Counted on Every Windows PC**: The backup service that every Windows has no longer marks an endpoint as backed up and billed.
- **TrueNAS Hosts of Other Customers**: A role limited to some customers can no longer change or delete the TrueNAS hosts of the others, and a changed address needs the API key again.
- **Warranties of Computers With the Same Made-Up Serial Number**: Endpoints that report a text such as *Default string* as their serial number keep their own warranty entries.
- **ENTSO-E Prices of Two Days Mixed**: *Electricity Spot-Price Rack Cost* now shows only the prices of today and fills hours that ENTSO-E leaves out because the price stayed the same.
- **Malware Alerts That Never Cleared**: Connections, DNS names and files that an endpoint no longer reports are now removed, so the same alert does not come back.
- **Android Alert Notifications Now Open the Alerts Tab**: Tapping an alert notification from the Android Companion app now opens the app directly to the *Alerts* tab instead of doing nothing.
- **Extra Space Below Mobile Navigation in Android App**: Removed the duplicate bottom safe-area gap between the `/mobile` bottom navigation bar and the Android Companion tab bar when `/mobile` is viewed inside the Android app.
- **Finished Kubernetes Jobs Shown as Finished**: Pods in the *Succeeded* state (such as completed installation jobs) are now shown in grey as finished and excluded from the active pod count in both *Stats → Docker & Kubernetes* and the device side panel.
- **Mislabeled and Duplicate Hardware Warranties Cleaned Up**: Old automatic warranty entries that mislabeled non-Lenovo hardware (such as Raspberry Pis and Macs) as Lenovo with an *Unknown* status, along with duplicate or orphaned entries left behind after re-enrolling or deleting an endpoint, are now pruned automatically while keeping manual entries and real expiry dates.
- **Faster Web Terminal & Remote Desktop Keystrokes**: Stopped re-reading and re-parsing the full RMM endpoint state file from disk on every agent authentication during live terminal and Remote Desktop sessions, and disabled TCP Nagle delays on Z9's HTTP server and Windows/Linux/macOS terminal relays.
- **Browser H.264 Video Decoding Over WebSocket**: Remote Desktop's browser video decoder now configures Annex-B framing for H.264 chunks so WebSocket video streams decode cleanly instead of falling back to JPEG.
- **Python Agent Compatibility & Update Safety**: Fixed the Python RMM agent's reboot check to work on Python 3.6 again, and hardened self-updates in both Python agents to syntax-check downloaded scripts and clean up temporary files if an update is interrupted.
- **macOS Remote Desktop Chat Over Pinned HTTPS**: Replies sent from the macOS Live Support Chat dialog now use the agent's pinned TLS client instead of a default HTTP client, so chat replies work against servers with a self-signed or Private CA certificate, and multi-line chat messages are escaped cleanly in AppleScript.
- **Windows Agent Service & Registry Safety**: Fixed a mutex handle leak when a second Windows agent instance exits while waiting on the lock, and tightened buffer alignment and length checks when reading Windows services and registry software entries.

## [5.39.1] — 2026-12-27

### Added & Changed
- **Faster Web Terminal**: the terminal keeps its connection to Z9 open instead of making a new one for every message, on Linux, macOS and Windows. *Command Prompt* and *PowerShell* send their output as soon as it arrives.
- **Faster Remote Desktop**: the picture is refreshed as soon as you click or type, and pictures without a video encoder come up to 30 times a second instead of 15. Update the agents on Windows and macOS to get this.
- **Video Encoder Is Tried First**: the agent makes one test picture with a hardware video encoder before using it. If the graphics card or its driver does not work, it takes another encoder or sends pictures.
- **Service Certificate Warning Days**: *Settings → Alerts, Backups & Reports → Webhook Alerts* now lets you set how many days before expiry the certificates of HTTPS services give a warning (1 to 180 days, 14 at first). Service alerts, the network digest and the service badges use it.

### Fixed
- **Terminal Output After a Broken Connection**: in *Command Prompt* and *PowerShell* a piece of output was lost when the connection broke while sending it. It is now sent again, and Z9 shows and records it only once.

## [5.39.0] — 2026-12-27

### Security
- **Enabling Remote Execution Asks First**: Turning on *Remote Exec* for an endpoint under *RMM → Endpoints* now requires a fresh confirmation.
- **Rack Sensor SNMP Passwords Hidden**: The SNMP community string in *Rack → Rack Environmental & Leak Sensor Wall* is now masked when read and kept on edits.
- **Safer HTTPS, Guest Wi-Fi and Migration Bundles**: Let's Encrypt now hides the account e-mail from non-administrators, writes its account key with private permissions from the start, and prevents two requests from running at once. FTPS signage uploads now verify the server's certificate, so a server with a self-signed one is refused, signed-in browsers keep seeing Guest Wi-Fi QR codes when the public infoscreen is off, and migration bundles without secrets now strip numeric secret fields and tokens inside Discord, Slack and Telegram webhook paths.

### Added & Changed
- **Faster Page Loads**: The server sends the page compressed, about a third of the size, and the browser keeps scripts and styles until they change. Opening Z9 again fetches only the map and the live data. After an update, only the files that changed are fetched. The *Automation* and *Tools* pages, the RMM page, the MSP dashboard, *Enterprise Ops* and the remote windows load when you open them.
- **Plugins Keep Working After the Rename**: The modules inside Z9 are now called `z9_…` in place of `lannoc_…`. A plugin that imports an old name gets the new module. Plugins have a manual page now.
- **Manual Pages for RMM**: How to [merge duplicate endpoints](docs/manual/merging-endpoints.md), use [rules, probes and Quick Jobs](docs/manual/rules-probes-and-quick-jobs.md), and handle [Docker and Podman on endpoints](docs/manual/endpoint-containers.md). The page on [Remote Desktop](docs/manual/live-sessions.md) now covers every button, why there may be no picture, and what a Mac needs.
- **Manual Pages for Automation and Tools**: How to use the [flow builder](docs/manual/flow-builder.md), [self-healing rules](docs/manual/self-healing.md), the [Operations Suite](docs/manual/operations-suite.md) and the [map tools](docs/manual/map-tools.md).
- **Delete Custom Fields & Reorder Boot Steps**: Custom fields under *RMM → Policies & PSA → Custom Fields* can now be deleted with confirmation, and individual steps in *Automation → WoL & Boot Sequences* can be moved up, down or removed.

### Fixed
- **Spoken Alerts in Your Language**: The page always told the browser that it was in English, so spoken alerts in other languages were read with an English voice, and screen readers did the same.
- **Help for the Tab You See**: The help button in *RMM → Ops & Radars* and *Policies & PSA* always showed the topic of the first tab, and in the *App Store* the one for *Deep Control*.
- **Open in RMM Opens the Computer**: *Open in RMM* in the panel of a device showed the list of endpoints instead of that computer.
- **Search Opens the Computer Itself**: Opening a computer or customer from *Search All* or the MSP tab showed the RMM sub-tab you used last, when that was not *Endpoints*.
- **PIN Button in Your Language**: The button that saves a new Admin PIN under *Settings → Security & API* was always in English.
- **Old Files Leave the Browser**: Files of earlier versions that the browser kept for offline use were never removed. This update clears them once.
- **Post-Mortems Without a Guess**: A post-mortem without your own summary no longer says that the connection recovered. Neighbor devices are listed with their state.
- **Reliable Background Jobs, Rack Sensors & TLS**: Periodic warranty, MDM, certificate, patch-approval and LAPS checks no longer miss runs, rack sensors keep their alert state on edit and stop cleanly at 60, Let's Encrypt auto-renewal no longer turns HTTPS back on if you turned it off, unreadable certificates are renewed, and HTTP-to-HTTPS redirects work with IPv6 addresses.
- **Windows Hostname Restarts, Linux SSDP & Remote Site Scans**: Restarting a Windows host saved by name now works, SSDP discovery on Linux searches every local IPv4 network, Prometheus and the network digest agree on storage pool health, service scans skip remote site-agent devices, and Windows Multi-WAN settings warn if an interface name is entered instead of an IP address.
- **Wallboard, IPv6, RMM Drives & Mobile Page**: The wallboard clock follows Z9's language, the IPv6 prefix-changed banner can be dismissed, *JSM Assets* recovers when you reopen *Settings*, a browser with Web Push no longer shows the same *device offline* alert twice, RMM drives without a percentage show a dash instead of 0 %, and printable QR labels on `/mobile` open cleanly when sign-in is required.

## [5.38.0] — 2026-12-27

### Security
- **The Map Stayed in the Browser After Signing Out**: With *Require Login Screen* on, the browser kept a copy of the map after you signed out, and drew it behind the sign-in page. Signing out now removes the copy and shows the sign-in page at once. Only a map with unsaved changes is kept, and it is not shown before the next sign-in.
- **Other Websites Could Read an Open Map**: Without *Require Login Screen*, a page of another website open in the same browser could load the map from Z9. The browser now refuses that.
- **Sign-In Sent to Other Programs**: The page sent the administrator's sign-in along with requests to other programs on the same computer. It now goes only to the Z9 server the page came from.
- **Map Values Could Carry HTML**: Ping times, router load, link rates and client counts of a saved or imported map were drawn without a check, so a prepared file could run code in the browser. They are now always shown as text.

### Added & Changed
- **Manual Page for Editing the Map**: How to [edit and save the map](docs/manual/map-editing.md): undo, unsaved changes, connections, walls and scale.
- **Manual Pages for Finding and Adding Devices**: How [the filters, the default view and the device list](docs/manual/map-view-and-device-list.md) work, and how to [add devices](docs/manual/adding-devices.md) by hand or after a scan.
- **More Changes Can Be Undone**: Adding and deleting networks, setting the scale of the floor plan and the PoE budget of a switch now have a step in *Undo*.
- **Manual Page for the Mobile Page**: How to open `/mobile`, sign in with an Admin PIN, a Business Mode account or SSO, use the four tabs and the subnet calculator, and what stays on the desktop page. See [the manual](docs/manual/mobile-page.md).
- **16 New Manual Pages**: Code-verified pages in [the manual](docs/manual/README.md) covering Guest Wi-Fi, Rack Designer & cables, floor plans & Campus view, Wallboard & guest links, Local AI & reports, Containers & Services, SSH/WoL & secret references, War Room & scheduled reports, HTTPS & certificate monitoring, WAN & ISP evidence, MSP & Deep Control, backups & standby HA, security audits, smart-home hubs, IPAM & Golden Baseline, and Ansible, hybrid cloud & DNS blockers.
- **Styles in Files of Their Own**: The styles of the page are now 17 files, one per area. Nothing looks different, and after an update the browser always takes the new ones.

### Fixed
- **Unsaved Changes Looked Saved After a Reload**: After loading the page again, *Save* was grey although the changes were only in your browser, and a newer map from the server then replaced them. Z9 now says that they are still there, and merges them with a newer map.
- **Changes Made While Saving Were Lost**: What you changed during a save counted as saved but never reached the server. It now stays unsaved until the next save.
- **An Integration Sync Dropped Unsaved Changes**: Names, rooms and deletions you had not saved were lost when an integration updated the map. They now stay.
- **Old Map After Restoring the Server**: When the server went back to an older map, open pages kept the newer one. They now follow the server.
- **RMM Button on the Wrong Device**: The device list matched endpoints by a part of the name, so *RMM ↗* could open another computer. It now needs the linked device, the address or the whole name.
- **Smaller Map Fixes**: A switch added into a connection keeps the ports at both ends. *Copied* appears only when something was copied. The pill of unapproved devices goes to the next one. Esc ends drawing walls and setting the scale. An emptied address stays empty for a new device. Many messages of the map were only in English.
- **Traffic Flow Kept the Graphics Card Busy**: With *Traffic Flow* on, the browser painted the whole map anew at every frame of the screen. The lines now move ten times a second, and only while the map can be seen: on a map of 120 devices the load on the graphics card fell from 32 % to about 1 %.
- **Mobile Page Sign-In and Sign-Out**: Signing out on `/mobile` left the previous user's devices, endpoints and tickets on the screen, and so did a session that had ended by itself. Both now clear the page. Error messages appear in your language, and creating a ticket or sending a test alert disables the button while it runs.
- **Login Button Said Admin**: In languages other than English and Finnish, the button in the top bar could say *Admin* although nobody was signed in. It now always shows the real state.
- **Kiosk Address Opened Two Screens**: `?kiosk=1` started the wallboard and the saved views on top of each other. It now shows the saved views in turn, and the wallboard only when there are none. `?wallboard=1` works as before.
- **Order of the Wallboard Views**: The order was saved on the server but never read, so a new browser started with the default one. It now takes the saved order.
- **Overlap Warnings for Cloud Networks**: Azure and AWS networks were compared only with the first network of the map. Now all networks in the settings count.
- **Help Text of the TLS Radar**: The text promised alerts that this radar never sends. It now says that it checks only when you start a scan, and where to get alerts.
- **Serbian Cable Labels**: The page of cable labels used Cyrillic letters. It now uses Latin letters like the rest of the Serbian texts.
- **Icon of the Wake Button on the Phone**: The button showed an info sign. It now has a power sign.
- **Pale Text in the Light Themes**: In *Light*, *Slate* and *Paper*, many states, warnings and figures had the colours of the dark themes and were hard to read, and the port names on the front of a switch were black on black. They now use the colours of the theme.
- **Tab Printed Behind the Labels**: Printing cable labels or the health report also printed the tab behind it when that was *Services*, *Zigbee*, *Audit*, *Flows*, *Tools* or *RMM*. Only the labels or the report are printed now.
- **Narrow Screens**: On a phone or in a narrow window, the bookmarks and the legend on the map were squeezed into a small column, and the grid of IP addresses kept its wide cells. Both now fit the screen.
- **Buttons Between Floors Covered the Legend**: On a map with several floors, the buttons that jump to another floor lay on top of the legend. They now stand above the bookmarks.
- **Bad Grade in Green**: The *Executive Grade* of the RMM scorecard was always green, also for an F. The colour now follows the grade.

## [5.37.1] — 2026-12-27

### Security
- **Disk Use Could Carry HTML**: An endpoint could send HTML instead of a number as its disk use, and the box of a device on the map ran it in the browser of whoever opened it. Sizes and percentages are now accepted only as numbers.

### Added & Changed
- **Bulk Changes Ask First**: Installing updates and updating the agent on several endpoints now ask before they start, and the bar says how many of the chosen endpoints the filter hides.
- **Assign Only the Customer or Only the Site**: *Assign Customer / Site* for several endpoints now leaves alone what you do not choose. Before, setting a site removed the customer.
- **Updates Show Where They Are**: Searching for and installing updates on an endpoint now shows whether it is waiting or running until it ends, also after you have been on another tab.
- **Manual Pages for the RMM Page**: How to [enrol endpoints](docs/manual/enrolling-endpoints.md), work with [the list, updates and scripts](docs/manual/managing-endpoints.md), and set up [customers, groups, schedules, log alerts and roles](docs/manual/rmm-customers-groups-roles.md).

### Fixed
- **Typed Text Lost on the RMM Page**: The page is drawn again when new data comes in, and that emptied half-written scripts and forms, closed what was open and moved the cursor. All of it now stays.
- **Errors Looked Like Empty Lists**: When endpoints, scripts or groups could not be loaded, the RMM page showed none. It now keeps the last ones and says what went wrong.
- **RMM Page After Signing In or Changing Language**: The page stayed empty after a sign-in and in the old language after a change. It now updates by itself.
- **Bulk Actions After a Filter Change**: The action went to the endpoints chosen when you pressed the last button, not to those the window was opened for.
- **Command History Without a Reason**: When the history of an endpoint could not be loaded, its place was just empty. It now says why.
- **RMM Texts Only in English**: Event levels, log names, service states, roles, update severities and the colours of the tray menu are now in your language.
- **Made-Up Agent Version**: The RMM settings showed 5.7.1 as the latest agent version when the real one was not known. They now show a dash.

## [5.37.0] — 2026-12-27

### Security
- **Private CA Passphrases Were Shown**: The windows that ask for a passphrase of the private CA showed it in plain text while you typed. It is now hidden.
- **Remote Desktop Session Left Open**: Closing the window while it was reconnecting could leave the new session running on the endpoint. It is now ended.
- **Live Sessions Only From Z9's Own Pages**: The connections of Remote Desktop and the web terminal did not check which page opened them. They now refuse pages of other addresses.

### Added & Changed
- **Choose the Decoy Ports on the Page**: Administrators can now pick the sensors and up to 12 ports under *Audit → LAN Honeypot / Canary Sensors*, and every knock sends an alert. See [the manual](docs/manual/decoy-ports.md).
- **Alerts Inbox in the Android App**: The app keeps the last 100 alerts and approvals of all paired servers, can be muted, and can stay quiet outside the hours you choose. Your own confirmations always arrive.
- **Mobile Page and App Lock in the Android App**: `/mobile` opens in the app, and a PIN or the phone's own lock can protect it. See [the manual](docs/manual/android-companion.md).
- **Manual Page for the Tech Companion**: How to install and remove it, what it can open, and why it does not belong on shared computers. See [the manual](docs/manual/tech-companion.md).
- **Outage Replay in Report E-Mails**: *Incident Replay Clip Attachments* could be switched on but never did anything. The clip now goes along with each network report sent by e-mail.

### Fixed
- **WinGet Pending Microsoft's Approval**: Z9 has been submitted to WinGet and waits for Microsoft's approval, so `winget install stsfin.LANNOC` does not work yet. The README and the web page leave the command out until then. Use the installer from the release page.
- **Windows Installer Missing From v5.36.0**: The installer could not be built, because the list of modules had become longer than a Windows command may be. The list is now passed in a file.
- **Waiting Alerts After an Outage**: An alert that was just being sent when the internet came back could wait another minute. It is now tried again at once.
- **Hidden Tabs by RMM Role**: The setting that hides tabs from an RMM role never had any effect. It now applies to signed-in users whose groups are mapped to a role.
- **Save Could Overwrite Settings That Failed to Load**: Branding, ticketing, IT Glue, high availability, Checkmk, status pages, tab visibility and WebRTC showed empty or default values when loading failed, and *Save* then stored them. These cards now show the error instead.
- **Typed Text Disappeared**: The RMM hubs, *Enterprise Ops*, *Deep Control* and about ten cards in *Settings* were drawn again while you typed. What you type now stays until you save it.
- **Deleting Asks First**: Maintenance windows, patch rings, TLS targets, policy folders, customer portals, portal tokens, update rules, report schedules and logos were removed at the first click. Promoting and halting a patch ring now also asks.
- **Invoices for the Wrong Customer**: *Generate Invoice* silently took the customer of the first contract when none was typed. You now pick the customer from a list, and without one no invoice is made.
- **IDs Had to Be Typed**: Billing, patch rings, custom fields and Microsoft 365 asked for the ID of a customer, group or endpoint. They now offer lists with names.
- **Editing in the Service Provider Tabs**: Policy folders can now be edited, and custom fields show the value that is saved. While you edit, *Cancel* takes you back to an empty form.
- **Failed Requests Looked Like Empty Lists**: Tickets, schedules, captures, containers, blocklist checks and many other lists said that there was nothing when the request had failed. They now say what went wrong.
- **Lists Cut Without a Word**: Tickets, invoices, snapshots, audit records, captures and trace rows ended after a fixed number. The page now says how many more there are.
- **Texts That Stayed in English**: Ticket states, priorities, update kinds, buttons and error messages of the RMM pages are now translated, and these cards change at once when you pick another language. Times follow your time format.
- **Map Filters**: Laptops counted as infrastructure, and VLAN 1 also found 10 and 110. Several VLANs can now be entered with commas, and the clients of an unmanaged switch can be folded too.
- **Floor Buttons on the Map**: Every floor showed the same three letters, such as *Ker*, and Finnish floors were sorted as basements. They now show the number and stand in the right order.
- **Campus Tab**: Devices without a floor or site were put on an invented *1F* or *Default Site*, internet lines that were never checked looked fine, and links between buildings were missing. It now shows only what is known.
- **Internet Lines, HTTPS and Language Editor**: Typed text and pasted certificates disappeared when you opened *Settings* again, and unsaved translations at every new search. They now stay until you save them.
- **Internet Lines Could Be Deleted by Mistake**: When the list failed to load, *Save* stored an empty one. Now nothing can be saved then, and a line starts with new results when its source changes.
- **Automation Monitor on the Wallboard**: Flows that are switched off were listed as armed, most kinds of triggers were left out, and a failed request looked like an empty list.
- **Module Activated Message**: It appeared after every *Save* on an integration, even when nothing was activated. It now appears only when a new integration starts.
- **Files Button in Packet Captures**: It did nothing. It now opens the folder of the capture on the endpoint.
- **Certificate Messages in Your Language**: The reasons why a certificate can't be imported are now translated, and an expired one says so instead of showing negative days.
- **Confirmation Runs Out After 5 Minutes**: Reconnecting Remote Desktop, starting a terminal and other steps then just failed. Z9 now asks for the PIN again, and two actions at once open only one question.
- **Files Copied to the Wrong Folder**: Opening another folder while files were being copied put the rest of them there. They now all go to the folder that was open at the start.
- **Files Replaced Without Asking**: Downloads through the *Tech Companion* and files dropped on Remote Desktop overwrote files with the same name. Downloads now ask first, and dropped files get a number.
- **Tech Companion Installation**: The commands failed when Z9 uses its own certificate. A file could also be lost when the companion could not replace it.
- **Remote Desktop Picture**: *Fullscreen* and *1:1* did not work for live video, an old picture stayed after reconnecting, and the quality could drop to *Low* by itself. Releasing the mouse outside the window also ended the session.
- **Remote Desktop Live Video over HTTP**: WebRTC was never tried when Z9 was opened without HTTPS. It now is, when it is switched on.
- **Remote Desktop Chat**: A message that could not be sent was lost, and times were in UTC. The text now stays, and times follow your time format.
- **Fix Headless Display**: *Close* and *Reconnect* in its window did nothing, and the button was also shown for Macs, where it can't work.
- **Long Text Pasted into Remote Desktop**: Text over 100,000 characters was cut without a word. Z9 now tells you.

## [5.36.0] — 2026-12-26

### Added & Changed
- **Android Companion App for Alerts and Approvals**: You can now pair an Android phone directly with Z9 under *Settings → Alerts, Backups & Reports → Mobile page & browser alerts* by scanning a one-time QR code, without Google, Mozilla or Apple push relays. One app can hold several Z9 servers and asks for your phone lock before approving a flow or confirmation. Pairing and the test alert have been tried on a real phone; HTTPS, approvals and a long time in the background have not. See [the manual](docs/manual/android-companion.md).
- **Off-Hours Schedules Can Switch Computers**: The savings calculator in *Settings → Automation & Power* can now also shut computers down through the Z9 agent and wake them with Wake-on-LAN. It is off until you tick it and confirm, and leaves computers alone that are in use, locked or offline. It has only been tested with synthetic agents. See [the manual](docs/manual/power-schedules.md).
- **Alerts and Reports in Your Language**: Alerts, the network and executive reports, post-mortems and the notes on helpdesk tickets now follow the language of the page. Details of an alert are often still in English, and so is the PDF in languages whose letters it doesn't have. See [the manual](docs/manual/localized-reports.md).
- **Flow Results in Your Language**: The results of the blocks in a flow are translated. Details that come from a device or service stay as they are.
- **Switch Between Client Networks**: Each client network now has its own map and settings, and *Switch* in *Settings → Customization & Modules → Client Networks* opens one. The whole server changes for everybody, and the alerts, flows and schedules of the other networks don't run meanwhile. Not available in Business Mode. See [the manual](docs/manual/client-networks.md).
- **Quarantine Can Block**: A device on *Audit → Quarantine list* can now also be blocked on a UniFi controller or MikroTik router, after a fresh confirmation. Z9 checks on the device that it worked. Flows block only when the new box in the quarantine block is ticked. It has only been tested with synthetic answers. See [the manual](docs/manual/quarantine.md).
- **Software and a Schedule in the Git Library**: The Git-backed library also reads ComStore software, and can sync by itself every 1 to 168 hours. Software that changed in the repository waits for *Sync Now*, because a policy would install it on every endpoint. See [the manual](docs/manual/git-library.md).
- **Ask My Network Understands Sentences**: With a local AI switched on, it turns your question into filters. Without one, or when that finds nothing, it searches by keywords as before.
- **AI Build Fails Less Often**: The model is asked for a machine-readable answer, and Z9 waits longer for large models.
- **Confirm on Your Phone**: Where Z9 asks for the Admin PIN again, you can approve on your own phone or browser instead. It has to be signed up for alerts, with a confirmation, by yourself. Browsers signed up before this get the right when you click *Enable Browser Alerts* on them again. See [the manual](docs/manual/web-push.md).
- **Power Use of Dell Servers and UPSes**: The rack cost on *Stats* now also counts the watts of Dell iDRAC, and of a UPS once you have chosen which devices are behind it. Those devices are not counted twice. It has only been tested with synthetic answers. See [the manual](docs/manual/power-cost.md).
- **Smart Plugs Read on a Schedule**: Z9 reads the linked plugs every five minutes and shows a small curve of the watts, also for plugs of IKEA DIRIGERA and Homey. Newer TP-Link plugs work with your TP-Link account. None of it has been tried on a real plug yet. See [the manual](docs/manual/smart-plug-meters.md).
- **Port Control for UniFi and MikroTik SwOS**: The switch front panel in Rack view can now change the VLAN and label of a port on UniFi and SwOS switches, and PoE on UniFi. SwOS was tested on a real CSS326; UniFi only with synthetic answers. See [the manual](docs/manual/switch-faceplate.md).
- **IPsec Tunnels on the VPN Layer**: The map now shows the IPsec tunnels of your MikroTik RouterOS and OPNsense devices, and whether they are up. See [the manual](docs/manual/vpn.md).
- **Sign In to a Linked Server**: Administrators can open a linked Z9 server already signed in, once both servers share a trust secret. See [the manual](docs/manual/federation-sso.md).
- **More Makes in Network Devices**: Nokia, Zyxel Nebula, local Zyxel and Aruba Central devices can now be added to the list in *Settings → Hardware*. Their own cards stay for the settings that the list does not have.
- **Decoy Ports on Servers and Probes**: Network probes and agents on servers can open decoy ports and report who touched one, under *Audit → LAN Honeypot*. They can be switched on only through the API so far. See [the manual](docs/manual/decoy-ports.md).
- **Clients of Sagemcom, OpenWrt and pfSense**: *Sync* in *Network devices* now also reads the devices that these routers know and adds what they tell to the map. It has only been tested with synthetic answers.
- **Note About Spot Prices**: *Stats → Electricity Spot-Price Rack Cost* now says that spot prices work only in euros and for the Nordic and Baltic countries.

### Fixed
- **Undo Keeps What Came From the Server**: Undo also took back devices that a scan or another person had added in the meantime, and after a switch to another client network it could put the old network's map there. Both are fixed, and the undo and redo tooltips are translated.
- **Restore Layout Keeps New Devices**: *Restore Layout* and *Default View* put the whole old map back, without the devices added since. They now restore only positions and the floor plan, and say so when there is nothing to restore.
- **Resizing Undid Your Own Moves**: After an automatic layout, resizing the window arranged the devices again, also those you had moved by hand since. Any change on the map now ends that.
- **Arrange Rooms on Any Floor Plan**: *Arrange Rooms + Fit Floorplan* used fixed room places that fit only one drawing. It now tidies up each room around the place where its devices already are, and enlarges the plan when a room needs more space.
- **One Floor Plan per Floor**: The controls in *Settings* could change another plan than the one chosen in the list, and the list also decided what the map showed. The map now shows the plan of the chosen floor, or else the one for all floors, and the card edits only the plan picked there.
- **Pictures and the Floor Plan in Exports**: The map exported as SVG or PNG had no floor plan and no uploaded icons. They are now part of the file.
- **Photo Uploads**: A photo was put on an old copy of the device when the map was loaded again during the upload. A server error also stored the picture inside the map. It now goes to the right device, and an error is shown.
- **Saved Map Views**: Rooms with names in, for example, Japanese or Cyrillic letters all opened the first of them, and a saved view was deleted at the first click. Each room now opens itself, and deleting asks first.
- **Default View Forgot the Floor Plan**: *Save View as Default* never noted that a floor plan was shown, so *Default View* always hid it. Save the view again to keep the plan.
- **Wallboard Room Tour**: Leaving the wallboard during the tour kept the filter of the last room, so devices seemed to be missing. The map now shows again what it showed before. *Esc* in an open window no longer closes the wallboard too.
- **Battery View**: The battery colours of the map read a field that no device has any more, so nothing was coloured.
- **Wi-Fi Planner**: Access points could be moved in read-only mode, *Reset* came undone at the next visit, and opening the planner changed positions. Moving can now be undone and works by touch, as does the minimap.
- **Port Panel**: Assigning a link or a VLAN to a port could not be undone and was offered in read-only mode, and every SFP port was labelled SFP+. All three are fixed.
- **Offline Access Points in the Wi-Fi Rings**: Rings were drawn for access points that are offline or belong to a site that is filtered out.
- **Tools Keep What You Typed**: The print studio, guest Wi-Fi and several settings cards were drawn anew at every click on their tab and at a language change, so unsaved text was lost. It now stays.
- **Guest Wi-Fi Settings Are Safe**: When the guest Wi-Fi settings could not be loaded, the page showed default values, and *Save* or *Rotate* stored them over your own. It now shows the error instead, and *Rotate* asks first.
- **Business Mode Settings Are Safe**: When the Business Mode settings could not be loaded, the card said *Not Configured*, and *Save* would have switched Business Mode off. A typed database address, a half-typed account or a new 2FA secret also survives a click on *Settings* now.
- **Database Encryption Is Followed**: *Init Schema & Migrate* and the check before Business Mode is switched on ignored the chosen encryption. Both now use it.
- **Sign-In Page Closes and Opens Reliably**: The sign-in page stayed open after unlocking in the PIN window, and never appeared when its first request failed. Both are fixed.
- **NOC Tools Show Errors**: Bandwidth, Proxmox, vendor, DHCP/DNS, firmware and cable trace results stayed on "Loading…" for ever when a request failed, and other lists looked empty. They now show the error.
- **Deep Scan of All Devices**: Closing the window during a deep port scan of all devices started every remaining scan at once, and *Cancel* could hang. The scans now run one after the other, and *Cancel* ends them.
- **Vendor Logins Are Not Lost**: Saving or deleting one vendor device rewrote the whole list, which could lose the others. Each is now added or deleted by itself.
- **Saved Views and Kiosk Mode Work**: Saved views never filtered the map, and the kiosk used only the time of the first view. Both work now, and a guest link really hides the editing buttons.
- **Text Overrides Work**: Your own words for texts of the page (*Custom UI String Overrides*) were saved but never shown.
- **Questions Before Deleting**: Maintenance windows, saved views, guest links, syslog messages, vendor devices, security groups, sign-ins and audit bundles were removed at the first click. Z9 now asks first, and also before *Migrate* replaces the map in the database.
- **Two Dead Tools**: *Topology Time-Travel* in *Tools* opened a menu instead of the time travel, and the compliance pack could not be downloaded while a sign-in was required.
- **Labels in 31 Languages**: The words on printed labels existed in 12 languages. They now follow every language of the page.
- **Search With the Keyboard**: *Search All* and the command palette can now be used with the arrow keys, Enter and Escape. The palette found only the first 200 devices; it now finds all.
- **Typed Text Stays in Settings**: Text you had typed but not saved in *Settings* was lost whenever the settings were read again, for example every 30 seconds without a router, after saving another card or when somebody saved the map. It now stays until you save it.
- **Save No Longer Stores Empty Settings**: When the settings had not loaded, *Save* replaced them with empty or default values. The cards for routers, alerts, reports, MAC lookup, SNMP, iLO, Nebula, Aruba Central, Homey, Hue, DIRIGERA, Home Assistant and others now say so and save nothing. PrusaLink, TrueNAS, Windows Server and the WAN monitor each save only their own values.
- **Uptime Is Measured**: The uptime card and heatmap showed 100 % and green days for devices without any data, and counted only the newest 250 events. They now use the samples that Z9 takes every 5 minutes, and days without data are grey.
- **Questions Before Deleting**: Watched domains, saved secrets, synced Hue and Homey devices and the pinned baseline were removed or replaced at the first click. Z9 now asks first.
- **Failed Requests Are Shown**: Service checks, alerts, backups, domains and the VPN sync said "nothing yet" or "0 found" when the request had failed. They now show the error.
- **Statistics Cards Hold Still**: Several cards on *Stats* were redrawn at every live update, so clicks and the selected field were lost. They are now redrawn only when something changed.
- **Jump From IPAM to the Device**: A click on an address in *IPAM* opened the map on that device, but the map zoomed back out at once. It now stays on the device.
- **No Made-Up Network**: IPAM and the Markdown export showed 192.168.0.0/24 when no network was known. IPAM now tells you to scan or add a device, and the export shows a dash.
- **Safer CSV Export**: A device name that starts with `=`, `+`, `-` or `@` could run as a formula in Excel, and letters such as ä were garbled there. Both are fixed.
- **Read-Only View Saves Nothing**: In read-only mode Docker discovery, VPN sync, vendor changes and the order of cards could still be saved.
- **Sign-In State After a Failed Request**: One failed request could make the page look unlocked or offline.
- **Labels in Your Language**: Labels such as *Address*, *Battery* and *Firmware* in device details, and several messages on the live, statistics and settings cards, were always in English.
- **Switches Follow Their MAC Address**: When a SwOS switch got a new address, its entry in *Settings → Hardware → Network devices* kept the old one. Z9 now changes the entry itself once the switch answers at the new address. For other makes it also asks after a failed sync, because their sign-in would hand the password to a device that only pretends to be yours. See [the manual](docs/manual/mac-address-binding.md).
- **Green Dots After a Restart**: *Settings → Hardware → Network devices* forgot the last sync of every device when the server restarted, so after syncing one device only that one had a green dot. The last sync is now kept.
- **Plug Power on the Device Panel**: The watts of a linked smart plug appeared only if the first device you opened was on Wi-Fi, and then broke the panel. They now show for every device with a linked plug.
- **Every Network Device Syncs by Itself**: The status scan skipped switches and modems saved on the older cards with *Auto-sync* off, a box the list no longer shows, and never read OpenWrt, pfSense, fibre gateways, Nokia and local Zyxel devices. It now syncs every device in the list that is not paused, and shows the computers behind a Sagemcom modem.
- **Emergency Code Button**: *Use an emergency code* showed every time Z9 asked you to sign in. It now shows only while a code made on the server is waiting to be used.
- **Switches Without HTTPS**: Port changes on Aruba and RouterOS always used HTTPS, even when it was switched off for the device.
- **Single Sign-On Settings Kept**: The settings card opened empty when nobody was signed in, and *Save* right after signing in could store those empty fields. *Save* now waits until the saved values are there, also for the VPN mesh, Git backup and Proxmox.
- **Typed Text Stays**: Text you had typed into the cards for cameras, linked servers, PoE, single sign-on and others was lost when you opened another tab. It now stays until you save it.
- **No Page Reload for Newer Maps**: In Business Mode the whole page reloaded when somebody else saved the map, and unsaved text was lost. The page now only fetches the new map.
- **Questions Before Deleting**: Cameras, linked servers, disks, ping targets, PoE switches, change log entries and canary hits were deleted at the first click. Z9 now asks first.
- **Cards That Hid Errors**: One failed request left out six settings cards, and the Docker port card showed *Loading* forever. Each card now shows its own error, and lists say how many entries they leave out.
- **Wallboard Link**: *Copy Kiosk URL* said it had worked without HTTPS although nothing was copied, and its icon disappeared.
- **Wi-Fi Rings on the Map**: The rings were also drawn around laptops and other devices with "ap" in their name.
- **Unsaved Flows Stay**: Changes to a flow were lost at every click on the *Automation* tab, and saving one flow threw away the changes in the others. They now stay until you save them.
- **"Not" in Flow Conditions**: Typing `false` into the *negate* field of an *IF* or *AND / OR* block turned the condition around. The field is now a checkbox, and flows saved with that text work as meant.
- **Settings That Could Be Emptied**: When the saved values of power costs, the flow scheduler, JSM Assets or the public status page could not be loaded, *Save* stored empty or default values over them. These cards now show the error and a button to try again.
- **Boot Sequences with Several Devices**: A sequence could only hold one device. Saving another device under the same name now adds it as the next step.
- **War Room on the Map**: An outage opened by somebody else now shows on the map within 30 seconds, and its text can be read in light themes. A failed request no longer shows *STANDBY*.
- **More Questions Before Deleting**: Floor links, quarantine entries, war room notes, extra power devices, off-hours schedules and remote edge peers were deleted at the first click, and a webhook secret was replaced without asking.
- **Buttons That Claimed Success**: Refresh and copy buttons showed a check mark even when nothing was refreshed or copied.
- **Fewer Outside Lookups**: The public address and blocklists were looked up at every visit to *Stats*. The answer is now kept for 10 minutes, and the refresh button asks again.

## [5.35.0] — 2026-12-26

### Security
- **DNS Changes in the Audit Log**: saving, importing or deleting a DNS provider, zone or Let's Encrypt certificate entry is now recorded in the audit log with the actor and target, without storing any credentials.
- **Alerts When Certificate Renewal Fails**: when a Let's Encrypt renewal under *Settings → Security → Domain & DNS Zones* fails, Z9 now sends an alert with the error and days left on the certificate, and sends a recovery alert when renewal succeeds again.
- **Older Recovery Keys and Runbook Secrets Are Encrypted**: on startup, Z9 now encrypts any BitLocker keys, FileVault keys and runbook secrets saved as plain text before v5.34.0 in place using `.z9_secrets.key`.
- **Choose Which Actions Ask for a Confirmation**: *Settings → Security → Step-Up Confirmation* now has a switch each for scripts and software, LAPS and the Private CA, DNS and certificates, switch ports, and restoring a backup. Remote Desktop, the terminal, recovery keys and restarts always ask. See [the manual](docs/manual/step-up-confirmation.md).
- **Errors of the Server No Longer Show Its File Paths**: an unexpected error now answers `500` instead of `400` on `POST` routes, without paths of the server in the text. That a device or a service didn't answer is still said as before.
- **A Module That Is Turned Off Is Closed on the Server Too**: before, a switch under *Settings → Customization & Modules* only hid the tab, except for *DNS Zones*. Now its cards in Settings go away as well, and its API routes answer `403`. What other parts of Z9 use, such as confirmations, tickets and the war room, stays open. See [the manual](docs/manual/module-switches.md).
- **Five Routes Only Asked for a Sign-In**: marking an invoice as sent, saving local VPN peers, moving a device to a new address, testing a flow block and trying a patch policy now need the right to change settings. A test checks every route that changes something.
- **Support Requests Need the Agent's Token**: anybody who could reach the server was able to raise a support request in the name of an endpoint. The agent now sends it with its own token. *Request Remote Support* on Windows works again once the agent is updated.

### Added & Changed
- **Bulk Mobile Devices Card**: *Settings → Discovery & Topology → Mobile Devices* now shows devices that frequently leave the network so you can accept suggestions or mark and unmark multiple devices as mobile at once. See [the manual](docs/manual/mobile-devices.md).
- **Smart Plug Powered Device Links**: the *Smart Plug Power-Cycle Automation* card under *Settings → Automation & Workflows* now lets you link or unlink each smart plug to the map device it powers so War Room locks protect its plug too. See [the manual](docs/manual/smart-plug-links.md).
- **ComStore Software Policies on the Page**: *Settings → RMM → ComStore* has a *Software Policies* section where you create, edit, run and delete policies that install apps in a policy folder and keep them up to date. Before, this was only possible through the API. See [the manual](docs/manual/comstore-policies.md).
- **Status Pages and Customer Portal in Every Language**: public status pages and customer portals follow the language of the visitor's browser in all 31 languages, the states of services, tickets and invoices too. Before, there were 12 languages, and the states were in English. See [the manual](docs/manual/status-pages-and-portal.md).
- **New Ticket Form in the Customer Portal**: customers can open a support ticket on their portal page when the portal allows it.
- **One Card for Google Drive Backups**: *Settings → Backups & Alerts* had two cards for Google Drive, each with its own settings. There is one now, *TrueNAS & Google Drive Backups*, and it takes over what was saved on the other. See [the manual](docs/manual/cloud-backups.md).
- **List of All API Routes in the Manual**: [one page](docs/manual/api-reference.md) lists every route with what it does, who may call it and the module it belongs to. A test fails when the page is out of date.
- **Open Pages Follow the Map**: a page that is open takes over changes from scans, probes and other browsers within 15 seconds. When somebody else saved the map in the meantime, *Save* keeps their changes and yours; before, it put the old state back. See [the manual](docs/manual/live-map-sync.md).
- **Customer Portals on the Page**: *RMM → MSP Hub → Customer Portal* now lists customer portals and lets you create, edit, delete, set passwords and allow new tickets directly on the page. See [the manual](docs/manual/status-pages-and-portal.md).
- **Look Inside a Packet Capture on the Page**: *Tools → Visual WAN Traceroute & Live PCAP* opens `.pcap` and `.pcapng` files of up to 11 MB and lists their HTTP requests, DNS queries and TLS server names. See [the manual](docs/manual/packet-capture.md).
- **Flows and Rules from a Git Repository**: *Settings → Automation & Power → Git-Backed Library* reads flows and compliance rules from a Git repository of your own or somebody else's, with a preview first. New and changed flows are switched off until you have looked at them, and your own flows and rules are never replaced. See [the manual](docs/manual/git-library.md).
- **Choose the Kind of Device for NetBox and Snipe-IT**: *Settings → Integrations → NetBox & Snipe-IT CMDB Sync* has a device type and role (NetBox) or a model and status (Snipe-IT) for each category on your map. A device that is new in NetBox also gets its IP address there. See [the manual](docs/manual/cmdb-sync.md).
- **Saved Shutdown Sequences Can Be Edited**: *Settings → Automation & Power → Graceful Shutdown Sequencer* has *Edit* on every sequence, for its name, UPS limit, and the order, commands and waiting times of the steps. See [the manual](docs/manual/shutdown-sequences.md).
- **Alerts When Z9 Is Closed**: *Enable Browser Alerts* under *Settings → Alerts, Backups & Reports → Mobile page & browser alerts* now also signs the browser up for alerts that arrive when no Z9 page is open. This needs HTTPS. The card lists the signed-up browsers and removes them. See [the manual](docs/manual/web-push.md).
- **Answer a Waiting Flow From the Notification**: when a flow waits for approval, the notification has *Approve* and *Decline* buttons. See [the manual](docs/manual/web-push.md).
- **Watts and kWh of TP-Link Kasa Plugs**: *Read Kasa Meter* under *Settings → Automation & Power → Smart Plug Power-Cycle Automation* reads a plug with a meter, and the linked plugs show their last reading. See [the manual](docs/manual/smart-plug-meters.md).
- **Power Cost from Smart Plugs**: *Stats → Electricity Spot-Price Rack Cost* uses the last reading of a smart plug for the device it is linked to, before the watts of an HPE iLO or those typed in the rack. See [the manual](docs/manual/power-cost.md).
- **Flow Settings in Every Language**: the names of many settings in the blocks under *Automation → Flows & Automation* were in English.
- **Remote Desktop Asks in Your Language**: the question whether somebody may see the screen, and the title of the support chat, are in the language of the page that starts the session. This needs the agent of this version.

### Fixed
- **DNS Pushes and Certificate Renewals Ask for the PIN**: both were refused with a note to confirm somewhere else first. The page now asks right away.
- **Saved Racks, Wake Groups and Addresses Can't Be Overwritten by an Empty Card**: when the server refused or missed the request that fills the rack designer, *Wake-on-LAN*, *Containers* or *Nokia* card, the card looked empty and *Save* replaced the real data. The card now shows the error, and saving waits until the data is there.
- **Rack Designer Loses No Changes After Save**: the first change after *Save* was dropped. A rack can also no longer be made smaller than the devices in it, and a device of unknown state is no longer shown as offline.
- **Nokia Certificate Check Can Be Turned On**: *Settings → Switches → Nokia* has the switch *Check the TLS certificate* for NSP and SR Linux. Every save turned the check off before.
- **All Pods on the Services Page**: only the first 30 pods of a Kubernetes node were listed. The search field keeps the cursor where it was, and *Refresh* says why a scan was refused.
- **Settings Can't Be Overwritten by a Card That Failed to Load**: the cards for the VPN, the internet contract and its evidence, cloud accounts, firewalls, alert routing and the status page showed empty fields when their settings could not be read, and *Save* stored the empty fields. *Save* now stays off, and the card shows the reason.
- **One Failed Request No Longer Hides Other Cards**: when the settings of one card could not be read, up to three other cards were missing on the page as well.
- **More Cards Show Their Errors**: the port matrix, ping matrix, change feed, NetFlow matrix, rack sensors and IPAM bar looked empty when their data could not be read. The errors of Uptime Kuma and of firewalls are translated now.
- **Deleting Asks First**: proxy routes, watchdogs, firewall notes, cable book entries, shutdown sequences and rack sensors were deleted with one click.
- **Typing Is No Longer Interrupted**: the filter of the port matrix lost the cursor after each letter, and the form of the shutdown sequences was emptied every two seconds while a sequence ran.
- **Notes of a Device and Changes by Others**: after saving a device's own notes, the next *Save* of the map could overwrite what somebody else had changed in the meantime.
- **Proxy Routes Without HTTPS**: a route added by hand was always marked as HTTPS. There is a box for it now.
- **Errors Instead of Empty Tables**: *iPerf3*, *Mesh ping*, *Expiry calendar*, *Containers* and the Nokia services window now show why a request failed. The *Copy* button of the Kubernetes help works over plain http too.
- **Help for the Private CA**: the ? button never showed the topic about the certificate authority, because clicking the button took the cursor out of the card. It now opens when you are in that card.
- **Esc after opening the help twice**: the next Esc did nothing. It now reaches the window behind again.
- **Device list of the quick console**: the list of addresses was empty after signing in to Business Mode, and lacked devices added since the page was opened. It now follows the map.
- **Errors in the Operations Suite**: some messages were shown in English only. They are now translated where a translation exists.
- **Device Stickers Open Their Device**: scanning the QR code of a sticker opened only the map. It now opens the device, with stickers that are already printed too, and after a sign-in. The sticker page holds all devices instead of the first 48 and is in your language.
- **The Page Waits for the New Version After an Update**: it was loaded again after a few seconds, often while Z9 was still starting. It now waits until the new version answers, and says so when that takes more than five minutes.
- **Dashboard Profiles, Update and AI Settings Are Kept When They Can't Be Loaded**: *Save* could store an empty list of profiles or an empty webhook address. Saving now waits until the settings are there, and deleting a profile asks first.
- **Printable Homelab Binder in Your Language**: *Export → Printable Homelab Binder* was in English, and a rack that could not be read was left out silently.
- **Ansible Inventory Downloads in Business Mode**: *Export → Ansible Inventory* opened an error page instead of the file when a sign-in was needed.
- **One Question at a Time in the AI Window**: a second question sent before the answer mixed up the conversation.
- **Blocked Print Window Is Reported**: the QR & Cable Print Studio, post-mortems and AI incident reports did nothing when the browser blocked their window.
- **Reports and Lists Download When a Sign-In Is Needed**: links such as the asset list, the compliance and uptime reports and the guest Wi-Fi poster opened an error instead of the file.
- **Results Stay When a Tab Is Opened Again**: the results of the DNS check, the subnet planner and the encryption audit, AI reports and typed text on *Stats*, *Audit* and *Settings* were lost with each click on the tab.
- **Notes of Several Incidents**: notes typed for one incident were lost when another one was saved or closed. The list also shows more than 12 incidents, and deleting asks first.
- **More Settings Can't Be Overwritten by a Card That Failed to Load**: this now also holds for the DNS blocker, sound alerts, local AI options, CMDB sync and the number of backups to keep.
- **More Cards Show Their Errors**: when nothing could be loaded, the health advisor showed the best grade, and the Wi-Fi radar, presence, DNS statistics and post-mortems looked empty. Maintenance windows, assets and self-healing rules now load one by one.
- **Number of Backups to Keep**: this setting was missing from the page. It is back under *Settings → Alerts, Backups & Reports*.
- **All Findings of the Encryption Audit**: only the first problem of each service was shown.
- **Subnet Planner**: the list stopped at 32 networks without a word. It now says how many there are.
- **Post-Mortems Find a Device by Its Address**: only the name or the ID worked.
- **Hover Box of a Link Without a Type**: it showed the text `ui.textMap.` in place of the type.
- **Cards in the Language You Choose**: some cards kept the old language after a change until the page was loaded again.

## [5.34.1] — 2026-12-25

### Security
- **Location of TP-Link Plugs**: a plug tells the coordinates of your home, and Z9 saved and showed them with its data (`modules/integrations/lannoc_tplink.py`). They are left out now, and the saved ones go with the next check.
- **Passwords Do Not Follow a Redirect**: when a Linksys router or a FortiGate pointed to another address, Z9 sent the password or token there too. It now stops and names the address.

### Added & Changed
- **Emergency Sign-In on the Page**: the window for the Admin PIN and the sign-in page have a field for the code that `--break-glass` gives. Before, the code only worked with a command, and that did not sign the browser in. See [the manual](docs/manual/break-glass.md).
- **Emergency Sign-In on Windows**: `LAN-NOC.exe --break-glass` shows the code in a window. Before, it opened the browser, or wrote the code only to the log file.
- **Zone File on the Page**: a DNS zone can be imported from a pasted zone file. Before, the page only said that this was possible.
- **Hetzner Cloud DNS** is a DNS provider of its own now, beside the old DNS Console.

### Fixed
- **Certificates with lego 5** could not be issued, because its command line has changed. Both versions work now.
- **Certificate Renewal** was often stopped before it began: lego waits up to 8 minutes first, and Z9 stopped it after 3. Pressing *Issue / Renew Now* too early also moved the next renewal past the end of the certificate.
- **Test Certificates**: a real certificate never replaced one of the test CA, and Z9 still showed it as issued.
- **BIND / RFC 2136**: a push was reported as done, but never reached the name server.
- **Google Cloud DNS** worked either for the records or for the certificates, never for both with the same key.
- **PowerDNS and Custom DNS Providers**: the server name was missing or not used, and certificates of custom providers never got their credentials.
- **Importing a DNS Zone** lost the Cloudflare proxy setting and the zone's own TTL, so the next push would have changed them. Long TXT records in brackets (DKIM) were cut off. If you imported a Cloudflare zone before, import it again before you push.
- **DNS Providers with Similar IDs** such as `a-b` and `a_b` were mixed up in a push.
- **Huawei Routers That Want a Sign-In** were shown as working, without any data. The card now says that the sign-in was refused.
- **HomeKit Accessories**: any web page with a password counted as one.
- **FortiGate and Netgear**: the serial number and version of a FortiGate were missing, and a long device list of a Netgear router was cut off.
- **Addresses with `http://` or `https://`** work for every brand on the *Vendor & IoT APIs* card, and its errors are in your language.
- **Wait Until Service Recovers**: this flow block looked once and did not wait. It now waits until the service runs or the time is over, and fails when the endpoint has no such service.
- **Last Scanned** did not show when an endpoint last searched for updates, but its first search or its last check-in. The new agent reports the real time, and an older search no longer replaces a newer list.

## [5.34.0] — 2026-12-25

### Security
- **Hardening Check for Endpoints**: a card in *Audit* checks each endpoint against the CIS Level 1 rules: firewall, SMBv1, Remote Desktop sign-in, disk encryption, UAC, SSH root login and automatic updates (`modules/security/lannoc_cis_benchmark.py`). A button fixes what is safe to change. Disk encryption, the Linux firewall and SSH stay as they are, since a mistake there can lock you out.
- **Traffic to Known Bad Addresses**: a card in *Audit* compares the addresses in your NetFlow and sFlow traffic with the public lists of abuse.ch, and alerts when a device talks to one (`modules/security/lannoc_threat_radar.py`). The lists are only fetched after you turn it on under *Settings → Security*.
- **Unknown DHCP Servers Are Found**: Z9 asks the network every 30 minutes which DHCP servers answer, and alerts about one you have not approved. The check existed before, but nothing told it what was on the network (`modules/security/lannoc_dhcp_arp_guard.py`).
- **Emergency Sign-In**: when nobody can sign in any more, `python3 serve_map.py --break-glass` on the server gives a code for one administrator sign-in. It works once and for 15 minutes, and using it is logged and sends an alert. See [the manual](docs/manual/break-glass.md).
- **Revoked Certificates and a Backup of the Root Key**: the private CA publishes a signed list of the certificates you revoked. Its root key can be saved to a file with a passphrase and restored on another server (`modules/security/lannoc_private_ca.py`). Before, a restored server had no CA.
- **Disk Recovery Keys and Runbook Secrets Are Encrypted**: BitLocker and FileVault keys and the secrets in the runbook wiki were stored as plain text (`modules/core/lannoc_secret_box.py`). New ones are encrypted now. Older ones follow when they are saved again. The key is `.z9_secrets.key` in the data folder, and a backup needs both. A runbook secret can be shown again after a confirmation, and that is logged.
- **Choose What Counts as a Confirmation**: under Step-Up you can choose which of Admin PIN, single sign-on and passkey count. The last one that works cannot be turned off.
- **Scheduled Scripts Ask for a Confirmation**: saving, resuming or starting a script schedule now needs a fresh Admin PIN, passkey or single sign-on, like a script that is run by hand (`modules/rmm/lannoc_rmm_admin_routes.py`). Pausing one does not.
- **Rules for New Endpoints Ask Too**: a rule that runs a script on every new endpoint now needs the same confirmation when it is saved or resumed (`modules/rmm/lannoc_rmm_admin_routes.py`). Pausing one does not.
- **Schedules Stay With Their Customer**: a role limited to some customers can no longer reach another customer's endpoint through a schedule for a group that holds it (`modules/rmm/lannoc_rmm_scope_gate.py`).
- **Installing Approved Updates Asks First**: *Evaluate Now* under *Patch Policies* installs updates, and needs a fresh Admin PIN, passkey or single sign-on for it now (`modules/rmm/lannoc_patch_approval.py`). So does switching on the automatic installs.
- **Commands in the Ansible Inventory**: someone who may only edit the map could get a command into the next playbook run, through the address or user name of a device (`modules/automation/lannoc_ansible.py`). Such a value is now left out.
- **Ansible Checks the Device**: playbooks and quick actions refuse a device whose SSH key is not the same as before, like the rest of Z9. If you replaced the device, choose *Forget* for it on the card *Known SSH Devices*.
- **Accepting New Administrators**: *Accept as Baseline* also accepted administrators that were found after the page was opened. Those stay an alert now.
- **Microsoft 365 Settings of Other Customers**: a role limited to some customers saw the saved Microsoft 365 settings of all of them and could change them (`modules/integrations/lannoc_m365_edr.py`).
- **Custom Fields of Other Customers**: a role limited to some customers could change the custom fields of the others through the API, by writing the word *customer* with a capital letter (`modules/rmm/lannoc_custom_fields.py`).
- **Secrets Inside Text Fields**: a text field that contained the placeholder of a secret field put the secret into the script, and the console showed it. A filled-in value is no longer filled in a second time.
- **SNMP Community of a Moved Probe**: changing only the address of a probe through the API sent its community to the new device (`modules/rmm/lannoc_custom_probes.py`). It has to be entered again now.
- **Removing a Mac App**: the ID that an app gives itself was put into a command that runs as root, so an app made for that could run its own when it was removed (`modules/rmm/lannoc_rmm_inventory.py`). Only a real ID is used now.

### Added & Changed
- **Send Devices to NetBox, Snipe-IT and JSM Assets**: choose devices on the map and create or update them there. A preview shows what will change, and a field that somebody changed there is never overwritten (`modules/integrations/lannoc_cmdb_push.py`). Tested with synthetic answers only, not with the real services.
- **Switch Front Panel in the Rack**: Rack view draws the ports of each switch with their lights and PoE watts. Click one to change its VLAN, label or PoE on HP Aruba and MikroTik RouterOS switches, or to restart PoE on UniFi (`modules/integrations/lannoc_switch_control.py`). Not tried on real switches yet: see [the manual](docs/manual/switch-faceplate.md).
- **One Alert for an Outage**: when a device goes down that you marked as critical, one alert names it and everything cut off behind it, instead of one alert each (`modules/automation/lannoc_alert_correlation.py`). A device that keeps going up and down gives one alert. If nobody takes the alert, it is sent again. The card shows every alert that was held back.
- **Standby Server Kept Up to Date**: the main server can send an encrypted copy of the map, endpoints, tickets and templates to the standby server on a schedule, and both show how old it is (`modules/core/lannoc_ha_snapshot.py`). An older copy never replaces a newer one. A copy can be up to 64 MB instead of 16.
- **Pages for Your Boards**: a saved board opens as a page with live figures. One can be the start page, and a link shows a board to somebody without a sign-in, read-only, until you withdraw it (`modules/core/lannoc_custom_dashboards.py`).
- **Wallboard for Linked Servers**: one page shows the state of all linked Z9 servers, with a link to open each (`modules/map/lannoc_linked_sites.py`).
- **VPN Connections on the Map**: a layer that you can switch on draws WireGuard, Tailscale and ZeroTier connections with their response time and last handshake (`modules/integrations/lannoc_mesh_overlay.py`).
- **Mobile Devices**: mark a laptop, phone or tablet as mobile, and it counts as *away* instead of offline when it leaves the network. There is no alarm, and the health score and uptime stay as they are.
- **Ticket Desk**: *Enterprise Ops* has a tab that lists the tickets, creates and deletes them and changes their state. *Search All* opens a ticket there.
- **Status Pages and Helpdesk Settings**: both have a tab now; before, they worked only through the API. The password of a status page is no longer part of its address, and the page follows the visitor's language (12 languages).
- **Customer Portal Page**: customers open `/portal/<name>` with their password and see their endpoints, tickets and invoices, in 12 languages (`modules/rmm/lannoc_customer_portal.py`). An invoice appears there once you press *Mark as sent*.
- **Configuration Rules on the Page**: a tab to write rules for saved switch and router settings and see which device breaks one. The daily check knows the real kind of device now, and sends an alert (`modules/rmm/lannoc_config_rules.py`).
- **Golden Templates Fix More**: *Fix now* also starts a service that has to run. The templates are checked every 6 hours, with an alert when an endpoint differs (`modules/rmm/lannoc_golden_templates.py`).
- **Policy Folders Set Alert Limits**: an endpoint in a folder gets an alert when a disk goes over the folder's limit, or when the processor or memory stays over it for five minutes. The alert goes away by itself, and the folder's tray name now appears on Windows. The folder can be chosen on the *Settings* tab of the endpoint.
- **Choose Where a ComStore App Goes**: *Queue* asks for the endpoints or the customer. Before, it sent the app to every endpoint that was online.
- **The Same Computer Enrolled Twice**: *Merge Endpoints* suggests entries with the same name, MAC or serial number. The customer, site, notes and custom fields come along, and it can be undone (`modules/rmm/lannoc_endpoint_merge.py`).
- **Locks Count for Patches Too**: a scheduled patch run does not restart an endpoint that is locked in the war room.
- **Sign In With an Account on the Phone**: `/mobile` takes a Business Mode account or single sign-on, not only the Admin PIN.
- **Your Own Security Groups**: Business Mode has a page to make and edit groups and their permissions. The *Administrators* group cannot be deleted or lose its right to manage users.
- **What Idle Machines Cost**: the list of idle machines shows an amount per month, from the price you type for a machine or the power its iLO measured (`modules/integrations/lannoc_idle_resources.py`). Without either, it shows none.
- **Multi-WAN Checks Through Each Line**: give a line its own source address or network interface, and its checks use that line. Before, all checks left through the default one (`modules/automation/lannoc_multi_wan.py`).
- **Scanning Larger Networks**: a scan covers networks up to /20 (4,094 addresses), one part after the other. Before, it stopped after 254.
- **MikroTik Neighbours**: *LLDP / CDP Discovery* also listens for MikroTik's own protocol (MNDP), and adds model and version to the switches it finds on the map (`modules/integrations/lannoc_mndp.py`).
- **More in the Offsite Backup**: it also holds tickets, racks, history, runbooks and up to 16 MB of pictures (`modules/core/lannoc_backup_offsite.py`). Saved secrets are only readable after a restore if the backup has a passphrase.
- **Old Backups on Google Drive**: the older Drive backup keeps its newest 30 files and deletes the rest, and a sign-in there also counts for *TrueNAS & Google Drive Backups*.
- **Settings That Did Nothing Are Gone**: the tabs *Tenancy & Co-Managed* and *Scale & Lazy Load*, the tick box for session recording and the count of update caches only saved what you typed. To limit people to certain customers, use the RMM user groups, as before.

### Fixed
- **Schedules Keep Their Time**: daily and weekly runs moved by an hour when summer time began or ended (`modules/rmm/lannoc_rmm_schedules.py`). They follow the clock of the server now. A container that runs on UTC needs its time zone in `TZ` for this.
- **Time for Scheduled Scripts**: they were stopped after one minute and get ten now.
- **One-by-One Runs**: an endpoint without Remote Exec is left out instead of stopping the whole run, and a scheduled run no longer starts beside the one before it (`modules/rmm/lannoc_rmm_rolling_runs.py`).
- **One Schedule Does Not Hold Up the Others**: when one failed with an error, the others that were due at the same time did not run.
- **Shut Down or Sleep After Updates**: scheduled updates never did this on Windows and Macs, nor on Windows and Macs in a one-by-one run (`modules/rmm/lannoc_rmm_patch_policy.py`). It now happens on every system once the updates went well. When it is set together with a restart, the endpoint only shuts down.
- **Time for Scheduled Updates**: they were stopped after 10 minutes, in the middle of an installation. They get 60 now, like the same updates by hand.
- **Wake Before Updates**: one-by-one runs skipped it, and a wake-up could be sent through an endpoint of another customer, which cannot reach the sleeping one.
- **Exclude Kernel** now also works on Arch, Alpine and openSUSE.
- **Windows by a Longer Name**: updates, restarts, log rules and scripts without a chosen shell recognise an endpoint that reports itself as *Windows 11* and no longer send it a Linux script.
- **Alerts of Endpoints**: disk warnings, disk forecasts, changed files and requests for support went to the end of the list, so they were the first to go when it was full (`modules/rmm/lannoc_rmm_alerts.py`). The newest alert is first now. A disk warning also goes away once the disk is replaced or healthy again.
- **Ending a Process**: the number of a process that has ended can go to another one. An endpoint now only ends the process that was in the list (`modules/rmm/lannoc_rmm_processes.py`).
- **Log File Rules**: their repeated scans pushed everything else out of the command history of an endpoint (`modules/rmm/lannoc_rmm_log_alerts.py`). They only show there when one fails. Windows paths with square brackets work too.
- **ComStore Knows What Is Installed**: Google Chrome, Adobe Acrobat Reader and Tailscale were never recognised, so a software policy installed them again instead of updating them (`modules/rmm/lannoc_comstore.py`). Installs by hand get 30 minutes instead of 5.
- **One Endpoint Does Not Stop the Others**: when sending an update or app to one endpoint failed with an error, the remaining ones got nothing, and the first ones got it twice.
- **Audit Log Shown as Broken**: a rare character in a name, or a write that was cut off, could mark the whole log as changed or stop new entries from linking up (`modules/security/lannoc_compliance_log.py`). Deleted rules are logged now too.
- **Names on the Scorecard**: the executive scorecard shows the names of customers instead of their IDs (`modules/rmm/lannoc_fleet_scorecard.py`).
- **Clear Temp & Cache on a Mac**: this flow block deleted nothing and still reported success.
- **Long Playbooks**: a playbook started from the page was stopped after 5 minutes, also in the middle of an update. It now has an hour.
- **Containers Without a Scan**: *Docker / Podman Fleet* shows the running containers that endpoints report by themselves (`modules/rmm/lannoc_endpoint_containers.py`). Before, they were missing until you looked for them by hand.
- **Deleted Endpoints**: their log lines, containers and list of administrators are deleted with them.
- **Pull & Update on Windows**: a Docker Compose container kept its settings, but not those from a separate variables file. It keeps both now.
- **Semaphore and AWX**: up to 200 templates are shown instead of 30, and saving without an address or token says what is missing.
- **Log Explanations**: a network timeout is no longer explained as a disk error.
- **LAPS Passwords That Got Lost**: a new admin password was lost when the endpoint answered late or not at all, when it was rotated twice in a row, or when the account name was changed (`modules/security/lannoc_laps.py`). Z9 now keeps every password that may still be valid, and *Reveal* shows them.
- **LAPS Passwords in the Backup**: the off-site backup did not hold them. It does now, and with a passphrase also their key. A restore never replaces a newer password with an older one.
- **LAPS for Removed Endpoints**: the password of an endpoint that is no longer in the list can still be shown.
- **LAPS Rotations That Fail**: a cancelled rotation blocked all later automatic ones, and a failed one was sent again every hour. Z9 tries again after a day now.
- **App Vulnerabilities**: the report is renewed once a day and shows when it was made (`modules/security/lannoc_app_vulnerabilities.py`). The page showed only the first 30 findings without saying so; now it shows 200 and how many more there are.
- **Old Invoices Stay**: after 500 invoices the oldest ones were deleted (`modules/rmm/lannoc_psa_billing.py`). All of them are kept now, and the older customer portal link no longer shows drafts.
- **Prices With a Comma**: a price such as *75,50* sent through the API was saved as 0 and never billed. It is refused now.
- **End a Contract, Close an Alert Ticket**: *PSA & Invoicing* has buttons for both. A contract with a mistake kept being billed, and some alert tickets stayed open for ever.
- **Alerts That Get Worse**: a repeated alert that turned critical kept the priority and time limit of the first one (`modules/rmm/lannoc_alert_tickets.py`).
- **Long Values in Custom Fields**: anything over 500 characters, such as a private key, was cut off without a word. The limit is 8,000 now, and a longer value is refused.
- **Quick Jobs That Got Lost**: a job disappeared from the list when one of its endpoints failed with an error, or when 100 newer jobs followed while it still waited (`modules/rmm/lannoc_quick_jobs.py`).
- **Odd SNMP Values**: a device that answers with an endless number no longer empties the page with the probes. SNMP numbers (OIDs) that begin with *2.* work.
- **Apps of One User**: apps that Windows installed for one user only showed *Uninstall*, which was always refused. The button is gone.
- **Links to the Map**: an endpoint is no longer suggested for a device with the same IP address but another MAC address, such as one at another customer. All MAC addresses of a device count, and Business Mode uses its current map (`modules/rmm/lannoc_rmm_map_links.py`).
- **Linux Agents Without Remote Exec Could Not Update**: the installer made their own program read-only for them, so they stayed on the version they were installed with (`modules/rmm/lannoc_rmm_installers.py`). Run the install command again on such an endpoint once. Agents with Remote Exec were not affected.
- **Rules for New Endpoints**: a rule that was paused, or was for other endpoints before, also ran on endpoints that were enrolled long ago (`modules/rmm/lannoc_rmm_onboarding.py`). It is only for new ones now. Updates by a rule get 60 minutes instead of 5, apps 30 instead of 10, and scripts 10 instead of 5.
- **Linux Installer**: without root rights or without systemd it stops at once with a clear message. Before, the enrollment was used up and an endpoint without an agent stayed in the list.
- **Renamed Customers**: endpoints that enrolled with an older token still got the old name of the customer (`modules/rmm/lannoc_rmm_customers.py`).
- **Weekly Warranty Lookup**: endpoints with nothing to look up took the places of those that were due (`modules/rmm/lannoc_rmm_warranty_digest.py`).

## [5.33.1] — 2026-12-25

### Security
- **A Confirmation Belongs to Its User**: the token that proves a fresh Admin PIN, passkey or single sign-on works for 5 minutes, and now only for the user who confirmed (`modules/rmm/lannoc_rmm_step_up.py`, `modules/core/lannoc_router.py`). Before, anybody else who was signed in and got hold of it could use it too.
- **A Passkey Without an Admin PIN**: where only a passkey was set up, the PIN request confirmed a protected action without checking anything. It now asks for the passkey (`modules/rmm/lannoc_rmm_step_up_routes.py`).
- **Role Changes in the RMM Log**: saving a role also records which sign-in groups get it and for which customers.
- **The Reason of a Remote Desktop Session Could Run Commands**: on Windows, PowerShell carried out a `$(…)` in the reason or the technician's name, with SYSTEM rights. A reason ending in a backslash took away the question to the user of the endpoint. Both needed a sign-in that may start Remote Desktop, but not one that may run scripts. What is typed is only text now (`modules/rmm/lannoc_rmm_remote_desktop.py`). It protects endpoints with an older agent too.
- **Consent Is for One Windows User**: after a user agreed to Remote Desktop, a request could put the session of another signed-in user on the screen, without that user's password or consent. The server refuses it now. It still works on servers that are set not to ask.
- **Apostrophes in Windows Scripts**: a typographic apostrophe (’) ended a text early, and what followed ran as a command. It applied to script variables, the name of a program that is removed, log alert rules and the printer for guest Wi-Fi posters (`ps_literal()` in `modules/core/lannoc_common.py`).
- **Who Did It in Remote Desktop**: the chat always shows the signed-in technician, whatever name a request gives, and the RMM log says who changed whether the user is asked.

### Fixed
- **Tickets From Scripts**: `rmm_create_ticket` and `Rmm-CreateTicket` sent a description that the server threw away. The ticket keeps it now, and the list of alert tickets shows it.

## [5.33.0] — 2026-12-25

### Security
- **Secret Custom Fields Are Encrypted**: custom fields of the type *Secret* are encrypted in `z9_psa_ext.json` (`modules/rmm/lannoc_psa_ext.py`), also those saved before the update. The key is `.psa_secrets.key` in the same data folder: it protects a copy of the one file, not a copy of the whole folder, and a backup needs both. When the key is missing or damaged, a script that uses such a field does not run.
- **A Single Sign-On Account Belongs to One Person**: Z9 remembers the ID that the sign-in provider gives each user (`modules/core/lannoc_sso.py`). Somebody who gets the same username at the provider can no longer take over the account. Local accounts, including `admin`, cannot be entered through single sign-on, also those made before the update. The confirmation of risky actions compares the same ID.
- **Confirming With Single Sign-On Needs a Fresh Sign-In**: a provider that does not say when the user signed in, such as Google, no longer counts as a confirmation. Use the Admin PIN or a passkey there; the single sign-on card says so.
- **Tech Companion Download Check**: the Tech Companion installers for Windows, macOS and Linux compare the program they download with the SHA-256 list of its release, as the agent installers do, and install nothing when it differs.

### Added & Changed
- **Materials for Floor Plan Walls**: *Draw Wall* on the map has six materials (concrete, brick, wood, drywall, glass, metal), and the Wi-Fi coverage gets smaller behind a wall according to its material (`modules/map/lannoc-viz.js`). The second list of walls that no page used is gone (`/api/v60/walls`).
- **Alerts Over Mobile Push (ntfy / Gotify)**: the *Mobile Push* card sends the alerts about outages, unknown devices, certificates, domains and drift, not only a test message (`modules/automation/lannoc_alert_followup.py`). The kinds of event and the quiet hours of the *Alert Routing* card count here too, and a message that could not be sent, for example while the internet is down, is tried three more times within about 13 minutes.
- **Ask My Network in Every Language**: the search understands keywords in all 31 languages besides English (offline and online, kinds of device, BitLocker and antivirus on or off, missing updates), without Local AI (`modules/map/lannoc_ask_network.py`). The page names the words in its own language.
- **Switches for Outside Lookups**: *Settings → Security* has switches for the public IP address (`ipinfo.io`, `ipwho.is`, `ipify.org`), the electricity spot price (`api.spot-hinta.fi`), the DNS blocklists (Spamhaus, SpamCop, Barracuda), the check for a new Z9 version (GitHub), the makers of network cards (`api.maclookup.app`, `www.macvendorlookup.com`; the same setting as on the MAC Lookup card) and domain registrations (`rdap.org`, whois) (`modules/core/lannoc_external_lookups.py`, `GET/POST /api/external-lookups`). While a switch is off, Z9 asks none of those services, and the cards say that it is off. Domains that are tracked keep the expiry date found earlier, and still warn of it.
- **Power Cost per Server & Rack (€/month)**: the electricity spot-price tracker shows the monthly cost per rack and per server (`modules/iot/lannoc_spot_price.py`, `modules/automation/lannoc-insights.js`), from the watts that an HPE iLO reported at its last sync, otherwise from the watts typed in the rack. A device is counted once.
- **Encryption of the Database Connection**: choose in Business Mode and in the setup wizard whether the connection is encrypted and whether the certificate is checked (`modules/core/business_mode.py`). It can be changed without typing the database password again.
- **Billing of Past Months**: MSP Billing keeps the numbers of up to 36 months, to look at or export as CSV (`modules/rmm/lannoc_msp_billing.py`). They are saved every hour while there are customers, so a month is kept as it ended even when nobody opened the page.
- **Promised and Measured Uptime**: the MSP dashboard shows the uptime of a customer's devices over 30 days beside the uptime in the contract, in red when it is lower (`modules/rmm/lannoc_msp_contracts.py`). PCs are left out, since they are switched off at night.
- **Open Ports Checked on a Schedule**: the port check can run every 1, 6, 12 or 24 hours and alert when a new port is open, then once a day while it stays open (`modules/security/lannoc_port_exposure.py`). The card shows the result of the last check when it is opened.
- **Longest Runtime of a Flow Block**: Bash, SSH, PowerShell and Ansible blocks have a time limit you can set, 3 minutes unless changed and up to an hour, and the Home Assistant plug block 30 seconds and up to 10 minutes. A block that runs out of time says so and takes the *fail* branch. The Ansible block now waits for its playbook and fails when the playbook does; before, it counted as done as soon as the playbook had started.
- **UniFi Consoles With Several Sites**: choose the site of a console by its name (`modules/integrations/lannoc_unifi.py`). Clients, access points, neighbours, nearby Wi-Fi and the guest password all use it. For a site that does not exist, Z9 lists the ones that do.
- **Blocklists Checked on a Schedule**: the card can check every 1, 6, 12 or 24 hours whether your public address, domain or mail server is on a blocklist, and alert when something new is listed, then once a day while it stays there (`modules/security/lannoc_dnsbl_audit.py`).
- **Alerts Survive Restarts**: an alert that could not be sent is kept over a restart and tried again, also those of *Alert Routing* (`modules/map/lannoc_alerts.py`). The saved list holds no addresses or tokens. An alert that is raised again while it waits is sent once.
- **Agents Are Called `z9-agent-*` in Releases**: each release has the agents under the new name with `z9-agent-SHA256SUMS.txt`, and with the same content as `lannoc-agent-*` for servers that have not been updated (`.github/workflows/rust-agent-release.yml`). The updater (`fetch_github_agent_release()`) and the installers of the agent and the Tech Companion take the new name and fall back to the old one (`modules/rmm/lannoc_rmm_agent.py`). Installed agents keep their name, folder and service.
- **Map Backups Go Further Back**: Z9 keeps the newest 10 saves and one per day for 14 days (`modules/map/lannoc_backup.py`). Before, a busy hour pushed out all older ones. Uploaded pictures that nothing has used for 30 days are deleted.
- **Simulate an Outage**: right-click a device on the map to see what would go down with it: the devices and links, and now also the VLANs, services and customers. Ports found by a scan count as services too.
- **QR Code for Two-Factor Sign-In**: a new 2FA secret is shown as a QR code to scan with your authenticator app. The code is drawn in the browser, and the secret is not sent to anybody for it.
- **NetFlow v9, IPFIX and sFlow**: the traffic cards also understand NetFlow v9 and IPFIX (UDP 2055) and sFlow v5 (UDP 6343), with IPv6 and VLANs (`modules/map/lannoc_netflow.py`). See [the manual](docs/manual/netflow.md).
- **One Way to Measure Response Times**: The *Live Ping & Jitter Matrix*, the *Latency & Cloud / Game-Server Matrix* and the mesh test each measured in their own way, so the same device could look fine on one card and lost on another. Now all three send a ping, and time a TCP connection when a target does not answer pings. The two matrix cards show the same figures for the same device, from its last 12 samples within an hour. Jitter is now the same everywhere too: the average step from one answer to the next.

### Fixed
- **MAC Lookup Choice of the Setup Wizard**: choosing the maker lookup in the wizard was saved under a name that nothing reads, so it did not switch the lookup on again.
- **Alerts Held Back by the Quiet Hours**: an unknown device, a certificate or a drift that *Alert Routing* held back at night was not told for another day. It is sent at the first scan after the quiet hours.
- **Two Servers on One Port**: on Windows, a second program could take the same HTTP port without an error, and requests went to either one. The second one gets an error now, as with HTTPS.
- **Smart Home Devices Sorted by Room**: new devices from DIRIGERA, Hue, Homey and Home Assistant are placed room by room on the Zigbee / Matter map, so the room frames no longer cover each other (`modules/iot/lannoc_hub_map.py`). Devices you moved stay where they are.
- **5 GHz in the Wi-Fi Channel Radar**: the card can switch between 2.4 and 5 GHz, for the channels and for the list of access points. Networks on 6 GHz have a list of their own.
- **Connections Cut Off on Linux**: when many requests reached the server at the same moment, some were cut off and others waited a second or more. The queue for new connections was only 5 long; now it holds 128, for HTTP and HTTPS.
- **Lost Pings Were Hidden**: When a ping got lost, the live matrix tried a web port and counted that as an answer. A device that answers pings now shows the loss.
- **Ping All** asked one target after the other and could take half a minute. It now asks all at once, and a target added meanwhile is no longer lost.
- **Ping Targets**: Anything but a host name or an address is refused, in your language. The words for loss were in English.
- **Online by Mistake on Windows**: When a router answered that a device cannot be reached, the scan counted the device as online.
- **USB Guard on Linux**: After *Disable ALL*, a device plugged in meanwhile stayed off when you allowed USB again, until it was unplugged and plugged in once more. It now comes back by itself.
- **Ping on macOS** waited one thousandth of a second instead of one second, so the server only found devices with an open port there.
- **Containers of a Device**: the device panel now lists the apps of a TrueNAS that is set up by its name, with their ports and links. When Docker or TrueNAS refuses, the panel says why instead of showing no containers. With the TrueNAS card switched off, it is no longer asked.
- **Containers Card**: a TrueNAS that does not answer is no longer waited for three times.

## [5.32.0] — 2026-12-25

### Security
- **Proxmox Certificate**: The API token is only sent when the server's certificate can be checked. For a Proxmox server with its own certificate, untick *Check the TLS certificate*.
- **Guest Links That End**: A new read-only link works for 30 days unless you choose 7, 90 or 365 days or no end date. The list shows when each link ends and when it was last used. Links you made before keep working.
- **Local AI Key**: *List Models* sent the saved key to whatever address was typed in, and along with a redirect to another server. The key now stays with the server it was saved for: a new address needs the key again.
- **SSH Devices Are Recognised**: Z9 signed in to whatever answered at the address, so a password could go to another device. It now remembers the key of each device from the first sign-in and refuses when it has changed. This covers flows, the script console, config backups, server metrics, shutdown sequences, guest Wi-Fi, the signage server and the automatic backup over SFTP. After replacing or reinstalling a device, choose *Forget* on the new card *Known SSH Devices* (Settings → Security).

### Added & Changed
- **Local AI Settings**: A saved key can be removed. An address without `http://` works, and anything but a web address is refused.
- **Role and Rules for the AI** (Settings → Local AI): There is now a ready set of basic rules to start from, for example to use only known facts, to warn before a risky step and not to claim to have done something. Change them as you like. They go along with everything the AI does, not only the chat: flows, reports, script help and NetBrain. It can be 4000 characters long. A longer text is refused instead of being cut at 1200 without a word.
- **Why the AI Did Not Answer**: Flows, *AI Build*, the incident report and the executive summary now say why they were written without the AI, for example that the model is missing on the server.
- **Guest Wi-Fi on More Routers**: Besides OpenWrt, the new password now really goes to ASUS, UniFi, TP-Link Omada, MikroTik, FRITZ!Box, Zyxel Nebula and Zyxel access points without the cloud (over SSH). Without an address, Z9 uses the device saved in Settings. The card says which brands have not been tested on real hardware yet: please report what does not work on GitHub.
- **Linux Packages** install the OpenSSH client when the system offers it. SSH and SFTP need it.
- **Daily, Weekly or Manual Guest Password**: The choice did nothing before. Now you pick the time, and the weekday for *Weekly*. A change missed while the server was off is made up for. *By the schedule below* follows the schedule of the lower card, which otherwise only prints and uploads. After the update, the card shows what really happened until now: *Manual*, unless your schedule already changed the password.

### Fixed
- **Device Uptime**: Only time that Z9 has a record of counts. Devices without an address no longer count as down, and a new device no longer starts at 100 %.
- **Port Speed Over SNMP**: Fast ports showed too little. Z9 now reads the 64-bit counters, more than 64 ports, and speeds above 4 Gbit/s.
- **Two Devices at One Address** are reported again when the conflict comes back after it was solved.
- **Known Devices**: Marking a device while a scan runs is no longer lost.
- **Saved Views**: Two people can save at the same time.
- **End of a Scan**: An error in the latency history no longer stops the uptime and the known devices.
- **Latency History** drops addresses a week after they were last used.
- **UPS Over SNMP**: A silent address is given up after 3 seconds, not 18.
- **Texts**: Refusals of Proxmox, SNMP speed and the comparison of configurations are translated.
- **Guest Banner**: The read-only notice was shown without its style at the end of the page.
- **Agents After a New Certificate**: Agents installed with the self-signed certificate lost their connection for good when it was replaced with one from Let's Encrypt or your own, and going back did not help. Let's Encrypt now gets the same key, so they stay connected. With your own certificate, Z9 keeps giving them the self-signed one at every address yours is not for. If agents would still be cut off, Z9 asks first. Agents that were already cut off have to be installed again.
- **A Certificate Key That Cannot Be Read** was replaced without a word, which cut off all agents. Z9 now keeps a second copy and asks before it makes a new key.
- **A Failed Let's Encrypt Try** saved the new domain all the same, and browsers were sent to a name without a certificate.
- **Guest Wi-Fi Password**: For every router except OpenWrt, the card said "Pushed" although the router had not understood a word, and with OpenWrt also when it refused. The card, the posters and the info screen then showed a password that did not work. Now the router gets it first and is asked whether it kept it. If not, the old password stays, nothing is sent or printed, and the card says why.
- **Guest Wi-Fi Posters**: The PNG poster wrote the password in capitals and left out some symbols. The PostScript poster could not be printed, and letters such as ä and ö were wrong in PostScript and PDF. The web page poster now shows your own brand.
- **Guest Wi-Fi Card**: The unit and the hints of some fields were in English in every language.
- **Guest Wi-Fi Schedule**: A time that could not be understood was saved and never ran. It is now refused, and names such as `MON` work as in flows.
- **Guest Wi-Fi Posters Over SFTP**: The typed password was ignored on most installations. It is now used everywhere.
- **Automatic Backup Over SFTP**: The typed password was ignored on most installations here too. It is now used everywhere.
- **Printing the Guest Wi-Fi Poster on Windows** left the file with the password in the temp folder. It is now deleted after five minutes.
- **Date on the Guest Wi-Fi Posters** was in UTC and could show yesterday. It is now the server's local date.
- **Guest Wi-Fi Settings**: Of two changes saved at the same moment, one was lost. The results of sending, printing and uploading are now in your language.
- **Deep Scan with a Switch on the Map**: The scan ended in an error, and everything it had found was lost, when the map had a MikroTik, Aruba or Nokia switch whose sockets Z9 reads. The sockets and the open ports of a switch are now kept apart. Maps from older versions are put right by themselves.
- **Sockets Counted as Open Ports**: Sockets 21 to 23 of such a switch counted as open FTP, SSH and Telnet ports in the security checks, and *Services* listed every socket as a port.
- **Printers That Print a Page at Every Scan**: Port 9100 got a web request, and most network printers print whatever is sent there. The service check now only looks whether the port is open, and the speed test leaves it alone. *Node Metrics* asks it only on a computer: one with the category server or PC, one with SSH open, or one that gave readings before. For others it says why it did not ask.
- **Service Alerts**: A service has to fail twice before Z9 says that it went down, and there is now an alert when it is back.
- **Services of an Offline Device**: The side panel showed them as up, from the last check before the device went away.
- **Services Page**: A port that was checked is no longer listed a second time as "open at last scan". Devices with only a single address field are now checked too.
- **Local AI Everywhere**: The chat and the flows asked the model in two different ways, NetBrain in a third. Keys from a secret store failed in flows, reports and NetBrain, addresses ending in `/v1` in the chat, and models without a thinking switch in flows and reports. All of them now ask in one way.
- **Open WebUI and Other OpenAI-Compatible AI Servers**: Models that think before they answer took up to 80 seconds for a short question. Z9 now asks for a direct answer, as it already did with Ollama. For Open WebUI, its plain address is enough, with an API key from there.
- **Refusals That Were Cut Off**: When a server refused a request and closed the connection at once, Z9 failed with an error of its own instead of showing the refusal.
- **NetBrain** did not use an AI server of the type *OpenAI-Compatible*.
- **AI Chat**: The model got every question twice, and error messages as if it had said them. It counted devices nobody had checked as online and did not see the ports found by a scan. Its error messages and the three ready-made questions were in English only.
- **AI Reports** gave up after about 30 seconds, often before a slow server had loaded the model. They now wait 90 seconds. The summary no longer tells the model that the racks use 0 W when nothing was measured.
- **Local AI Settings**: Of two changes saved at the same moment, one was lost.
- **Field Hints**: In every language, a field that said a key was saved went back to its first hint after a moment.
- **Update Check**: Turned off, it only hid the notice and still asked GitHub. Now GitHub is asked only when you press *Check Now* or *What's New*.
- **Scripts Over SSH and in PowerShell** were given up after 25 seconds, in flows and in the script console. They now get 3 minutes, like an Ansible playbook.
- **Internet Line Alerts**: Pressing *Probe ISPs Now* during an outage could swallow the alert about it, and the one when the line came back. The button now only shows the result, and the check that runs every minute sends every alert once.
- **A Line That Went Down Again** soon after the last alert was never reported. The alert now comes when the pause between alerts is over, if the line is still down.
- **Internet Lines When the Clocks Go Back**: For an hour, outages were not noticed and the results of the checks were lost.
- **Internet Line Checks**: Two checks at the same moment lost one of the results. All lines are now checked at the same time, so a dead one no longer holds up the others.
- **Evidence Pack for the ISP**: The speed tests had the server's local time under a UTC heading. The report now also says when its list of outages is cut at 200 rows.
- **Remote Edge Devices**: Of two saved in the same millisecond, only the last one was kept.

## [5.31.0] — 2026-12-24

### Security
- **Guest Wi-Fi Passwords**: Every signed-in role could read the passwords of the router and the FTP server, the webhook address and the older guest passwords. Without administrator rights you now see only the current guest login, and the saved passwords are no longer sent to the page at all. A new router or FTP address needs its password again.
- **Saved Device Configurations**: Every signed-in role could read them, with the password hashes and SNMP names in them. Now only administrators can.
- **SNMP Community** of the network devices and the fibre modem is shown only to administrators.
- **TrueNAS Key and MikroTik Password**: When a device didn't answer over `https://`, Z9 sent them again over plain `http://`. It no longer does. A TrueNAS that only has `http://` needs that at the start of its address, and a MikroTik without `https://` is read over SSH. The TrueNAS key no longer follows a redirect either.
- **BitLocker Recovery Keys** were collected at the first check-in, although nobody had asked for them. Now they are only collected after an administrator starts the scan, and kept up to date after that.
- **People With Two Roles** got the first one in the list, and saving a role changed the order. Now the strongest one counts.
- **Agent Installers** for Windows, Linux and macOS check the SHA-256 of the download and stop when it is wrong.
- **Uninstall PIN**: *Check GitHub now* no longer sends its hash to the page.
- **Slow Search Texts in Log Rules** could stop the whole RMM. They are refused now, and saved ones are skipped and marked.
- **Oversized Reports From an Agent** are cut before they are saved.
- **Public Status Page**: It listed planned maintenance of devices that are hidden from the page. Now it shows only that of the devices on it, by name instead of address unless addresses are switched on.
- **Password References in Config Backups**: The text of a reference such as `${VAULT:…}` was sent to the device as the password. It is now looked up, and if that fails, nothing is sent.
- **Schedules of Config Backups**, with addresses and user names, are shown only to administrators, and a saved password is not sent to another address.
- **Vault Token** no longer follows a redirect to another server.

### Added & Changed
- **Scheduled Config Backups Have a List** (Tools → Operations Suite → UPS / Proxmox / Configs): You see when each one ran, why it failed and when the configuration last changed. You can run, pause, change and delete them, and choose how often they run and the SSH port.
- **Failed Config Backups** raise an alert. A device that does not answer is tried again after 15 minutes and after an hour, and alerted at the second failure.
- **Commands Expire**: A command for an endpoint that is off waits 7 days, a restart 1 hour. Isolation, USB blocking and uninstalling wait until it is back. The history shows how long.
- **Schedules** keep one waiting run per endpoint instead of one for every day it was off.
- **Spare Copy**: The list of endpoints is copied once a day to `rmm_agents.spare.json`.
- **Deleting an Endpoint** warns when its BitLocker recovery key goes too.
- **Rack Power**: You see how full a feed gets when the other one fails.
- **AI Build Makes a Draft**: The new flow is turned off, and what you did not say stays empty instead of getting a made-up address or name. The model now knows all blocks and their settings, and it is asked once more when it names a block that does not exist.
- **AI Build Without a Model** reads whole words. "When backups fail, open a ticket" no longer gives a UPS trigger.
- **Smart Plug Block**: A Shelly plug stays off for the time you set, up to 600 seconds. It was 30 at most, without a word. A plug in Home Assistant can still be off for 30 seconds, and a flow that asks for more now fails and says why.
- **Approvals and Webhooks** answer within 20 and 8 seconds, even if the flow goes on for longer.
- **Ansible Block**: Without a playbook it fails. It used to run `ping-all.yml`.
- **Idle Machines**: The card says how many machines were checked and which hosts could not be read.
- **Deleting** a mesh peer or a saved board asks first.

### Fixed
- **Scheduled Config Backups**: One wrong address stopped all others and let some run at every scan. They now run on their own, not inside the scan.
- **Change Alerts of Config Backups** came at every backup of a device that writes the time into its export, such as a MikroTik. They also needed a second switch that is off by default. Now only a real change counts, and the schedule's own switch is enough.
- **First Config Backups of Several Devices at Once** could fail on Windows with "Invalid device ID".
- **AI Step and AI Build** gave up while the model was still being loaded. They now wait up to 90 seconds.
- **Slow Flows** held up all other flows, scheduled Wake-on-LAN and incoming SNMP traps. Every flow now runs on its own, once at a time.
- **Flows After a Restart**: A device that was already offline started its flow again, for example a plug restart, and the limits on runs were forgotten.
- **Triggers for Any Endpoint or Certificate** fired for the first one and stayed silent for the others until all were fine. Every one now gets its own run.
- **Failed Sub-Flows** and flows of an RMM schedule counted as done. The main flow now stops at them, unless the failed step has a red connection.
- **Long Pauses Between Runs** ended after an hour, also when a day was set.
- **Turning a Flow On Again** could run it at once for a time that had passed while it was off.
- **A UPS or Price Service Without an Answer** counted as fine, so the flow ran again when the answer came back.
- **Approvals**: A yes no longer runs a flow that was turned off meanwhile.
- **AI Step in Flows**: Without a model it guessed the severity from words. It now fails and says so. "Not critical" no longer counts as critical.
- **Windows Event Trigger** missed events when more than 20 came at once.
- **Status Page**: "All Systems Operational" was shown before anything had been checked.
- **Map Search in Finnish** finds cameras and printers.
- **Rolling Runs** could stop by mistake while the next endpoint was being started.
- **Delete & Uninstall** clicked twice removed the endpoint from the list and left the agent on the computer.
- **Commands Without an Answer** ended only when somebody opened the endpoint list.
- **Data Loss After an Unreadable File**: When Z9 could not read one of its data files, it started from an empty one, and the next save wiped the endpoints, the known devices, the guest Wi-Fi password, tickets, schedules and more. Now a damaged file is kept under another name, and the log, an alert and the 3-2-1 backup card tell you. A file that only cannot be opened right now is left alone, and the save is refused with a reason.
- **Known Devices**: After such a loss every device on the network was approved without an alert. They now show as new.
- **Key of the Saved Administrator Passwords**: A damaged key file was replaced by a new key, which could not open any saved password. Z9 now asks you to restore the file.
- **Data Files Edited in Notepad** counted as damaged. They are now read.
- **Merging Endpoints** could retire the record that checks in and keep the old one, and the computer was lost. This is now refused.
- **Golden Templates**: *nginx* did not match *nginx.service*, and a service could not be given by the name shown for it. A service list older than 7 days no longer counts as today's.
- **AI Script Assistant**: Only the script goes into the script box, not the sentences around it. Longer scripts are explained as a whole.
- **Idle Machines**: Proxmox templates are no longer listed as switched off, and machines of a removed connection go away.
- **Rack Power**: A rack with two feeds was compared with one circuit and shown as overloaded at half load.
- **Outage Cause**: A second router behind a dead switch could be named as the cause.
- **Mesh Peers**: An internet line with a shared provider address was listed as a Tailscale device, and one peer could be listed twice.
- **Standby Copy and Rack Temperatures**: In Business Mode they used an older map than the one in the database.
- **Contracts** of customers you have removed no longer show as overdue.
- **War Room Report**: An error is shown in your language instead of as a number.
- **Config Backup Over SSH**: A typed password was ignored where `sshpass` is not installed, as on Windows.
- **Config Diff Viewer**: An error is shown instead of an empty card.

## [5.30.0] — 2026-12-24

### Security
- **Unverified Email Addresses in Single Sign-On**: An address the sign-in service had marked as unchecked could give administrator rights. It is now refused wherever rights, the allowed domain or the username depend on it.
- **2FA Codes Work Once**: A code could be used again for about 90 seconds.
- **Turning Off Your Own 2FA Needs a Code**: So does making a new secret. An unlocked browser was enough before.
- **Client Secret of Single Sign-On**: It could follow a redirect to another server, or go to a new address typed in the settings. A new address now needs the secret again.
- **Keys of Tailscale, Headscale and NetBird**: They no longer follow a redirect to another server either.
- **Lock Really Signs Out**: On the phone page the lock only forgot the session on the phone, and on the desktop it left the session of an account open.
- **Usernames Could Be Guessed**: An unknown name was refused faster than a wrong password. Who uses 2FA is no longer told to strangers either.
- **Wrong Current PIN**: A wrong PIN typed as the current one was ignored while the page was unlocked. It is now refused.
- **App Installs Could Reach Every Endpoint**: When the search in Deep Control found nothing, or a request named one endpoint in another form, the app was installed on or removed from all of them. Unclear requests are now refused, and Z9 asks before it changes more than one endpoint.
- **Quotes in Paths and Registry Values**: A typographic quote ended the text early on Windows, so the rest could run as a command.
- **MXToolbox Key**: It no longer follows a redirect to another server.
- **Customer Portals Need a Password**: One without a password was open to anyone who knew its address, and a new portal could take over the address and the old password of another customer. Portals without a password stay closed until you set one of at least 8 characters.
- **Runbooks, Portals and MDM Devices of Other Customers**: A role limited to some customers could change or delete all runbooks and see all portals and all MDM devices with their users.
- **Warranties**: A role that may only look could change them, and by serial number it reached the devices of other customers.
- **Saved Tokens Stay Where They Belong**: The tokens of ntfy, Gotify and Workspace ONE no longer go to a new address, and neither they nor the keys of Intune and the warranty services follow a redirect to another server.
- **Your ntfy Topic**: Every signed-in user could read it, and whoever knows a topic on ntfy.sh can read its messages. Now only administrators see it.
- **Audit Bundles**: Any account that sees every customer could download the whole audit log. It now needs an administrator.

### Added & Changed
- **Sign In With the PIN When the Database Is Down**: With Business Mode on, the sign-in page asked only for an account, so nobody got in while the database did not answer. It now has a button for the Admin PIN.
- **Lost Phone**: The list of accounts shows who uses 2FA, and an administrator can turn it off for someone else.
- **2FA and Single Sign-On Say What They Need**: Both work only with Business Mode on. The settings accepted them without it, and nothing happened.
- **Questions Before Big Changes**: Z9 asks before it replaces or revokes the API key, or turns the sign-in off.
- **Deep Control Shows the Answer**: Folder lists and downloaded files appear in the window. It used to say only that a command was queued. *Read current* fills in the previous value.
- **USB Guard Shows the State**: You see whether USB drives are blocked, allowed, or allowed until a certain time. It changes only when the endpoint has done it.
- **Blocklists Check Your Mail Servers**: For a domain, its mail servers are now checked too, not only the address of its website.
- **Your Own Apps Can Be Removed** from the app catalog, and all Macs can be chosen as a group.
- **Built-In Network Probe**: Deep Control had a switch for it and the install page promised it, but no agent ever scanned anything. Both are gone until it exists. It is on the roadmap.
- **MDM Devices Come by Themselves**: A connector that is on now syncs every six hours. The card lists the devices with user, system and compliance, and says when the last sync was and why one failed.
- **Workspace ONE Sign-In With OAuth**: Enter the client ID, the secret and the token address of your region. Until now only a ready-made token worked, and it expired.
- **Warranty List**: It shows every entry, with a link to the maker, and entries can be deleted. A serial number finds its endpoint by itself.
- **Runbooks Can Be Edited**, show their tags, and ask before they are deleted.
- **Port-Exposure Check** covers up to 256 devices of the map instead of 16, and names those that did not answer.
- **Step-Up Card**: The action list, the PIN and SSO switches and the SSO fields are gone, because nothing ever used them. Nothing changes in what asks for a confirmation.
- **QR Labels** warn you when their codes would point to this computer only.
- **Look Into Imported Audit Bundles**: You can open what a site sent (open tickets, audit log and devices) and delete it. Until now only the numbers were shown.
- **Days in the Power Savings Calculator**: Choose the weekdays. It always counted Monday to Friday without saying so.
- **Customers in RMM**: The filter can show endpoints that have no customer.
- **App Updates on Fedora and openSUSE**: Next to `apt`, app updates now use `dnf` and `zypper`. You pick the day and time instead of typing them.
- **Packet Captures**: *Files* opens the file manager right at the capture.
- **Private CA**: An expired root can be replaced, and certificates with less than 30 days left are marked.

### Fixed
- **Single Sign-On Failures**: A failed sign-in ended on a page of raw code. You now come back to the sign-in page, which says what went wrong. The window that waits for a confirmation is told too.
- **Groups Lost at Single Sign-On**: When the sign-in service did not answer the question about groups, the account lost its rights. The last administrator can no longer lose them this way.
- **Session That Ends While the Page Is Open**: The page went on with errors. The sign-in page now comes up.
- **PIN With a Space**: The space at the start or end was dropped on some pages and kept on others, so the new PIN did not work everywhere. Such a PIN is now refused.
- **Requests That Do Not Say What They Want**: An unknown action made a new API key, and `"false"` as text turned the sign-in on.
- **English Texts**: The messages about signing in, the PIN and missing rights are translated.
- **USB Guard**: Fast USB drives (UAS) were not blocked. *Re-enable* during the 30 minutes was undone when they ended. On Linux a restart during the 30 minutes left USB open, and a system running from a USB drive could lose it.
- **App Installs**: Large apps were stopped after five minutes. On Linux, Snap and Flatpak were never tried when the normal package manager did not have the app.
- **Registry and Config Editor**: The value `0` was saved as empty, lists became one line, and `HKCR` and `HKU` did not work. An empty value could empty a file. A rollback counted as done before the endpoint had done it, and could write back only part of a large file.
- **Files on a Mac**: Downloads and the check after an upload failed. Uploading into a folder failed on every system.
- **Automatic Role**: Every endpoint became a workstation, servers too.
- **macOS Security State**: Things no agent had reported were shown as on. They are now unknown, and every Mac with the agent is listed.
- **Blocklist Check**: An IPv6 address was shown as clean although nothing was checked, and an MXToolbox failure was not mentioned. A wrong domain is now named.
- **DHCP Pools**: Devices with several addresses were counted wrong, and public addresses became pools.
- **VLANs and Ports**: Almost every device on a switch counted as a VLAN mismatch, and every Nokia port as unused.
- **SNMP Trap Receiver**: The card forgot the saved port, and some old devices were listed as `0.0.0.0`.
- **Customers Could Not Open Their Portal**: They were asked to sign in to Z9 first.
- **Warranty Status**: It stayed green after the date had passed, and the last day counted as expired. A date that does not exist was accepted.
- **Warranty Lookup**: Unknown serial numbers were sent to Lenovo. A lookup replaced the device name with the serial number, and a Mac overwrote what you had typed.
- **Port-Exposure Check**: A device that was off at its first check later reported every open port as new. Devices with an IPv6 address first were checked wrong.
- **Packet Storm on the Phone Page**: It said it shuts the switch port. It only records your approval, and now says so.
- **Ask My Network**: *offline switch* listed everything that was offline, *windows* found Macs, *av off* found nothing, and unchecked devices were shown as online. You can now also search by address, MAC and maker.
- **Disconnected MDM**: Its devices stayed on the bill.
- **Typed Text Disappeared** in Deep Control when you searched for an endpoint.
- **MSP Billing**: Network gear was never counted, so bills were too low. A bill for another month showed the seats of today; it is now refused. The CSV file follows the role you picked.
- **MSP Dashboard**: Nothing was shown when the billing module was off. As the start page it showed an error to people who may not see it; they now get the map. Printing gives a readable page.
- **Search All**: Devices are found by their kind, such as *switch*. A slow answer could replace the results of what you typed last. A runbook opens at the right place.
- **Audit Bundles**: An older bundle could replace a newer one, and the kind of each device was missing.
- **Flow Builder**: Blocks of a newly set up integration appeared only after reloading the page. Email counted as set up when the sign-in belonged to another provider.
- **Power Savings Calculator**: The price from the power card is followed when it changes, and a schedule without devices is refused.
- **App Updates on Linux**: One app that the package sources don't know, such as Google Chrome, stopped the updates of all the others, and the run was still shown as done. Failed updates on Linux and macOS now count as failed.
- **Update Now** used the saved list instead of the ticks on the screen, so an app you had just unticked was updated. A weekly schedule without a day ran every day.
- **Packet Captures on Windows** held every packet twice or more. A capture whose endpoint never answered was shown as running, and old ones as unknown.
- **Traceroute**: One router that is slow to answer was marked as the place where the delay starts. A name that doesn't exist is now named.
- **DNS Export**: BIND files without a name server are refused, because BIND doesn't load them. *Työhuone* becomes `tyohuone` instead of `ty-huone`, a full host name keeps only its first part, and the internet is left out.
- **Private CA**: After 200 certificates the oldest one dropped off the list even when it was in use, and names after the 32nd were left out without a word.

## [5.29.1] — 2026-12-23

### Security
- **Webhooks Told Strangers Which Flows Exist**: A call with a wrong secret could tell an unknown flow from a known one, and whether its webhook was turned off. Without the right secret every answer is now the same.
- **Sender in the Webhook Log Could Be Faked**: The log took the address from a header anyone can write. It now shows the address of the connection, and behind it the one a proxy names.
- **Remote Site Agents Are Checked**: What a site agent reports must be a real IP address, and names are cut to 64 characters.
- **Speedtest Tracker Token**: The saved token was sent to any address typed in the test box. It now goes only to the address it was saved with.
- **Test Buttons of PrusaLink, TrueNAS and Windows Server**: They sent the saved key or password to any address typed in the box. It now goes only to the address it was saved with.
- **Update Webhook**: After changing the address, the saved token went to the new one, and a redirect could carry it on to another server. A new address now needs the token again.
- **Settings Shown to Everyone Signed In**: Users who may not change the settings could read addresses, user names and account IDs of your services. They now get only what the page needs.
- **New Devices Counted for Strangers**: `/api/ping` told anyone without a sign-in how many unknown devices the network has.

### Added & Changed
- **API Description**: `/api/docs` was not valid OpenAPI and used an old product name. It now lists the sign-in, the fields and the answers of every call, and also the flow webhooks and the ticket inbox. The manual has a new page for them.
- **Speedtest Tracker for Every Speed Test**: With the box ticked, the three speed test buttons and the schedule all start a real test on your Speedtest Tracker, and every card shows its results. **The token there needs the right to run speed tests**, not only to read results. Without it Z9 says so.
- **Lists in the Side Panel Fold Up**: *Connections*, *Devices by Room* and *Offline Since Last Scan* open and close, and Z9 remembers which you chose. Until then, lists of more than six start closed.
- **Replay Clip Really Replays**: The picture showed only the state at the end. Devices now turn red and green in the order it happened, in step with the bar at the bottom, and the ones with an outage are always in the picture.
- **Dashboard Profiles**: *Audit*, *Automation*, *RMM*, *Tools* and *Settings* can be chosen too.

### Fixed
- **Tickets From a Helpdesk**: A ticket sent with the helpdesk's own number was refused as *not found*. Words such as *Solved* and *On hold* changed nothing, a change was sent straight back to the helpdesk, which could go on without end, and the same new ticket sent twice at once opened two.
- **Site Agent Devices Did Not Appear**: A browser that had the map kept its old copy, even after loading the page again, so devices from another site were missing and could be lost with the next save. Loading the page now shows them.
- **Flow Webhooks**: `"dryRun": "false"` as text only tried the flow. A secret with letters such as *ä* gave a server error.
- **Events From Outside**: Texts of any length were kept and empty events were accepted. Long texts are now cut, and an event needs a title or a detail.
- **Device List of the API**: Some devices were listed without their address.
- **WAN Speed Test Far Too Low**: Z9's own test timed one short download with its start-up and showed about a tenth of a fast line. It now uses eight connections and counts only the steady part. Results of the old method are no longer in the curve.
- **Speedtest Tracker Results**: The oldest results could be shown as the latest, times were off by the time zone, *Auto-sync during scans* did nothing, a failed test was not shown, and a grade for bufferbloat was made up. The upload speed is now shown everywhere.
- **Heat Lines on Smart-Home Devices**: Each Zigbee device showed the ping of its hub as its own. Links nobody has measured are no longer shown as fast.
- **Health Score**: An empty map had 100 points and a network with every device offline 87. Only devices whose state is known count now, and with nothing known there is no score.
- **Device History**: One outage was listed twice and in English, new ports were left out for some devices, and the order could be wrong.
- **Runbook of a Device**: Saving erased the cable colour, and other browsers did not get the change.
- **What-If Simulator**: Cutting the internet connection isolated nothing, and devices on the way were counted as saved by a second route. It now follows the way to the internet, and lists only the automations that would start.
- **VLAN and Port Audit**: Ports of services were not checked, and Remote Desktop forwarded from another outside port was only a medium risk. The port on the device decides now.
- **Read-Only Profiles**: Some tabs stayed visible and the page could be edited after a moment. The last profile could not be deleted.
- **Public Address**: The page of a hotel sign-in could be shown as your address, and an IPv6 address stood in the IPv4 field, which skipped the blocklists.
- **VPN List**: Tailscale devices were called WireGuard, and a tunnel was online when only one end was.
- **Enterprise Demo**: It replaced your own internet lines and went on without a backup. Your lines stay now, and the demo's own go away with it. Loading a standby copy also stops when the map cannot be backed up.
- **Internet Outages the Router Reports** were missing from the filters and from the ISP report.
- **Save After a Scan Could Delete Devices**: What the server had added while the page was open, for example from Homey, Home Assistant or a probe, was missing on the page, and the next *Save* removed it. A scan or a sync now brings it to the page.
- **More Windows Servers**: The extra servers under *Windows Server* were saved but never read, disappeared from the page, and the next save erased them with their passwords. They are now measured and can be restarted from the map.
- **Switches of PrusaLink, TrueNAS and Windows Server**: Turning one off did nothing, and it showed as on again. It now stops the readings. **Whatever an older version saved here counts as on**, as the page showed it: turn off again what you don't want.
- **Damaged Settings File**: It was treated as empty, and the next save erased all settings, the Admin PIN too. Z9 now keeps the damaged file as `settings.damaged-….json`, and saves nothing when the file cannot be read.
- **Password of an Older SwOS Switch, Address of the DNS Blocker**: Saving something else on the same card could erase them.
- **Internet Latency**: Without a known router Z9 pinged a made-up address, a computer without the `ping` program showed 100 % loss, and Prometheus and reports got hours-old values as current.
- **Quick Scan**: With no network on the map it scanned a made-up one, and a wrong one gave a server error. It now takes the network the server is in, or says what is missing. A device that went offline no longer keeps its last ping.
- **Map That Broke Every Scan**: A map with a device that has no ID could be saved. It is now refused.
- **Update Check**: A failed check said *Up to date*. An update with Git failed for good once a release tag had been moved.
- **Who Is Online** and several messages about saving, updating and testing were only in English.

## [5.29.0] — 2026-12-23

### Security
- **The Admin PIN Could Be Guessed From Inside**: The question for the PIN before a script, a restart or an account change took any number of tries, so a signed-in user with a small role could try them all. After five wrong ones there is now a growing wait, as at the sign-in.
- **Support Requests Had No Limit**: Anyone who can reach the server could raise any number of alerts and tickets, and the answer gave away the endpoint's id. An endpoint can now send 5 in 10 minutes, all together 40.
- **Offsite Backup Password Sent to a New Address**: After changing the WebDAV or S3 address without typing the password again, the saved one went to the new server. It is now used only for the server it was saved for, and no redirect gets it.
- **Offsite Backup Settings Visible to Everyone**: Any signed-in user could read the addresses, user name and access key ID. They need an administrator now.
- **Mail Password and Alert Token Sent to a New Address**: After changing the mail server or the webhook address, the saved password or token went to the new one. They are now used only for the server they were saved for, and an alert no longer follows a redirect.
- **Report Settings Visible to Everyone**: Any signed-in user could read the mail server, user name and client ID. They need an administrator now.
- **Device Names Could Ping Everyone**: A device called *@everyone* pinged the whole Discord or Slack channel.
- **Device Passwords Sent to Another Address**: A test of another address used the saved iLO or modem password there, and iLO, MikroTik, Aruba and Nebula followed redirects with the password or key. The saved one now stays with its device, and redirects are refused.
- **Router and Nokia Passwords Sent to Another Address**: A test of another address used the saved password, token or SNMP community there, and ASUS and UniFi sign-ins followed redirects. The saved ones now stay with their device.
- **Windows Password and TrueNAS Key Sent to Any Address**: The metrics and power requests used the saved Windows password or TrueNAS key for whatever address they were given, and every device with port 9182 open was offered the password too. They now go only to addresses that are in the settings.
- **TrueNAS Key Sent Without Encryption**: When HTTPS did not answer, the key was tried over plain HTTP, and TrueNAS cancels a key it gets that way. It now only goes over HTTPS. **If your TrueNAS was unreachable over HTTPS at some point, create a new key.**
- **DNS Blocker Password in the Address**: The Pi-hole password was put in the web address, where logs keep it. It now goes in the sign-in of Pi-hole 6. Version 5 knows no other way than the address and is no longer supported. No key follows a redirect.
- **Passwords in a Bundle Without Passwords**: The migration bundle still held lists of tokens, sign-ins inside addresses and *Authorization* headers. They stay out now. A bundle with passwords asks for the Admin PIN, a passkey or SSO first.
- **An Imported Bundle Could Redirect a Password**: A bundle that named another address for a service got the password saved here for it. That password is now dropped, and settings from a file need a fresh confirmation.
- **Bundles and Reset for Limited Roles**: Users limited to some customers could export and replace everything, and reset the server. That takes an administrator who sees every customer now, and the reset a fresh confirmation.
- **Any File as a Picture**: A map bundle could put any kind of file among the pictures. Only real pictures are taken, and the page says how many files were left out.
- **The Setup Page Told Strangers the Network**: Once Z9 is set up, only an administrator is told its networks.

### Added & Changed
- **Pi-hole 6 or Newer**: Version 5 is no longer supported. **If you still have Pi-hole 5, update it.** The *DNS blocker* card says which versions work and names the problem when an older one answers.
- **Map Bundle Brings Everything Back**: Importing the ZIP restored the map and pictures only. The history and known MAC addresses it holds come back too.
- **Imports Ask First**: A map file, a map bundle and a migration bundle say what they replace before they do it. A damaged file is refused and changes nothing. Without room for a backup of the current map nothing is replaced.
- **Baseline Compares More**: Rooms and VLANs too, with device names instead of ids for links. The same cable drawn from the other end is no change.
- **Drift Alert for Every Change**: It only counted missing devices, new devices and missing links. Changed devices and new links count too.
- **Factory Reset Says What Goes**: The window says that the Admin PIN and settings go without a backup, and what stays. The old baseline is removed with the map.
- **Windows Event Logs**: The *Windows Event Viewer Explorer*, log alert rules and the *Windows Event* flow trigger only ever saw the last 8 errors of the System log. With this version of the agent they get the 50 newest warnings and errors of System and of Application with their times, and the 20 newest failed audits of Security, such as failed sign-ins.
- **Bulk Actions Say What They Skipped**: Up to 500 endpoints at a time, where all after the first 100 were left out without a word. A script goes only to systems that can run it, and the page says how many were skipped and why.
- **Installers Keep the Old Agent Until the New One Is Enrolled**: With an expired token or no connection, the agent that runs now stays as it is. Running the installer again on Linux replaces an agent that is running, which failed before.
- **Tech Companion on Linux and macOS**: It starts again at the next sign-in, and it can be installed over one that is running.
- **Smart-Home Hubs in Every Status Scan**: *Auto-sync during status scans* now works for Homey, where the switch was saved but did nothing, and there is one for Home Assistant. A hub that is switched off no longer holds up other scans during a sync by hand.
- **More From Your Hubs**: Hue motion, contact and temperature sensors show what they measure instead of *Connected*, DIRIGERA shows CO₂, light and power, and Homey devices that only report a low battery are counted. Rooms of Home Assistant thermostats come from its areas, if the token belongs to an administrator.
- **One Sensor Is One Device**: A DIRIGERA sensor with several functions, or a remote with several buttons, was drawn as several devices. They are joined at the next sync, and a removed device takes its links along.
- **Hub Messages in Your Language**: Errors, states and hints of DIRIGERA, Hue, Homey and Home Assistant are translated in all 31 languages and say what to do. The Matter and Thread scan shows device names instead of raw text.
- **Drift Alert for All Hubs**: A sync of Hue, Homey and Home Assistant now checks the golden baseline too, and a critical device that goes offline during any hub sync raises its alert.
- **New Name in Home Assistant and the IKEA App**: Pushed sensors are called *Z9 …*, with the same entity ids as before. New pairings show up as *Z9 Control Center*.
- **Restore From Offsite Backup**: There was no way to open an encrypted offsite copy again. The card now takes the file and its passphrase, shows what is in it, and brings back the map, with the settings and endpoints if you want. The current map is backed up first and the Admin PIN stays.
- **Offsite Backup Has Its Own Schedule**: It only ran when *Local Auto* was on too. It now runs every 24 hours by itself, or every 7 days if *Local Auto* does. **If you had it switched on without Local Auto, uploads start after this update.**
- **Failed Backups Raise an Alert**: An offsite or Google Drive backup that fails is tried again and sends one alert, with the reason on its card.
- **Alerts That Arrive Later**: When the alert service cannot be reached, for example because the internet is down, the alert is tried again for some hours and at once when the connection is back, with the original time.
- **Internet Is Back**: *WAN Down / Restored* now also sends the second half, with the time since when it was down.
- **Fewer Repeated Alerts**: An unknown device, an expiring certificate and a baseline drift were reported every 15 minutes for as long as they stood. Now once a day, and a drift again when it changes.
- **Report Card Says What Happened**: It shows when the last report was sent and why the newest one failed. Errors of the mail server, Google, Microsoft and the alert services are translated in all 31 languages.
- **Reports Without Cut Names**: Long device names, IPv6 addresses and lines are printed in full, with letters like ä and é. The full report has the events too, and days until a certificate expires are counted from today.
- **Alerts Say Z9**: Their titles start with *[Z9]* instead of *[LanMap]*. **Check your filters if they look for the old one.** The JSON for generic webhooks still has `"source": "lanmap"`.
- **Switches and Servers in the Status Scan**: *Auto-sync during status scans* only worked for the Sagemcom modem. It now works for MikroTik RouterOS and SwOS, HP Aruba, Aruba Central, HP iLO, Zyxel Nebula and SNMP too, and all are read at the same time. **Active devices of the *Network devices* list are now read by every scan.**
- **What a Switch or Server Refused**: The test and sync of these devices say what is wrong in all 31 languages: a wrong password, something else at the address, or no answer. With several devices, each error has its device's name, and the badge of a card shows the last error.
- **More From Your Devices**: PoE power of HP Aruba ports, clients of Aruba Central access points, all access points instead of the first 100, neighbours Nebula switches report, and the port speeds and models of SwOS and SwOS Lite.
- **All Router Brands Fill the Map Alike**: UniFi, Omada, FRITZ!Box and OPNsense now give signal strength with its history, access point, band, roaming, *online* events, unknown devices and drift alerts as far as the brand tells them. Before, only ASUS did.
- **Whole Networks From Omada and OPNsense**: All clients and sites of an Omada controller with their access points, where 200 clients and 3 sites were the limit, and the DHCP leases of OPNsense's newer servers Kea and dnsmasq.
- **Router and Nokia Messages in Your Language**: Errors, states and results are translated in all 31 languages and say what to do, for example when an ASUS router is locked or somebody else is signed in to it.
- **Nokia Services Show How Old They Are**: *Services & LSPs* says when a device or one of its tables did not answer, and keeps the last known state. Devices you removed from the settings leave the window.
- **Certificates and Domains Are Checked Every Day**: They were only checked when somebody opened the card and clicked, so the expiry alert never came. Domains whose registry has no RDAP, such as *.se*, are asked over WHOIS. When a check fails, the last known date stays.
- **Metrics That Say What Is Missing**: Devices that gave no metrics are named with the reason, as are switches that did not answer *LLDP / CDP Discovery* and services that did not answer. Newer versions of *windows_exporter* are read, and Windows over SSH works in every display language and without `sshpass`.
- **UPS Under Any Name**: Z9 finds the UPS of a NUT server whatever it is called, and says which ones there are when the name is wrong. The UPS test shows readable rows.
- **SSDP Discovery on All Networks**: It asked on one network of the server only. It now asks on all, and lists who answered.
- **Device Tools in Your Language**: Results and errors of diagnostics, metrics, UPS, containers, power, smart plugs, Wake-on-LAN, MAC lookup and the DNS blocker are translated in all 31 languages and say what to do.

### Fixed
- **Bulk Scripts and Restarts From the Page Never Ran**: With an Admin PIN set, the page sent a wrong confirmation and the server refused every one.
- **Long Outputs Lost Their End**: Of an output over 32,000 characters the first part was kept, without the error at the end. The end is kept now.
- **Commands That Hung for Good**: A script that had sent some output when its endpoint restarted stayed *running* for ever and could not be cleared.
- **A Result Counted Twice**: An endpoint that sent its result again, because the first answer got lost, could turn a finished command into a failed one.
- **Warranty Questions Held Up Everything**: While Z9 asked the maker for a warranty, no other endpoint could check in and the page waited. It now happens in the background.
- **Quick Jobs That Stayed Waiting**: An error in the change log of an endpoint stopped its waiting Quick Jobs and check-in rules.
- **One Bad Number Broke the Endpoint List**: A value that is not a number from one agent made the list unreadable for everybody.
- **Agent Updates Although They Are Off**: *Force agent update* on an up-to-date endpoint was remembered, and installed the next version even with automatic updates off.
- **Uninstall Lost on the Way**: An endpoint left the list as soon as the order was sent. If the answer got lost, the agent kept running unseen. It now stays until it no longer checks in.
- **Old Errors Started Flows Again**: The *Windows Event* flow trigger took the same old error for a new one at every check-in.
- **Newest Events Missing**: The event search left out the newest events when several endpoints had many.
- **Restart Without Confirmation**: A bulk restart went through when no PIN or single sign-on was set up, while a single restart was refused. Both are refused now.
- **Two Versions of the Agent on One Mac**: The agent's update replaced the link in `/usr/local/bin` with a file of its own, so the program in the app folder stayed old for good, and Remote Desktop kept using it. The update now follows the link, and an agent that finds an old program in the app folder renews it when it starts. macOS then asks for *Screen Recording* and *Accessibility* again.
- **An Isolated Endpoint Could Take Long to Come Back**: The agent searched for updates during every check-in on a Mac and on Linux. Without a network such a search can hang, and *Restore network* waited behind it. The search now runs in the background, every 15 minutes and after a command.
- **Permissions for Remote Desktop on a Mac**: The settings window covered macOS' question about *Accessibility*. It now opens after that is answered. The steps on the technician's screen named an old program and its path, and a switch there had no effect. They name *LAN NOC Agent* now, and say to remove the old entry.
- **Remote Desktop Helper on a Mac Outlived Its Server**: While it waited for the permissions it kept running for up to 15 minutes after the server had gone. It now ends after about a minute without an answer.
- **Restore Network on a Mac**: It reported success even when the firewall could not be restored. It now fails and says so.
- **DIRIGERA Sync That Added Nothing**: If the hub was not on the map yet, the sync said it went well and no device appeared. The hub is now added, as with Hue and Homey, and Home Assistant gets its own node instead of a guessed one.
- **All Devices Offline or Online by Mistake**: Half an answer from a hub, for example while it starts, turned every device offline, or every Hue lamp online. The sync now fails and leaves the map as it was.
- **Hue Pairing Over Port 80**: When HTTPS failed, pairing fell back to a port that nothing can be read from later.
- **Wrong Hue States**: A lamp without power showed *On*, and switches without a battery showed as unreachable.
- **Homey Guesses**: Wi-Fi and cloud devices were shown as Zigbee, everything without a zone landed in *Living Room*, removed devices stayed online, and one of its devices could be taken for the Homey itself. A key without rights to the system information now works.
- **Home Assistant Guesses**: A thermostat could show another device's battery, °F was shown as °C, every thermostat was called Zigbee, removed ones stayed online, and link labels kept their first temperature. The WAN sensor said *on* when nothing was known.
- **Removed Devices Came Back**: *Remove Synced Sub-Devices* now also turns automatic sync off, so the next scan does not bring them back.
- **Scans That Took Minutes**: The scan asked for the name of each unknown device one after another, and a device without a name can take 5 to 10 seconds to say so. With 44 of them, a scan took 220 seconds, and other changes to the map had to wait for it. It now asks for all of them at once and waits 5 seconds at most. Names that arrive later come with the next scan.
- **Map Sync Off Means Off**: With *Sync devices as child nodes on map* switched off, a sync or a scan still put the DIRIGERA, Hue or Homey hub itself on the map. Now nothing new appears there.
- **No Second Hub**: A hub whose address was saved in the older map format was not recognised, so a sync could add it again. A DIRIGERA is now also known by its name when its address has changed.
- **Smaller Hub Fixes**: A test of another Home Assistant address no longer marks the saved one as disconnected, the minimap shows Matter devices of every hub, and a device without a place on the map no longer stops a sync.
- **Offsite Copies Were Never Removed on WebDAV and S3**: *Keep Last N* only worked for a folder. There it also deleted the copies of another Z9 server that used the same folder. Each server now removes only its own.
- **Offsite Backup to a New WebDAV Folder**: It failed when the folder did not exist. The folder is now created.
- **S3 Prefix With Spaces or Letters Like ä**: The upload was refused.
- **Offsite Backups With Parts Missing**: When the settings or endpoints could not be read, the backup was made without them and called a success. It now fails and says which file.
- **Google Drive Backup Although It Is Off**: *Cloud Auto* uploaded even with *Enable Integration* off.
- **Local Backups That Stopped**: A last backup with a time in the future, for example after the clock was wrong, held the schedule until that time.
- **Downloading a Map Backup in Business Mode**: Administrators were refused.
- **Backup Messages in Your Language**: Errors of map backups, the offsite backup and Google Drive, with Google's own reason, were English or missing.
- **Backup Alerts Never Went Out**: The alert for a failed offsite or Google Drive backup, new since the last release, stopped with an error of its own.
- **Digest Said Sent When It Was Not**: *Send Digest Now* reported success with alerts switched off, during the cooldown and when the service refused it.
- **HP iLO Test That Always Passed**: A wrong password was reported as connected, with a made-up health of *OK*. A server could also be written onto another device with *ilo* in its name, such as *Silo*.
- **Locked Out After One Wrong Password**: HP Aruba, SwOS and the Sagemcom modem were asked up to three times with the same wrong password, which locks some of them. Now once. The modem is also signed out after each reading.
- **MikroTik RouterOS Over the API**: Signing in failed on versions before 6.43, and long answers could be cut. Devices without a password were refused.
- **SwOS Took Any Web Page for a Switch**: Another device at the address was shown as connected with no ports.
- **Aruba Central Stopped After Two Hours**: The new refresh token was thrown away, so the next renewal failed for good. It is saved now.
- **Nebula Devices Offline by Mistake**: When Nebula did not tell the state, its devices were set offline, and a failed request showed as no devices. A device could also get the address of one with a similar MAC.
- **SNMPv1 Devices Without a Value**: One missing value emptied the whole answer. More than 64 ports are counted now, and a late answer is no longer taken for the next one.
- **Errors When Saving Settings**: What is wrong with an address or number was shown in English on every card.
- **Telegram Alerts Sent to Discord**: An address left from another service was used even with a bot token.
- **Alerts That Were Too Long**: Discord and Telegram refused them. They are shortened now.
- **Microsoft 365 Reports Stopped After 90 Days**: The new sign-in token that Microsoft gives each time was not saved.
- **Reports Not Sent to Everybody**: When the mail server refused one of several recipients, the card said *sent*. Recipients can also be separated by a semicolon or a new line now.
- **Send Report Now Used Old Settings**: It took the ones saved before, not those on the card. The port now changes with *SMTPS*, too.
- **Scheduled Report That Never Came**: After the server's clock had been ahead, it waited until that time. When a report could not be made, nothing said so and it waited a whole day.
- **Broken XML Report**: A control character in a device name made the file unreadable.
- **Two Services of One Device**: When both went down, only the first one was reported.
- **ASUS Router Locked by Z9**: With a wrong password the live figures tried again every few seconds, until the router locked its sign-in, after 10 tries for good. Z9 now stops after the first refusal and tries again only when you test, sync or save another password.
- **False Internet Outages**: An unanswered question, an ASUS in access point mode or a line on its second internet port was reported as *WAN down*. The same unanswered question also removed the marks for fixed addresses and port forwards.
- **A Second ASUS Router Took Over**: Its internet state, fixed addresses and port forwards replaced those of the main router at every scan. The old router's figures also stayed after a change of brand.
- **Wrong Device Marked Online**: A new device that got the address of a known one was taken for it. OPNsense listed devices long gone, and its own addresses, as online.
- **Fixed Addresses and Port Forwards of Some ASUS Firmware**: Lists with encoded brackets were read as empty, and a DNS server was shown as the device's name.
- **Nokia Device Without an Answer**: It was marked offline, its details were emptied, and the sync still said it went well. A table that stopped halfway raised *gone* and *down* alerts.
- **Nokia SR Linux and NSP**: An error of SR Linux was shown as a success, its name and model were never read, and internal interfaces counted as ports. An unknown state from NSP counted as *up*, and a saved token kept being used after you typed a password.
- **Slow Routers Held Up the Map**: A router or Nokia sync blocked the scan and saving until the device answered.
- **Ping on a Windows Server**: It always showed 100 % loss when Windows was not in English, and so did the WAN latency monitor.
- **Speed Test Without a Result**: The page always said that the device has no web page to measure with. It now shows the speed, also of iperf3 in both directions, and says when the page was too small for a real figure.
- **Traceroute Without a Reason**: An error or a missing program gave an empty list.
- **Wrong Vendor for Small MAC Blocks**: Devices of makers with a small block were called *IEEE Registration Authority*.
- **Pi-hole 6 With a Password**: The sign-in failed. It works now, and every sign-in is closed again, as Pi-hole only allows a few.
- **Smart Plugs Through Home Assistant**: The power cycle never worked, because it looked for the connection in the wrong place. A Shelly plug could be switched twice when its answer was slow.
- **TrueNAS Restart and Shutdown**: TrueNAS 25.04 and later refused them, because they want a reason.
- **Stopped Services Disappeared**: A service that no longer answered left the list instead of being shown as down.
- **APC Smart-UPS**: Its model was asked with the wrong command, and its status was shown as a bare code.
- **Slow Lookups Held Up the Map**: MAC lookups, service checks and *LLDP / CDP Discovery* blocked scans and saving until every device had answered.
- **Removing One Certificate**: Adding or removing an entry sent the whole list, so an entry somebody else had just added was lost.
- **Admin PIN Replaced by a Bundle**: Importing a migration bundle put in the Admin PIN of the server it came from. The PIN of this server stays.
- **Old Map After an Import**: An imported map, the wizard and the reset could lower the map's version, so other open browsers kept showing the old one.
- **Setup Wizard That Did Not Come Back**: It counted as done even when it failed. It now checks the subnet, the router and the database before it changes anything.
- **MAC Lookup Although the Box Was Empty**: After the wizard, MAC addresses went to the lookup service even without *MAC device recognition* ticked.
- **Very Large Networks**: A scan of a network like 10.0.0.0/8 listed 16 million addresses first and held up the map.
- **Pictures Gone After Undo**: Removing a photo or floor plan deleted its file at once, so undo, an unsaved page and map backups lost it. The file stays now.
- **Wrong Floor Plan Removed**: With a floor selected, *Remove* took away the general floor plan instead of the one shown.
- **Damaged Baseline**: It gave a raw error, and results were partly in English. Bundles, pictures and the wizard now explain errors in all 31 languages too.
- **Devices Without a Position**: A map file whose devices have no place on the map broke the drawing. They are put in a grid.

## [5.28.1] — 2026-12-23

### Security
- **SQL Server From Linux Was Not Encrypted**: Z9 on Linux with the `pymssql` package talked to SQL Server without encryption, and did not follow `trustServerCertificate=false`. The connection is now always encrypted, and the certificate is checked when you ask for it.
- **Isolate Host Did Not Isolate Everything**: On Windows, programs with a firewall rule of their own still got out, and open ports such as file sharing and Remote Desktop stayed open. On Linux, incoming traffic and IPv6 were not blocked. Both directions are closed now, and if the endpoint cannot reach Z9 afterwards, it puts the network back by itself.
- **Watched Password Files Were Sent to Z9**: File integrity checks copied the text of every watched file to the server, also of `/etc/shadow` or a private key if you watched one. Of files like these only the checksum is sent now.
- **Keys Typed Before Consent**: Clicks and keys sent while a Remote Desktop session still waited for the user's permission were kept, and played on their computer once they agreed. They are refused now.
- **Sessions Ended for Good**: An ended or refused Remote Desktop session came back when a last picture arrived late. A technician who signs out or loses the role is now cut off within about 20 seconds, also in the middle of a session.
- **Files Copied to an Endpoint Keep Their Rights**: Replacing a file through the file manager gave it new rights and another owner on Linux and macOS, so a private file could become readable. A linked file was replaced by a copy.
- **Agent Token and Logs on Linux and macOS**: The agent's token no longer stands on the command line of the file manager's helper (with the next agent version), and the helpers' logs have no guessable names in `/tmp`.
- **The Agent's Token Was Readable on a Mac**: Every user of the Mac could read the agent's config with its token. The next agent version locks the file when it starts, and so does the installer. If others use the Mac, enrol it again to get a new token.
- **Scans on a Mac Wrote to Guessable Files**: The scans and updates for Homebrew run as root and used fixed names in `/tmp`. Another user of the Mac could place a link there and have any file overwritten. The installer had the same fault.

### Added & Changed
- **SQL Server From Docker and Linux**: The Docker image has the driver for SQL Server, `pymssql`, and the Linux packages install it where the system offers it. When it is missing, Z9 says how to install it. The *About* card lists its licence. The untested way over `pyodbc` is gone.
- **Buttons on an Endpoint Say How It Went**: Services, logs, registry, accounts, isolation, canary, containers and *Wake-on-LAN* now follow the command until the endpoint has done it, and show the endpoint's own reason when it could not.
- **Checks That Repeat by Themselves**: Watched services are checked every 5 minutes and watched files every hour. Isolation is set again after a Linux or macOS endpoint restarts. The checks stay out of the command history unless they fail.
- **Containers From the Fleet Page**: *Look for containers* scans the endpoint you choose, stopped containers can be started, and logs open in a window.
- **The Session Log Says How a Session Ended**: In your language, and also when the window was just closed, the user did not answer, or the endpoint never connected.
- **Registry**: Click through the keys, change and delete values, and write `QWord` and `ExpandString` values.

### Fixed
- **New Administrators Were Never Noticed**: The *Local Admin* card compared a list that no endpoint ever sent. The inventory scan now reads the administrators, and a new one gives an alert until you accept it.
- **Isolated Before It Was**: The page showed an endpoint as isolated, in Safe Mode or with a canary as soon as the command was queued, also when it then failed.
- **Watched Services Gave No Alert**: They were only looked at when you pressed *Scan Services*. A stopped one now gives an alert, which goes away when it runs again. Names with a dollar sign, such as `MSSQL$SQLEXPRESS`, work.
- **Pull & Update Kept the Old Container**: It fetched the image and restarted the container, which still ran the old one. Containers made with Docker Compose are now replaced; for others Z9 says that it cannot.
- **Macs Got Windows Commands**: Isolation, containers, logs, accounts and the registry sent PowerShell to Macs. They get their own commands now, which need no Python. Reading logs and services is tried on a real Mac, the rest is not.
- **Deleted Files Went Unnoticed**: File integrity now also reports a watched file that is deleted, appears or cannot be read, and gives one alert for one change.
- **Local Accounts**: Disabling, enabling or resetting an account that does not exist was reported as done. Names with spaces or letters such as ä work.
- **The Page Kept Old Data**: After a scan, or after saving a customer, a group or a watchlist, the RMM page showed the old data until you refreshed it.
- **Direct Connection (WebRTC) Never Worked**: An error in the page stopped it each time, so Remote Desktop always used the normal connection. The video now appears once it is connected, and the normal picture comes back when the direct connection breaks.
- **Dropping a Small File Did Nothing**: A file under 12 KB dropped on the remote screen went to an address that does not exist. The page now also waits until the endpoint has saved the file.
- **Consent Box Hours Later**: Closing Remote Desktop while the endpoint was offline left the request in the queue, so its user was asked when the computer started again. It is now taken back, also for the terminal and the file manager.
- **Sessions That Never Ended**: A closed browser left the session running on the endpoint. It ends after 3 minutes now.
- **Holes in the Remote Picture**: A slow browser missed changed parts of the screen until the next full picture.
- **Empty Task Manager Panel**: It was open in every Remote Desktop and terminal window and took a third of the picture. It opens with its button now.
- **Privacy Curtain** shows *ON* only when the endpoint confirms it, and is not offered on Macs, which do not have it. *Ctrl+Alt+1…9* switches the screen, as the page has always said.
- **File Manager**: A download is not saved when you close the window halfway, a copy that timed out is not carried out later, half copies are deleted, and a folder with more than 5,000 items says so.
- **Could Not Start**: Remote Desktop and the file manager show the endpoint's reason, instead of waiting for ever.
- **Files on a Mac Used an Old Agent**: After an update of the agent, the file manager still started the old copy in the app folder.
- **Times in a Mac's Log** were in the Mac's time zone but shown like the UTC times of other systems. The log now shows all times in your own time zone.
- **English Words in Other Languages**: About 180 older texts, such as tab names, flow settings and backup buttons, were still English in up to 29 languages. They are translated now, and a test finds new ones. Words with the wrong meaning are fixed too: *Redfish* had become a fish, and a VLAN *Trunk* the back of a car.
- **SQL Server Was Very Slow**: Business Mode started a new helper program for every question to the database, which took about a second each time. The helper now stays open, and a question takes a few thousandths of a second. Tried on SQL Server 2022 Express.
- **SQL Server Passwords With Special Characters**: A password with a semicolon, a quotation mark or braces did not work on Windows.
- **SQL Server Errors** now say what is wrong, without lines of program code around it.

## [5.28.0] — 2026-12-23

### Security
- **TrueNAS API Key Sent Unencrypted**: When the secure connection to TrueNAS failed, the storage pool card tried again over plain HTTP and sent the API key readable. It no longer does. If your TrueNAS was ever unreachable over HTTPS, make a new API key in it.
- **Saved Passwords Could Go to Another Address**: Changing the address of a saved vendor integration, or the VPN mesh service, kept the old password and sent it to the new address. The password must now be entered again.
- **SNMP Trap Log Showed the Community**: The community of a trap, which is a password, was part of the logged message. Traps are now read properly: the log shows what happened (*linkDown*, *coldStart* and so on) and the values that came with it, without the community.
- **Device Addresses Went to a QR Website**: The QR stickers and the *Print Studio* had their codes drawn by api.qrserver.com, which saw the address in every code. Z9 now draws them itself.
- **Saved Tokens Stay With Their Server**: Checkmk, Git backup and the fibre modem no longer send a saved password or token to a changed address, and none of the cloud services follows a redirect with it.
- **SNMP Community of a Probe**: The list of custom probes sent the community, which is a password, to everyone who may see the list. It no longer does.
- **Removing the Python Agent Left Its Token Behind**: Uninstalling the agent stopped it, but the script then stopped itself too, so the program and the file with its token stayed on the Linux machine. Both are deleted now. Agents removed earlier may have left `/etc/lannoc-rmm` and `/usr/local/bin/lannoc-agent.py`; delete them by hand.
- **MySQL Without Encryption**: With `sslmode=require` Z9 went on without encryption when the server offered none. It now refuses.
- **Semaphore / AWX Token**: The token of the bridge stays with the server it was saved for, and no longer follows a redirect.
- **RMM Changes Are in the Audit Log**: Deleting schedules, groups, scripts, rules and maintenance windows was not recorded, and saved changes did not say who made them. The command history of an endpoint now follows customer limits.
- **Portal Tokens Can Be Taken Back**: A customer's portal token worked for ever. The *Customer Portal* tab now lists the tokens and can revoke them.

### Added & Changed
- **Auto-Assignment Rules Run by Themselves**: They only ran when you pressed the button. They now run when an endpoint checks in, and a rule can also give services to watch. You pick the policy folder from a list. A folder you gave an endpoint by hand stays, and a service you took off its list does not come back.
- **Pause Instead of Delete**: Schedules and onboarding rules have *Pause* and *Resume*, and Z9 asks before it deletes anything in the RMM settings.
- **Rolling Runs Say Why They Stopped**: A stopped run stays on the page for a day with the reason and the endpoint that caused it.
- **Log Alerts Read Only New Lines**: A log file is read from where the last scan ended, so an old error no longer gives the same alert again and again.
- **Updates on Every Linux**: Scheduled patching also covers `apk`, `zypper`, `pacman`, Flatpak and Snap, and leaves blocked updates alone.
- **Custom Probes**: The card shows the last value of each probe. With both limits empty, a probe only tells you when there is no answer.
- **Quick Jobs**: You pick the endpoints from a list instead of typing their IDs, see how each one did, and can cancel the job for those that are still away.
- **Configuration Drift Works**: The card compared open ports, so a passing scan was a "drift" and a changed configuration was not. It now compares the newest saved configuration, the firmware, the addresses, the VLAN and the port forwards, by itself every 15 minutes, says what changed and alerts once per change. **Approve the baseline again after the update.**
- **ISP Scorecard Without Made-Up Numbers**: It showed 100 % after eight outages and a 1000/100 plan nobody had entered. It now uses the history of the internet connection on the map and your own speed tests, and says so when there is nothing measured yet. The health score leaves the internet part out then.
- **Checkmk Shows All States**: The card lists hosts that are down and services with a warning, with *Ack* and *1h Downtime* on each, and works with Checkmk 2.5 too. The test says whether the address, the site or the sign-in is wrong.
- **Prometheus**: The free space and health of a pool carry the name of the NAS. The copied `prometheus.yml` has the lines for the API key, which `/metrics` needs.
- **Saved Integrations Are Really Polled**: *Save for Auto-Poll* only polled when you pressed the button. Z9 now asks the saved devices every 15 minutes, and the Proxmox of your settings too, so the search for idle machines has fresh data.
- **UniFi With an API Key**: *Network devices* signs in to a UniFi console with an API key: leave the username empty and enter the key as the password. Make the key on the console itself (UniFi Network: *Settings › Control Plane › Integrations*); a key from unifi.ui.com does not work, and the message now says so. For an account with two-factor sign-in, Z9 says that this is the reason instead of blaming the password.
- **UniFi Knows Its Neighbours**: *LLDP / CDP Discovery* also reads the neighbours a UniFi console has found, without SNMP. It lists found neighbours that are not on the map yet; before, they were left out without a word.
- **Map Search in Plain Words**: *Natural-Language Map Filter* found devices but never marked them on the map. It now dims all others until you press *Show All*. It finds devices by any of their IP or MAC addresses, "all switches" and "all ups", and says when no device has everything you asked for.
- **AI Switches in Settings Work**: The switches for the AI text in executive reports and for the AI step in flows did nothing. Both are followed now. The third switch, which never had a function, is gone.
- **Map Notes**: Each note is saved by itself, so two people no longer overwrite each other's notes. Users who may edit the map can add them. The 101st note is refused; before, Z9 said it was saved and dropped it.
- **Port Changes**: The card also shows devices whose ports have all closed, devices that left the map and new ones.

### Fixed
- **MySQL 8 Did Not Work**: Business Mode could not sign in to MySQL 8, because the server takes a password for the first time only over an encrypted connection. Tried on MySQL 8.4.
- **The Map Could Not Be Saved on MySQL and MariaDB**: Every change after the first ended in an error. Tried on MySQL 8.4 and MariaDB 11.4. The same fault is fixed for SQL Server, where maps over 32 KB failed and letters such as Cyrillic could be lost; that part is not tried on a real server.
- **A Note With `now()` Stopped the Map From Saving** with the bundled SQLite database, and other words of the SQL language in a note could be changed.
- **Rolling Runs**: A run took an endpoint for ready before it had restarted, and stopped while a long update was still going on. It now waits for the real restart.
- **Schedules**: A schedule without a script, or for a group that was deleted, did nothing without a word. It is refused or paused, and *Run now* says how many endpoints got it.
- **Turning Off Remote Control** left the queued commands waiting, and they ran when it was turned on again. They are cancelled now. Clearing the history no longer takes back commands that still have to run.
- **Too Long Scripts** were cut without a word. They are refused with the limit.
- **Online or Not**: Rules and customer counts used an old mark and could take an endpoint that was gone for online.
- **SNMP Answer Without a Number**: The ticket said that the device did not answer. It now says that the answer was not a number.
- **Python Agent Without Cron**: On a Linux without systemd and cron the installer stopped halfway. The agent now starts, and the installer says that it will not start by itself after a restart.
- **Log of the Network Probe**: As a service its lines came hours late.
- **Semaphore, AWX and Uptime Kuma**: Tried on real servers. When Semaphore refuses, the card says why in your language.
- **A Certificate With a Passphrase Froze Z9**: Importing a certificate whose private key has a passphrase made Z9 wait for the passphrase on its own console, and nobody could open a page from another device. The passphrase is now kept next to the key, readable only by the server, and used after a restart too.
- **HTTPS Said It Was On When It Was Not**: The card now says when HTTPS did not start and why, also on Windows, where two programs could share the port without a word. A wrong port or host name is refused instead of "saved". Removing the certificate asks first.
- **Customer Tickets Nobody Saw**: A ticket a customer sent with a portal token was stored where no technician could see it. It now goes to the ticket desk, and older ones are moved there.
- **Custom Probes**: One probe with a wrong SNMP OID stopped all the others. A web page that asks for a sign-in, or has a certificate of its own, counted as "no answer". A TCP probe without a port tested port 80. Probes are now read side by side, every minute.
- **Quick Jobs**: A job for more than 200 endpoints or with a long script was cut without a word. It is now refused, and so is an endpoint that does not exist.
- **IP Prefix in Rules**: `10.1` also matched `110.1.0.5`.
- **Your Own Wordings**: A file that is no language file is refused instead of filling the list with nonsense, and your wordings appear right after unlocking with the PIN.
- **Restoring From Git Made No Backup First**: The card promised one, but it failed without a word. The map is now saved before it is replaced, and nothing is replaced when that fails.
- **Git Backup**: *Test* accepted a token that could only read. An unchanged map no longer makes an empty commit. The card says when the branch is missing and warns when the repository is public.
- **Incident Log Closed Outages That Were Still Going On**: A device that had been down for four hours was "resolved" after one minute. An incident now stays open until the device is back and shows how long it lasted.
- **A Failed Pool Looked Healthy in Prometheus**: With pools of the same name on two TrueNAS systems, only the first one arrived. An odd character in a pool name could make the page unreadable.
- **Add to Map** did nothing on the Azure and fibre cards.
- **Cloud Cards**: One service without rights emptied the whole Azure or AWS card. The rest is now shown, with the reason. AWS tunnels count as up only when they are, and Cloudflare lists all zones.
- **Fibre Modems**: Any web page passed as a modem, and Huawei values could land in the wrong place. The card says when the modem shows nothing without signing in.
- **Long Texts in QR Codes** were cut without a word, which made a code that led nowhere. Z9 now says that the text is too long.
- **Incident Report Made Things Up**: Without an AI the report said that the connection was "restored and verified" and had an invented timeline. It now holds what Z9 recorded about the device in the last 24 hours, and marks the parts for you to fill in. The AI is told not to invent anything. The *CVE and configuration explainer* says that it needs the AI instead of giving a ready-made text.
- **Import Matcher**: Lists separated by semicolons, as a Finnish or German Excel saves them, were read as one column. "Description" was taken for an IP address and "Snmp" for a serial number, and MAC addresses with dashes never matched.
- **Firmware Check Said OK Without Checking**: Every reported version got a green *ok*. The card now says that a version is not on its short list of old ones, and the list knows more old systems.
- **Address Conflicts Between Devices With the Same Name** were not shown, nor MAC addresses written in different ways.
- **Netgear, Linksys, ZTE and Huawei Said OK With a Wrong Password**. They now say that the sign-in was refused, or that the device does not answer like that brand.
- **Cable Tracer** shows the switch ports of the links, and says when the map has no path to a router.
- **UniFi Signal Strength**: Z9 stored the distance to the noise as if it were the signal, so a client at -63 dBm showed 29. The Wi-Fi channel view never asked UniFi at all, because it looked for the settings in the wrong place; now it does.
- **Digest Preview** never found the speed tests. It reads the same history as the Stats card.
- The cards of this group are translated in all 31 languages.

## [5.27.0] — 2026-12-22

### Security
- **Accounts, Sessions and Secrets Were Open to Read-Only Users**: In Business Mode every signed-in user could read the list of accounts, the sessions with their addresses, the audit log and the masked database address. The webhook card gave them the secrets that start flows, and the *External Secrets Bridge* the names of environment variables. These now need the matching permission or an administrator.
- **Part of the Database Password Was Shown**: The masked database address showed part of a password that contains `@`, and all of one written after the `?`.
- **A New Password Left Old Sessions Signed In**: Changing a password or turning an account off now signs that account out everywhere else.
- **Playbooks and Their Output Were Open to Everyone**: Any signed-in user could read the Ansible playbooks and what they printed, often with passwords. They are now for users who may run playbooks. A user who may only run them can no longer point the Semaphore / AWX bridge, and its saved token, at another server.
- **Ansible User Names Could Carry Options**: A user name with a space could add settings to `hosts.ini`. Such names are refused.
- **Syncro and Datto Lists Ignored Customer Limits**: A role limited to some customers saw every managed device. It no longer sees these lists.
- **Quick Actions Could Send the Proxmox Token Elsewhere**: The request could name another host for the saved token. That is gone.

### Added & Changed
- **Proxmox Connection**: *Docker & Proxmox VE Quick-Actions* has fields for the Proxmox address and its API token. Nothing asked for them before, so the quick actions, the Proxmox block in flows and the self-healing rule could never work. The TLS certificate is checked; turn the switch off for a self-signed one.
- **Stop and Restart Ask First**: The quick actions ask before stopping or restarting. *Stop* shuts a Proxmox machine down cleanly instead of cutting its power. Engineers can use them too, as the card said.
- **Uptime Kuma on the Status Page**: `/status` shows the Kuma monitors and the title you gave it. Before, both settings were saved and nothing showed them.
- **3D Printer on the Map**: Hovering over the PrusaLink printer shows its state, temperatures and print progress, and the side panel shows the same card as the Stats tab, with the files, upload, pause and stop. The values renew every 15 seconds while they are in sight.
- **A Device With a New Address**: When a scan finds a device at a new address and a setting still has the old one, Z9 asks whether to change the setting too. The *Do you want to merge these devices?* dialog offers the same for a device with a new MAC address, and *Device Merging & Duplicates* lists what was left for later.
- **Business Mode Turns On Only When Someone Can Sign In**: Turning it on before *Init Schema & Migrate* locked everyone out of a server without an Admin PIN. The card now says what to do first.
- **Accounts Can Be Edited**: The *Users & Security Groups* card has an edit button and a switch for turning an account off. The last account that can manage users and settings cannot be deleted, turned off or lose its groups.
- **Browser Alerts While Z9 Is Open**: *Enable Browser Alerts* never showed anything. Open Z9 pages now show new alerts as browser notifications (this needs HTTPS). Alerts with Z9 closed are on the roadmap, and the texts no longer promise them.
- **Alerts for Critical Devices and Taken Addresses**: The switches for *critical device offline* and *rogue ARP / MAC* did nothing. A scan now adds an alert when a critical device goes offline, and when an unknown device answers at the address of the router, the firewall or a critical device.
- **Wake-on-LAN Schedules**: A schedule can wake a whole group: enter the group's name instead of a MAC address. The card shows when each schedule last ran, and refuses a wrong MAC address or time.
- **Discovered Devices Inbox**: Ignored devices are counted and can be brought back.
- **LAN Speed in Both Directions**: The `iperf3` test measures upload and download one after the other; before, it ran one direction and showed it as both. The Docker image now includes `iperf3`, which it needs for this. *Mesh ping* measures 64 devices instead of 24 and says how many there are.
- **Network Probe Commands**: The enrolment command also comes for Windows (PowerShell) and disappears once it is used. Revoking or deleting a probe asks first. The probe lists its own machine, and finds devices whose firewall drops pings.
- **Kubernetes Certificate Check**: The *Docker & Kubernetes* card has a switch for checking the TLS certificate. Changing the address of the cluster removes the saved token, so it is never sent to another server.
- **Removed Webhooks Can Come Back**: A flow whose webhook was removed can get a new one, with a new secret.

### Fixed
- **Ansible and Syncro / Datto Settings Opened Empty**: The cards never showed what was saved, and pressing *Save* then wiped the bridge or the other service's keys.
- **Long Playbooks Were Cut**: The editor got only the first 20,000 characters, so saving lost the rest. Changing the playbook in the list now also changes the editor.
- **Ansible Actions on a Device**: The section was missing on servers without Ansible, although it also works over plain SSH. Two jobs started at the same moment mixed their output, and the page stopped following a playbook after three minutes.
- **Only the First Page of Syncro and Datto**: Devices beyond the first page were missing, devices without an agent counted as online, and a refused alert query looked like "no alerts".
- **Google Cloud Said ✅ When Everything Was Refused**: The card now says what could not be read, reads every page of the lists and counts all of them. A changed secret is tried at once, the ＋ button opens the new device with its details, and a cloud machine on the map no longer causes a false address warning.
- **Uptime Kuma States**: Monitors in maintenance or pending were shown as down, and an address without `http://` failed.
- **LLDP / CDP Discovery** said how many devices it asked, not how many answered. It now says so when none answers over SNMP. Users who may edit the map can add the found links.
- **Docker Quick Actions With a Port**: `host:2376` was taken as a host name. Printed cable labels stopped at 60.
- **Certificate Alerts for Scanned Services Never Came**: The scan saved the days left under one name and the alert read another. The same mistake left the certificate and the response time out of the service history.
- **Devices Behind a Network Probe Went Offline at Every Scan**: Z9 cannot reach them itself, so its own scan marked them offline. They now follow the probe's reports, and history and critical alerts work for them. This also covers the site agent's devices.
- **Two Sites With the Same Addresses**: A device at a remote site could take over a device of yours that has the same private address, and even set it offline. The MAC address now decides, and one probe's devices are not mixed with another's.
- **Imported Probe Devices on Top of Each Other**: Every site landed on the same spot of the map. Each now gets its own place below the rest.
- **Network Probe Setup**: A network entered on the page was replaced by the one the probe guessed, enrolling again after a revoke kept using the old token, and the service command in the guide could not find its settings.
- **Expiry Calendar Was Always Empty**: It read files that nothing writes. It now shows the tracked certificates and domains, the certificates found by scans and the RMM warranties, and the map's health score counts them.
- **NetBrain Suggestions**: Devices you had given a type were suggested for another one, "Things box" counted as a switch, and answers of the local AI were shown whatever their confidence. Slow answers of devices that are offline are no longer reported. The card is translated, and says which rules or model gave the answer.
- **Another Device's Containers**: The device panel showed this server's own Docker containers for a device that has no Docker. Errors from Docker hosts are now shown on the card.
- **Path Tracer Never Found a Path**: *Visual Path & Hop Tracer* looked for the links of the map under a wrong name, so every pair of devices was "not connected". An outside trace says which command is missing instead of showing nothing.
- **ARP Guard Said "Clean" Without Looking**: On Linux and in Docker the address table could not be read, and the card showed a green tick. It is read now, and an empty table is shown as not checked. Devices with two MAC addresses no longer cause false alarms. The card is now called *ARP Spoof Guard*, because it never looked at DHCP.
- **Docker Port Map Was Always Empty**: It waited for containers on the map, and nothing puts them there. It now shows the containers and TrueNAS apps of the *Docker & Kubernetes* card, and warns only about the same port on the same host.
- **Wake-on-LAN Schedules Could Be Skipped**: A schedule ran only if the server looked during that exact minute. It now has ten minutes. One broken entry also stopped the RMM schedules, log scans and canary checks that come after it. Devices with two MAC addresses are woken, and "WoL sent (0)" is now an error.
- **Compliance Pack Checked Other People's Websites**: Without own targets it reported the certificates of github.com and cloudflare.com as evidence. It now uses the certificates tracked on the *Domains & SSL* card, and the ARP check no longer passes when nothing could be read.
- **Rack Designer**: A kWh price above 10 was cut to 10, which is wrong in yen or forints. Quickly added devices got a made-up 15 W, and showed as mounted even if saving failed. A port without a link type said "(undefined)".
- **Runbooks and Inbox Buttons Failed Silently**: They now say why when something cannot be saved.
- **Test Buttons Stuck on "Testing…"**: If the page translated itself during a test, a settings button kept "Testing…" as its name for good.
- **Old Main Address After a Move**: A device from an import that only sets one address kept its old address as the main one after a scan found it at a new address, so Z9 went on using the old one.
- **Values on the Wrong Device**: *Node Metrics* could put the values of the 3D printer or the NAS on another device, because it also went by the last digits of an address. They now go to the device with the address in the settings, or to the only one with Prusa or TrueNAS in its name.
- **Business Mode Lost Changes Made by the Server**: Scans, device syncs, imports and restores were saved to the file only, while the map was read from the database. Restoring a backup changed nothing, and the online status never moved. The database now gets them too, without blocking people who are editing the map.
- **Setting the Admin Password Took the Admin's Rights Away**: Saving a new password in the *Add / Update User* form without ticking the groups removed them. What is not sent now stays as it was.
- **Riser Links Accepted Anything**: A riser could point to a device that is not on the map, and empty fields became "Floor 1", "Floor 2" and "10 Gbps". The floor now comes from the device, or the card asks for it.
- **Password Managers Could Hang a Request**: A locked Bitwarden or 1Password command waited for a password on a terminal nobody sees.
- **PowerShell over SSH on Windows Servers**: Scripts longer than about 3,000 characters failed with "The command line is too long", errors came back as XML, scripts that start with `param` got broken letters, and the exit code of a program was always 1. Found and checked on a real Windows Server 2025.
- **Shutdown Sequences on Windows Servers**: The step needs bash, which Windows does not have, so it always failed. Z9 now runs the command in PowerShell there.
- **Serbian in One Alphabet**: 620 lines of the Serbian language pack were in Cyrillic while the rest is in Latin letters.

## [5.26.2] — 2026-12-22

### Security
- **Customer Limits Could Be Bypassed**: The check that keeps an RMM role to its own customers only looked at requests marked as JSON, but the routes accept any type. A technician limited to some customers could act on other customers' endpoints by sending the same request as plain text, as far as the other permissions of the role allowed.
- **Any Signed-In User Could Install ComStore Apps**: The *ComStore* tab of the Enterprise NOC card sends install commands to endpoints, and the server asked for no role and no confirmation. It now needs *Updates*, keeps to the role's customers and asks for the Admin PIN, a passkey or single sign-on.
- **Enterprise NOC Settings Were Open to Read-Only Users**: Patch policies, configuration rules, tenant scopes, the recording and scale settings and notes in the compliance log could be changed by every signed-in user. They are for administrators now.
- **More Lists Showed Other Customers**: The customer list, the fleet compliance CSV, the warranty digest, the links between endpoints and the map, the RMM audit log, tickets, the executive scorecard and the compliance log. A role limited to some customers sees and changes only what belongs to them.
- **Groups, Schedules and Sessions Led Around Customer Limits**: The customer check only looked at endpoint ids. A technician limited to some customers could reach the others through a group, schedule, queued command, rolling run, enrollment token, Wake-on-LAN relay or script library entry. All of these are checked now, and their lists show only what belongs to the role's customers. Onboarding rules, log alert rules, maintenance windows, patch rings and the agent update policy apply to everybody, so a limited role cannot change them.
- **Live Sessions Check the Role**: Remote Desktop, terminal and file manager sessions were open to anyone signed in who knew the session id, and the RMM audit log shows those ids. Every request now needs a role that could have started the session.
- **Quick Jobs Ask for Confirmation**: *Quick Jobs* ran any script on any endpoint without checking a role, a customer or a confirmation. It now needs *Scripting*, keeps to the role's customers and asks for the Admin PIN, a passkey or single sign-on.
- **LAPS, CVE Patches, Policies, Billing and Portal Links**: Revealing or rotating a local admin password, patching a vulnerable app and assigning a policy folder now check the role and its customers. Contracts, invoices, time entries, alert tickets, custom fields and customer portal links check the customers.
- **View-Only Roles Could Change Scripts and Rules**: The script library, onboarding rules, log alert rules, map links and patch rings asked for an administrator sign-in but not for an RMM permission.
- **Installer Links Could Carry Commands**: The agent install scripts took the server address, token and certificate PIN from the link without checking them, before sign-in. A crafted link to your own server could put commands into a script that runs as administrator. Such links are refused now.
- **Device Configurations in the Enterprise NOC Answer**: The data behind that card held whole baseline configurations of switches and routers, with password hashes and SNMP communities, for every signed-in user. It now only says how many there are.
- **Custom Fields Need Scripting**: The value of a custom field becomes part of every script that uses it, so a role without *Scripting* could put commands into someone else's script. It could also turn a secret field into plain text and read it. Both need *Scripting* now.
- **Uninstall PIN Hash**: The hash of the Windows uninstall PIN was sent to every console user, and was in the install script that anyone on the network can open. A short PIN is quickly guessed from it. It now stays on the server, except for an install script with a valid enrollment token.
- **Passwords and Tokens in Addresses**: The lists of cameras, watchdogs, linked sites and shutdown webhooks sent the full address to every signed-in user, with a camera password or a token in it. They show the address without them now. A camera picture can no longer be an SVG or a web page, which could have run code in Z9.
- **Linked Sites Check the Certificate**: The API key of another Z9 server was sent without checking who answers. The certificate is checked now. A linked site with a self-signed certificate shows as offline after the update until you turn *Check the TLS certificate* off for it.

- **Offsite Backup Passwords**: Every signed-in user could read the NAS password and the Google keys of *TrueNAS & Google Drive Backups*, and download the ZIP, which holds all saved passwords. The passwords stay on the server now, and the ZIP is for administrators.
- **Helpdesk Secret and Report Recipients**: The secret of the inbound ticket webhook and the e-mail addresses of scheduled reports were sent to every signed-in user.
- **Status Page Passwords Could Be Guessed**: The password of a public status page could be tried without limit. Ten wrong tries from one address now block it for 15 minutes.
- **Formulas in CSV Files**: A device or customer name that starts like a formula could run in Excel when an export was opened. The compliance, billing, report and savings exports write such names as text now.
- **Remote Site Agent**: The site name in the download link ended up in the script unchecked, so a crafted link could put commands into it. The script also sent the API key without checking the server's certificate. **Download the script again.** With a self-signed certificate, set `LANNOC_CA` to its file, or the agent stops reporting.
- **Webhook Addresses**: The Alert Routing address and the Home Assistant webhooks of family members were sent to every signed-in user. They stay on the server now.
- **Flows, Scripts and Approvals Were Open to Read-Only Users**: Every signed-in user could read the scripts, addresses and webhook keys inside flows, saved console scripts and the data of waiting approvals. They see names and triggers now.
- **SSH Keys**: On Windows an imported key could be read by other accounts on the server. A key that is damaged or has a passphrase was accepted, and a damaged one got a made-up fingerprint. A script also ran without the chosen key when that key was gone. All of these are refused with a reason now.
- **Host and User Names for SSH**: Characters that are not allowed were left out of the name, so a script could run on another computer than the one you typed. Such a name is refused now.

### Added & Changed
- **Device Locks Work**: A device that someone locked in the war room could still be restarted. The power buttons, endpoint restarts and bulk restarts now say who holds the lock and ask first. Going on anyway is written to the audit log. Flows and self-healing cannot ask, so they leave a locked device alone and write that in the audit log. A self-healing rule tries again when the lock is gone; a flow block goes on along its *fail* branch.
- **Multi-WAN Checks Itself**: The lines are checked once a minute while the card is on; before, only the button did it. You can get an alert when a line goes down or comes back. A line that drops the port is tried with ping before it counts as down.
- **Internet Line Evidence**: Samples can be taken every 10 minutes by themselves, and the report includes your speed tests.
- **Rack Sensor Alerts**: A sensor that goes over its limit or gets wet sends an alert. You can set the lowest and highest value, and the card shows when each sensor was last read and why a reading failed.
- **Maintenance Window Form**: You can pick the weekdays, the day of the month and the start of a one-off window. Before, every weekly window ran on Sundays and a one-off window always started at once. Customers, sites, groups and endpoints come from a list instead of an ID typed by hand.
- **Policy Folder for a Customer**: You can pick the customer when you save a policy folder. Before, a folder made on the page reached no endpoint unless an auto-assignment rule pointed to it, and the endpoint count ignored customers.
- **Contract Periods on Invoices**: Quarterly and yearly contracts are billed for three and twelve months, and each currency gets its own invoice.
- **Module Switches Hide More**: Switching off *RMM Agents*, *Remote Desktop*, *Patching*, *Ops Radars*, *PSA & Invoicing*, *Customer Portal* or *M365 & EDR* now hides the tab or button. Before, those seven did nothing. The switches hide the parts on the page; they are not an access limit.
- **CVE Radar Says What It Checks**: It uses a built-in list of 17 well-known vulnerabilities, not every CVE, and the tab says so. Packages of a Linux distribution are listed but not counted, because distributions put fixes into old version numbers.
- **Shutdown Sequences**: You can choose the user and the SSH key, see each step while it runs, and let a sequence start by itself when a UPS (NUT) is on battery and at or below a limit. This is off until you turn it on.
- **Watchdogs and Linked Sites Run by Themselves**: Both are checked every five minutes. Before, only the button did it. Two failures of a watchdog in a row open a ticket and send an alert, and the ticket closes when it answers again.
- **Canary Trap Alerts**: A hit opens a ticket and sends an alert, and names the device. The trap opens again after a restart, and says which ports another program is using.
- **SMART Disks from the Agents**: The card shows the disks that RMM agents report, next to those you add by hand.

- **Bounce PoE Removed**: The button in the rack view never did anything. The other two say now that they note the VLAN or label on the map and leave the switch as it is. PoE restarts on real switches are on the roadmap.
- **NetFlow Sample Button Removed**: *Ingest Sample Flows* mixed made-up traffic with the real one.
- **Alert Routing Sends Alerts**: The Slack, Teams, ntfy, Gotify or Discord channel only ever got the test message. It now gets the kinds of alert you ticked. **If you filled the card in earlier and left it on, messages start to arrive after the update.**
- **NetBox / Snipe-IT Is a Comparison**: The card promised a two-way sync, but it never wrote anything. It now lists which devices are missing on which side, and says that it changes nothing.
- **Spot Price Settings**: Margin, transfer and tax, and the spike limit can be set on the card.
- **Flows Can Be Turned Off**: Each flow has an *Enabled* switch. One that is off starts neither by schedule nor by webhook. The example flow *Fiber ONT Auto-Recovery* is off until you turn it on, because its addresses are made up.
- **Flow Builder**: Click a line between two blocks to remove it. Lists such as the rules of *IF (AND / OR)* are checked while you edit them. Running a flow for real and deleting one ask first, and the history names the block that failed.
- **Approvals Answer Both Ways**: Approving goes on along the green connections, denying along the red ones, with the values the flow had when it stopped. A question nobody answers in a week goes out of date.
- **Syslog and Trap Rules Work**: Saved rules were never compared with any message, and the page had no way to add one. A rule now opens a ticket or runs a flow, once a minute per sender at most. You can add, turn off and delete rules, and see how often each one matched. **Rules saved earlier start to work after the update.**
- **Syslog Receiver Starts Again**: It comes back after a restart if it was on.
- **Quarantine Is a List**: *Quarantine Host* never blocked a device anywhere, it only wrote the address down. The card and the flow block say so now, and the block goes on along its *fail* branch. **Check the flows that counted on it.** Blocking on the router or switch is on the roadmap.
- **Workspaces Are a List of Client Networks**: Switching the workspace changed nothing, so the switch is gone. Names and IT Glue IDs are kept.
- **JSM Assets Is a Comparison**: *Sync* said that devices were ready even without settings, and sent nothing. It now lists what is missing on which side, and changes nothing.

### Fixed
- **Self-Healing With a Home Assistant Plug**: A rule that power-cycles a plug through Home Assistant always failed. It works now.
- **Agents Had No Standby Server**: The Linux and Windows installers left out the standby addresses, so those agents could not move when the main server was down. Agents installed after this update get them; install older ones again. An address that is not valid is refused when you save.
- **Unknown Shown as Good**: Lines that were never checked showed as *Online* with 100 % SLA, an internet line without samples had 100 % uptime and a 1000/500 Mbps contract, sensors that could not be read were green, and remote clients had a response time nobody had measured. They show a dash or *Not checked yet* now.
- **Ping in Other Languages**: On a Windows server that is not in English the response time was missing, and *Destination host unreachable* counted as an answer.
- **NetFlow Settings Forgotten**: Two of the three cards did not save the port or that the collector was on.
- **Ticket Deadlines**: Changing the priority of a ticket left its SLA deadline as it was, and a webhook from the helpdesk emptied the fields it did not send.
- **Sample Plugin Overwrote Your Changes**: *Create Sample Plugin* wrote over an edited sample. It keeps the file now and says so.
- **Expired and Self-Signed Certificates Had No Date**: The TLS radar, the reverse proxy list, the service checks and the certificate watch showed no expiry date for a certificate that nobody vouches for, so an expired one was never called expired. The TLS radar also checks its targets at the same time now, not one after another.
- **Maintenance Windows Did Not Hold Back Endpoint Tickets**: A window for a customer, site, group or endpoint had no effect on RMM alerts. Now the alert still shows, but its ticket waits, and opens after the window if the alert is still there. Critical alerts and support requests open a ticket at once.
- **Long Maintenance Windows Ended Early**: A weekly or monthly window longer than a day stopped muting after one to two days. A monthly window on day 31 skipped the shorter months; it runs on their last day now.
- **Maintenance Window Without an ID Covered Everything**: A window for a customer, site, group or endpoint could be saved without saying which one, and then applied to all endpoints. It is refused now, and one saved earlier covers nobody.
- **Wrong Findings in the CVE Radar**: Three entries named the wrong program (7-Zip, FileZilla and Tailscale), *Logitech Options* was taken for Git and *Chrome Remote Desktop* for Chrome, and patched older versions of Git, Python, Node.js, Firefox ESR and OpenSSL were reported as open.
- **Patch App in the CVE Radar**: On Windows it could not find `winget`, and on macOS it ran Homebrew as root, which Homebrew refuses. It uses the same script as the scheduled app updates now.
- **LAPS Account Names**: Letters such as *ä* were removed from the account name, so the built-in administrator of a Finnish Windows (*Järjestelmänvalvoja*) could not be managed.
- **Patch Rings Say They Do Nothing Yet**: A rollout only changes a status and sends no updates. The tab says so now, the web page no longer promises it, and it is on the roadmap.
- **Executive Scorecard Showed Made-Up Values**: It read fields that no agent sends, so patch compliance was always 100% and encryption always 0%. It uses the reported updates, encryption, disks and disk health now. What nobody has reported shows a dash and is left out of the grade, instead of counting as perfect. *SLA Uptime* was the share of endpoints online at that moment, so it is called *Online* now.
- **Endpoint Blocks in Flows Did Nothing**: *Check Disk Free %*, *Clear Temp & Cache*, *Restart OS Service*, *Endpoint Branch* and *Open Remediation Ticket* always failed with *Unknown block type*. They run on the endpoint named in the block or the one that started the flow, and wait for its answer.
- **Exit Code Conditions in Flows**: An *IF* on `exit_code` never matched, because no step passed its exit code on.
- **ComStore Sent Windows Commands to Linux and macOS**: *Flush DNS*, *Print Spooler Auto-Heal* and *Pending Reboot Detector* did so. Items now go only to the systems they support, `winget` and Homebrew are run in a way that works for the agent, and all 12 items are listed instead of 8. If nothing could be sent, the page says so instead of *queued*.
- **Invoices**: Pressing *Generate Invoice* twice billed the same month twice; now it asks first. Removed endpoints were billed too, and unbilled time could fall off the end of a long list.
- **Configuration Rules Never Checked the Saved Backups**: The daily check looked in the wrong place. It reads the newest backup of each device now and names the devices that break a rule in the compliance log.
- **Patch Policies for Linux**: A policy for Linux matched no endpoint that reports its distribution, such as Ubuntu.
- **DNS Check Cut Off Other Connections**: Running the DHCP and DNS check once set a 1 second limit on every connection of the server until the next restart, so slow uploads and slow devices failed. The check now answers within about 5 seconds and touches nothing else. A device without a DNS name shows a dash instead of *OK*.
- **Error Messages**: When something went wrong in the server, the page could show Python's own words. It now says that the server log has the details, in your language, and the log really has them.
- **Service Watchlist for a Group**: Saving one always answered *Unknown Asset Group*. It works now, and editing the group keeps it.
- **Group Could Not Be Saved After Resetting Its File Paths**: Saving failed with an error once the watched file paths of the group had been reset.
- **Tenancy Tab Says It Does Nothing Yet**: *Strict Tenant Isolation* and the co-managed scopes are saved, but nothing uses them. The tab says so now. Roles under *RMM > User Groups* are what limits a technician to customers.
- **Live Shutdown Never Ran**: Every step of a shutdown sequence failed, and the answer still said that all was well. Only the dry run worked.
- **Devices Named by IP Were Not Found**: The *Device Offline* trigger of flows, self-healing rules, presence, the certificate and crypto checks, the ARP baseline, address conflicts and the DNS check did not find a map device by its IP address, so they did nothing. If you have such flows or rules, they start to work after this update.
- **Local AI Got the Oldest Events**: The assistant was given the oldest events as the newest ones, and no IP addresses.
- **Wrong Findings in the Firmware and CVE Radar**: A printer room was taken for a server module, a Zyxel switch for a Juniper firewall, and six entries belonged to other products. The list has 11 checked entries, leaves out a device whose known version has the fix, and says that a match is only a reason to check.
- **Made-Up Values Removed**: The SMART card filled in a temperature, a wear and *ONLINE*, the PoE planner showed a temperature nobody had measured, and the firewall matrix showed four VLANs on an empty map. *Auto-Seed VLANs* is gone, because it wrote wrong rules. Disks and rules saved earlier are kept: check them, and delete what is not yours.
- **Empty Cards on the Stats Tab**: Camera discovery never found a camera, the bandwidth list ignored NetFlow data, and a device with several IPv6 addresses showed them as one text. Cameras that ask for a password work with `http://user:password@address`.
- **Errors Were Hidden**: The cards of the Audit and Stats tabs did nothing when saving failed. They show the reason now, and more of their texts are translated. Printed cable labels come in all 31 languages.
- **Post-Mortem Timeline**: The timeline was invented. It lists the recorded events of the device now, and the neighbours on the map.
- **LLDP / CDP Discovery**: The search never asked a switch anything. It reads the neighbour tables over SNMP now, and the links you accept get the right ports.
- **Tickets Follow the Outage**: *Create a ticket on outage* and *resolve on recovery* were switches without a function. Closing a ticket works in Jira too, and Z9 tells you when the helpdesk did not accept it.
- **IT Glue Sync**: It counted devices as synced without a key and never ran on its schedule. It needs the key and the organization now, sends serial numbers, and stops after three failures in a row.
- **Self-Healing Tells the Truth**: A rule said that it had restarted something even when the action failed. The message now says what went wrong.
- **TLS and SSH Check**: Servers that only speak TLS 1.0 or 1.1 showed as unreachable, weak SSH methods were not seen, and a check that reached nothing gave an A+.
- **Wi-Fi, Presence and Spot Price**: The Wi-Fi card invented signal strengths and gave channel advice without data. Presence missed devices with several addresses. Quarter-hour prices were read as hours. Without a live price the card uses your fixed rate and says so.
- **Remote Site Devices**: The server marked devices of another site offline, because it cannot reach them itself, and mixed them up with devices here that have the same private address. The agent also reports the machine it runs on.
- **Advisor and Power Cut Simulator**: Devices that were never checked counted as offline, and guessed power figures looked measured. Guesses are marked now.
- **Split DNS Check**: Large sites that answer everyone differently were called split DNS, and a name that only your own DNS knows was not.
- **Subnet Planner**: A very large network could hang the server.
- **Ping on Windows**: "Destination host unreachable" counted as an answer, and times were misread on a Windows in another language.
- **Change Feed**: It showed old changes as recent ones.
- **Sound Alerts**: They only played for what the open page itself noticed, *Wallboard TV mode only* did nothing, and a volume of 0 was turned up.
- **3-2-1 Backup Check**: It called a backup good because it was switched on or a folder existed, and never found Google Drive. It reads what each backup recorded about its last run now, so your grade can drop after the update.
- **Restore Drill**: It looked for a database that Z9 does not make. It opens the map, the settings, the newest snapshot and every database that is there.
- **Replacement Forecast Was Always 0**: It read a place where nothing is saved. It uses the asset register now, and shows separately what has a price but no warranty date.
- **Flows With Several Triggers**: One trigger started the branches of all of them. Only its own branch runs now.
- **Triggers Lost During the Cooldown**: An outage that came while a flow was in its cooldown never started it. It runs after the cooldown if the outage is still there.
- **Flows Disappeared Without a Word**: The 26th flow pushed the oldest one out, and so did long lists of scripts, SSH keys and boot sequences. Saving is refused now, with the limit.
- **Values in Flow Blocks**: *Ping Check*, the HTTP blocks, Wake-on-LAN, SSH hosts and sounds did not fill in `{{node.ip}}` and the like. A text in a number field stopped the whole flow; now only that block fails.
- **Script Output in Flows**: `{{prev.output}}` held a one-line summary. It holds the output of the script or the answer of the web address now. **If a condition looks for *Exit 0* in the text, use `exit_code` instead.**
- **Open Tickets in Flows**: *Pull Open Tickets* only saw the tickets sent to a helpdesk, not those in Z9.
- **Sub-Flows and Approvals**: A flow went on although its sub-flow was still waiting for an approval.
- **PowerShell in the Console**: Progress bars showed up as errors, and letters such as *ä* came out wrong.
- **Sounds of Scheduled Flows**: They were never heard, because no page asked for them.
- **SNMP Traps**: A flow that failed stopped the other flows waiting for the same trap, and one flow could not wait for two kinds of trap.
- **3D Printer Card**: Pausing, stopping and starting a print said nothing when the printer refused. The card shows the reason now, and files over 11 MB are refused before the upload.
- **Confirmation Windows**: The buttons *Confirm* and *Cancel* were in English in every language.

## [5.26.1] — 2026-12-22

### Security
- **Google Drive Backup Left Its Zip Open to Others**: While an upload ran, the zip with the settings was in the shared temporary folder under a name that could be guessed. It is now in a folder that only the server's user can open.

### Fixed
- **Two Google Drive Backups in the Same Minute**: They used the same file, so a manual upload during a scheduled one could send a broken backup or fail.
- **Automations Missed the AI Settings After a Restart**: On a server started without the `DATA_DIR` variable, flows and schedules treated the AI as switched off until someone used the AI flow builder or opened its options. Docker, Helm and the Linux service were not affected.

## [5.26.0] — 2026-12-22

### Security
- **A Session Left Open Could Add Its Own Passkey**: Registering or removing a passkey and changing the Step-Up policy asked for no confirmation, so anyone at a signed-in browser could add a passkey and confirm everything with it. These steps now take the Admin PIN, a passkey or single sign-on. Until a PIN, single sign-on or passkey is set up, there is nothing to ask for.
- **Warranties, Runbooks and Ask My Network Showed Other Customers**: A role limited to some customers saw the warranties, runbooks and endpoints of all customers, and could change warranties outside its scope. It sees its own customers now, plus runbooks written for everyone.
- **Read-Only Users Could Save Warranty API Keys**: Saving the Dell, HP and Lenovo credentials did not need administrator rights.
- **Customer Portal**: A portal without a customer showed the endpoints of all customers, and a ticket could be sent without the portal password. A portal now needs a customer, a ticket needs the password, and 10 wrong passwords in 15 minutes close the portal to that caller. The password can go in the `X-Portal-Password` header, so it stays out of logs.
- **Gotify Token in the Address**: The mobile push sent the Gotify token as part of the web address, where proxies log it. It goes in a header now.
- **Search All, the MSP Dashboard and Billing Showed Other Customers**: A role limited to some customers saw the endpoints, tickets, warranties and invoices of all of them. It sees its own customers now.
- **Air-Gap Export Held Every Customer's Data**: The bundle has the whole map, all tickets and the audit log, and a role limited to some customers could download it. That role is refused now.
- **Billing File Name**: The month in the address of the CSV export went into the file name unchecked, so it could add its own response headers. Only a month such as *2026-12* is accepted.
- **Packet Capture, App Updates and the Private CA Ask First**: Starting a capture, updating apps on the endpoints and issuing certificates need the Admin PIN, a passkey or single sign-on.
- **App Updates and Captures Ignored the Role's Customers**: A role limited to some customers could update apps on the endpoints of all customers and change the schedule for all of them. It now reaches its own customers only.
- **Any Signed-In User Could Download the Command Keys**: The copy for a standby server holds the keys that sign commands to the endpoints, and every signed-in user could download it. It now needs an administrator who sees all customers, plus the Admin PIN, a passkey or single sign-on. A copy without a valid checksum is refused.
- **Golden Templates, Merges, Contracts and Session Recordings Ignored Roles**: They showed the endpoints of all customers to every role, and recordings could be read without the right to manage endpoints. Each role stays within its customers and rights now. The audit log names who merged, fixed or changed something.
- **AI Script Assistant**: Only a role that may run scripts can use it.

### Added & Changed
- **Golden Templates Check the Real State**: The check used fields that no endpoint reports. It now uses disk encryption, waiting updates, the USB block and the service list, says *not known* where an endpoint has not reported, and *Fix now* sends real, signed commands to the endpoints that are online. Templates can be edited and deleted.
- **Idle Machines Without Invented Savings**: The *FinOps* card showed euro amounts that nobody had measured. It now lists Proxmox machines that are off or idle, and servers whose average load over days was low.
- **Outage Cause & Flapping Devices**: The card claimed to mute and escalate alerts, which never happened. It now shows which offline device is the cause, what is cut off behind it and what keeps going up and down. All alerts are still sent.
- **Mesh Peers**: The list no longer calls a peer online or encrypted without knowing. It is in the *Sync* menu; its button never showed before.
- **Renewals and Patch Level on the MSP Dashboard**: The section with contract renewals, open tickets and the patch level never showed. It is there now, without the invented trend curve.
- **Copy for a Standby Server**: The failover card can download and load the copy. It also says plainly that nothing keeps two servers in step.
- **War Room Report**: A button on the war room card saves the post-mortem as Markdown or opens it for printing. Without an incident it says so, where it used to give a report about nothing.
- **Merged Endpoints Can Be Undone in the Page**: The merge window lists the earlier merges with *Undo*, which gives back exactly what was taken over.
- **Decoy Ports Card**: It says that agents cannot open decoy ports yet, and points to the canary that works.
- **Saved Boards**: Boards can be edited and deleted. The card says that no page shows them yet; the share link that led nowhere is gone.
- **Port-Exposure Drift Names the Ports**: The check told only how many devices had changed. It now lists each device with its newly open ports, and *Accept Baseline* takes them as the new normal. Ports are tried side by side, so a check takes seconds.
- **Warranty Lookup Says What It Found**: The date, that nothing was found, that API credentials are missing, or that the vendor did not answer.
- **Mobile Push Card**: It says that only the test message is sent this way for now, and where alerts are set up.
- **Texts in All 31 Languages**: The MDM, warranty and push cards, and the errors of the Step-Up, runbook and packet storm tools, had English texts in the code.
- **Search All Finds and Opens More**: Warranties are a group of their own. A click opens the endpoint, the customer, the runbook, the flow, the incident or the settings card itself.
- **Off-Hours Card Says What It Is**: It was called a scheduler and promised to switch devices off and on, but nothing ever did. It is a savings calculator now, and says that a flow with a schedule trigger does the switching. The electricity price comes from the settings.
- **Explain Log Asks Your AI Model**: The explanation of an endpoint's log entry never used the AI model from the settings. It does now, and shows which model answered; without a model, the built-in explanations stay.
- **Billing Without Backups**: The *Backup* column and its price are gone, because nothing tells Z9 which endpoints are backed up. It was always 0.
- **The Private CA Makes Real Certificates**: Until now it only kept a list; there was no key and no certificate behind it. It now creates a root certificate to install on your computers, and signs server certificates with it. The key of a certificate is downloaded once and not stored. A list from an older version has nothing to carry over: set the CA up again.
- **Packet Capture Runs on the Endpoint**: Until now a capture was only written down and never sent. It now runs as a signed command (tcpdump on Linux and macOS, pktmon on Windows) for up to a minute, and the window shows whether it worked and where the file is.
- **App Update Schedule Is Off Until You Turn It On**: It was on by default. If you never saved the card, switch *Run on schedule* on to keep it.
- **No More Invented Urgency on Apps**: The *high* and *med* badges on the app list were fixed texts with no vulnerability data behind them. They are gone.
- **Texts in All 31 Languages**: The private CA, packet capture, traceroute and subnet calculator were partly English only.

### Fixed
- **A Warranty Lookup Erased the Date**: A lookup that found nothing overwrote the warranty that was entered by hand. It stays now. For Dell, the support level comes from the contract that ends last.
- **The Weekly Warranty Refresh Never Ran**: It failed without a message for every endpoint. It works now, and the result also reaches the endpoint's own card.
- **Editing a Runbook Lost Fields**: A change that left out the secret, customer, device or tags cleared them.
- **One Storm Filled the Storm List**: Every reading over the limit added a new event. One storm is one event now. Approving the isolation is logged as an approval, because Z9 does not switch the port off by itself.
- **MDM Sync Stopped at the First Page**: Only the first page of devices was read from Intune and Workspace ONE. Devices removed there also stayed in Z9. Unknown encryption and sync times were shown as known.
- **Push Titles With Special Letters**: An ntfy message with letters such as *ł* or *日* in its title was not sent.
- **Cable Label QR Codes Behind HTTPS**: The codes pointed to `http://`. The page also has the right product name and a heading in your language.
- **Floor Plan Walls**: A wall with a loss of 0 dB became 3.5 dB, and a wall with an invalid position was saved.
- **Ask My Network and Portal Numbers**: Updates, disk encryption, antivirus and online state were read from fields that are not stored, so the answers were wrong. Devices without a known state counted as offline.
- **Search All Missed Whole Groups**: Runbooks, tickets, warranties, MDM devices, flows and incidents were looked up in files that nothing writes, so they were never found.
- **MSP Dashboard Showed Everything Offline**: Online state, antivirus and disk encryption were read from fields that are not stored. The numbers are real now, revoked endpoints are not counted, and a value nobody has reported shows as "—" instead of 0 or 100 %.
- **Links to a Device Did Nothing**: A click on a device in the search results, the insights, the operations and the infrastructure cards did not select it on the map.
- **Flow Builder Hid Integrations That Were Set Up**: The block list looked for files that do not exist. It reads the settings now, and the gear on a block opens the right settings card.
- **Billing Counted Wrong**: Linux workstations were billed as servers, and revoked endpoints were billed too.
- **Off-Hours Schedules Lost Fields**: Editing one cleared what was left out, and an empty list still claimed savings.
- **Air-Gap Bundles Failed Their Own Check**: A bundle saved in the browser was refused at import as changed. It also always said version 5.7.0, held no tickets, and sites with similar names overwrote each other.
- **Server Errors Showed in English**: In the cards that use the shared request helper, an error came in English even when a translation existed.
- **Technicians Were Locked Out of the File Manager**: The endpoint file manager and saving in the config editor checked for a permission that no role can have, so only Admins got in. They need *Scripting* now.
- **App Updates Went to Offline Endpoints**: They were queued and ran whenever the endpoint came back, also outside the maintenance window. *Update now* also switched the schedule on, and a maintenance window that cannot be read was saved.
- **WAN Traceroute**: Addresses of the provider's shared range (100.64.0.0/10) were shown as LAN, lost packets were not counted, IPv6 hops were missing, a failed run replaced the last good one, and a slow one lost all its hops.
- **Bufferbloat Had Two Lists**: Samples sent through the API were kept apart from the speed tests. They are one history now, and the old samples move over.
- **DNS Zone Export**: A device named *ns1* clashed with the name server of the zone, and the CSV export could hold a formula in the MAC column.
- **Google Cloud Service Accounts in Docker**: The image had no `openssl`, which signing in with a service account needs.
- **{n} Instead of a Number**: The page shell replaced the shared translation helper with one that did not fill in numbers and names, so some cards showed *{n}*.
- **Hidden Buttons Were Visible**: A button that should be hidden still showed, for example *Cancel* when nothing was being edited.
- **Values Outside the Allowed Range**: Numbers, dates, addresses and names in these tools were stored unchecked or changed without a word. They are refused with a message in your language.
- **Recorded Steps Got Lost**: Steps of a session recording that arrived at the same time overwrote each other.
- **Finnish Welcome Text**: It reads *Tervetuloa Z9 Control Centeriin*.

## [5.25.0] — 2026-12-22

### Security
- **The RMM Role Was Not Checked in Deep Control**: The file browser, registry and config editor, app store, USB guard, FileVault keys and the merging of endpoints looked up whether the role allows the action, and then ignored the answer. So a user with *settings:write* and a view-only RMM role could run all of it on the endpoints of the role's customers, and the lists there were open to every signed-in user. The role is checked now, also for the app catalog, reported USB events and probe results.
- **Deep Control Did Not Ask for a Confirmation**: Reading and writing files, the registry and config files, installing apps, changing the USB guard and showing a FileVault key went through without the Admin PIN, passkey or single sign-on that scripts, the terminal and the file manager ask for. They ask for it now, and the audit log shows who did it instead of always *admin*.
- **Deep Control Showed Other Customers' Endpoints**: A role limited to some customers saw the config changes, found devices, Mac status and app installs of all customers, and could install an app on, or roll back a config change of, an endpoint of another customer. All of it follows the role now, and the old and new values of a config change are shown only to roles that may run commands.
- **Read-Only Users Could Export the Settings With Every Password**: *Export Bundle* with secrets asked for a signed-in user, not for an administrator, so any Business Mode user could download all saved passwords, tokens and keys. The export without secrets was open to read-only users and guest links, and held the hash of the Admin PIN and the SNMP community names. Both exports now need an administrator (Admin PIN, API key or *settings:write*), and hashes and community names count as secrets. **Update if you use Business Mode or guest links. If someone else may have made an export, change the Admin PIN and the passwords saved in Z9, and do not share older export files.**
- **Scans and Router Syncs by a Plain Link**: *Check now* and the router sync also answered GET (`/api/quick-scan`, `/api/asus-sync`), and the check for write rights covers only POST. So a signed-in user with read rights could start them, and with *Require login* off any web page opened on the network could. They answer only POST now; scripts that used GET need to switch to POST with an API key.
- **One Probe Token Could Enroll Several Probes**: A one-time enrollment token was accepted more than once when several probes used it at the same moment. It lets exactly one in now.
- **Read-Only Users Could Change the Map Through the Site Agent Report**: `/api/v38/agent/report` took a report from any signed-in Business Mode user. It needs *map:write*, the Admin PIN or an API key now.
- **Read-Only Users Could See the Update Webhook**: The Watchtower / Portainer address, which is enough by itself to start an update, was shown to every signed-in user. Only administrators see it now.
- **Unlimited Guesses at Business Mode Passwords and 2FA Codes**: The Business Mode login had no limit, so passwords and 6-digit codes could be tried without end. After 5 tries an account now waits longer each time, as the Admin PIN does. Many PIN guesses sent at the same moment no longer get past that limit either.
- **Single Sign-On Did Not Check the Provider's Certificate**: Someone between Z9 and the sign-in provider could pose as it and sign in as an administrator. The certificate is checked now. **If your provider has a self-signed certificate**, sign in with the Admin PIN and turn off *Check the TLS certificate* on the OIDC / SSO card.
- **Single Sign-On Session in the Address**: The session was passed in the page address, where it could end up in proxy logs and the browser history. It is not any more. A sign-in can also only be finished in the browser that started it.
- **Single Sign-On Could Take Over the Built-In Admin**: A provider user named *admin* was signed in to the built-in account and replaced its groups. Only a user mapped to *Administrators* can use it now.
- **Administrator E-Mail Addresses Visible Before Sign-In**: The single sign-on settings, with the administrator addresses and group names, could be read without signing in. The sign-in page gets only what it needs.
- **2FA of Someone Else Could Be Turned Off**: The right to change settings was enough. It now takes the Admin PIN, an API key or *users:manage*.
- **2FA Skipped for Another Spelling of a Name**: MySQL and SQL Server take *änn* for *ann*, but Z9 looked for the 2FA of the name as typed, so the code was not asked.

### Added & Changed
- **One Hardware Page With One Device List**: *Routers & Modems* and *Switches & Wi-Fi APs* are now one page, **Settings → Hardware**, with one list for routers, modems, gateways, firewalls and switches. Each device is added once with its type, and its row shows what Z9 reads from it, how the last sync went, and *Sync*, *Edit*, *Pause* and *Remove*. Several devices of every type can be added. Devices saved before appear by themselves, and older versions can still read the settings. See the [manual page](docs/manual/network-devices.md).

### Fixed
- **Writing One Registry Value Emptied Its Key**: Writing a value to a registry key that already existed with the *Registry / Config* editor deleted **all other values and subkeys** of that key on the endpoint, and turned a number into text. Only the one value is changed now, and it keeps its type. **If you used the editor on Windows endpoints, check the keys you wrote to**: a rollback in Z9 cannot bring back what was deleted.
- **Rolling Back a Config Change Could Empty the File**: A change saved without the previous value was rolled back to nothing. Z9 refuses that now. A change is recorded, and marked as rolled back, only when the command was really sent.
- **An App Install With No Endpoint Selected Went to All**: An empty selection sent through the API installed on every endpoint. It is refused now. The message counts only the endpoints that got the command, and says why when none did.
- **USB Guard**: The 30-minute access never ended when it was given after 23:30, ports switched off with *Disable ALL* were not switched on again, and Macs were shown as blocked although nothing happened there; Z9 now says that macOS is not supported yet. The policy shown changes only when the command was sent.
- **Files in Deep Control Arrived Cut Off**: Downloads were accepted up to 10 MB and uploads up to 5 MB, but only about 23 KB and 17 KB fit through this window. Larger files are refused with a pointer to the file manager, which has no such limit.
- **Endpoint Changes Could Get Lost**: Deep Control saved the list of endpoints without waiting for check-ins that were being saved at the same moment, so one of the two could undo the other.
- **Blocklist Check Took No Answer for "Clean"**: A blocklist that did not answer, or refused to (Spamhaus does that to large public DNS servers), counted as clean or even as listed. It is shown as *No answer* now. SORBS, which shut down in 2024, is gone from the check.
- **Gateway Address Alarm**: The check for a changed gateway MAC address compared the way it was written, missed devices with several addresses, and could not be ended after a router was replaced. There is an *Accept the new address* button now.
- **SNMP Trap Receiver**: One bad packet stopped it, stopping and starting it quickly could end the new one, and another port was ignored while it ran. When the port is taken, Z9 now says so instead of trying again at every start.
- **Every Port Without a Link Counted as Unused for 30 Days**: The port check had no record of when a port went down. Z9 now remembers when it first saw that, so the list fills up from today, and ports that are down for a shorter time are counted separately.
- **Texts Only in English**: The messages of the blocklist, gateway, DHCP and trap checks and of the Deep Control window are now in all 31 languages.
- **Faster RMM Tab Loading**: Added an `mtime`/size-keyed in-memory read cache for `rmm_agents.json` (`_load_state_ro`) and `rmm_policies.json` (`lannoc_policies._load`), wrote `rmm_agents.json` in compact JSON, and split the RMM tab's initial load in `lannoc-rmm-console.js` into a fast 4-request core fetch (with stale-while-revalidate on repeat opens) while loading the 9 secondary sub-tab lists in the background.
- **Remote Desktop Privacy Toasts Blurred Behind Modal**: Raised `#v55-toast-wrap` from `z-index: 9998` to `10060` (above the `10020` blurred modal backdrop) and mounted it onto `document.fullscreenElement || document.body` so Privacy Curtain and RD toasts remain crisp in both windowed and fullscreen sessions.
- **Fullscreen Remote Desktop Support Chat Drawer Layout**: Removed the `max-height: 56vh` cap on `#v2516-rd-chat-list` and added `min-height: 0` flex sizing so the chat message log fills the full panel height in fullscreen instead of leaving the input bar floating mid-column.
- **RMM Read Cache Showed Changes That Were Never Saved**: The new read cache kept the caller's own data after a save and handed the cached data itself to its readers, so anything that changed either one afterwards showed up in every later read until the next save, although the file on disk never had it. The cache now holds only what is on disk, and readers get their own copy. The agent list is also faster: the policy cache looked up the full file path once per agent, which took longer than the cache saved.
- **Bundle Import Without a Safety Backup**: Importing a bundle replaces the map. The zip import's backup of the old map failed every time without a word, and the migration bundle (JSON) import never took one, so the old map was gone. Both back it up first now, and a failure is written to the server log.
- **Offsite Backup With No Folder Set**: *Sync now* with the folder target and an empty path wrote the archive, which holds the settings, into the folder Z9 runs from and reported success. It now says that a folder is needed.
- **Cloud Auto Never Ran**: *Cloud Auto: 24h / 7d* on the Topology Backups card was saved, but nothing read it, so no scheduled Google Drive backup was ever made. It now uploads on that schedule, tries again after an hour when an upload fails, and the card shows the last result. **If you had picked 24h or 7d, uploads to your Google Drive start after this update.**
- **Offsite Backup Skipped Encryption Without Saying So**: With *Encrypt* on and no passphrase, the offsite archive, which holds the settings, was written unencrypted. Z9 now refuses to save or run it that way, in all 31 languages. **If you use offsite backups with Encrypt on and never set a passphrase, set one: they stop until you do.**
- **Offsite Settings Undone by an Upload**: Offsite settings saved while an upload was running were overwritten when it ended. The upload now writes only its own status. The offsite settings file, which holds the passphrase and passwords, is also readable by its owner only, and a failed scheduled offsite sync is written to the server log.
- **Settings Texts That Load Late Stayed in English**: A few settings cards fill in English texts after the page has been translated, such as the priorities in the helpdesk card. The Settings page now translates those as well, and switches language without a reload where the language is picked in the setup wizard.
- **Offsite Backup Section Only in English**: The *Encrypted Offsite Backup* section, its messages and its refusals had no translations. They are now in all 31 languages, and the example of a network folder shows the right number of backslashes.
- **A Failed Scheduled Report Went Quiet**: When the mail server refused the password or the connection, or did not answer, the scheduled network report waited a whole day or week for its next try, and the card showed no error. It now tries again after an hour and shows the reason, and so does *Send now*.
- **Connecting a Report Mailbox Froze the Server**: Z9 waited for Google or Microsoft, up to 12 seconds, while it held the settings lock, so every other request that reads settings waited too. The mailbox sign-in also accepts only sign-ins that were started for a mailbox.
- **A Wrong Report Schedule Broke the Card**: The API saved any value as the report schedule or SMTP port, and one that was not a number made the *Automated Reports & Email* card fail from then on. Such values are refused, and a card that already has one opens again.
- **A Switch That Did Not Answer Showed "Synced"**: Syncing a MikroTik RouterOS, SwOS or HP Aruba switch that was off or had the wrong password showed a green *Synced* message, because the server answered "ok" and the page left out the errors. A sync where nothing answers now fails with the reason and does not touch the map, SNMP included, and *Sync all* lists the devices that did not answer.
- **Sync of a UniFi, OPNsense, pfSense, Omada or FRITZ!Box Router Showed Nonsense**: The sync itself worked, but its answer lacked what the page shows, so it read "synced (NaNs): undefined clients" and the map on screen did not update. It answers like an ASUS sync now, and the router card's status follows it.
- **The Router Brand Did Nothing**: The brand picked on the router card was never saved or read, so every router was treated as an ASUS. UniFi, TP-Link Omada, FRITZ!Box and OPNsense now work: *Test*, *Sync* and the scan use the chosen brand, the form explains which account each one needs, and live figures say that they are for ASUS routers only.
- **FRITZ!Box and Omada Sign-In**: The FRITZ!Box client used a sign-in that a FRITZ!Box does not accept and hid the error, so a sync could only find 0 clients. It now signs in the way FRITZ!Box asks for. A wrong password is an error for both, not an empty list.
- **Checking Domains and Certificates Froze the Server**: Z9 asked every tracked domain and server while it held the settings lock, so all other requests waited, for a minute or more when some did not answer. The check no longer holds it, and changes made to the list during a check are kept.
- **Importing a Bundle Without Secrets Emptied Device Passwords**: The import kept the saved password of a single device, but not those in a list, such as switches, Windows hosts and the new device list. Saved secrets now stay wherever the bundle has none.
- **Setup Wizard and Factory Reset Without a Backup**: Both replaced the map without keeping the old one. It is backed up first now, and can be restored from *Topology Backups*.
- **Saves Could Fail on Windows While Something Read the Same File**: Windows does not replace a file that is open, so saving the map or the settings failed now and then with "Access is denied", and a read at that moment could see the settings as empty. Both now wait a moment and try again.
- **A Flow Started by a Webhook Froze the Server**: The whole flow ran while Z9 held the settings lock, so a flow that waits or calls a slow service stopped every other request until it was done. It no longer does, and settings saved while the flow runs are kept.
- **Site Agent Added Devices Twice**: A remote site agent added a device again when the map knew it by another of its addresses, and its report could be lost, or undo a scan that ran at the same time.
- **Waking a Device by API Failed With Two Network Ports**: `/api/v1/devices/<id>/wol` used both MAC addresses as one and answered with an error. It wakes the device on each of them.
- **Probe Reports Undid Each Other**: Changes to the probe list made at the same moment, such as two reports or a revoked probe, could overwrite each other.
- **Incident Replay Clip Never Showed an Outage**: The clip always said that no outage was recorded, whatever had happened. It shows the latest events of the chosen hours now, under the name Z9 Control Center.
- **Device History Had Empty Rows**: Events such as a device going offline were listed without any text.
- **Enterprise Demo Replaced the Map Without a Backup**: Loading the enterprise demo backs up the current map first and waits for a running scan.
- **DNS Blocker Could Not Be Switched Off**: Choosing *None* had no effect when the blocker had been set up in the older Pi-hole / AdGuard card.
- **False "Public IP Changed"**: A failed IPv6 lookup was recorded as a changed public address.
- **Ansible Inventory Left Out Devices**: With three devices of the same name and the same last number in their address, one was missing.
- **Business Mode Refused Every Second Save**: After loading the map you could save it once. The next save was refused with "updated by another user", although nobody else had saved. Saving again works now, and a real conflict with another user is still refused.
- **Live Map Updates Stalled**: The live event stream never ended properly, so after 45 seconds the browser stopped hearing about maps saved by other users. It now reconnects, and learns about a save made in between.
- **An Older Browser Tab Hid a Saved Map From the Others**: A save from a tab opened before a scan set the map version back, so other browsers did not load the new map. The version only goes up now.
- **A Map Save Reported as Failed Although It Was Saved**: This happened when the automatic backup after it failed, for example on a full disk. A map with broken entries is now refused before anything is saved.
- **What's New Offered the Wrong Windows Download**: The *Windows installer* link could point to the RMM agent instead of Z9 Control Center.
- **Self-Update Without Its Safety Backup**: When the backup before an update failed, the update ran anyway without a word. It is not started now, and says why. Two requests at once no longer run two updates.
- **Speedtest Tracker Asked an Address Nobody Entered**: With no host saved, the card showed and tested a made-up address. The field is empty now, and *Test* asks for a host.
- **Only Settings Administrators Could Turn On 2FA**: Every Business Mode user can now protect their own account.
- **Network Engineers Were Locked Out of the Map Editor**: The page treated users with *map:write* as read-only, and users without any right as administrators, although the server refused what they tried.
- **Single Sign-On Failed With Built-In HTTPS**: Without a reverse proxy, Z9 gave the provider an `http://` return address although it was opened with HTTPS.
- **A Slow Database Stopped the Whole Server**: In Business Mode, Z9 held the settings lock while it asked the database who is signed in.
- **Sign-In Errors Only in English**: Wrong password, disabled account and the 2FA messages are now in all 31 languages. A database failure no longer shows the database server's address on the sign-in page.
- **A Missing or Wrong 2FA Code Was Logged as a Sign-In**: The audit log now says that it was refused.

## [5.24.1] — 2026-12-21

### Security
- **Customer-Limited Roles Reached Other Customers' Endpoints**: A role limited to some customers could run a script on another customer's endpoint through *Run on target* (`/api/v56/rmm-agent/dispatch-target`), because the customer check only looked at `agent_id`, not at `target_id` or the members of the asset group. The endpoint event log search and its live stream (`/api/v56/rmm-agent/events`) showed every customer's endpoints to such a role, and checked no RMM role at all. Both now keep to the role's customers, and the events need *View* (`rmm_view`).
- **Endpoint Actions Without a Role Check**: Seven endpoint actions checked no RMM role: *Live log tail*, *Registry*, *Isolate host*, *Deploy ransomware canary*, *Containers*, *Account actions* (reset the password of, unlock, enable or disable a local account, or accept the admin baseline) and the AI log explanation. So a view-only or support role could run them on the endpoints in its scope. Most of them send a signed script to the endpoint, and account actions asked for no step-up when step-up was not set up. They now need *Scripting* (`rmm_scripting`), and account actions need *Agent admin* (`rmm_agent_admin`), the same as revealing the BitLocker recovery key. The log, admin-drift, registry and security snapshots now refuse a role that does not exist, like the process snapshot does.

### Added & Changed
- **Feature Router Reaches the RMM and Smart-Home Routes**: Every `/api/v56/rmm-agent/*` route (agent list, endpoint operations, Remote Desktop, terminal and file manager sessions, enrollment, installers, agent check-in, step-up and dispatch) and the IKEA DIRIGERA, Philips Hue, Homey and Home Assistant routes now live in their feature modules, with the same sign-in, role and step-up checks as before. 674 routes from 80 modules are served this way. Six Remote Desktop handlers and one Home Assistant handler that could never run were removed.

### Fixed
- **RMM Permission Messages in Every Language**: When RMM refused an action for the caller's role (not signed in, no RMM role, an unknown user group, a missing permission, or a customer outside the group), the message was English in every language, and the first one still said "Unlock LAN NOC". The refusals now carry an `error_key` with the group and permission as `error_params`, so the RMM screens show them in all 31 languages, and they say Z9 Control Center (`rmm_permission_error()` in `lannoc_rmm_agent.py`). The same goes for "Remote Desktop on a Mac needs the native agent v5.13.1" and "This app cannot be removed", which also still said LAN NOC.
- **Identify Host Refusals in Every Language**: *Identify Host* (LED blink) on a Windows or macOS endpoint, an unknown agent or an endpoint without remote execution answered in English only. These refusals now carry an `error_key`, so they show in all 31 languages.
- **Agent API Saved a Sunday Window Without Being Asked**: `/api/v56/rmm-agent/maintenance-windows/save` turned a missing or misspelled `days` list into Sunday 02:00–05:00, and hours that were not numbers into 02–05, and saved the window without a word. It now refuses those with 400. Hours that are left out still default to 02–05, as before. No screen uses this API.
- **Italian Showed Garbled Letters and Icons**: Since v5.15.0 the Italian language pack was saved double-encoded, so about 1,240 of its lines showed `Ã¨` for *è*, `â€º` for *›*, `Â°` for *°* and `ðŸ“¡`-style text instead of icons. About 260 of its entries are looked up by their English text with an icon, and those never matched, so their Italian translation never showed. The pack is repaired, no other pack was affected, and a test now checks every pack for it.

## [5.24.0] — 2026-12-21

### Security
- **One Webhook Call Could Hang the Server**: Six handlers loaded the topology while they held the settings lock, and loading the topology takes that lock too, so the request hung and so did every later request that needed settings. One of them is the public flow webhook (`/api/v41/flows/webhook/<id>`), which answers without sign-in, so a single POST with any secret stopped the server until it was restarted. The others were ARP Guard *Approve baseline*, Config Drift *Check* and *Approve*, and saving or deleting a riser link. The settings lock is now re-entrant.
- **Business Mode Admin Had the Password "admin"**: The first Business Mode migration created the `admin` account with the password `admin` and nothing asked anyone to change it, so anyone who could reach the server could sign in as a full administrator. The first admin now gets a random password, shown once after the migration and never stored in clear. An existing `admin` account that still has `admin` can no longer sign in with it: the Users & Security Groups card shows a warning, and someone with the Admin PIN sets a new password there. `admin` is refused as the admin account's new password.
- **DNS Pushes Need Confirmation and Leave Other Records Alone**: *Push Changes* asks before it changes live DNS, and the server refuses a push without that confirmation. Zones are pushed with DNSControl's `NO_PURGE`, so records at the provider that Z9 does not list are kept; the new *Full sync* option per zone deletes them instead (`lannoc_dns_control.py`, `lannoc-dns-control.js`).
- **DNS Credentials Stay Put**: Saving a provider again with the masked values no longer stores `********` as the key, extra fields can no longer override the provider `TYPE` in `creds.json`, and the credential files are created private (0600). Reading the DNS page no longer rewrites `creds.json`.
- **Let's Encrypt Terms Are Accepted by the Admin**: Saving an ACME certificate now needs the admin to tick *I accept the Let's Encrypt Subscriber Agreement*; Z9 no longer passes `--accept-tos` on its own.
- **DNS and ACME Runs Are Audited**: Pushes and certificate runs are written to the SHA-256 compliance audit chain. The audit call pointed at a function that does not exist, so nothing was logged before.

### Added & Changed
- **One VPN Peer Lookup**: The WireGuard & Tailscale VPN Overlay card, the VPN Mesh card, the map's VPN sync and the VPN inventory now find peers through one module with one rule for "online", so they agree on which peers are up.
- **Every Maintenance Window in One Store**: The Ops Advisor's **Planned Maintenance Windows** card (Settings → Alerts, Backups & Reports) and the RMM agent's weekly windows now live in the same store as the NOC card and the RMM calendar. Their windows are moved in once at startup with their IDs. A window can now target a device or room **by name**. Automation flows, config drift, the status pages and the agent schedule all read the one store.
- **Enterprise Ops Hub in Every Language**: The Ask My Network, Runbook Wiki and Packet Storm & Exposure tabs, their tab buttons and the Audit tab's *Ask / Wiki / Storm* button were English-only; all their texts now come from the 31 language packs, and the phase numbers are gone from the titles. A failed search, wiki save or delete, exposure audit or isolation approval now shows its error instead of doing nothing.
- **One Time-Travel View**: Tools → Topology Time-Travel and the RMM hub's Time-Machine tab now open the same view, which compares any two of: the live map, snapshots captured by hand and Git topology backup commits. It shows devices added and removed, IP and room changes, devices that went offline or came online, and links added and removed. Git backups carry no online status, so the view says so instead of an empty list. Both stores are kept as they are; the four routes moved to the feature router (`modules/map/lannoc_time_travel.py`). The view's texts, which were partly English-only and carried phase numbers, now come from all 31 language packs.
- **Runbook Card Incidents in the Incident Log**: The Incident Timeline & Runbooks card on Audit kept its own incident list in the settings. Its incidents now live in the Incident Timeline & Post-Mortem Log: the card lists the log's incidents that are not closed, and its add and resolve buttons write to the log. Incidents saved by an older version are moved over once at startup, with their IDs, times and notes. The runbook editor's placeholder and save messages are translated too.
- **One Roadmap**: `docs/ROADMAP.md` replaces the old phase roadmap: only the work still open, grouped by module, with what already exists noted on items that are partly built. The warranty lookup item was dropped, as it was built already.
- **One Tailscale Key for Both VPN Cards**: The WireGuard & Tailscale VPN Overlay card on Stats and the Tailscale / Headscale / NetBird VPN Mesh settings now share one Tailscale API key and tailnet; saving on either card updates both. A key saved on the overlay card by an older version is moved over once at startup (not when VPN Mesh is set up for Headscale or NetBird, which have no Tailscale key slot).
- **Feature Manual**: `docs/manual/` holds one page per feature (maintenance windows, incident log, NetFlow, VPN, omni-search, TrueNAS apps): where it is, what it does, where its data is kept, and its limits, as groundwork for a manual on z9.fi.
- **One Set of Maintenance Windows**: The NOC **Maintenance Windows / Mute Schedules** card and the RMM **Maintenance Windows & Alert Silencing Calendar** now edit the same windows. The calendar gains a **Map device** scope (IP, device ID or CIDR) and windows on local time; windows saved by the old NOC card are converted automatically and keep working the same. An RMM window scoped to **All Endpoints** now also mutes map device alerts while it runs.
- **Close All Resolved Incidents at Once**: The Incident Timeline & Post-Mortem Log on the Audit tab has a **Close resolved** button that closes every resolved incident in one go. Closed incidents keep their root-cause and fix notes; tick **Show closed** to see them again, and **Reopen** brings one back.
- **One Docker Socket Helper**: Container discovery and the Docker start/stop/restart actions now share one Unix-socket helper instead of two copies.
- **DNS Zones & ACME DNS-01 Certificates (`dns_zones` module)**: Manage DNS zones for Cloudflare, Hetzner, AWS Route 53, DigitalOcean, Porkbun, PowerDNS, BIND / RFC 2136, Azure DNS, Google Cloud DNS, Linode / Akamai, OVH and any other DNSControl provider from *Settings → Security*, preview the diff, push, and issue Let's Encrypt certificates over DNS-01 with lego using the same credentials. Needs `dnscontrol` and `lego` installed on the server. Not yet tested against real providers.
- **Certificate Auto-Renew**: Certificates issued here are checked every 12 hours and renewed with `lego renew --days N` when they expire within the chosen window. Issued names are added to the TLS Radar.
- **Record Editor**: SRV records have priority, weight and port fields, CAA records a tag picker, and providers can be edited with their secrets kept. All texts and server errors are translated in all 31 languages.
- **Files Named by What They Do**: The last phase-numbered files were renamed: `rmm/lannoc-rmm-fleet-ops.js` (was `-ops25`), `rmm/lannoc-rmm-msp-hub.js` (was `-phase27`) and `rmm/lannoc-rmm-enterprise.js` (was `-phase29`). `-phase28` was split into `core/lannoc-modules.js` (deployment profiles and module switches) and `rmm/lannoc-rmm-noc-pro.js` (Isolate Host, change timeline, auto-assign rules, probes, Quick Jobs). Ten test files lost their phase or version numbers too, and the `window.LanNocPhase27/28/30` globals are now `LanNocMspHub`, `LanNocNocPro` and `LanNocCveLaps`.
- **Modules in Their Folders**: The admin PIN and session-token code (`AuthManager`) moved from `automation/lannoc_ops.py` to `core/lannoc_auth.py` (the old import still works), and `lannoc_noc_pro.py` moved from `automation/` to `rmm/`. File headers say Z9 Control Center instead of LAN NOC and drop old phase and version tags.
- **Demo Data in `modules/demo/`**: `demo-topology.json` moved to `modules/demo/demo-topology.json` (served as `/modules/demo/demo-topology.json`), so future interactive feature demos have one place to live. Docker, the `.deb`/`.rpm` packages and the Windows build ship the whole folder, and CI now checks every file in `demo/` for real network addresses. The demo map uses the same `192.168.50.0/24` addresses as the sample `topology.json` instead of everyday home ranges.
- **All Modules Under `modules/`**: The seven feature folders (`core`, `map`, `iot`, `integrations`, `automation`, `security`, `rmm`) moved into `modules/`, so the repository root only holds the server entrypoint, the web pages, `lang/`, `svg/` and project files. Browser scripts are now served from `/modules/<area>/…`; agent downloads are unchanged because they go through their API routes. Docker and the Linux packages copy the whole `modules/` folder, CI checks `modules/*/*.py` and `*.js`, and a test fails if a module folder shows up at the root again. The README's project layout table was rewritten to match (it still described the old flat layout and linked the Python agents at the root).
- **One Config Backup Store**: Device configs pulled by the NOC backups, pasted in the Settings snapshot panel and sent to the MSP config backup API now go into one store (`config_backups/<device>/`), so every view shows the same history and diffs. Old snapshots from `config_backups.json` and the MSP state file are moved in on first use; the old file is kept as `config_backups.json.migrated` and the MSP entries are flagged, not deleted. Old MSP snapshot ids still work in the API. Snapshots are no longer trimmed to the last 20 (panel) or 25 (MSP); like the NOC backups, all are kept. Git backup still pushes `switch-configs.json`, now with every device.
- **Feature Router**: New `modules/core/lannoc_router.py`. A feature lists its API routes in a `ROUTES` table with the module switch they belong to, and the router answers them after the existing login and permission gates. 483 routes from 68 feature modules are served this way so far; the rest move in later releases. A switch closes its routes (403 with a translated "module is turned off" message) only once every card that calls them also hides with it; today that is DNS Zones, so switching it off closes its API too, not only its card. The other switches are recorded in the route tables and their APIs stay open, as before, so cards that stay on screen with a switch off keep working.
- **One WAN Speedtest Store**: The RMM speedtest radar, the Stats speedtest card and map overlay, and the ISP speedtest button with Speedtest Tracker sync now share one history (`wan_speedtest.json`). Old samples from `isp-speed.json` (kept as `isp-speed.json.migrated`) and the `v42SpeedHistory` setting (left in place) are moved in once, and the history is kept in time order across the old time formats, so an older imported sample never shows as the latest reading.
- **Grab-Bag Files Split by Feature**: The nine large mixed files (`lannoc_core_features`, `lannoc_ops_features`, `lannoc_ops`, `lannoc_telemetry`, `lannoc_visibility`, `lannoc_services`, `lannoc_noc_features`, `lannoc_msp`, `lannoc_rmm_features`) are split into 55 single-feature modules. The old files re-export every name, so existing imports keep working.
- **Chat in Fullscreen Remote Desktop**: The fullscreen bar has a Chat button with an unread count, and the chat opens as a panel on the right of the remote screen. Before, the chat could only be reached by leaving fullscreen. Keys typed and text pasted in the chat stay in the chat and do not reach the remote computer.
- **One NetFlow Collector**: The Infra top-talkers card, the Stats flow matrix and the RMM top-talkers card each had their own NetFlow collector, and all three opened UDP 2055, so only one of them got the router's export. One collector (`modules/map/lannoc_netflow.py`, NetFlow 2055 and sFlow 6343) now feeds all three, each card shows the same flows in its own layout, and starting or stopping it on any card does it for all. Flows are saved to `netflow_talkers.json` (already used by the RMM card, so its saved flows carry over) and survive a restart. Packets that are not NetFlow v5 are counted but no longer show up as a made-up flow to "collector". The nine NetFlow routes moved to the feature router.
- **Safety Net for Moving Code**: `tests/test_inventory.py` fails if a route disappears (all 976 are recorded in `tests/route_inventory.txt`), if a page loads a script that is missing or not served, or if an import of a project module no longer resolves, including imports inside functions that normal test runs never reach.
- **Modularity Guide**: `docs/MODULE-LAYOUT.md` has a new section on keeping features modular: one feature per file that lines up with a module switch, no grab-bag files, switched-off modules really off, shared helpers instead of copies, and how to split the remaining grab bags. A translated `moduleDisabled` message was added for switched-off routes.

### Fixed
- **A Git Backup Push Could Undo Other Settings**: *Push now* and the auto-push after a topology save read all settings, ran the push (which can take several seconds), then wrote that whole copy back, so anything saved meanwhile (another card, a new Git token, the branch) was silently undone. A push now saves back only its own result: status, error, last commit and history. A failed push also keeps its error now; before, the button's error was never saved and the card could not show why the last push failed.
- **AI-Built Automations With a Schedule Never Ran**: *Build flow with AI* let the model write the schedule as it liked, and models often used a `schedule` field or a 6-field cron with seconds (`0 0 7 * * *`). The scheduler reads only `cron` with 5 fields, so the flow saved fine and never fired. The model is now told the format, its answer is corrected (seconds and year dropped, `?` read as `*`), and when it cannot be used the time is taken from the prompt ("at 7", "7:30pm", "klo 6.15"). The built-in builder used without a model also takes the time from the prompt instead of always 08:00. Flows already saved with a `schedule` field or a 6-field cron now run.
- **Flow Schedules With Ranges, Lists or Day Names Never Fired**: The scheduler understood only `*`, `*/n` and single numbers, so `0 8 * * 1-5`, `0,30 * * * *` or `0 9 * * MON` never matched. Ranges, lists, steps on ranges, and day and month names now work, and `7` is Sunday as well as `0`. `*/n` in the day and month fields now counts from 1 as in standard cron.
- **AI Build Got Times Wrong or Lost the Schedule**: The model was shown an example schedule that looked like a real request, and a 9b model copied it with the hour shifted: "weekdays at 18:30" became `30 17 * * 1-5`. It is now told the standard cron format, that times are local 24-hour times as written, and never to convert time zones, and when the prompt states a time that time is used. A model answer that was not valid JSON was quietly replaced by the built-in builder but still showed the model's name; it now shows `fallback_invalid_answer`. The built-in builder did not see "on weekdays at 18:30" as a schedule and made a *device offline* trigger instead; it now reads stated times, weekdays, weekends, day names (English and Finnish), monthly, weekly, hourly and every N minutes. New manual page: [Flow schedules and AI Build](docs/manual/flow-schedules-and-ai-build.md).
- **AI Answers Ignored the Language Asked For**: The executive summary, incident report, diff/CVE explainer and flow builder asked the model for the screen's language and then added the rule for the language saved in the display settings, which the model followed: a Finnish summary came back in English. They now use the same rule as the Copilot chat: a fixed *AI Response Language* in Settings wins, and on *Auto (Match UI Language)* the screen's current language does, then the saved one. The "write in" line and the language rule always name the same language.
- **Business Mode Card Texts**: "Default:" after a migration and "No group" in the user list were English in every language.
- **Welcome Badge Showed a Placeholder**: In English, the first-run wizard's badge showed `__PROT_WELCOME___0__`, left over from the Z9 Control Center rename. It reads "WELCOME TO Z9 Control Center" again.
- **WireGuard Peers Always Online on the Map**: The map's VPN sync and the VPN inventory marked every WireGuard peer online, with or without a handshake. A peer is now online only after a handshake in the last 210 seconds, as on the overlay card.
- **Tailscale Online Status Differed Between Cards**: The overlay card counted a peer as online when it was seen in the last 5 minutes, the VPN Mesh card when it was connected to Tailscale's control server. Both now use the control-server connection.
- **Planned Maintenance Windows Muted Nothing**: The Ops Advisor card said its windows suppress outage webhooks and keep the time out of SLA uptime, but no code read either setting. Its windows now mute the device's outage alerts. SLA uptime still counts maintenance time, and the card now says so. Errors when adding or deleting a window are shown instead of being swallowed.
- **Config Drift Ignored Window Times**: A maintenance window hid a device's config drift whether it had started or ended, so one old window hid it for good. Drift is now only marked suppressed while a window is running.
- **Ask My Network Promised Local AI**: The search said turning on Local Ollama AI would let it understand other languages, but it never uses Local AI. It now says it understands English keywords only and lists them. The examples it offered did not work as written either: "offline switches" found every offline device, and the placeholder's "...or >5 critical patches" meant *and*, counting every update, not only critical ones. The new examples all work.
- **Packet Storm Isolation Said It Isolated the Port**: *Approve Port Isolation* only records the approval in the audit log; Z9 does not shut the switch port. The button is now *Approve isolation*, the approved state reads "Approved (shut the port on the switch)", and the card says so. It also says that storm events appear only when switch counters are sent to `POST /api/v60/packet-storm/evaluate`, as Z9 does not poll switches for them yet.
- **NetFlow Cards Claimed Formats They Don't Decode**: The Stats traffic matrix was titled "NetFlow / sFlow / IPFIX" and its hint promised NetFlow v9, IPFIX and sFlow, but the collector decodes only NetFlow v5. The card is now "NetFlow v5 Traffic Matrix" and says the other formats are not decoded yet; the Audit Network Intelligence card's flow box says the same, and that card's remaining English-only labels now come from all 31 language packs. The matrix's STOPPED badge was English in 29 of the 31 packs and is now translated. Decoding v9, IPFIX and sFlow is in the new `docs/ROADMAP.md`.
- **NOC Card Wiped RMM Maintenance Windows**: Both cards saved to the same file in different formats, and any save from the NOC card stripped the RMM windows' scope and schedule, so a weekly patch window silently stopped muting alerts.
- **Omni-Search Missed the DNS Zones Card**: Searching for a setting found a card only if every word typed was written on it, so "dns zone module" did not find the Domain & DNS Zones card. Cards can now carry extra search words (the DNS Zones card answers to module, domain, records, acme, certificate and more), and a search of three or more words still finds a card that misses one of them, ranked lower.
- **Outage Incidents Stayed Open After the Outage**: An outage that the incident log grouped while it was still going on stayed **Open** for good. It now resolves itself once the outage has been over for 30 minutes, unless someone set its status by hand.
- **Deleted Outage Incidents Came Back**: Deleting an auto-grouped outage incident only lasted until the next refresh, when the same outage was grouped again. Deleted ones now stay deleted.
- **TrueNAS SCALE Apps Card Fits Its Box**: The apps table on the Stats tab spilled out of its card, and the Ports column broke inside every entry. Each app is now one compact row: the name (shortened with the full name on hover), the version, the state and an Open link to the app's web UI. Its ports sit underneath as small chips that wrap, shown as `30027 → 80/tcp`. A port bound on both IPv4 and IPv6 is listed once instead of twice.
- **NetFlow Collector Starts Again After a Restart**: The Infra card saved its on/off switch, but nothing started the collector again when the server restarted, so the card said on while nothing was listening.
- **RMM NetFlow Lost All Flows Past 500**: The RMM top-talkers list was emptied completely once it held more than 500 flows. It now keeps up to 1,000 and drops the least recently seen.
- **Support Chat Window Shows the Z9 Icon**: On Windows endpoints the live support chat window appeared in the taskbar as PowerShell, with the PowerShell icon. It now has its own taskbar entry with the agent's icon. This needs the next agent build.
- **Config Drift Alerts for Devices With Dots in Their ID**: Scheduled config backups saved the file under one folder name and looked for it under another when the device id held a dot (an IP address as the id, for example), so no hash was recorded and drift alerts never fired. Both now use the same folder rule.
- **Config Backups in the Same Second**: A second backup of a device within the same second overwrote the first; it is now kept as its own snapshot.
- **Secret References Now Resolve**: API tokens and passwords written as `${ENV:...}`, `${VAULT:...}`, `${BW:...}` or `${OP:...}` in the settings for helpdesk ticketing, IT Glue, CMDB sync, Jira Service Management Assets and the UniFi Wi-Fi scan were sent to the service as the literal text, because the resolver they called never existed. They now resolve with the providers and prefix rule set under Settings → Secrets. The AI copilot, reverse-proxy route import and federated site polling, which only understood `${ENV:...}`, now use the same resolver. They follow the prefix rule too: an `${ENV:...}` key whose variable does not start with the allowed prefix (`LANNOC_` by default) no longer resolves until the variable is renamed or the prefix is changed. A reference that cannot be resolved is logged with the reason, never the value.
- **Switch-Port Actions in the Change Log**: Port labels and VLANs set from the switch-port panel are written to the Change-Request / ITIL log again, with the switch as the device and a snapshot of the map.
- **AI Note in Post-Mortems**: Asking for the AI root-cause note in a post-mortem always produced "Ollama unavailable". It now asks the configured AI copilot, and says why when the copilot is off or unreachable.
- **Guest Wi-Fi Errors Get an Answer**: When building the HTML or PDF poster, or reading the guest Wi-Fi settings, failed, the server closed the connection without a reply. These three routes now answer 500 with the error, like the other routes.
- **Messages Show in Fleet Ops, MSP Hub, NOC Tools and Enterprise Screens**: These four screens called a toast function that does not exist, so their success and error messages never appeared.
- **DNS and CVE/LAPS Cards Show Up in Settings**: Both cards looked for settings containers that do not exist, so they never appeared. They now sit in *Settings → Security* and follow the language switch (`lannoc-dns-control.js`, `lannoc-cve-laps.js`).
- **Error Messages Show on the DNS and CVE/LAPS Cards**: Their toast helper called a function that does not exist, so errors were silent.
- **Shared Helpers Kept**: `lannoc-shell.js` replaced `window.LanMapCore` and dropped `toast`, `safeHttpUrl`, `copyText` and `ensureSettingsCard` from it. It now adds its helpers instead, so link checks in the CVE and security feeds work again.
- **Zone Import Keeps Names Relative**: Importing a BIND zone with full names (`www.example.com.`) made labels that doubled the domain on push. `$ORIGIN`, `$TTL`, either TTL/class order, continuation lines, quoted TXT parts, SRV and CAA are now read correctly, and names outside the zone are skipped.
- **Preview and Push Use What Is on Screen**: Unsaved edits are saved before a preview or push, and an unknown zone is refused.

## [5.23.1] — 2026-12-21

### Changed
- **Modular Directory Layout (`core/`, `map/`, `iot/`, `integrations/`, `automation/`, `security/`, `rmm/`, `svg/`)**: Sorted all 113 backend (`.py`) and frontend (`.js`) program modules out of the repository root into 7 top-level module folders matching Z9 Control Center's main menu architecture (alongside `lang/`), and moved the Z9 SVG brand assets (`z9-logo.svg`, `z9-favicon.svg`, `z9-wordmark.svg`) into `svg/`. Only `serve_map.py`, HTML/PWA/CSS/icon assets, synthetic sample data, and top-level configs remain at root.
- **Packaging, CI & Test Bootstrap**: Updated `serve_map.py` (`MODULE_DIRS` import bootstrap, dynamic `STATIC_ASSET_ALLOWLIST` for module `.js` and `svg/*.svg`, cache-buster regex, and `rmm/` agent paths), HTML script/icon tags, `manifest.json`, `sw.js`, `Dockerfile`, Linux `.deb`/`.rpm` scripts, Windows PyInstaller `packaging/windows/build.ps1`, GitHub Actions CI, and `tests/_paths.py`.
- **Module Layout Guide & Repo Cleanup**: Added `docs/MODULE-LAYOUT.md` documenting where new modules and assets belong, purged unused root `public-ip-history.json`, and added runtime history files to `.gitignore`.

### Fixed
- **macOS Agent Local Icon Serving**: Added `lannoc-icon.png` to `STATIC_ASSET_ALLOWLIST` in `serve_map.py` and bundled it in Docker and Linux `.deb`/`.rpm` packages so air-gapped macOS agent installs fetch the icon locally from the server instead of falling back to GitHub.

## [5.23.0] — 2026-12-21

### Added & Changed
- **WebRTC Remote Desktop in the Agent**: The Rust agent now answers a WebRTC offer and streams H.264 over a direct WebRTC video track (`rd_webrtc.rs`, built with the default `rd-webrtc` feature). It reports `rd-webrtc` in its features, and the console only tries WebRTC with such agents. It still needs the *Remote Desktop: WebRTC* setting to be on, and falls back to the normal connection when no direct connection is made. Not yet tested on a real endpoint.
- **Your Patch Rules Come First**: User patch rules are now checked before the built-in *Auto-Approve Security & Critical Updates* and *Hold Feature Updates* rules, which act as a fallback. The ▲ / ▼ buttons in Patch Policies set the order (first match wins) (`lannoc_enterprise_ops.py`, `lannoc-rmm-phase29.js`).
- **Descriptive File Names**: Phase-numbered files were renamed after what they do (`lannoc_cve_laps.py`, `lannoc-cve-laps.js`, `tests/test_rd_webrtc.py`, `tests/test_cve_laps_ed25519.py`).
- **Releases Named Z9 Control Center**: The release workflows created GitHub releases titled "LAN NOC <tag>" with auto-generated notes. They now take the title and text from `release-notes/<tag>.md` when it exists, and otherwise use "Z9 Control Center <tag>". The test workflow, the feature list and the agent's package description use the Z9 name too. The installer file name and the WinGet ID stay as they are, so existing installs keep updating.
- **Language Packs Moved to `lang/`**: The 31 `lannoc-i18n-*.js` packs now live in a `lang/` folder and are served from `/lang/`. The pages, the server's file allowlist, CI, the tests and the Docker, `.deb`, `.rpm` and Windows packaging were updated with them. `lannoc-i18n.js` itself stays in the root.

### Fixed
- **WebRTC Peer No Longer Crashes Before Connecting**: The agent's WebRTC peer used the blocking HTTP client inside its async runtime, which panics, so every session fell back to the normal connection. The signaling requests now run outside it (`rd_webrtc.rs`).
- **No Frames Dropped on the WebRTC Stream**: The encoder handed over only the newest frame and dropped the ones in between, which breaks an H.264 stream made of delta frames. Every frame is now sent in order, and if one ever has to be dropped the encoder restarts from a keyframe (`video_enc.rs`, `win_rd.rs`, `mac_rd.rs`).
- **The Agent Uses the Full WebRTC Offer**: The offer copied into the input event is cut at 16 KB; the agent now reads the complete one from the signaling poll.
- **New Patch Rules Stay Above the Built-In Ones**: After a manual reorder, a newly added rule landed below the built-in rules, and editing a rule moved it to the bottom. New rules now go above the built-in rules and edited rules keep their place.
- **Empty Session Dropdown Hidden in Remote Desktop**: The Windows session picker showed as an empty *Session* dropdown on every endpoint, because the toolbar style overrode its `hidden` flag. It now only shows when the endpoint has two or more signed-in sessions (`lannoc-rmm-console.js`).
- **WebRTC Setting Text Updated**: The *Remote Desktop: WebRTC* card no longer says that no agent can answer, in all 31 languages.

## [5.22.1] — 2026-12-21

### Added & Changed
- **Remote Desktop Frame Rate**: The Remote Desktop toolbar has an FPS picker (10, 30 or 60). With a hardware H.264 / VP8 / VP9 encoder the agent sends up to the chosen rate; with dirty tiles it sends up to 15 frames a second while the screen changes. The status pill shows the measured rate.
- **WebRTC Signaling (Groundwork, Off by Default)**: The server can pass WebRTC offers, answers and ICE candidates for a Remote Desktop session. A new *Remote Desktop: WebRTC* card in *Settings → MSP & RMM* turns it on, and explains that the browser then contacts STUN servers (Cloudflare and Google unless you set your own), which see its public IP address. While it is off the server refuses signaling, so no STUN server is contacted. No agent answers WebRTC yet, so sessions still use the normal connection.

### Fixed
- **Remote Desktop Video Stays Clean**: The agent sent H.264 / VP8 delta frames, but the server keeps only the newest frame for the console, so frames between two polls were lost and the picture broke up until the next keyframe. Every video chunk is a keyframe again (`win_rd.rs`, `mac_rd.rs`).
- **WebRTC Signal Polls Reject Bad Input Cleanly**: A non-numeric `since_ice` value crashed the request; it is now read as 0.
- **Custom Probes Raise Tickets**: A custom SNMP, TCP or HTTP probe that stayed past its Warning or Critical threshold for its sustained minutes only changed colour. It now opens one PSA ticket (grouped, with SLA), moves it from warning to critical when it gets worse, and closes it when the probe is OK again or deleted (`lannoc_noc_pro.py`).
- **A Probe With No Answer Counts as Critical**: A TCP port that refused the connection, a URL that did not answer or an SNMP device that stayed silent was skipped, so a dead service never alerted. It now counts as critical and shows "no answer".
- **Probe Form Sets Type and Thresholds**: The Add Probe form could only make SNMP probes with the default 80 / 95 thresholds. It now has the probe type (SNMP OID, TCP port, HTTP(S) URL), above / below, the Warning and Critical values and the SNMP community (`lannoc-rmm-phase28.js`).
- **Patch Cache Marked "Not Active Yet"**: The LAN Probe Patch Cache count in Patch Policies is saved only, and now says so (`lannoc-rmm-phase29.js`).
- **31-Language i18n Parity**: The 20 new strings are translated in all 31 packs, and the frame rate in the Remote Desktop status pill is translated too.

## [5.22.0] — 2026-12-21

### Security
- **Passkey / YubiKey Step-Up Now Verifies Signatures**: Registering a passkey or YubiKey now reads its public key from the attestation and stores it, after checking the one-time challenge, the page's origin, the RP ID hash and user presence. Step-Up checks every assertion's signature against that key, along with a one-time challenge, the origin, the RP ID of the address in use and a sign count that has to move forward. Supported keys: ES256 (YubiKeys and most passkeys), EdDSA and RS256 (Windows Hello), all verified in pure Python (`lannoc_webauthn.py`, `lannoc_rmm_features.py`, `lannoc_rmm_routes.py`, `serve_map.py`).
- **No More Made-Up Credentials at Enrollment**: Without HTTPS, enrollment used to save a random credential ID with no key behind it. It now says that passkeys need HTTPS (or localhost) and saves nothing (`lannoc-msp.js`).
- **Ed25519 Signature Can No Longer Be Stripped**: Once a Rust agent has pinned the server's Ed25519 key, commands, updates and uninstall orders without an Ed25519 signature are refused. Before, an envelope with the signature removed fell back to HMAC alone, so the asymmetric signature added no protection (`agent-rust/src/security.rs`). The server also refuses to replace an unreadable `rmm_ed25519_key.json` with a new key, which would have locked out every pinned agent (`lannoc_ed25519.py`).
- **LAPS Passwords Kept Out of the Command History**: The rotation script carried the new password in plain text, and the RMM console's recent commands, the API answer and `rmm_agents_state.json` showed it to anyone without Step-Up. Command lists now show `********` in its place, and the stored script is reduced to that copy once the agent has run it (`lannoc_rmm_agent.py`, `lannoc_phase30.py`).

### Added & Changed
- **Passkey in the Step-Up Prompt**: When a passkey or YubiKey is registered for the address in use, the Step-Up prompt offers it: leave the PIN empty and touch the key. With no Admin PIN or SSO set up, the key alone confirms Step-Up, and a registered key now turns Step-Up on (`lannoc-rmm-console.js`, `serve_map.py`).
- **LAPS Rotate and Reveal Ask for Step-Up**: Their buttons called a Step-Up prompt the console never exposed, so they failed with "Fresh Step-Up verification is required". They now use the same prompt as the rest of the RMM console (`lannoc-rmm-console.js`, `lannoc-phase30.js`).
- **Remote Desktop Drop Opens the File Manager for Larger Files**: Two drop handlers sat on the Remote Desktop screen, so every drop ran both: a small file was uploaded twice, and a large one opened the file manager next to a "too big" error. One handler now does it all: files up to 12 KB go straight to the remote Desktop, and larger files (up to 25 MB), or more than 5 at once, open the file manager with the files picked on this computer's side and the remote user's Desktop chosen as the destination, as before 5.21.0 (`lannoc-rmm-console.js`).
- **Passkeys Registered Before 5.22.0**: They have no stored public key, so the Settings card marks them "remove and register again" and Step-Up does not offer them.
- **Honest Step-Up Settings Card**: The passkey switch is live. The note that the action list, the Admin PIN and SSO switches and the SSO fields are saved only now sits next to those settings, and the card's toasts and server errors are translated.

### Fixed
- **LAPS Escrow Waits for the Endpoint**: A new password used to replace the escrowed one as soon as the command was queued, so an offline endpoint or a wrong account name left the escrow holding a password the machine never got. The new password is now held apart and only replaces the escrowed one after the endpoint ran the change without error. A failed rotation keeps the old password and shows "Last rotation did not run on the endpoint"; Reveal shows both passwords while a rotation is still in flight (`lannoc_phase30.py`, `lannoc-phase30.js`).
- **Patch Auto-Approval Installs Only What It Approved**: It approved single updates but then ran `Get-WindowsUpdate -AcceptAll` / `apt-get upgrade -y`, installing everything pending, and it read an update list that agents never send. It now reads the agent's real update scan and installs only the approved updates through the console's own installer, which also skips blocked updates. A policy's delay window counts from when Z9 first saw the update (`lannoc_enterprise_ops.py`).
- **Automatic Patch Installs Are Opt-In**: The built-in "Auto-Approve Security & Critical Updates" policy is on by default, so 5.21.0 began installing updates on every online endpoint every 15 minutes without anyone choosing that. The scheduler now installs only after an admin ticks **Install approved updates automatically** in Patch Policies; **Evaluate Now** still runs on demand (`lannoc_enterprise_ops.py`, `serve_map.py`, `lannoc-rmm-phase29.js`).
- **ComStore Asks Before Installing Everywhere**: **Queue** now installs on every online endpoint at once, so it asks for confirmation first (`lannoc-rmm-phase29.js`).
- **Remote Desktop Drop No Longer Breaks Files Over 17 KB**: A dropped file travelled inside one signed script, which the server cut off at 24,000 characters, so anything over about 17 KB arrived broken while the console reported success and promised 16 MB. Only files up to 12 KB now go that way (larger ones open the file manager, see above), and the server refuses over-long scripts with an error instead of cutting them off (`lannoc-rmm-console.js`, `lannoc_rmm_agent.py`).
- **31-Language i18n Parity**: The 22 new strings are translated in all 31 packs, and the file-drop size text is corrected in every language.

## [5.21.0] — 2026-12-20

### Added (Phase 30 — Wave 1)
- **Activated Save-Only Stubs (`30.1`)**:
  - **ComStore Real Install Dispatch**: Dispatches signed OS-appropriate `winget` / `apt` / `brew` or component script commands to online endpoints (`lannoc_comstore_scale.py`).
  - **WebAuthn / YubiKey Step-Up Verification**: Added `/api/v56/rmm-agent/step-up/passkey-start` and `/passkey-verify` with single-use challenge consumption, `rpIdHash` check, User-Presence flag, and monotonic `signCount` anti-clone guard (`lannoc_rmm_features.py`, `serve_map.py`, `lannoc-msp.js`).
  - **Scheduled Network Config Compliance & Enterprise Patch Auto-Approval**: Wired into the background scheduler plus on-demand `POST /api/v82/patch-enterprise/evaluate-now` and `/api/v82/config-compliance/run-scheduled` (`lannoc_enterprise_ops.py`).
  - **Periodic Custom SNMP OID / TCP / HTTP Polling**: Zero-dependency BER-encoded SNMPv2c `GetRequest` + TCP/HTTP latency prober feeding `evaluate_sustained_probe()` every 60s plus a **Poll Now** button (`lannoc_noc_pro.py`, `lannoc-rmm-phase28.js`).
- **Asymmetric Ed25519 RMM Command & Update Signing (`30.2`)**: Pure-Python RFC 8032 Ed25519 signing (`lannoc_ed25519.py`) paired with `ed25519-dalek` strict verification in `agent-rust` (`security.rs`, `main.rs`) with server public key pinned at enrollment/check-in and `HMAC-SHA256` fallback for older agents.
- **Automated CVE & Software Vulnerability Scanner (`30.3`)**: Offline CVE advisory matcher cross-referencing installed RMM software with severity/CVSS scoring and 1-click **Patch App** (`lannoc_phase30.py`, `lannoc-phase30.js`).
- **Multi-Monitor Switcher & RD Drag-and-Drop File Drop (`30.4`)**: Live multi-monitor thumbnail strip at the bottom of the Remote Desktop viewer with `Ctrl+Alt+1..9` hotkeys plus drag-and-drop file upload (up to 16 MB) directly onto the RD canvas (`lannoc-rmm-console.js`).
- **Zero-Trust Break-Glass Ephemeral Local Admin — Built-In LAPS (`30.5`)**: Automated & on-demand Windows `Administrator` / Linux `root` password rotation with authenticated encrypted escrow (`0600`), redacted status view, Step-Up-Auth-gated reveal, and SHA-256 compliance audit logging (`lannoc_phase30.py`, `lannoc-phase30.js`).
- **31-Language i18n Parity**: Native translations added across all 31 `lannoc-i18n-*.js` packs for all 38 new Phase 30 UI keys (`0` missing keys, `0` English copies).

### Fixed
- **Windows Live Support Chat Popup (`25.16`)**: Fixed two root causes in `agent-rust/src/win_rd.rs` where `DETACHED_NO_WIN` (`0x0800_0008`) caused WinForms `ShowDialog()` to exit silently and `"$chatUrl?session_id=..."` expanded to an invalid URI in PowerShell. Switched to `CREATE_NO_WINDOW` (`0x0800_0000`) + `-STA` + `-EncodedCommand`, fixed `$($chatUrl)?session_id=$($sid)` polling, reset `RD_CHAT_SPAWNED` on close, resolved the active username instead of `COMPUTERNAME$`, and updated titles to Z9 Control Center.
- **Windows Tray Icon Live Reload After Upgrade**: Included the `.ico` file's `LastWriteTimeUtc` and byte length in the tray helper's cache key (`agent-rust/src/main.rs`) so the running tray swaps immediately to the Z9 icon on upgrade without requiring a logout or reboot.
- **`z9.fi` Landing Page**: Dropped unnecessary `"OS"` suffix from the `3` Native Rust Agents KPI tile (`docs/index.html`).

## [5.20.5] — 2026-12-20

### Added & Changed
- **Context-Aware Help for Phase 25–29**: the **?** button now covers every Phase 25–29 RMM sub-tab and Customization Settings, in all 31 languages (`lannoc-infra.js`).
- **Sub-Flow Depth Limit**: nested sub-flow calls stop at depth 5, and cycles (A → B → A) are blocked; the flow editor shows the limit (`lannoc_automation.py`).

### Fixed
- **Policy Folders Reach Endpoints (`27.1`)**: inheritance resolved correctly, but nothing read the result. Watched and ignored services from an endpoint's folder chain now join its effective service watch list (`lannoc_rmm_services.py`), so a stopped service from the folder raises the usual watched-service alert. The Policy Tree tab now says that alert thresholds, the patch schedule and the tray name are only saved for now.
- **Auto-Assign Rules Matched Nothing (`28.3`)**: rule conditions read `last_telemetry`, `role` and `installed_software`, keys that agent records do not have, so an *OS contains "Server"* rule never matched a Windows Server. They now read the OS version, `device_role` and the software inventory. The rule's **watched services** were computed and dropped; they are now added to the endpoint's watch list (`lannoc_noc_pro.py`).
- **Custom Fields as Script Variables (`27.5`)**: `{{asset.<key>}}` and `{{customer.<key>}}` were never filled in. Scripts sent to an endpoint now get its own and its customer's field values. When a **secret** field is used, command lists show the script as typed, not the value. The Custom Fields tab gained a **Set a field value** form (there was no way to enter one in the console), and the secret type is labelled *Secret (hidden in the console)*: values are hidden in the console but stored unencrypted.
- **Alert-to-Ticket Dedup Was Never Fed (`27.6`)**: only the API endpoint created deduplicated tickets. Script alerts, `rmm_create_ticket`, S.M.A.R.T. disk warnings, FIM drift, ransomware canary trips, log-rule matches and tray support requests now open or group into one PSA ticket per endpoint and alert, with SLA due dates from the alert's severity. Clearing a script alert closes its ticket.
- **Empty Invoices (`27.2`)**: generating an invoice for a customer with no active contract and no unbilled time (or a typo in the Customer ID) created a 0.00 draft. It is now refused with a translated error.
- **About Card Credits Never Translated**: `translateElementsByTextMap` rebuilt each About row on every pass, so the translation landed on a discarded element. Six credit descriptions that had no entry are now translated in all 30 packs.
- **Hard-Coded Strings**: the *Enter a Customer ID first* toast, the S.M.A.R.T. and log-rule alert titles and the PSA ticket titles now use translation keys in all 31 languages.

### Security
- **Sample `topology.json` Replaced**: the tracked sample map held a real home network. It is now the same fictional map as `demo-topology.json`, moved to `192.168.50.0/24` for the CI check. Earlier versions remain in the Git history.

## [5.20.4] — 2026-12-20

### Fixed
- **Auto-Isolation Reason i18n**: Added `reason_key` (`v84IsoCanaryReason`) and `reason_params` to `record_canary_trip()` in `lannoc_security_ops.py` and rendered isolation reasons via `tf()` in `lannoc-rmm-phase28.js`.
- **Built-In Log Explanation i18n**: Added `explanation_key` and `explanation_params` to all 6 deterministic heuristic branches of `explain_log_entry_ai()` in `lannoc_rmm_fleet.py` and rendered them with `tf()` in `lannoc-rmm-ops25.js` (leaving Ollama model output untouched).
- **Event Log Levels & Docker State Labels**: Mapped raw Windows/Linux log levels (`Error`, `Critical`, `Warning`, `Information`, `Debug`) and Docker/Podman container states (`Running`, `Exited`, `Restarting`, `Paused`, `Created`, `Dead`) to translated labels in `lannoc-rmm-ops25.js`, displaying free-text Docker status lines (such as `Up 3 hours`) alongside the translated state pill.
- **Translatable Server API Errors**: Added `_send_error()` in `serve_map.py` with optional `error_key` / `error_params`, updated console `api()` and `fetchJson()` helpers to prefer `error_key`, and converted common Step-Up PIN, portal token, agent dispatch, Policy Folder, and PSA validation errors across all 31 language packs. *(Outbound e-mail, webhook, and push notification text remains English because there is no per-recipient language setting.)*
- **Honest "Not Active Yet" Labels**: Marked the **Hardware Passkey / YubiKey (WebAuthn)** step-up checkbox (`lannoc-msp.js`, disabled while preserving stored credentials) and the **PostgreSQL / Pool Size** controls (`lannoc-rmm-phase29.js`) with the existing `v83NotActiveShort` and `v83NotActiveYet` hints.

## [5.20.3] — 2026-12-20

### Fixed
- **Executive Scorecard & v82 Overview Crash (`29.5`)**: `compute_executive_scorecard` ran `float()` on the agent's ISO-8601 `last_seen`, so `/api/v82/overview`, `/api/v82/scorecard` and the printable HTML export dropped the connection as soon as one endpoint was enrolled. It now reads `last_seen_ts` / parses ISO timestamps (`lannoc_enterprise_ops.py`).
- **Live Log Tail, Container Fleet & Registry Browser Never Filled (`25.11`, `25.14`, `27.4`)**: their agent scripts read `server_url` from one hard-coded config path, but agents store the address as `server`, so results never reached the server (Windows still printed `OK:n`). They now post through the injected **RMM Scripting SDK** (`Invoke-RmmCallback` / `_lannoc_cb`, which gained an optional callback path): every agent's config location, the certificate pin, UTF-8, and **curl on macOS** (a stock Mac has no working `python3`). Linux journal output is no longer passed as one command-line argument (128 KiB limit), Linux/macOS container lists send Docker/Podman's own JSON (`store_container_snapshot` maps the field names and merges `docker stats` CPU/memory), and a failed callback now fails the command instead of reporting success.
- **Registry Editor Hives (`27.4`)**: `HKU`, `HKCR` and `HKCC` used PowerShell drives that do not exist by default; every hive now uses `Registry::HKEY_*` provider paths. **Set value** no longer runs `New-Item -Force` on an existing key, which recreated it and wiped its other values.
- **Quick Jobs Stuck on "Running" (`28.5`)**: the dispatched command id was read from the wrong field (`command_id` instead of `command.cmd_id`), and nothing ever updated a target. The Live Status Matrix now follows each command to **succeeded** / **failed** (with exit code) from the RMM command history (`lannoc_noc_pro.py`, `get_command_statuses`).
- **Ransomware Canary Detection (`28.2`)**: deploying a canary only wrote the tripwire file; nothing ever checked it. Deployed canaries are now checked every 5 minutes on online endpoints by a signed, read-only script (`report_canary` SDK callback); a deleted, renamed or modified canary records a canary event and raises a **critical** endpoint alert (`lannoc_security_ops.py`). Automatic isolation stays manual until Isolate Host allows the agent's own server address.
- **Translated Alerts & Hard-Coded Strings**: canary, FIM drift and support-request alerts now carry a translation key with parameters next to their English text (kept for e-mail, webhooks and the API), so the console shows them in the viewer's language. Alert severities, the Phase 25–29 screens (TLS radar, log tail, container fleet, registry editor, PSA, portal, custom fields, connectors, rules, probes, Quick Jobs, tenancy, scale) and the printable Executive Scorecard are translated in all 31 languages. Nine packs also had older strings (Wake-on-LAN MAC prompt, SSH key mount guide, script name, UPS load, flow columns) left in English; those are translated now too.
- **`z9.fi` Accuracy**: the site said commands were Ed25519-signed (they are HMAC-SHA256; Ed25519 is only used by the SSH key vault), told Docker users to open port 8080 (it is 8765), and claimed "zero inbound ports" for the whole setup (endpoints need none; the server needs one HTTPS port the agents can reach). Claims the code does not back were removed: e-mail-to-ticket, quotes, RD timers and RD session recording, SAML and passkey step-up, Microsoft 365 / EDR sync, lazy-loaded bundles (~650 KB), LAN patch caches, probe relays, the PostgreSQL pool and "1,000+ endpoints", plus the comparison rows that could not be checked. Added a mobile menu, share previews, the MIT license and the Docker Hub / Helm links.
- **Not Wired Up Yet (5.20.0 entry overstated these)**: the Microsoft 365 / Entra ID and EDR connectors, ComStore *Install* (records a queued deployment that nothing runs), Enterprise Patch Approval Policies, LAN Probe Patch Caches, Distributed Probe Relays, the PostgreSQL pool size, Custom SNMP OID probes, RD session recording, lazy-loaded frontend bundles, passkey / YubiKey step-up (only the credential ID is stored, nothing verifies it) and SAML 2.0 currently only save their settings; the console now says so next to most of them. Network config compliance runs on demand, not on a schedule.

### Security
- **Tech Companion no longer runs inside the RMM agent**: the agent service (LocalSystem / root) used to start the loopback file bridge on `127.0.0.1:17945`, which let any local user, or a web page on a private-LAN or `.local`/`.lan`/`.internal` address, read and write any file as SYSTEM / root. The bridge now runs only as the technician (`lannoc-agent companion`) and refuses to start as root or `NT AUTHORITY\SYSTEM`.
- **Stricter companion request checks**: requests need an `Origin` header and a loopback `Host` header (stops DNS rebinding); private addresses are parsed as real IPs (`10.attacker.example` no longer passes); the new `--allow-origin` flag, set by the installers to the Control Center that served them, limits the companion to that one origin. The installers no longer skip the install when an agent is present, and the Linux/macOS one refuses to run as root.

## [5.20.2] — 2026-12-20

### Fixed
- **Phase 28/29 GUI Visibility & Settings Hub Refresh**: Fixed `z9-modules-card` (Deployment Profiles) and `z9-phase29-card` (Enterprise NOC, ComStore & Scalability) so they register cleanly with `window._refreshSettingsHub()` and re-render after PIN sign-in, and wired the Phase 28 **Rules, Probes & Quick Jobs** tab into **RMM → Policies & PSA**.
- **Sign-In Modal Z9 Logo**: Replaced the legacy triangle SVG on the Sign-In Required modal (`lannoc-business.js`) with the dead-level **Z9** radar ring logo.
- **i18n Polish**: Updated German compound nouns to concise **`Z9CC-*`** prefixes (`lannoc-i18n-de.js`) and normalized `lan-noc-grafana-dashboard.json` in `lannoc-i18n-nl.js`.
- **`z9.fi` Website & Screenshots**: Regenerated all 5 showcase screenshots with the new **Z9 CC** branding, moved `docker pull` to Quick Start, added the GitHub warning disclaimer & *"A feature is missing?"* FAQ, and clarified BYO Ollama / LLM.

## [5.20.1] — 2026-12-20

### Added & Changed
- **Dedicated Settings → Customization & Modules Category**: Grouped Deployment Profiles, Top-Bar/Sidebar Visibility, Default Home View, Campus/Collapsible Sidebar, Customize Stats & Audit Cards, Custom Drag-and-Drop Dashboard Builder (moved out of Stats), Company White-Label Branding, and Translation/String Overrides under one modular **Customization & Modules** category across all 31 languages.
- **Branding Polish**: Renamed **Ollama NOC Copilot** → **Ollama Z9 Copilot** across all 31 language packs, HTML, JS, and Python.
- **Expanded `https://z9.fi/` Website**: Added **"Your Server. Your Data."** hero & security messaging, dedicated **€0 Forever / Zero Licensing Fees** pricing section, modular scaling tiers (`Home Lite` → `SMB IT` → `Enterprise MSP`), filterable 12-card feature matrix, comparison table vs. Syncro/Datto/N-central, 18-vendor integrations grid, copy-to-clipboard commands, and FAQ.

## [5.20.0] — 2026-12-20

### Added — Phases 27, 28 & 29 Complete: Full MSP Parity, Modular Profiles, Ransomware Isolation, ComStore & Enterprise Scale
- **Phase 27 — Full Syncro MSP Parity (`27.1`–`27.7`)**:
  - Hierarchical Policy Folders & Inheritance Engine (`lannoc_policies.py`) with automatic patching/services/tray/FIM inheritance.
  - Full PSA Core (`lannoc_psa_ext.py`): Email-to-Ticket threading, billable/non-billable Ticket & RD Timers, Recurring Contracts, Quotes/Invoices + accounting hooks, Custom Fields & Typed Script Variables, and Alert Deduplication / Auto-Close / SLA Escalations.
  - Branded Customer Self-Service Portal, Silent Background Tools & Live Remote Registry Editor, and Microsoft 365 / Entra ID + EDR (Defender, Bitdefender, SentinelOne, Huntress) connectors (`lannoc_reg_portal.py`, `lannoc-rmm-phase27.js`).
- **Phase 28 — Modular Profiles, Ransomware Isolation & Deep NOC (`28.1`–`28.6`)**:
  - Deployment Profile Presets (**Home Lite** / **SMB IT** / **Enterprise MSP**) & per-module feature flags (`lannoc_modules.py`).
  - Ransomware Canary Detection & Automatic Network Isolation (**Isolate Host** via Windows Firewall / `iptables` / `pf`, `lannoc_security_ops.py`).
  - Rule-Based Auto-Assignment, Custom SNMP OID & Sustained-Duration Probes, Ad-Hoc Quick Jobs with Offline Queueing & Live Status Matrix (`lannoc_noc_pro.py`), and Device Audit Timeline ("What Changed?" diff history, `lannoc-rmm-phase28.js`).
- **Phase 29 — Enterprise NOC, ComStore & Scalability (`29.1`–`29.8`)**:
  - 5 No-Code Endpoint Automation Flow Builder blocks (*Check Disk Free %*, *Clear Temp & Cache*, *Restart OS Service*, *Endpoint Branch*, *Open Remediation Ticket*) in `lannoc-automation.js` & `lannoc_comstore_scale.py`.
  - Multi-Tier Tenancy (`SO → Customer → Site`) & Co-Managed IT Scoped RBAC, Enterprise Patch Approval Policies & LAN Probe Patch Caching, Scheduled Network Config Compliance & Drift Alerts, and Executive Health Scorecards with printable HTML export (`lannoc_enterprise_ops.py`).
  - Built-In ComStore & Policy-Driven Software Catalog, Immutable SHA-256 Compliance Audit Chain (NIS2 / ISO 27001), Optional RD Session Recording, Lazy-Loaded Frontend Bundles (`LanMapLazy`), and PostgreSQL Horizontal Scalability + Distributed LAN Probe Relays (`lannoc_comstore_scale.py`, `lannoc-rmm-phase29.js`).
- **Z9 Control Center Branding & Favicon Polish**:
  - Fixed topbar Z9 logo & SVG/ICO serving in Docker and `serve_map.py`, shortened topbar text to **Z9 CC** with `Z9 Control Center` hover tooltip, added multi-size `favicon.ico` + SVG favicon links across all pages, bumped PWA cache in `sw.js`, and completed full 31-language rebrand across all UI, JS, Python, and i18n packs (`159 / 159` passing tests).

## [5.19.0] — 2026-12-20

### Added — Z9 Control Center Rebrand (`z9.fi`) & Phase 25 Wave 2 Complete (`25.7`–`25.17`, `26.1`–`26.3`)
- **Z9 Control Center Brand & Official `z9.fi` Website (`26.1`–`26.3`)**: Introduced the dead-level geometric **Z9** Nordic Radar Ring logo (`z9-logo.svg`, `z9-favicon.svg`, `z9-wordmark.svg`, multi-res DIB+PNG `lannoc-agent.ico`, 512×512 `lannoc-icon.png`), 3 new built-in dark themes (**Z9 Nordic Midnight**, **Z9 Graphite & Ice**, **Z9 Fjord Slate**), in-app/installer/README rebrand, and the official **`https://z9.fi/`** GitHub Pages website (all Docker/WinGet/service/config names preserved for seamless upgrades).
- **White-Label Themeable Windows Tray Popup & Live Web Designer (`25.7`)**: Interactive palette, logo, color, toggle, and custom-link designer in RMM Settings with live preview and automatic Windows agent registry/WinForms sync.
- **RD Privacy Curtain & Input Lock + WTS Multi-Session Picker (`25.8`)**: Blank remote monitor + `BlockInput` keyboard/mouse lock (with guaranteed auto-restore on disconnect) and Windows Terminal/RDS multi-session switcher right in the Remote Desktop toolbar.
- **Maintenance Windows & Alert Silencing Calendar (`25.9`)**: Recurring and one-off maintenance windows scoped to All, Customer, Site, Asset Group, or Endpoint, automatically silencing alerts and surfacing banners on public Status Pages.
- **Canary / Patch-Ring Rollouts (`25.10`)**: Roll updates to a Pilot group first, evaluate Pilot health (stopped watched services, failed installs, crash events) over a configurable soak window, and auto-promote or halt Production rollout.
- **Live Event Viewer & `journalctl` Log Tailer + Ollama AI Explain (`25.11`)**: Live-tail Windows Event Logs (`System`/`Application`/`Security`), Linux `journalctl`, and macOS logs inside the endpoint Activity tab with 1-click **Explain with AI (Ollama)** (plus offline heuristic fallback).
- **Local Admin / `sudo` Drift & Account Security Radar (`25.12`)**: Real-time privileged account drift alerts on heartbeat plus Step-Up-PIN-gated **Unlock / Disable / Reset Password / Accept Baseline** controls in the endpoint Security tab.
- **Internal & External TLS Certificate Expiry Radar (`25.13`)**: Auto-probes HTTPS/LDAPS/Proxmox/iDRAC/custom targets with 30/14/7-day expiry alerts and a 1-click certificate chain inspector.
- **Unified Docker / Podman Fleet View (`25.14`)**: Cross-host searchable container inventory with restart-loop detection and 1-click **Logs / Restart / Pull & Update**.
- **Zero-PowerShell Windows Software & Event Collectors (`25.15`)**: Pure Win32 Registry (`HKLM` + `WOW6432Node` + loaded `HKU`) software collector and native `OpenEventLogW`/`ReadEventLogW` reader in `agent-rust/src/win_native.rs`.
- **Technician ↔ End-User Live Support Chat (`25.16`)**: Collapsible live chat drawer inside the Remote Desktop modal paired with native Windows WinForms and macOS `osascript` popups on the endpoint.
- **Scheduled WAN Speedtest, Bufferbloat & ISP SLA Tracker (`25.17`)**: Pure-stdlib throughput, idle/loaded latency, jitter, and Bufferbloat (`A+`–`F`) tracker with contracted ISP SLA compliance and SVG trend chart.
- **31-Language i18n Parity & Synthetic Test Suite**: All 152 new UI keys natively translated across all 31 language packs (`0` missing, `0` English copies) with **138 / 138** passing automated tests.

## [5.18.0] — 2026-12-20

### Added
- **1-Click Map ↔ RMM Cross-Navigation (`25.1`)**: Added a **Show on Map** button in the RMM endpoint header (plus clickable **LAN map device →** link in Details) and hoisted the **LAN NOC RMM Agent** card + **Show in RMM** button to the top of the LAN Map Device Inspector with full `linked_topology_node_id`, IP/`source_ip`, MAC, and hostname matching.
- **Pure-Stdlib RFC 6455 WebSocket Transport for Remote Desktop & Web Terminal (`25.2`)**: Added `lannoc_ws.py` and WebSocket endpoints `/api/v56/rmm-agent/rd/ws` + `/api/v56/rmm-agent/pty/ws` with live `· WS` status indicators and automatic HTTP long-poll fallback.
- **Services, Daemons & Scheduled Tasks Manager + Custom Watchlists & Flow Triggers (`25.3`)**: Added `lannoc_rmm_services.py` and a dedicated **Services** endpoint sub-tab with live service scanning (Windows Services + Scheduled Tasks, Linux `systemd` units + timers, macOS `launchd`), 1-click Start/Restart/Stop, per-endpoint & Asset Group **Watched / Ignored Services** editor, and `service_down` Flow Builder triggers.
- **macOS `.app` Bundle Packaging (`25.4`)**: `install-mac.sh` now packages the macOS agent inside `/Library/Application Support/LAN-NOC/LAN NOC Agent.app` with `Info.plist`, `lannoc.icns` (LAN NOC logo in System Settings → Privacy & Security), `codesign --force --deep`, LaunchServices registration, and `/usr/local/bin/lannoc-agent` symlink.
- **FileZilla-Style Dual-Pane File Manager (`25.5`)**: Added Quick Places & Drives bar (`Desktop`, `Documents`, `Downloads`, `This PC` + live drives), `..` parent folder row, sortable columns (**Filename**, **Filesize**, **Filetype**, **Last modified**), and file/directory/total-size summary footers.
- **LAN NOC Tech Companion Helper & Dual-Mode Agent Bridge (`25.6`)**: Added `agent-rust/src/companion.rs` (loopback-only `127.0.0.1:17945` with private-LAN-only CORS) running both inside the normal RMM Agent and as a standalone non-enrolled per-user Tech Companion (`companion-install.ps1`/`.sh`, auto-detecting existing agents without duplicating) to unlock full local `This PC` drive browsing in File Manager even over plain HTTP.

### Fixed
- **macOS Screen Recording Auto-Open & TCC Uninstall Cleanup**: `mac_rd.rs` now opens **System Settings → Privacy & Security → Screen Recording** automatically when screen permission is missing, uninstall resets `com.stsfin.lannoc-agent` TCC entries, and `rust-agent-release.yml` enforces `codesign --verify --strict` in CI.
- **SSE Live Event Route**: Fixed `/api/v56/rmm-agent/events` SSE handler being shadowed by the JSON event query route.
- **31-Language i18n Parity**: Added native translations for all new Phase 25.1–25.6 UI strings across all 31 language packs (0 missing keys, 0 English copies).

## [5.17.1] — 2026-12-19

### Fixed
- **macOS Intel (`x86_64`) & Apple Silicon (`aarch64`) Ad-Hoc Code Signing for TCC**: Added `codesign --force --sign - --identifier com.stsfin.lannoc-agent` to `rust-agent-release.yml` so cross-compiled macOS `x86_64` binaries are no longer unsigned (which caused macOS Ventura+ TCC to ignore **Screen Recording** and **Accessibility** toggles), and added startup + `osascript` consent logging to `/tmp/lannoc-rd.log` in `mac_rd.rs`.
- **Windows Terminal (`wt.exe`) Popup on Remote Desktop**: Switched `CreateProcessAsUserW` and `CreateProcessW` in `agent-rust/src/win_rd.rs` from `CREATE_NO_WINDOW` to `DETACHED_PROCESS` + `STARTF_USESHOWWINDOW` / `SW_HIDE`, preventing Windows 11 / Server 2025 from spawning a blank Windows Terminal window during Remote Desktop sessions.
- **RD Drag-and-Drop Auto-Desktop Navigation**: Dragging files onto the Remote Desktop canvas now opens File Manager directly at the active user's `Desktop` folder (`C:\Users\<user>\Desktop`, `/Users/<user>/Desktop`, or `/home/<user>/Desktop`) with automatic fallback to drive roots if unavailable.
- **Native Rust `fs-helper` on macOS & Linux**: `lannoc_file_relay.py` now launches the compiled `/usr/local/bin/lannoc-agent fs-helper` directly on macOS and Linux Rust agents instead of spawning `python3` (avoiding macOS Xcode stub issues), falling back to Python only for legacy agents.

## [5.17.0] — 2026-12-19

### Added
- **OS-Native Hardware H.264 & VP9 Remote Desktop Streaming**: Native Rust agent video encoder (`agent-rust/src/video_enc.rs`) using Windows Media Foundation H.264, macOS VideoToolbox H.264, and Linux VAAPI/VP9 with automatic WebCodecs browser negotiation, 64×64 dirty-tile JPEG fallback, live codec badge, Fit/1:1 zoom, Linux desktop capture, clipboard toggle, drag-and-drop file transfer (pre-populating File Manager), and reboot/stale overlay with in-place auto-reconnect.
- **Windows Safe Mode with Networking**: Automatic `SafeBoot\Network\LANNOCAgent` registration in `install.ps1` and on every Windows agent startup/update (`win_native.rs`), Safe Mode detection via `GetSystemMetrics(SM_CLEANBOOT)`, `POST /api/v56/rmm-agent/ops/safe-mode`, live **Safe Mode** indicator pill, and 1-click **Return to Normal Mode** action.
- **Native Win32 Agent Telemetry (`win_native.rs`)**: Replaced slow PowerShell polling on Windows with native Win32 SMBIOS hardware collection, `NetUserEnum` + WTS user/session listing, and SCM stopped auto-service checks, plus `HKU` per-user software inventory.
- **Windows ARM64 Rust Agent (`windows-aarch64`)**: Added `aarch64-pc-windows-msvc` release build target to `rust-agent-release.yml` alongside Linux, macOS, and Windows x86_64.
- **Dedicated Endpoint S.M.A.R.T. & Security (FIM) Tabs**:
  - **S.M.A.R.T. Tab**: Selectable columns (Drive, Type, Size, Status, Life Left bar, Temp, Power-On hours, Errors) for SSDs and HDDs across Windows and Linux (`smartctl` / `nvme` / PowerShell `Get-PhysicalDisk` + `Get-StorageReliabilityCounter`).
  - **Security Tab (FIM-Lite)**: File Integrity Monitoring status table with SHA-256 hashes, per-endpoint & per-Asset-Group watchlist editor, and 1-click **FIM Check**.
- **Predictive Disk-Full Alerts & Storage Bar Polish**: Linear-regression disk-full forecasting with aligned storage bars and hover tooltips showing growth rate and projected days remaining (only flagged when ≤30d or ≥50% full & ≤90d).
- **Zero-Touch App Store & Cross-Distro Patching**: Cross-distro package deployment (`winget`, `choco`, `apt`, `dnf`, `pacman`, `zypper`, `apk`, `flatpak`, `snap`, `brew`) with live install progress feedback, **Install 3rd-Party Apps** shortcut on the Patching tab, and Wake → Patch → Sleep orchestration.
- **RMM ↔ LAN Map Auto-Link, Identify Host & OS EOL Radar**: Automatic MAC/IP linking between RMM endpoints and LAN Map devices, **Identify Host** NIC/chassis LED blink, OS Lifecycle & EOL Radar, and live command output streaming.
- **Windows Tray Reboot Snooze & Self-Service Menu**: Interactive Windows tray menu with reboot postponement and self-service actions.
- **Encrypted Offsite Topology Backups**: AES-256-GCM encrypted offsite backup sync (`lannoc_backup_offsite.py`) with Settings UI under *Settings → Topology Backups*.
- **Monitor → Auto-Remediate Chaining, GPO/Intune Mass-Enrollment & Weekly Warranty Digest**: Automated remediation triggers from monitor alerts, GPO/Intune script export for mass-enrollment tokens, and scheduled weekly warranty expiry digests.
- **SQLite WAL Sidecar, Modular RMM Architecture & SSE Live Event Bus**: Added `lannoc_rmm_db.py` SQLite WAL persistence sidecar, real-time SSE event bus (`/api/v56/rmm-agent/events`), modularized `lannoc_rmm_intel.py`, `lannoc_rmm_scripts.py`, and `lannoc-rmm-extensions.js`, and added `rust-check.yml` + `tests/test_i18n_parity.py` CI gates.

### Fixed
- **Windows Terminal Popups Eliminated**: Launched Windows `rd-helper`, `fs-helper`, and `tray` via `conhost.exe --headless` with `-Hidden` so Windows 11 / Server 2025 no longer flashes empty `wt.exe` console windows during remote sessions.
- **macOS & Windows Remote Desktop Polling**: Fixed `rd_operator_poll()` comparing ISO timestamp strings instead of numeric `updated_ts`/`created_ts`, and fixed auto-reconnect poll cancellation (`pollSid !== sid`).
- **Blocked Updates Excluded from RMM Counts**: Blocked updates are no longer counted in RMM frontpage pending-update badges.
- **RMM Ops Audit Actor, Zigbee Portal Animation & Layout Polish**: Fixed `_audit_actor` → `_rmm_actor` across 5 RMM ops routes, restored `.link-line` animation on Zigbee/Matter portal links, and aligned the RMM top bar with the full-width endpoint table.
- **31-Language i18n Parity**: Added native translations across all 31 language packs (including updated context-aware help for Identify Host) at 100% parity with 0 missing keys.

## [5.16.4] — 2026-12-18

### Added
- **Link Hover Tooltip & Heat Lines Color Legend**: Hovering over any link on the LAN Map now displays the same styled tooltip card used on nodes, showing `From → To`, link type, color swatch + latency/status explanation, live throughput, and an inline Heat Lines color legend strip, plus an expanded hover tooltip on the **Heat Lines** toolbar button (translated across all 31 languages).

### Fixed
- **Heat Lines Color & Wireless Latency Thresholds**: Reserved red dashed (`#ef4444`) strictly for offline/down links so online high-latency Wi-Fi/IoT devices are no longer drawn identically to offline links; online high-latency links now use amber (`#f59e0b`) → orange (`#f97316`) with wireless-aware thresholds (`30ms` / `150ms` / `500ms` vs. wired `5ms` / `25ms` / `80ms`) and preserve Wi-Fi's dot-dash style.
- **Alphabetical Uplink / Downlink Dropdowns**: Sorted **From (Uplink)**, **To (Downlink)**, and **Add Device → Connect to** dropdowns alphabetically with natural numeric ordering.

## [5.16.3] — 2026-12-18

### Fixed
- **Remote Desktop Viewer Connection Fix (`openRdModal`)**: Fixed a `ReferenceError` (`box` / `stage` instead of `bodyEl` / `stageEl()`) in the multi-monitor selector wiring in `lannoc-rmm-console.js` that prevented the Remote Desktop frame polling loop and quality selector from initializing while terminals continued to work.
- **Hide Monitor Dropdown Until 2+ Monitors Detected**: Added `.v78-rd-mon-wrap[hidden]{display:none!important}` and toggled `el.hidden` so the empty **Monitor** dropdown is never shown on single-monitor endpoints or while connecting.

## [5.16.2] — 2026-12-18

### Fixed
- **Windows Native Rust RMM Agent Build (`win_rd.rs`)**: Fixed a missing `std::sync::Mutex` path and a stale `capture_rgb()` tuple match in the diagnostic probe path so `build-windows-x86_64` and `build-macos` compile cleanly and attach all native Rust agent binaries to the release.

## [5.16.1] — 2026-12-18

### Added
- **Multi-Monitor Remote Desktop Switcher (Windows & macOS)**: Added a **Monitor** dropdown to both the main Remote Desktop toolbar and the fullscreen overlay bar whenever a remote endpoint has 2+ active displays. Native Rust helpers (`win_rd.rs` via `EnumDisplayMonitors`, `mac_rd.rs` via `CGGetActiveDisplayList`) stream each display's bounds, capture the selected monitor, and map mouse coordinates accurately to that monitor's desktop origin. Translated across all 31 language packs (`4,416` `ui.*` keys at 100% parity).

### Fixed
- **Windows Workstation Software Inventory, S.M.A.R.T., Encryption & Process Callbacks**: Fixed Windows PowerShell 5.1's `Invoke-RmmCallback` sending non-ASCII characters (`®`, `™`, `©`, `ä`, `ö`, `å`, etc.) as CP1252/Latin-1 bytes instead of UTF-8 (which caused HTTP `400` rejections and empty Software/S.M.A.R.T./BitLocker/Process panels on workstations). `Invoke-RmmCallback` now posts explicit UTF-8 bytes with `charset=utf-8` (and a 25s timeout), regenerated across all built-in agent scripts, and `serve_map.py` also falls back to CP1252 when decoding legacy agent callback bodies so existing un-upgraded agents recover immediately.
- **Full UTF-8 Output in Windows PowerShell Collectors & Script Runner**: Forced `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8` in Windows user-account, hardware, event-log, Windows Update scan, and signed-script execution so Nordic/European/Unicode characters (such as `Järjestelmänvalvoja`) never render as mojibake (``).
- **Windows `WsiAccount` Service-Account Filter**: Added `wsiaccount` to the built-in Windows service-account filter across the Rust agent, backend, and RMM console UI.

## [5.16.0] — 2026-12-18

### Added
- **RMM Hardware & Warranty Table Columns + CSV Export**: Added sortable optional columns (**Manufacturer**, **Device type**, **Package managers**, and **Warranty** expiry pill) to the RMM endpoint table *Columns* chooser, expanded `compliance.csv` with hardware/warranty/package-manager fields, and added a 1-click **↻ Re-check warranty** button in the endpoint **Details** card.
- **Bulk Actions on the RMM Endpoint Table**: Added multi-select checkboxes and a bulk action bar to run **Install Updates**, **Run Script** (Bash/PowerShell modal), **Force Agent Update**, **Assign Customer / Site**, or **Restart** (Step-Up verified) across multiple endpoints in one action.
- **Rolling Cluster Reboots & Staggered Patching**: Added a **Rolling (one at a time)** execution mode to both the **Bulk Action Bar** and **OS Update / Patch Policies** (`POST /api/v56/rmm-agent/bulk-action`, `GET /api/v56/rmm-agent/rolling-runs`, `POST /api/v56/rmm-agent/rolling-runs/abort`) with a live per-node progress banner and **Abort** control — advances only after each node completes and checks back in healthy, and automatically aborts if any node fails or times out to protect remaining cluster nodes.
- **31-Language i18n**: Added native translations for all 24 new bulk-action, rolling-run, and column strings across all 31 standalone language packs (`4,415` `ui.*` keys at 100% parity).

### Fixed
- **Built-In Agent Scripts Sync**: Regenerated `agent-rust/scripts/linux-inventory.sh`, `agent-rust/scripts/linux-updates.sh`, and the embedded Python agent script block so read-only agents include `pacman`, `zypper`, `flatpak`, and `snap` support.

## [5.15.1] — 2026-12-18

### Added
- **Expanded Linux & Windows Package Manager Support**: Added full support for `pacman` (Arch, Manjaro, SteamOS), `zypper` (openSUSE / SLES), `flatpak`, and `snap` across update scanning, selected/full installs, patch policies, installed software inventory, and app uninstall, plus Windows **Chocolatey (`choco`)** detection in the Rust agent.
- **Supported Package Managers Popup & Unsupported-Distro Notice**: RMM agents now report their detected `package_managers`. The endpoint **Patching** tab displays detected package manager badges, a footer **`Supported package managers`** modal showing supported managers across Linux, Windows, and macOS, and a clear *"No usable package managers found — patch management is not available on this endpoint"* banner (with disabled scan/install buttons) on unsupported/embedded distros — translated across all 31 languages (`4,391` `ui.*` keys).

### Fixed
- **Debian / Ubuntu / Raspberry Pi OS Soname Transitions (`apt-get dist-upgrade`)**: Switched Linux full updates and patch policies from `apt-get upgrade -y` to `apt-get dist-upgrade -y -o Dpkg::Options::='--force-confdef' -o Dpkg::Options::='--force-confold'` (still honoring `apt-mark hold` exclusions), and added an automatic `--only-upgrade` → `apt-get install -y` fallback for selected/security updates so library soname bumps (such as `libcamera0.7` → `libcamera0.8`) succeed cleanly without unmet dependency errors.
- **Removed Internal Phase Numbers from UI**: Stripped leftover roadmap phase numbers (`(19.2)`–`(19.21)`) from UI headings and all 31 language packs.

## [5.15.0] — 2026-12-18

### Added
- **RMM Hardware Manufacturer, Model & Device Type**: Both the native Rust agent (Windows PowerShell CIM, Linux `/sys/class/dmi/id` + `/proc/device-tree`, macOS `sysctl`/`ioreg`) and the Python agent collect hardware manufacturer, model, and device form factor (`Laptop`, `Desktop`, `Server`, `Virtual Machine`, `Single-Board`) on enrollment and heartbeat/refresh, displayed in the endpoint **Details** card and searchable in the RMM list.
- **Automated Hardware Warranty Lookups (Lenovo, HP, ASUS, Dell & macOS AppleCare)**:
  - **Lenovo**: Keyless lookup via `pcsupport.lenovo.com` (`getproducts` + `getIbaseInfo`), with an optional Client ID / API Key in **Settings → MSP & RMM** if throttled in high-traffic MSP environments.
  - **HP**: Uses official HP Warranty API credentials when configured, with automatic keyless fallback via `support.hp.com/wcc-services`.
  - **ASUS**: Automatic keyless lookup via `asus.com` warranty inquiry with a fallback portal link.
  - **Dell**: Dell TechDirect OAuth2 API (Client ID + Secret in **Settings → MSP & RMM**), displaying a clickable *"Dell detected — please configure API credentials in Settings"* notice + 1-click **Portal ↗** link in the endpoint **Details** card when unconfigured.
  - **macOS AppleCare / Limited Warranty**: The macOS Rust agent reads Apple's local `com.apple.NewDeviceOutreach` warranty plist (`coverageEndDate` and `coverageLocalizedLabel`) with zero API keys or CAPTCHAs.
- **Clean User Accounts & Disabled-Account Highlighting**: RMM agents and the server strip Windows/Linux service, machine (`*$`), and window-manager accounts (`DefaultAccount`, `WDAGUtilityAccount`, `DWM-*`, `UMFD-*`, `LOCAL SERVICE`, `IntelTelemetryAgent`, etc.) and render disabled real user accounts in **red** in the endpoint **Details** card.

### Changed
- **Lucide-Style OS & Probe Icons**: Updated the RMM endpoint OS icons (Windows, macOS, Linux) to monochrome Lucide stroke style, replaced the Network Probe fallback `(i)` icon with the Lucide microchip (`cpu`) icon, and centered the icon box vertically and horizontally in the endpoint header.
- **FEATURES.md Cleanup**: Folded all Phase 20 highlights into their corresponding feature sections and removed internal build-phase labels.
- **31-Language i18n**: Added native translations for all 23 new RMM hardware, warranty, and user-account strings across all 31 standalone language packs (`4,385` `ui.*` keys at 100% parity).

## [5.14.2] — 2026-12-18

### Changed
- **The `?` help now follows what you are looking at.** It used to pick one topic per main view, so a window opened on top got the help of the view behind it. Now it checks, in order:
  - **the window on top:** Remote Desktop, Web Terminal, Files, the Session log, Merge / Link Endpoints, App Store, Deep Control, the map tools, the command palette, Search All and the Operations Suite;
  - **the sub-tab or category:** the RMM endpoint page, the probe page, the RMM sub-tabs, all 16 Settings categories, the Automation sub-tabs, and the Tools print studio and guest Wi-Fi;
  - **a selected device** on the map.

  It also has a topic for read-only guest links. The help no longer covers the first-run wizard or the tour.
- **Help texts brought up to date.** RMM opens from an endpoint table (not "on the left"). Remote Desktop also works on macOS. The Operations Suite opens from Tools or Ctrl+K (there is no "NOC" button any more). Devices has its own search and Columns, and the Stats groups have their real names. The shortcut line lists every shortcut. The topic titles are short and in one style.
- **Help search** now covers every topic, all Settings categories and the *Help & Setup Guides*. A *More help* row links to the setup guides, the README and the feature list. Esc closes the help window.
- The wallboard kiosk bar has its own `?` button (the floating one stays hidden there).
- The Linux packages (.deb / .rpm) now require Python 3.9 or newer (the server's tests fail on 3.8).

### Fixed
- **RMM "Choose drives" now works.** The drive settings on an endpoint (excluded mount paths, extra mount paths and the Windows drive letters to watch) were saved but never used. The server now drops excluded mounts and, on Windows, drives that are not picked, as soon as you save (this also works with older agents). Agents from this version on also measure the extra mount paths you add (for example an NFS share or a tmpfs that auto-detection skips) and show a picked Windows drive even if Windows calls it removable. The drive picker now marks the drives the agent found correctly (it compared `C:` with `C:\` before).

## [5.14.1] — 2026-12-18

### Fixed
- **RMM without a session.** A visitor who has not unlocked with the Admin PIN (or signed in) now gets "Unlock LAN NOC with the Admin PIN (or sign in) to use RMM." instead of "Unknown user group '__unauth__'". Routes that only check a role's customers no longer treat "no session", or a role that was deleted, as allowed to see every customer.
- **Read-only guest links work again with sign-in required.** The map now sends the guest token with its own requests and a valid guest link skips the sign-in screen, so guests see the map (the server still only lets them read the map, history, racks and branding).
- **Agent data folder permissions on fresh installs.** The Windows agent installer creates `C:\ProgramData\LAN-NOC-Agent` before locking it to SYSTEM and Administrators (before, the step ran on a folder that did not exist yet), and the PowerShell install command now locks the folder too. Both use SIDs, so they also work on non-English Windows.
- **Windows Remote Desktop fallback with a locked config file.** When the helper has to run as the signed-in user, the server now passes it the TLS pin (agents 5.14.1 and newer), since a normal user cannot read the agent's config.
- The TP-Link Cloud check reports its real error again (a missing import turned it into a Python error); this also failed the CI check for 5.14.0.
- Nine language packs (cs, de, et, fr, it, lt, lv, pl, sv) were missing the new *Copy* button text.

### Changed
- HSTS is sent without `includeSubDomains`, so LAN NOC on a parent domain does not force HTTPS on every other host under it.

## [5.14.0] — 2026-12-18

### Security
- **Core Auth, RBAC & Guest Token Isolation**: `_rmm_group()` now resolves Business Mode sessions from both `X-LanMap-Token` and the `lanmap_session` cookie and fails closed instead of defaulting to `ugrp_admins`. Read-only Guest Tokens are now restricted to an explicit map/status allowlist (blocking admin backup, user/session, SSH key, webhook, and RMM audit GETs). Enforced RMM permission and customer-scope checks on `/api/v59/*` Deep Control and `/api/v63/rmm/merge` routes, and added `devices:power` / Admin PIN checks to `POST /api/v1/devices/<id>/wol`.
- **Global Security Headers & Redirect Hardening**: Added `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`, `Referrer-Policy: no-referrer`, and `Strict-Transport-Security` (when HTTPS is active); validated `Host` headers on HTTP-to-HTTPS redirects and sanitized `mode` in `/api/reports/download` `Content-Disposition`.
- **Verified Self-Updates & TLS Hardening**: Windows self-updates now verify `LAN-NOC-Setup-SHA256SUMS.txt` and enforce trusted GitHub download hosts before running `/SILENT`. Moved HTTPS TLS handshakes into per-connection worker threads with a 10-second timeout to prevent accept-loop stalls, and updated self-signed certificate default validity to 397 days (Apple/macOS compliant).
- **Injection & Path Traversal Fixes**: Escaped PowerShell print targets in Guest Wi-Fi printing, added `--` and username sanitization on SSH/SCP and `iperf3` invocations, switched `sshpass` to `-e`/`SSHPASS`, blocked `..` path traversal in config backup diffs and workspace creation, escaped generated probe script literals via `json.dumps`, hardened SVG logo sanitization and MSP CSV export against formula injection, enforced `NO_BACKSLASH_ESCAPES` on MySQL + `\x00`/NaN rejection in `sql_lit`, escaped MSSQL connection strings and preserved string literals during PG-to-MSSQL dialect translation, restored TLS verification on Syncro/Datto cloud RMM APIs, moved Aruba Central OAuth2 secrets to POST body, validated GCP/Azure cloud URLs, added XML escaping + token redaction in vendor probes, and capped `netbrain_sidecar.py` POST payloads to 1 MB.
- **Frontend XSS Hardening**: Added `LanMapCore.safeHttpUrl()` and single-quote escaping in `escapeHtml()`, escaped 3D Flyby HUD/room-jump, Devices Table & Inspector Quick Access `href`, Switch Patch Panel speed tags, Fiber ONT port speeds, Bandwidth Blame-O-Meter widths, and external `href`/`window.open` links, and enforced `ev.origin === window.location.origin` on Google Drive OAuth `postMessage`.

### Fixed
- **Agents & Remote Probe**: Fixed `linux-updates.sh` TLS pinning under Self-Signed LAN HTTPS on both Linux Rust and Python RMM agents (`_lannoc_cb -`); fixed Windows tray GDI handle leak (`DestroyIcon` + icon caching), 63-char tooltip crash, `CREATE_NO_WINDOW`, degraded/offline tray status dot updates, and `lannoc-agent.old.<pid>` self-update lock collision; fixed macOS `brew outdated` under `launchd` and Unix `logged_in_users` (`who`); fixed macOS probe `ping -W 1000`, SPKI pinning + self-update pin check, and state-file umask in `lannoc-agent.py`.
- **Broken Endpoints & Sidebar Modules**: Fixed `GET /api/v26/bundle/export?secrets=1` (`AttributeError`), `POST /api/v39/update/apply` safety backup (`create_backup`), `GET /api/v56/rmm-agent/pty/poll` non-numeric `since_seq`, `POST /api/alerts/ack` malformed JSON `500`, external `POST /api/v41/flows/webhook/<id>` blocked under `requireLogin=True`, Ansible subprocess timeout hang, `fiber_ont_client.py` SNMP fallback (`poll_device_snmp`), `cert_domain_tracker.py` self-signed cert decoding, Business Mode optimistic locking and disabled-account OIDC bypass, Omni-Search RMM customers lookup (`rmm_agents.json`) + online status + click-to-focus, and two orphaned sidebar modules (`#inspector-body` -> `#insp-body` in `lannoc-infra.js` and `lannoc-insights.js`).
- **31-Language i18n & Packaging**: Fixed 9 Command Palette `id.*` -> `ids.*` tab labels and added 8 missing UI keys with native translations across all 31 language packs; updated `sw.js` cache scope, `packaging/windows/build.ps1` explicit JSON allowlist, `.dockerignore`, Helm `Chart.yaml` / `deployment.yaml` capabilities, `lannoc-agent.iss` `{sys}` paths + `ProgramData` ACLs, and `playbooks/apt-upgrade.yml` non-interactive rolling upgrades.

## [5.13.3] — 2026-12-17

### Changed
- Mac endpoints show their battery as just the percentage (for example "Battery: 53%") instead of the whole `pmset` line with "-InternalBattery-0 (id=…)", charging state and time left.

### Fixed
- The Windows agent install command, run in a PowerShell window that is not "Run as administrator", now stops at once with a clear message. Before, it went on and failed with a confusing download error (GitHub's "not found" page). GPO, Intune and RMM deployments run as SYSTEM and are not affected.

## [5.13.2] — 2026-12-17

### Fixed
- **Mac Remote Desktop could keep waiting for Accessibility** after the Mac user had switched it on; starting a new session worked. The waiting helper now also asks macOS directly whether it has Accessibility, and goes on as soon as either check says yes. It also writes what it sees to `/tmp/lannoc-rd.log` on the Mac.
- The permission guide tells the technician what to do if everything is switched on but no picture appears after 30 seconds: disconnect and start Remote Desktop again.
- *Settings → About* license list is up to date: the Windows app list no longer names libraries it stopped bundling (pywebview, pystray, Pillow, pythonnet) and now names the Python runtime and OpenSSL it does bundle; the Rust agent list adds `ring` and `webpki-roots` and lists `rustls` on its own.

### Upgrade notes
- Update the agent on your Macs to 5.13.2 for the fix. Nothing changes for Windows and Linux agents.

## [5.13.1] — 2026-12-17

### Added
- **Remote Desktop for Mac endpoints.** Watch and control a Mac's screen from the endpoint page, like on Windows. The *Terminal* tab opens a shell as root. The Mac user is asked to allow the session, and the session waits at the login window when nobody is signed in. Needs the native agent from this release.
- **A page for each network probe.** Click a probe in the RMM list to see what it reports (subnet, hosts found and online, matched to the map, last scan) and to set its customer, site and notes. A site set here stays, even though the probe keeps reporting the site it was installed with.
- **Customer for endpoints and map devices.** An endpoint's customer can be changed in its *Location* card (roles limited to some customers can only pick those). Map devices get a *Customer* field in *Edit Device*; without one, the Devices table shows the customer of the RMM endpoint with the same IP, marked *(RMM)*.
- **Separate Customer and Site columns** in the RMM endpoint list, and a *Customer* column in Devices.
- **Search box on the Devices page.** Filters only that table, by name, IP, MAC, site, building, room, customer and more; several words must all match.
- **On-screen guide for the Mac permissions.** macOS only lets a program see the screen and move the mouse after someone at the Mac switches it on under *Privacy & Security* (*Screen Recording* and *Accessibility*). The Remote Desktop window shows the technician the steps to talk the user through, lists what is still missing, and starts the picture by itself once both are on.

### Changed
- RMM endpoint list: *Reboot pending* sits next to the endpoint's name instead of squeezing the Updates column.
- The *Save location* button on the endpoint page is its normal width.

### Notes
- The agent is not signed by Apple, so macOS may ask for the permissions again after an agent update. Organisations can pre-approve Accessibility with their own MDM privacy profile (Screen Recording can only be pre-approved for standard users to allow, not switched on), or sign their own build of the agent.
- Linux endpoints keep the Web Terminal; there is no Remote Desktop for Linux.

## [5.13.0] — 2026-12-17

### Added
- **One site list for all of LAN NOC.** Sites come from the map devices, networks, RMM customers and endpoints, probes and sites created by hand. The map's *Edit Device* Site field and the RMM deploy form pick from that list, with *+ Create new site…*.
- **Location for RMM endpoints**: site, building, room / zone and floor / level. Set it on the endpoint page (*Settings*), or leave it empty to use the linked map device's location, marked *(from the map)*. Endpoints that are not on the map can be given a location by hand. The endpoint list has a new *Location* column, and search and sorting use the location.
- **Devices view**: site, building, room and floor columns, a *Columns* chooser like the RMM list's, and sorting by clicking a column header.
- **Network probes are rows in the RMM endpoint list** (OS, IP, site, version, last seen; "—" where there is no data) instead of separate cards under it.
- The interactive tour has Devices and RMM steps, follows the tab bar, closes with Escape, and starts once after the setup wizard.

### Changed
- LAN NOC no longer makes up sites: new endpoints, probes and customers without a site have none ("—"), instead of "HQ" or "Remote Site". Sites already saved on endpoints stay until they are changed on the endpoint page.
- Endpoint page: the duplicate *Endpoints* tab is gone and *All endpoints* is a primary button.
- Home demo: the home lab's site is *Home* (was *HQ*). Enterprise demo: shows the *Demo Mode* button like the home demo, has subnets for IPAM, and its idle VM is linked to its Proxmox host.
- Removed the phone bottom bar that appeared in windows narrower than 768 px. A phone layout will come with a dedicated mobile mode.
- Removed the toolbar *Tour* window, which never appeared; its demo switcher buttons did nothing.
- Translations: 35 new strings in all 30 languages.

### Fixed
- Setup wizard: Spanish, Portuguese, Hindi, Thai, Korean and Japanese were listed but switched back to English and were not saved.
- Setup wizard: a failed enterprise demo load now shows an error instead of leaving an empty map.
- Remote Desktop: blank lines between the Command Prompt / PowerShell tabs and the *Connecting… / Copy / Paste* row.
- The phone bottom bar's buttons did nothing.

### API
- `GET /api/v76/sites`: the site list, with where each site comes from. RMM sites are only included for users who can view RMM, within their customer scope.
- `POST /api/v56/rmm-agent/location` (Admin PIN, RMM agent admin): set an endpoint's site, building, room and floor.

## [5.12.1] — 2026-12-17

### Fixed
- **Docker Nokia SR OS MIB Module (`Dockerfile`)**: Added missing `nokia_sros_mib.py` to the Docker image so Nokia SR OS TIMETRA service/MPLS monitoring works cleanly inside containers.
- **Dockerfile Layer Cleanup (`Dockerfile`)**: Collapsed ~95 redundant `COPY` lines into clean glob layers (`*_client.py`, `lannoc_*.py`, `lannoc-*.js`) with 100% file coverage.
- **Settings Hub Flash Fix (`network-map.html`)**: Cards added after load no longer flash on the Settings hub.

### Changed
- **Documentation (`README.md`)**: Updated highlights, WinGet + Linux systemd `/opt/lannoc` quick-start instructions, PIN-guarded API table, and first-run security model to reflect `v5.11`–`v5.12`.

## [5.12.0] — 2026-12-17

### Added
- **New RMM endpoint page.** Opening an endpoint shows:
  - a header with the OS logo (Windows, Apple or Tux; a monitor or server icon when the OS is unknown), status, agent version and the main actions: Refresh, Remote Desktop or Web Terminal, Files, Restart and Session log. Remote Exec, Revoke and Delete are under *More*;
  - a health strip: CPU, memory, system disk, pending updates, services and uptime;
  - tabs instead of the long stack of sections: Overview, Software, Patching, Scripts, Activity and Settings. The open tab stays open across refreshes and endpoints;
  - on Overview: *Needs attention* (restart pending, security updates, nearly full drives, stopped services, antivirus or encryption off, outdated agent, each with a button where there is a fix), *Storage* with every drive and mount point (fill bar, percentage, used and total), upcoming runs, and Security and Details cards;
  - a search box next to the previous/next buttons to jump to another endpoint.

  It uses the theme colours only, so it follows all five themes.
- **RMM start page is an endpoint table**: sortable, with a column chooser (antivirus, disk encryption and full OS build included). Clicking an endpoint opens it full width, with back, previous and next.
- **Installed apps** per endpoint: name, version, publisher and install date (Windows registry, dpkg/rpm/apk, Homebrew, macOS apps). Apps can be uninstalled silently, with step-up; the agent itself is protected.
- **Refresh works on every endpoint.** The agents now carry their own read-only inventory and update scans and run them when the server asks, so read-only endpoints (Remote Exec off) can be refreshed too. Results arrive within seconds. On read-only endpoints the BitLocker recovery key is not collected. Older agents get a note to update.
- **Windows Remote Desktop has Command Prompt and PowerShell tabs** next to the desktop. The terminals run as SYSTEM.
- **Upcoming runs** on the endpoint page: scripts, flows, OS and app updates, log scans and maintenance windows in the next 14 days.
- The role editor edits existing roles, with all 10 permissions and the customer, tab and side-panel pickers.
- Single-use enrollment tokens are listed and can be revoked.

### Changed
- **The update list is refreshed every 4 hours (was 12) and the software inventory every 8 hours (before: only on request).** Read-only endpoints with an updated agent are included.
- Third-party app patching now really updates apps, both on demand and on schedule, and only where the app is installed. Each app can be set to auto-update or never, and each endpoint can opt out.
- Custom log-file rules scan every matching endpoint, on demand and on their interval (before: only on click, on one arbitrary agent). They now also run on Macs.
- macOS: the scripting helpers no longer need python3, so a stock Mac shows no install dialog.
- Menus: the toolbar *Tools* menu is now *Map tools*. Duplicate entries and the NOC and Ctrl+K buttons are gone (the shortcuts still work), and *Search All* moved to the toolbar. Import and *Reset Local Edits* moved from Export to Edit. The Sync menu is grouped. The two Pi-hole / AdGuard settings cards are merged into one.
- The top tab bar scrolls instead of overflowing narrow windows.
- /status and report schedules show times in the viewer's own time zone.
- Translations: about 330 new strings in all 30 languages. The Serbian pack uses Latin script. Agent Manual paragraphs are whole-sentence templates, so each language can use its own word order.
- **Clean-up:** the 32 release-numbered frontend files (`lannoc-v24.js` … `lannoc-v63.js`) are merged into 7 area files that the page loads directly. The bundle build step is gone. The legacy PowerShell server (`serve-map.ps1`) and its scan scripts are removed: the Windows installer runs the Python server as a service. The "server not reachable" box now explains how to start LAN NOC.

### Fixed
- The automatic update scan never delivered its results: it was sent without the helper code it reports back with.
- Commands sent to agents were marked as timed out the next time the endpoint list loaded.
- The "Latest ISP Speedtest" strip under the WAN latency chart called a route that does not exist, so it never showed.
- Theme colours `--panel2`, `--danger` and `--warn` were used by older modules but never defined; they now follow the theme.
- The scripting helpers check the server's certificate pin (PowerShell, bash and macOS).

### Upgrade notes
- Update the agents to get on-demand refresh on read-only endpoints and the scheduled scans there. Agents with Remote Exec on get the scheduled scans without updating.
- CI now runs pyflakes and fails on undefined names.

## [5.11.0] — 2026-12-16

### Security
- RMM: a role limited to some customers could act on other customers' endpoints by sending their agent id: run commands, end processes, start terminal or remote-desktop sessions. The customer scope was only applied to the agent list; every RMM request that names an agent is now checked. Listing processes also needs the RMM view permission.
- **Anyone who could reach the server could change it without the Admin PIN** through about 40 routes that were missing from the admin check, including: create guest links (read access to the map even under *Require login*), reset the map through the onboarding wizard (it replaces the topology with an empty or demo map), open maintenance windows, change the default home view, initialise or use the private CA, start packet captures and app patching on agents, run the green-energy wake/shutdown schedule, and make the server fetch any URL (DNS-guard and Proxmox lookups). All of them now need the Admin PIN or an API key.
- Scans and probes that rewrite the map or reach any address the caller names (quick scan, service check, node metrics, SSDP discovery, diagnostics, UPS status, AI chat) also need the Admin PIN now.
- **Google Drive backup sign-in:** the callback page put the error text into the page unescaped (a crafted link could run script on the LAN NOC page), and it accepted any sign-in, so someone could link their own Drive and receive this server's backups. The error is escaped now, and the callback only accepts a sign-in an administrator started from Settings. The report mailbox's error pages are escaped too.
- The Checkmk status no longer passes on any secret-like field of its configuration.
- ***Require login* now covers POST requests too.** It only guarded reads before. The exceptions each check their own credential: sign-in and setup, Business Mode login, agents, probes and the ticketing webhook.

### Added
- Remote Desktop and the Web Terminal have a collapsible process panel, closed by default: Task Manager on Windows, a `top`-style view on Linux and macOS (uptime, load average, tasks, CPU, memory, swap, and the busiest processes, sortable and filterable, with End task). It refreshes every few seconds while open. On Linux the CPU column is measured over a short interval as `top` does (busybox systems included); Windows now reports CPU % rather than CPU seconds.
- **The macOS installer sets up python3** (needed for the Web Terminal and the file manager). When it is missing, the technician is asked: install Apple's Command Line Tools (default), install Python with Homebrew (when Homebrew is there), or skip. Without a terminal (MDM / Jamf) it installs the Command Line Tools without asking; `LANNOC_PYTHON=clt|brew|skip` picks the choice up front.
- **Install python3 from the Web Terminal** on Macs enrolled before that: when the terminal cannot start because python3 is missing, an *Install python3 on this Mac* button installs the Command Line Tools through the agent (scripting permission, Remote Exec and step-up, as for the terminal; recorded in the session log and audit log).

- **Nokia SR OS service monitoring (7750 SR, 7450 ESS, 7705 SAR).** In SR OS mode the Nokia module now also reads the TIMETRA MIBs:
  - services (VPLS, Epipe, VPRN, IES …) with admin and oper state;
  - SAPs with QoS policies, ingress and egress traffic and drops, rates between polls, and per-queue drops;
  - SDPs (far end, path MTU, oper flags) and spoke/mesh SDP bindings, with VC labels, oper flags and MTU-mismatch detection;
  - MPLS LSPs with primary/secondary/standby paths, bandwidth, adaptive and auto-bandwidth;
  - LDP sessions and RSVP sessions and neighbours.

  A new "Services & LSPs" view shows all of it, with a filter and an "only problems" switch. The state is polled every 1–60 minutes in the background (or only on sync). Changes go out as one alert per poll, and the last 300 are kept under "Changes". Tables a router does not answer are listed as such instead of being shown empty.
- **SNMP traps are decoded.** The trap receiver now decodes SNMPv1 and v2c traps and answers informs. It names Nokia TIMETRA notifications (service, SAP, SDP, MPLS, LDP, RSVP) with the up/down state they carry, and starts again after a restart if it was running.
- **"SNMP Trap Received" trigger in Automation.** It starts a flow when a matching trap arrives. It can filter on OID prefix, source IP, minimum severity and text. The same flow starts at most once a minute.

### Changed
- **The Sync menu only lists integrations that are set up** (router / AiMesh, Sagemcom, IKEA DIRIGERA, Philips Hue, Home Assistant); before, a click on one that was never configured only flashed an error. Discovery actions stay.
- **Files renamed from the legacy `lanmap` prefix to `lannoc`**: `lanmap_*.py` → `lannoc_*.py`, `lanmap-*.js` → `lannoc-*.js` (including the 31 language packs and the 3 bundles), `lanmap-extras.css` → `lannoc-extras.css`. Imports, `<script>` tags, the Dockerfile, the bundle builder, CI and the tests follow the new names. Downloaded reports and exports are now named `lannoc-…`. Browser storage keys, HTTP headers (`X-LanMap-Token` …), environment variables (`LANMAP_*`), database tables, JS globals and metric/sensor names keep their names, so existing installs, scripts and dashboards keep working. The obsolete root `lanmap.service` was removed; use `deploy/linux/lannoc.service`.
- **The 34 version-numbered server modules (`lannoc_vNN_features.py`, `lannoc_v52_phase11.py`, …) are merged into 8 modules by area**: `lannoc_core_features`, `lannoc_ops_features`, `lannoc_automation`, `lannoc_visibility`, `lannoc_guest_wifi`, `lannoc_msp`, `lannoc_telemetry` and `lannoc_rmm_features`; `lannoc_router_v59_v60.py` is now `lannoc_rmm_routes.py`. API routes and behaviour are unchanged. The PSA ticketing integration functions are now `list_psa_tickets` / `create_psa_ticket`, so they no longer share names with Ticketing Lite.
- Settings card titles no longer end in internal feature numbers such as "(19.14)".

### Fixed
- **After every scan, latency history, node uptime, rogue-device detection and due config backups never ran**: the step used an undefined variable and the error was swallowed. Node up/down transitions now live in `node_state_events.json`; they used to share `incidents.json` with the incident timeline in a different format, so one of the two always failed (old data is taken over once).
- **API keys (`X-Api-Key` / `Authorization: Bearer`) were refused** on the main sign-in check and on the guarded endpoint check: both called an undefined function.
- **Router sync with UniFi, OPNsense/pfSense, Omada or Fritz!Box failed at once**, and UniFi/OPNsense TLS connections crashed on an undefined helper. The sync now uses the saved router settings and allows self-signed certificates when certificate checking is off.
- **The VLAN / NAT audit and the health score never counted router port forwards**; ASUS port-forward rules (including port ranges) are now listed as exposures.
- Also failing with server errors before: Google Drive sign-in callback (settings were not saved), `GET /api/v1/devices/<id>`, `POST /api/v1/devices/<id>/wol`, the inbound flow webhook secret in the query string, running an approved flow, running RMM schedules, and scheduled flows. A traceroute on Linux crashed on a missing import.
- **AI script drafting in RMM (`/api/v63/rmm/ai-script`) failed with a server error**: the handler called an undefined `read_settings()`.
- RMM scripts on macOS and on the Python agent: the SDK callback (`rmm_log`, `rmm_alert`, process and update reports, ...) only looked for the Linux Rust agent's config file and silently did nothing elsewhere. It now finds all three agents' configs.
- Automation: the background scheduler now really checks flow triggers. High Latency, UPS Low Battery, SSL/Cipher Alert, Presence Event, RMM Endpoint Alert and Windows Event ID triggers were never evaluated (only Cron, Device Offline and Spot-Price were). Triggers fire once when their condition starts rather than on every tick, Device Offline honours its "offline for N min" setting, and Cron no longer skips minutes when the tick interval is longer than a minute.
- Automation: the device or webhook payload that fired a flow now reaches its blocks (`{{node.ip}}`, `{{node.label}}`, `{{webhook.<field>}}`). Before, the trigger block's default target replaced it.
- Automation: Approval Gate. Approving a paused flow now runs the rest of the flow; before, it only changed the status. A request can no longer be decided twice.
- Automation: in a live run, Smart Plug Cycle, Docker Restart, Proxmox Reboot and Routed Alert now act (they used to report success and do nothing). Pull IT Glue / Pull CMDB used to copy the first device of the map and report "pulled N items"; they now say they read nothing. Pull RMM Alerts reads LAN NOC's own agents. Unknown block types fail instead of passing silently.
- Automation: Maintenance Check counted every maintenance window ever created as active; it now counts only windows that are running now, including windows without a target (all devices).
- Automation: Wait / Delay waited at most 10 s whatever was set; it now waits the configured time (up to 30 s).
- Self-Healing rules ("if device offline > N min → action") now run automatically with their cooldown; before, they only ran from the Run button. Their Smart Plug, Docker (`container` or `container@host:2375`), Proxmox (`node/vmid` or `node/lxc/vmid`) and alert actions now really act instead of answering "queued".
- Boot sequences now wait (up to 120 s) for the host to answer on its port, or on 3389/445/443/80, and stop with an error if it does not come up. Before, they checked once, 1.5 s after the Wake-on-LAN packet.
- **"💾 Save to server" on the map and *Save Settings* on the Router / AiMesh card did nothing** since 5.10.8: both stopped on a script error, and the button stayed greyed out until the page was reloaded.
- **Report settings (Automated Reports & Email) could never be saved**, and *Send now* and the certificate check failed the same way (they called a helper that did not exist).
- **"Alert on baseline drift" was saved but never used**: the alerter's copy of the settings dropped it, so no drift alert was ever sent, and the switch showed as off after a reload.
- The MAC Lookup *Test* button, the Rack view of a map without switches, the Stats tab's Sagemcom sync, Zigbee/Matter hub grouping on the map, *Reconnect* after the Remote Desktop headless-display fix, and the auth-status check (it treated every server as unreachable) stopped on undefined names; found with a lint pass and fixed.
- Saving the AdGuard / Pi-hole DNS Blocker card no longer ends in a script error when the server returns no query count.
- Philips Hue is no longer translated as the word for "colour tint" in nine languages.
- **The Audit tab's golden templates, honeypot, dashboards, mesh peers, alert correlation and RMM merge could not save**: every v63 save route answered 404, because the router only passed on v59–v62.
- **Several routes called a different module's function of the same name** and failed every time: the Stats ping matrix, maintenance windows (list, add, delete), Docker container lookup, NOC config backups, and ticket creation and listing in the ticketing integration.
- The incident timeline stopped on history entries with ISO timestamps.
- A service probe that fails now shows "—" instead of "0ms".
- All settings card titles now share one size, weight and icon spacing (27 cards used a larger heading, and three had no icon).
- **Settings were partly in English in every language except Finnish.** About 400–700 interface texts per language had been copied over in English instead of translated (Norwegian, Hindi, Polish and the rest). All 30 languages are now translated; product names, protocols and commands stay as they are. CI now fails when a language pack has a new text that is just the English copy (`tests/i18n_english_copies.js`, with an allowlist for names that stay in English).
- **Changing the language left half the page in the old language.** Many cards build their text once, so after a change the page now saves the choice and reloads on the same tab. The same happens once when a signed-in user's own language arrives.
- **Cards that asked for a translation without the `ui.` section always got English** (for example the whole report library). Such lookups now find the translation. *Enable Integration* in the Ansible, Nokia and DNS cards, the PIN label (*min 6 characters*), the Private CA and App Auto-Patching cards and the "server is unreachable" message are translated too.
- **Rack Thermal & PDU card always showed 0 devices.** It read a file nothing writes and made up temperatures from the wattage. It now uses the racks from the Rack Elevation Designer: total load and the load on PDU-A and PDU-B (dual-PSU devices count half on each) against the circuit, and the heat in BTU/h. Temperatures appear only for devices with a measured `inlet_temp_c` / `exhaust_temp_c`. The card recalculates when the rack is saved, and saving a rack now keeps each device's PDU feed.
- **The Web Terminal waited forever when it could not start on a Linux or macOS endpoint.** It now says why: no `python3` (on a Mac: install the Command Line Tools with `xcode-select --install` or Python from python.org), or the relay's own error when it stops right after starting.

#### Devices, Rack, IPAM, IoT and Services pages (audit)

- **Rack sensors never updated.** Environment sensors that point at Home Assistant now use the configured host/port/https, and they are polled every 5 minutes in the background. A sensor can also read an SNMP OID (`snmp://community@host/oid?div=10`). Leak and door sensors no longer read "wet"/"open" from any unknown text, and a new sensor no longer starts at a made-up 24.5 °C.
- **Switch port actions claimed to have changed the switch.** Nothing is ever sent to the switch: a PoE bounce is now refused and says so, VLAN/label changes are logged as documentation, an empty VLAN is an error and trunk ports stay trunk ports.
- **Rack quick-add placed devices in a full rack and lost them on reload.** It now refuses a full rack and saves the change. Rack voltage and circuit amps are kept when saving. A rack device with an unknown state is no longer drawn as offline.
- **Patch panel / port matrix:** wireless and virtual links are no longer listed as cables, cable IDs stay the same between runs, offline ends show 🔴, and the printed labels now carry real, scannable QR codes (the old ones were a decorative pattern). The same real QR code is used for the asset labels.
- **IPAM counted every network as a /24.** Sizes now follow the real prefix, conflicts are only flagged when two devices with different MACs share an address, and "next free IP" skips used addresses, the DHCP pool and the network's first address. The grid now handles /8 to /32: networks larger than 64 blocks can be stepped through or jumped to a block that is in use, and .0/.255 inside a larger network are shown as the ordinary hosts they are.
- **NetBox CSV import/export:** export writes the standard address/status/dns_name/description columns with every address and its real prefix; import accepts NetBox's own headers, matches devices on any of their addresses, and a file without an address column is reported instead of silently "importing" nothing. Re-importing an export no longer adds duplicates.
- **Subnet calculator, stale IPs and DNS export:** the calculator handles IPv6 and /31–/32, lists up to 256 subnets and says when a split is impossible. Stale-IP detection now reads the last-seen time. The DNS zone export includes every address (with AAAA records), gives duplicate names their own entries, gets a fresh serial and an `ns1` address, and lets you choose the domain.
- **Services page:** containers are grouped by the Docker host they run on, an unreachable Docker URL shows "—" instead of a status, services on offline devices are shown as down, and ports from a scan are labelled "open at last scan" instead of "up".
- **IoT page:** battery levels from IKEA Dirigera, Hue and Home Assistant are shown (only Homey's were), the state column shows the device's live summary, Homey devices appear at all, Inspect opens the device on its Zigbee/Matter sub-map instead of an empty spot on the main map, and Home Assistant no longer labels every device "Nedis" or overwrites a device's protocol.
- Small fixes: device links use brackets for IPv6 addresses, one demo device id no longer turns every port-80 link on that id into "PrusaLink", the DHCP pool chip no longer says "ASUS", and the help texts for these pages describe what they actually do.

#### Main map and side panel (audit)

- **Integration syncs never reached the open map, and the next Save erased them.** This affected Nokia, SNMP, iLO, SwOS, RouterOS, Aruba, Homey, Hue, Home Assistant, IKEA and the remote-probe import. The map only merged a fixed list of fields and only added IKEA and Hue devices, then marked itself up to date. It now takes over the synced topology, keeping unsaved local moves and additions. LLDP/CDP auto-wire now refreshes the map (it called a function that did not exist).
- **The Filters popover (presets, device types, VLAN, fold clients) did nothing.** The map never tagged its devices and links, so the filter found nothing to hide.
- **Group permissions for side-panel sections never hid anything.** The selectors matched no element. Diagnostics, Ansible, Docker, UPS, RMM quick actions and Delete/Connect are now tagged and hidden for groups that may not use them.
- **Device names from DHCP, mDNS or LLDP could run script in the side panel.** Connection names, link labels, IPs, MAC and ports are now escaped.
- "Locate on map", table rows, IoT Inspect and the IKEA hub's device list now keep the device centred (the view zoomed back out a moment later), and they open the Zigbee/Matter sub-map when needed.
- Save, Wake-on-LAN and quick-scan errors show the server's reason. The "start the server" help now opens only when the server cannot be reached.
- Link panel:
  - lan, vpn, vm and matter links are drawn and selectable (they showed as "Inferred" or "1GbE");
  - moving a link end drops the old port number;
  - a connection to the same device, or a duplicate connection, is refused.
- Box-select only picks devices that are drawn (it also moved devices on other floors and sites).
- Side panel fixes:
  - Live Diagnostics no longer offers IPv6 addresses, which it cannot test.
  - Docker stacks found by Discover are saved.
  - Link throughput shows only the downstream device's traffic.
  - Kubernetes pods match on the exact node name.
  - The RMM box matches on the device's own addresses.
  - "Mark as Critical" respects read-only mode and can be undone.
- The "No integrations active yet" panel checked settings keys that do not exist, and now sees the configured integrations.
- Smaller fixes:
  - Homey devices get a battery level.
  - The hub summary counts only devices known to be online.
  - The overview no longer presents a made-up subnet and gateway.
  - A node id from one demo map no longer counts as the IKEA hub.
  - UPS devices have their own category.
  - The enterprise demo uses the field names the map reads.
  - Big maps redraw much faster: id lookups are indexed and dragging redraws once per frame.

## [5.10.8] — 2026-12-16

### Added
- **Language, date style, clock and time zone per user** (Settings → Appearance → Localization). A user signed in with their own account (Business Mode or SSO) keeps their own choices, and they follow them to every browser they sign in to, so teams on several sites each see their own time and language. Without a user account (Admin PIN) the choices are this server's defaults, as before. New: a **time zone** selector (default: the browser's own) and a **yyyy-mm-dd (ISO)** date style. Dates across the app follow the chosen zone, including places that used to show raw UTC timestamps (session log, automation and gateway history, imports, RMM update scans, script runs, report schedules). The server checks the values (`/api/v34/business/prefs`), and `/api/v34/business/me` now returns them, so they apply as the page loads.
- **File manager for endpoints** (**Files** button on the endpoint page, in Remote Desktop and in the Web Terminal). Two columns: *This computer* (a folder you open in Chromium-based browsers, or files you choose elsewhere) and the endpoint's drives and folders. → copies the selected files to the open remote folder, ← copies remote files to this computer (into the open folder, or as downloads). Files are sent in 512 KB chunks and written to `<name>.lannoc-part` until the last chunk arrives, so an interrupted copy never leaves a half file under the real name. It only copies (plus *New folder*): nothing is moved or deleted, and you are asked before a file is replaced. Needs RMM scripting permission for the endpoint's customer, Remote Exec on the agent and a fresh Admin PIN step-up; each completed copy is written to the RMM audit log and the session shows up in the session log. Windows uses the agent's new `fs-helper` (the agent now reports the features it has, so the button is disabled with a hint on older agents); Linux and macOS use a short-lived Python relay like the Web Terminal, with the same TLS pinning.
- **Restart button on the endpoint page.** Restarts the computer 60 seconds after the agent receives the command (Windows `shutdown /r /t 60`, Linux / macOS `shutdown -r`), so the result is still reported. It always asks for a fresh Admin PIN or SSO sign-in, needs the scripting permission and Remote Exec, and is recorded in the audit log.
- **SSO as step-up verification.** When SSO is set up, Remote Desktop, the Web Terminal, scripts and restarts can be confirmed by signing in again at the identity provider (forced fresh sign-in, same user only) instead of with the Admin PIN. Step-up is now also required when only SSO, not an Admin PIN, is configured.
- **Session log & recordings** (replaces "Session Replays", which never recorded anything). One searchable log, also reachable per endpoint through **Session log** on its page, of:
  - **Web Terminal sessions**, recorded and playable in the browser (play / pause, 1× / 4× / 16×, seek), with the list of commands typed. Lines typed at a password prompt (sudo, ssh, ...) are stored as `••••••••`. Recordings are kept for the newest 300 sessions, 5 MB each at most.
  - **Manual script runs** from the script panel and group / customer runs: who ran which script where and when, with its output and exit code.
  - **Remote Desktop access**: who connected, when, for how long, the reason given, and whether the user was asked for consent. Screens are not recorded.
  Viewing the log needs the agent admin permission.
- **Commands start right away.** Agents 5.10.8+ keep a wake connection to the server (a long poll on `/api/v56/rmm-agent/wake`). When a command, restart, Remote Desktop or terminal session is queued, the agent checks in within a second or two instead of at its next 30-second check-in. Older agents and servers keep working as before.
- **Progress for diagnostics scans.** *Refresh Processes* and *Scan Software / S.M.A.R.T. / Encryption* now show whether the scan is queued or running, with a progress bar, and the panel refreshes itself when the results arrive.
- **Software inventory is scanned when a device is added.** Every newly enrolled Windows or Linux endpoint with Remote Exec gets an automatic first scan of installed software, disks and encryption status, shown in its history as "[Onboarding] Scan software inventory". This first scan does not escrow BitLocker recovery keys; that stays a manual action.
- **Enrollment token without expiry for Autopilot / MDM.** A new token option for Windows Autopilot, Intune, Jamf and similar tools that install the agent while preparing new devices, often months after the profile was made. A warning explains why it is only for that use: anyone who has the token can enroll devices until it is revoked. The token list marks such tokens as never expiring.

### Changed
- **Command history is paged**: the endpoint page shows the 10 newest commands with Newer / Older buttons, and the server keeps the last 100 commands of every endpoint (instead of 200 shared by all), so a busy endpoint no longer pushes the history of the others out.

### Fixed
- **macOS RMM Agent Installer (`lanmap_rmm_agent.py`)**: Fixed unbound `$srv` bash variable on line 21 of `generate_macos_installer_sh()` (`($srv)` → `({srv})`).
- **macOS Web Terminal (PTY) Relay (`lanmap_rmm_agent.py`)**: Added `/Library/Application Support/LAN-NOC/agent.json` to the PTY relay config search list, used `/var/root` + `/bin/zsh` on macOS, and probed Homebrew/framework `python3` paths under `launchd`.
- **File Manager HTTP Hint (`lanmap-v55.js`, 31 languages)**: Clarified when local folder browsing (`showDirectoryPicker`) is unavailable due to plain HTTP (`!window.isSecureContext`) vs. browser support.
- **Remote Desktop follows you to the desktop after you sign in.** Signing in on the sign-in screen of a computer where nobody was signed in made Windows start a new session for the user. The remote desktop helper stayed in the old session, so the viewer stuck at *cannot be captured (desktop: Winlogon)* until you reconnected. The helper now notices within 3 seconds that the screen moved to another session, starts a helper there for the same connection, and the viewer carries on with the desktop.
- **Remote Desktop full-screen bar:** the *Quality* label and its menu line up with the buttons.
- **Reboot pending on RMM assets.** Agents report when the operating system waits for a restart:
  - Windows: Windows Update, component servicing, or a computer rename.
  - Linux: `/var/run/reboot-required`, or `needs-restarting -r`.

  It shows as *↻ Reboot pending* (the tooltip gives the reason) in the RMM list and the endpoint view, as a problem on /mobile, and as a column and count in the Patch Summary report. Older agents keep showing nothing until they are updated.
- **Subnet calculator on /mobile** (Devices tab). It starts with the LAN's subnet and takes `IP/prefix` or `IP mask`. It shows network, mask, wildcard, host range, broadcast and usable hosts (correct for /31 and /32), how many known devices are in the range, and the first addresses no known device uses.
- **/mobile rebuilt around what needs doing.** Several parts of the old page never worked:
  - The RMM fleet called an endpoint that doesn't exist, so it was always empty, and its badges read the wrong fields.
  - *Check Outages* called another endpoint that doesn't exist.
  - The PIN button crashed.
  - *Urgent* tickets were silently saved as *Medium*, and the Incident/Change choice was dropped.
  - *Smart Plugs* was a card that nothing ever filled.
  - A scanned QR label only searched RMM agents, so a switch or cable label found nothing.

  The page now has four tabs:
  - **Overview:** online, offline, unknown and agents-online counts, plus one *Needs attention* list in order of urgency: packet storms waiting for approval (with *Isolate port*), infrastructure that is offline, tickets that are critical or past their SLA, and agents that have antivirus off, a disk over 90% or security updates waiting. It also shows recent online/offline changes and automation flows, which now ask before they run.
  - **Devices:** search by name, IP, MAC, vendor or room, with offline devices first. Tap a device for its details, *Wake (WoL)* and *Ticket*. QR labels open the device here.
  - **Fleet:** RMM endpoints with CPU, RAM, fullest disk, encryption and problems, problems first, with customer and site.
  - **Tickets:** create a ticket with a real priority, see open tickets, alerts and the test alert.

  The tab badges count what needs attention, and the page is translated into all 31 languages.
- **The RMM agent list follows the signed-in user's role.** `/api/v56/rmm-agent/list` returned every agent and command to anyone who passed the login gate. It now needs the RMM *view* permission, and a role limited to some customers only gets those customers' agents and their commands.
- **Search All finds settings.** It only knew a fixed list of 15 settings cards on the server, and 6 of those no longer existed. It now searches all settings cards (about 100) in the page, the same way the search inside Settings does: by title first, then by everything on the card. A result opens the category the card is really in and highlights the card.
- **/status: settings on the page itself, locked with the Admin PIN.** The ⚙ button at the bottom right asks for the Admin PIN, then lets you set:
  - the page title;
  - what to show: all devices, critical and infrastructure only, online only, offline only, or only the devices you tick;
  - whether to list online and offline devices, and whether to show IP addresses (off by default, since the page can be public);
  - the most devices to show;
  - per device, whether it is shown or excluded, with a search box.

  The page no longer reloads every 30 seconds while the settings are open. Before this, the settings were only on the *Status Page* card under Settings › Alerts, Backups & Reports, where they were hard to find.
- **/status shows real history.** The "30-day history" bars were made up: all green, with the last two red if the device was offline now. LAN NOC now samples every device's state every 5 minutes and keeps 31 days, so the bars show real days (green, amber for a partly-down day, red, grey for no data) with a 30-day uptime %. Devices that were never scanned show *Unknown* instead of *Operational*. Only current and upcoming maintenance windows are listed, with their times. The IP column, which read a field that devices don't have, now uses the device's first IP when IPs are switched on.
- **One report library, with schedules that run.** The Scheduled Reports Center saved schedules but nothing ever ran them, so no scheduled report was ever sent. The report library now sits inside *Automated Reports & Email* and replaces the separate Scheduled Reports Center card and the Unified Report & Export panel. It has every report: the network PDFs, the Executive Health report, the asset register, the compliance pack, and the seven RMM reports. Open any of them now, or e-mail a set of them every day, week or month at a set hour (UTC), optionally for one customer and to recipients of the schedule's own. Each schedule shows its last send and any error, has *Send now*, and is retried hourly after a failed send. The Health Report and the Runbook Binder are built in the browser, so they can only be opened, not e-mailed.
- **Reports show what the role may see (security).** RMM reports had no permission check and ignored the role's customers, so any signed-in user could get every customer's patch, encryption and audit data. They now need the role's RMM permission (Agent Admin for the audit and terminal reports, Endpoint Updates for patches, RMM view for the rest). A role limited to some customers only gets those customers, and the audit report is now filtered by customer too. The Compliance & MSP Audit Pack holds the whole topology and now needs an administrator, like backups.
- **Report e-mail could send the mailbox password unencrypted (security).** When an SMTP server did not offer STARTTLS, the error was ignored and the password sent in clear text. That is now refused, with a message to use port 465 or a server with STARTTLS. Connecting a Gmail / Microsoft 365 mailbox now needs an administrator and uses a one-time sign-in state, so nobody can make the server send reports from their own mailbox.
- **Report contents fixed.**
  - **Patch summary:** endpoints that were never scanned for updates show *Not scanned* instead of *Up-to-Date*.
  - **Disk health:** S.M.A.R.T. shows *No data* when there is no hardware scan, instead of *OK*.
  - **Encryption:** encryption also uses the heartbeat's BitLocker state and counts *unknown* separately, instead of as unencrypted. "No escrow key" now only counts encrypted endpoints.
  - **OS end-of-life:** uses support end dates, including Debian 11, which reached its end in August 2026. It warns six months ahead, and no longer flags Windows 11 that reports itself as "Windows 10".
  - **Executive summary:** says *online now* instead of a made-up uptime, shows *n/a* instead of 100 % when there is nothing to measure, and counts tickets from the last 30 days.
  - **Audit report:** lists the newest events, not the oldest.
  - **Network report:** shows WAN latency, which was never filled in, and drift lines show the IPs and what changed instead of "()". The XML only has the sections the PDF has.
  - **Exec Report:** finds risky open ports, which it looked for under the wrong name, and counts only maintenance windows running now.
  - **Compliance pack:** the health findings were always empty and graded 100 / A+ because the arguments were swapped. Its TLS and incident-response checks always passed. The online count no longer counts unknown devices.
  - The *Runbook Binder* button did nothing; it opens the binder again.
  - The automatic network report retries an hour after a failed send instead of a day or a week later.
- **AI summaries of Web Terminal sessions and script runs.** In the RMM session log, *Summarise with AI* sends the session's transcript to the Local AI server (Ollama or OpenAI-compatible, Settings › Local AI & Copilot). The transcript is the commands typed, with password entries masked, plus the output. The AI writes a short list of what was done and the result, and this is kept with the session and can be searched. An optional switch writes the summary automatically when a terminal session ends. Summaries are marked as AI-written; the recording stays the record. Remote Desktop screens are still not recorded, so there is nothing to summarise there.
- **Web Terminal Usage report** in the Scheduled Reports Center: sessions from the last 30 days with user, endpoint, duration, number of commands and the AI summary, filterable per customer. Only users with the *Agent Admin* permission can run it, as with the session log.
- **Fixed: NetBrain and the root-cause correlator never used Local AI.** Both read the Ollama address from a settings key that nothing writes, so the Local AI step was always skipped. They now use the Local AI settings when Local AI is switched on and uses Ollama.
- **Edge NPU sidecar settings moved to Settings › Local AI & Copilot.** The sidecar URL used to be a bare field on the NetBrain card on the Audit tab. NetBrain's results stay on the Audit tab, which now has a Settings button. The AI settings add a switch to turn NetBrain on or off (on by default, as before; when off, its card is hidden and nothing is analysed) and the minimum confidence for suggestions, which could not be set in the UI before.
- **RMM roles are tied to the signed-in user (security).** The server took the RMM role (user group) from a request header the browser sets from the *Role* menu, so with Business Mode or SSO any signed-in user could choose the Admins role. The server now decides: each RMM role lists the sign-in groups that may use it (Business Mode security groups, or the groups SSO maps users to). By default Administrators → Admins, Network Engineers → Tech, Operators → Support, Viewers → Viewer. A user gets only those roles; a user in none of them has no RMM access. Map other groups under **RMM > User Groups > Sign-in groups**. The Role menu offers only the user's own roles. With only an Admin PIN (or an API key) nothing changes: that is the administrator, who may pick any role.
- **The real user is recorded.** Remote Desktop, Web Terminal, scripts, restarts and step-ups were logged under the group ID (`ugrp_admins`) the browser sent. The server now records the signed-in user (Business Mode / SSO), or "Admin PIN".
- **Typed Web Terminal commands were never logged**: Enter was dropped while rebuilding the typed lines, so the audit transcript held output only. Typed lines are now recorded, with lines typed at a password prompt masked.
- **Running a script on a group or customer** (`/api/v56/rmm-agent/dispatch-target`) did not check the scripting permission or ask for step-up verification, unlike running it on one endpoint. It now does both.
- **Merge / link endpoints**: the dialog has search instead of ID fields: find endpoints by hostname, IP address, customer or ID and LAN map devices by name, IP or MAC address, with likely matches (same hostname, IP or MAC) suggested first. Linking now stores the device on the endpoint and shows it on the endpoint page; before, the link was written to a file the LAN map does not use. Merge and unmerge no longer race with agent check-ins, which could lose changes, and both are recorded in the audit log.
- **Windows endpoints went offline during long jobs such as installing all updates.** The agent ran each command inside its check-in loop, so no heartbeat was sent until the job ended and the server marked the endpoint offline after 3 minutes. Agents now run commands in the background and keep checking in; the time limit sent with each command is enforced (the script and its child processes are stopped), update installs get 60 minutes, and the server waits for each command's own time limit before marking it timed out. Agent self-updates wait until no command is running. Applies to the Windows / Rust agent and the Python agent.
- **Remote Desktop and Web Terminal need agent 5.10.7 or newer.** Older agents start the remote desktop helper in the wrong session (black or blue picture), cannot send Ctrl+Alt+Del and do not run as a Windows service. For such endpoints the buttons are disabled, and the endpoint page says which version is installed and that the agent needs an update first. The server refuses these sessions for older agents as well.

## [5.10.7] — 2026-12-14

### Added
- **Virtual display option for Windows computers without a monitor**: when generating a Windows install command, tick **Install a virtual display** (or pass `/TASKS="virtualdisplay"` to the Inno Setup installer). Headless servers, VMs and mini PCs often have no screen for Windows to draw, so remote desktop stays black or tiny. The option installs the free Virtual Display Driver (MIT licence) after the agent: a fixed release whose SHA-256 and signature are checked first; Windows then sees a monitor. Off by default, because a computer with a monitor would get an extra, invisible screen. A failure there never stops the agent install.

### Changed
- **The Windows agent is now a real Windows service** (`LANNOCAgent`, LocalSystem, automatic start, restarts after 5 s / 10 s / 30 s on failure) instead of a SYSTEM scheduled task. Task Scheduler kept the agent in a job object, which made Windows refuse to start the remote desktop helper in the user's session, and it did not restart the agent after an update. A service is how Windows expects such an agent to run, and `Ctrl+Alt+Del` (`SendSAS`) is documented for services.
- **Existing agents move to the service on their own** after updating: the copy running as the scheduled task registers the service, starts it, checks it is running, and only then deletes the task and hands over. If any step fails it keeps running as a task, so an endpoint is never left without an agent. A system-wide lock makes sure only one copy talks to the server at a time.
- The one-line installer and the Inno Setup installer register the service (the Inno Setup service could not start before: the agent did not answer the Service Control Manager).

### Fixed
- **The tray icon was random pixel noise**: every image in `lannoc-agent.ico` was stored as PNG, which the tray (Windows PowerShell / .NET Framework) drew as raw pixels. The icon now stores 16–64 px as bitmaps, the tray reads PNG images inside `.ico` files correctly (also for custom branding icons), and agents replace the old icon file.
- **Remote desktop showed a black picture** (5.10.6): when the normal SYSTEM start was refused, the helper was started under `winlogon.exe`, but Windows kept it in the hidden services session (session 0), which has no screen. The real cause of the refusal was the server's launch script: PowerShell's `Start-Process -Wait` puts the child in a job object that may not start processes in another session. The launch script now starts it without that job, and the agent, when it is in such a job anyway (older servers), uses `winlogon.exe` only as a stepping stone to start itself again outside the job, then moves the helper into the user's session. A helper that lands in the wrong session is stopped instead of showing a black picture.
- **Send Ctrl+Alt+Del still did nothing**, even with the policy allowing it: Windows only accepts it from session 0, and the remote desktop helper runs in the user's session to see the screen. The helper now asks the agent service to send it.
- **Black remote desktop picture until someone clicked**: when the computer's power settings had switched the screen off, the capture stayed black. The helper now switches the screen on when a session starts and keeps it on while the session runs.
- The helper now reports which step of the screen capture failed and the Windows error code (for example `BitBlt (error 5)`: an RDP session whose window is closed or minimized is not drawn by Windows).
- **Fix Headless Display never installed the virtual display**: it ran the first `.exe` of the driver's latest release, which is now a 111 MB control program and not a silent installer. It now uses the same checked driver install as the installer option.
- About / Licenses lists the Virtual Display Driver (MIT) as an optional component, and the agent's `base64` and `jpeg-encoder` crates.
- The remote desktop window explains when the picture is missing because the session is an RDP session Windows is not drawing (window closed or minimized), and otherwise shows the failing capture step.
- **A force update could downgrade an agent** that was newer than the release the server knew about, for example a test build. Force update now never installs an older version, and a request for an agent that is already up to date is cleared.

## [5.10.6] — 2026-12-14

### Fixed
- **Remote desktop helper could not start as SYSTEM** (`CreateProcessAsUserW failed: 5`, access denied), so the session fell back to a helper running as the signed-in user, without lock screen, sign-in screen or Ctrl+Alt+Del. The agent runs as a scheduled task, and Task Scheduler keeps its processes in a job that may not start processes in another session. The agent now first asks to leave that job, and otherwise starts the helper as a child of `winlogon.exe` in the user's session, which runs as SYSTEM and also works on the sign-in screen with nobody signed in. If every method fails, the launch output lists each error.
- **Send Ctrl+Alt+Del did nothing**: Windows ignores software Ctrl+Alt+Del unless the policy `SoftwareSASGeneration` allows services to send it, and it is off by default. The helper (running as SYSTEM) now turns on the "services" bit of that policy the first time the button is used; other bits are kept. When the helper runs as the signed-in user, the button explains why it cannot work.

## [5.10.5] — 2026-12-14

### Added
- **Cancel queued RMM commands**: a command still waiting for the endpoint's next check-in now has a **Cancel** button in the endpoint's command history, plus **Cancel all queued** when more than one is waiting. A command the endpoint has already received cannot be recalled and stays as it is. Cancellations are kept in the history and the audit log.
- **Remote desktop quality setting**: choose Low, Balanced, High or Full resolution in the remote desktop window. In fullscreen, a small bar with the setting, Ctrl+Alt+Del and Exit fullscreen appears when the mouse reaches the top edge. The choice is remembered in the browser and can be changed during a session.

### Fixed
- **Blurry remote desktop**: the helper now tells Windows it handles display scaling, so screens set to 125 % or 150 % are captured at their real resolution instead of a shrunken copy. The default picture is also sharper (JPEG quality 75 instead of 62).
- **Remote desktop showed a blank blue picture on the lock screen after the user approved the session**: the approval box ran on the capture thread, and Windows never lets a thread that has opened a window switch to the lock-screen desktop. The box now runs on its own thread.
- **Remote desktop could not start as SYSTEM on some computers**, so a helper running as the signed-in user was used instead: it cannot show the lock screen and cannot start when nobody is signed in. The agent now switches on the Windows privilege it needs (SeTcbPrivilege) first, the launch command's output records why the SYSTEM start failed, and the remote desktop window explains a blank picture instead of only showing a dark screen.
- **Remote desktop opened a terminal window on the remote computer**, and closing it ended the session. The helper now hides and detaches from that window as soon as it starts.

## [5.10.4] — 2026-12-14

### Added
- **Mass deployment tokens**: besides the single-use 15-minute token, the installer can now create a reusable token valid for 1 hour, 8 hours, 24 hours or 1 week, for GPO/Intune rollouts and migrating customers from another RMM. Active ones are listed with how many devices enrolled, and can be revoked; each agent records which token enrolled it.
- **Windows agents list missing updates themselves**: a Windows Update search runs in the background right after the agent starts and every 6 hours, so new agents show missing updates within minutes, also without remote script execution.

### Fixed
- **Missing Windows updates disappeared again**: Windows agents sent an empty update list with every heartbeat, which wiped the results of the update scan about 30 seconds later. The server now ignores an empty list unless the agent reports that it actually scanned.
- **Tray icon showed a Windows shield instead of the LAN NOC logo**: the Docker image did not include `lannoc-agent.ico`, so the installer could not download it. The image now ships it, and the Windows agent writes its built-in copy if the file is missing.
- **Remote desktop fullscreen** now fills the screen (the picture was kept at its sent size), and clicks map correctly around the black bars.
- **Remote desktop on a locked PC with consent required** no longer hangs: the consent prompt cannot be shown there, so the session ends at once with an explanation. Unattended sessions (Server role, consent off) reach the sign-in screen as before.

## [5.10.3] — 2026-12-14

### Fixed
- **Windows agent stopped after updating itself**: the agent exits after replacing its binary and relies on the service manager to start the new one. systemd and launchd do; the Windows scheduled task does not restart a program that exits normally, so a Windows agent stayed offline (still listed with its old version) until the next reboot. It now starts the task again a few seconds after exiting. Agents updated from 5.10.2 or older still need one manual start (`Start-ScheduledTask -TaskName LANNOCAgent`) or a reboot.

### Added
- **Python agent with a one-line installer** (`lannoc-rmm-agent.py`, new): for Linux devices without a native agent build (MIPS, PowerPC, RISC-V, very old distros, routers with Python 3.6+). Choose "Other Linux (Python agent)" when generating an installer. It uses the same protocol and signature checks as the native agent (telemetry, signed scripts, web terminal, uninstall), honours the certificate pin, installs as `lannoc-rmm.service` under systemd, as a procd service on OpenWrt, or via cron elsewhere, and replaces any other LAN NOC agent on the device. It updates itself from the LAN NOC server (signed and SHA-256 checked) and reports `<version>-py`; servers never send it a native binary.
- **Docker image** now includes `lannoc-agent.py`, so the remote probe download (`/api/v52/probe/script`) works in Docker too.
- **Agent for 32-bit Raspberry Pi OS** (`lannoc-agent-linux-armv6`): runs on every 32-bit Pi, including the Pi Zero / Zero W. The Linux one-liner picks it on `armv6l`/`armv7l`, replaces the legacy Python agent (`lannoc-rmm.service`) if present, and these agents get auto-updates. The release build runs it on an emulated Pi Zero CPU before publishing.

## [5.10.2] — 2026-12-14

### Fixed
- **RMM agents stuck on "5.8.4"**: the agent's own version (`agent-rust/Cargo.toml`) was never bumped after 5.8.4, so every agent built since reported 5.8.4, also right after a fresh install. Force update could never finish, and with auto-update on, agents downloaded and restarted on every check-in. The release workflow now stamps the release tag into the agent before building, `Cargo.toml` follows `APP_VERSION`, and a test fails if they differ.
- **Update loops**: the server no longer sends the same agent binary to the same agent again within 6 hours (Force update still sends it once), and the agent skips an update whose file matches the binary it is already running.
- **macOS agents** are now included in auto-update.
- **Release agents missing**: both macOS agents are built on one Apple Silicon runner, every build job has a timeout, and the other platforms are attached to the release even when one fails. A manual run of the agent workflow with a tag builds and attaches agents for an existing release.

## [5.10.1] — 2026-12-14

### Changed
- **Web terminal is a real terminal** (`lanmap-term.js`, new): type directly in the window instead of a separate input box. Colours (16/256/true colour), cursor control, full-screen programs (`top`, `htop`, `less`, `nano`, `vim`, `tmux`), line-drawing characters, wide characters, scrollback, copy (select + Ctrl+C / Ctrl+Shift+C) and paste (Ctrl+V, bracketed paste) all work, and the window size is passed to the shell. Keystrokes and output are long-polled instead of polled every 0.65 s, so typing echoes at once.
- **Remote desktop: type straight on the remote screen**: the "Send Keys" text box is gone. Click the screen and type; characters are sent as Unicode, so they no longer depend on the remote keyboard layout (å, €, AltGr symbols). Ctrl+V pastes your clipboard on the remote computer, and text copied there comes back to your clipboard.
- **Remote desktop is faster** (needs the agent from this release): clicks and keys are applied by a separate input thread instead of after each frame upload, only changed frames are sent, screens wider than 1920 px are halved, and the frame rate rises to about 8 fps while you work (3 fps when idle). The browser long-polls for frames instead of fetching the whole frame every 0.65 s.
- **Admin PIN minimum length**: 4 characters on dev builds, 6 on releases (was 8). The server reports it and the setup page and Settings follow it.

### Fixed
- **Remote desktop mouse buttons**: the server rejected `mousedown`/`mouseup`, so clicking and dragging did nothing.
- **Web terminal closed after 5 minutes even while in use**: the relay on the endpoint used a fixed end time; sessions now end only after the idle timeout or when you disconnect.
- **Escape closed the terminal / remote desktop window** instead of reaching the program (vim, dialogs on the remote computer).
- **Disconnect left an empty window open**.
- **Web terminal relay accepted any TLS certificate**: it now checks the agent's pinned server fingerprint (`pin_sha256`), or verifies the certificate normally when no fingerprint is set.

## [5.10.0] — 2026-12-14

### Added
- **Nokia SR OS / SAS-OS devices over SNMP (`nokia_client.py`)**: new "SR OS / SAS-OS (SNMP)" mode in the Nokia integration for 7210 SAS (e.g. SAS-S), 7250 IXR-e/-s/-r/-ec/-X, 7705 SAR and 7750 SR. Polls several devices at once (comma-separated hosts, SNMP v2c read-only community, stored like a password) and records model, release, uptime and every physical port with state, speed and description. LLDP neighbours between the devices become confirmed map links with port names. Only standard MIBs are used (MIB-II, IF-MIB, LLDP-MIB), so no Nokia MIB files are needed. 7250 IXR models that run SR Linux keep using SR Linux mode.
- **Devices attached to Nokia ports**: SR OS mode also reads each device's MAC address table (BRIDGE-MIB / Q-BRIDGE-MIB), ARP table and LLDP neighbours (with management IPs). Every map device is linked to the exact port it is plugged into (matched by MAC, or by IP through ARP); ports facing another switch are skipped so hosts are not pinned to uplinks. LLDP neighbours and hosts with an IP that are not on the map yet are offered for import and placed below their switch; MAC addresses without any known IP are only counted. When a device moves to another port, its link follows.
- **SNMP GETBULK (`snmp_client.snmp_bulk_walk`)**: walks large interface tables in a few requests instead of one per row.

### Fixed
- **Translations for the v5.9 security changes**: the first-run setup page and the new Admin PIN / sign-in messages were English only. All their text now lives in the language packs (33 new `ui.setup*` / `ui.auth*` keys in all 31 languages); server messages are translated through `LanMapI18n.translateMsg`, like the existing AI errors.
- **Setup page language**: it uses the language already chosen in LAN NOC, otherwise the browser's language, and has a language picker. The choice carries over to the app after setup.
- **"New Admin PIN (min 8 characters)" label**: its translations still matched the old "min 4" text, so it showed in English in every other language.

## [5.9.1] — 2026-12-14

### Changed
- **First-run setup page (`setup.html`)**: you now choose the Admin PIN first; the setup token comes last, under "Confirm this is your server", with a short explanation of what it is and why it's needed, plus a "Where do I find it?" list for Docker, Linux packages and the Windows app. When the token arrives in the link (the Windows app opens it that way), it's filled in and folded away. A wrong or missing token opens the field again with a clear message.

### Added
- **Windows installer built in CI**: `LAN-NOC-Setup-<version>.exe` (PyInstaller + Inno Setup, per-user install, data in `%LOCALAPPDATA%\LAN NOC`) is built, smoke-tested and attached to each release with a SHA-256 checksum file. WinGet submission now waits for it.
## [5.9.0] — 2026-12-14

Security hotfix release. **Upgrading locks the instance until an Admin PIN is set**: open the web UI and enter the one-time setup token from the server log (`docker logs <container>`, `journalctl -u lannoc`) or `DATA_DIR/setup-token.txt`.

### Security
- **Mandatory Admin PIN (`serve_map.py`, `setup.html`)**: new installs and upgrades without a PIN start locked behind a one-time setup token. The PIN (min. 8 characters) can be changed but no longer removed, and `/api/auth/unlock` no longer issues tokens when no PIN is set. Auth endpoints are rate limited.
- **Require Sign-In now works and is on by default**: v5.8.9 never loaded the setting into memory, so the toggle had no effect. It now also covers `/topology.json`, `/metrics` and `topology-data.js`. Reads use an HttpOnly, SameSite=Strict session cookie; tokens in `?token=` are no longer accepted. Admins can still switch it off.
- **CORS**: removed `Access-Control-Allow-Origin: *` and `Access-Control-Allow-Private-Network`. Cross-origin access is opt-in per origin via `LANMAP_CORS_ORIGINS`. Cross-site POSTs are refused.
- **`serve-map.ps1`**: no CORS/PNA headers, loopback `Host` only (DNS-rebinding guard), PIN required on every POST.
- **Uploaded images** are served with a sandboxing Content-Security-Policy (the SVG sanitizer could be bypassed).
- **MAC vendor lookups** send only the OUI prefix to maclookup.app / macvendorlookup.com, not the full MAC.

### Fixed
- Onboarding multi-site / enterprise demo failed with `501 Unsupported method ('{}GET')` (unread POST bodies on keep-alive connections).
- Floor selector now filters the map by floor and sits on the left of the canvas instead of over the sidebar.
- Enterprise demo: links render and devices sit inside their blueprint rooms; opens on HQ 1F.
- RMM: release auto-refresh crashed (`fetch_latest_agent_release` undefined); a duplicate `_SAFE_PKG_RE` overrode the strict update-ID pattern; scripts with non-ASCII text failed agent signature checks.

### Changed
- The sample `topology.json`, `topology-data.js` and `public-ip-history.json` are synthetic. Docker images seed new installs from `demo-topology.json`; `.deb`/`.rpm` packages no longer ship `topology-data.js`. CI blocks non-synthetic addresses in sample data.
- If your install was first started from an image before 5.9.0 and you never replaced the map, delete `topology.json` in your data folder to drop the old sample.
## [5.8.9] — 2026-12-14

### Added & Improved
- **RMM Deep Endpoint Control & Fleet App Store (`lanmap-v59.js`, `lanmap_v59_features.py`)**:
  - Fixed empty agent dropdowns across all 6 Deep Endpoint Control tabs (`/api/v55/rmm-agent/list` → `/api/v56/rmm-agent/list`) and fixed `_queue_agent_cmd()` to call `dispatch_signed_command()`.
  - Added a live **Device & Group Search Bar** (`#v59-dc-search`) to filter endpoints/groups quickly across large fleets.
  - Added **OS / Role / RMM Group targeting** plus **Custom Package Quick Install** (`winget` / `choco` / `apt` / `brew`) and **+ Add to Catalog** in the Fleet App Store.
- **Agent Onboarding Automations — Install Apps (`lanmap_rmm_agent.py`, `lanmap-v55.js`)**:
  - Added **`Install Apps (winget / choco / apt / brew)`** onboarding action type with package manager selector, custom package IDs, and Software Catalog quick-select checkboxes (with automatic Chocolatey bootstrap on fresh Windows hosts).
- **Windows Remote Desktop — Fix Headless Display Progress Modal (`lanmap-v55.js`, `lanmap_rmm_agent.py`)**:
  - Added a live progress popup modal with step status, agent output log, and a 1-click **Reconnect Remote Desktop** button.
  - Added direct GitHub Releases `VirtualDrivers/Virtual-Display-Driver` fallback (PowerShell 5.1-safe, no `winget` required on Windows Server).
- **Linux / macOS Web Terminal (PTY) Polish (`lanmap-v55.js`)**:
  - Stripped raw ANSI / VT100 / bracketed-paste (`[?2004h`) escape sequences from Web Terminal output.
  - Added the 20–30 second connecting patience disclaimer (translated across all 31 languages).

### Fixed
- **RMM & Campus Tab Layout (`lanmap-v55.js`, `lanmap-v63.js`, `network-map.html`)**:
  - Fixed the main map (`#map-view`) remaining visible underneath RMM and Campus views.
  - Moved **Session Replays** and **Merge / Link Endpoints** permanently into the RMM header toolbar (always visible on first click).
  - Rendered **Standalone Network Probes (`Probe Only`)** directly inside the left Endpoints column as regular endpoint cards with a `Probe Only` badge.
  - Fixed Probe Guide bullet list alignment (`padding-left: 18px`).

## [5.8.8] — 2026-12-14

### Fixed
- **RMM Tab Hotfix (`lanmap-v55.js`, `lanmap-bundle-enterprise.js`)**:
  - Removed a stray closing brace `}` in `openRemoteDesktopModal()` that caused a JS `SyntaxError` in `lanmap-bundle-enterprise.js` and prevented the RMM tab from initializing.

## [5.8.7] — 2026-12-14

### Fixed
- **Windows Server Patch Scan Timeout Fix (`lanmap_rmm_agent.py`, `lanmap-v55.js`)**:
  - Switched Windows Update scanning to async `BeginSearch()` with a 75-second ceiling and instant fallback to the local Windows Update cache (`$searcher.Online = $false`) so slow Microsoft Update syncs never time out the scan.
  - Bounded `winget upgrade --source winget --accept-source-agreements --disable-interactivity` inside a strict 20-second `Process.WaitForExit(20000)` timeout (preventing `NT AUTHORITY\SYSTEM` `msstore` hangs).
  - Raised `scan_agent_updates` timeout and UI poller window to 240 seconds.

## [5.8.6] — 2026-12-14

### Added & Fixed
- **Windows Remote Desktop Pro — Native Cursor, Real Drag-and-Drop & Smart Headless Fix (`lanmap-v55.js`, `agent-rust/src/win_rd.rs`)**:
  - Switched viewport cursor from `crosshair` to native `default` arrow and disabled browser image drag ghosting.
  - Added full `mousedown` / `mousemove` (55 ms drag throttle) / `mouseup` forwarding (`LEFT`/`MIDDLE`/`RIGHT`) in both the browser viewer and Rust `win_rd.rs` for true window dragging, file drag-and-drop, and text selection.
  - Added conditional **Fix Headless Display (`tscon` + Virtual Display Driver)** button in the RD toolbar — hidden by default and auto-shown only on solid deep-blue/black fallback frames or 15 s timeout (translated across all 31 languages).
- **Linux / macOS Web Terminal (PTY) Relay Fix (`lanmap_rmm_agent.py`)**:
  - Fixed silent `NameError` (`queue_signed_command` → `dispatch_signed_command(..., inject_sdk=False)`), detached the Python PTY relay with `nohup ... </dev/null`, set controlling TTY (`TIOCSCTTY`) + `TERM=xterm-256color`, supported both Rust & Python agent configs, and allowed self-signed HTTPS.
- **Rust Agent Self-Update Hardening (`agent-rust/src/main.rs`)**:
  - Upgraded `apply_signed_self_update()` to a dedicated 120-second download client and added explicit `journalctl` error logging on download/verification failures.
- **Map Node Hover Tooltip & Collapsible AI Script Assistant (`lanmap-v28.js`, `lanmap-v55.js`)**:
  - Gave `.v28-hover-tip` a solid opaque theme background (`var(--panel, #0f172a)`) with `backdrop-filter: blur(10px)` and themed Lucide SVG icons so map nodes never bleed through.
  - Collapsed **AI Script Assistant (Local Ollama)** in RMM by default with **`Click to expand ▾`** and auto-hid it when Local AI is not enabled in Settings.

## [5.8.5] — 2026-12-14

### Added & Fixed
- **Unhid 6 Settings Cards & Added MSP Tab Visibility Toggle (`lanmap-v61.js`, `lanmap-v62.js`, `lanmap-v59.js`, `lanmap-v57.js`, `network-map.html`)**:
  - Removed stale inline `style="display:none"` from **Default Home View (MSP Command Dashboard)**, **Green Energy Power Scheduler**, **Air-Gapped Offline Bundle**, **Internal Private CA**, **Third-Party App Auto-Patching**, and **MXToolbox/DNSBL** cards so they appear reliably in the Settings Hub, and added a synced **MSP** checkbox directly in **Top-Bar & Sidebar Feature Visibility**.
  - Categorized **Checkmk REST API v1** under **Telemetry & Metrics** and **Scheduled Reports / Active-Passive HA** under **Alerts, Backups & Reports** instead of falling back to Appearance & Map.
- **`/status` Device Filtering, Online Visibility & Full 31-Language Translation (`lanmap_v39_features.py`, `lanmap_v50_features.py`, `lanmap-v50.js`)**:
  - Added Filter Mode (`All Devices`, `Online Only`, `Offline Only`, `Critical / Core Only`, `Custom Selection`), `Show Online` / `Show Offline` toggles, configurable `Max Devices` (`1–500`, default `100`), and a searchable per-device Include/Hide checklist under **Settings → Alerts, Backups & Reports → Status Page**.
  - Fixed `/status` heading key and translated all `/status` labels (`Operational`, `Offline`, `Online`, `Updated`, `All Systems Operational`, etc.) across all 31 languages.
- **Inbound Flow Webhooks Delete Action (`lanmap_v43_features.py`, `serve_map.py`, `lanmap-v43.js`)**:
  - Added `POST /api/v43/flow-webhooks/delete` and a red **Delete** button with 31-language confirmation to remove inbound webhook triggers without deleting the Visual Flow itself.
- **Deep TCP Port Scanner Instant Dual Progress Bar (`lanmap-noc-plus.js`)**:
  - Added immediate animated progress bars (overall fleet progress + active host 1–65,535 port progress), Start button locking, and clean error reporting.
- **Themed `/mobile` Admin PIN Modal & Rack Thermal Layout (`mobile.html`, `lanmap-v63.js`)**:
  - Replaced native browser `prompt()` in `/mobile` with a themed dark-mode Admin PIN modal.
  - Aligned **Rack Thermal & PDU Power-Budget Heatmap** to `.rack-card` width beneath the Rack sub-tabs and translated across all 31 languages.
- **Unified Themed SVG Icons & 31-Language Parity Audit (`lanmap-icons.js`, `lanmap-azure.js`, `lanmap-gcp.js`, `lanmap-v33.js`, `lanmap-v42.js`, `lanmap-v43.js`, `lanmap-v48.js`, `lanmap-v50.js`, `lanmap-v52.js`, `lanmap-business.js`, `lanmap-ansible.js`, `lanmap-noc-plus.js`, `lanmap-i18n-*.js`)**:
  - Swept all `.badge`, `.v24-pill`, `.kv-box`, `.svc-btn`, sidebar/inspector headers, and raw `⚡` lightning bolts into themed Lucide SVGs; themed Azure/GCP/AWS/Cloudflare, SQL cylinder, Fit View (`⛶`), hand (`✋`), key (`🔑`), and Branding/Backup icons.
  - Auto-hid the **Ansible & Ad-Hoc** inspector box when Ansible & Semaphore/AWX are not enabled.
  - Translated RMM Step-Up Auth (`19.14`), RMM Agent Settings, RMM inspector metrics/units (`d`/`h`/`m`, `Online`, `Load`, `RAM`, `Uptime`, `sec`), Checkmk REST API v1, Active-Passive HA sync note & snapshot button, `Map (locked)` / `Settings (locked)`, `Saving…`, and Remote Desktop 20–30s patience disclaimer across all **31/31** language packs (`0` missing keys, CI parity green).

## [5.8.4] — 2026-12-13

### Added & Fixed
- **Phase 21.1 — AI Script Assistant for RMM Signed Remote Scripting (`lanmap_v63_features.py`, `lanmap_router_v59_v60.py`, `lanmap-v55.js`)**:
  - Added inline **AI Script Assistant (Local Ollama)** directly inside **RMM → Signed Remote Scripting & Remediation** with a **`Links: Local AI & Copilot ↗`** Settings deep-link chip, OS-aware **Draft Script** (PowerShell on Windows, Bash on Linux/macOS, aware of `Rmm-Alert`/`Rmm-Log`/`Rmm-CreateTicket`), **Explain Script**, and human-in-the-loop review notice (never auto-executes).
  - Translated across all 31 language packs (`0` missing keys).
- **RMM App Store (`winget`/`choco`/`apt`) & Deep Control Mount Fix (`lanmap-v59.js`)**:
  - Added a `MutationObserver` on `#rmm-view` so **`App Store (winget / choco / apt)`** and **`Deep Control & Apps`** buttons always mount reliably in the RMM sub-tab bar after async fleet loads.
- **Top-Bar `Saved` Button Translation (`network-map.html`)**:
  - Switched `#btn-save-server` from missing `ui.saved` to translated `ui.v61Saved` across all 31 languages.

## [5.8.3] — 2026-12-13

### Added & Fixed
- **Windows Remote Desktop Pro Upgrade (`agent-rust/src/win_rd.rs`, `agent-rust/src/main.rs`, `lanmap_rmm_agent.py`, `lanmap-v55.js`)**:
  - Added **`rd-spawn`** (`NT AUTHORITY\SYSTEM` inside the active Console/RDP session via `SetTokenInformation(TokenSessionId)` + `CreateProcessAsUserW`) + `OpenInputDesktop` / `SetThreadDesktop` so Remote Desktop captures the **Windows Lock Screen / Login Screen (`Winlogon`)** and **UAC prompts** as well as the unlocked desktop.
  - Added **Fullscreen** toggle, **Direct Keyboard Capture** (printable text, `Enter`, `Backspace`, `Tab`, `Arrows`, `F1`–`F12`, `Ctrl`/`Alt`/`Shift` combos), and **Mouse Move + Scroll Wheel** forwarding.
  - Skipped the Reason popup when **Require Consent** is unchecked on unattended Server endpoints, and added a 20–30s stream wait disclaimer.
- **Linux / macOS Web Terminal (PTY) & Systemd Update Fix (`lanmap-v55.js`, `lanmap_rmm_agent.py`, `lanmap-icons.js`)**:
  - Fixed `openLinuxPtyTerminal` step-up auth (`ensureRmmStepUp`), `res.session_id` parsing, `?since_seq=` polling, `terminal` SVG icon, and automatic outbound Python `pty.openpty()` relay dispatch.
  - Omitted `ProtectSystem=full` and `NoNewPrivileges=yes` from `lannoc-agent.service` when `allow_remote_exec=True` so `apt`/`dpkg` can write to `/etc`, `/usr`, and `/boot` without `Read-only file system` errors.
- **RMM Auto-Update, Defender Detection, Probe Only Box & Honeypot Safety (`lanmap_rmm_agent.py`, `agent-rust/src/collectors.rs`, `lanmap_v63_features.py`, `lanmap-v63.js`)**:
  - Added automatic 30-minute background refresh of the latest GitHub Release & `SHA256SUMS` when Auto-Update is enabled, and rounded CPU/RAM telemetry to 1 decimal place.
  - Fixed Windows Microsoft Defender detection (`Get-MpComputerStatus` always checked as fallback whenever `SecurityCenter2` returns false/empty).
  - Enforced **Admin Opt-In + explicit Warnings & Caveats acknowledgment + Servers & Dedicated Probes ONLY** (workstations blocked server-side) on LAN Honeypot / Canary Sensors.
  - Added **Standalone Network Probes (`Probe Only`)** card in the RMM tab (`/api/v52/probe/list`).

## [5.8.2] — 2026-12-13

### Added & Fixed
- **Windows Remote Desktop Real-Desktop Capture Fix & `Send: Ctrl+Alt+Del` (`agent-rust/src/win_rd.rs`, `lanmap_rmm_agent.py`, `lanmap-v55.js`)**:
  - Fixed Win32 GDI `GetDIBits` bitmap deselection order (`SelectObject(hdc_mem, old)` before `GetDIBits`) and added `CAPTUREBLT` (`0x40000000`) so live Windows desktops capture real frames instead of the dark slate fallback.
  - Removed extra double quotes around `New-ScheduledTaskAction -Execute $exe` in the interactive Session 0 → user desktop bridge (live-verified on Windows Server 2025).
  - Added **`Send: Ctrl+Alt+Del`** button in the Remote Desktop modal wired to Win32 `sas.dll!SendSAS(0)`.
- **Phase 20.16–20.31 Complete (`lanmap_v63_features.py`, `lanmap-v63.js`, `lanmap_router_v59_v60.py`)**:
  - RMM Session Replay & Audit Playback (`20.16`), Golden Device Templates & Config Drift Auto-Remediation (`20.17`), Cloud & Proxmox Idle VM / Container FinOps Radar (`20.18`), Interactive Rack Thermal & PDU Power-Budget Heatmap (`20.19`), Zero-Trust WireGuard & Tailscale Mesh Overlay (`20.20`), Custom Drag-and-Drop Dashboard Builder (`20.21`), Root-Cause Alert Grouping & Flapping Suppression (`20.22`), Interactive Admin Spotlight Tour & Instant Demo Sandbox Switcher (`20.23`), Enriched Demo Datasets (`20.24`), Manual RMM Endpoint & Topology Device Merge/Unmerge (`20.25`), Map Dirty-State Audit (`20.26`), Local `local_remote_exec` Heartbeat Reporting (`20.27`), MSP Command Dashboard Expansion (`20.28`), Active-Passive HA `/data` Snapshot Sync & External/Replicated PostgreSQL Sync Note (`20.29`), Probes & Server RMM Agents as Lightweight LAN Honeypot / Canary Sensors (`20.30`), and War Room 1-Click Incident Post-Mortem Report Export in Markdown & Print-PDF (`20.31`).
- **UI & Layout Polish**:
  - Moved **Visual WAN Traceroute & Live PCAP** into a uniform launcher card inside **Tools → NOC Utilities** opening a clean modal (`lanmap-v62.js`).
  - Matched **CIDR Subnet Calculator** card width (`class="ipam-card"`) to **IPAM Pro** & **IPAM Subnet Map**.
  - Fixed **Display Preferences → Show Room Zone Boxes on Map** checkbox alignment, **Campus / Sidebar Enable** toggle alignment, **Daily Guest Wi-Fi & QR** layout & SVG icons, and **Live Incident War Room** themed SVG icons.

## [5.8.1] — 2026-12-13

### Added & Fixed
- **Native Rust Windows Remote Desktop (`rd-helper`) Flag Fix & No-Downgrade Guard (`agent-rust/src/main.rs`, `lanmap_rmm_agent.py`)**:
  - Fixed `lannoc-agent.exe rd-helper --require-consent` to be a clean boolean flag (omitted for unattended server sessions, passed when consent is required).
  - Updated auto-update policy comparison to use semver (`cur_ver < tgt_ver`) so newer agents are never downgraded by an older cached target version.
- **Dedicated MXToolbox API Key & DNSBL Settings Card (`lanmap-v59.js`, `lanmap_v61_features.py`)**:
  - Added `#settings-v59-mxtoolbox-card` under **Settings → Security & API** for configuring paid MXToolbox API keys and monitored mailhosts/domains, synced with the Audit tab card.
- **Phase 20.10–20.15 (`lanmap_v62_features.py`, `lanmap-v62.js`)**:
  - Added Agent-Assisted Live Packet Capture (`tcpdump`/`pktmon`), Internal Private CA & LAN SSL/TLS Auto-Cert Manager, Third-Party App Auto-Patching (`winget`/`apt`/`brew`), Visual WAN Traceroute & ISP Peering Hop Map, Bufferbloat Grade (`A+`–`F`) Monitor, and IPAM CIDR/VLSM Calculator, Stale-IP (>60d) Reclamation & DNS Zone Export (BIND / Pi-hole / AdGuard / CSV).

## [5.8.0] — 2026-12-13

### Added & Fixed
- **Native Rust Windows Remote Desktop Helper (`agent-rust/src/win_rd.rs`, `agent-rust/src/main.rs`, `lanmap_rmm_agent.py`, `lanmap-v55.js`)**:
  - Replaced the PowerShell `CopyFromScreen`/`Invoke-RestMethod` relay (which Windows Defender AMSI flagged as `ScriptContainedMaliciousContent`) with a native compiled `lannoc-agent.exe rd-helper` Win32 GDI + `MessageBoxW` + pure-Rust JPEG encoder launched directly into the active user desktop session via Interactive Scheduled Task.
  - Fixed Step-Up Admin PIN / SSO reconnect in `openWindowsRemoteDesktop` so disconnecting and reconnecting cleanly re-prompts instead of failing with *"Fresh Admin PIN step-up verification is required"*.
  - Added UTF-8 BOM stripping and `#[serde(default)]` on `AgentConfig` fields so PowerShell-edited `config.json` files never crash the Rust agent.
- **RMM Scripting, Updates, Serials & Deploy UX (`lanmap-v55.js`, `lanmap_rmm_agent.py`, `agent-rust/src/collectors.rs`)**:
  - Added **`&exec=1` Remote Exec Opt-In checkbox** with plain-English Read-Only vs. Remote Exec explanation in **RMM → Deploy / Enroll Agent**.
  - Auto-filtered **Signed Remote Scripting & Remediation** templates by endpoint OS (`windows` / `linux` / `macos`) and added an inline **Save Script** button (`POST /api/v56/rmm-agent/scripts/save`).
  - Added **twice-daily (12h) automatic OS update scans** plus an inline progress bar + live command output polling on **`Scan Updates`** and **`Install Selected`**.
  - Added BIOS/DMI/WMI **hardware serial number collection** across Windows, Linux, and macOS agents with **automatic Dell / HP / Lenovo warranty lookup** on heartbeat.
  - Added **`Click to expand ▾`** indicators on `RMM Agent Install & Security Manual`, `Drive / Mount Monitoring Config`, and `Task Manager, Software Inventory, S.M.A.R.T., Encryption & WoL Relay`.
  - Fixed **`Clear History`** and **`Force Update Now`** to immediately refresh the RMM view (`renderRmmTabView(false)`).
  - Simplified **Signed Agent Auto-Update Policy** to a single default-ON toggle with automatic GitHub release fetching, and registered `HKLM\...\Run\LANNOCAgentTray` + immediate tray launch on Windows install.
- **UI, Audit, MSP, Devices & Integration Fixes (`lanmap-v59.js`, `lanmap-v61.js`, `lanmap-v42.js`, `network-map.html`, `dirigera_client.py`)**:
  - Fixed **Audit** top header bar placement (mounted above `#audit-grid` so **`Cards`**, **`Columns`**, and **`Reset`** are always visible at the top).
  - Fixed Settings ghost boxes (`settings-v61-*` + `v55-replay-report-card`) and fixed **MXToolbox / DNSBL** Omni-Search to jump directly to **Audit → `#v59-dnsbl-audit-card`**.
  - Moved **`Search All`** right next to **`Settings`**; added a themed SVG icon to the **`MSP`** tab, made it **OFF by default** with a Settings toggle, and added an inline **Billing Rates & Currency** editor inside the MSP Command Dashboard.
  - Renamed **`Table`** tab to **`Devices`** with clickable **`RMM ↗`** badges on matching workstations & servers.
  - Replaced unthemed emojis in **Discovered Devices Inbox** with themed SVG icons, expanded **`Links:` / `Relies on`** chips across 16 additional Stats & Audit cards, improved **IKEA DIRIGERA Matter/Thread** protocol detection, and fixed **Zigbee/Matter portal box** drag dirty-state (`saveData(true)`).
  - Fixed **CI 31-Language Parity Audit** across all 31 language packs (`3,275` `ui.*` + `79` `ids.*` keys, **0 missing**).

## [5.7.1] — 2026-12-13

### Fixed
- **Windows Remote Desktop Viewer & Session 0 Bridge (`lanmap-ui.js`, `lanmap-v55.js`, `lanmap_rmm_agent.py`)**:
  - Fixed `LanMapUI.openModal()` to mount DOM `content` nodes (fixing the blank Remote Desktop modal).
  - Updated `_build_windows_rd_relay_script` to bridge from `NT AUTHORITY\SYSTEM` Session 0 into the active logged-in desktop user's interactive session (`-LogonType Interactive`), bringing the consent dialog to the foreground (`TopMost`) and adding `-UseBasicParsing` + TLS 1.2 for Windows Server PowerShell 5.1.
  - **Known Issue**: Full Windows Remote Desktop functionality (including the installer `&exec=1` Remote Exec opt-in toggle in the agent builder and re-prompting for Step-Up Admin PIN / SSO on reconnect after disconnect) will be finalized in the next release (`v5.7.2`).
- **RMM `Revoke` & `Delete & Uninstall` Buttons (`lanmap-v55.js`)**: Defined the missing `uiConfirm()` helper so `Revoke`, `Delete & Uninstall`, and `Force Update Now` confirmation dialogs work properly.
- **Native Rust RMM Agent Version (`agent-rust/Cargo.toml`)**: Bumped `Cargo.toml` version to `5.7.1` so freshly built Rust agents report their true release version (green up-to-date badge, hiding `Force Update Now` unless lagging behind).

## [5.7.0] — 2026-12-13

### Added & Improved
- **Phase 20 Foundation, Unified Omni-Search, MSP Command Dashboard & Air-Gap Sync (`lanmap_v61_features.py`, `lanmap-v61.js`, `lanmap-core.js`, `lanmap_common.py`, `lanmap_router_v59_v60.py`, `build_bundles.py`)**:
  - **Automated Synthetic Test Suite & CI Gate (20.1)**: Added `tests/test_lannoc_core.py` + `.github/workflows/ci-tests.yml` running **18 automated synthetic & smoke tests** on every push to `dev` and `main`.
  - **Codebase Refactor & Domain JS Bundling (20.2)**: Extracted shared `lanmap-core.js` (`window.LanMapCore`), `lanmap_common.py`, and `lanmap_router_v59_v60.py` (-634 lines from `serve_map.py`), and consolidated 29 feature modules into 3 domain bundles (`lanmap-bundle-core.js`, `lanmap-bundle-ops.js`, `lanmap-bundle-enterprise.js`), cutting feature `<script>` HTTP requests by 86%.
  - **Unified Front-Page Omni-Search (20.3)**: New **`Search All`** button (`Ctrl+Shift+F`) searching simultaneously across Topology Devices, RMM Endpoints, MDM Devices, Tickets & Change-Requests, Runbook Wiki, Automation Flows, Alerts, Customers/Sites, and Settings Cards with grouped results and 1-click jump; renamed map filter input to **"Filter by IP, MAC, Vendor..."**.
  - **Configurable MSP Command Dashboard (20.4)**: Optional alternative first page (**`MSP`** tab + **Settings → Appearance & Map → Default Home View**) displaying fleet-wide **Patch Compliance %**, **Online / Offline / Stale (>7d)** counts, **AV & BitLocker/FileVault Encryption Posture %**, **Open Tickets & SLA Breaches**, **Expiring Warranties (<90d)**, and clickable **Per-Customer Health Cards**.
  - **Integration-Sensitive Flow Builder Node Palette (20.5)**: Flow Builder palette defaults to **Ready Only** (hiding unconfigured integration blocks) with a 1-click **Show All** toggle displaying dimmed blocks with `⚙↗` jump links to Settings.
  - **Multi-Tenant MSP Billing & Asset Seat Summary (20.6)**: Auto-counts billable Servers, Workstations, Network Gear, Backup, and MDM seats per Customer with configurable rates, Print/PDF, and 1-click **Export Billing CSV**.
  - **Green Energy Power Scheduler (20.7)**: Schedule off-hours shutdown and morning Wake-on-LAN with estimated monthly/annual kWh, cost, and CO₂ kg savings plus Dry-Run simulation.
  - **Air-Gapped Offline Bundle & USB Audit-Pull Sync (20.8)**: Export SHA-256 verifiable USB Audit-Pull bundles (`rmm_audit.jsonl`, compliance, topology, tickets) and import them into a main LAN NOC instance with tamper rejection for centralized auditing.
  - **Context-Aware Help (`?`) Full Audit & ELI5 Practical Guides (20.9)**: Audited every tab/modal (including `MSP`, `Omni-Search`, `Table`, `IPAM`, `Zigbee`, `Services`, `Operations Suite`) and upgraded every guide to jargon-free practical step-by-step instructions.
- **Windows RMM Agent, Auth & UX Fixes**:
  - Switched Windows RMM agent installer (`install.ps1`) to a persistent **`NT AUTHORITY\SYSTEM` Scheduled Task** (battery-safe for laptops, legacy PowerShell agent cleanup, verified live on Windows Server) and bundled the LAN NOC icon (`lannoc-agent.ico`) for the Windows System Tray.
  - Persisted SHA-256 hashed Admin PIN sessions to `auth_sessions.json` so logins survive restarts, with automatic relock on 401.
  - Added HTTP-safe clipboard fallback (`textarea` + `execCommand`) with `"Copied to clipboard"` toast, dedicated `Agent Manual` modal, direct smooth-scroll jump from **`Agent Settings`** to `#settings-v56-rmm-agent-card`, and fixed `rust-agent-release.yml` `--repo` flag.
  - Full 31-language native i18n parity (`3,309` `ui.*` keys, **0 missing**).

## [5.6.0] — 2026-12-13

### Added & Improved
- **Complete Phase 19 Enterprise RMM, Network Intelligence, MDM & Field-Tech PWA (`lanmap_v59_features.py`, `lanmap_v60_features.py`, `lanmap-v59.js`, `lanmap-v60.js`, `mobile.html`)**:
  - **Unified Server RMM Agent Probe Mode (19.2)**: Enrolled Server RMM Agents can double as local LAN/VLAN discovery probes with an in-app **Probe vs. Server Agent Guide**.
  - **Remote File Browser & Transfer (19.3)** and **Remote Windows Registry / Linux & macOS Sysctl & `/etc/` Config Editor (19.4)** with Before/After unified diff snapshots and 1-click Rollback.
  - **Zero-Touch Software Deployment Catalog (19.5)** ("App Store" with 12 built-in apps + custom CRUD via `winget`, `apt`, `dnf`, `brew`).
  - **USB & Removable Media Guard (19.6)**: Disable USB removable storage, 30-minute temporary USB grant with auto-relock, manual/auto Server Role lock, and Server-Only Full USB Port Disable (with explicit HID lockout guard; blocked on workstations).
  - **macOS FileVault Recovery Key Escrow & SIP / Gatekeeper / Firewall / MDM Posture (19.7)**.
  - **BGP / ASN, DNSBL, Custom Domain / Mailhost Audit & MXToolbox API (19.8)** surfaced under the **Audit** tab.
  - **DHCP Pool Exhaustion (>85%), Rogue DHCP & Gateway ARP Spoofing Detector (19.9)**, **SNMP Trap Receiver & Live Trap-to-Flow Trigger (19.10)**, **NetFlow / sFlow / IPFIX Top-Talkers Collector (19.11)**, and **VLAN Mismatch & Unused Switch Port Finder (>30d) (19.12)**.
  - **Customer Self-Service Portals (19.13)** (`/api/v60/portal/<slug>`) with password protection and hybrid Ticketing Lite + external PSA ticket/ITIL change-request routing.
  - **Configurable RMM Destructive-Task Step-Up Confirmation Policy (19.14)** (**Admin PIN**, **Hardware Passkey / YubiKey WebAuthn**, and/or **SSO OIDC/SAML 2.0 Re-Login**) in **Settings → Security & API**.
  - **Hardware Warranty & Lifecycle Tracker (19.15)** (Dell / HP / Lenovo serial lookup + manual entry in Settings → MSP & RMM), **Runbook & Knowledge Base Wiki (19.16)**, **Port-Exposure Drift Audit (19.17)**, **Time-Machine Topology Diff (19.18)**, **Printable Cable & Rack QR Labels (19.19)**, **Floorplan Wall Attenuation RF Sim (19.20)**, **Natural-Language "Ask My Network" Search with explicit language-support notice (19.21)**, **ntfy / Gotify Mobile Push (19.22)**, **Packet Storm Detection & Approval-Gated Port Isolation (19.23)**, and **Microsoft Intune (Graph API) & Omnissa Workspace ONE UEM (19.24)** opt-in MDM connectors.
  - **Mobile Companion (`/mobile`) Overhaul (19.25)**: Redesigned into a bottom-tabbed Field-Tech PWA (**Overview**, **Fleet & RMM**, **Alerts & Storm Approvals**, **Quick Ticket/ITIL & QR**) with inline Admin PIN unlock.
- **Flow Builder, Operations Suite, RMM Deploy & Auth Polish**:
  - Added **Send Email** (`act_email`) to Flow Builder strictly via configured **Google Workspace / Microsoft 365 / External SMTP** relay (never direct MX) and upgraded **Create Ticket** (`act_ticket`) to create Ticketing Lite + PSA tickets.
  - Split **Native Rust RMM Agents**: Settings → MSP & RMM holds policy/PIN/tab settings; Agent Enrollment moved to **`RMM → Deploy / Enroll Agent`** with inline **Create Site / Tenant**, **Create Asset Group**, and **Standalone Remote Probes ↗** buttons; moved Remote Probes to **Settings → Discovery & Networks**.
  - Fixed Windows Server PowerShell 5.1 agent installer (`-UseBasicParsing` + TLS 1.2 + `enroll_token` parsing) so it never triggers the IE Enhanced Security Configuration popup or GitHub TLS abort.
  - Fixed Operations Suite device dropdowns (+ **All Devices** sequential port scan), SNMP `snmp_walk`/`snmp_get` imports, Device Uptime % & Latency Sparklines (`ips[]` fallback), APC UPS safety confirmation checkbox, plain-English explanations on all cards, themed SVG icons, and `?` context help staying on top of Operations Suite.
  - Added **Audit Header Bar**, **Dynamic Stats & Audit Card Visibility** (header button + Settings → Appearance), missing **`Links:`** chips on newer cards, **WAN Probe progress bar + 15s timeout**, draggable **Zigbee/Matter portal box** with clean inset side bar, friendly **PrusaLink** offline message, and unified Admin PIN token lookup across all JS modules (fixing Chaos Simulator, Live Config Drift `Approve Baseline`, and Desktop lock screen).
  - Full 31-language native i18n parity (`3,216` keys, **0 missing**).

## [5.5.0] — 2026-12-13

### Added & Improved
- **Checkmk REST API v1 Integration (`checkmk_client.py`, `serve_map.py`, `lanmap-v57.js`, `Dockerfile`)**:
  - Zero-dependency client for **Checkmk Raw / Enterprise / Cloud** (`Bearer <automation_user> <secret>`) syncing monitored hosts, live service health (`OK` / `WARN` / `CRIT` / `UNKNOWN`), active problems, and scheduled downtimes.
  - Added **Checkmk REST API v1** Settings card (`GET /api/v59/checkmk/status`, `POST /api/v59/checkmk/config`, `/test`, `/acknowledge`, `/downtime`) with **Settings RBAC** enforcement and 1-click **Ack** & **1h Downtime** actions.
- **RMM Agent Version Status Badge, 1-Click `Force Update Now`, Stale Command Timeout & `Clear History` (`lanmap_rmm_agent.py`, `serve_map.py`, `lanmap-v55.js`)**:
  - Added green (**Up-to-Date**) / red (**Outdated**) **Agent Version** status pills across the RMM fleet list and endpoint header, plus a 1-click **`Force Update Now`** button (`POST /api/v56/rmm-agent/force-update`) that delivers a signed update envelope on the next heartbeat even when fleet auto-update is disabled.
  - Auto-expires stale `dispatched` commands with no agent callback after 10 minutes to `timed_out` and adds a **`Clear History`** button (`POST /api/v56/rmm-agent/commands/clear`).
- **Context-Aware Floating Help (`?`) & Remote Probe Token Fixes (`lanmap-v54.js`, `serve_map.py`)**:
  - Fixed the floating **`?`** help button in **`RMM`** and **`Campus`** views so it opens dedicated **RMM Fleet & Endpoint Management** and **Enterprise Campus** guides instead of falling back to the Topology Map Guide.
  - Fixed an import collision in `serve_map.py` (`create_probe_enrollment_token`) that broke `POST /api/v52/probe/enroll-token` for Remote Network Probes.
  - Full 31-language i18n parity (`3,092` `ui.*` keys, `79` `ids.*` keys, **0 missing**).

## [5.4.0] — 2026-12-13

### Added & Improved
- **Built-In Ticketing Lite & Two-Way PSA Webhooks (`lanmap_v57_features.py`, `serve_map.py`)**:
  - Full ticket lifecycle (`open`, `in_progress`, `pending`, `resolved`, `closed`) with priority SLA timers, live SLA breach detection, work notes, Customer/Site scoping, outbound PSA push (`Zammad`, `Jira`, `Freshdesk`, `HaloPSA`, `ServiceNow`, `Generic`), and secret-authenticated inbound webhook (`POST /api/v57/tickets/webhook-inbound`).
- **Network Switch/Router Config Backup & Drift Detection (`lanmap_v57_features.py`, `serve_map.py`)**:
  - Per-device `running-config` snapshot store (`POST /api/v57/config-backup/save`), unified line-by-line diff (`GET /api/v57/config-backup/diff`), automatic drift detection, and 1-click **Accept Baseline**.
- **Per-Customer & Site-Specific Public / Password-Protected Status Pages (`lanmap_v57_features.py`, `serve_map.py`)**:
  - Auto-generated read-only status pages (`GET /status/<slug>` & `GET /api/v57/status-pages/<slug>`) scoped by **Customer** and/or **Site**, with optional PBKDF2 password protection, live endpoint status, active incidents, and upcoming maintenance windows.
- **Local AI Root-Cause Correlator (`lanmap_v57_features.py`, `serve_map.py`)**:
  - `POST /api/v57/ai/correlate` correlates offline nodes/agents, active RMM/log alerts, and switch/router config drift into a plain-English root-cause summary and suggested remediation script (100% local heuristic fallback + optional local Ollama refinement).
- **Native macOS Rust RMM Agent (`arm64` Apple Silicon + `x86_64`) & Active-Passive HA Failover (`agent-rust/`, `lanmap_rmm_agent.py`, `.github/workflows/rust-agent-release.yml`)**:
  - Added macOS telemetry collectors (`launchctl`, `softwareupdate`, Homebrew `brew outdated`, `fdesetup` FileVault status, `pmset` battery), 1-line `launchd` installer (`GET /api/v56/rmm-agent/install-mac.sh`), and GitHub Actions macOS build jobs.
  - Added `--failover-urls` Active-Passive HA Failover in `lannoc-agent` (automatic Standby rotation after 3 consecutive failures + Primary failback) and `/api/v57/ha/config` + `/api/v57/ha/probe` Settings card.
  - Fixed an unclosed delimiter in `agent-rust/src/security.rs` (`verify_update`) so all 5 native Rust binaries (Linux `x86_64`/`aarch64`, Windows `x86_64`, macOS `aarch64`/`x86_64`) build cleanly in CI.
- **Customizable Top-Bar Feature Visibility & Dynamic Per-User-Group RBAC (`lanmap_v57_features.py`, `lanmap_rmm_agent.py`, `lanmap-v57.js`, `serve_map.py`)**:
  - Single-user top-bar/sidebar visibility toggles (`Settings → Top-Bar & Sidebar Feature Visibility`) with **`Map` and `Settings` hard-locked ON**.
  - Extended User Groups (`Admins`, `Tech`, `Support`, `Viewer` + custom) with per-group `visible_tabs`, `sidebar_panels`, script-running permissions (`scheduled_scripts`, `ansible_adhoc`), and `settings_access` (**locked ON** for `Admins`, default OFF for non-admins with UI hiding and server-side `403` enforcement on Settings API writes).
- **Unified Scheduled Reports Center (`lanmap_v57_features.py`, `lanmap-v57.js`, `serve_map.py`)**:
  - Shared report scheduler & on-demand HTML/Print-PDF/CSV/JSON generator for 6 MSP/RMM reports: **Patch Summary (Missing / Needed / Critical)**, **Disk Space / S.M.A.R.T. / Hardware Health**, **Security & Encryption Posture**, **Software Inventory & OS EOL**, **Per-Customer White-Label Monthly MSP Executive Summary**, and **RMM Audit & Remote Access Activity**.
- **Flow Builder Scripting Logic Gates & Ephemeral Outbound Agent PTY (`lanmap_v41_features.py`, `lanmap-v41.js`, `lanmap_rmm_agent.py`, `serve_map.py`)**:
  - Added **`IF / ELSE Condition` (`logic_if`)** and **`AND / OR / NOT Multi-Condition Gate` (`logic_and_or`)** blocks supporting `exit_code`, `stdout`, `stderr`, JSON dot-paths, regex, and numeric comparisons.
  - Added **Ephemeral Outbound Agent PTY** relay (`/api/v56/rmm-agent/pty/*`) for Linux & macOS endpoints (zero inbound port 22, zero stored SSH keys, Step-Up Admin PIN + RBAC gated, configurable idle timeout, full session transcript logged in `rmm_audit.jsonl`).
- **Windows Antivirus & BitLocker Status Bubbles, CAD Demo Floorplans & Updated Licenses Screen (`agent-rust/src/collectors.rs`, `lanmap-v55.js`, `lanmap_v55_features.py`, `network-map.html`)**:
  - Added green/red **AV Active / Inactive** and **BitLocker Active / Off** status bubbles on Windows hosts in the `RMM` fleet list and endpoint header.
  - Upgraded the 6 Enterprise Multi-Site Demo floorplans to base64-encoded architectural CAD SVGs (`data:image/svg+xml;base64,...`) so they render cleanly on both the Map canvas and Wi-Fi AP Planner.
  - Updated the **About LAN NOC / Open-Source Licenses** screen with **Lucide** (ISC) and all **Native Rust RMM Agent** crates.
  - Full 31-language i18n parity (`3,070` `ui.*` keys, `79` `ids.*` keys, **0 missing**).

## [5.3.0] — 2026-12-13

### Added & Improved
- **Multi-Customer MSP Architecture, Role-Based Installer Generator & Onboarding Automations (`lanmap_rmm_agent.py`, `serve_map.py`, `lanmap-v55.js`)**:
  - Added first-class **Customers → Sites** management (`RMM → Customers & Onboarding`) with global Customer/Site filtering across RMM Fleet, Asset Groups, and Onboarding.
  - Added **Customer / Site / Role (`Server` vs. `Workstation`)** agent installer & enrollment token generator — `Workstation` tokens hard-force `allow_unattended_rd = false`, while `Server` tokens may opt in to server-side unattended remote desktop override (still defaulting to user consent ON).
  - Added idempotent **Agent Onboarding Automations** that automatically run configured scripts or OS patch policies once on first enrollment per Customer, Site, Device Role, and OS.
- **Granular User Groups (RBAC), Step-Up Admin PIN & Zero-Trust Windows Remote Desktop (`lanmap_rmm_agent.py`, `serve_map.py`, `lanmap-v55.js`)**:
  - Added built-in (`Admins`, `Tech`, `Support`, `Viewer`) and custom **User Groups** with 7 per-tool capability toggles (`rmm_view`, `rmm_remote_desktop`, `rmm_remote_unattended`, `rmm_scripting`, `rmm_updates`, `rmm_update_scheduler`, `rmm_agent_admin`) enforced both server-side and in the `RMM` UI.
  - Added **Step-Up Admin PIN Verification** (`POST /api/v56/rmm-agent/step-up` → `X-LanMap-StepUp-Token`) gating Remote Desktop initialization, Script Runner dispatch, and BitLocker Recovery Key reveal, with full audit logging in `rmm_audit.jsonl`.
  - Added browser-embedded **Windows Remote Desktop** viewer (`POST /api/v56/rmm-agent/rd/*`) over outbound-only HTTPS (zero inbound RDP ports) with **User Consent Confirmation strictly ON by default** and Server-only unattended override for `Admins`.
- **Custom Log & Event Alert Rules (`lanmap_rmm_agent.py`, `serve_map.py`, `lanmap-v55.js`)**:
  - Added **RMM → Log & Event Alerts** rule builder matching **Windows Event Viewer** (`Log`, `Event ID`, `Level`, pattern), **Linux Syslog / Journald**, or **Custom Log File Paths** with cooldown deduplication and on-demand signed file scans.
- **Multi-Floor Wi-Fi AP Location / RF Heatmap & 6-Floor Enterprise Demo (`lanmap-viz.js`, `lanmap_v55_features.py`)**:
  - Added Building + Floor selector (`#wp-floor-sel`) inside the Wi-Fi AP Planner so per-floor blueprints (`meta.floorplans["<Building> · <Floor>"]`) and Wi-Fi APs swap cleanly per floor.
  - Upgraded the Enterprise Multi-Site Demo to **24 devices across 6 floors** (`HQ Tower · B1/1F/2F/3F`, `Tampere Branch · 1F/2F`) with Dual-WAN, Wi-Fi APs on every floor, and 6 distinct architectural SVG blueprint floor plans.
- **Live Task Manager, Software/S.M.A.R.T. Inventory, BitLocker Escrow, WoL Relay, Maintenance Windows & Compliance CSV (`lanmap_rmm_agent.py`, `serve_map.py`, `lanmap-v55.js`)**:
  - Added **Live Process & Service Manager** ("Task Manager" in `RMM`), **Software Inventory / S.M.A.R.T. / Battery / Disk Encryption** collector, Step-Up PIN-gated **BitLocker Recovery Key Escrow** (stripped from list APIs), **Subnet Wake-on-LAN Relay** via online agents, **Maintenance Windows**, and 1-click **Fleet Compliance CSV** export (`GET /api/v56/rmm-agent/compliance.csv`).
  - Full 31-language i18n parity (`3,028` `ui.*` keys, `79` `ids.*` keys, **0 missing**).

## [5.2.0] — 2026-12-13

### Added & Improved
- **Built-In RMM Scripting SDK, Runtime Variables & Outbound Callback API (`lanmap_rmm_agent.py`, `serve_map.py`, `lanmap-v55.js`)**:
  - Auto-injected zero-dependency PowerShell (`Rmm-Alert`, `Rmm-Log`, `Rmm-SetCustomField`, `Rmm-CreateTicket`, `Rmm-UploadArtifact`) and Bash (`rmm_alert`, `rmm_log`, `rmm_set_field`, `rmm_create_ticket`, `rmm_upload_artifact`) helpers plus sanitized runtime variables (`LANNOC_VAR_*`) on every dispatched script.
  - Per-agent Bearer-authenticated `POST /api/v56/rmm-agent/script-callback` and Admin-PIN-protected `POST /api/v56/rmm-agent/alerts/clear` persisting per-endpoint Script Alerts, Custom Asset Fields, Diagnostic Artifacts, and Activity Logs.
- **Endpoint Patch Management — Available Updates List, Selective Install & Update Blocking (`lanmap_rmm_agent.py`, `serve_map.py`, `agent-rust/src/collectors.rs`, `lanmap-v55.js`)**:
  - Added per-endpoint **Available Updates & Patch Management** panel inside the `RMM` tab with **Scan Updates**, **Install Selected**, **Install All Unblocked**, live package/KB search, 1-click single-update install, and per-update **Block / Unblock** controls.
  - Native Rust agent now reports structured `available_updates` & `security_updates` on Linux heartbeats; on-demand scans support Linux (`apt`/`dnf`/`yum`/`apk`) and Windows (`Microsoft.Update.Session` COM API + `winget`).
- **OS Update / Patch Policy Scheduler (`lanmap_rmm_agent.py`, `lanmap-v55.js`)**:
  - Added **OS Update / Patch Policy** schedule type for individual assets and Asset Groups:
    - **Windows**: Toggleable exclusions for **Service Packs**, **Feature Updates**, **Driver Updates**, **Firmware / BIOS**, and **Preview / Optional** updates (all excluded by default), plus specific KB exclusions and optional auto-reboot.
    - **Linux**: Supports **APT** (Debian 11+, Ubuntu 20.04+ LTS, Raspberry Pi OS), **RPM/DNF/YUM** (RHEL 8/9, Rocky, Alma, Fedora, CentOS Stream), **APK** (Alpine 3.x), and **Zypper** (openSUSE/SLES) with `All` vs. `Security updates only`, kernel exclusion, package exclusions, and optional auto-reboot.
- **Signed Delete & Uninstall + Windows Agent Uninstall PIN Tamper Protection (`lanmap_rmm_agent.py`, `serve_map.py`, `agent-rust/`, `lanmap-v55.js`)**:
  - Renamed agent deletion to **Delete & Uninstall**: sends an HMAC-SHA256 signed self-uninstall directive (and fallback script) to remove the agent from Linux/Windows endpoints on next check-in before deleting the server record, with **Force Delete** for permanently offline machines.
  - Added optional **Windows Uninstall PIN** in **Settings → MSP & RMM** (SHA-256 hashed in `HKLM\SOFTWARE\LAN-NOC\Agent`): allows user self-removal when unset, prompts for the PIN on local Windows uninstall when set, and is bypassed by server-signed **Delete & Uninstall**.
  - Enabled **Signed Agent Auto-Update** by default (`enabled: true`).
- **UI Polish & Bug Fixes (`network-map.html`, `lanmap-icons.js`, `lanmap-v55.js`)**:
  - Rendered the `RMM` top-row tab synchronously on first paint to eliminate pop-in delay and layout shift.
  - Added localized hover tooltips and confirmation modals for **Lock Read-Only**, **Allow Remote Exec**, **Revoke**, and **Delete & Uninstall**.
  - Fixed settings card width blowout on **Settings → MSP & RMM**, **Security**, and **Appearance** by mounting all cards inside `.settings-grid` (`max-width: 940px`).
  - Fixed the live **LAN NOC RMM Agent** card in the **Edit Device** side panel so it displays live CPU %, Load 1m, RAM %, Uptime, Disks, Pending Updates, and an **Open in RMM Tab →** button.
  - Full 31-language i18n parity (`2,944` `ui.*` keys, **0 missing**).

## [5.1.0] — 2026-12-12

### Added & Improved
- **Dedicated Top-Level `RMM` Tab, Asset Groups & Scheduled Script/Flow Runs (`lanmap-v55.js`, `lanmap_rmm_agent.py`, `serve_map.py`)**:
  - New toggleable **`RMM`** tab right next to **`Tools`** (auto-enabled when agents are enrolled) with a searchable/filterable fleet list, live endpoint telemetry panel, signed remote script runner, command execution history, and compact Device Inspector sidebar quick-actions.
  - **Asset Groups**: Bundle endpoints by multi-select checkboxes and/or dynamic `OS` / `Site` rules for 1-click group-wide script dispatch.
  - **Scheduled Script & Flow Runs**: Schedule recurring signed Bash/PowerShell scripts or Visual Automation Flows against any single Asset or Asset Group (`15m`, `1h`, `6h`, `Daily`, `Weekly`) with automatic background execution and 1-click **Run Now**.
- **Per-Agent Drive & Mount Monitoring Config (`lanmap_rmm_agent.py`, `agent-rust/src/collectors.rs`, `lanmap-v55.js`)**:
  - Filtered out removable USB/CD/DVD drives and pseudo-filesystems (`tmpfs`/`squashfs`/`overlay`) in the Rust agent.
  - Added per-agent **A:–Z: drive-letter checkboxes** (including `A:`/`B:` for fixed drives) on Windows and **Manual Extra / Exclude Mount Paths** (e.g. `/lancache`, `/mnt/data`) on Linux, synced live on check-in.
- **Windows Event Viewer Explorer & Event ID Flow Trigger (`lanmap_rmm_agent.py`, `lanmap_v41_features.py`, `lanmap-v41.js`, `lanmap-v55.js`)**:
  - Added filterable **Windows Event Viewer Explorer** (`Log`, `Level`, `Event ID`, `Source`, `Text`) inside the `RMM` tab and a new **Windows Event Viewer ID** (`trigger_win_event`) Flow Builder trigger block.
- **Phase 15 — GUI Modernization, Theme Consistency, Collapsible Left Sidebar & Lazy i18n (`lanmap-ui.js`, `lanmap-icons.js`, `lanmap-i18n.js`, `network-map.html`)**:
  - Unified themed `window.LanMapUI` (`toast`, `alert`, `confirm`, `prompt`, stacked `openModal`), replaced 18 native `alert()` dialogs and 25 hardcoded dark inline backgrounds with CSS theme tokens, and added missing Lucide SVG icons (`sidebar`, `menu`, `key`, `external`).
  - Added optional **Collapsible Left Sidebar Navigation & Mobile Drawer** (**Settings → Appearance & Map**).
  - Switched `network-map.html` & `lanmap-i18n.js` to **on-demand lazy loading** of the 31 language packs (~93% lighter cold start, ~4.5 MB saved).
  - Switched `rust-agent-release.yml` to trigger on `v*.*.*` tag pushes so compiled Rust RMM agent binaries attach automatically to releases.
  - Full 31-language i18n parity (`2,882` `ui.*` keys, **0 missing**).

## [5.0.0] — 2026-12-12

### Major Release Highlights (Phases 14.1–14.5, Domain/TLS, Auto-Updating RMM & Phases 15.1–15.2)
- **Built-In Domain, HTTPS Listener, Automatic Let's Encrypt (ACME v2) & Custom SSL/TLS (`lanmap_tls.py`, `serve_map.py`, `lanmap-v55.js`)**:
  - Zero-dependency pure-Python NIST P-256 ECDSA + RFC 8555 ACME v2 HTTP-01 client (Production & Staging) with daily background auto-renewal (<30 days), live hot-reloading TLS 1.2+ HTTPS listener (port `8443`/`443`), optional HTTP→HTTPS redirect (exempting `/.well-known/acme-challenge/` & `/api/ping`), custom PEM certificate + private key import, DNS/port pre-flight diagnostics, and a collapsible Router NAT / Docker / Firewall port-opening guide (**Settings → Security & API**).
- **Phase 14.2 — Cross-Platform Native Rust RMM Agents, Zero-Trust Security, Signed Scripting & Auto-Update (`agent-rust/`, `lanmap_rmm_agent.py`, `lannoc-agent.py`, `lanmap-v55.js`)**:
  - Outbound-only Zero-Trust Rust endpoint agent (`lannoc-agent` for Linux `x86_64`/`aarch64` `systemd` & `LAN-NOC-Agent-Setup.exe` Windows Service/GPO) with single-use enrollment tokens, per-agent Bearer + HMAC-SHA256 signing keys, default `read_only_telemetry` mode, instant revocation, `≤ 60s` anti-replay signed Bash/PowerShell scripting, 8 built-in remediation templates, and immutable `rmm_audit.jsonl` logging.
  - **Signed Auto-Update** for both Rust RMM agents (HMAC-SHA256 directive + SHA-256 checksum verification + GitHub Releases fetcher) and Python `lannoc-agent.py` Remote Probes (SHA-256 + `compile()` verification).
  - **Windows System Tray Branding Icon**: Syncs `ShowTrayIcon`, `IconPath` (`C:\Program Files\LAN-NOC-Agent\lannoc-agent.ico`), and live `AgentStatus` via `HKLM\SOFTWARE\LAN-NOC\Agent`, rendering a live green/amber/red status dot on the enterprise icon next to the clock.
  - Added 3 native Self-Healing RMM Flow Builder blocks (`trigger_rmm_endpoint`, `act_rmm_script`, `logic_rmm_wait`) and collapsible Setup Manuals inside both the Remote Probe & RMM Agent cards.
- **Phase 14.1 — Enterprise Map UX, Multi-WAN, Floor Elevator & Enterprise Demo (`lanmap_v55_features.py`, `lanmap-v55.js`, `lanmap-onboarding.js`)**:
  - Multi-select Device-Type Map Filters, quick presets, VLAN filter, collapsible Switch/Router endpoint pills (`▸ +N`), animated circular hover-expanding **Floors** elevator rail, Smart Device Inspector Sidebar (active integrations only + activation toasts), Dual/Multi-ISP Redundant WAN manager, zero-`ffmpeg` animated SVG Incident Replay Clips for alert reports, Wallboard Automation & Self-Heal Monitor slide, multi-bridge per-hub Zigbee/Matter bubble attachment, and Enterprise Multi-Site Demo onboarding profile.
- **Phase 14.3 — Hybrid 3-Tier NetBrain AI & WinGet Release CI (`lanmap_v52_features.py`, `lanmap-v54.js`, `.github/workflows/winget-release.yml`)**:
  - Re-enabled NetBrain with 3-tier inference (Edge NPU INT8 sidecar → Ollama / Local AI structured JSON fallback → CPU heuristics) and added automated WinGet (`stsfin.LANNOC`) & `.deb`/`.rpm`/Helm packaging workflows.
- **Phase 14.4 — Unified Enterprise / Campus Physical View (`lanmap-v55.js`)**:
  - Toggleable **Campus** top-level tab uniting Site → Building → Floor hierarchy (with Dual-ISP badges) and Risers, Cableways & Trunks.
- **Phase 14.5 — Tools Menu Labels, Mobile SVG Icons & Secondary MAC Lookup (`lanmap-v47.js`, `mobile.html`, `lanmap_services.py`)**:
  - Audited all 18 Tools launcher button labels, enabled themed Lucide SVG icons in `mobile.html`, and added `macvendorlookup.com` as automatic secondary fallback for `maclookup.app`.
- **Phase 15.1 — Flow Builder Synthetic Audit (`lanmap_v41_features.py`, `lanmap-v41.js`)**:
  - Audited all 43/43 Flow Builder modules against synthetic payloads (`0` failures), fixed deleting the last flow resurrecting the demo flow, added `＋ New Flow (Empty)`, and improved trigger detail formatting.
- **Phase 15.2 — Dynamic Language String Editor & `.lanmap` Packs (`lanmap-i18n.js`, `lanmap-v55.js`, `serve_map.py`)**:
  - Zammad-style in-app translation editor under **Settings → Appearance & Map**: search any UI key/phrase across all 31 languages, edit inline, persist overrides in `settings.json`, export/import custom `.lanmap` language files, and 1-click reset to default.
- **UI Fixes & 31-Language i18n Parity**:
  - Collapsible New Unmapped Devices tray, hid Homelab Service Health on unmanaged switches, fixed `.row-2` sidebar input overflow, fixed Replay/Minimap icons and `.replay-bar` width, and verified **0 missing keys** across all 31 standalone `lanmap-i18n-*.js` packs (`2,810` `ui.*` keys).

## [4.6.1] — 2026-12-11

### Added & Improved
- **Client-Side Replay Event Animation Exporter (`lanmap-replay.js`, `network-map.html`)**: Zero-dependency WebM / MP4 animation generator inside Topology Replay (HTML5 Canvas + `MediaRecorder`, no `ffmpeg` or server load) with selectable time range (1h–24h), duration (6s–30s), timestamp/status header, and live outage/recovery event overlay.
- **Unified Wallboard & TV Kiosk Mode (`lanmap-viz.js`, `lanmap-v42.js`, `lanmap-v50.js`, `lanmap-extras.css`)**:
  - Added Site selector, Slide selector, and 1-click **Kiosk TV** launch directly to `#wallboard-bar` (`/#wallboard`), plus **Wallboard Presets (Kiosk TV)** inside **Settings → Telemetry & Metrics**.
  - Rebuilt the Room Wallboard view with clean **2.5D** and **Flat** projections, automatic viewport zoom-to-fit, Site filtering, full theme color support, and an explicit Exit/Return button.
  - Added smooth Kiosk auto-scrolling for tall views (Rack, Stats, Audit), full-viewport 16×16 IPAM `/24` matrix in Wallboard mode, clean read-only Audit & Stats filtering (hiding controls and unconfigured cards), expanded Network Timeline, and dedicated Wallboard context-aware `?` help.
  - Disabled the Automation flow-canvas slide in Wallboard/Kiosk until the dedicated Automation & Self-Heal Monitor slide is built.
- **Map GUI Overlays Visibility Controls (`lanmap-v54.js`)**: Hide/show Room Selector/Bookmarks, Map Legend, Live Telemetry HUD, Minimap, Zoom Controls, or Floating Help (`?`) from the main Map **View** menu or **Settings → Appearance & Map**.
- **Tools → Help & Setup Guides (`lanmap-v47.js`, `network-map.html`)**: Consolidated the Help, URL Hash Flags, Keyboard Shortcuts, Homelab Guides, and External REST API reference into a dedicated **Tools** sub-tab and removed the redundant topbar Help button.
- **Plugin SDK Sample Card Toggle (`lanmap-v53.js`)**: Added a **Hide sample SDK card from Stats** checkbox inside the Plugin SDK Settings card.
- **Full Settings API Audit & Security Fixes (`serve_map.py`)**:
  - Protected 6 Settings/Action POST endpoints (`/api/integrations/test`, `/api/noc/config-backups`, `/api/noc/config-schedules`, `/api/noc/saved-views`, `/api/v24/nokia/test`, `/api/v24/nokia/sync`) in `ADMIN_PROTECTED_POST_PATHS`.
  - Released `_settings_lock` during outbound HTTPS syncs in IT Glue, CMDB, and JSM Assets to prevent lock starvation.
  - Fixed an unhandled `TypeError` crash in `/api/cloud-backup/test` (`optional=True` → `allow_empty=True`).
- **Global Theme & Lucide Icon Polish (`network-map.html`, `lanmap-v41.js`, `lanmap-v42.js`, `lanmap-v52.js`, `lanmap-v54.js`, `lanmap-icons.js`)**:
  - Promoted themed input/select/textarea/checkbox CSS and `color-scheme: dark/light` globally across all 634 inputs, 174 checkboxes, 143 selects, and 20 textareas.
  - Themed all 40/40 Flow Builder Node Palette icons & Inspector fields, NetFlow summary metrics, Kiosk Presets popover, and contextual help modal icon with Lucide SVGs.
  - Full 31-language i18n parity (`2638` keys, `0` missing).

## [4.6.0] — 2026-12-11

### Added & Improved (Phase 13)
- **Single-File Cross-Platform Remote Network Probe (`lannoc-agent.py`, `lanmap_v52_features.py`, `lanmap-v54.js`)**: Outbound-only HTTPS/HTTP read-only network probe for Raspberry Pis, branch offices, and remote subnets behind CGNAT with short-lived single-use enrollment tokens, per-probe SHA-256-hashed bearer tokens, optional TLS certificate SHA-256 pinning, instant revocation, and 1-click remote host import under a site hub node (**Settings → Network & Discovery**).
- **Unified One-Click Unmatched Device Import Across All Network APIs**: Extended unmatched-device detection, inline **Import N device(s)** prompt, category inference, port-capacity sync, and idempotent re-sync matching across **Aruba Central**, **HP ArubaOS-Switch**, **MikroTik RouterOS**, **MikroTik SwOS**, **Nokia NSP / SR Linux** (including new **Sync Nokia Now** button), **Sagemcom Modem/Gateway**, and **HPE iLO** (joining Zyxel Nebula).
- **Flow Builder — Live JSON Editor View (`lanmap-v41.js`)**: Toggleable **`{ } JSON`** editor with live syntax/schema validation, formatting, copy, and two-way sync back to the visual canvas.
- **Wallboard / NOC TV Kiosk Mode Polish (`lanmap-v42.js`)**: Theme-aware HUD, live clock, critical-offline ticker, configurable rotation (Map, Stats, Audit, Rack, Automation, Isometric 3D), persistent presets, shareable `?wallboard=1` kiosk URLs, `Esc` exit, and 60s OLED burn-in pixel shift.
- **Context-Aware Floating Help Button (`lanmap-v54.js`)**: Bottom-right `?` button (auto-hidden in Wallboard mode) offering localized tips and shortcuts for the active tab.
- **Official Kubernetes Helm Chart & Linux `.deb` / `.rpm` Packaging (`deploy/helm/lannoc/`, `deploy/linux/`)**: Production Helm chart (PVC, Ingress, `NET_RAW`, optional PostgreSQL) and native Debian `.deb` / RPM `.spec` + `systemd` service unit.
- **31-Language i18n Parity**: Added all Phase 13 keys across all 31 `lanmap-i18n-*.js` packs (`0` missing keys).

### Fixed
- **Replay Timeline Scrubber (`lanmap-replay.js`)**: Fixed slider snap-back bug where `setPlaying(false)` reset `slider.value` before reading `e.target.value`; added `change` handler and event isolation on `#replay-bar`.
- **Inbound Flow Webhooks Card (`lanmap-v41.js`, `lanmap-v43.js`)**: Fixed async race condition where `renderFlowsView()` wiped out the card, and scoped it strictly to the Visual Flow Builder sub-tab.
- **AI Flow Builder Palette Parity (`lanmap_v51_features.py`)**: Exposed `act_ansible`, `act_semaphore`, `act_subflow`, and `act_plugin_block` to the AI Flow Builder prompt and offline fallback (`40/40` palette parity).

## [4.5.8] — 2026-12-11

### Fixed & Improved
- **Zyxel Nebula Topology Import (`nebula_client.py`, `serve_map.py`, `lanmap-live.js`)**: Nebula devices are no longer star-attached to the main router. Sync now reads real topology from Nebula (site topology endpoints, switch LLDP port tables, and device uplink fields, including port numbers) and falls back to a per-site **gateway → switch → AP** hierarchy (APs behind the site's PoE switch, remote-site gateways linked to the primary gateway). Auto-generated onboarding/`lan` star links are replaced; user-confirmed links are never touched.
- **Nebula Device Binding (`nebula_client.py`)**: Matches by Nebula device ID, serial, exact/near MAC (multi-interface gateways), IP, and name, plus a single-gateway ↔ single-router fallback. Matched devices adopt Nebula names (unless confirmed), category, `Zyxel <model>` vendor, and physical port capacity (including **USG LITE 60AX** = 5 ports, USG FLEX / ATP / SCR models, and GS/XGS switch port counts).
- **Patch Panel Port Counts (`network-map.html`, `lanmap-viz.js`, `lanmap-rack.js`)**: Logical onboarding `lan` links, Wi-Fi, Zigbee/Matter, and VPN links no longer occupy physical switch/router ports, and an explicit/Nebula-provided port capacity is respected instead of growing to the link count (fixes a 5-port router showing 39 ports).
- **Unmatched Device Diagnostics**: Nebula sync lists unmatched devices (name, model, MAC, IP) and reports how many topology links were wired — translated across all 31 languages (`0` missing keys).

## [4.5.7] — 2026-12-10

### Added & Improved
- **Zyxel Nebula One-Click Unmatched Device Import (`nebula_client.py`, `serve_map.py`, `lanmap-live.js`, `lanmap-i18n-*.js`)**: When **Sync Nebula Now** finds devices not yet on the topology map, it now offers an inline 1-click **Import N device(s)** prompt (`importUnmatched: true`), automatically infers device categories (`wifi`, `switch`, `router`, `network`), links imported nodes to the gateway, and matches on `devId` / `mac` / `ip` / `serial` on future syncs to prevent duplicates — fully translated across all 31 languages (`0` missing keys).

## [4.5.6] — 2026-12-10

### Added & Fixed
- **Themed AI Flow Builder Modal & Live Progress (`lanmap-v41.js`, `lanmap-icons.js`)**: Replaced the browser `window.prompt()` dialog in **AI Build** with a themed multi-line modal (`Ctrl+Enter` submit, localized `Cancel` button, animated `@keyframes ln-spin` progress spinner with live elapsed seconds, inline errors, and completion banner).
- **Topological DAG Auto-Layout for AI Flows (`lanmap_v51_features.py`, `lanmap-v41.js`)**: Added `_layout_flow_nodes()` so AI-generated workflows always arrange cleanly left-to-right (supporting linear chains, horizontal Y-branches, diamonds, and cycles) with zero stacked/overlapping nodes, and auto-expands the Flow canvas when flows grow wide or tall.
- **Strict AI Response Language Rule (`lanmap_v45_features.py`, `lanmap_v51_features.py`, `serve_map.py`)**: Wired the active UI language into `/api/v51/ai/build-flow` and enforced Copilot's configured `responseLanguage` (falling back only to English if prompted in English, preventing language misdetection such as Finnish → Italian).
- **31-Language Demo Flow Templates (`lanmap-v41.js`, `lanmap-i18n-*.js`)**: Translated all 7 starter Flow Templates in the **Templates…** dropdown and all 25 canvas/inspector node labels across all 31 language packs (`0` missing keys).
- **Zyxel Nebula `currentStatus` Online Detection (`nebula_client.py`)**: Added `currentStatus` / `current_status` parsing (strings, booleans, and `1`/`0`) and `devId` trimming for Nebula's `/{siteId}/online-status` response so online devices report accurately.

## [4.5.5] — 2026-12-10

### Fixed & Improved
- **Phase 10 Local AI & `AI Build` Flow Activation (`lanmap_v51_features.py`, `serve_map.py`)**: Wired `_ai_cfg()` to read the live `v45_ai_copilot.json` (`baseUrl`, `provider`, `model`, `responseLanguage`) configured in **Settings → Local AI & Copilot**, unlocking **AI Build** Flow generation, AI Executive Narrative, AI Incident Write-Up, AI Drift/CVE Explainer, and AI Flow Triage against local Ollama.
- **Zyxel Nebula Online-Status Parser (`nebula_client.py`, `lanmap-live.js`)**: Recursively walks nested `/online-status` JSON payloads (including device-type groups & multi-endpoint fallbacks) and surfaces a non-secret debug hint on **Test Nebula** if `onlineCount` is still `0`.
- **Lucide Side-Profile Brain SVG (`lanmap-icons.js`)**: Updated the AI category bubble & headings to use a clean side-profile Lucide brain SVG.

## [4.5.4] — 2026-12-10

### Added & Improved
- **Local AI / Ollama Copilot Upgrades (`lanmap_v45_features.py`, `lanmap_v51_features.py`, `lanmap-v45.js`, `serve_map.py`)**:
  - Added **AI Response Language** selector (`Auto (Match UI Language)` + all **31** languages) and localized the default System Prompt, `"You"` chat label, and AI error messages across all 31 packs.
  - Passed `"think": False` (with HTTP 400 fallback) and increased timeout to `180s` / `120s` so thinking models (`qwen3.5`, `gemma4`, `deepseek-r1`) respond in seconds without timing out.
  - Added an animated spinning Lucide loader SVG while thinking and a Lucide-style 3-node LAN NOC SVG badge on Copilot replies.
- **Unified Dashboard Profile & Workspace Modals (`lanmap-v29.js`, `lanmap-v50.js`, `lanmap_v50_features.py`)**:
  - Replaced browser `window.prompt()` popups with themed, 31-language **Dashboard Profile Editor** (checkboxes for visible tabs + default tab + read-only toggle) and **Create / Rename Workspace** modals.
  - Made all workspaces (including `Primary Network`) and Dashboard Profiles renameable, and localized default names & tab labels across all 31 packs.
- **UI, Auth & Documentation Polish (`lanmap-pro.js`, `lanmap-business.js`, `serve_map.py`, `lanmap-v48.js`, `lanmap-v47.js`, `lanmap-icons.js`, `lanmap-i18n.js`, `README.md`)**:
  - Synced Business Mode & Admin PIN tokens cleanly on login/logout and recognized Business Mode admin/editor sessions in `/api/auth/status` so Settings cards open unlocked immediately.
  - Moved White-Label Branding Save button into `.settings-card-head`, live-updated the brand preview while typing, replaced `🗺️` with the inline LAN NOC SVG logo, auto-localized `e.g.` → `esim.` (17 languages) across inputs, translated `v46CanaryEmpty` & `v46CveEmpty` across 30 packs, removed the `Tools | Settings` divider bar, converted Interactive Tour / Settings Hub / stopwatch (`U+2300–23FF`) / info (`U+2139`) icons to Lucide SVGs, and updated `README.md` Quick Start to feature the Windows Standalone Installer (`.exe`).

## [4.5.3] — 2026-12-09

### Fixed
- **Zyxel Nebula Online-Status Detection (`nebula_client.py`)**: Fixed `0/N device(s) online` by parsing the `{"data": [...]}` wrapper, boolean `online`/`isOnline`/`connected` fields, and `devId`/`deviceId`/`MAC`/`serialNumber` matching from `/{siteId}/online-status` (with `/sites/{siteId}/online-status` fallback).
- **Top-Bar Tab Divider (`lanmap-icons.js`)**: Replaced the curved `border-left` on `#tab-settings` with a clean straight vertical `::before` separator (`1px × 14px`) between **Tools** and **Settings**.

## [4.5.2] — 2026-12-08

### Fixed & Improved
- **Zero-Trust Remote Edge Ring UX (`lanmap_v53_phase12.py`, `lanmap-v53.js`, all 31 `lanmap-i18n-*.js` packs)**:
  - Moved peer configuration & enable toggle out of the Map overlay into a dedicated **Zero-Trust Remote Edge Ring** card under **Settings → Network & Discovery**.
  - Auto-hides the Map **Remote Edge** pill completely unless the ring, VPN Mesh (Tailscale/Headscale/NetBird), Cloudflare, or manual peers are enabled/configured.
  - Docked the Remote Edge widget cleanly inside `#bottom-left-dock` above bookmarks/legend with full 5-theme support (`Charcoal`, `Navy`, `Slate`, `Paper`, `Light`).
- **Icon-Only Close & Action Glyphs (`lanmap-icons.js`)**: Mapped `✕`/`✖`/`❌`, `✓`/`✅`, `✚`/`➕`, `➖`, `▶`, `⏸`, and `⏹` to crisp centered Lucide SVGs instead of falling back to the `(i)` info icon.

## [4.5.1] — 2026-12-08

### Added
- **Two Low-Glare "Soft Light" Themes (`network-map.html`, `lanmap-onboarding.js`, `serve_map.py`, `lanmap_v40_features.py`, all 31 `lanmap-i18n-*.js` packs)**:
  - **🌫️ Soft Light (Slate)** (`slate`) — muted blue-gray canvas (`#d9e0ea` / `#e6ebf2`) matching Charcoal & Navy.
  - **📜 Soft Light (Paper)** (`paper`) — warm stone/cream canvas (`#e8e2d5` / `#f2ede2`) for zero-glare daytime monitoring.

### Fixed
- **Zero Dark-Theme Flash on Reload (`network-map.html`)**: Applied the saved `lanmap_theme_v1` attribute and `<meta name="theme-color">` synchronously in `<head>` before first paint.
- **Light-Mode Contrast Fixes (`lanmap-v41.js`, `lanmap-v43.js`)**: Replaced hardcoded dark `rgba(15,23,42,.35)` backgrounds and light-on-dark hexes in the Flow Builder Node Palette headers with theme-aware CSS variables (`var(--panel-2)`, `var(--accent)`, `var(--teal)`, `var(--amber)`, `var(--purple)`, `var(--green)`), and updated the `dev` version badge to use `var(--amber)` with crisp contrast across all 5 themes.

## [4.5.0] — 2026-12-08

### Added
- **Unified Custom SVG Icon System (`lanmap-icons.js`, `network-map.html`, `lanmap-v48.js`, `lanmap-business.js`)**:
  - Built a 53-icon Lucide-style inline SVG icon library replacing OS emojis globally across tabs, card/modal headings, `button.btn` & `a.btn` action buttons, Rack Designer subtabs & power-stat labels, Command Palette (`Ctrl+K`), Help modal boxes, and Wallboard checklist items.
  - Replaced top-bar and Login Gate map emojis with the crisp **LAN NOC 3-node SVG app logo** (`#lanmap-brand-slot`), added a custom **3D-printer gantry/extruder SVG** for PrusaLink cards, and loaded `lanmap-icons.js` synchronously for zero `Ctrl+R` emoji flash.
- **Zero-Trust Remote Edge Ring on Map (`lanmap_v53_phase12.py`, `serve_map.py`, `lanmap-v53.js`)**:
  - Added `/api/v53/remote-edge` and a toggleable radial SVG overlay ring visualizing WireGuard, Tailscale, Cloudflare WARP, and ZeroTier remote peers around the LAN map.
- **Plugin SDK Guide, Live Manager & Hooks Modal (`lanmap-v53.js`, `lanmap-v47.js`)**:
  - Added a dedicated **LAN NOC Plugin SDK** modal under **Tools** with localized sample plugin scaffolding, capability badges (`poller`, `stats_card`, `flow_block`), and an **Available Plugin SDK Hooks** reference table across all 31 languages.
- **Rack Designer Dual-PSU Power Feed UX & Built-In Guide (`lanmap-v24.js`)**:
  - Added an explicit **Power Feed** selector (`Single PDU-A` / `Single PDU-B` / `Dual-PSU A+B`), color-coded slot feed badges, and a built-in **Guide** modal.
- **UniFi & Router/AP Telemetry for Wi-Fi Channel Congestion Radar (`lanmap_v49_features.py`, `serve_map.py`, `lanmap-v49.js`)**:
  - Upgraded the Wi-Fi Channel Radar to pull channel and neighbor AP data from **Ubiquiti UniFi Controller** (`/stat/rogueap`) and router/AP telemetry (ASUSWRT/AiMesh, Nebula, Aruba, Omada) when no local Wi-Fi NIC is present.

### Improved & Fixed
- **Unified 2-Zone Card Headers & Movable Audit/Stats Grids (`lanmap-live.js`, `lanmap-v41.js`)**:
  - Standardized Stats, Audit, and Tools card headers into a consistent 2-zone flex layout (`.ln-head-left` title + badges | `.ln-head-right` actions + `◀ ▶` arrows) and extended persistent `◀ ▶` & drag-drop card reordering (`initMovableGrid()`) to both `#stats-grid` and `#audit-grid`.
- **Collapsible Flow Builder Node Palette (`lanmap-v41.js`)**: Converted Node Palette subgroups into collapsible `<details>` accordion menus with block count badges.
- **Tools Workspace Organization (`lanmap-v45.js`, `lanmap-v47.js`)**: Moved **Patch-Panel & QR Cable Label Book** from Audit into **Tools → QR & Cable Print Studio**.
- **i18n**: Translated Stats grid `Columns` dropdown options in `selectOptionMap` and verified **0 missing keys** across all 31 language packs (`9/9` API smoke tests passing).

## [4.4.0] — 2026-12-08

### Added
- **Phase 10 — Deeper Local AI / Self-Hosted Ollama Integration (`lanmap_v51_features.py`, `lanmap-v51.js`)**:
  - Added `act_ai_analyze` Flow Node, Natural-Language **🧠 AI Build** Flow generator (gated behind Local AI settings), Opt-In AI Incident Write-Up & Branded PDF/Markdown/Ticket Report Author, AI Executive NOC Narrative, AI Config-Drift/CVE Explainer, AI Fuzzy Import/CMDB Matcher, and Natural-Language Map Filter.
- **Phase 11 — Deep Telemetry, Active Switch Control, Physical Rack Ops & Cloud Backups (`lanmap_v52_guest_delivery.py`, `lanmap_v52_phase11.py`, `lanmap-v52.js`)**:
  - **Automated Daily Guest Wi-Fi QR Printing, FTP/FTPS/SFTP Push & Public Infoscreen**: Zero-dep pure-Python ISO/IEC 18004 QR encoder, branded SVG/PNG/A4-PDF/PostScript posters, zero-login `/guest-wifi/screen`, `/guest-wifi/qr.svg`, `/guest-wifi/qr.png`, IPP (`:631`)/RAW (`:9100`)/CUPS/Windows auto-printing, FTP/FTPS/SFTP digital signage push, and Cron morning scheduler.
  - **Zero-Dep NetFlow / sFlow / IPFIX Traffic Matrix (`:2055` / `:6343`)**, **Active Switch Port Control** (1-click PoE Bounce, Access VLAN Swap & Port Label → ITIL Change Log), **Rack Environmental & Leak Sensor Wall** (HA/Shelly/SNMP), **ISP Outage & SLA Dispute Evidence Pack** (HTML/PDF & CSV), **Dual-PSU & UPS A/B Power Bus Redundancy Planner + Failure Simulator** in Rack Designer, and **Automated Settings & Snapshot ZIP Backups to TrueNAS & Google Drive**.
- **Phase 12 — Hot-Loadable Plugin SDK & Live Incident War Room (`lanmap_v53_phase12.py`, `lanmap-v53.js`)**:
  - **LAN NOC Plugin SDK (`/data/plugins/`)**: Drop-in Python plugins for custom vendor pollers, dynamic Stats cards, and Visual Flow Builder blocks (`act_plugin_block`) with hot-reload and 1-click sample scaffolding.
  - **Live Incident War Room (Multi-User)**: Incident ownership (Open/Claim/Resolve), pinned Map-Node War Room notes with live Map overlay, and TTL-backed Device Action Collision Locks (`HTTP 409 Conflict` anti-double-reboot).

### Fixed & Improved
- **31-Language Native Translation & UI Audit**: Completed native 31-language translations for all Phase 7–10 keys + Zyxel Nebula hint, fixed `#audit-view` heading/dropdown translation in `lanmap-i18n.js`, localized remaining fixed strings across `v52`/`v53`/`v24`, fixed `#stats-grid`/`#audit-grid` card header wrapping overflow (`lanmap-v41.js`, `lanmap-v44.js`), and verified Settings/Tools/Audit placement (`classifyCard()` respects `v26Cat`/`settingsCat`/`cat`).

## [4.3.3] — 2026-12-08

### Fixed
- **Zyxel Nebula Device Discovery (`nebula_client.py`)**: Switched device polling to the official Nebula OpenAPI v1 `GET /organizations/{orgId}/sites/devices` endpoint (supporting nested `site → devices[]` and flat lists) with automatic fallback to `/{siteId}/devices`, `/sites/{siteId}/devices`, and `/{siteId}/online-status` enrichment — fixing `Connected: 1 site(s), 0/0 device(s) online`.
- **Zyxel Nebula `401`/`403` Guidance (`nebula_client.py`, `network-map.html`)**: Added explicit guidance on `401`/`403` errors and in the Zyxel Nebula Settings card explaining to use a user-level **NCC OpenAPI Key** (*My Devices & Services → NCC OpenAPI Key*) instead of a Site-Level API Key.

## [4.3.2] — 2026-12-07

### Fixed
- **Zyxel Nebula OpenAPI v1 (`nebula_client.py`)**: Fixed authentication header typo (`X-ZyxelNebula-APIKey` → `X-ZyxelNebula-API-Key`), added `Content-Type: application/json`, and included the API validation error body on non-2xx responses — resolving `HTTP 422 Unprocessable Entity` on `/organizations/{orgId}/sites`.

## [4.3.1] — 2026-12-07

### Fixed
- **Static JS Serving (`serve_map.py`)**: Added `lanmap-v48.js`, `lanmap-v49.js`, and `lanmap-v50.js` to `STATIC_FILES` and auto-registered all `APP_DIR/lanmap-*.js` files so Phase 7, 8, and 9 UI modules (including **White-Label Branding**, **Ticketing**, **IT Glue**, **CMDB**, **Spot-Price**, **Post-Mortems**, **Atlassian JSM Assets**, and the **PrusaLink 3D Printer Stats card**) load cleanly without HTTP 404.
- **Language Pack Syntax (`lanmap-i18n-*.js`)**: Fixed missing trailing comma after `waitingRouterTelemetry` in 9 language packs (`cs`, `de`, `et`, `fr`, `it`, `lt`, `lv`, `pl`, `sv`), restoring green `node --check` CI across all 31 packs.
- **Automated Smoke Tests (`tests/test_api_smoke.py`)**: Strengthened `test_01_ui_and_status_page` to verify HTTP `200` on every `<script src="...">` tag in `network-map.html`.

## [4.3.0] — 2026-12-07

### Added — Phase 9 Complete: Autonomous Flows, Cross-Integration Pipelines, Atlassian JSM Assets, MSP Workspaces & Full PrusaLink Control
- **⏱️ 24/7 Autonomous Flow Scheduler, Approvals & Flap-Damping (`lanmap_v50_features.py`, `lanmap-v50.js`)**:
  - Background daemon scheduler continuously evaluating enabled Cron, Offline, and Spot-Price Flows with configurable interval, max runs/hour circuit-breaker, cooldowns, and a live **Human-in-the-Loop Admin Approval Queue** (`⚙️ Settings → Automation & Power`).
- **🔀 Cross-Integration Flow Pipelines (`lanmap_v41_features.py`, `lanmap-v41.js`)**:
  - Added **Pull & Pipelines** nodes (`Pull IT Glue`, `Pull CMDB / JSM`, `Pull RMM Alerts`, `Pull Open Tickets`), **Filter & Map Fields** (`{{item.*}}`, `{{node.ip}}`, `{{prev.output}}`), **Flap Guard (Max/hr)**, **Admin Approval Gate**, **Quarantine Rogue Host**, **Sync Atlassian JSM Assets**, and **Call Sub-Flow** — plus **2 new MSP Templates** and **Live Animated Canvas Execution**.
- **🔷 Atlassian JSM Assets (Insight) CMDB (`⚙️ Settings → MSP & RMM`)**: Workspace/Schema config, Test Connection, Dry-Run Preview, Sync Now, and auto-link option for Jira tickets.
- **🏢 Standalone Multi-Tenant / Client Workspaces (`⚙️ Settings → Business Mode`)**: Create, switch, and delete isolated client workspaces (works 100% standalone without IT Glue, with optional IT Glue Org ID).
- **🟢 White-Label Public / Internal Status Page (`/status`)**: Upgraded `/status` with Company White-Label Branding, 30-day device uptime bars, and Planned Maintenance Windows (`⚙️ Settings → Alerts, Backups & Reports` & `🧰 Tools`).
- **🖨️ Conditional PrusaLink 3D Printer Stats Card (`📊 Stats`, visible only when active)**:
  - Live `/api/v1/status` + `/api/v1/job` telemetry: printer state badge, Nozzle/Bed temps (`current/target °C`), Speed/Flow %, Z-height, active `.gcode`/`.bgcode` filename & size, Progress % bar, Elapsed time, Time remaining, and ETA.
  - Admin-gated **⏸ Pause**, **▶ Resume**, and **⏹ Stop** (with confirmation) job controls.
  - Collapsible **📂 Files & Storage** drawer: storage selector with free space, folder browsing, 1-click **▶ Start Print**, and **📤 Upload G-Code** with optional **Auto-print**.
- **🛡️ Security, Lifecycle, DR & Wallboard**: **🚫 Automated Rogue-Host Quarantine**, **📡 Syslog / SNMP Trap Flow Trigger Rules**, **🧪 Disaster-Recovery Backup Drill & Integrity Verifier** (JSON SHA-256 + latest snapshot + SQLite `PRAGMA integrity_check`) in **`🛡️ Audit`**, **💰 Hardware 3-Year Replacement / TCO Forecast** in **`📊 Stats`**, and **🧊 Isometric 3D-Style Wallboard View** in **`🧰 Tools`**.
- **🧪 Automated API Smoke-Test Suite (`tests/test_api_smoke.py`)**: Zero-dependency Python `unittest` suite booting `serve_map.py` on an ephemeral port and testing `/`, `/status`, `/api/v41/power/cost`, 3-slot branding upload/reset, Flow templates/dry-run, and all Phase 7/8/9 endpoints.

### Improved & Fixed
- **Stats Category Filter Pills (`lanmap-v41.js`)**: Automatically hide empty category pills (e.g. Ops & Automation when 0 cards match), show live `(N)` card counts, and auto-fallback to **All Cards** if the active pill becomes empty.
- Removed duplicate unreachable `/status` route in `serve_map.py` and fixed `/api/v50/prusa/status` to read live `prusaEnabled` & `prusaHost` directly from `settings.json`.
- Verified **100% 31-Language Parity** (`2,388` keys across all **31** packs, **0 missing**) and **5/5 API smoke tests passing**.

## [4.2.0] — 2026-12-07

### Added — Phases 7 & 8 Complete + Expanded Visual Automation Flow System
- **Enterprise White-Label Branding, Ticketing & IT Glue MSP Bridges (`lanmap_v48_features.py`, `lanmap-v48.js`)**:
  - **🏢 Company White-Label Branding** (`⚙️ Settings → Appearance & Map`): Upload **3 size-bounded logo slots** — **Topbar Logo** (max `1 MB`, CSS-capped at `140px` width & configurable `16–36px` height), **Reports & Posters High-Res Logo** (max `3 MB` for PDF Reports, Post-Mortems, QR Posters & Wallboard), and **Favicon / App Icon** (max `512 KB`) — plus custom Brand Title & Subtitle overwriting `🗺️ LAN NOC` with 1-click Reset to Default.
  - **🎫 Ticketing System API Integrations** (`⚙️ Settings → MSP & RMM`): Supports **Zendesk**, **Jira Service Management**, **Zoho Desk**, and **Zammad** with `${ENV:VAR}` secret resolution, Test Connection, ticket deduplication, auto-create/auto-resolve options, manual creation, and live Open/Resolved ticket list.
  - **📘 IT Glue MSP Documentation Sync** (`⚙️ Settings → MSP & RMM`): Supports US/EU/AU regions, Test Connection, Dry-Run Preview, Sync Now for devices/VLANs/SSL/Topology SVG, and saved `nodeId → IT Glue` deep links.
- **Spectrum, Presence, Energy, Crypto, CMDB, Post-Mortem & Audio Suite (`lanmap_v49_features.py`, `lanmap-v49.js`)**:
  - **📡 Wi-Fi Channel Congestion & Neighbor AP Radar** (`📊 Stats`): Scans neighbor APs (`netsh` / `nmcli`), plots 2.4 GHz channel-overlap bars, and recommends **Best 2.4 GHz** & **Best 5 GHz** channels.
  - **🏠 Family / Presence & Screen-Time Dashboard** (`📊 Stats`): Track phones/laptops by IP/MAC with Home/Away badges, daily online minutes, arrival/departure timeline, Home Assistant webhook triggers, and 1-click Parental Pause toggle.
  - **⚡ Real-Time Electricity Spot-Price Rack Cost Tracker** (`📊 Stats`): Live hourly Nord Pool / `spot-hinta.fi` pricing (`FI/SE/NO/DK/EE/LV/LT`) paired with Rack Power watts for real-time `€/h`, today's cost, estimated monthly cost, 24h bar chart, and spike alerts.
  - **🔐 SSL/TLS & SSH Weak-Cipher Scanner** (`🛡️ Audit`): Inspects HTTPS endpoints for TLS 1.0/1.1 & weak ciphers and SSH (`:22`) servers for outdated banners & deprecated `ssh-rsa` / weak KEX algorithms.
  - **🗄️ NetBox / Snipe-IT Two-Way CMDB Sync** (`⚙️ Settings → MSP & RMM`): Test Connection, Dry-Run Preview, and Sync Now for racks, devices, IPAM/VLANs, and cables.
  - **📝 Automated Incident Post-Mortem Generator** (`🛡️ Audit`): 1-click Markdown (`⬇ MD`) and branded printable PDF (`🖨️ PDF`) post-mortems with downstream topology blast radius, SLA impact %, timeline, and optional local Ollama AI root-cause summary.
  - **🔊 NOC Audio / Voice Alerts & Wallboard Chimes** (`⚙️ Settings → Alerts, Backups & Reports`): Web Audio API chimes + Web Speech API TTS with volume slider, Test buttons, Wallboard-only mode, and quiet-hours schedule.
- **Expanded Visual Automation Flow System (`lanmap_v41_features.py`, `lanmap-v41.js`)**:
  - **8 Triggers** (added Spot-Price Spike, Presence Event, UPS Low Battery, SSL/Cipher Alert, Inbound Webhook), **5 Logic Gates** (added Time-of-Day Gate & HTTP Status Check), and **New Actions** (HTTP Webhook, Create Ticket, Post-Mortem Report, IT Glue Sync, NetBox/Snipe-IT Sync, Audio Chime/TTS).
  - Added **📚 5 Ready-to-Use Flow Templates**, **Duplicate**, **Export/Import JSON**, **Delete**, and persistent **⏱️ Recent Runs** execution history.

### Improved & Fixed
- Fixed `/api/v41/power/cost` GET/POST routing and `rateEurKwh` / `rate` persistence in `serve_map.py`.
- Added **🍯 Canary / Honeypot Port Trap** shortcut card under **⚙️ Settings → Security & Access** linking directly to **🛡️ Audit**.
- Fixed live language translation for the topbar **`🧭 Tools`** button across all **31 languages** (`v42ToolsBtn`) and wired `LanMapV47`/`V48`/`V49.refreshLanguage()` in `lanmap-i18n.js`.
- Themed all inputs, selects, textareas, and search boxes inside **LAN NOC Operations Suite** and **Command Palette (`Ctrl+K`)** (`lanmap-noc-plus.js`) with `box-sizing: border-box`.
- Simplified **README Quick Start** (removed unnecessary `.env` boilerplate — everything is configured via the Setup Wizard & Settings) and updated Native Linux `systemd` copy command.
- Verified **0 missing `/api/*` endpoints** across all JS modules and **100% 31-Language Parity** (`0 / 31` missing keys).

## [4.1.0] — 2026-12-07

### Added — Phases 3, 4, 5 & 6 Complete
- **Dedicated `🧰 Tools` Tab, Unified QR/Cable Print Studio & Daily Guest Wi-Fi QR (`lanmap_v47_features.py`, `lanmap-v47.js`)**:
  - Consolidated NOC utilities into a top-level **`🧰 Tools`** workspace with clickable **`🔗 Links`** chips.
  - **Unified QR & Cable Print Studio** with live visual print-sheet preview, 31-language label selector, customizable label sizes, bulk **Device Asset QR Stickers**, and localized **Cable Book** & **Patch-Cord** printable sheets with Back buttons.
  - **Daily Guest Wi-Fi Login & Auto-Rotating QR** supporting **OpenWrt (LuCI / uBUS RPC)**, ASUSWRT, UniFi, Omada, MikroTik, Fritz!Box, Zyxel, and Manual mode with a 31-language printable Lobby Poster and optional Discord/Telegram/Home Assistant webhook delivery.
  - **Interactive New-User Spotlight Onboarding Tour** (replayable anytime from `❓ Help` and `🧰 Tools`).
- **Local AI / Ollama NOC Copilot & Next-Wave NOC Suite (`lanmap_v45_features.py`, `lanmap-v45.js`)**:
  - New **🧠 Local AI & Copilot** Settings category for 100% local **Ollama** or OpenAI-compatible endpoints with live topology/event/port context and quick prompt chips.
  - **Reverse-Proxy Route Map** (NPM, Traefik, Caddy, Cloudflare auto-import + dangling route & TLS probing), **Synthetic HTTP/JSON/Keyword API Watchdog**, **Firewall Rule & VLAN Matrix Visualizer** (`ANY → ANY` warnings), **Patch-Panel & Wall-Jack Cable Book**, and **UPS Graceful Shutdown Sequencer** (moved into **`⚡ Automation`** alongside Self-Healing Rules & Smart Plug Power-Cycle).
- **Detection, Fleet & Multi-Site Intelligence (`lanmap_v46_features.py`, `lanmap-v46.js`)**:
  - **Canary / Honeypot Port Trap** (real decoy TCP listeners), **Firmware & CVE Vulnerability Radar**, **ITIL Change-Request Log**, **Multi-Site Hub-and-Spoke Federation ("NOC of NOCs")**, **RTSP / ONVIF Camera & NVR Live Thumbnail Wall**, **SMART Disk / NVMe Wear & RAID Health Tracker**, **Live Bandwidth Blame-O-Meter**, **IPv6 Prefix & SLAAC Visualizer**, **Latency & Cloud/Game-Server Live Ping Matrix**, and **Interactive PoE Budget & Switch Thermal Planner**.
- **Resilience, Compliance & Multi-DB Business Mode (`lanmap_v44_features.py`, `mysql_client.py`, `mssql_client.py`, `sqlite_client.py`)**:
  - **Chaos / Failover Simulator ("Click to Cut Cable")**, **One-Click ISO 27001 / NIS2 Compliance & MSP Audit Pack (ZIP)**, **Public IPv4/IPv6 ASN, Reverse DNS & DNSBL Monitor**, **Live Config Drift Alerting**, and zero-dependency **MySQL/MariaDB**, **Microsoft SQL Server (MSSQL)**, **PostgreSQL**, and **Bundled SQLite (WAL)** Business Mode backends (renamed **SQL-Backed Multi-User**).
- **Windows Standalone & Packaging Upgrades**:
  - Silent background subprocesses (`CREATE_NO_WINDOW`) on Windows, **"Open in Chrome / Chromium App-Mode"** & **"Open in Default Browser"** tray menu options (`lanmap_win.py`), automatic `?v=<version>-<sha>` JS cache-busting in `serve_map.py`, and wildcard `Dockerfile` packaging.

### Improved & Fixed
- Fixed **Network Event Timeline** in **`🛡️ Audit`** auto-rendering on tab load and **Refresh**.
- Locked and grayed out **all Settings checkboxes** automatically when not in Admin mode.
- Fixed topbar mounting for **`🧭 Tools`**, **`🔍 Ctrl+K` / `⌘K`** Command Palette (with shortcut footer), and **`🛠 NOC`** Operations Suite; removed duplicate topbar palette icon.
- Fixed **Power Cost & Thermal** (`1320 W` bug) to sum real mounted `rack_cabinets.json` devices + added a dedicated Settings card under **🤖 Automation & Power** with **Include Rack Designer racks** and non-rack extra devices.
- Fixed **Wi-Fi Heatmap** SVG toggle & **Visual Path Tracer** node dropdowns, audited all **70 Settings cards** and **45 Related Link chips**, fixed `LanmapI18n` typo in `lanmap-noc-plus.js`, localized `/mobile`, and verified **100% 31-Language Parity** (`2,079` `ui.*` + `79` `ids.*` keys, **0 missing**).

## [4.0.5] — 2026-12-06

### Improved & Fixed
- **Onboarding & Business Mode SQLite Polish** (`lanmap-onboarding.js`, `lanmap-business.js`):
  - Fixed `.ob-select` theming in the Onboarding Wizard so the SQL backend dropdown matches Charcoal, Navy, and Light themes.
  - Hid the unnecessary connection URL box and **🧪 Test** button when **📦 Bundled SQLite** is selected so it works out of the box with zero configuration (`sqlite://business.db`).

## [4.0.4] — 2026-12-06

### Added
- **Onboarding Wizard SQLite Option & PostgreSQL vs. SQLite Help Modal** (`lanmap-onboarding.js`, `lanmap-business.js`):
  - Added the **Bundled SQLite (Windows / RDS Fallback)** backend option and external SQL recommendation banner directly inside the First-Run Onboarding Wizard's Business Mode step.
  - Added a **❓** comparison button in both **Settings → Business Mode** and the **Onboarding Wizard** opening a localized **PostgreSQL vs. Bundled SQLite — Pros & Cons** modal across all 31 languages (`1,886` `ui.*` + `75` `ids.*` keys, **0 / 31** missing).
- **Branded Windows Startup Recovery Screen** (`lanmap_win.py`):
  - Replaced Edge WebView2's built-in connection error screen with a dark-themed **LAN NOC — Local Server Unavailable** recovery page showing the exact error, path to `windows-launcher.log`, and a **🔄 Retry Connection** button.

## [4.0.3] — 2026-12-06

### Fixed
- **Windows Standalone Launcher (`serve_map.py`, `lanmap_win.py`)**: Restored `serve_map.create_http_server(host, port)` required by the Windows desktop launcher (`lanmap_win.py`), fixing `"127.0.0.1 refused to connect"` on startup, and added launcher error logging to `%LOCALAPPDATA%\LanMap\data\windows-launcher.log`.

## [4.0.2] — 2026-12-06

### Added
- **Bundled SQLite Business Mode Backend (Windows / RDS Fallback)** (`sqlite_client.py`, `business_mode.py`, `lanmap-business.js`, `build.ps1`):
  - Added a zero-dependency stdlib `sqlite3` (WAL mode + 10s `busy_timeout` + `foreign_keys=ON`) drop-in Business Mode backend (`sqlite://business.db` or shared Windows RDS paths like `sqlite:///C:/ProgramData/LanMap/business.db`) supporting full RBAC, security groups, persistent sessions, optimistic topology version locking, user preferences, and Audit Log without installing an external SQL server.
  - Added a **Database Backend** selector in **Settings → Business Mode** with a prominent recommendation banner advising an external SQL server (**PostgreSQL**) for production and multi-host deployments.
  - Added **SQLite 3 (Public Domain)** to **About LAN NOC → Open-Source Modules & Licenses**, bundled `sqlite3` / `_sqlite3` in the Windows standalone installer, and verified **100% 31-Language Parity** (`1,879` `ui.*` + `75` `ids.*` keys, `0 / 31` missing).

## [4.0.1] — 2026-12-06

### Fixed
- **Windows Standalone Installer (`build.ps1`)**: Fixed `"127.0.0.1 refused to connect"` startup crash in `LAN-NOC-Setup-4.0.0.exe` caused by PyInstaller missing hidden imports for `lanmap_v37`–`v43` feature modules, `gcp_client`, `lanmap_git_backup`, `router_fw_client`, `lanmap_self_update`, and `mobile.html`. Updated `build.ps1` to auto-bundle every local `*.py` module and `mobile.html` automatically.

### Added
- **Unified Report & Export Center**: Unified **Exec Report**, **Health Report**, **Runbook Binder (PDF)**, and **Asset Register (CSV)** inside **Settings → Alerts, Backups & Reports** alongside Scheduled Email / PDF / XML Reports and Digest Preview, plus a direct `⚙️` shortcut from **Audit → Smart Health Advisor** (`1,876` `ui.*` + `75` `ids.*` keys, **0 / 31** parity failures).

## [4.0.0] — 2026-12-06

### Added
- **Dedicated `⚡ Automation` Tab, Visual Flow Builder, SSH Key Vault & Remote Console** (`lanmap_v41_features.py`, `lanmap-v41.js`):
  - Interactive dot-grid **Visual Flow Builder** with draggable nodes, green/red branch wires, **Bash via SSH** & **PowerShell (SSH / Local)** script blocks, Ansible Playbooks, Semaphore/AWX, Smart Plugs, Docker, Proxmox, WoL, Maintenance Check, Dry-Run & Live Execution Trace.
  - **Inbound Flow Webhooks & Event Trigger Bus** (`lanmap_v43_features.py`, `lanmap-v43.js`): Per-flow secret `POST /api/v41/flows/webhook/<id>` endpoint (`X-Webhook-Secret` / Bearer / query) with Copy URL, Copy `cURL`, Dry-Run Test, Rotate Secret, and Recent Inbound Trigger log for Home Assistant, UPS NUT, Grafana, Zabbix, and Uptime Kuma.
  - **Secure SSH Key Vault** (`/data/ssh_keys/`, `0600` perms): Ed25519 keypair generation, private key import, copyable `.pub`, SHA-256 fingerprint preview, and automatic discovery of manually mounted `:ro` keys + in-app Docker mount guide.
  - **Quick Remote Console & Saved Scripts Library**: Run Bash over SSH, PowerShell over SSH, or Local PowerShell against topology hosts using saved Vault keys, plus **Wake-on-LAN & Dependency Boot Orchestrator** with TCP readiness checks.
- **Dedicated `🛡️ Audit` Tab, Security Watchtowers & Visibility Suite** (`lanmap_v40_features.py`, `lanmap_v42_features.py`, `lanmap-v40.js`, `lanmap-v42.js`):
  - **Smart Network Health Advisor & Attack Surface Grade (`A+`–`F`)** with automated SPOF, CIDR overlap, SSL expiry, unapproved MAC, and jitter findings + 1-click jump-to-node links.
  - **Executive NOC Report Builder (`/api/v40/exec-report`)** (themed HTML/PDF export), **Planned Maintenance Windows** (alert & SLA suppression), **UPS Power Outage Simulator**, **Split-DNS Diagnostics Studio**, **MSP Hardware Asset Register + CSV (`/api/v40/assets.csv`)**, and **Self-Healing Automation Rules** (with Ansible Playbook & Semaphore/AWX execution).
  - **3-2-1 Backup Health Auditor (`A+`–`C`)**, **Rack Power Cost & Thermal Calculator (`€/month` & `BTU/h`)**, **SSL/TLS Certificate Watchtower**, **Rogue DHCP & ARP Spoof Guard** (with 1-click Approve Baseline), **WAN Speedtest Tracker** with SVG sparkline, **Docker Compose & Port-Map Visualizer**, **Incident Timeline & Device Runbooks**, and **Stats Category Filter Pills**.
  - **🧭 NOC Tools Suite**: **Topology Time-Travel Diff Slider** (Git snapshots), **Visual Path & Hop Tracer**, **Wi-Fi Coverage Heatmap**, **NOC Wallboard TV Mode**, **Discovered Devices Inbox**, and **🏢 Multi-Floor / Multi-Building Riser Links** with 1-click floor switch & map jump portals.
- **External Secrets Bridge & PWA Mobile Quick-Actions (`v4.3`)** (`lanmap_v43_features.py`, `lanmap-v43.js`, `mobile.html`, `manifest.json`, `sw.js`):
  - **External Secrets Bridge** (**Settings → Security & API**): Runtime resolution for `${ENV:VAR}`, `${VAULT:path#key}` (HashiCorp Vault KV), `${BW:item#field}` (Bitwarden CLI), and `${OP:op://vault/item/field}` (1Password CLI) with live masked Reference Tester.
  - **PWA Mobile Quick-Actions (`/mobile`) & Web Push Alerts** (**Settings → Alerts, Backups & Reports**): Standalone touch-friendly mobile dashboard for 1-tap Outage Check, WoL, Smart Plugs, Run Automation Flows, and Browser/Service Worker Push Notifications.
  - **Visual CIDR / VLAN Subnet Planner** in IPAM (`lanmap-v40.js`).

### Improved & Fixed
- **Stats Grid & Refresh Reliability**: Fixed an infinite 60ms `MutationObserver` → `applyStatsOrder` DOM reorder loop that caused hover outline flickering and dropped clicks in Stats; scoped card dragging strictly to card headers outside interactive controls; cached `renderUptimePanel` / `renderAiMeshList` / `renderEventsTimeline` HTML to eliminate SSE hover flicker; standardized all Refresh buttons with uniform `⏳ → ✓ → 🔄` press feedback and zero scroll jump.
- **Clickable Module Dependency Chips**: Added live-status `🔗 Links / Requires:` chips across interdependent cards in Stats, Audit, and Settings.
- **UI & Localization Polish**: Added solid themed `.modal-card` / `.modal-head` backgrounds, labeled Rack Designer `⚡ [ 15 ] W` and `U [ 1 ]` inputs, added `dev` branch + commit SHA indicator on dev builds (excluded on `main` / releases), fixed IPAM Pro false conflicts & 1240px alignment, and verified **100% 31-Language Parity** (`1,873` `ui.*` + `75` `ids.*` keys, `0 / 31` missing).

## [3.7.0] — 2026-12-05

### Added
- **Google Sign-In / Google Workspace SSO + IdP Presets** (`lanmap_v35_features.py`, `lanmap-v35.js`, `lanmap-business.js`):
  - Added 1-click OIDC Provider Presets (**Google / Google Workspace**, **Microsoft Entra ID**, **Authentik**, **Authelia**, **Keycloak**, **Custom OIDC**), optional **Allowed Domain** (`hd` / email domain check), **Admin Email allowlist**, branded **Sign in with Google** / **Sign in with Microsoft** login buttons, and IdP group-mapping hints.
- **Google Cloud Platform (GCP) Hybrid Cloud** (`gcp_client.py`, `lanmap-gcp.js`):
  - Zero-dependency GCP integration right next to Microsoft Azure & AWS under **Cloud & Hybrid** — monitors **VPC Subnets** (with local LAN CIDR overlap warnings), **Cloud VPN Tunnels**, **Compute Engine VMs**, and **GKE Clusters**, plus official **Google Cloud (GCP)** SVG brand icon (**63+ built-in brand icons**) and 1-click **＋ Add to Map**.
- **Require Login Screen (Private Mode)** (`serve_map.py`, `lanmap-business.js`):
  - New **Security, API & System** toggle enforcing real backend auth on `/api/*` GET routes behind a full-screen login gate supporting **Username + Password**, **Username + Password + 2FA**, **SSO (Google / Entra ID / OIDC)**, or **Admin PIN** (with lockout guard).
- **Zero-Dep TOTP 2FA (RFC 6238)** (`lanmap_v37_features.py`, `lanmap-business.js`):
  - Pure stdlib 6-digit TOTP setup & verification for Business Mode accounts (compatible with Google Authenticator, Bitwarden, 1Password, Authy).
- **1-Click Git Backup Diff & Restore** (`lanmap_git_backup.py`, `lanmap-v35.js`):
  - Inspect node/link diffs and restore any past `topology.json` commit from GitHub/Gitea/GitLab (with automatic local safety snapshot before restore).
- **Docker & Proxmox VE Quick-Actions** (`lanmap_v37_features.py`, `lanmap-v35.js`):
  - RBAC-gated **Start / Restart / Stop** controls for Docker containers (Unix socket or TCP `:2375`) and Proxmox VE QEMU VMs / LXC containers.
- **Side-by-Side Front + Rear Rack Designer** (`lanmap-v24.js`):
  - Selecting **Front + Rear** now displays both cabinets side by side with cross-side drag-and-drop and click-to-prefill U + side.

### Improved & Fixed
- **Unified Blue/Green Integration Status Badges & `Enable Integration` Toggles**: Standardized status badges (`Not Configured` blue → `Enabled`/`Paired`/`Configured` green) and enable toggles across Home Assistant, IKEA DIRIGERA, Nokia NSP/SR Linux, AdGuard/Pi-hole, Ansible, Azure, GCP, Fiber ONT, AWS/Cloudflare, Syncro/Datto RMM, Business Mode, OIDC, VPN Mesh, and Git Backup.
- **Stats Grid Polish**: Restored `◀ / ▶` move arrows on all `.v24-card` Stats cards, pinned `.stats-move-btns` cleanly to the far right (`order: 99`), removed stray `margin-top: 16px` on `.v24-card` inside `#stats-grid` for even row heights, and paginated **Service Latency & TLS Expiry** and **VLAN Segmentation & Exposed Ports Audit** (10/page + Show All).
- **Settings Polish & Licenses**: Dynamic `80`/`443` HTTPS port placeholder in Fiber ONT, muted placeholders across Fiber/AWS/OIDC/Nokia, `order: 9999` on **Reset & Setup Wizard**, updated open-source licenses in **About LAN NOC**, and **100% 31-Language Parity** (`1,545` `ui.*` + `73` `ids.*` keys, `0` missing).

## [3.6.0] — 2026-12-05

### Added
- **Git-Backed Topology & Switch Config History** (`lanmap_git_backup.py`, `serve_map.py`, `lanmap-v35.js`):
  - Zero-dependency REST integration supporting **GitHub**, **Gitea / Forgejo**, and **GitLab** (no external `git` binary required inside Docker/Linux/Windows).
  - Manually push or enable **Auto-push on Topology Save** (debounced background commit) for `topology.json` and optional `switch-configs.json` snapshots with clickable commit SHA history under **Settings → Alerts, Backups & Reports**.
- **`dev` Git Staging Branch & Automated GitHub Actions CI** (`.github/workflows/ci.yml`, `.github/workflows/docker-release.yml`):
  - Added automated CI running Python syntax checks (`py_compile`), JavaScript syntax checks (`node --check`), and a **31-Language i18n Parity Audit** on every push/PR to `dev` and `main`.
  - Pushes to `dev` now automatically build & publish `ghcr.io/stsfin/lannoc:dev` and `stsfin/lannoc:dev` without touching `:latest`.
- **100% 31-Language Parity**: Added all 10 new `v36Git*` keys across all 31 standalone `lanmap-i18n-*.js` packs (`1,495` `ui.*` + `72` `ids.*` keys, `0` missing).

## [3.5.1] — 2026-12-05

### Improved & Fixed
- **Themed Settings Inputs Across All Integrations**: Extended LAN NOC's themed input, select, textarea, and focus styles in `network-map.html` to cover all `.settings-card` and `.modal-card` inputs — fixing unthemed browser-default boxes in AdGuard/Pi-hole, AWS & Cloudflare, Microsoft Azure, Fiber ONT, Tailscale/Headscale/NetBird, Syncro/Datto RMM, Smart Plug Power-Cycle, Guest Wi-Fi/QR Stickers, Ansible Semaphore/AWX, OIDC/SSO, Business Mode PostgreSQL, and Zyxel Local ZyOS DAL across all themes.
- **Checkbox Label Spacing**: Added global `label.chk` flex-gap styling (`gap: 8px`, `accent-color: var(--accent)`) so checkboxes and their labels (OIDC/SSO, AWS, Cloudflare, VPN Mesh, Azure, Fiber, Business Mode) always have clean spacing and alignment.
- **Standalone Zyxel EE3110 / EE4600 (Local ZyOS DAL) Settings Card**: Extracted local ZyOS DAL router/AP settings out of the Zyxel Nebula Cloud card into its own dedicated Settings card under **Switches & Wi-Fi APs** with a localized title and explanation across all 31 languages (`1,485` `ui.*` + `72` `ids.*` keys, `0` parity failures).

## [3.5.0] — 2026-12-05

### Added
- **OIDC / SSO Login for Business Mode** (`lanmap_v35_features.py`, `business_mode.py`, `lanmap-v35.js`):
  - Zero-dependency OpenID Connect PKCE (`S256`) supporting **Authentik**, **Authelia**, **Keycloak**, and **Microsoft Entra ID** via `.well-known/openid-configuration` discovery, automatically mapping IdP `groups` claims to LAN NOC Security Groups (`Administrators`, `Network Engineers`, `Operators`, `Viewers`).
- **Real-Time Multi-User Presence & Live SSE Auto-Sync** (`/api/v35/presence`, `/api/v35/events`):
  - Displays live **`👥 N online`** presence in the topbar with active user & tab tooltips, and broadcasts `topology_updated` over SSE when `pgVersion` bumps so open browsers stay in sync automatically.
- **Tailscale / Headscale / NetBird Live VPN Mesh Overlay** (`/api/v35/vpn-mesh`, `lanmap-v35.js`):
  - Connects to Tailscale, Headscale, or NetBird APIs to monitor live mesh peers, exit nodes, OS, and key-expiry dates on the Stats dashboard, plus official **Tailscale / VPN Mesh** SVG icon (**62+ built-in brand icons**).
- **Speedtest, Fiber Optical & Audit Log Digest Preview** (`/api/v35/digest-preview`):
  - Preview latest ISP speedtest stats, Fiber ONT optical Rx/Tx levels, and Business Mode Audit Log entries inside **Alerts, Backups & Reports**.
- **100% 31-Language Parity**: Added all 12 new `v35*` keys across all 31 standalone `lanmap-i18n-*.js` packs (`1,483` `ui.*` + `72` `ids.*` keys, `0` missing).

## [3.4.6] — 2026-12-05

### Fixed
- **Onboarding Business Mode Header Color**: Applied `.ob-choice-title` to the Business Mode bubble heading in [lanmap-onboarding.js](lanmap-onboarding.js) so its title color matches the other onboarding cards.

## [3.4.5] — 2026-12-05

### Fixed
- **Full 31-Language Translations for Onboarding Business Mode Bubble**: Translated `v34PgEnable`, `v34CatBusinessDesc`, and the onboarding connection test status across all 31 language packs.

## [3.4.4] — 2026-12-05

### Improved
- **Standalone Business Mode Bubble in Onboarding**: Separated **🏢 Enable Business Mode (PostgreSQL Multi-User)** into its own card bubble in the First-Run Onboarding Wizard with a localized description of multi-user RBAC, persistent sessions, conflict-safe locking, and audit logging.

## [3.4.3] — 2026-12-05

### Improved
- **15-Bubble Settings Hub Reorganization**:
  - Added **📊 Telemetry & Metrics** (`Prometheus & Grafana`, `SNMP Health & Custom Queries`, `Speedtest Tracker`, `WAN Monitor & Wallboard`).
  - Added **🛡️ DNS & Ad-Blocking** (`Pi-hole / AdGuard Home DNS`).
  - Focused **🌐 Routers & Modems**, **🔌 Switches & Wi-Fi APs**, and **🔐 Security & API** with cleaner grouping and updated `Ctrl+K` Command Palette + all 31 language packs (`1,471` `ui.*` keys, `0` missing).

## [3.4.2] — 2026-12-05

### Improved
- **Settings Hub Category Cleanup**:
  - Moved **🔄 Reset & Setup Wizard** (`#settings-onboarding-card`) to **🔐 Security & API**.
  - Fixed **🔄 WAN Monitor & Wallboard** classification so it appears under **🌐 Routers, Modems & DNS** instead of falling back to Appearance.
  - Added all 13 Settings Hub categories (`Cloud & Hybrid`, `MSP & RMM`, `Automation & Power`, `Business Mode`, `About & Updates`) to the `Ctrl+K` Command Palette in `lanmap-noc-plus.js`.

## [3.4.1] — 2026-12-05

### Added
- **Business Mode Switch in Onboarding Wizard** ([lanmap-onboarding.js](lanmap-onboarding.js)): Added an **🏢 Enable Business Mode (PostgreSQL Multi-User)** switch inside the First-Run Onboarding Wizard with PostgreSQL URL input, live **🧪 Test** button, and automatic schema initialization & topology migration upon completing setup (plus all 31 languages in `#ob-lang`).

## [3.4.0] — 2026-12-05

### Added
- **Business Mode — Multi-User PostgreSQL Backend, Security Groups (RBAC), Sessions & Audit Log** (`pg_client.py`, `business_mode.py`, `lanmap-business.js`):
  - **Zero-Dependency PostgreSQL v3 Wire-Protocol Client** (`pg_client.py`): Pure Python stdlib TCP/TLS client supporting Cleartext, MD5, and **SCRAM-SHA-256** authentication, JSONB, and auto-migrating schema (`lanmap_users`, `lanmap_security_groups`, `lanmap_user_groups`, `lanmap_sessions`, `lanmap_topology_state`, `lanmap_topology_revisions`, `lanmap_user_prefs`, `lanmap_audit_log`).
  - **Conflict-Safe Multi-User Editing**: Optimistic `pgVersion` locking prevents concurrent browser edits from silently overwriting each other (`HTTP 409 Conflict`).
  - **Users, Security Groups (RBAC) & Persistent Sessions**: Built-in `Administrators`, `Network Engineers`, `Operators`, and `Viewers` groups with granular permissions (`map:read`, `map:write`, `devices:power`, `ansible:run`, `settings:write`, `users:manage`, `audit:read`), DB-backed multi-browser sessions with remote revocation, per-user synced preferences, and a live Audit Log.
  - **Dedicated `🏢 Business Mode (PostgreSQL)` Settings Hub Bubble** (13 bubbles total) with 1-click **Init Schema & Migrate JSON → PostgreSQL**, topbar **Sign In / User Badge**, and official **PostgreSQL Elephant SVG Icon** (**61+ built-in brand icons**).
- **100% 31-Language Parity**: Added all 24 new `v34*` keys across all 31 standalone `lanmap-i18n-*.js` packs (`1,467` `ui.*` + `72` `ids.*` keys, `0` missing).

## [3.3.6] — 2026-12-05

### Fixed
- **Restored `◀ / ▶` Movement Arrows & Drag-and-Drop on All Dynamic Stats Cards**: Added a `MutationObserver` on `#stats-grid` in `lanmap-live.js` so dynamically mounted cards (**Docker & Kubernetes**, **TrueNAS SCALE Apps**, **Health Score**, **Public IP**, **AWS & Cloudflare**, **Azure**, **Fiber ONT**, **Ansible**, **RMM**, **WoL**, **Mesh Latency**, **Expiries**, **AdGuard/Pi-hole**, **Incidents**, **ZFS Pools**) all automatically get `◀ / ▶` reorder buttons and drag-and-drop handles.

## [3.3.5] — 2026-12-05

### Fixed
- **Localized Ansible Playbook Status Pill**: Translated the `Local ansible-playbook not installed — SSH ad-hoc actions & Semaphore/AWX bridge are available` and `ansible-playbook ready` status pills in [lanmap-ansible.js](lanmap-ansible.js) across all 31 language packs.

## [3.3.4] — 2026-12-05

### Fixed
- **Stats Card Styling (`stats-chart-card`)**: Fixed missing card border/background/padding on the **Public IP, ASN & ISP History**, **AWS & Cloudflare**, **Microsoft Azure**, and **Fiber ONT** Stats cards by switching their class from `stats-card` to `stats-chart-card` (matching all other Stats cards and enabling drag/reorder).

## [3.3.3] — 2026-12-05

### Improved
- **Wide 50%/50% Readability for Docker/Kubernetes & TrueNAS SCALE Apps in 3- & 4-Column Stats Layouts**: In 3-column Stats mode (using a 6-track CSS grid) and 4-column mode, **Docker & Kubernetes** (`#v24-containers-card`) and **TrueNAS SCALE Apps** (`#v24-truenas-apps-card`) each span half the row (1.5 columns in 3-col mode / 2 columns in 4-col mode) so tables and pod lists remain crisp and readable.

## [3.3.2] — 2026-12-05

### Improved
- **Dedicated `ℹ️ About & Updates` Settings Hub Bubble**: Split **About LAN NOC** and **Software Updates (GitHub Releases)** out of **🔐 Security & API** into their own **ℹ️ About & Updates** bubble (now 12 balanced Settings Hub bubbles).

## [3.3.1] — 2026-12-05

### Fixed
- **Moved Grid Columns (`Auto / 2 / 3 / 4`) Selector to 📊 Stats**: Relocated the `⊞ Columns: Auto / 2 / 3 / 4` dropdown from the Settings Hub bar into the **📊 Stats** top bar (right next to `↺ Reset Order`) and scoped the dynamic grid rule exclusively to the Stats dashboard.

## [3.3.0] — 2026-12-05

### Added & Refactored
- **11-Bubble Settings Hub Refactor + Customizable Grid Columns (`Auto / 2 / 3 / 4`)**:
  - Split **☁️ Cloud & Hybrid** (Azure, AWS, Cloudflare), **🏢 MSP & RMM** (Syncro MSP, Datto RMM), and **🤖 Automation & Power** (Ansible, Semaphore/AWX, Smart Plug Power-Cycle, QR Codes) into dedicated top-level Settings Hub bubbles.
  - Added a live **`⊞ Columns: Auto / 2 / 3 / 4`** selector in the Settings Hub bar that dynamically adapts Settings Hub, Settings cards, and Stats grids (persisted in `localStorage`, with automatic responsive fallback on narrow viewports).
- **Amazon AWS (SigV4 Zero-Dependency) & Cloudflare Tunnels / DNS** (`lanmap_v33_features.py`, `lanmap-v33.js`):
  - Pure stdlib AWS Signature V4 client monitoring VPCs (with local LAN CIDR overlap warnings), Site-to-Site VPN Connections, and EC2 instances, plus Cloudflare Zero Trust `cloudflared` tunnel health & DNS zones — with official **AWS** and **Cloudflare** SVG brand icons (**60+ built-in brand icons**).
- **100% Finnish ISP Modem & Router Coverage** (`fiber_ont_client.py`, `lanmap-fiber.js`):
  - Added **TP-Link Deco Mesh** (`BE85`/`X60`/`X20`/`XE75`), **Technicolor `CGA2121`/`TC7230`**, **ARRIS `TG2492S`/`TG3442`**, **Telewell `EAV-510`**, and **Huawei `K572` Wi-Fi 7** adapters alongside Sagemcom, Zyxel, Genexis, Inteno, Huawei OptiXstar/HiLink, Nokia, Google Wifi, and AirLink OS.
- **Public IPv4 / IPv6, ASN & ISP Rotation Monitor** (`/api/v33/public-ip`):
  - Displays current public IPv4/IPv6, ASN, ISP, location, reverse DNS, and persistent IP change history on the Stats dashboard.
- **Smart Plug Power-Cycle Automation & Guest Wi-Fi / Asset QR Codes** (`/api/v33/power-cycle`, `lanmap-v33.js`):
  - Safely power-cycle a hung modem/ONT/server via **Shelly Gen1/Gen2** or **Home Assistant `switch.*`** with confirmation, and generate printable **Guest Wi-Fi QR cards** & **Device Asset QR stickers** linking straight to `#focus=<nodeId>`.
- **100% 31-Language Parity**: Added all 30 new `v33*` keys across all 31 standalone `lanmap-i18n-*.js` packs (`1,439` `ui.*` + `72` `ids.*` keys, `0` missing).

## [3.2.0] — 2026-12-05

### Added
- **Fiber ONT, Inteno IOPSYS, Google/Nest Wifi, Huawei 4G/5G HiLink & Sierra Wireless AirLink OS Suite** (`fiber_ont_client.py`, `lanmap-fiber.js`):
  - **Inteno `EG300AC` & `EG400AC` (IOPSYS `/ubus` JSON-RPC)** + **Inteno `FG101`**: Session login, hardware/firmware, uptime, WAN IP, Ethernet port link speeds, and SFP DDM optical Rx/Tx dBm.
  - **Huawei OptiXstar `HN8012Ts-20` & `HG8012Hv6`**: HTTP/CGI optical status parser (Rx/Tx dBm, temp, voltage, bias, PON state) + SNMP fallback.
  - **Genexis FiberTwist `FT-XGS2120`** & **Alcatel-Lucent / Nokia GPON & XGS-PON ONTs**: HTTP/CGI optical status + SNMP fallback.
  - **Google Wifi / Nest Wifi Local API (`/api/v1/status`)**: Zero-auth local status, WAN online/IP/gateway, firmware, uptime, and mesh role (`root`/`leaf`).
  - **Enhanced Huawei 4G/5G HiLink XML API** (`lanmap_vendor_clients.py` + `fiber_ont_client.py`): Added SHA-256 `password_type=4` login, 4G/5G NR RF metrics (`RSRP`, `RSRQ`, `SINR`, `nrrsrp`, `band`), carrier PLMN, and unread SMS count.
  - **Sierra Wireless / Semtech AirLink OS REST API (`EX400` / `RX55` / `XR60` / `XR80` / `XR90`)**: `/api/v1/login` token/cookie auth + system, cellular RF, and interface telemetry.
  - **Zyxel `EE3110` BE5000 / ZyOS DAL (`/UserLogin` + `/cgi-bin/DAL`)**: Local ZyOS DAL JSON API + SNMP fallback for Zyxel EE3110 / EX / DX / NR Wi-Fi 7 & fiber gateways.
  - Added official **Genexis**, **Inteno**, and **Sierra Wireless AirLink** SVG brand icons to `BRAND_ICONS` and the icon picker (**58+ built-in brand icons**).
- **Sagemcom `F-266` (VDSL2/DSL) & `F-5670` (Fiber/Wi-Fi 6) Support** (`sagemcom_client.py`):
  - Added automatic `Device/DSL/Lines` & `Device/DSL/Channels` (VDSL2 sync Mbps, SNR margin, attenuation, standard) and `Device/Optical/Interfaces` (Rx/Tx optical power dBm) fallbacks alongside DOCSIS (`F-3896`) + `F-266` / `F-5670` auto-node matching.
- **100% 31-Language Localization**: Added all new `v32Fiber*` keys across all 31 standalone `lanmap-i18n-*.js` packs (`1,409` `ui.*` + `72` `ids.*` keys, `0` missing).

## [3.1.0] — 2026-12-05

### Added
- **Microsoft Azure Hybrid Cloud Integration** (`azure_client.py`, `lanmap-azure.js`):
  - Zero-dependency OAuth2 Service Principal (`Reader` role on Subscription) + Azure Resource Manager (ARM) REST API client.
  - Monitors **Virtual Networks & Subnets** (with automatic **local LAN CIDR overlap warnings**), **Site-to-Site VPN & ExpressRoute tunnels** (status, BGP, ingress/egress traffic), **Azure VMs** (power state, size, OS, private/public IPs), and **Azure Arc hybrid servers**.
  - Added official **Microsoft Azure** SVG brand icon to `BRAND_ICONS`, Settings, Stats, and 1-click **＋ Add to Map** Cloud Gateway node creation, with direct Azure Portal deep-links.
- **Modular Language Packs for All 31 Languages**:
  - Extracted English (`en`) and Finnish (`fi`) into standalone [`lanmap-i18n-en.js`](lanmap-i18n-en.js) and [`lanmap-i18n-fi.js`](lanmap-i18n-fi.js) files so all **31 languages** share one uniform modular architecture (`lanmap-i18n.js` core engine shrunk from 4,706 lines to 882 lines).
  - Added all 21 new `v31Azure*` translations across all 31 language packs (**100% parity**, `1,400` `ui.*` keys + `72` `ids.*` keys).
- **Updated Documentation**:
  - Refreshed [`README.md`](README.md) and [`FEATURES.md`](FEATURES.md) with all `v2.7`–`v3.1` capabilities.

## [3.0.1] — 2026-12-05

### Fixed & Improved
- **Full 31-Language i18n Parity & Hardcoded String Audit**:
  - Verified all **31 languages** (`en`, `fi`, plus all 29 external `lanmap-i18n-*.js` packs) have **100% parity (0 missing keys)** across all `1,379` `ui.*` keys and `72` `ids.*` keys.
  - Added all 17 missing/new translation keys (`closeBtn`, `v28DockerK8sTitle`, and `v30*` Ansible/RMM keys) across every language pack.
  - Localized remaining hardcoded placeholders, headers, and hints in **Ansible Automation** (`lanmap-ansible.js`) and **Syncro MSP / Datto RMM** (`lanmap-rmm.js`), and wired `window.LanMapRmm.refreshLanguage()` into live language switching.
  - Fixed Command Palette (`Ctrl+K`) Settings Hub quick-jump category IDs in `lanmap-noc-plus.js` to match all 8 Settings Hub categories (`appearance`, `discovery`, `network`, `switches`, `servers`, `smarthome`, `backups`, `security`).

## [3.0.0] — 2026-12-05

### Added
- **Full Ansible Automation Suite** (`lanmap_ansible.py`, `lanmap-ansible.js`):
  - **Per-Device Ansible Hostvars & Groups**: Save `ansible_user`, `ansible_port`, and custom groups (`k3s_nodes`, `linux`, etc.) directly in any device's side panel — automatically included in Dynamic Inventory (`/api/v29/ansible/inventory?format=json|ini`).
  - **One-Click Ad-Hoc Actions**: Run `Ping`, `Gather Facts`, `Uptime`, `APT Updates Check`, and `Reboot` from any device card (uses `ansible` CLI if installed, with zero-dependency `ssh` fallback).
  - **Built-in Playbook Editor & Runner**: Create/edit YAML playbooks in `/data/playbooks/` (seeded with `ping-all.yml`, `system-facts.yml`, `apt-upgrade.yml`), target hosts/groups with optional `--check` dry-run, and stream live output.
  - **Semaphore UI & AWX / Ansible Tower API Bridge**: Connect a self-hosted Semaphore UI or AWX instance in **Settings → Servers, NAS & Homelab** to launch job templates and monitor run status directly from LAN NOC.
- **Syncro MSP & Datto RMM (API v2) Integrations** (`rmm_client.py`, `lanmap-rmm.js`):
  - Connect **Syncro MSP** (REST API v1) and **Datto RMM** (API v2 OAuth2) to view managed endpoints, online/offline & reboot-required flags, portal deep-links, and active RMM alerts on the Stats dashboard.
  - Added dedicated **Syncro MSP**, **Datto RMM**, and **Ansible** brand SVG icons to `BRAND_ICONS` and the RMM UI cards.
- **6 New Full Language Packs — Now 31 Languages!**:
  - Added complete, native-quality packs for **Spanish (`es`)**, **Portuguese (`pt`)**, **Hindi (`hi`)**, **Thai (`th`)**, **Korean (`ko`)**, and **Japanese (`ja`)**.

## [2.9.0] — 2026-12-05

### Added
- **Kubernetes Node-to-Pod Mini-View**: Selecting a Kubernetes node on the map now displays its live running pods (`phase`, `ready`, restart counts) right inside the device side panel.
- **TrueNAS SCALE Storage Pools & ZFS Health Card** (`/api/v29/truenas-pools`): Displays ZFS pool capacity bars, `ONLINE`/`DEGRADED` status, free/used space, and scrub state on the Stats dashboard.
- **Rack Quick-Add & Expandable Switch Devices + Home Assistant Power Sync** (`/api/v29/ha-power-sensors`):
  - Every switch/router in **Switch Port Elevation** now has a **`＋ Add to Rack`** button and a **`▾ Devices (N)`** expandable list where every connected device can be added to the Rack Designer in 1 click.
  - Added **⚡ HA Power** sync in the Rack Designer to pull live Watts from Home Assistant power-monitoring sensors.
- **Speedtest Overlay on WAN Latency Card**: Correlates your latest ISP download/upload/ping speedtest right below the WAN Latency & Jitter chart.
- **Custom Map Annotations & Wall-Jack Sticky Notes** (`/api/v29/annotations`): Drop draggable sticky notes or wall-jack labels (`Patch #14 → Living Room`) directly on the Topology Map via **Edit ▾ → 📌 Add Map Note / Wall Jack** (double-click to edit/delete).
- **Printable Homelab Runbook Binder (PDF) & Dynamic Ansible Inventory**:
  - Added **📖 Printable Homelab Binder (PDF)** to **Export ▾** (Device/IPAM inventory + Rack elevations + Runbooks formatted for print/PDF).
  - Added **🤖 Ansible Inventory (.ini)** export & dynamic JSON endpoint (`/api/v29/ansible/inventory?format=json|ini`) grouped by category, room, and VLAN.
- **Port-Change & New-Service Diff Monitor** (`/api/v29/port-baseline`): Save a LAN-wide open-port baseline and spot newly opened or closed ports on the Stats dashboard.
- **Shareable Read-Only Dashboard Profiles** (`/api/v29/profiles`): Create `?profile=<id>` shareable URLs with only chosen tabs visible (e.g. Family / Guest Status) in **Settings → Security, API & System**.

## [2.8.10] — 2026-12-05

### Improved
- **Dedicated TrueNAS SCALE Apps Card on Stats Page**: Split **TrueNAS SCALE Apps** (`#v24-truenas-apps-card`) into its own side-by-side card separate from **Docker & Kubernetes** (`#v24-containers-card`), each with independent 10-per-page pagination and **Show All** toggle (auto-hides if TrueNAS is not configured).

## [2.8.9] — 2026-12-05

### Added
- **Kubernetes / K3s Setup Help Modal (`❓ K8s Help`)**: Added a built-in help button in the **Docker, Kubernetes & TrueNAS SCALE Apps** card with copy-ready `kubectl` RBAC commands for both in-cluster pods (fixing `HTTP 403 Forbidden`) and external clusters.

## [2.8.8] — 2026-12-05

### Improved
- **Heat-Lines & Hover Ping Latency**: Now reads `node.pingMs` (recorded by every ICMP quick-scan) and infers latency for unmanaged L2 switches (without an IP address) from their fastest online connected neighbor so switch-to-switch optical/copper uplinks also display live `(Xms)` latency.

## [2.8.7] — 2026-12-05

### Fixed
- **IoT (Zigbee & Matter) Tab Header Spacing**: Added proper `14px 16px` padding and a bottom divider to the Zigbee & Matter Devices header bar so the title, count badge, and Sub-Map buttons sit cleanly inside the card border.

## [2.8.6] — 2026-12-05

### Fixed
- **PIN-Free Language / Clock / Date Switching**: Changing Language, Clock Format, or Date Format when Admin Mode is locked now updates locally in browser storage without triggering the "Unlock Admin Mode" PIN popup; when Admin Mode is unlocked, changes also persist server-side as the default.

## [2.8.5] — 2026-12-05

### Added
- **Heat-Lines Latency / Offline Labels**: When **🔥 Heat-Lines** is active, topology link labels now display `(1ms)` (from live node or service probe latency) or `(Offline)` directly next to the link name (e.g., `10G Optical (1ms)`).

## [2.8.4] — 2026-12-05

### Added
- **Stats Page Container/App Pagination**: Split the **Docker, Kubernetes & TrueNAS SCALE Apps** card into 10-per-page tables (`◀` / `▶`, `Page X/Y`) with a **Show All / 10 / page** toggle for each section (Docker, Kubernetes, TrueNAS SCALE).

## [2.8.3] — 2026-12-05

### Fixed
- Translated the **🔥 Heat-Lines** (`#btn-heat-lines`) map View toggle across all 25 language packs (e.g., Finnish: `🔥 Lämpölinjat`).

## [2.8.2] — 2026-12-05

### Fixed
- Added `lanmap-v28.js` to `serve_map.py`'s static asset allowlist so all v2.8 frontend features (Hover Metric Tooltips, Heat-Lines, AdGuard/Pi-hole UI, Incident Timeline, Changelog Modal, Backup Retention) load without 404.

## [2.8.1] — 2026-12-05

### Improved
- **Map Hover Metric Tooltip**: Now appears when hovering any device card on the Topology Map (showing online status, IP, room/vendor, fastest probed service latency, service count, Prometheus/host CPU/Load/RAM/Disk/Temp bars, and AdGuard/Pi-hole DNS query counts) and auto-hides on drag.

## [2.8.0] — 2026-12-05

### Added
- **AdGuard Home & Pi-hole (v5/v6) Live DNS Blocker Integration** (`lanmap_v28_features.py`, `lanmap-v28.js`):
  - Configure AdGuard Home or Pi-hole in **Settings → Routers, Modems & DNS** (`/api/v28/dns-blocker`, `/api/v28/dns-blocker/config`).
  - Displays live total queries, blocked count & %, average lookup latency, Top Blocked Domains, and Top Clients on the **Stats** dashboard, plus per-client DNS counts in device hover tooltips.
- **Live Bandwidth & Latency Heat-Lines (`🔥 Heat-Lines`)**:
  - Map View toggle dynamically colors & scales topology links by live endpoint latency (`<5ms` emerald, `<25ms` cyan, `25–80ms` amber, `>80ms`/offline red dashed) and live throughput volume.
- **Live Hover Metric Tooltips**:
  - Hovering any device card on the topology map displays an instant floating readout with live Ping latency, CPU / RAM / Disk / Temperature progress bars, and DNS query count.
- **Incident Timeline & Post-Mortem Log** (`/api/v28/incidents`):
  - Automatically groups related outage events from history into Incident cards with severity, open/resolved status, affected devices, and editable **Root Cause** & **Resolution** notes, plus manual incident logging.
- **In-App "What's New" Changelog Modal & Configurable Backup Retention**:
  - Added a **📋 What's New** button to the GitHub Software Updates card displaying formatted release notes & download links in-app.
  - Added **Max Auto-Backups to Keep** (`3–100`) retention control inside **Settings → Backups**.
- **Updated README Showcase & Full 25-Language Localization**.

## [2.7.4] — 2026-12-04

### Changed
- **IoT Map Rename**: Renamed the **📡 Zigbee Map** bookmark pill & tooltip to **📡 IoT Map** across all 25 language packs.

## [2.7.3] — 2026-12-04

### Changed
- **IoT Tab Rename**: Renamed the **📡 Zigbee** tab to **📡 IoT** across all 25 language packs (since it covers both Zigbee and Matter devices), and added it to the Command Palette (`Ctrl+K` / `/`).

## [2.7.2] — 2026-12-04

### Added & Fixed
- **Services Page Per-Device Pagination**: Device cards with more than 10 services now paginate cleanly at **10 per page** (`◀` / `▶`, `Page X/Y`) with a **Show All / 10 / page** toggle button inside each card (localized across all 25 languages).
- **Unlocked Localization Controls**: Language (`#lang-select`), Clock Format (`#time-format-select`), and Date Format (`#date-format-select`) in Settings no longer require unlocking admin mode with a PIN.

## [2.7.1] — 2026-12-04

### Changed
- **Rack Tab Default View**: Made **🔌 Switch Port Elevation** the default active view and the first button in the Rack tab switcher.

## [2.7.0] — 2026-12-04

### Added & Upgraded
- **Unified Rack Tab (`🗄 Rack`)**:
  - Added a clean 3-mode sub-tab switcher at the top of the Rack tab (**Rack Designer & Power**, **Switch Port Elevation**, **Show Both**) so the Visual Rack Designer is immediately visible when opening the Rack tab.
  - **Multi-Cabinet Support**: Create, switch between, rename, and delete multiple 10" Mini-Rack and 19" Standard cabinets (4U–42U), with Front / Rear / Both view filter.
  - **Interactive Drag-and-Drop U-Slots & Live LEDs**: Drag mounted devices between U-slots to reposition, click any empty U-slot to prefill `Start U`, view live online/offline status LEDs synced to topology nodes, and click linked device names to jump straight to them on the Map.
  - **Power & Electricity Cost Estimator**: Live summary bar displaying Total Watts, BTU/h, Monthly Energy (kWh/mo), and Estimated Monthly/Yearly electricity cost with a saved per-rack `€/kWh` rate.
- **Upgraded Live Diagnostics**:
  - Added **Ping Latency Sparkline** SVG chart inside Ping diagnostic output.
  - Added **🔐 SSL / TLS Certificate Inspector** (`mode: "ssl"`) probing standard HTTPS ports (443, 8443, 8006, 9443, 6443, 5001, 3000) and showing Subject, Issuer, Self-Signed badge, Expiry Date, color-coded Days Remaining, and SANs.
  - Fixed Traceroute RTT field (`rttMs`) display.
- **Supercharged Command Palette (`Ctrl+K` / `/`)**:
  - Now also opens with `/` from anywhere outside text inputs, and includes instant jump targets for all main tabs and all 8 Settings Hub categories.
- **Enhanced Blast Radius**:
  - Now counts and displays affected downstream services/ports alongside impacted devices in the Blast Radius banner.
- **Full 25-Language Localization**: Translated all new v2.7.0 UI strings across all 25 language packs.

## [2.6.3] — 2026-12-04

### Improved
- **Clickable Network Health Score Pills**: Made the **Availability**, **WAN SLA**, **Security Audit**, and **Expiries** pills in the Network Health Score card clickable shortcuts that jump directly to their corresponding Settings Hub category (**Discovery & Networks**, **Routers, Modems & DNS**, **Security, API & System**, and **Alerts, Backups & Reports**).

## [2.6.2] — 2026-12-04

### Fixed
- **Settings Hub Navigation in Read-Only / Locked Admin Mode**: Exempted `#v26-set-back` (`← All Settings`), `#v26-set-showall`, and `#v26-set-search` from the `body.readonly-mode` lock rule in `lanmap-extras.css` so navigating back to the Settings Hub and searching settings always works even when Admin PIN is locked.

## [2.6.1] — 2026-12-04

### Fixed
- **Settings Button Opens Settings Hub**: Clicking **`⚙️ Settings`** in the topbar now always opens the 8-bubble **Settings Categories** hub landing page (resetting any stale saved sub-category or search filter).

## [2.6.0] — 2026-12-04

### Added
- **Settings Hub with 8 Smart Category Bubbles & Live Search**: Refactored the Settings tab into a clean category hub (`Appearance & Map`, `Discovery & Networks`, `Routers, Modems & DNS`, `Switches & SNMP`, `Servers, NAS & Homelab`, `Smart Home & IoT`, `Alerts, Backups & Reports`, `Security, API & System`) with plain-language descriptions, live card counts, real-time cross-category search, and a `← All Settings` breadcrumb back button.
- **Network Health Score (`0–100`)**: Added a full-span SVG score ring card at the top of **Stats** (`GET /api/v26/health-score`) combining critical & fleet availability, WAN SLA uptime, exposed-port security audit, and SSL/domain/warranty expiries.
- **Per-Device Change History**: Automatically logs IP, MAC, online/offline, open-port, and firmware changes per device (`data/device-history.json`, `GET /api/v26/device-history`) and renders a chronological timeline right inside the Inspector.
- **One-Click Migration Bundle (Export / Import All)**: Added a **Migration Bundle** card under **Alerts, Backups & Reports** (`GET /api/v26/bundle/export`, `POST /api/v26/bundle/import`) to export/restore `topology.json`, `settings.json` (with optional secrets toggle), rack layouts, and WoL schedules in a single JSON file for Docker ↔ Windows migration.
- **Upgraded Xbox Sphere SVG Icon**: Refined the built-in **Xbox** device icon (`xbox`) in `CUSTOM_SVG` to the classic curved Xbox sphere mark.
- **100% 25-Language Localization**: All 36 new Settings Hub & v2.6 UI strings natively translated across all 25 language packs with live language switching.

## [2.5.4] — 2026-12-04

### Added
- **Kubernetes Cluster Config UI (`#v24-containers-card`)**: Added inline **Kubernetes API URL**, **Namespace**, and **Bearer Token** inputs right inside the **Docker, Kubernetes & TrueNAS SCALE Apps** card so external K3s/Kubernetes clusters (like `pi4-k3s`) can be configured directly from the UI, plus clear status/error pills (localized across all 25 languages).

## [2.5.3] — 2026-12-03

### Fixed
- **TrueNAS SCALE 25.04+ Apps WebSocket API (`app.query`)**: Updated `fetch_truenas_apps()` in `lanmap_v24_features.py` to query TrueNAS SCALE 25.04+ via JSON-RPC 2.0 over WebSocket (`/api/current` → `app.query`) first (fixing `HTTP Error 404: Not Found` on TrueNAS 25.04+ where `/api/v2.0/app` was removed), while keeping `/api/v2.0/app` and `/api/v2.0/chart/release` as fallbacks for older TrueNAS SCALE versions.

## [2.5.2] — 2026-12-03

### Fixed
- **TrueNAS SCALE Apps & Kubernetes Error Isolation (`/api/v24/containers`)**: Wrapped Kubernetes API and Docker Engine requests in `try/except` in `lanmap_v24_features.py` so an in-cluster Kubernetes `403 Forbidden` or missing Docker socket can no longer crash `/api/v24/containers` and block **TrueNAS SCALE Apps** from loading.

### Added
- **Multi-Host Remote Docker Polling**: Added an inline **Docker Engine URL(s)** input right inside the **Docker, Kubernetes & TrueNAS SCALE Apps** card so you can configure and save one or multiple remote Docker hosts (comma-separated, e.g. `http://192.168.0.50:2375, http://192.168.0.60:2375`), polling them alongside TrueNAS SCALE apps and Kubernetes (localized across all 25 languages).

## [2.5.1] — 2026-12-03

### Fixed
- **IPAM & Device Merge JS Syntax Fixes**: Fixed an accidental `const t` inside an object literal in `lanmap-pro.js:1268` (which broke the IPAM Subnet Grid tab) and a duplicate `const t` declaration in `lanmap-merge.js:641`.
- **Safe JSON Error Handling (`lanmap-v25.js`)**: Added a unified `fetchJson()` helper across NetFlow Top Talkers, VLAN Segmentation Audit, VPN Overlay, ISP SLA, Runbooks, and Update Checker so non-JSON / HTML proxy responses or `401 Admin PIN required` errors never throw `Unexpected token '<'` and instead show clean, translated error pills.
- **VLAN Audit Service Descriptions Localized**: Translated `Untagged` VLAN label and all exposed port service descriptions (`Telnet`, `SMB`, `RDP`, `Docker API`, `VNC`, `FTP`, `SSH`, `HTTP`, `HTTP Proxy`) across all 25 language packs.
- **Dark-Theme Input & Visited Link Button Contrast**: Styled inputs/selects inside v2.4/v2.5 Stats & Inspector cards to match the active theme (fixing white input boxes like the NetFlow port field) and forced `a.btn:visited` contrast so visited link buttons (such as **Release Notes**) are always crisp and readable.

## [2.5.0] — 2026-12-03

### Added
- **WireGuard & Tailscale VPN Overlay** (`lanmap_v25_features.py`, `lanmap-v25.js`): Auto-discovers WireGuard peers (`wg show all dump`) and Tailscale tailnet nodes (`tailscale status --json` or Tailscale Cloud API v2) with live status, endpoints, and RX/TX traffic in a Stats card.
- **ISP SLA Scorecard & Outage Log**: Configure contracted ISP download/upload speeds and SLA target %, track 30-day uptime % and outages, compare actual vs. contracted speed compliance, and export a 1-click Markdown **ISP Support Report**.
- **VLAN Segmentation & Exposed Ports / NAT Risk Audit**: Groups all topology devices by VLAN/subnet with online counts and audits open ports & router NAT forwards with High / Medium / Low risk badges.
- **Live Top Talkers (UDP NetFlow v5 Collector)**: Zero-dependency background UDP NetFlow v5 receiver (configurable port, default `2055`) tracking live per-host RX/TX bytes and kbps over a rolling 5-minute window.
- **Per-Device Runbooks, Layer-1 Patch/Cable Metadata, Quick-Launch Bar & Printable QR Labels**: Store recovery notes and physical cable details (`Cat6A` / `OM4` / `DAC`, length, wall jack, patch port) per device in the Inspector, launch `HTTP`/`HTTPS`/`SSH`/`RDP`/`VNC` in 1 click, and print pure-JS scannable **SVG QR Code Labels** that deep-link directly to `?node=<id>`.
- **In-App GitHub Update Checker**: Checks `stsfin/lannoc` GitHub Releases from Settings (with a subtle `🆕 vX.Y.Z` topbar pill when a newer version is available), showing release notes and a 1-click Windows installer download link.
- **100% 25-Language Localization**: All 52 new `v25*` UI strings natively translated across all 25 language packs with live language switching (`LanMapV25.refreshLanguage()`).

## [2.4.9] — 2026-12-02

### Improved
- **Services Page Quick Refresh Spinner**: Clicking **`🔄 Refresh`** on the **`🧩 Services`** page now displays an animated spinning indicator (`⟳ Loading…`), runs `/api/quick-scan` (updating newly online and newly offline devices) and `/api/v24/containers` (Docker, Kubernetes, TrueNAS SCALE apps) in parallel, and refreshes the page cleanly.

## [2.4.8] — 2026-12-02

### Fixed
- **Services Page Localization**: Localized `up` / `down` status badges (`ui.svcUpWord` / `ui.svcDownWord`), `port` badges (`ui.v24LblPort`), and added the missing Finnish (`fi`) translations for **Deep Scan** (`Syväskannaus`), the Deep Scan warning banner, and progress message in `lanmap-i18n.js`.

## [2.4.7] — 2026-12-02

### Fixed
- **Live Language Switching for v2.4 Cards**: Added `LanMapV24.refreshLanguage()` and wired it into `LanMapI18n.setLang()` so switching languages immediately re-translates the **Nokia NSP / SR Linux** Settings card (including its description hint and all form labels), the 4 **Stats** cards (**Docker / Kubernetes / TrueNAS SCALE**, **Wake-on-LAN**, **iPerf3 & Mesh Latency**, **Expiry & Warranty Calendar**), the **Rack Designer**, and the **Services** tab while preserving unsaved inputs.
- **Complete 25-Language Localization & Hardcoded String Cleanup**: Replaced all remaining hardcoded UI strings in `lanmap-v24.js`, `lanmap-live.js`, and `lanmap-noc-plus.js`, translated all v2.4 keys across all 25 language packs, and added `translateMsg` patterns for backend Python API error messages.

## [2.4.6] — 2026-12-02

### Added
- **Services Page Deep Scan**: Added a **Deep Scan** checkbox with an amber **"takes a long time"** warning banner on the **`🧩 Services`** page. When enabled, **`🩺 Probe Services`** sweeps 65+ well-known homelab, web, NAS, media, infrastructure, database, and container ports across every online device (`POST /api/service-check` with `{"deep": true}`), merges newly discovered open ports into each device, and displays them with live progress and clickable `↗ Open` links (localized across all 25 languages).

## [2.4.5] — 2026-12-02

### Improved
- **Services Page Probe Progress Indicator**: Clicking **`🩺 Probe Services`** on the **`🧩 Services`** page now displays an inline animated progress bar with a live elapsed timer (`0.0s`), disables the buttons with `⏳ Probing...` while running `/api/service-check` and container discovery in parallel, and displays a green completion summary (or red error banner) when finished.

## [2.4.4] — 2026-12-02

### Added
- **TNNet Oy & S1Networks ISP Logos**: Added selectable built-in vector logos for **TNNet Oy** and **S1Networks** under **ISP / WAN Providers**.

### Fixed
- **Finnish ISP Names & Valokuitunen Logo**: Updated ISP labels to **DNA Oyj**, **Telia Finland Oyj**, **Valoo Oy**, and **Valokuitunen Oy**, and replaced the Valokuitunen icon with its official dark purple (`#100717`) and coral (`#E47865`) `V` fiber mark (keeping `kuitunen` as a backwards-compatible alias).

## [2.4.3] — 2026-12-02

### Added
- **European ISP Brand SVG Logos**: Added selectable built-in vector logos for **Vodafone**, **Deutsche Telekom**, **Telefónica**, **O2**, and **BT Group** under **ISP / WAN Providers** in the node icon selector.

## [2.4.2] — 2026-12-02

### Fixed
- **Services Tab Switching (`#tab-services`)**: Added `"services"` to the `switchTab()` allowlist in `network-map.html` so clicking `🧩 Services` opens the per-device Services page instead of falling back to the Map tab, and ensured existing topology hosts with discovered TrueNAS/Docker/Kubernetes apps are always included in the rendered list.

### Added
- **Finnish ISP Brand SVG Logos**: Added selectable built-in vector logos for **Telia Finland Oy**, **Cinia Oy**, **Elisa Oyj**, **GlobalConnect**, **Valoo**, and **Kuitunen** alongside **DNA** under a dedicated **ISP / WAN Providers** optgroup in the node icon selector (localized across all 25 languages).

## [2.4.1] — 2026-12-02
### Changed
- **Dedicated `🧩 Services` Tab (`network-map.html`, `lanmap-v24.js`, all 25 language packs)**: Replaced the topbar `🚀 Apps ▾` dropdown with a dedicated **`🧩 Services`** tab inside the main view tab bar (`Map | Table | Rack | IPAM | Zigbee | Services | Stats | Settings`). Shows a searchable per-device breakdown of probed services, open ports, Docker containers, Kubernetes pods, and TrueNAS SCALE apps with direct clickable `↗ Open` links.

### Fixed
- **Nokia NSP Settings & v2.4 Stats Cards Layout (`network-map.html`, `lanmap-v24.js`)**: Mounted `#settings-nokia-card` inside `#settings-view .settings-grid` under **🔌 Switches & SNMP**, and mounted the Docker/K8s/TrueNAS, Wake-on-LAN, iPerf3, and Expiry Calendar cards directly inside `#stats-grid` with `stats-chart-card` so all boxes match the exact grid width.

## [2.4.0] — 2026-12-02
### Added
- **Visual 10" & 19" Rack Elevation Designer (`lanmap_v24_features.py`, `lanmap-v24.js`)**: Interactive cabinet designer supporting **10" Homelab Mini-Rack** and **19" Standard Rack** (`4U`–`42U`), front/rear slot mounting, live Wattage & BTU/h rollup, and `rack_cabinets.json` persistence.
- **Docker, Kubernetes & TrueNAS SCALE Apps Live Panel (`lanmap_v24_features.py`, `lanmap-v24.js`)**: Zero-dependency Docker Unix/TCP API, Kubernetes API (in-cluster ServiceAccount or Bearer token), and **TrueNAS SCALE REST API v2.0** (`/api/v2.0/app` + `/api/v2.0/chart/release`) container & app discovery.
- **Nokia NSP RESTCONF & SR Linux Switch API (`nokia_client.py`, `lanmap-v24.js`)**: Supports Nokia NSP REST Gateway OAuth2 token auth (`/rest-gateway/rest/api/v1/auth/token`) + RESTCONF equipment inventory (`/restconf/data/nsp-equipment:network/network-element`) and Nokia SR Linux JSON-RPC (`/jsonrpc`), plus the built-in **Nokia** SVG logo (`51` built-in SVG icons total).
- **Scheduled Wake-on-LAN & Power Groups**: One-click Wake Group buttons plus recurring time-of-day WoL schedules (`wol_schedules.json`) evaluated by a background scheduler thread.
- **iPerf3 LAN Throughput & Mesh Latency Matrix**: On-demand `iperf3` JSON bandwidth tests (with pure-Python TCP fallback) and parallel multi-host ping matrix reporting avg RTT, jitter, and packet loss.
- **Unified Expiry & Warranty Calendar**: Aggregates SSL/TLS certificates, domain renewals, hardware warranties, and firmware EOL dates into a single urgency-sorted countdown timeline.
- **Mobile PWA & Touch Polish (`sw.js`, `lanmap-v24.js`)**: Service Worker registration for installable PWA support, two-finger pinch-to-zoom & pan on the topology canvas, and a responsive mobile bottom navigation bar.

## [2.3.17] — 2026-12-02
### Added
- **11 Additional Integration & Homelab SVG Icons (`network-map.html`, `serve_map.py`)**: Added built-in SVG brand logos and automatic vendor/hostname mapping for **MikroTik**, **HPE Aruba**, **OPNsense / pfSense**, **Linksys**, **Home Assistant**, **Pi-hole**, **AdGuard Home**, **Shelly / Sonoff**, **QNAP**, **Sonos**, and **NVIDIA** (50 built-in SVG icons total).

## [2.3.16] — 2026-12-01
### Added
- **Zyxel, TrueNAS & Athom Homey SVG Icons (`network-map.html`, `serve_map.py`)**: Added built-in SVG brand logos for `zyxel`, `truenas`, and `homey` (alongside `hue`) to `CUSTOM_SVG` & `BUILTIN_ICON_CATALOG` with automatic vendor/hostname mapping in `_VENDOR_CATEGORY_ICON_RULES`.

## [2.3.15] — 2026-12-01
### Added
- **Lenovo, Xbox, Steam, HP, Dell & Cisco SVG Icons (`network-map.html`, `serve_map.py`)**: Added built-in SVG brand icons for `lenovo`, `xbox`, `steam` (Steam / Steam Deck / Valve), `hp`, `dell`, and `cisco` to `CUSTOM_SVG` & `BUILTIN_ICON_CATALOG` with automatic vendor/hostname mapping in `_VENDOR_CATEGORY_ICON_RULES`.
- **i18n Audit & Docs Update (`README.md`, `FEATURES.md`)**: Verified all `.py` and `.js` modules for unwrapped UI strings and updated `README.md` + `FEATURES.md` with all v2.3.x capabilities, 25 languages, 35+ brand SVG icons, dynamic view bar rooms, and factory reset.

## [2.3.14] — 2026-12-01
### Added
- **LG Electronics SVG Icon (`network-map.html`, `serve_map.py`)**: Added the `lg` brand SVG icon to `CUSTOM_SVG` & `BUILTIN_ICON_CATALOG` and mapped LG Electronics / LG Innotek MAC vendors to `("media", "lg")`.

## [2.3.13] — 2026-12-01
### Added
- **Brand SVG Icons (`network-map.html`)**: Added built-in SVG icons to `CUSTOM_SVG` & `BUILTIN_ICON_CATALOG` for TP-Link, Intel, Dyson, Roborock, Bosch / BSH, Tuya, Nanoleaf, Ubiquiti / UniFi, Proxmox, Philips Hue, Synology / NAS, Samsung, Sony, Huawei, ZTE, NETGEAR, Fortinet, and Sagemcom.
- **Vendor → Category & Icon Auto-Mapping (`serve_map.py`)**: Added `_infer_category_and_icon()` and `_short_vendor_name()` so onboarding scans automatically assign the right category (`cluster`, `google`, `ap`, `switch`, `router`, `modem`, `smarthome`, `iot`, `pc`, `media`, `server`, `unknown`) and brand icon instead of `"client"` / `❓`.

### Fixed
- **Main Router Vendor & Label Update (`serve_map.py`)**: `run_quick_scan()` now enriches `router-1` with its MAC vendor, sets its brand icon (e.g. `asus`), and updates `"Main Router"` to `"<Manufacturer> - Main Router"` (e.g. `"ASUS - Main Router"`).

## [2.3.12] — 2026-12-01
### Fixed
- **Onboarding & Blank Topology Link Schema (`serve_map.py`)**: Fixed `_build_blank_topology()` and `/api/onboarding/complete` writing `"source"` / `"target"` instead of `"id"`, `"from"`, `"to"` on links (which caused `Links: 0/44` to render no wires between `Internet (WAN)` -> `Main Router` -> discovered devices).
- **Nmap Hostname Guard (`serve_map.py`)**: `run_os_discovery_tools()` now skips numeric-only / IP-matching hostnames.

## [2.3.11] — 2026-12-01
### Fixed
- **`resolve_hostname()` IPv4 String Bug (`serve_map.py`)**: When `socket.gethostbyaddr()` returns an IP string (such as `"192.168.0.101"`), `host.split(".")[0]` previously returned `"192"` and labeled every discovered device `"192"`. `resolve_hostname()` now rejects IP addresses and numeric-only segments so devices keep their real hostname or full IP / vendor label.
- **Persist Onboarding MAC Lookup Preference (`serve_map.py`)**: Checking `🔍 Run MAC device recognition (SLOW)` during onboarding now also persists `macLookup.enabled = true` and `autoEnrich = true` in `settings.json`.

## [2.3.10] — 2026-12-01
### Fixed
- **Reset HTTP/1.1 Keep-Alive `501 ('{}GET')` Bug (`serve_map.py`)**: `/api/onboarding/reset` now drains the POST request body via `self._read_json_body(allow_empty=True)` so `window.location.reload()` on the keep-alive socket no longer collides with leftover `{}` bytes.
- **Reset Disclaimer Translation & Wording (`lanmap-i18n.js`, `network-map.html`, all 25 language packs)**: Added `#settings-view .nocp-disclaimer` and `#settings-view p.hint` to `applyDomTranslations()` so the Reset & Setup Wizard warning and hint translate across all 25 languages, and updated `"may overwrite"` to `"will overwrite"`.

## [2.3.9] — 2026-12-01
### Changed
- **Factory Reset & Setup Wizard (`network-map.html`, `lanmap-onboarding.js`, `serve_map.py`, all 25 language packs)**: Renamed `🚀 Setup Wizard / Demo` to `🔄 Reset & Setup Wizard` (`#btn-open-onboarding`: `🔄 Reset All & Start Setup Wizard`). Clicking it prompts for confirmation, calls `POST /api/onboarding/reset` (resetting `settings.json`, in-memory runtime/integration configs, and `topology.json` back to a clean 2-node fresh install with `onboardingComplete = false`), clears browser `localStorage` preferences, and reloads directly into fresh-install onboarding mode.

## [2.3.8] — 2026-11-30
### Added
- **Onboarding MAC Device Recognition Checkbox (`lanmap-onboarding.js`, `serve_map.py`, all 25 language packs)**: Added a `🔍 Run MAC device recognition (SLOW — queries MAC vendor API during initial scan)` checkbox (`#ob-mac-lookup`) to the onboarding wizard. When checked, `/api/onboarding/complete` runs `run_quick_scan(skip_mac_lookup=False)` and attaches `macInfo` vendor metadata to auto-placed devices.

## [2.3.7] — 2026-11-30
### Fixed
- **Auto-Rescan Subnet Priority (`serve_map.py`)**: `run_quick_scan()` now prioritizes `topology.json` `meta.subnet` (chosen during onboarding/Settings) ahead of `SUBNET_OVERRIDE` so background rescans don't sweep a stale container `SUBNET` env var and mark LAN devices offline.
- **Sync Router Button Label (`network-map.html`, all 25 language packs)**: Renamed `📡 Sync ASUS` / `📡 Sync ASUS Now` to `📡 Sync Router` / `📡 Sync Router Now` across the UI and all 25 translations.
- **Prometheus Endpoint Privacy (`network-map.html`)**: `#prom-metrics-url` now shows a generic placeholder (`http(s)://<lan-noc-host>/metrics`) instead of exposing the host IP in screenshots, while `Copy URL` still copies the real `location.origin + "/metrics"` URL.
- **Post-Onboarding Hostname Enrichment (`serve_map.py`)**: `_background_enrich_after_onboarding()` now also resolves hostnames for auto-placed onboarding `dev-*` nodes.

## [2.3.6] — 2026-11-30
### Fixed
- **Dynamic View Bar Room Pills (`lanmap-media.js`)**: Removed the hardcoded `Rack / 10G Lab`, `Office`, and `Living Room` presets from `DEFAULT_BOOKMARKS`. The view bar now dynamically displays only `Full Map` plus the actual rooms configured in the user's topology (and `Rack / 10G Lab` only when rack/cluster/lab devices exist).

## [2.3.5] — 2026-11-30
### Fixed
- **Built-In Scanner & Container Discovery (`serve_map.py`)**:
  - `run_quick_scan()` now includes ping/TCP-discovered IP-only hosts (without local L2 ARP MACs — which happens across Docker/Kubernetes NAT bridges) in `newMacs` instead of silently dropping them.
  - `ping_one()` now supports Windows (`ping -n 1 -w ...`), Linux/macOS (`ping -c 1 -W ...`), and a fast TCP connect probe fallback (`80, 443, 22, 445, 8080, 8443, 53`) for unprivileged containers without `CAP_NET_RAW` or ICMP-firewalled hosts.
  - `/api/onboarding/complete` (`action == "scan"`) now automatically places discovered devices onto `topology.json` connected to `router-1` so the map immediately populates after onboarding.

## [2.3.4] — 2026-11-30
### Fixed
- **Prioritize Request `Host` / Client IP Hints & Multi-NIC Discovery (`serve_map.py`, `lanmap-onboarding.js`)**: `detect_local_networks()` now checks HTTP `Host` / `X-Forwarded-For` / `X-Real-IP` / client IP hints *before* the container's outbound socket IP (so `10.0.0.x` / virtual / VPN / CNI routes inside Docker/Kubernetes no longer mask the external LAN), scans all local IPv4 interfaces, and lists every detected candidate network in the onboarding dropdown alongside `✏️ Custom range (CIDR)…`.

## [2.3.3] — 2026-11-30
### Fixed
- **Container / Kubernetes Onboarding Network Detection (`serve_map.py`)**: `detect_local_network()` now skips Docker/CNI pod ranges (`10.42.0.0/16`, `10.244.0.0/16`, `172.17–31.x.x`, `100.64.0.0/10`) and resolves the real external LAN from `SUBNET`, `ASUS_HOST`, or request `Host` / `X-Forwarded-For` / client IP hints instead of defaulting to the container's internal `10.42.x.x` network.
- **Onboarding Language List**: Updated `lanmap-onboarding.js` to accept all 25 supported languages.

### Added
- **Custom Range (CIDR) Option in Onboarding (`lanmap-onboarding.js`, `serve_map.py`, all 25 language packs)**: Added a `✏️ Custom range (CIDR)…` selector and validated IPv4 CIDR input (`#ob-custom-subnet`) in the onboarding wizard, passing the selected subnet & derived gateway to `/api/onboarding/complete` and `run_quick_scan()`.

## [2.3.2] — 2026-11-30
### Added
- **3 New Language Packs (25 Languages Total)**: Added full Albanian (`sq` — 🇦🇱 Shqip), Icelandic (`is` — 🇮🇸 Íslenska), and Serbian (`sr` — 🇷🇸 Srpski) translations across all UI views, onboarding, and v2.3 modules.
- Updated `README.md`, `FEATURES.md`, `Dockerfile`, `serve_map.py`, `lanmap-onboarding.js`, and `network-map.html` for all 25 languages.

### Fixed
- **Date Format Localization**: Changed the default `dd-mm-yyyy (FI)` label in `network-map.html` to `📅 dd-mm-yyyy (EU)` and localized the date notation + `(EU)` label across all 24 translated language packs (e.g., `pp-kk-vvvv (EU)`, `TT-MM-JJJJ (EU)`, `dd-mm-åååå (EU)`).

## [2.3.1] — 2026-11-30
### Fixed
- Localized the remaining `Syslog UDP Port`, `SNMP Trap UDP Port`, `Model`, and `Firmware` strings in `lanmap-noc-plus.js` across all 22 languages (`0` unmapped strings across `lanmap-noc-plus.js`, `lanmap_v23_features.py`, and `serve_map.py`).

## [2.3.0] — 2026-11-30
### Added
- **Saved Vendor Integrations & Auto-Poll (`lanmap_v23_features.py`)**: Save and auto-poll Proxmox, ZTE Goform, Huawei, TP-Link, Netgear, Linksys, and FortiGate integrations with masked credential persistence.
- **UDP Syslog (`:5140`) & SNMP Trap (`:1620`) Receiver**: Built-in live listener with node IP matching, severity badges, test event, and rolling 500-event log stream.
- **Interactive Cable Tracer & Rack Power Tree**: Traces `WAN / Router → Switch (Port / VLAN) → Device ← UPS` paths and visualizes UPS downstream power trees.
- **DHCP Lease / IP Conflict & Parallel DNS Explorer**: Detects duplicate IP/MAC assignments and PTR/A-record mismatches across up to 60 hosts in parallel.
- **Automated Scheduled Config Backups + Drift Alerts**: Daily/periodic RouterOS & SSH config snapshots with SHA-256 drift detection and webhook alerting.
- **Hardware / Firmware Lifecycle & EOL Tracker**: Flags legacy/EOL firmware & OS releases across infrastructure nodes.
- **Multi-Language Inno Setup Installer & In-App Custom String Override Editor**: Added 8 official Inno Setup `.isl` languages (`Norwegian`, `Danish`, `Dutch`, `Bulgarian`, `Hungarian`, `Slovak`, `Slovenian`, `Ukrainian`) plus live `lanmap_custom_i18n_v1` UI label overrides.

## [2.2.13] — 2026-11-30
### Added
- Added complete **Ukrainian (`uk` — 🇺🇦 Українська)** language pack (`lanmap-i18n-uk.js`) across all UI, Settings, modals, HUDs, and backend error messages, bringing total supported languages to **22**.

## [2.2.12] — 2026-11-30
### Fixed
- Completed and verified all `textMap` (548), `selectOptionMap` (94), `placeholderMap` (69), `hintMap` (32), `settingsSubtabs`, `menus`, and `categories` translations across all 10 new languages (`nb`, `da`, `nl`, `el`, `bg`, `hu`, `sk`, `sl`, `ga`, `mt`) so every Settings card heading, label, dropdown, and hint translates properly.
- Updated `README.md` and `FEATURES.md` with all 21 supported languages and v2.2.x modules.

## [2.2.11] — 2026-11-30
### Fixed
- Populated all missing `textMap`, `selectOptionMap`, `placeholderMap`, `hintMap`, `settingsSubtabs`, `menus`, `categories`, and table/filter sections (+807 entries each) in the 10 new language packs (`nb`, `da`, `nl`, `el`, `bg`, `hu`, `sk`, `sl`, `ga`, `mt`) so Settings box headers, descriptions, dropdown options, and placeholders translate properly.

## [2.2.10] — 2026-11-30
### Fixed
- Updated the outdated `"Switch the interface language between English and Finnish (Suomi)"` description in **🌐 Localization Settings** to `"Select your preferred interface language, clock format, and date format. Saved automatically in your browser."` across all 21 languages.

## [2.2.9] — 2026-11-30
### Changed
- Moved the **🚀 Setup Wizard / Demo** card under **🔐 Security & Access** (both in HTML order and in `classifyCard()` subtab routing).

## [2.2.8] — 2026-11-30
### Fixed
- Renamed the Settings language/time/date card heading from `🌐 Interface Language / Kieli` to `🌐 Localization Settings` and translated it across all 21 languages.

## [2.2.7] — 2026-11-30
### Fixed
- Localized remaining descriptive `<option>` labels and `Port` placeholder in `lanmap-noc-plus.js` across all 21 languages (`0` hardcoded UI strings remaining across all 13 non-i18n `lanmap-*.js` files).

## [2.2.6] — 2026-11-30
### Fixed
- Added missing `Slack` and `Pushover` alert validation error regex translations across all 21 languages (`0` unmapped error/raise literals across all 20 `.py` files).

## [2.2.5] — 2026-11-30
### Added
- Added backend error regex translations for all `lanmap_noc_features.py` messages (SNMP UPS/apcupsd/APC Smart Protocol handshake, SSH/REST config backups, diff file errors) across all 21 languages.

## [2.2.4] — 2026-11-30
### Added
- Added `LanMapI18n.translateText()` error translation wrapping in `lanmap-noc-plus.js` and backend error regex translations for `lanmap_vendor_clients.py`, `lanmap_noc_features.py`, and `serve_map.py` across all 21 languages.

## [2.2.3] — 2026-11-30
### Added
- Added 10 new UI language packs (`lanmap-i18n-{nb,da,nl,el,bg,hu,sk,sl,ga,mt}.js`): **Norwegian (`nb`)**, **Danish (`da`)**, **Dutch (`nl`)**, **Greek (`el`)**, **Bulgarian (`bg`)**, **Hungarian (`hu`)**, **Slovak (`sk`)**, **Slovenian (`sl`)**, **Irish (`ga`)**, and **Maltese (`mt`)** — bringing total supported languages to 21.

## [2.2.2] — 2026-11-30
### Changed
- Split **Scanner & Display Preferences** into separate **⚙️ Scanner Preferences** and **🎨 Display Preferences** cards in Settings, and added a **🎨 Custom Color Editor** button inside **Display Preferences** (translated across all 11 languages).
- Added a dedicated **🚀 Setup Wizard / Demo** card before **About LAN NOC** with the onboarding/demo return description and a data-loss backup warning.

## [2.2.1] — 2026-11-30
### Added
- **Vendor & IoT API Integrations (`lanmap_vendor_clients.py`)**: Added zero-dependency probes for **TP-Link SmartHome** (`:9999`), **TP-Link Cloud** (Kasa), **TP-Link Archer C6U**, **Netgear SOAP** (`:5000`), **Linksys Smart Wi-Fi / JNAP**, **Fortinet FortiOS REST API**, **ZTE Goform / MF286 / CPE** (plain/base64 + LD SHA-256 auth), **Huawei Router / HiLink XML API**, and **Apple HomeKit / HAP** local IP probe (with translatable UI note that `HMHomeManager` is iOS/macOS-native).

## [2.2.0] — 2026-11-30
### Added
- **Deep / Slow TCP Port Scanner (`1–65535`)**: Background full-range port scanner with Fast Deep and Gentle/Slow throttled profiles, live progress tracking, and service identification.
- **Latency Sparklines, Rogue MAC Watchdog & SNMP Bandwidth**: Rolling per-device RTT/jitter/loss sparklines, unknown MAC & IP-MAC conflict detection with Acknowledge/Quarantine actions, and SNMP interface RX/TX Mbps + error counters.
- **Slack & Pushover Webhooks, Maintenance Windows & Uptime/Incident Timeline**: Added Slack & Pushover alert providers, once/daily maintenance mute schedules, and 7d/30d uptime % + transition timeline.
- **UPS / Power (NUT, SNMP UPS-MIB, APC PowerNet-MIB, apcupsd NIS, APC Smart Protocol `kirbah/apc-ups`), Proxmox VE & Config Backups/Diffs**: Added read-only APC Smart Protocol support with operational disclaimer & MIT license attribution, Proxmox VE cluster/VM/LXC discovery, and RouterOS/SSH config snapshots with unified diffs.
- **Saved Views, Kiosk Auto-Rotate, RBAC Read-Only Guest Links, `Ctrl+K` Command Palette & Custom Theme Color Editor**: Full CSS variable live color editor with presets, global `Ctrl+K` quick-jump palette, view presets, kiosk rotation, and read-only guest share links.

## [2.1.5] — 2026-11-30
### Added
- Localized all remaining hardcoded user-facing English strings across all 12 project `.js` modules (`lanmap-replay.js`, `lanmap-onboarding.js`, `lanmap-rack.js`, `lanmap-flyby.js`, `lanmap-ha.js`, `lanmap-hue.js`, `lanmap-viz.js`, `lanmap-merge.js`, `lanmap-dirigera.js`, `lanmap-media.js`, `lanmap-pro.js`, `lanmap-live.js`) with 469 `ui.*` keys across all 11 languages.
### Changed
- Removed the Windows Server installation and runtime restriction in `Lanmap-Windows` (`lanmap_win.py` and `installer.iss`).

## [2.1.3] — 2026-11-30
### Added
- Added complete **French (`fr`)**, **Czech (`cs`)**, **Italian (`it`)**, **Polish (`pl`)**, **Estonian (`et`)**, **Latvian (`lv`)**, and **Lithuanian (`lt`)** UI translations (`lanmap-i18n-fr.js`, `lanmap-i18n-cs.js`, `lanmap-i18n-it.js`, `lanmap-i18n-pl.js`, `lanmap-i18n-et.js`, `lanmap-i18n-lv.js`, `lanmap-i18n-lt.js`), localized starter room names, and Inno Setup installer languages (`French`, `Czech`, `Italian`, `Polish`).
- Replaced the onboarding language pill bar with a compact `<select id="ob-lang">` dropdown supporting all 11 languages.
- Added `Esc` key shortcut in Demo Mode to return to the onboarding menu.
### Changed
- Moved **Layout** (`#row-viz-layout`) and **↩ Restore Layout** under the **👁 View** menu next to **Routing**.
- Moved the **ℹ️ About LAN NOC** card to the bottom of the **Settings → Show All** view.
### Fixed
- Fixed Traffic Flow SVG animations pausing after switching tabs by re-rendering on returning to the **Map** tab.
- Fixed About box `<span>` translations containing `<code>` child tags (`pywebview`, `openssh-client`) and translated `Windows Standalone` / license labels across all language packs.

## [2.0.0 – 2.1.2] — 2026-11-29 – 2026-11-30
### Added
- Added **ℹ️ About** page under **Settings** listing developer **Jonne Backhaus**, MIT License, GitHub/Docker Hub links, and open-source modules & licenses.
- Added Multi-Site & Multi-Network IPAM, IPv6 support, LLDP/CDP auto-cabling, Switch Port VLANs, Domain & SSL Certificate Renewal tracking, VPN Inventory, Automated PDF/XML Reports, and Star/Radial layout.

## [1.5.1] — 2026-11-28
### Added
- Added complete **Swedish (`sv`)** and **German (`de`)** UI translations (`lanmap-i18n-sv.js`, `lanmap-i18n-de.js`), `#lang-select` options, onboarding language pills, localized starter room names (`Nätverk` / `Netzwerk`), and Inno Setup `Swedish.isl` / `German.isl` installer languages.
- Generalized `LanMapI18n` with `registerLang()`, `dict.htmlSnippets`, and `dict.msgPairs` for modular language packs.

## [1.5.0] — 2026-11-28
### Added
- Added inline status feedback to the **Device Merging & Duplicates** Settings card.
- Bundled `lanmap-onboarding.js` and `demo-topology.json` in `Dockerfile`.

## [1.4.0 – 1.4.9] — 2026-11-28
### Added
- Added `.badge.ok` green styling for active integration badges.
### Fixed
- Fixed unclosed `if (keyEl)` `SyntaxError` in `lanmap-live.js` that broke MAC Lookup, Google Drive, Sagemcom, SNMP, HP iLO, MikroTik SwOS, and Device Merging buttons.
- Fixed `set-asus-enabled` checkbox state persistence on reload.
- Fixed `Admin` / `Read-Only` session persistence across reloads (`X-LanMap-Token` on `/api/auth/status` and `sessionStorage`).
- Fixed `#wallboard-bar` CSS stretch, Settings hint restoration on language switch, Floorplan/`Disabled` badge translations, and Home Assistant / Webhook / MACLookup / Router / Aruba / Custom Icons / PIN / Prometheus card translations.

## [1.3.97 – 1.3.99] — 2026-11-28
### Added
- Added compact **Prometheus & Grafana** card under **Settings → Security & Access** (copyable `/metrics` URL, `prometheus.yml`, and downloadable Grafana dashboard JSON).
### Changed
- Standardized WAN Latency & Jitter stats card width.

## [1.3.88 – 1.3.96] — 2026-11-28
### Added
- Added first-run **Onboarding Wizard** (`lanmap-onboarding.js`) with **Demo Mode** switcher, **OS-tools scanner** fallback, animated scan progress bar, localized starter room names (`Network` / `Verkko`), and deferred background MAC vendor enrichment.
### Fixed
- Fixed Live ASUS API status badge, `localStorage` topology cache clearing on onboarding completion, and SVG map/inspector re-rendering on language switch.

## [1.3.87] — 2026-11-28
### Changed
- Wrapped `"Click to open map"` / `"Klikkaa avataksesi kartan"` onto a second line inside the Zigbee & Matter protocol group cards (`gch = Math.max(ch, 62)`) so text never overflows the box border.

## [1.3.86] — 2026-11-28
### Fixed
- Updated Finnish service-down word (`svcDownWord`) from `"alas"` to `"alhaalla"` on node badges (e.g., `0/1 alhaalla`).

## [1.3.85] — 2026-11-28
### Fixed
- Translated node port capacity `FULL` badge to `TÄYNNÄ` in Finnish (`ui.fullUpper`).

## [1.3.83 – 1.3.84] — 2026-11-28
### Fixed
- Translated AiMesh Stats client counts (`asiakas` / `asiakasta`) and `Online` / `Offline` status badges in Finnish.
- Translated per-row `Test` and `Sync` buttons (`Testaa` / `Synkronoi`) inside MikroTik SwOS, RouterOS, HPE Aruba, and SNMP custom query lists.

## [1.3.78 – 1.3.82] — 2026-11-28
### Added
- Added **3D Flyby** (EN/FI) to the custom drag-and-drop Wallboard view rotation selector.
### Fixed
- Translated Read-Only mode banner, Unlock Admin PIN modal, ASUS sync failed banner, Quick-Scan summary banner, Philips Hue pairing/removal messages, and per-row Test buttons.
- Fixed infinite recursion between `LanMapI18n.apply()` and `applySettingsUi()`.

## [1.3.68 – 1.3.77] — 2026-11-28
### Added
- Added drag-and-drop **Custom Wallboard View Rotation** builder (EN/FI).
- Moved Scheduled Auto-Backup controls into the Topology Backups card.
### Fixed
- Aligned router badge placement, added missing PrusaLink / TrueNAS / Windows / Webhook status badges, and refreshed all dynamic badges on language switch.
- Fixed `const errMsg` duplicate declaration SyntaxError in `lanmap-hue.js`.
- Defined `qs` in `serve_map.py` `do_GET` so `/api/cloud-backup/oauth-url` and `/api/cloud-backup/oauth-callback` work reliably.
- Translated `#theme-select` options, Floorplan badges (`None` / `Hidden` / `Active`), Active API Key prefix, WAN Monitor & Wallboard save confirmations, merge suggestion rows, and TrueNAS / PrusaLink / Windows test results.

## [1.3.55 – 1.3.67] — 2026-11-28
### Added
- Added **Google Drive OAuth2 Cloud Backup** with 1-click Google Sign-In flow and inline Setup Guide.
- Centralized backend error/status translation in `LanMapI18n.translateMsg`.
### Fixed
- Fixed Home Assistant **Publish LanMap Sensors** button (`authFetch` / `showHaMsg`).
- Fixed Windows extra row theme styling and i18n, `.env` / merge / Google Drive textMap placement, API Key generate/revoke messages, and SwOS / RouterOS / Aruba / SNMP / iLO / Nebula / Homey / DNS Guard status messages.

## [1.3.40 – 1.3.54] — 2026-11-27
### Added
- Added **Date Format** setting (`dd-mm-yyyy` FI / `mm-dd-yyyy` US) and persisted Wi-Fi Floorplan Planner AP positions (`fpX`, `fpY`) to `settings.json`.
### Fixed
- Filtered switch-port objects out of Open Ports display in the Device Inspector.
- Completed EN/FI translations across Sync menu banners, Golden Baseline modal, Edit Connection panel, 3D Flyby HUD, Wallboard HUD, Zigbee/Matter Sub-Map banner & portal cards, IKEA DIRIGERA Inspector box, Docker Containers, UPS/NUT box, WAN / ISP Uplink, TrueNAS pool stats, and Quick-Scan / Speedtest controls.

## [1.3.12 – 1.3.39] — 2026-11-27
### Added
- Extracted centralized EN/FI translation dictionary into `lanmap-i18n.js`.
- Added **Enable Integration** toggles (hiding disabled cards in Stats), **Source Device** badges on Stats integration cards, and **12h / 24h Clock** format setting (default `24h`).
### Fixed
- Fixed `esc -> escapeStr` ReferenceError in `lanmap-viz.js` (restoring Switch Patch Panel), `escapeHtml()` in `network-map.html`, and SwOS/RouterOS/Aruba button layout.

## [1.3.8 – 1.3.11] — 2026-11-27
### Added
- Added hide/show toggle button for the right-hand Inspector/Overview panel.
- Added **Athom Homey Pro Local API** integration (`homey_client.py`).
- Organized Settings into categorized sub-pages (`General`, `Network & Discovery`, `Smart Home`, `Hardware & Servers`, `Alerts & Backups`, `Security & Access`).

## [1.3.1 – 1.3.7] — 2026-11-27
### Added
- Added **MikroTik SwOS** multi-switch HTTP Digest integration (`swos_client.py`) with Switch Patch Panel port sync.
- Added **MikroTik RouterOS** (`routeros_client.py`, REST & Binary API), **Zyxel Nebula** (`nebula_client.py`), **HPE ArubaOS-Switch** (`aruba_client.py`), and **HPE Aruba Central** (`aruba_central_client.py`) integrations.
- Persisted `uiPreferences` (`defaultView`, `theme`, `lang`) in server `settings.json`.

## [1.3.0] — 2026-11-27
### Added
- Added **SNMPv1/v2c** system/interface health & custom per-device OID queries (`snmp_client.py`) and **HPE iLO 4/5/6 Redfish** integration (`ilo_client.py`).
