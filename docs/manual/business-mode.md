# Business Mode

Business Mode keeps the map and the accounts in an SQL database, so several people can work at the same time. It is for teams: one person at home does not need it. [Accounts](accounts.md) work without it too.

On Windows, install Z9 as a [server](windows-server.md), so that the others can open it. For a team or a company we strongly recommend that server installer from GitHub, which can run as a service, or [Docker](https://github.com/stsfin/lannoc#docker-recommended-on-linux). The [Microsoft Store version](microsoft-store.md#start-with-windows-and-other-computers) can answer other computers too, but only while somebody is signed in to Windows. Z9 says so where you turn Business Mode on.

## Turn it on

The order matters. Z9 refuses to turn Business Mode on before someone can sign in.

1. Open *Settings → Business Mode* and choose the database: PostgreSQL, MySQL / MariaDB, SQL Server, or the bundled SQLite. SQLite needs no server, but works only on one machine.
2. Type the address of the database and press **Test**. The bundled SQLite needs neither.
3. Press **Init Schema & Migrate**. Z9 makes its tables, copies the map and copies your [accounts](accounts.md). If none of them is an administrator, it makes the account `admin` and shows its password, only once.
4. Tick **Enable Business Mode** and press **Save**.
5. Sign in with your account, or as `admin`, and set your own password in *Users & Security Groups*.

### Encryption

Choose it next to the address, in the setup window or in *Settings*. For PostgreSQL and MySQL / MariaDB:

- *Encrypted* (`require`): only an encrypted connection.
- *Encrypted (check certificate)* (`verify-full`): also checks the certificate of the server. Use this when the database is on another network.
- *Never encrypted* (`disable`): MySQL 8 may then refuse the sign-in.
- *Automatic*: Z9 encrypts the connection to MySQL 8, because the server asks for it, and leaves the others unencrypted.

The words in brackets are for the address: `?sslmode=verify-full` at its end does the same, and the choice follows it.

The connection to SQL Server is always encrypted. *Encrypted (check certificate)*, or `?trustServerCertificate=false` in the address, checks the certificate of the server too.

### SQL Server

- Z9 on Windows needs nothing extra.
- The Docker image has the driver.
- The `.deb` and `.rpm` packages install the driver `python3-pymssql` when the system offers it. If it is missing, install it with `sudo apt install python3-pymssql` and start Z9 again.
- Turn on TCP/IP for the server in *SQL Server Configuration Manager*. SQL Server Express has it off at first.
- Create the database yourself first. Z9 makes only the tables.

## Accounts

How to add them and what the groups may do is on [the page about accounts](accounts.md).

- Everybody changes their own name, picture and password in the menu with their name. See [the user menu](my-account.md).
- The pencil opens an account in the form. An empty password field keeps the old password.
- Groups decide what an account may do. Tick at least one.
- A new password, or turning an account off, signs it out on every other device.
- At least one active account must be able to manage users and settings, so Z9 refuses to delete the last one, turn it off or take its groups away.

### Two-factor sign-in (2FA)

2FA protects an account, with or without Business Mode.

1. Sign in with your account and open the menu with your name, top right → *Sign-in & security*.
2. Press **Generate 2FA Secret** and type the secret into an authenticator app.
3. Type the code of the app and press **Verify & Enable**.

- Each code works once. If one is refused as used, wait for the next.
- Turning 2FA off, or making a new secret, needs a current code.
- **Lost phone**: an administrator turns 2FA off for you in *Users & Security Groups*.

### Single sign-on

People can sign in with Google, Entra ID, Authentik, Authelia, Keycloak or another OpenID Connect service. It needs Business Mode.

- **Google**: enter *Allowed domain*. Anybody can have a Google account, so without a domain Z9 lets in only people who have an account here already, or whose address is in the list of administrators or engineers.
- **Unchecked email address**: Z9 refuses it when rights, the allowed domain or the username depend on the address. Mark the address as verified in the sign-in service, or give the rights through groups.
- **Groups** are read at every sign-in. If the service no longer makes the last administrator one, Z9 refuses that sign-in and changes nothing.
- **CMDB and ITAM**: a security group in Z9 that gives only [these permissions](accounts.md#who-may-use-the-cmdb-and-itam) also takes the people of the group with the same name at the service. Name it *Finance*, for example, if the group is called that there. Whoever has no other group is then not put in *Viewers*.
- **An account belongs to one person at the service**: Z9 stores the ID that the service gives for the person. A new username at the service does not matter, and somebody else with the same name is refused.
- **Local accounts**, also the built-in `admin`, cannot use single sign-on. An account that signed in this way before the update keeps working.
- **Another sign-in service**: the IDs change with it. Delete the old single sign-on accounts, and they are made again at the next sign-in.
- **Step-up** (confirming a sensitive action) needs the time of the sign-in (`auth_time`) from the service. If the service leaves it out, use a passkey.
- **New address of the service**: type the client secret again.

### If the database is down

The map opens from the file on the server, but the CMDB cannot be read or changed until the database answers.

Nobody can sign in with an account then, and the sign-in page says so. When the database answers again, everything works as before. If its address has changed, or it is gone for good:

1. Make an [emergency code](break-glass.md) on the server and enter it on the sign-in page. Z9 opens the settings of the database.
2. Type the new address and press **Save**. Z9 takes it only when the database answers and has an administrator.
3. Without a database, untick **Enable Business Mode** and press **Save**. The accounts could not be copied, so add one for yourself in *Users & Security Groups* before you sign out, with the group *Administrators*.

If you signed out without an account and Z9 was started again, it asks for a new account with the [setup token](first-setup-and-tour.md#create-your-account).

## The map

- If someone else saved the map after you opened it, Z9 does not overwrite their work. It asks you to load the page again.
- Scans and device syncs do not get in the way of people who are editing. If someone saves the map during a scan, that scan's changes are dropped, and the next scan makes them again.
- A restored backup replaces the map for everyone.
- If the database does not answer, Z9 uses the map file on the server.

## Where the data is

Accounts, groups, sessions, the audit log, the map and what you write in the [CMDB](cmdb.md#where-the-data-is-kept) and [ITAM](itam.md) are in the database, so back up the database too. The bundled SQLite is the file `business.db` in the data folder. The address of the database is in `settings.json` under `businessMode`.

## Who sees what

| | Needs |
|---|---|
| Accounts and sessions | `users:manage`, or an administrator |
| Audit log | `audit:read`, or an administrator |
| Address of the database | an administrator |

## Program files

- `modules/core/business_mode.py`: Business Mode: accounts, security groups and sessions in a database, and saving the map without overwriting each other
- `modules/core/z9_client_networks.py`: Client networks: each has its own map and settings file, and the server works with those of one of them
- `modules/core/z9_data_store.py`: The records of the CMDB in the database, and taking them along to another one
- `modules/core/sqlite_client.py`: The built-in SQLite database of Business Mode
- `modules/core/pg_client.py`: PostgreSQL as the database of Business Mode
- `modules/core/mysql_client.py`: MySQL or MariaDB as the database of Business Mode
- `modules/core/mssql_client.py`: Microsoft SQL Server as the database of Business Mode
- `modules/core/z9_windows_network.py`: Whether Windows keeps other computers away from Z9, because it takes the network for a public one
