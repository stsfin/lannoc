# SSH Keys, Remote Console, Wake-on-LAN & Secret References

Manage Ed25519 SSH keys on the server, run quick Bash or PowerShell scripts, wake devices individually or in dependency boot sequences, and reference secrets from environment variables, HashiCorp Vault, Bitwarden, or 1Password.

## Where it is in the UI

- *Automation → SSH Key Vault* — generate, import, copy `.pub`, or delete SSH keys (plus guide for read-only Docker mounts).
- *Automation → Quick Remote Console* — run ad-hoc Bash/PowerShell commands over SSH or local PowerShell, and save reusable scripts.
- *Automation → WoL & Boot Sequences* — send instant Wake-on-LAN packets, build dependency boot sequences, and manage **Scheduled Wake-on-LAN & Power Groups**.
- *Settings → Security & API → External Secrets Bridge* — configure and test `${ENV:...}`, `${VAULT:...}`, `${BW:...}`, and `${OP:...}` secret references.

## What it does

- **SSH Key Vault**:
  - Generates Ed25519 keypairs via `ssh-keygen` with `0600` file permissions (and strict `icacls` permissions on Windows).
  - Imports existing unencrypted PEM/OpenSSH private keys and derives the public key automatically.
  - Auto-discovers manually placed or read-only mounted files in `ssh_keys/` matching `*.key`, `*.pem`, or `id_*` (marked read-only; cannot be deleted from the UI).
  - Private keys never leave the server; the API returns metadata and public keys only.
- **Quick Remote Console**:
  - Runs scripts in 3 modes: `bash_ssh` (stdin to `bash -s`), `powershell_ssh` (base64 UTF-8 payload over stdin to avoid Windows' 8,191-character command-line limit), and `powershell_local` (`pwsh`/`powershell` on the Z9 host).
  - Uses `BatchMode=yes`, `ConnectTimeout=6`, and Z9's known-host verification (`ssh_host_keys.options()`). Timeout defaults to 180 s (configurable 3–3,600 s).
  - Includes 5 quick presets and saved script CRUD (non-admins see script names only; contents, hosts, and users are redacted).
- **Wake-on-LAN, Boot Sequences & Power Groups**:
  - **Instant WoL**: sends a UDP magic packet (`SO_BROADCAST=1`) to `255.255.255.255:9` (or a configured broadcast address).
  - **Dependency Boot Sequences**: ordered steps (`label`, `mac`, `waitIp`, `waitPort`, `waitSec` 10–300 s). Sends WoL for a step, then polls TCP/ping every 3 s until the host answers before starting the next step; stops if a step times out.
  - **Scheduled WoL & Power Groups**: group MACs or topology nodes and wake them on demand or on a weekday/time schedule (evaluated by the background loop with a 10-minute late tolerance).
- **External Secrets Bridge**:
  - Resolves `${ENV:NAME}` (enabled by default, optional prefix `LANNOC_`), `${VAULT:path#key}` (HashiCorp Vault KV v2, the mount is a setting of the card and is `secret` at first, via `X-Vault-Token` or `VAULT_TOKEN` env), `${BW:item#field}` (Bitwarden CLI `bw`), and `${OP:op://vault/item/field}` (1Password CLI `op`).
  - *Test* returns only a masked preview (`ab••••yz`) and character length, never the full secret.

## Where the data is kept

- `ssh_keys/index.json`, `ssh_keys/<id>.key` (`0600`), and `ssh_keys/<id>.key.pub` in the data folder (plus any manually mounted key files).
- `wol_schedules.json` in the data folder — WoL power groups and schedules.
- `settings.json` — `v41SavedScripts` (saved console scripts), `v41BootSeq` (boot sequences), and `v43Secrets` (External Secrets Bridge config, including `vaultToken` if entered in the UI instead of `VAULT_TOKEN`).

## Permissions

- Generating/importing/deleting SSH keys, running or saving console scripts, sending WoL/boot sequences, saving WoL schedules, and configuring/testing secret references require an administrator (an account with the right `settings:write`).
- No step-up confirmation is required. Non-administrators receive redacted metadata on read endpoints.

## Limits and what is not supported

- **Caps**: Max 50 SSH keys, 40 saved console scripts (8,000 chars each), 20 boot sequences (15 steps each), and console stdout/stderr truncated to the last 12,000 / 6,000 characters.
- **No passphrase-protected SSH keys**: Importing an encrypted private key is rejected because `BatchMode=yes` cannot prompt for a passphrase.
- **No console audit log**: Ad-hoc runs in *Quick Remote Console* are not yet written to an audit log showing who ran what and where.
- **Boot sequence editing**: Steps can be moved up, down or removed. To change the address in a step, remove it and add it again. Running a boot sequence holds the HTTP request open while waiting for each step.
- **WoL & CLI requirements**: WoL broadcasts do not cross routed VLANs without directed broadcast or a relay. `ssh`/`ssh-keygen` must be installed on the Z9 host for SSH features; `bw` and `op` CLIs must be installed and already unlocked on the host for Bitwarden/1Password. Vault, Bitwarden, 1Password, real SSH hosts, and real WoL hardware have not been tested live.

## Program files

- `modules/automation/z9_ssh_keys.py`: The SSH key vault: private keys in files of their own that never leave the server
- `modules/core/ssh_host_keys.py`: The host keys of SSH devices: one that shows another key later gets no password and no command
- `modules/core/ssh_password.py`: Runs a command on another computer over SSH, or uploads files to it over SFTP, with a saved password, on Linux and on Windows
- `modules/automation/z9_remote_console.py`: Runs a script on another computer over SSH or in PowerShell, and keeps the saved scripts of the console
- `modules/automation/z9_wake_on_lan.py`: The magic packet, and boot sequences that wake devices one after another
- `modules/automation/z9_wake_schedules.py`: Wake-on-LAN groups and schedules
- `modules/core/z9_secret_refs.py`: References to secrets in place of a saved password, and the stores they point to
