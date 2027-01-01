# Update cache for a site

A server at a site keeps the updates and packages that its computers download. The first computer fetches a file from the internet, the others get it from the server. Nothing is downloaded in advance: only what somebody at the site needs is kept.

## What is supported

| What | Kept | How a computer finds the cache | When the server is off |
|---|---|---|---|
| Windows updates, Defender, Microsoft 365 | Yes | A Windows policy | Windows goes to the internet by itself |
| Debian, Ubuntu, Raspberry Pi OS, Linux Mint, Kali (`apt`) | Yes | A small script that `apt` asks | `apt` goes to the internet by itself |
| Other `apt` sources with `https://` | Those of [known servers](#known-servers) and the ones you add | The address in the source is replaced | `apt` goes to the internet after a few tries |
| Fedora, CentOS Stream, Rocky Linux, AlmaLinux (`dnf`, `yum`) | Yes, also other repositories of known servers | A second address in front of the usual one | `dnf` goes to the internet |
| openSUSE Tumbleweed and Leap (`zypper`) | Yes, openSUSE's own repositories | A small script that `zypper` asks | `zypper` goes to the internet by itself |
| Arch Linux, EndeavourOS (`pacman`) | Yes, `core`, `extra` and `multilib` | A second address in front of the usual ones | `pacman` goes to the internet |
| Flatpak | Flathub, installed for all users | The address of the remote is replaced | The agent puts the usual address back at its next check-in. An update in the minutes before fails |
| Homebrew | Formulae (bottles) from `ghcr.io` | Homebrew's settings for all users | Homebrew goes to the internet |
| Apple updates | Only when the server is a Mac | Apple devices find it themselves | They go to the internet by themselves |

### What is not supported

- **Snap**: it talks only to Canonical's store. Canonical has a proxy of its own for that.
- **Homebrew casks**, such as browsers and other apps: each comes from the web site of its maker.
- **Red Hat Enterprise Linux**: its packages need the certificate of a subscription, which the cache does not have. Other repositories on such a computer, such as EPEL, work.
- **Alpine**: `apk` knows only one address for a repository, so updates would fail whenever the cache is off. The agent does not run there either, because it needs systemd.
- **SUSE Linux Enterprise**: its packages need a registration with SUSE, which the cache does not have.
- **Other repositories of `zypper`**, such as Packman or home projects, and the user repository (AUR) of Arch.
- **Manjaro and other relatives of Arch** with packages of their own.
- **Repositories of other servers**, until you add the server. Repositories that need a password or a certificate don't work through the cache.
- **Flatpak apps that a user installed only for themselves**, and Flatpak servers that you have not added.
- **Apple updates from a Windows or Linux server**: Apple devices find a cache through Apple's servers, and only the *Content Caching* of a Mac registers there.
- **A site without internet**: the server asks the internet for lists each time.

## Where

**RMM → an endpoint with the role *server* → Settings → Update cache for this site.** Changing it needs the right to manage agents.

- **Keep updates on this server** turns the cache on.
- **Uses at most (GB)** is the most it may take on the disk: 5 to 4000 GB, 50 to begin with. When it is full, the files that were not used for the longest time go first.
- **More package servers** are servers whose packages are kept too, one name per line. They need `https`. The [known ones](#known-servers) don't have to be entered. If a site has several caches, enter them at each.

The line below shows how much it uses, and how much came from the cache and from the internet since the agent started.

## How to use it

The cache is off until you turn it on, and it is on or off for a whole site. At a site where no server keeps updates, Z9 changes no update settings on the computers.

### Turn it on

1. Choose a computer of the site that is always on and has free disk space. It needs the agent with *Remote Exec* allowed, and the role *server*. It has the role that was chosen when it was enrolled. Change it under **RMM → the endpoint → Settings → [Role](enrolling-endpoints.md#server-or-workstation)**.
2. Check that this computer and the ones that should use the cache have the same customer and the same site: **RMM → the endpoint → Settings → Location**.
3. On the server, open **RMM → the server → Settings → Update cache for this site**. Tick **Keep updates on this server**, enter how much disk space it may use, and press **Save**.
4. The cache starts at the next check-in of the server. The line below the setting then shows how much it uses. If something is in the way, such as another program on port 80, it says so there.

You set nothing up on the other computers. They learn the address at their next check-in after that, and install updates as they always did.

**Is it working?** Let two computers of the site install the same update, one after the other. The number *from the cache* goes up with the second one.

### Turn it off

1. Open the same place, untick **Keep updates on this server** and press **Save**.
2. Do the same on every other server of the site that keeps updates. While one is left, the computers use that one.

At their next check-in, the server deletes the files it kept and the computers get their usual settings back. A computer that is switched off does so when it checks in again. More under [How the old settings come back](#how-the-old-settings-come-back).

### Where something else manages the updates

If WSUS, Intune, Ansible or a mirror of your own looks after a site, leave the cache off there. There is no switch for a single computer. To keep some computers of a customer away from the cache, give them a site of their own under *Settings → Location*.

## What it needs

- An endpoint with the role **server**, on Windows, Linux or macOS, with the Rust agent 5.41 or newer (5.42 for `dnf`, Flatpak, Homebrew and `https` sources, 6.0 for `zypper` and `pacman`) and *Remote Exec* allowed. Other endpoints don't show the setting. A server that gets another role later stops keeping updates.
- **Port 80** on that server must be free, because Windows asks for updates only there, and apt uses the same one. If a web server such as IIS uses it, the setting says that the cache does not run.
- On Windows the agent opens port 80 in the Windows firewall for private networks and closes it again when you turn the cache off. On Linux and macOS, open it yourself if a firewall is on.

## Which computers use it

All endpoints with Windows, Linux or macOS that have the same customer and the same site as the server, as long as *Remote Exec* is allowed for them. They learn the address at their next check-in, and you set nothing up on them.

### Windows

- Several servers of a site can keep updates. Windows gets up to four addresses.
- The agent sets the Windows policy `DOCacheHost` of Delivery Optimization. If your company has set that policy already, Z9 leaves it alone.
- When the server goes offline, the cache is turned off or the agent is uninstalled, the policy is taken back. Until then Windows goes to the internet by itself if the server does not answer.

### Debian, Ubuntu and relatives

- The agent adds two files: `/etc/apt/apt.conf.d/90z9-update-cache` and the small script `/usr/local/lib/z9-update-cache`. Your sources stay as they are.
- `apt` runs the script before it downloads. If the cache answers, the packages come from there, otherwise from the internet as before.
- Packages are kept. The package lists always come fresh from the internet, through the server, so nobody misses an update.
- If a proxy is already set for `apt`, that one stays in use.
- Both files are removed when the cache is turned off, the server goes offline or the agent is uninstalled.

Sources with `https://`, such as Docker's, work differently. Nobody can look into an encrypted connection on its way, so the computer asks the cache itself, and the cache asks the real server over `https`.

- The agent replaces the address in `/etc/apt/sources.list` and the files of `/etc/apt/sources.list.d` by a list in `/etc/apt/z9-mirror`. The list names the cache first and the real address second. Options such as `Signed-By` stay.
- A source stays as it is when a rule in `/etc/apt/preferences.d` or `/etc/apt/apt.conf.d` names its server, because that rule would no longer find it.
- It needs `apt` 1.6 or newer.

### Fedora, CentOS Stream, Rocky Linux and AlmaLinux

- With `dnf` 5, such as on Fedora, the agent writes one file, `/etc/dnf/repos.override.d/90-z9-update-cache.repo`. The files of the distribution stay as they are.
- With `dnf` 4 or `yum`, it adds the addresses to the files in `/etc/yum.repos.d`, between two lines that name Z9, and puts `#z9-update-cache#` in front of the lines that rest meanwhile.
- The distributions usually name a list of servers near you. While the cache is in use, the main server of the distribution takes the place of that list as the second address.
- If the server is switched off without a word, `dnf` can wait up to 30 seconds before it goes on.

### openSUSE

- The agent adds the script `/usr/lib/zypp/plugins/urlresolver/z9-update-cache` and puts its name in front of openSUSE's addresses in `/etc/zypp/repos.d`. `zypper lr -u` then shows addresses that begin with `plugin:`.
- openSUSE writes these files again from a list of its own, `/usr/share/zypp/local/service/openSUSE/repo/repoindex.xml`. The agent changes the addresses there too.
- `zypper` runs the script each time. If the cache answers, the packages come from there, otherwise from the internet as before.
- openSUSE's server sends some requests on to one of its mirrors. The cache then picks a mirror that has the file and tells `zypper` its address. Such a file comes from the internet each time and is not kept.

### Arch Linux and EndeavourOS

- The agent adds a `CacheServer` line to the top of `/etc/pacman.d/mirrorlist`, between two lines that name Z9. Your list of servers stays as it is.
- Only packages come through the cache. The list of packages always comes from your own servers.
- It needs `pacman` 6.1 or newer, on a computer with an Intel or AMD processor.
- A tool that writes the list anew, such as `reflector`, removes the line. The agent adds it again at its next check-in.

### Flatpak

- The agent changes the address of remotes that are set up for all users, and notes the old one in `/var/lib/z9-update-cache-flatpak`.

### Homebrew, on Macs and Linux

- The agent adds two settings to `/etc/homebrew/brew.env`. If you have set an address for bottles there yourself, it changes nothing.

### How the old settings come back

At every check-in the agent looks whether the cache answers. If it does not, or if you turn the cache off, forbid *Remote Exec* or uninstall the agent, every file gets back what was in it. Changes you made to those files meanwhile stay.

If a Linux endpoint logs *Read-only file system* for the update cache, its service comes from Z9 6.2.0 or older and protects these folders. Run the installer on it once more.

### Macs, iPhones and iPads

- When the server is a Mac, the agent also turns on *Content Caching*, the cache that macOS has built in. Apple devices of the network find it by themselves, also those without an agent.
- It gets half of the space you allow. The other half is for Windows and Linux.
- If *Content Caching* was already on, Z9 leaves it and its settings alone. Otherwise it is emptied and turned off together with the cache.
- A Mac in a virtual machine can't do this. The setting then shows why.
- Apple recommends a Mac that is always on and connected by cable.

## Safety

- The cache only passes on files from known servers and the ones you add, and only answers private addresses. It can't be used to reach other sites.
- Windows checks every file against the signature of the update, no matter where it came from, and `apt` checks every package against the signed package list. Flatpak, `dnf`, `zypper` and `pacman` check signatures too, as they are set up: the agent never changes that.
- `dnf` checks the signature of each package, but usually not of the list of packages. Fedora and Rocky Linux protect that list with checksums they send over `https`, and with the cache in between, this protection is missing inside your network. Somebody who can change the traffic there could hide an update, but not slip in a package.
- Homebrew compares each file with a checksum that it gets from its own server over `https`.
- The lists of trusted certificates that Windows fetches always come from the internet.
- 5 GB always stay free on the drive, also when the setting would allow more.

## What is stored

- On the server: `C:\ProgramData\LAN-NOC-Agent\update-cache`, `/var/cache/z9-update-cache` on Linux and `/Library/Caches/z9-update-cache` on macOS. Turning the cache off deletes the folder.
- In Z9: the setting, with the endpoint in `rmm_agents.json`. The audit log notes who changed it.

## Known servers

- `apt` with `http://`: `ubuntu.com`, `debian.org`, `raspbian.org`, `raspberrypi.org`, `raspberrypi.com`, `linuxmint.com`, `kali.org`
- `dnf` and `yum`: `fedoraproject.org`, `rockylinux.org`, `almalinux.org`, `stream.centos.org`, `vault.centos.org`
- `zypper` and `pacman`: `cdn.opensuse.org`, `geo.mirror.pkgbuild.com`
- Programs for `apt` and `dnf`: Docker, Microsoft, PostgreSQL, Node.js (NodeSource), Kubernetes, Grafana and HashiCorp
- Flathub, and the part of `ghcr.io` that belongs to Homebrew

## Limits

Files are looked up again on the internet after two days. If Microsoft has changed one, the old one is dropped. That a Windows computer takes updates from such a server was checked on Windows Server 2025, but not yet with the finished agent. GitHub's computers try the Linux part with the real `apt`, `dnf` 4 and 5, `zypper`, `pacman`, Flatpak and Homebrew, with the cache on and off. It has not been tried between two endpoints yet, and the Mac part not on a real Mac.

## Program files

- `modules/rmm/z9_update_cache.py`: Update cache of a site: a server keeps the updates its site downloads (agent-rust/src/agent/update_cache.rs)
