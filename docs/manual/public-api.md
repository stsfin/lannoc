# Public API and webhooks

What other systems can call in Z9. `GET /api/docs` describes the same calls as OpenAPI 3.0.3, for tools that read it. An AI program can ask Z9 over [MCP](mcp-server.md) instead.

## With an API key

Make the key in **Settings → Security & API** (*Generate API Key*). There is one key; a new one replaces it. It has administrator rights, so keep it like a password. Send it as `X-Api-Key: <key>` or `Authorization: Bearer <key>`.

**Who can make a key:** an administrator who is signed in, with an account that may manage users and settings. Other accounts and an API key can't. The route (`POST /api/auth/api-key`) checks this itself. Before the [first setup](first-setup-and-tour.md) nobody can make one: until then the server refuses every call except the setup with its one-time token.

| Call | What it does |
| --- | --- |
| `GET /api/v1/summary` | How many devices there are and are online, and the internet connection |
| `GET /api/v1/devices` | All devices: name, addresses, MAC, room, VLAN, online, round trip |
| `GET /api/v1/devices/{id}` | One device with everything the map holds of it |
| `POST /api/v1/devices/{id}/wol` | Wakes a device by its id or its name, on every MAC address it has |
| `POST /api/v1/scan` | Scans the network now and answers when the scan is done |
| `POST /api/v1/webhook/event` | Writes an event into the history |

An event needs a `title` or a `detail`. Longer texts are cut: `title` at 180 characters, `detail` at 2000, `nodeId` at 120. `kind` is a short word such as `info`; anything else becomes `info`. The kinds `online` and `offline` count as real ones, also in the outage figures of the device.

Reading works without a key when *Require login* is off.

**Signing in with a PIN from a script** no longer works, because the shared Admin PIN is gone. A server that still waits for its first account answers `409` with the error `authMoveNeeded`. Use an [API token](api-tokens.md) or the API key.

## Start a flow

`POST /api/v41/flows/webhook/<flow id>` starts one flow. Every flow has its own secret, shown under **⚡ Automation → Inbound Flow Webhooks**. Send it as `X-Webhook-Secret`, as a Bearer token, as `?secret=` or in the body. The address may end up in logs, so a header is better.

The fields of the body reach the flow as <code>{&#123;webhook.&lt;field&gt;}}</code>. `dryRun: true` only tries it.

The answer has the steps in `trace`. A flow that takes longer than 8 seconds answers `running: true` and goes on. Its result is then in the run history.

The log shows the address the call came from. Behind a proxy it is followed by the one the proxy names, as `<connection> ← <named>`. Anyone can write the second one, so do not rely on it alone.

## Tickets from a helpdesk

`POST /api/v57/tickets/webhook-inbound`, with the inbound secret as `X-PSA-Secret` or as a Bearer token.

- The ticket is found by Z9's number (`TKT-…`) or by the helpdesk's own, in `ticket_id`, `id` or `external_id`. An unknown helpdesk number opens a new ticket.
- `status` may be `open`, `in_progress`, `pending`, `resolved` or `closed`, and also the usual words of helpdesks such as *New*, *On hold* and *Solved*. Other words change nothing.
- What came from the helpdesk is not sent back to it.

Type the inbound secret in *Secret for incoming webhooks* on the helpdesk's card. If you leave it empty the first time, Z9 makes one and shows it only in the answer of `POST /api/v57/tickets/psa-config`.

## What is kept where

In the data folder: the key only as a hash, and the flow secrets and the webhook log (50 entries) in `settings.json`; events in the history file; tickets with the other RMM data.

## Error responses

Invalid input returns HTTP `400` with a JSON error object (`ok: false`). Unexpected server faults return HTTP `500` on both `GET` and `POST` without exposing operating-system file paths; full details are written to the server log.

## Several keys, fewer rights, limits

Use [API tokens](api-tokens.md): as many as you need, each with its own rights, expiry date, allowed addresses and limit on calls.

## Program files

- `modules/core/z9_public_api.py`: The public API for other systems
- `modules/automation/z9_flow_webhooks.py`: Web addresses that start a flow, each with a secret of its own
- `modules/core/z9_admin_pin_routes.py`: The first setup, the API key, and whether signing in is required
