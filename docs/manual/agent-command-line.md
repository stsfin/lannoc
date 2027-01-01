# Command line of the agent and the probe

You rarely need these: *RMM → Deploy / Enroll Agent* makes a command that does everything. They help with your own installer, a system without systemd, or when you look for a fault.

## Agent for Windows, Linux and macOS

The program is still called `lannoc-agent`.

| Command | What it does |
|---|---|
| `lannoc-agent enroll` | Connects the computer to Z9 and writes the configuration file |
| `lannoc-agent run` | Runs the agent. The service starts it this way |
| `lannoc-agent tray` | Windows: the icon beside the clock |
| `lannoc-agent companion` | The [Tech Companion](tech-companion.md), on the computer of the technician |

`lannoc-agent --help` lists some more. The agent starts those itself, for Remote Desktop and for files.

### `enroll`

| Option | Meaning |
|---|---|
| `--server` | Address of Z9, with the port |
| `--token` | The [enrollment token](enrolling-endpoints.md#tokens) |
| `--config` | The configuration file to write |
| `--pin-sha256` | Fingerprint of the key of the server. The agent then accepts no other |
| `--allow-remote-exec` | Allows scripts, updates, files, the terminal and Remote Desktop. Without it, the endpoint only reports |
| `--failover-urls` | Addresses of [standby servers](backups-and-standby-ha.md), separated by commas |

`run` takes `--config` only.

### `companion`

| Option | Meaning |
|---|---|
| `--port` | The port on this computer, `17945` if not given |
| `--allow-origin` | Only a page of this address may use it. Can be given more than once |
| `--secret-file` | A file with the shared secret, readable only by you |
| `--secret` | The secret itself. Others on the computer may see it in the process list, so the file is better |

It refuses to run as root or as the Windows system account.

### Where the installers put the configuration

| System | File |
|---|---|
| Windows | `C:\ProgramData\LAN-NOC-Agent\config.json` |
| Linux | `/etc/lannoc-agent/config.json` |
| macOS | `/Library/Application Support/LAN-NOC/agent.json` |

It holds the key of the agent, so only administrators can read it. On a Mac, the log is `/var/log/lannoc-agent.log`. On Linux, use `journalctl -u lannoc-agent`.

## Python agent

For Linux devices that the agent above isn't built for. It needs Python 3.6 or newer, and has `enroll` with `--server`, `--token`, `--config`, `--pin-sha256` and `--allow-remote-exec`, `run` with `--config`, and `--version`.

## Network probe

`z9-probe.py` scans a network at another site: see [Network probes](network-probes.md).

| Option | Without it | Meaning |
|---|---|---|
| `--server` | – | Address of Z9 |
| `--enroll` | – | Enrollment token, needed the first time |
| `--token` | The saved key | Key of a probe that is enrolled already |
| `--name` | Name of the computer | Name shown in Z9 |
| `--site` | – | Name of the site |
| `--subnet` | Found out by itself | The network to scan |
| `--interval` | `60` | Seconds between reports. With `--once`: how often your scheduler starts it |
| `--once` | | One scan, then stop |
| `--no-ports` | | Skips the ports |
| `--tls-pin` | – | SHA-256 fingerprint of the certificate of the server |
| `--insecure` | | Doesn't check the certificate. Use `--tls-pin` instead where you can |
| `--no-auto-update` | | Doesn't update itself from the server |
| `--state` | `~/.z9-probe.json` | Where it keeps its key |

Instead of options, it also reads the variables `Z9_SERVER`, `Z9_ENROLL_TOKEN`, `Z9_PROBE_TOKEN`, `Z9_SITE`, `Z9_SUBNET` and `Z9_TLS_PIN`.

## Program files

- `modules/rmm/z9-rmm-agent.py`: The Python edition of the agent
- `modules/rmm/z9-probe.py`: The network probe: one file that runs at another site and only makes outgoing connections
