# Step-Up confirmation and passkeys

Ask for a fresh confirmation (your PIN or your password, Single Sign-On, or a hardware Passkey / YubiKey) before risky actions run, and choose which action groups require it.

## Where in the UI

- *Settings → Security & API → RMM Destructive-Task Step-Up Confirmation & Passkeys / SSO*: the methods, the actions, and the list of all passkeys
- The menu with your name, top right → *Sign-in & security → Passkeys and security keys*: administrators add their own

## What it does

- **Which PIN**: with an [account that has a PIN](accounts.md#your-pin), in a browser that knows you, Z9 asks for that one, and the log names you. Otherwise it asks for the password of your account. The method *PIN or password* below switches both. An [emergency code](break-glass.md) can't confirm anything.
- **Confirmation methods**: enable or disable PIN or password, Single Sign-On (SSO), and Hardware Passkey / YubiKey (WebAuthn). Z9 refuses to turn off the last working method so you cannot lock yourself out.
- **On your phone**: with a paired [Z9 Companion](android-companion.md), or a browser with your alerts, that may confirm for you, leave the field empty and approve on the phone within 2 minutes. If you also have a passkey or use Single Sign-On, Z9 takes that first.
- **Actions that require confirmation**: every group asks at first. An administrator can switch the question off for these:
  - *Remote scripts, schedules & software policies*: scripts and quick jobs, schedules and rules for new endpoints that run a script, installing and removing software, software policies, installing updates, the CIS check and *Fix now* of a golden template
  - *LAPS passwords, runbook secrets & Private CA*: showing and changing LAPS passwords, showing runbook secrets, everything that signs or moves the Private CA
  - *DNS pushes & live ACME certificates*
  - *Switch port changes & power-cycle*: changes of a port on the switch itself, also switching its PoE off and on
  - *Offsite backup restore*
- **Always asked**, whatever is switched off: Remote Desktop, the terminal, the file manager, configuration files, changes in the registry, changes to accounts on an endpoint, isolating an endpoint, USB rules, packet capture, restarts and Safe Mode, patch rings, quarantine, off-hours power schedules, storm watch, importing from a Git library, pairing a phone, linking servers, BitLocker and FileVault keys, bundles with settings or saved passwords, the standby copy, changes sent to a CMDB, and the settings on this card.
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

## Program files

- `modules/security/z9_stepup_policy.py`: What has to be confirmed, and the passkeys that can do it
- `modules/security/z9_webauthn.py`: Checks passkeys and security keys
- `modules/rmm/z9_rmm_step_up.py`: Step-up tokens: a short proof that somebody has just confirmed who they are, before a protected action
- `modules/rmm/z9_rmm_step_up_routes.py`: The addresses for confirming, and for the roles
- `modules/core/z9_sso.py`: Single sign-on through an OpenID Connect provider
