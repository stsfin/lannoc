# Start options and data folder of the server

The port, the data folder and a few other things are decided before Z9 starts, with environment variables. Everything else is on the [Settings page](settings-page.md).

## Where to set them

| Installed as | Where |
|---|---|
| Docker | `environment:` in `docker-compose.yml`, or a `.env` file beside it. `.env.example` is a template |
| Kubernetes | The values of the Helm chart |
| Linux package | `sudo systemctl edit z9`, with lines such as `Environment=PORT=9000` under `[Service]`, then `sudo systemctl restart z9` |
| Windows server | The `Environment` value of the service: see [Z9 on a Windows server](windows-server.md#where-data-is-stored) |
| By hand | In front of the command: `PORT=9000 DATA_DIR=./data python3 serve_map.py` |

They count from the next start.

## The server

| Variable | Without it | What it does |
|---|---|---|
| `HOST` | `0.0.0.0` | The address Z9 answers on. `127.0.0.1` keeps it to this computer, as the Windows program does |
| `PORT` | `8765` | The port for HTTP. The port for HTTPS is a [setting](https-and-tls-monitoring.md) |
| `DATA_DIR` | `/data` in Docker, `/var/lib/z9` with the Linux package | The data folder |
| `TOPOLOGY_PATH` | `topology.json` in the data folder | The file of the map |
| `SETTINGS_PATH` | `settings.json` in the data folder | The file of the settings |
| `APP_DIR` | The folder of `serve_map.py` | Where the program files are |
| `TZ` | The time zone of the system, `Europe/Helsinki` in the Docker image | The time zone for schedules, reports and logs |
| `Z9_CORS_ORIGINS` | None | Web addresses of other pages that may call the API from a browser, separated by commas |
| `Z9_DEPLOYMENT` | `lannoc` | Kubernetes: the name in the update command that the page shows |

## Scans

| Variable | Without it | What it does |
|---|---|---|
| `SUBNET` | Found out by itself | The network to scan, such as `192.168.1.0/24` |
| `SCAN_INTERVAL_SECONDS` | `0`, which means off; `300` in Docker | How often Z9 checks what is online. Counts only until an interval is saved in [Scanner Preferences](scanner-mac-lookup-and-links.md) |
| `PING_TIMEOUT_SEC` | `1` | How many seconds a device has to answer a ping |
| `PING_WORKERS` | `64` | How many devices are pinged at the same time. Lower it on a very small computer |

## Devices and secrets

These fill in an integration for which nothing is saved on the Settings page. What is saved there counts first.

| Begins with | For |
|---|---|
| `ASUS_` | ASUS router, such as `ASUS_HOST`, `ASUS_USER` and `ASUS_PASS` |
| `DIRIGERA_`, `HUE_` | IKEA DIRIGERA and Philips Hue |
| `SAGEMCOM_` | Sagemcom router |
| `Z9_SNMP_`, `Z9_ILO_`, `Z9_SWOS_`, `Z9_ROUTEROS_` | SNMP, HPE iLO, MikroTik SwOS and RouterOS |
| `Z9_ARUBA_`, `Z9_NEBULA_`, `Z9_HOMEY_` | HPE Aruba, Zyxel Nebula and Homey |
| `VAULT_ADDR`, `VAULT_TOKEN` | HashiCorp Vault, for [secret references](ssh-console-wol-and-secrets.md) |

Names from before 5.41 [still work](old-names.md).

## Options of the command

`--break-glass` makes a one-time code when nobody can sign in any more: see [Break-glass emergency sign-in](break-glass.md).

## The data folder

Everything Z9 saves is in the data folder: map, settings, accounts, endpoints and history. Passwords and keys are in there too, so only Z9 and administrators should be able to read it. Copy the whole folder while Z9 is stopped, or use [backups](backups-and-standby-ha.md) while it runs.

To move it, stop Z9, move the folder, change `DATA_DIR` (in Docker, the left side of `./data:/data`) and start Z9 again.

## Program files

- `serve_map.py`: The server itself: reads the start options, listens, and scans the network
- `modules/core/z9_listen.py`: The ports where Z9 waits for others: syslog, SNMP traps, NetFlow and decoy ports
- `modules/core/z9_http_server.py`: The web server: HTTP, HTTPS, and port 80 for Let's Encrypt
