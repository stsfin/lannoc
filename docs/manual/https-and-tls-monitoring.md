# HTTPS, Certificates & Expiry Monitoring

Serve Z9 over HTTPS using a self-signed certificate, Let's Encrypt HTTP-01, or an imported PEM certificate, and track expiring SSL certificates, domains, and hardware warranties. (For DNS-01 certificates see [DNS zones and Let's Encrypt certificates](dns-zones.md); for your internal LAN CA see [Private CA](private-ca.md).)

## Where it is in the UI

- *Settings → Security & API → Domain, HTTPS & SSL/TLS (Let's Encrypt / Custom Keys)* — configure Z9's own HTTPS listener and certificate mode.
- *Audit → Domain & SSL Certificate Renewals* — track domain expiry (RDAP/WHOIS) and remote SSL certificates with automatic background alerts.
- *Audit → Expiry & Warranty Calendar (SSL / Domains / Warranty)* — unified soonest-first expiry calendar across tracked domains, SSL certs, probed services, and RMM hardware warranties.
- *RMM → Ops & Radars → TLS Cert Radar* — on-demand TLS certificate scanner for discovered HTTPS services and custom `host:port` targets.

## What it does

- **Server HTTPS Listener**:
  - Runs a dedicated TLS 1.2+ listener (default port `8443`, cannot equal the HTTP port) alongside HTTP, with an optional HTTP → HTTPS redirect (exempting `/.well-known/acme-challenge/`, `/api/ping`, RMM agents and network probes).
  - **Self-signed mode**: Pure-Python NIST P-256 397-day certificate covering local LAN IPs, hostname, `hostname.local`, request `Host`, and extra SANs. Reuses `agent_key.pem` so pinned RMM agents survive renewals. Auto-renews when `< 30` days remain.
  - **Let's Encrypt (ACME v2 HTTP-01)**: Pure-Python RFC 8555 ES256 client supporting Production and Staging directories, primary + SAN domains, pre-flight DNS/port checks, ephemeral port 80 challenge server (falling back to main HTTP server), and automatic 12-hour renewal checks (`< 30` days).
  - **Custom PEM import**: Validates certificate/fullchain, private key, optional intermediate CA chain, and optional key passphrase via `ssl.SSLContext` before installing. Uses an SNI callback to keep serving `agent_cert.pem` on non-overlapping hostnames for pinned agents, and asks for explicit confirmation if the imported cert overlaps names used by pinned agents.
- **Domain & SSL Certificate Renewals**:
  - Tracks up to 200 domains (via RDAP with IANA WHOIS port-43 fallback, respecting *Settings → Security & API → Outside Lookups & Privacy → Domain Registration (RDAP)*) and SSL `host:port` endpoints (verified TLS first, unverified fallback with `verifyError`).
  - Background monitor re-checks items every 24 hours (or 1 hour after an error) and sends `tls_expiring` alerts when days left ≤ warning threshold (the field in the card says 14 days; you can enter 1 to 180 for each entry).
- **Expiry & Warranty Calendar**:
  - Aggregates tracked domains/SSL certs, probed service certificates (`certDaysLeft`), customer-scoped warranties of endpoints and of the equipment in [ITAM](itam.md), the end dates of software licenses, and certificates and rotation dates of the [password manager](password-manager.md) in folders that you may open, sorted soonest-first (`expired`, `critical` ≤ 7 d, `warning` ≤ 30 d, `ok`).
- **TLS Cert Radar**:
  - Auto-discovers up to 60 HTTPS targets from the topology (`443`, `636`, `8006`, `8443`, `9443`, and `https://` URLs) plus custom targets. **Scan All Certificates Now** probes with 12 workers and shows Subject, Issuer, dates, protocol/cipher, SANs, and SHA-256.

## Where the data is kept

- `tls/tls_config.json`, `tls/cert.pem`, `tls/key.pem` (`0600`), `tls/key.pass` (`0600`, encrypted custom keys only), `tls/agent_key.pem` (`0600`, kept even if cert is cleared), `tls/agent_cert.pem`, and `tls/acme_account.pem` (`0600`) in the data folder.
- `tls_radar.json` in the data folder — TLS Cert Radar targets and last scan results.
- `settings.json` — `trackedDomainsCerts` (Domain & SSL Renewal Tracker items).
- The Expiry Calendar is computed on demand from those sources and RMM warranties.

## Permissions

- Changing server HTTPS settings/certificates requires an account with the right `settings:write` plus RMM `settings_access` for non-admin groups.
- Adding/removing targets or running scans in Domain & SSL Renewals and TLS Cert Radar requires an administrator (an account with the right `settings:write`).
- TLS Cert Radar is gated by the `ops_radars` module switch. No step-up confirmation is required for HTTP-01 TLS routes (DNS-01 ACME in *Domain & DNS Zones* does require step-up).

## Limits and what is not supported

- **TLS Cert Radar is manual-only**: It has no background scanner and does not send alerts. The colours change 30, 14 and 7 days before expiry. Use **Audit → Domain & SSL Certificate Renewals** for automated background checks and `tls_expiring` alerts.
- **Let's Encrypt HTTP-01 requirements**: Public DNS names only (no wildcards, IP addresses, `.local`, or `.lan`), and external TCP port 80 must reach Z9 at `/.well-known/acme-challenge/`. Live Let's Encrypt issuance has not been tested against the production CA after the TLS module split.
- **Caps**: 200 items in Domain & SSL Renewals, 60 auto-discovered targets in TLS Cert Radar, and 25 SSL targets in the Compliance Pack watchtower.
- **Outside Lookups**: Turning off *Domain Registration (RDAP)* in *Outside Lookups & Privacy* stops new domain expiry queries while keeping cached dates visible.

## Program files

- `modules/core/z9_tls.py`: HTTPS of the server: its certificate, made here, imported or from Let's Encrypt, with the listener and the renewal
- `modules/core/z9_acme.py`: Asks Let's Encrypt for a certificate, and answers its check over HTTP
- `modules/core/z9_http_server.py`: The web server: HTTP, HTTPS, and port 80 for Let's Encrypt
- `modules/security/cert_domain_tracker.py`: When domains and their certificates run out
- `modules/security/z9_tls_radar.py`: When the certificates of devices and web pages run out
- `modules/map/z9_expiry_calendar.py`: The expiry calendar: certificates, domains, warranties and licences by date
