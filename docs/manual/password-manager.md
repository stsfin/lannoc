# Password Manager

A zero-knowledge password vault built into Z9 Control Center for personal, team and customer credentials, with fine-grained per-user and per-group folder rights, version history, access logging, import, and one-time encrypted share links.

## Where in the UI

- **Passwords** in the left sidebar (*Vault*, *Certificates*, *One-time links*, *Script tokens*, *Import*, *Audit log*).
- **CMDB / ITAM item pages** → *Secrets & TLS certificates* card.
- Recipients open one-time links at `/secret-share.html?id=<id>#<key>` without needing a Z9 account.

## Requirement: HTTPS or localhost

All encryption and decryption happen inside your browser using native WebCrypto (`AES-256-GCM`, `PBKDF2-SHA256` with 600,000 iterations, and `RSA-OAEP-256`). Browsers disable `window.crypto.subtle` over plain HTTP on a network, so Z9 requires **HTTPS** or **localhost** to open the vault or decrypt one-time share links. On plain LAN HTTP, the page shows a notice with a link to *Settings → HTTPS / TLS*.

## What it does today

- **Personal vault & Recovery Key**: On first use, you choose a master password (at least 12 characters). Your browser generates an RSA-OAEP-256 keypair and a random 256-bit personal folder key, wraps both with your master password, and also wraps a copy with a one-time printable **Recovery Key**. The server never sees your master password, Recovery Key, private key or plaintext entries. If you forget your master password, use the Recovery Key to set a new master password without losing your vault or shared folders.
- **Personal & shared folders with fine-grained rights**:
  - Your **Personal** folder is private to you — not even a Z9 administrator can read or delete it.
  - **Shared folders** each have their own random AES-256-GCM folder key wrapped separately for each recipient's public key. Folder managers can grant rights **per user group** and **per individual user**:
    - *Use only (copy)* (`use`): copy the secret without revealing it by default.
    - *Read & view* (`read`): reveal fields, view notes and inspect version history.
    - *Read & edit* (`write`): add, edit, delete and restore entries.
    - *Manage & share* (`share`): change per-user and per-group rights, sync keys for newly initialized group members, delete the folder, or **rotate the folder key** and re-encrypt all entries when removing someone.
- **Version history & audit log**: Every edit saves the previous encrypted version (up to 20 per entry) so authorized users can view or restore older versions. Revealing, copying, creating, editing, deleting, sharing and key rotations are recorded in the vault audit log.
- **Password generator & client-side import**: Generate strong passwords using `crypto.getRandomValues`, or import Bitwarden (JSON/CSV), Chrome/Edge CSV, or KeePass CSV directly in your browser — every entry is encrypted before upload.
- **One-time encrypted share links**: Encrypt a secret in your browser, set an expiry (1 hour, 24 hours, 7 days) and view limit (1, 3 or 5 views), and copy the generated link. The decryption key lives only in the `#` fragment of the URL and is never sent to the Z9 server. Once the last view is claimed, expired or revoked, the server wipes the ciphertext.
- **CMDB & ITAM item secrets**: Link passwords, API keys and license keys directly to any CMDB or ITAM item. Each secret still lives in a vault folder with its own fine-grained per-user and per-group rights, version history, access audit log and optional rotation due date — so viewing a CMDB item never exposes its secrets to people without folder rights.
- **SSL/TLS certificates**: Store public certificate PEMs, intermediate chains, expiry dates and browser-encrypted private keys linked to CMDB items, devices and services under *Passwords → Certificates* and on CMDB item pages. Certificates that Z9 already watches on the network or via Let's Encrypt appear alongside them, and expiring certificates and overdue secret rotation dates feed into Z9's expiry calendar.
- **Password-only accounts**: Add a user exclusively to the *Passwords only* security group (`passwords:use`) so they can unlock and use the passwords of their granted folders, without being able to change any entry or see the rest of Z9 (map, RMM, CMDB, tickets or settings).
- **Scoped script tokens & CLI**: Under *Passwords → Script tokens*, a folder manager can create a read-only token (`z9p_...`) limited to chosen folders. The browser wraps only those folders' keys with a one-time `Z9_VAULT_KEY` (`z9pk_...`) that never touches the server, and `scripts/z9_pass_cli.py` fetches and decrypts entries locally for scripts and CI jobs.

## Where data is stored

All encrypted vault records (`keys`, `folders`, `items`, `certs`, `tokens`, `history`, `shares`, `audit`) are stored directly in the SQL database (`z9_records` table under the `passwords` document) — in Business Mode's PostgreSQL, MySQL / MariaDB or SQL Server database when enabled, or in `data.db` (SQLite) in the data folder otherwise. They are included automatically in Z9 backups and standby copies, always in encrypted form.

## Not yet included

- Browser extension and Android Companion autofill.
- Independent third-party cryptography review (recommended before relying on the vault for high-assurance production secrets).
