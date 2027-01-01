# Local admin passwords (LAPS)

Z9 gives each RMM endpoint its own local administrator password, changes it on a schedule and keeps it encrypted on the server. It is in *Settings → Security & API*, on the card *CVE Vulnerability Radar, Built-In LAPS & Ed25519 Signing*, tab *Built-In LAPS*.

## Settings

| Setting | Values |
|---|---|
| Rotation (days) | 7 to 90, 14 at first |
| Win Account | the local account on Windows, `Administrator` at first. Windows names it in its own language, so check the name |
| Linux Account | the account on Linux and macOS, `root` at first |
| Auto-rotate | on at first |

The account must exist already: Z9 changes its password and does not create it.

## Rotating a password

- *Rotate* asks for a fresh confirmation (PIN or password, passkey or single sign-on) and sends the new password to the endpoint as a signed command.
- The new password replaces the old one on the server only after the endpoint has answered that the change worked. Until then the page says that it is waiting, and no second rotation can be started.
- Automatic rotation begins after the first *Rotate* on an endpoint. Z9 looks once an hour and changes the passwords that have expired, on endpoints that are online.

## When a rotation fails

- The old password stays valid, and the page says that the last rotation did not run.
- Z9 waits **a day** before the next automatic try. *Rotate* works at once, without the wait.
- If the endpoint got the command but never answered, the change may have been made. Z9 then keeps that password too.
- The usual reason is an account name that does not exist on the endpoint.

## Showing a password

- *Reveal* asks for a fresh confirmation, and each use is logged.
- It can show more than one password: a newer one that is not confirmed yet, and older ones that may still be valid, such as the one of an account you used before.
- The password of an endpoint that is no longer in the list can still be shown.

The role needs *Agent admin* for both buttons. A role limited to some customers sees only their endpoints, and cannot change the settings.

## Where it is kept

| What | Where in the data folder |
|---|---|
| Settings and encrypted passwords | `laps_escrow_v30.json` |
| The key that opens them | `laps_master.key` |

A backup needs both files. Without the key the passwords cannot be opened. The off-site backup holds the passwords, and the key only when it has a passphrase.

## What is not supported

- The standby copy does not hold the passwords.
- Domain accounts: only accounts of the computer itself.
- On a Mac the new password stands on a command line for a moment, where other users of that Mac could see it.
- It has been tested with synthetic endpoints, not on real computers.

## Program files

- `modules/security/z9_laps.py`: Local admin passwords (LAPS): sets a new one on an endpoint, keeps it encrypted, and shows it after a fresh confirmation
- `modules/rmm/z9_rmm_signing.py`: Signs the commands to the agents
