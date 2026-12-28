# API Tokens & Scoped Access

Create and manage individual API tokens with read-only or area-scoped permissions, expiry dates, IP/CIDR allowlists, and per-minute rate limits.

## Where it is in the UI

- *Settings → Security & API → API Tokens & Scoped Access*
- Customer portal tokens with optional expiry dates: *MSP → Customer Portal*

## What it does

- **Multiple named tokens**: Create as many tokens as you need (up to 100 active), each with a name and note. Secrets (`z9t_...`) are shown once at creation or renewal and stored only as SHA-256 hashes.
- **Scopes & customer limits**:
  - Choose **Read-only** (`GET` routes only), or select specific write areas: **Map & assets** (`map`), **Wake & power** (`power`), **Scans & probes** (`scans`), **RMM** (`rmm`), **Flows & Ansible** (`flows`), or **Settings** (`settings`).
  - Optionally restrict an RMM token to specific customer IDs.
  - A token can never be granted more rights than the user who creates it.
  - Every route in the [HTTP API reference](api-reference.md) lists its required token scope.
- **Expiry, IP allowlists & rate limits**:
  - Set an optional expiry date (`YYYY-MM-DD`). Tokens expiring within 14 days display a warning badge; expired tokens are rejected with HTTP `401`.
  - Optionally restrict a token to specific IP addresses or CIDR ranges (`403` from other addresses) and a maximum number of requests per minute (`429` when exceeded).
- **Step-up confirmation**: Actions that require a fresh confirmation stay closed for API tokens by default unless an administrator explicitly enables *Allow actions that normally require fresh confirmation (step-up)* on that token.
- **Usage tracking & audit**: Records each token's last-used timestamp, source IP, and route. Token creation, renewal, revocation, and write requests appear in the audit log under `API Token: <name>`.
- **Backward compatibility**: An existing legacy API key configured under *Settings → Security & API* continues to work and is imported automatically as the first token.
- **Customer portal token expiry**: Customer portal tokens now accept an optional expiry date and stop working automatically once expired.

## Where the data is kept

- `api_tokens.json` (mode `0600`) in the Z9 data folder — stores hashed API tokens, scopes, limits, and last-used metadata.
- `v63_msp_portal.json` — stores hashed customer portal tokens and their optional expiry dates.

## Limits

- Rate-limit windows are tracked in memory per server process and reset on server restart.
- Rotating or revoking a token takes effect immediately.
