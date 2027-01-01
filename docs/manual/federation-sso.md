# Federation Single Sign-On Jump (Mutual Trust)

## Where in the UI

- *Stats → Multi-Site Federation (NOC of NOCs)*
- `/federation/wallboard` (Federation Master Wallboard)

## What it does today

- **Separate mutual trust secret**: A site's polling `apiKey` can only read status and topology — it can **never** sign in to another Z9 server. Single sign-on requires an explicit mutual trust secret configured on **both** servers.
- **Receiving server (Server B)**: Under *Multi-Site Federation*, tick **Accept signed SSO jumps from trusted Z9 servers** and click **Generate Trust Secret** (requires Step-Up confirmation). Copy the generated 32-byte secret once; it is stored encrypted at rest and never shown again.
- **Calling server (Server A)**: Paste that trust secret into the **SSO trust secret** field when you add the linked site. If the site is linked already, remove it with ✕ and add it again with the secret.
- **Single-use 60-second jump ticket**: Clicking **SSO ↗** on the Federation card or Master Wallboard calls `/federation/sso-jump?id=<site_id>` (behind login on Server A), signs a 60-second HMAC-SHA256 one-time ticket (`jti`), and redirects to Server B's `/federation/sso-accept?ticket=...`. Server B verifies the signature, expiry, and replay cache, issues a real session cookie + token, logs `federation_sso_login` in the audit log, and opens the map. Replaying or tampering with a ticket returns HTTP `403`.

## Good to know

- Whoever jumps becomes an **administrator** of the other server. That is why only administrators can use **SSO ↗**, and why the jump is in the audit log of both servers.
- The ticket is part of the address that the browser opens. Link servers with `https://`: over plain `http://` others on the network can read the ticket.

## Where data is stored

- Linked sites & encrypted outbound SSO secrets: `v46_federation.json` in the data directory.
- Incoming SSO acceptance switch & encrypted trust secret: `v46_fed_sso.json` in the data directory.

## Program files

- `modules/map/z9_linked_sites.py`: Linked sites: other Z9 servers, asked every five minutes how many of their devices are offline
