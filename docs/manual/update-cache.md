# Update cache for a site

A server at a site keeps the Windows updates that its computers download. The first computer fetches an update from the internet, the others get it from the server.

## Where

**RMM → an endpoint with the role *server* → Settings → Update cache for this site.** Changing it needs the right to manage agents.

- **Keep updates on this server** turns the cache on.
- **Uses at most (GB)** is the most it may take on the disk: 5 to 4000 GB, 50 to begin with. When it is full, the files that were not used for the longest time go first.

The line below shows how much it uses, and how much came from the cache and from the internet since the agent started.

## What it needs

- An endpoint with the role **server**, on Windows, Linux or macOS, with the Rust agent from this version on and *Remote Exec* allowed. Other endpoints don't show the setting. A server that gets another role later stops keeping updates.
- **Port 80** on that server must be free, because Windows asks for updates only there. If a web server such as IIS uses it, the setting says that the cache does not run.
- On Windows the agent opens port 80 in the Windows firewall for private networks and closes it again when you turn the cache off. On Linux and macOS, open it yourself if a firewall is on.

## Which computers use it

- All Windows endpoints with the same customer and the same site as the server, as long as *Remote Exec* is allowed for them. They learn the address at their next check-in. Linux and macOS updates are not cached.
- Several servers of a site can keep updates. Windows gets up to four addresses.
- The agent sets the Windows policy `DOCacheHost` of Delivery Optimization. If your company has set that policy already, Z9 leaves it alone.
- When the server goes offline, the cache is turned off or the agent is uninstalled, the policy is taken back. Until then Windows goes to the internet by itself if the server does not answer.

## Safety

- The cache only passes on files from the update servers of Microsoft (Windows Update, Delivery Optimization, Microsoft 365 and Defender) and only answers private addresses. It can't be used to reach other sites.
- Windows checks every file against the signature of the update, no matter where it came from.
- The lists of trusted certificates that Windows fetches always come from the internet.
- 5 GB always stay free on the drive, also when the setting would allow more.

## What is stored

- On the server: `C:\ProgramData\LAN-NOC-Agent\update-cache`, `/var/cache/lannoc-update-cache` on Linux and `/Library/Caches/LAN-NOC-update-cache` on macOS. Turning the cache off deletes the folder.
- In Z9: the setting, with the endpoint in `rmm_agents.json`. The audit log notes who changed it.

## Limits

Files are looked up again on the internet after two days. If Microsoft has changed one, the old one is dropped. That a Windows computer takes updates from such a server was checked on Windows Server 2025, but not yet with the finished agent.
