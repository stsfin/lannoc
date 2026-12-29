# Sign-in plan: accounts for everyone, without the Admin PIN

The Admin PIN is one secret for everybody. Two-factor sign-in does not protect it, and the log says only "Admin PIN". This plan replaces it with accounts and keeps a PIN only as a quick unlock of an account. This page says in which order it was built. What still has to be tried on real servers is on the [roadmap](ROADMAP.md#tests-on-other-devices-and-live-services).

Written 2026-12-28 for v5.41.0.

## Progress

| Batch | Status |
|---|---|
| 1 Accounts without Business Mode | ✅ Done (2026-12-28). |
| 2 Backups and the standby server | ✅ Done (2026-12-28). |
| 3 A PIN for each account, in browsers it knows | ✅ Done (2026-12-28). |
| 4 First setup with an account | ✅ Done (2026-12-29). |
| 5 Updating servers that have an Admin PIN | ✅ Done (2026-12-29), active since batch 7. |
| 6 The way back in without a database | ✅ Done (2026-12-29). |
| 7 The Admin PIN goes | ✅ Done (2026-12-29). Z9 Companion is updated with the release. |

## Rules

- **After each batch everything works.** Until batch 7 the Admin PIN works beside the accounts, so nobody is locked out by a half-built step.
- **Batches 5 to 7 are one release.** They change how people sign in, so they ship together, not in pieces. All three are on `dev` now, so the next release has them.
- **Nobody is locked out.** Each batch has a test for the way back in: a forgotten password, a lost phone, a database that is down.

## Batches

1. **Accounts without Business Mode.** `accounts.db` in the data folder, an email address to sign in with, and the move when Business Mode goes on or off. [Manual](manual/accounts.md).
2. **Backups and the standby server.** The cloud backup and the copy for a standby contain only JSON files, so both lacked `accounts.db`. Without the PIN nobody could sign in after a restore.
3. **A PIN for each account.** It opens a locked page and confirms risky actions, only in a browser where the account has signed in fully. After 5 wrong PINs, 30 days, a new password or a sign-out everywhere, the full sign-in is needed again. Also the sign-in with the paired phone and the PIN. [Manual](manual/accounts.md#your-pin).
4. **First setup with an account.** The setup token makes the first administrator, on the setup page, in Docker and in the Windows program.
5. **Updating.** The old PIN works once more, to make the first account. The data folder is backed up first. Also an update that stops halfway.
6. **The way back in.** The emergency code opens the settings of the database when it does not answer.
7. **The Admin PIN goes**, from the server (about 40 places), the pages, the phone page, the companion app, the manual and all 31 languages. Scripts that sign in with the PIN need an API token.

## Results

### Batch 1 (2026-12-28)

- Every function about accounts now asks one place where they are (`_open_accounts` in `business_mode.py`), and every feature asks `accounts_on` instead of whether Business Mode is on: the sign-in window, 2FA, the paired phone, push messages and the phone page.
- The accounts are moved, not copied, when Business Mode goes on. Otherwise an old password would work again when it is turned off.
- **Found and fixed**: with *Require Login* on, the phone page could not find out that accounts exist, and always offered the PIN first. Its single sign-on button never named Google or Microsoft.

### Batch 2 (2026-12-28)

- The accounts are in the cloud ZIP, in the encrypted offsite backup and in the copy for a standby. A backup without a passphrase leaves them out, like the keys.
- Nobody on the standby is signed out by a copy, unless their password changed or their account is off or gone.
- A standby with an older version goes on taking the copies; it ignores the accounts.
- Not tried between two real servers.

### Batch 3 (2026-12-28)

- The PIN is in `z9_account_pin.py`. A known browser has a cookie that no script can read, with a random secret; the server keeps only its hash.
- Two rules that were not in the plan: a browser knows only the account that signed in last, and with single sign-on the PIN opens a page only as long as a session lasts.
- Until batch 7, whoever has no PIN of their own confirms with the Admin PIN as before.
- **For batch 7**: `step_up_available` in `serve_map.py` and the method *Admin PIN* on the Step-Up card still look at the Admin PIN only.
- **Found and fixed**: no entry of the user menu did anything when it was clicked, since v5.41.0. `tests/test_script_order.py` now finds scripts that take an object before it exists.
- Not tried with a real phone.

### Batch 4 (2026-12-29)

- A new server has no Admin PIN at all, so it already is what batch 7 makes of the others. `_setup_required` in `serve_map.py` asks whether anybody can sign in, by PIN or as an administrator, and no longer only for the PIN.
- **Closed before it could open**: reports, the API key, the open ports of a device and Step-Up asked "is there an Admin PIN?" and let everybody through when there was none. They now ask who is signed in.
- Without a PIN of their own, people confirm with their password. An emergency code confirms nothing: it is for setting a new password.
- Accounts that cannot be read count as set up, so a broken file does not open the setup again.
- `/api/auth/setup` still takes `newPin` in place of an account, for scripts and for the tests of servers with a PIN. **For batch 7**: remove it.
- **For batch 7**: about 50 texts in each language still name the Admin PIN.
- Not tried in a real Docker container or with the installed Windows program.

### Batch 5 (2026-12-29)

- **Only an Admin PIN**: it signs in no more. The setup page asks for it once, in place of the setup token, and makes the first account. Then the PIN and all its sessions are gone, also in the settings of the client networks that are not open.
- **Business Mode, or accounts beside the PIN**: the PIN works until an administrator signs in with an account. A move that stopped after the account was made ends in the same way, so nothing has to be repaired by hand.
- **Forgotten PIN**: an emergency code from the server works on the setup page in its place.
- **The backup comes first**: `backups/before-accounts-<time>.zip` in the data folder, with all its files and those of the client networks. Sessions, one-time codes, logs, pictures and older backups are left out, and so is a Business Mode database. When it cannot be written, nothing changes.
- Whoever has no PIN of their own is asked once in each browser window to choose one.
- **Found and fixed**: the sign-in window offered the Admin PIN also on servers that have none (batch 4).
- Tested with synthetic servers: from a PIN, from accounts and a PIN, only viewers, a full disk, and a stop at both places. Not tried with a real server of a released version, or with PostgreSQL, MySQL or SQL Server.
- **For batch 7**: set `ACTIVE` to `True`, and bring this into the manual (`accounts.md`, `first-setup-and-tour.md`, `break-glass.md`) and the changelog:
  - After the update, open Z9 in a browser. It asks for a username, a password, a PIN and once more for the Admin PIN. Map, agents, alerts and API keys go on working until then.
  - A script that signs in with the PIN gets the error `authMoveNeeded` and needs an [API token](manual/public-api.md).
  - To go back to the older version: stop Z9, unpack `backups/before-accounts-<time>.zip` into the data folder, delete `accounts.db` if the ZIP has none, and install the older version.

### Batch 6 (2026-12-29)

- An emergency code could already change the settings of the database, but nobody was told: the sign-in said only "a server problem", and the code opened the map. Now the sign-in names the database and the code, and the code opens the settings of the database.
- This is active now, not only from batch 7 on, because servers from batch 4 have no Admin PIN.
- After Business Mode is turned off without its database there are no accounts. The emergency session can add one. After a restart the setup token is asked for again, so nobody is locked out and nobody else gets in.
- Tested with an address where nothing answers. With one that never replies, each request takes up to 8 seconds. Not tried with a real PostgreSQL, MySQL or SQL Server that is switched off.

### Batch 7 (2026-12-29)

- `POST /api/auth/set-pin` and `newPin` in the first setup are gone, and so is every place where the Admin PIN could be set or changed. `ACTIVE` is gone too: the move of batch 5 always runs.
- What is left of the Admin PIN is only for a server that is being updated: the sign-in until an administrator has an account, and eight texts in each language. They can go when nobody updates from 5.42.0 or older any more.
- Phones, browsers and passkeys of the Admin PIN go to the account that ends it. They must be connected again to confirm, because nobody knows whose they were.
- The log says who it was. An emergency code is named *Emergency code*.
- **Found and fixed**: setting up two-factor sign-in with an emergency code changed the account *admin* without saying so. It is refused now.
- Tried in a browser with synthetic servers: only a PIN, accounts and a PIN, a new server, a database that is down, and an emergency code. Not tried with a real server or a real phone.
- **Z9 Companion** has no text about the Admin PIN. Its update goes with the release.
