# Sign-in plan: accounts for everyone, without the Admin PIN

The Admin PIN is one secret for everybody. Two-factor sign-in does not protect it, and the log says only "Admin PIN". This plan replaces it with accounts and keeps a PIN only as a quick unlock of an account. What each part has to do is on the [roadmap](ROADMAP.md#core-platform); this page says in which order it is built.

Written 2026-12-28 for v5.41.0.

## Progress

| Batch | Status |
|---|---|
| 1 Accounts without Business Mode | ✅ Done (2026-12-28). |
| 2 Backups and the standby server | ✅ Done (2026-12-28). |
| 3 A PIN for each account, in browsers it knows | ✅ Done (2026-12-28). |
| 4 First setup with an account | ✅ Done (2026-12-29). |
| 5 Updating servers that have an Admin PIN | Open |
| 6 The way back in without a database | Open |
| 7 The Admin PIN goes | Waits until Z9 Companion is in production on Google Play (closed testing since December 2026), so that phones update by themselves at the same time. |

## Rules

- **After each batch everything works.** Until batch 7 the Admin PIN works beside the accounts, so nobody is locked out by a half-built step.
- **Batches 5 to 7 are one release.** They change how people sign in, so they ship together, not in pieces.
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
