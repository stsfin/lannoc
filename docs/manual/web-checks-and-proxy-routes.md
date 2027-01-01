# Checking web pages, proxy routes and DNS answers

Let Z9 check your web services every five minutes, keep a list of the names behind your reverse proxy, and compare your own DNS with public DNS.

## Where in the UI

- *Stats → Synthetic Endpoint & API Watchdog*
- *Stats → Reverse-Proxy Route Map*
- *Audit → Split-DNS & Resolver Diagnostics*

## Watchdogs

A watchdog opens a web address and looks at the answer. Fill in the row and press **＋**.

| Field | Meaning |
|---|---|
| Name, address | Both are needed. Without `http://` or `https://`, Z9 uses `http://` |
| Status | The HTTP status you expect, normally 200 |
| *Keyword (opt)* | This text must be in the answer. Capital letters matter |
| `json.key=ok` | A value in a JSON answer, for example `status.db=ok`. Without `=`, the key only has to be there |

- Every watchdog is checked every 5 minutes. **Run Checks** checks all of them now.
- After two failures in a row Z9 opens a ticket and sends an alert. The ticket closes by itself when the check passes again.
- The small bars are the last 12 checks: the height is the response time, and red is a failure.
- A password in the address is not shown on the page.
- The alert goes out as a service alert, see [War Room, alert routing](war-room-alerts-and-reports.md).

## Proxy routes

A list of names, and the device and port that each name leads to. It helps you find names that lead nowhere.

- Add a route by hand, or open *Auto-Import from NPM / Traefik / Caddy API* and enter the address of the proxy and a token. The token is used once and is not saved.
- An import adds names that are not in the list yet. It does not change or remove the others.
- **Probe All** connects to the port of every route. For HTTPS routes it also reads how many days the certificate is still valid.
- A route is **Dangling** when one of these is true:
  - the port did not answer at the last probe
  - the device is offline on the map
  - the certificate is valid for less than 14 days

## Own DNS and public DNS

Type a name and press **Compare**. Z9 asks the DNS that its own server uses, and also 1.1.1.1 and 8.8.8.8.

- **Blocked by the local DNS**: your DNS answers with `0.0.0.0` or `127.0.0.1`, as ad blockers do.
- **Split DNS**: your DNS gives a private address that the public ones do not give.
- *NXDOMAIN* means that no address was found, *no answer* that the server could not be reached.

The name you type is sent to Cloudflare and Google.

## Where it is kept

| What | File in the data folder |
|---|---|
| Watchdogs and their last 20 results, with the passwords in their addresses | `v45_watchdogs.json` |
| Proxy routes and the last probe | `v45_proxy_routes.json` |

The DNS comparison saves nothing.

## Who can use it

- Everyone who sees *Stats* can see the watchdogs and the routes.
- Adding, deleting, importing, probing and the DNS comparison need an administrator.
- The watchdogs and the routes belong to the *Services View* switch in [module switches](module-switches.md). When it is off, the checks stop.

## What is not supported

- Watchdogs only read web pages. They can't sign in through a form or send data.
- Redirects are followed, so the status is that of the last page. Certificates are not checked by a watchdog. An answer must arrive within 6 seconds.
- Proxy routes are probed only when you press **Probe All**, and send no alerts.
- From Traefik Z9 reads the names only. The target shown is Traefik itself, not the service behind it.
- The DNS comparison looks at IPv4 addresses only.
- Entries can't be edited in these cards. Delete the entry and add it again.

## Program files

- `modules/automation/z9_watchdogs.py`: Watchdogs: web pages, ports and JSON answers checked every five minutes, with an alert when one fails
- `modules/map/z9_proxy_routes.py`: The routes of the reverse proxy: which name leads to which device, and whether it answers
- `modules/map/z9_split_dns.py`: The split-DNS check: what the own resolver and two public ones answer for a name
