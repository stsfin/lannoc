---
trigger: always_on
---

# Production & Demo LAN NOC Deployment

- **Both** the production LAN NOC instance (`http://192.168.0.101:30027/`) and the demo instance pull their updates automatically from **GitHub (`stsfin/lannoc`)** / **Docker (`ghcr.io/stsfin/lannoc` & `docker.io`)**.
- **Do not** manually update, SSH into, `kubectl` restart, or touch the production or demo deployments unless the user specifically instructs you to do so.
- For releases, you only need to push to **GitHub (`stsfin/lannoc` `origin` + `v*.*.*` tag)** so GitHub Actions builds/pushes the Docker images, build `LAN-NOC-Setup-<version>.exe` (keeping the 4 newest installers in `..\Lanmap-Windows\Output\`), and publish the GitHub Release.
