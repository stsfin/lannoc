# Password manager

Passwords of your own, and passwords that a team shares. Your browser encrypts and decrypts them: the Z9 server keeps only encrypted entries and never gets your master password.

**Nobody outside the project has checked the encryption yet.** Read [what is encrypted and what is not](#what-is-encrypted-and-what-is-not) before you decide to use it. An administrator can [turn the whole password manager off](#turn-it-off).

## Where it is in the UI

- **Your own passwords**: the menu with your name at the top right → *My passwords*.
- **Passwords of the team**: *Team passwords* in the sidebar. With the tabs in the top bar, open *Tools → Team passwords*.
- **Passwords of a device, server or service**: the card *Secrets & TLS certificates* on the page of a [CMDB](cmdb.md) or [ITAM](itam.md) item.

It needs **HTTPS** or **localhost**: browsers do not encrypt on pages that are opened over plain HTTP. See [HTTPS](https-and-tls-monitoring.md).

## First use

1. Open *My passwords* or *Team passwords* and choose a master password with at least 12 characters. It is not your password for Z9.
2. Save or print the **Recovery Key**. Z9 shows it once.

- **Everybody has a vault of their own.** There is no common password for the team: you open team folders with your own master password.
- **Forgotten the master password?** *Use Recovery Key…* sets a new one. Without the Recovery Key, nobody can open your own passwords again, also not an administrator. *Start over with an empty vault* deletes them. You see team folders again once somebody who manages them has opened Z9.
- **The vault locks** after 15 minutes without use, when you sign out, and when the page is loaded again.
- Somebody who is signed in with the [emergency code](break-glass.md) or an API token has no vault.

## The list

Folders and their passwords are in one list. Click a folder to open or close it, and a heading to sort. The search looks in all folders, in titles, usernames, addresses and notes.

The buttons in a row copy the username, the password and the one-time code, and open the website. A click on the row shows everything:

| Field | What it is for |
|---|---|
| Username, password | *Generate* makes a strong password |
| Authenticator key (OTP) | The key that a website shows when you turn on two-step sign-in, as text or as an `otpauth://` address. Z9 then shows the one-time code, like an authenticator app |
| Website / address | Where the password belongs |
| Notes | Anything else |
| Rotation due | From this day on, the entry is marked. The date is also in the [expiry calendar](https-and-tls-monitoring.md) |

- *Password changed* says when the password was last changed in Z9. Entries from before this was counted do not have it.
- Z9 keeps the last 20 versions of an entry. *History* shows them and brings one back.
- To move an entry, edit it and choose another folder.

## Team folders

**Who makes them**: administrators, and everybody they tick under *Who may make team folders*. A team leader can so make and share folders without being an administrator.

**Who may open them**: press the button with the people in the row of the folder, and choose for groups and for single people:

| Right | What it allows |
|---|---|
| *Use only (copy)* | See title, username and address, and copy the password and the one-time code |
| *Read & view* | Also show the password, the notes and older versions |
| *Read & edit* | Also add, change, move and delete entries |
| *Manage & share* | Also choose who may open the folder, change its key, and delete it |

- **The key comes later**: when you share a folder with somebody, Z9 has to give them its key, and only a browser can do that. People who have no vault yet, or join a group later, get the key as soon as somebody who manages the folder opens Z9 and unlocks their vault. Until then the folder says so.
- **Let at least two people manage a folder.** Z9 warns before you delete an account that alone manages a folder.
- **When somebody leaves**: take away their right with *Rotate folder encryption key* ticked. They could not open new entries then, but they may still know the old passwords. Change these too.
- **Administrators** see the names of all team folders, but no entries of a folder that nobody shared with them.

**Accounts for passwords only**: somebody who is only in the group *Passwords only* sees the folders shared with them, and nothing else of Z9. Together with the group *ITAM* they see these two and nothing else.

## Import

*Import* on the page *Team passwords*, or in *My passwords*, takes:

- any **CSV file** with headings in its first line, from Excel, Chrome, Edge, KeePass or another program, separated by commas, semicolons or tabs
- the **JSON export of Bitwarden**, without encryption

Your browser reads the file and encrypts it before it sends anything. Headings that Z9 knows are found by themselves. For others you choose which column holds what. What you leave out is added to the notes.

```csv
title;username;password;url;otp;notes
Mail server;admin;synthetic-1;https://mail.example.com;JBSWY3DPEHPK3PXP;Second floor
```

Delete the file afterwards: it has all passwords in clear.

## Certificates

*Certificates* keeps TLS certificates together with their private key, which your browser encrypts. They show beside the certificates that Z9 has found on the network or got itself, and in the [expiry calendar](https-and-tls-monitoring.md).

## One-time links

*One-time links* sends a secret to somebody without an account. Choose how long the link works (1 hour, 24 hours or 7 days) and how often it can be opened (1, 3 or 5 times). The key is in the part of the link after `#`, which browsers do not send to a server. Z9 deletes the secret after the last view. Whoever has the whole link can open it.

## Script tokens

*Script tokens* lets a script read chosen folders. It can change nothing. Z9 shows a token and a key once. `scripts/z9_pass_cli.py` needs Python and its package `cryptography`:

```bash
export Z9_VAULT_TOKEN="z9p_..."
export Z9_VAULT_KEY="z9pk_..."
python3 z9_pass_cli.py --url https://z9.example.com --list
python3 z9_pass_cli.py --url https://z9.example.com --title "Mail server" --field password
```

- The exit code is 0 when the entry was found, 1 when it was not found or the token was refused, and 2 for a wrong call.
- A token stops working when its folder gets a new key, and when the person who made it may not share the folder any more.
- The log has one line an hour for a script, not one for each call.

## What is encrypted and what is not

| | |
|---|---|
| **Encrypted in your browser** | Titles, usernames, passwords, authenticator keys, addresses and notes, older versions of them, and private keys of certificates |
| **Readable on the server** | Names of team folders and who may open them, the type of an entry, its CMDB item, its rotation date, certificates without their private key, the label of a one-time link, and who did what and when |

Entries use AES-256-GCM. Your keys are RSA-OAEP with 4096 bits and are protected by your master password with PBKDF2-SHA256 (600,000 rounds).

What this does **not** protect from:

- **Somebody who controls the Z9 server.** The server also delivers the page that encrypts. Whoever can change that page could make it send your master password. They could also hand out a wrong key when you share a folder. The encryption protects a stolen database or backup, not a server that was taken over.
- **People with *Use only (copy)*.** This right hides the password on the page, but their browser has it. Somebody who wants to can read it.
- **Gaps in the log.** The browser reports that a password was shown or copied. Somebody with technical knowledge can keep it from doing so.
- **The clipboard.** A copied password stays there until you copy something else.
- **A weak master password.** With a stolen database, it can be guessed offline.

## Turn it off

*Settings → Customization & Modules → Password manager*. Only an administrator can change it. The pages, the menu entry and the cards go away for everybody, the server refuses all its addresses, and one-time links and script tokens stop working. Nothing is deleted: when you turn it on again, everything is there. The profile *Home Lite* has it off. See [module switches](module-switches.md).

## Where the data is kept

In the database: the external one of [Business Mode](business-mode.md), or `data.db` in the data folder. Backups and the copy for a standby server have it too, encrypted as described above.

## Limits and what is not supported

- No browser extension, and no filling in of passwords on phones.
- Several entries cannot be selected at once.
- No export. A script token can read all entries of a folder.

## Program files

- `modules/security/z9_passwords.py`: The addresses of the password manager
- `modules/security/z9_passwords_store.py`: What is kept, the rights in a folder, and the log
- `modules/security/z9_passwords_vaults.py`: The vault of a person, the master password and the Recovery Key
- `modules/security/z9_passwords_folders.py`: Team folders, who may make and open them, and their keys
- `modules/security/z9_passwords_items.py`: Entries, their older versions, and the import
- `modules/security/z9_passwords_certs.py`: Certificates and their private keys
- `modules/security/z9_passwords_links.py`: One-time links
- `modules/security/z9_passwords_tokens.py`: Script tokens
- `modules/core/z9_register_rights.py`: What an account sees that has nothing but passwords
- `scripts/z9_pass_cli.py`: Reads entries in a script
