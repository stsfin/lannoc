# Accounts

Each person gets an account with a username, a password and, if you like, an email address. It works on every server, without Business Mode and without a database to set up.

## Where in the UI

*Settings → Business Mode → Users & Security Groups*

## Add the first account

1. Sign in with the Admin PIN and open the card.
2. Type a username, your name, your email address and a password.
3. Tick **Administrators**. Otherwise you could look around with this account but not change the settings.
4. Press **Save**. From now on the sign-in window asks for a username and a password. The Admin PIN is a link below them.

## Signing in

- Type the username or the email address. Upper and lower case make no difference in the address.
- After several wrong passwords you have to wait. The username and the address of an account count together.
- Everybody changes their own name, picture and password, and turns on two-factor sign-in, in the menu with their name. See [the user menu](my-account.md).

## What an account may do

The groups decide it.

| Group | May |
|---|---|
| Administrators | everything |
| Network Engineers | change the map, switch devices on and off, run Ansible, read the audit log |
| Operators | see the map, switch devices on and off, read the audit log |
| Viewers | see the map |

You can change these groups and add your own. At least one active account has to stay an administrator.

## With Business Mode

The accounts are in one place at a time.

- **Turning Business Mode on** moves them into its database, with their passwords, groups and email addresses. Everybody signs in again.
- An account with the same name that is already in the database stays as it is there. Z9 names those with another password after you save.
- **Turning Business Mode off** copies them back into the data folder. If the database does not answer, they stay there. Sign in with the Admin PIN then and add the accounts again.
- The database keeps its copy. If you turn Business Mode on again later, check the list: an account you deleted in the meantime may be back.

Single sign-on with Google, Entra ID and others needs [Business Mode](business-mode.md).

## Where it is kept

`accounts.db` in the data folder, with the passwords as salted hashes. With Business Mode it is the database instead. The secrets for two-factor sign-in are in `settings.json`.

## Backups and the standby server

- **Cloud backup (ZIP)**: contains `accounts.db`. To restore, stop Z9, put the file into the data folder and start Z9.
- **Encrypted offsite backup**: contains the accounts when it has a passphrase. They come back when you tick the settings in the restore.
- **Standby server**: each copy makes the accounts there the same as on the main server, with passwords, groups and two-factor sign-in. An account you add only on the standby disappears with the next copy. If the main server has no administrator account, the standby keeps its own accounts.
- With Business Mode the accounts are in its database, so back up the database.

## Limits

- The Admin PIN still works beside the accounts, and two-factor sign-in does not protect it. Give the PIN to nobody who has an account.
- The email address is only for signing in. Z9 sends nothing to it, and a forgotten password is set anew by an administrator.
