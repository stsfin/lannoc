# Break-glass emergency sign-in

Break-glass sign-in gives an administrator with local shell access to the Z9 Control Center host a way back in when Single Sign-On, the Business Mode database, or the Admin PIN is unavailable.

Nothing about break-glass issuance can be started over the network.

## Generating a one-time token (local server only)

Run the server script with `--break-glass` on the host (or inside the container):

```bash
# Bare-metal / venv
python3 serve_map.py --break-glass

# Docker
docker exec lannoc python3 serve_map.py --break-glass
```

Optional: pass `--ttl <minutes>` (1–60, default 15).

The command prints a single-use token starting with `bg_` and writes **only its SHA-256 hash** and expiry timestamp to `DATA_DIR/.break_glass.json` (`0600` permissions on POSIX).

## Redeeming the token

Submit the token to `POST /api/auth/break-glass`:

```bash
curl -X POST http://127.0.0.1:8000/api/auth/break-glass \
  -H "Content-Type: application/json" \
  -d '{"token":"bg_..."}'
```

- On success, Z9 returns a standard 24-hour administrator session token (`token`) and sets the session cookie.
- `DATA_DIR/.break_glass.json` is deleted immediately upon redemption — the token can never be used twice.
- Redemption is rate-limited by client IP just like PIN and Business Mode sign-in.
- Both issuance (`break_glass_issued`) and redemption (`break_glass_redeemed`, with client IP) are recorded in the audit log, and redemption triggers a `break_glass_used` alert to configured alert channels.

## What is not supported

- The installed Windows program (`LAN-NOC.exe`) cannot make a token yet: it ignores `--break-glass`.
- There is no page for the token: it is redeemed with the command above.
- Break-glass tokens cannot be generated through the web UI or API.
- Only one break-glass token can be active at a time; generating a new one replaces the previous hash.
