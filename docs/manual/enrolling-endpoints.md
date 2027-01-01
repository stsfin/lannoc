# Enrolling endpoints

*RMM → Deploy / Enroll Agent* makes the command that installs the agent on a computer and connects it to Z9.

## Making the command

1. Choose the system. For Windows you choose the role with it: workstation or server. Linux computers and Macs start as a workstation, and you can [change the role](#server-or-workstation) afterwards.
2. Choose a customer, an asset group and a site if you use them. The new endpoint gets them at once.
3. Decide on **remote execution**. When it is off, the endpoint only reports. Scripts, updates, files, the web terminal and Remote Desktop need it on. An install link that you write yourself follows its token, unless it says `exec=1` or `exec=0`.
4. Choose the installer token, and press *Generate 1-Line Installer*.
5. Run the command as an administrator (Windows) or with `sudo` (Linux, macOS).

The endpoint then appears under *Endpoints*. Running a new command on a computer that already has the agent replaces the agent.

Only an installer for the server role can allow Remote Desktop without someone accepting it.

## Tokens

| Token | Valid | Devices |
|---|---|---|
| Single device | 15 minutes | 1 |
| Mass deployment | 1, 8 or 24 hours, or 1 week | any number |
| Autopilot / MDM image | until you revoke it | any number |

- *Active enrollment tokens* lists the tokens that still work, with their last four characters and how many devices used them. *Revoke* ends one at once. Devices that are already enrolled stay.
- Whoever has a token can enroll a device. Keep reusable tokens private, and revoke them when the rollout is over.
- Z9 stores only a checksum of a token. A command you lost has to be made again.

## Agent settings

*Settings → MSP & RMM → RMM Agent Settings & Auto-Update Policy*:

- **Automatic updates**: an endpoint with an older agent is told to update when it reports. It checks the checksum of the new program before it replaces itself. Z9 checks GitHub about every 30 minutes, or immediately when you click *Check for updates now*.
- **Uninstall PIN** (Windows): asked for when someone uninstalls the agent on the computer. *Delete & Uninstall* in Z9 works without it. The computer keeps only a hash of the PIN, in a file that only administrators can read. Agents up to 6.0.1 kept it in the registry, where every user of the computer could read it: update them, and change a PIN that you also use elsewhere. A new agent has the PIN as soon as it first reports.
- **Tray icon and its menu** (Windows): title, colours, logo and links.
- **RMM tab**: whether the tab is shown.

## Where it is stored

Endpoints, tokens and customers are in `rmm_agents.json` in the data folder. Without that file the agents have to be enrolled again, so keep it in your backup.

## Server or workstation

Every endpoint has a role. On Windows it is the one you choose when you enroll it; Linux computers and Macs start as a workstation. To change it later: **RMM → the endpoint → Settings → Role**. This needs the right to manage agents.

*Find out from the system* looks once at the kind of computer and the name of its system, and then sets the role. A desktop or laptop computer counts as a workstation, whatever runs on it.

| Only a server can | See |
|---|---|
| Scan its network for devices | [Network probes](network-probes.md) |
| Keep the updates of its site | [Update cache for a site](update-cache.md) |
| Run decoy ports for Z9 | [Decoy ports](decoy-ports.md) |
| Allow Remote Desktop without asking a user, if it was enrolled for that | [Live sessions](live-sessions.md) |
| Have all its USB ports turned off | [USB Guard](usb-guard.md#turn-off-all-usb-ports) |

The role also decides which rules, onboarding automations and software policies apply when they are meant for servers or workstations only, and how the endpoint is counted on the [bill](msp-billing.md).

## Program files

- `modules/rmm/z9_rmm_enrollment.py`: How an endpoint proves itself: enrolment tokens, for one endpoint or many, and the sign-in of agents
- `modules/rmm/z9_rmm_enroll_routes.py`: The addresses that installers and new endpoints call
- `modules/rmm/z9_rmm_registration.py`: Registration of an endpoint: an agent trades its enrollment token for its own token and signing key
- `modules/rmm/z9_rmm_installers.py`: The scripts that install the agent on Linux, Windows and macOS, with the check of what they download
- `modules/rmm/z9_rmm_agent_updates.py`: New versions of the agent itself: the latest release on GitHub, the rules for updating, and how the tray icon looks
- `modules/rmm/z9_rmm_onboarding.py`: Rules for new endpoints: a script, updates or apps that run once after an endpoint is enrolled
