# Accounts

Each person gets an account with a username, a password and, if you like, an email address. It works on every server, without Business Mode and without a database to set up.

## Where in the UI

*Settings → Business Mode → Users & Security Groups*

## The first account

**A new server** asks for it at the start: a username, a password and a PIN, with the setup token. It becomes the administrator. See [First setup](first-setup-and-tour.md#create-your-account).

**A server with an Admin PIN** (5.42.0 and older) gets its accounts with the update, see [below](#updating-a-server-that-has-an-admin-pin).

**More accounts**: open the card, type a username, a name, an email address and a password, tick the groups and press **Save**. Without *Administrators*, the account can look around but not change the settings.

## Signing in

- Type the username or the email address. Upper and lower case make no difference in the address.
- After several wrong passwords you have to wait. The username and the address of an account count together.
- Everybody changes their own name, picture and password, and turns on two-factor sign-in, in the menu with their name. See [the user menu](my-account.md).

## Your PIN

A short code for every day, in place of the password. The first administrator chooses it in the setup, everybody else in the menu with your name → *Sign-in & security → Your PIN*. It needs at least 6 characters.

- **Opens a locked page.** *Lock* in the menu with your name ends the session. The browser then asks only for the PIN, also after the session has run out by itself.
- **Confirms risky actions**, such as a restart or a remote session. Without a PIN, Z9 asks for your password. See [Step-Up confirmation](step-up-confirmation.md).
- **Works only in a browser that knows you**: one where you have signed in with your password, and with the second step if you use one. Anybody who sees your PIN can do nothing with it on another computer.

You sign in fully again after 5 wrong PINs, after 30 days, after a new password, and after *Sign Out* or *Sign out everywhere else*. A browser remembers one account: the one that signed in last. An administrator who ends your session under *Active Sessions* ends the PIN there too.

**With your phone, without a password**: type your username in a new browser and press *Sign in with your phone and PIN*. Tap the number that the page shows in [Z9 Companion](android-companion.md), then enter your PIN. It needs a paired phone and a PIN.

**In the *Mobile* tab of [Z9 Companion](android-companion.md)** the PIN alone is enough, because the paired phone is already there. Without a PIN, or after 5 wrong ones, it asks for your password. This is not for accounts with single sign-on.

**Forgotten the PIN?** Press *Sign in another way*, sign in with your password and set a new one.

## What an account may do

The groups decide it.

| Group | May |
|---|---|
| Administrators | everything |
| Network Engineers | change the map, switch devices on and off, run Ansible, read the audit log |
| Operators | see the map, switch devices on and off, read the audit log |
| Viewers | see the map |
| CMDB & ITAM | read and change the [CMDB](cmdb.md) and [ITAM](itam.md), and nothing else |
| ITAM | read and change ITAM, and nothing else, for example for finance |
| Passwords only | use the passwords of the team folders that were shared with it, and nothing else. See [password manager](password-manager.md#team-folders) |

You can change these groups and add your own. At least one active account has to stay an administrator.

### Who may use the CMDB and ITAM

Both pages are only for groups that have a permission for them. Network Engineers, Operators and Viewers have none, so a technician sees neither page until you allow it.

| Permission | For |
|---|---|
| `cmdb:read` | seeing the CMDB |
| `cmdb:write` | seeing and changing it |
| `itam:read` | seeing ITAM, with prices and licenses |
| `itam:write` | seeing and changing it |

- **In addition to the rest of Z9**: tick the permission in the group of the technicians, or put single people in *ITAM* or *CMDB & ITAM* as a second group.
- **Nothing but these pages**: put the person only in such a group. For a group of your own, untick `map:read`, which is ticked at first. Z9 then opens the page after the sign-in and shows nothing else, and the server refuses everything else. They keep their own profile, password, PIN, two-factor sign-in and language. They get no alerts and cannot pair a phone.
- Groups with `settings:write`, such as Administrators, always have all four.
- If the group also has a role in RMM, its people see what the role allows, too.
- [Limits of one account](#limits-of-one-account) count here as well.
- With [single sign-on](business-mode.md#single-sign-on), give the group the same name as the one at the sign-in service.

## Limits of one account

A group or role applies to everybody in it. For a single person, set a limit in the same form, *Users & Security Groups*:

- **Read-only**: the account sees what its groups and [role](rmm-customers-groups-roles.md#roles) allow, and changes nothing but its own profile, password, PIN and phones.
- **Customers and sites**: tick the customers the account may see, or only some of their sites. Nothing ticked means all customers.

A limit only takes away. If the role is limited to customers too, the account sees what both allow. A change counts at once, also for somebody who is signed in.

What an account with customers or sites sees and may do:

| | A whole customer | Only some sites |
|---|---|---|
| Endpoints, their scripts, updates and live sessions | Yes | Of these sites |
| Tickets | Yes | Those that name one of the sites |
| CMDB and ITAM, if a group allows them | Of this customer | Of these sites |
| Network probes | Yes | Of these sites |
| Reports, billing, contracts, runbooks, customer portal, TrueNAS | Of this customer | No |
| Changing the map, the settings, accounts, Ansible, the audit log | No, they reach every customer | No |

- **The map is not divided.** Whoever signs in on the page sees all of it, with every site. Z9 Companion shows only the devices of the account, see below.
- An account with a limit does not count as an administrator. One without a limit has to stay.
- Phones that were paired as an administrator's stop working when the account gets a limit.
- A site that is renamed has to be ticked again.
- Limits move with the account to Business Mode, into backups and to a standby server.

### Devices of the map on a phone

For an account with customers or sites, [Z9 Companion](android-companion.md#compare-with-the-map) shows only the devices that belong to them:

- The *Customer* in the panel of the device decides, and with single sites also its *Site*.
- A device without a customer belongs to the one that has its site. If two customers have a site of that name, nobody with a limit sees it: set the customer.
- A device with neither is not shown.

## Turning an account off

Untick *The account is on* and save. The account is signed out, and its paired phones and the browsers with its alerts are removed. When you turn it on again, they have to be connected again. Deleting an account does the same.

## With Business Mode

The accounts are in one place at a time.

- **Turning Business Mode on** moves them into its database, with their passwords, groups and email addresses. Everybody signs in again.
- An account with the same name that is already in the database stays as it is there. Z9 names those with another password after you save.
- **Turning Business Mode off** copies them back into the data folder. If the database does not answer, they stay there. Add an account for yourself right away then, before you sign out.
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

## Updating a server that has an Admin PIN

Up to 5.42.0 a server could have one Admin PIN for everybody. It is gone after the update.

**Only an Admin PIN until now**

1. Open Z9 in a browser. The page *Create your account* comes by itself.
2. Choose a username, a password and a PIN, and enter the Admin PIN once more. If it is forgotten, an [emergency code](break-glass.md) works in its place.
3. You are the administrator, and the Admin PIN is deleted.

Until you do this, nobody can sign in. The map, the agents, the alerts, API tokens and the API key go on working.

**Accounts beside the Admin PIN, or Business Mode**: the accounts stay. The Admin PIN works until an administrator signs in with an account, and is then deleted. Whoever has no PIN of their own is asked to choose one.

What else changes:

- **Scripts** that sign in with the Admin PIN need an [API token](api-tokens.md). They get the error `authMoveNeeded`.
- **Phones and browsers** that were connected with the Admin PIN go to the account that ends it, and still get alerts. Connect them again to confirm risky actions with them.

**Going back to the older version**: Z9 first writes the data folder to `backups/before-accounts-<time>.zip`. Pictures, logs, older backups and the database of Business Mode are not in it.

1. Stop Z9.
2. Unpack the ZIP into the data folder.
3. Delete `accounts.db` there if the ZIP has none.
4. Install the older version.

## Limits

- With single sign-on, the PIN opens a locked page only as long as a session lasts (24 hours, unless you changed it), so that an account that was closed there does not go on here. The sign-in with phone and PIN is not for these accounts.

- With RMM roles, an account has only the roles that its groups are given. The shared Admin PIN of older versions could take any role. If something is missing after the update, give the role to a group, see [Customers, groups and roles](rmm-customers-groups-roles.md).
- **Forgotten the password of the only administrator?** Sign in with an [emergency code](break-glass.md) and set a new one.
- The email address is only for signing in. Z9 sends nothing to it, and a forgotten password is set anew by an administrator.

## Program files

- `modules/core/business_mode.py`: Business Mode: accounts, security groups and sessions in a database, and saving the map without overwriting each other
- `modules/core/z9_my_account.py`: The user menu: who is signed in, their own name, picture and password, and the names and pictures of everybody for the pages that show who did something
- `modules/core/z9_account_pin.py`: The PIN of an account: a quick way to open a locked page and to confirm risky actions, never a password for everywhere
- `modules/core/z9_account_limits.py`: Limits of one account: some customers or sites only, or read-only
- `modules/core/z9_register_rights.py`: The permissions for the CMDB and ITAM, and accounts that have nothing else
- `modules/core/z9_totp.py`: Two-factor codes of an app
- `modules/core/z9_admin_pin_routes.py`: The first setup, the API key, and whether signing in is required
