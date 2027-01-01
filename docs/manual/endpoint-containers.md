# Docker and Podman on endpoints

*RMM → Ops & Radars → Docker / Podman Fleet*: the containers of all endpoints in one list. The containers that the Z9 server reads by itself are on [another page](containers-and-services.md).

## The list

- Agents send their containers with each check-in. Pick an endpoint and press *Look for containers* to read them now, with image, and on Linux and macOS also processor and memory use.
- After such a reading the list shows that one, not the check-in. Press the button again for a newer one.
- *Restart loop* marks a container that is restarting.

## The buttons

| Button | What it does |
|---|---|
| Logs | the last 100 lines |
| Start, Stop, Restart | the command of Docker or Podman |
| Pull & Update | downloads the image again, and makes the container anew from it |

- *Pull & Update* can renew only containers made with **Docker Compose** whose files are still in their place. For others it downloads the image and says that the container still runs the old one: create it again with its own options.
- If the image is already the newest, nothing changes, and Z9 says so.
- Buttons are grey for an endpoint without remote execution. They need the right *Scripting*.

## Program files

- `modules/rmm/z9_endpoint_containers.py`: Docker and Podman containers of all endpoints: the scripts that list, change and update them, and the list the page shows
