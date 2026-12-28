# Step-Up confirmation and passkeys

Ask for a fresh confirmation (your PIN, the Admin PIN or your password, Single Sign-On, or a hardware Passkey / YubiKey) before risky actions run, and choose which action groups require it.

## Where in the UI

- *Settings → Security → RMM Destructive-Task Step-Up Confirmation & Passkeys / SSO*: the methods, the actions, and the list of all passkeys
- The menu with your name, top right → *Sign-in & security → Passkeys and security keys*: add your own

## What it does

- **Which PIN**: with an [account that has a PIN](accounts.md#your-pin), in a browser that knows you, Z9 asks for that one, and the log names you. Otherwise it asks for the Admin PIN, and on a server without one for the password of your account. The method *PIN or password* below switches all three.
- **Confirmation methods**: enable or disable PIN or password, Single Sign-On (SSO), and Hardware Passkey / YubiKey (WebAuthn). Z9 refuses to turn off the last working method so you cannot lock yourself out.
- **Actions that require confirmation**: every group asks at first. An administrator can switch the question off for these:
  - *Remote scripts, schedules & software policies*: scripts and quick jobs, schedules and rules for new endpoints that run a script, installing and removing software, software policies, installing updates, the CIS check and *Fix now* of a golden template
  - *LAPS passwords, runbook secrets & Private CA*: showing and changing LAPS passwords, showing runbook secrets, everything that signs or moves the Private CA
  - *DNS pushes & live ACME certificates*
  - *Switch port changes & power-cycle*: changes of a port on the switch itself, also switching its PoE off and on
  - *Offsite backup restore*
- **Always asked**, whatever is switched off: Remote Desktop, the terminal, the file manager, configuration files, the registry, accounts, isolating an endpoint, USB rules, packet capture, restarts and Safe Mode, BitLocker and FileVault keys, bundles, the standby copy, changes sent to a CMDB, and the settings on this card.
- After one confirmation Z9 does not ask again for 5 minutes. A restart from the page of an endpoint asks each time.

## What to know

- With a group switched off, anyone who gets hold of an open administrator session can run those actions without a PIN.
- Switching a smart plug off and on asks for no fresh confirmation, only whether you are sure.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Allowed methods, per-action toggles, and registered passkeys | `security_stepup_v60.json` |
| Audit trail of policy and passkey changes | `rmm_audit.jsonl` |

## What is not supported

- Hardware passkeys / YubiKeys require HTTPS (or `localhost`) because browsers restrict WebAuthn to secure contexts.
