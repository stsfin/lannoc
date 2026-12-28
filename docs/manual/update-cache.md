# Update cache for a site

A server at a site keeps the updates that its computers download: Windows updates, the packages of Debian and Ubuntu, and on a Mac also the updates of Apple devices. The first computer fetches an update from the internet, the others get it from the server. It is not a mirror: only what somebody at the site needs is kept.

## Where

**RMM → an endpoint with the role *server* → Settings → Update cache for this site.** Changing it needs the right to manage agents.

- **Keep updates on this server** turns the cache on.
- **Uses at most (GB)** is the most it may take on the disk: 5 to 4000 GB, 50 to begin with. When it is full, the files that were not used for the longest time go first.

The line below shows how much it uses, and how much came from the cache and from the internet since the agent started.

## What it needs

- An endpoint with the role **server**, on Windows, Linux or macOS, with the Rust agent from this version on and *Remote Exec* allowed. Other endpoints don't show the setting. A server that gets another role later stops keeping updates.
- **Port 80** on that server must be free, because Windows asks for updates only there, and apt uses the same one. If a web server such as IIS uses it, the setting says that the cache does not run.
- On Windows the agent opens port 80 in the Windows firewall for private networks and closes it again when you turn the cache off. On Linux and macOS, open it yourself if a firewall is on.

## Which computers use it

All endpoints with Windows, Debian, Ubuntu and their relatives (Raspberry Pi OS, Linux Mint, Kali) that have the same customer and the same site as the server, as long as *Remote Exec* is allowed for them. They learn the address at their next check-in, and you set nothing up on them.

### Windows

- Several servers of a site can keep updates. Windows gets up to four addresses.
- The agent sets the Windows policy `DOCacheHost` of Delivery Optimization. If your company has set that policy already, Z9 leaves it alone.
- When the server goes offline, the cache is turned off or the agent is uninstalled, the policy is taken back. Until then Windows goes to the internet by itself if the server does not answer.

### Debian, Ubuntu and relatives

- The agent adds two files: `/etc/apt/apt.conf.d/90z9-update-cache` and the small script `/usr/local/lib/z9-update-cache`. Your sources stay as they are.
- `apt` runs the script before it downloads. If the cache answers, the packages come from there, otherwise from the internet as before.
- Packages are kept. The package lists always come fresh from the internet, through the server, so nobody misses an update.
- Only sources with `http://` use the cache. A source with `https://` goes past it, because nobody can look into an encrypted connection.
- If a proxy is already set for `apt`, that one stays in use.
- Both files are removed when the cache is turned off, the server goes offline or the agent is uninstalled.

### Macs, iPhones and iPads

- When the server is a Mac, the agent also turns on *Content Caching*, the cache that macOS has built in. Apple devices of the network find it by themselves, also those without an agent.
- It gets half of the space you allow. The other half is for Windows and Linux.
- If *Content Caching* was already on, Z9 leaves it and its settings alone. Otherwise it is emptied and turned off together with the cache.
- A Mac in a virtual machine can't do this. The setting then shows why.
- Apple recommends a Mac that is always on and connected by cable.

## Safety

- The cache only passes on files from the update servers of Microsoft (Windows Update, Delivery Optimization, Microsoft 365 and Defender) and the package servers of Debian, Ubuntu, Raspberry Pi, Linux Mint and Kali, and only answers private addresses. It can't be used to reach other sites.
- Windows checks every file against the signature of the update, no matter where it came from, and `apt` checks every package against the signed package list.
- The lists of trusted certificates that Windows fetches always come from the internet.
- 5 GB always stay free on the drive, also when the setting would allow more.

## What is stored

- On the server: `C:\ProgramData\LAN-NOC-Agent\update-cache`, `/var/cache/z9-update-cache` on Linux and `/Library/Caches/z9-update-cache` on macOS. Turning the cache off deletes the folder.
- In Z9: the setting, with the endpoint in `rmm_agents.json`. The audit log notes who changed it.

## What is not supported

- **Fedora, RHEL, Rocky, AlmaLinux, openSUSE, Alpine and Arch**: they always update from the internet. The manual of dnf, for one, describes no way to go past a cache that is off, so a server that is down would stop the updates.
- **Apple updates from a Windows or Linux server**: Apple devices find a cache through Apple's servers, and only the *Content Caching* of a Mac registers there.

## Limits

Files are looked up again on the internet after two days. If Microsoft has changed one, the old one is dropped. That a Windows computer takes updates from such a server was checked on Windows Server 2025, but not yet with the finished agent. The Linux part is tested with the real `apt` of Ubuntu, but not yet between two endpoints. The Mac part has not been tried on a real Mac.
