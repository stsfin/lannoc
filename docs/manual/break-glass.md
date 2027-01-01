# Break-glass emergency sign-in

A way back in when nobody can sign in any more: the password of the only administrator is forgotten, or single sign-on or the Business Mode database does not work. It needs access to the computer that Z9 Control Center runs on.

## 1. Make a code on the server

```bash
# Linux package (installed before 5.41: lannoc in place of z9, in both places)
sudo DATA_DIR=/var/lib/z9 python3 /opt/z9/serve_map.py --break-glass

# Started from the source: with the same DATA_DIR as the server, if you set one
python3 serve_map.py --break-glass

# Docker, with the name of your container (docker ps shows it)
docker exec <container> python3 serve_map.py --break-glass
```

On Windows, with the installed program:

```powershell
& "$env:LOCALAPPDATA\Programs\Z9 Control Center\Z9.exe" --break-glass
```

- Installed for all users, or as a [server](windows-server.md): it is in `$env:ProgramFiles\Z9 Control Center`.
- From the [Microsoft Store](microsoft-store.md): `z9 --break-glass`, or *Z9 emergency code* in the start menu.
- Installed before 5.41: it is called `LAN NOC\LAN-NOC.exe` in the same places.

The code is shown in a window, and *OK* opens the page where you enter it. Do this as the Windows user that Z9 runs as: each user has their own data. On a server, any administrator of the computer can do it, and Windows asks for permission.

The code begins with `bg_`, works once and for 15 minutes. `--ttl <minutes>` changes that, from 1 to 60. A new code replaces the one before.

## 2. Enter it

- Choose *Use an emergency code* where Z9 asks you to sign in (the button shows only while an unused code is waiting), or open the address of your server with `/#break-glass` at the end.
- You are then signed in as an administrator for 24 hours.
- If a password was forgotten, set a new one under *Settings → Business Mode → Users & Security Groups*, then sign in with that account. A code belongs to no account: it has no profile and no two-factor sign-in, and it confirms no risky actions.
- If the database of Business Mode does not answer, the settings of the database open by themselves. See [If the database is down](business-mode.md#if-the-database-is-down).
- If the Admin PIN of an older version is forgotten at the [update](accounts.md#updating-a-server-that-has-an-admin-pin), enter the code in its place on the page *Create your account*.

Without a browser, the same works with a command:

```bash
curl -X POST http://127.0.0.1:8765/api/auth/break-glass \
  -H "Content-Type: application/json" \
  -d '{"token":"bg_..."}'
```

## What it stores and tells

- Only the SHA-256 hash of the code and its end are saved, in `.break_glass.json` in the data folder. The file is deleted when the code is used.
- Making a code (`break_glass_issued`) and using it (`break_glass_redeemed`, with the address) are in the audit log. Using it also sends an alert.
- Wrong codes are slowed down like wrong PINs.

## What is not supported

- A code cannot be made on the page or through the API, only on the server.
- The window of the Windows program is in English.
- The phone page (`/mobile`) has no field for the code. Open the normal page on the phone.

## Program files

- `modules/security/z9_break_glass.py`: The emergency sign-in with a code from the server
- `modules/core/z9_admin_pin_routes.py`: The first setup, the API key, and whether signing in is required
