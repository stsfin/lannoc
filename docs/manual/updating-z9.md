# Updating Z9

See when a new version is out, read what changed, and install it from the page where that is possible.

## Where in the UI

- *Settings → About & Updates → Software Updates & 1-Click Self-Update*
- The 🆕 mark beside the version in the top bar. It is there only when a newer version is out. Click it for the release notes.

## What it does

Z9 asks GitHub for the newest release and keeps the answer for 4 hours. Only releases newer than yours are shown.

*Update Now* makes a backup named `pre-self-update-<version>` first. If the backup fails, nothing is installed. What happens next depends on how Z9 was installed:

| Installed as | *Update Now* |
|---|---|
| Windows program | Downloads the new installer, checks its SHA-256 checksum against the one of the release, and runs it |
| [Windows server](windows-server.md#update-it) | The Windows agent on the same computer installs it, if it is online and allowed to run commands. Otherwise run the new installer by hand |
| [Microsoft Store version](microsoft-store.md) | Not used: the Store updates it |
| Docker or Kubernetes | Calls the webhook you entered, for example of Watchtower or Portainer. Without one, the card shows the command to copy |
| Git checkout | Fetches the new commits and restarts. It stops if the files were changed by hand |
| Anything else, such as the Linux packages | By hand: install the new package over the old one |

The page loads itself again when the new version answers. If that hasn't happened after 5 minutes, it says so. An update can be started once a minute.

### Docker and Kubernetes

A container can't replace itself. Either run the shown command:

```bash
docker compose pull && docker compose up -d
```

or enter the address of a webhook that does it, with a bearer token if it needs one. The command for Kubernetes uses the name in the variable `Z9_DEPLOYMENT`, or `lannoc` without it.

## Turn the check off

Untick *Check GitHub for new versions automatically* on the card, or turn the update check off in *Settings → Security & API → Outside Lookups & Privacy*. It is on at first.

## Where it is kept

`selfUpdate` in `settings.json`. Only administrators get to see the address of the webhook.

## What is not supported

- Going back to an older version from the page. Install the older version by hand, and restore the backup if the data needs it.
- The agents are not part of this: they [update themselves](enrolling-endpoints.md#agent-settings).

## Program files

- `modules/core/z9_self_update.py`: Updates Z9 itself: from Git, with the Windows installer, or the steps for Docker
- `modules/core/z9_service_update.py`: Updates Z9 when it runs as a Windows service
