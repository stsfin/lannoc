# Enrolling endpoints

*RMM → Deploy / Enroll Agent* makes the command that installs the agent on a computer and connects it to Z9.

## Making the command

1. Choose the system and the role (workstation or server).
2. Choose a customer, an asset group and a site if you use them. The new endpoint gets them at once.
3. Decide on **remote execution**. When it is off, the endpoint only reports. Scripts, updates, files, the web terminal and Remote Desktop need it on.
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

*Settings → RMM Agent Settings & Auto-Update Policy*:

- **Automatic updates**: an endpoint with an older agent is told to update when it reports. It checks the checksum of the new program before it replaces itself. Z9 checks GitHub every 6 hours, or immediately when you click *Check for updates now*.
- **Uninstall PIN** (Windows): asked for when someone uninstalls the agent on the computer. *Delete & Uninstall* in Z9 works without it.
- **Tray icon and its menu** (Windows): title, colours, logo and links.
- **RMM tab**: whether the tab is shown.

## Where it is stored

Endpoints, tokens and customers are in `rmm_agents.json` in the data folder. Without that file the agents have to be enrolled again, so keep it in your backup.
