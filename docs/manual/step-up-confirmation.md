# Step-Up confirmation and passkeys

Ask for a fresh confirmation (Admin PIN, Single Sign-On, or a hardware Passkey / YubiKey) before risky actions run, and choose which action groups require it.

## Where in the UI

- *Settings → Security → RMM Destructive-Task Step-Up Confirmation & Passkeys / SSO*

## What it does

- **Confirmation methods**: enable or disable Admin PIN, Single Sign-On (SSO), and Hardware Passkey / YubiKey (WebAuthn). Z9 refuses to turn off the last working method so you cannot lock yourself out.
- **Actions that require confirmation**: choose which action groups require a fresh confirmation:
  - *Remote scripts, schedules & software policies* (RMM scripts, script schedules, new-endpoint rules, ComStore installs/policies, patch auto-install/evaluate)
  - *LAPS passwords, runbook secrets & Private CA* (LAPS rotation/reveal, runbook secret reveal, Private CA root backup/restore)
  - *DNS pushes & live ACME certificates*
  - *Switch port changes & power-cycle*
  - *Offsite backup restore*
- **Always protected**: changing the Step-Up policy itself or registering/deleting passkeys always requires confirmation whenever at least one method is configured.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Allowed methods, per-action toggles, and registered passkeys | `security_stepup_v60.json` |
| Audit trail of policy and passkey changes | `rmm_audit.jsonl` |

## What is not supported

- Hardware passkeys / YubiKeys require HTTPS (or `localhost`) because browsers restrict WebAuthn to secure contexts.
