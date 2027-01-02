# Roadmap

New features for Z9: what is planned, what is on hold, and what will not come. An item moves to the [changelog](../CHANGELOG.md) when it ships; its UI text and manual page change in the same commit.

What is built but still has to be tried on real devices is in [TO-TEST.md](TO-TEST.md).

## Planned

### map
- **Guest Wi-Fi vouchers on a label printer** *(2027)*: *exists*: one guest password for everybody, with a poster and a QR code ([manual](manual/guest-wifi.md)). *To do*: a voucher for each guest, with a time limit, made by a UniFi controller with a guest portal, and printed as a small label: network, code and how long it is valid. One click in Z9 makes and prints it, so the front desk needs no access to the controller. A real button next to the printer could come later. The idea is from a [Raspberry Pi with a button and a LabelWriter 450](https://community.ui.com/questions/RPI-Dashbutton-Turn-RaspberryPI-with-Dymo-LabelWriter-into-a-Vouchermachine/64f32ca7-2f1c-4362-a3cd-0b811ea142cb). Its code has no licence and is ten years old, so only the idea is of use.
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
- **What belongs in the database instead of files** *(2027)*: *exists*: the accounts are in a database, in Business Mode the map too, and everything in the CMDB: in an external database, or in the SQLite database that comes with Z9. The rest is in files in the data folder. *To do*: go through those files and decide for each whether it moves:
  - Probably: racks, the cable book, the history of devices, endpoints, tickets, customers, the knowledge base, incidents, flows and settings. They belong together, several people change them, or they grow.
  - Probably not: pictures and attached files, keys, certificates, logs, and what Z9 needs before it can reach a database.
  - One step at a time. Z9 takes over the files at the start, and backups keep working.
  - This makes the change from SQLite to PostgreSQL, MySQL / MariaDB or SQL Server a real move of everything. It has to come before the live sync and a cluster of several servers.
- **Live sync to the standby server** *(2027)*: a second database with the same data, which is always up to date. *Exists*: the main server sends an encrypted copy of the map, the endpoints, the tickets, the CMDB, the golden templates and the accounts every 15 minutes, or when somebody presses the button ([manual](manual/backups-and-standby-ha.md)). What changed since the last copy is lost if the main server fails. *To do*:
  - First, the data has to be in the database instead of files (see above). Then the database can do much of the work: PostgreSQL, MySQL / MariaDB and SQL Server can keep a second copy themselves. For the built-in SQLite, Z9 sends the changes.
  - Send each change within seconds, and only what changed. If the standby server was away, it catches up by itself, and the full copy on a schedule stays as a check.
  - Also send what is missing today: racks, the cable book, the knowledge base with its files, files of tickets, incidents and the settings. Passwords and keys in them have to be readable on the standby server.
  - Show on both servers how far behind the copy is, and alert when it stops.
  - Make clear which server is in charge. Only that one scans, sends alerts and e-mails and runs flows, so that nothing happens twice.
  - The way back: when the main server returns, it first gets what changed on the standby server, and doesn't overwrite it with its older data.
  - Try it with two real servers. So far the copy has been tested with synthetic data only.
- **Password manager** *(2027)*: *exists*: Z9 keeps the passwords it needs itself, and the local administrator passwords of Windows computers ([LAPS](manual/laps.md)). *To do*: a place for everybody's passwords, for one person, a team or a customer, with a browser extension and in the Android companion app.
  - Encrypt in the browser, the extension or the app, so that the Z9 server and its backups only ever hold encrypted data. Decide this first, also what happens when somebody forgets the master password or leaves the company.
  - Personal and shared folders, for accounts and groups, with the right to read, change or pass on. A history, and a log of who opened what.
  - Browser extension: fills in passwords only on the address that they belong to, saves new ones and makes strong ones.
  - Companion app: fills in passwords in other apps and websites through Android's autofill, and opens with a fingerprint.
  - Import from other password managers, and links to items of the CMDB, endpoints and customers.
  - Send a password once: a link that works one time, or until a date, for somebody without an account. Encrypted in the browser, with the key only in the link.
  - Secrets of an item in the CMDB and later in the ITAM: passwords, API keys and license keys on its page, each with rights of its own, older versions, a date when it has to be changed, and a log of who opened it. Today the CMDB has no place for them, because everybody who may see an item can read its fields.
  - SSL/TLS certificates of an item: the certificate, its chain, the private key and the day it ends, with a link to the devices and services that use it and a warning before it ends. The private key is kept encrypted, with rights and a log like a password. Z9 already watches certificates in the network and gets its own from Let's Encrypt: these should show up there too.
  - Rights: a password belongs to a group of passwords, and technicians are added to that group. The group says what its members may do: use, see, change or share.
  - Accounts for passwords only: they can use the passwords of their groups, but change nothing and see nothing else of Z9. To decide: whether such an account sees a password or only has it filled in. It can't be hidden for certain from somebody who uses it.
  - For scripts: read a password with a command or an [API token](manual/api-tokens.md) that may open only chosen folders.
  - Examples to learn from. Check how each one does it, and name the licence if code is taken over. Take no code from projects under the AGPL, such as Vaultwarden:
    - [Psono](https://github.com/psono/psono-server) (Apache 2.0) is the main model: encryption in the browser, sign-in, keeping the data in step between devices, sharing with people and groups, and the browser extension. To decide: its server can keep encrypted copies of people's keys. Should Z9 ever do that?
    - [Passwordcockpit](https://github.com/passwordcockpit/passwordcockpit) (BSD 3-Clause): rights for each folder, sign-in over LDAP and a log. It encrypts on the server, and only with an extra PIN in the browser too. Z9 should always do it in the browser.
    - [Yopass](https://github.com/jhaals/yopass) (Apache 2.0): links that work once. The server never sees the key. Small and easy to read, so study it first, together with [Password Pusher](https://github.com/pglombardo/PasswordPusher) (Apache 2.0), which ends a link after a number of views or a time and logs who opened it.
    - [AIPOS](https://github.com/gininaba/AIPOSPasswordManager) (Apache 2.0) and [KeyPass](https://github.com/yogeshPaliyal/KeyPass) (MIT): the phone. Both work without the internet and have autofill. AIPOS keeps its keys in the Android Keystore and knows passkeys, KeyPass imports from Chrome, KeePass and Bitwarden.
    - [pass-cli](https://github.com/reyamira/pass-cli) (Apache 2.0): the command line, use in scripts, and a log that shows when somebody has changed it.
    - [gopass](https://github.com/gopasspw/gopass) (MIT): the command line for teams. Each store is a Git repository that is encrypted for everybody who may read it, and a store can be shared without sharing the others.
    - [Infisical](https://github.com/Infisical/infisical) and [Phase](https://github.com/phasehq/phase) (both MIT, without the folder `ee`): secrets for servers and programs, with rights, a log, versions and passwords that change by themselves. To learn from for the secrets of CMDB items. Take nothing from `ee`.
    - [OpenBao](https://openbao.org/) (MPL 2.0, the open fork of HashiCorp Vault): rights for each path, and passwords that end by themselves. To learn from; its code stays out of Z9.
    - [KeeWeb](https://github.com/keeweb/keeweb) (MIT): KeePass files in the browser, kept on WebDAV. Good for import, export and the vault of one person. Not for a team: whoever can open the file can read everything in it. Its last finished release seems to be from 2021.
  - Somebody from outside should check the encryption before people are told to trust it.
- **Encryption that quantum computers can't break** *(2027)*: a large quantum computer could one day break today's key exchange and signatures, and data that is recorded now could be read then. *To do*: first a list of every place where Z9 encrypts, signs or exchanges keys, then the change, one place at a time:
  - Key exchange first, because recorded traffic can be read later: HTTPS of the web page, the connection of the agents, Remote Desktop over WebRTC, SSH to devices, and sign-in to other servers. With TLS 1.3 this is the mix X25519MLKEM768, which current browsers already offer. It depends on the OpenSSL version that Z9 runs with. The agent needs another crypto library, as the one it has (*ring*) does not know it.
  - Then signatures: updates and commands for the agents (Ed25519), the private CA, certificates and passkeys (P-256). The new kind is ML-DSA, next to the old one until every agent, browser and device knows it.
  - Backups, the standby copy and stored passwords use only symmetric encryption and hashes. Those are considered safe if the keys are long enough, so there it is enough to check the lengths.
  - Browser alerts, VPNs, Wi-Fi and older switches and routers use what the other side prescribes. Show where the old methods are still in use.
  - Never replace, only add: old and new together, so a mistake in the new method doesn't make a connection weaker than today.

### rmm
- **Tickets and articles on the page of an endpoint** *(2027)*: *exists*: the tickets of an endpoint are on its page in the CMDB. *To do*: show them, and the articles linked to it, on its page in RMM. Below them similar tickets and articles, by the alert, the model or the program, to help find a fix that is already known.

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

- **Labels on Brother printers** *(map)*: *exists*: the print studio prints labels for devices and cables on paper and on a DYMO LabelWriter, also from the server ([manual](manual/label-printers.md)). *To do*: Brother QL and PT printers. Those in the network can get the label straight from the Z9 server, so printing works from any browser, also on Linux and on a phone, and with Z9 in Docker. Tape of the PT series suits cables. [brother-label](https://pypi.org/project/brother-label/) knows 22 models, over the network and USB. To decide first: it is under the GPL and Z9 under the MIT licence, so it can't simply be shipped with Z9. Either the user installs it and Z9 starts it as a program of its own, or Z9 speaks the printers' language itself, from Brother's documentation.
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
