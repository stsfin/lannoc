# Accounts

Each person gets an account with a username, a password and, if you like, an email address. It works on every server, without Business Mode and without a database to set up.

## Where in the UI

*Settings → Business Mode → Users & Security Groups*

## The first account

**A new server** asks for it at the start: a username, a password and a PIN, with the setup token. It becomes the administrator. See [First setup](first-setup-and-tour.md#create-your-account).

**A server that was set up with an Admin PIN** (before the version after 5.42.0) goes on with it. Add the first account by hand:

1. Sign in with the Admin PIN and open the card.
2. Type a username, your name, your email address and a password.
3. Tick **Administrators**. Otherwise you could look around with this account but not change the settings.
4. Press **Save**. From now on the sign-in window asks for a username and a password. The Admin PIN is a link below them.

## Signing in

- Type the username or the email address. Upper and lower case make no difference in the address.
- After several wrong passwords you have to wait. The username and the address of an account count together.
- Everybody changes their own name, picture and password, and turns on two-factor sign-in, in the menu with their name. See [the user menu](my-account.md).

## Your PIN

A short code for every day, in place of the password. The first administrator chooses it in the setup, everybody else in the menu with your name → *Sign-in & security → Your PIN*. It needs at least 6 characters.

- **Opens a locked page.** *Lock* in the menu with your name ends the session. The browser then asks only for the PIN, also after the session has run out by itself.
- **Confirms risky actions**, such as a restart or a remote session. Without a PIN, Z9 asks for the Admin PIN, or for your password on a server that has none. See [Step-Up confirmation](step-up-confirmation.md).
- **Works only in a browser that knows you**: one where you have signed in with your password, and with the second step if you use one. Anybody who sees your PIN can do nothing with it on another computer.

You sign in fully again after 5 wrong PINs, after 30 days, after a new password, and after *Sign Out* or *Sign out everywhere else*. A browser remembers one account: the one that signed in last. An administrator who ends your session under *Active Sessions* ends the PIN there too.

**With your phone, without a password**: type your username in a new browser and press *Sign in with your phone and PIN*. Tap the number that the page shows in [Z9 Companion](android-companion.md), then enter your PIN. It needs a paired phone and a PIN.

**Forgotten the PIN?** Press *Sign in another way*, sign in with your password and set a new one.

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
- **Turning Business Mode off** copies them back into the data folder. If the database does not answer, they stay there. Add an account for yourself right away then, before you sign out. On a server with an Admin PIN you can also do it later.
- The database keeps its copy. If you turn Business Mode on again later, check the list: an account you deleted in the meantime may be back.

Single sign-on with Google, Entra ID and others needs [Business Mode](business-mode.md).

## Where it is kept

`accounts.db` in the data folder, with the passwords as salted hashes. With Business Mode it is the database instead. The secrets for two-factor sign-in are in `settings.json`.

The PINs are in `account_pins.json`, as salted hashes, with the browsers that know each account. No backup and no standby server gets this file: a PIN is short, so its hash would be found out quickly. After a restore, everybody sets a new PIN.

## Backups and the standby server

- **Cloud backup (ZIP)**: contains `accounts.db`. To restore, stop Z9, put the file into the data folder and start Z9.
- **Encrypted offsite backup**: contains the accounts when it has a passphrase. They come back when you tick the settings in the restore.
- **Standby server**: each copy makes the accounts there the same as on the main server, with passwords, groups and two-factor sign-in. An account you add only on the standby disappears with the next copy. If the main server has no administrator account, the standby keeps its own accounts.
- With Business Mode the accounts are in its database, so back up the database.

## Limits

- With single sign-on, the PIN opens a locked page only as long as a session lasts (24 hours, unless you changed it), so that an account that was closed there does not go on here. The sign-in with phone and PIN is not for these accounts.

- On a server that was set up with an Admin PIN, the PIN still works beside the accounts, and two-factor sign-in does not protect it. Give the PIN to nobody who has an account. A server that was set up with an account has no Admin PIN and cannot get one.
- **Forgotten the password of the only administrator?** Sign in with an [emergency code](break-glass.md) and set a new one.
- The email address is only for signing in. Z9 sends nothing to it, and a forgotten password is set anew by an administrator.
