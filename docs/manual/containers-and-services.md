# Containers, Kubernetes & Services View

Inspect Docker containers, Kubernetes pods, and discovered network services across your homelab or fleet, detect host port collisions, and run Docker/Proxmox quick actions. (For TrueNAS SCALE Apps details, see [TrueNAS SCALE apps](truenas-apps.md).)

## Where it is in the UI

- *Services* top-level tab — unified per-host list of probed services, open ports, Docker URLs, TrueNAS apps, and Kubernetes pods, with search, *Deep Scan*, *Probe Services*, and *Refresh*.
- *Stats → Docker & Kubernetes* — configure Docker Engine URLs and Kubernetes API connection (includes *K8s Help* RBAC snippet) and browse containers/pods.
- *Stats → Docker Compose & Port-Map* — published host ports grouped by host, highlighting port collisions.
- *Device side panel* (click a server, cluster, PC, or router on the map) — *Docker Containers → Discover* button and *Kubernetes Pods* box (auto-shown when cached pods match the node's IP or hostname).
- *Settings → Automation & Power → Docker & Proxmox VE Quick-Actions* — start, stop, or restart Docker containers and Proxmox guests.

## What it does

- **Docker Engine Discovery**:
  - Queries up to 12 configured Unix socket (`unix:///var/run/docker.sock`) or `http://`/`https://`/`tcp://` Docker API endpoints (`/containers/json?all=1`, 4 s timeout each).
  - Per-device *Discover* tries `tcp://<ip>:2375` (2 s timeout), then TrueNAS SCALE `app.query` if the node matches your TrueNAS host, then the local `/var/run/docker.sock` only if the clicked IP belongs to the Z9 server itself. Saves Compose stack grouping (`com.docker.compose.project`) and clickable URLs onto the map node.
- **Kubernetes Pods**:
  - Queries `/api/v1/pods` (or a single namespace, 5 s timeout) using either automatic in-cluster service account credentials (`KUBERNETES_SERVICE_HOST` + mounted token and `ca.crt`) or a configured API URL and Bearer token.
  - Changing the Kubernetes API URL automatically clears the saved token so it is never sent to a different cluster.
  - Matches pods to map nodes by `hostIP` or `nodeName` and shows up to 12 pods per node in the side panel.
- **Port-Map Collision Detection**:
  - Groups published `PublicPort → PrivatePort/proto` across Docker and TrueNAS Apps by host (not Kubernetes) and flags when more than one container claims the same host port.
- **Services Page & Prober**:
  - *Refresh* runs a quick scan plus container refresh.
  - *Probe Services* (standard) checks priority ports (`8123`, `32400`, `80`, `443`, `8443`, `9100`, `22`, `3389`) plus previously known ports on online nodes (up to 3 IPs per node, retries once if a previously-up service fails).
  - *Deep Scan* sweeps 65 known TCP ports across online nodes (up to 64 parallel workers), merges open ports into `topology.json`, and probes all open services.
  - For HTTPS services, reads peer certificate `certDaysLeft` and sends a `tls_expiring` alert when fewer days remain than the *Service TLS certificate warning (days)* threshold under *Settings → Alerts, Backups & Reports → Webhook Alerts* (`settings.json` → `alerts.certWarnDays`, default 14, range 1–180; also used by the network digest and service warning badges). Port `9100` (JetDirect) is probed as raw TCP only so network printers do not print HTTP headers.
- **Docker & Proxmox Quick-Actions**:
  - The Proxmox host entered here is also in the endpoint list, with its nodes, disks and storage. See [Proxmox hosts in RMM](proxmox-hosts.md).
  - Sends `start`, `stop`, or `restart` to Docker (`/containers/{id}/{action}`, 15 s timeout) or `start`, `reboot`, `shutdown` to Proxmox. The UI asks for confirmation before Stop or Restart.

## Where the data is kept

- `settings.json` — `containers` (`dockerEnabled`, `dockerUrl`, `k8sEnabled`, `k8sUrl`, `k8sNamespace`, `k8sVerifySsl`, `k8sToken`, `truenasEnabled`).
- `topology.json` — per-node `services` (status, HTTP code, latency, `certDaysLeft`, timestamp), `ports`, `dockerStacks`, and `dockerUrls`.
- `history.json` — service latency samples and `service_down` / `service_up` events.

## Permissions

- Reading container summaries requires sign-in.
- Saving container settings, running per-device Docker discovery, and probing services require an administrator (an account with the right `settings:write`).
- Docker and Proxmox quick actions require an account with the right `devices:power` (`settings:write` for admins). No step-up confirmation is required.

## Limits and what is not supported

- **Windows local Docker socket**: Unix domain sockets (`/var/run/docker.sock`) are unavailable on Windows; use `host:port` (TCP `:2375`) instead.
- **Docker authentication & mTLS**: Docker TCP endpoints do not support client-certificate mTLS (`:2376`) or auth headers; Quick-Actions use plain HTTP over TCP, and HTTPS container discovery disables TLS certificate verification.
- **Kubernetes TLS**: External cluster TLS verification defaults to off (`k8sVerifySsl: false`); in-cluster mode verifies with the mounted `ca.crt`.
- **Finished Kubernetes jobs**: a pod that has done its work (*Succeeded*) is shown in grey as *finished* and excluded from the active pod count on both *Stats → Docker & Kubernetes* and the device side panel.
- **How it was tested**: the lists of Docker containers, TrueNAS apps and Kubernetes pods work with real servers and a real cluster.
- **Stale status on offline nodes**: Services on offline nodes are shown as `down` on the Services page even if their last cached probe was `ok`; scanned but never-probed ports show as *open at last scan*.

## Program files

- `modules/integrations/z9_containers.py`: The containers card: Docker, Kubernetes and TrueNAS apps, and which ports they open
- `modules/integrations/z9_docker.py`: Docker containers: of the hosts set up on the containers card, and of one device on the map
- `modules/integrations/z9_docker_actions.py`: Quick actions: start, stop and restart a Docker container, or a VM or container on Proxmox
- `modules/integrations/z9_kubernetes_pods.py`: The pods of a Kubernetes cluster
- `modules/map/z9_services.py`: The service check: asks the web pages and ports of the devices on the map, on each scan and by hand
