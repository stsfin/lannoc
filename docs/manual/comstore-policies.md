# ComStore software policies

Keep selected ComStore applications installed and up to date across every endpoint in a policy folder (or all endpoints in `root`).

## Where in the UI

- *Settings → MSP & RMM → Scorecard · Patch Policies · ComStore · Audit log* → **ComStore** tab → **Software Policies**

## What it does

- **Create / save a policy**: give the policy a name, choose a policy folder (or *All endpoints (root)*), tick one or more ComStore apps, choose whether to **Auto-install missing apps**, **Auto-update installed apps**, and **Run automatically every 6 hours**, and confirm with your PIN or password, a passkey or single sign-on.
- **Edit**: fills the form with a saved policy; *Save Policy* then changes it. A policy from before v5.34 only runs by itself after you tick **Run automatically every 6 hours** and save it.
- **Enforce Now**: dispatches install/upgrade commands immediately to matching online endpoints (Windows via `winget`, macOS via Homebrew, Linux via `apt`) after Step-Up confirmation.
- **Delete**: removes the policy after Step-Up confirmation and logs the change in the compliance audit chain.
- **Permissions**: requires the *Endpoint Updates* permission of the RMM role and a role that sees all customers (customer-scoped roles cannot edit global software policies).

## Where it is kept

| What | Where in the data folder |
|---|---|
| ComStore software policies and deployment history | `comstore_v29.json` |
| Audit trail of saves, runs, and deletions | `compliance_audit_chain.jsonl` |

## What is not supported

- Endpoints that have not yet sent a software inventory list are skipped by automatic enforcement until they report one.
- Automatic background enforcement runs every 6 hours only for policies where **Run automatically every 6 hours** is ticked. It sends the same app to the same endpoint at most once a week.

## Program files

- `modules/rmm/z9_comstore.py`: ComStore: a catalogue of apps, scripts and checks for endpoints, and policies that keep the apps installed
