# Roadmap

New features for Z9: what is planned, what is on hold, and what will not come. An item moves to the [changelog](../CHANGELOG.md) when it ships; its UI text and manual page change in the same commit.

What is built but still has to be tried on real devices is in [TO-TEST.md](TO-TEST.md).

**6.0.0 is the last release with new features in 2026.** Until 2027 there are only fixes.

## Planned

### map
- **SSDP/UPnP, mDNS/Bonjour & Google Cast enrichment in the LAN scanner**: *exists*: `modules/map/z9_ssdp_discovery.py` runs SSDP/UPnP discovery for the standalone SSDP button and Philips Hue fallback, and `modules/iot/ha_client.py` queries Matter/Thread mDNS (`_matter._tcp.local`, `_meshcop._udp.local`). *To do*: automatically enrich discovered LAN devices during the main network scan with SSDP/UPnP manufacturer/model/friendly name, general mDNS/Bonjour services (`_airplay._tcp`, `_googlecast._tcp`, `_ipp._tcp`, `_hap._tcp`, `_smb._tcp`), and Google Cast port `8008`/`8009` heuristics.

### core
- **More language packs — `ro`, `hr`, `tr`, `pt-BR`, `id`, `fil`, `zh-CN`, `zh-TW`, `ar`, and `ur` (Urdu, Pakistan)**: *exists*: 31 built-in languages in the web UI (`lang/z9-i18n-*.js`) and Android Companion (`values-*/strings.xml`), all left-to-right (see [languages.md](manual/languages.md)). *To do*: add native web + Android packs for Romanian (`ro`) and Croatian (`hr`, completing all 24 official EU languages), Turkish (`tr`), Brazilian Portuguese (`pt-BR`), Indonesian (`id`), Filipino (`fil`), Simplified Chinese (`zh-CN`), Traditional Chinese / Taiwanese (`zh-TW`), plus Arabic (`ar`) and Urdu (`ur`, Pakistan — both sharing right-to-left `dir="rtl"` layout support in the web UI and Android layouts).

### automation
- **Scan printed device & cable QR tags in Z9 Companion**: *exists*: cable/rack QR labels (`modules/map/z9_cable_labels.py`) encode `<server>/mobile?device=<node_id>`, asset QR stickers (`modules/map/z9-asset-stickers.js`) encode `<server>/?node=<node_id>`, and Z9 Companion already has the ZXing QR scanner, paired Bearer token + TLS pinning, and native Device page (`DevicePage.kt`). *To do*: add a paired-phone device lookup endpoint on the server returning full Z9 details (label, category, IPs, MAC, vendor, model, room/rack, connected links/ports, notes, warranty, and RMM status) and a **Scan QR Tag** action in the Android app that reads both tag formats and opens the native Device page without requiring a mobile browser sign-in.

### automation
- **The map for technicians in Z9 Companion** *(Android and server)*: *exists*: only a phone that an administrator has paired can compare a scan with the map. *To do*: the same for technicians, read-only: they see name, maker, MAC address, model, room and notes of the devices, but can't add any. An account limited to some customers or sites sees only theirs, and the server checks that, not the app.

## Deferred

Items deliberately on hold until a prerequisite, certificate, or user demand arrives.

- **The same for iPhone** *(automation)*: Apple lets an app wait for alerts in the background only over its own push service, and apps can't simply be installed from a file. To be thought about after the Android app.
- **Stop publishing the agents as `lannoc-agent-*`** *(packaging, deferred until notice)*: *exists*: since v5.33.0 every release has the agents as `z9-agent-*` and, with the same content, as `lannoc-agent-*` (`.github/workflows/rust-agent-release.yml`). Servers and installers since v5.33.0 take the new name; older ones only know the old one. *To do*: drop the old name when no server older than v5.33.0 is left.
- **Signed Windows and macOS agent builds** *(packaging)*: *exists*: the Windows installer workflow signs the installer and `Z9.exe` when a certificate is set; the agent builds are not signed. *To do*: sign the Windows agent. Sign and notarise the macOS agent with a Developer ID (`notarytool`), so macOS keeps privacy permissions across updates; that waits on buying the certificate.
- **Move installed servers and endpoints to the new names** *(packaging and rmm, from batch 7 of the [rename plan](RENAME-PLAN.md))*: *exists*: new servers get the new folder and service names, older ones keep theirs ([manual](manual/old-names.md)). *To do*: a move of `/opt/lannoc`, `/var/lib/lannoc` and `LAN NOC`, tried on each system. The agents come last: the service `LANNOCAgent`, the folders `LAN-NOC-Agent` and `/etc/lannoc-agent`, and *Name of the Mac app* below. A new endpoint still gets the old names, because the removal, the update and the server look for them.
- **Name of the Mac app** *(rmm, together with signed macOS agent builds)*: rename *LAN NOC Agent* to Z9: the app folder, its question to the user, the lists in the system settings, and the steps in the Remote Desktop guide. Installed Macs need a move from the old folder. macOS may then ask for *Screen Recording* and *Accessibility* again on every Mac, so do it once, best together with a signed agent.
- **USB Guard on a Mac** *(rmm)*: blocking USB drives is written in the agent and the server, but switched off (`MAC_BLOCK`) until it has been tried on a real Mac. The log of USB devices works there ([manual](manual/usb-guard.md)).
- **Delete the files of releases before 6.0.0** *(packaging, not before spring 2027)*: *exists*: 206 releases with about 2.5 GB of files that get no fixes any more. *To do*: a workflow, started by hand, that first lists what it would delete. Release texts and git tags stay. Keep the files of 5.36.0 (WinGet), 5.40.0 and 5.42.0 (upgrade tests in the builds), or change those first. It can't be undone, and nobody can go back to such a version afterwards.

## Not planned

Possible, but nobody works on it until someone needs it.

- **Update cache for sites without internet** *(rmm)*: everything would have to be downloaded in advance, which is a much bigger job. The cache keeps only what somebody has asked for. Waits until someone needs it.

## Not possible

As far as we know from what the makers document.

- **Update cache for Alpine** *(rmm)*: `apk` knows one address for each repository, so updates would fail whenever the cache is off. The agent does not run there either, because it needs systemd.
- **Update cache for Snap and RHEL** *(rmm)*: Snap talks only to Canonical's store, which has a proxy of its own, and the packages of RHEL need the certificate of a subscription.
- **Apple updates from a Windows or Linux server** *(rmm)*: Apple devices find a cache through Apple's own servers, where only the *Content Caching* of a Mac registers. A Mac with the role server does it ([manual](manual/update-cache.md)).
