# WAN Monitoring, Multi-WAN, Speed Tests & ISP Evidence

Monitor one or more internet uplinks, run scheduled or on-demand speed and bufferbloat tests, track public IP/ASN changes and ping matrices, and export 30-day ISP SLA evidence packs.

## Where it is in the UI

- *Settings → Hardware → Dual / Multi-ISP Redundant WAN* — configure up to 12 WAN uplinks (roles: `primary`, `backup`, `active-active`, `lte-5g`).
- *Stats* — **Dual / Multi-ISP Redundant WAN**, **WAN Speedtest Tracker**, **WAN Latency & Jitter**, **Public IP, ASN & ISP History**, **Live Ping & Jitter Matrix**, and **Latency & Cloud / Game-Server Matrix**.
- *RMM → Ops & Radars → WAN Speedtest & SLA* — full speed test history, schedule, contracted plan comparison, and bufferbloat grade.
- *Audit* — **ISP SLA Scorecard & Outage Log** (30-day) and **ISP Outage & SLA Dispute Evidence Pack** (also under *Tools*).
- *Tools → Visual WAN Traceroute & Live PCAP* — hop-by-hop WAN traceroute (see also [WAN traceroute and packet capture](packet-capture.md)).

## What it does

- **WAN Speedtest & Bufferbloat**:
  - Single shared history (up to 500 entries) backing all speed test buttons and schedules.
  - Built-in test measures download, upload, idle latency, and loaded latency against Cloudflare (8 streams, max 5 s / 160 MB per direction) and assigns a bufferbloat grade (`A+` ≤ 5 ms, `A` ≤ 15 ms, `B` ≤ 30 ms, `C` ≤ 60 ms, `D` ≤ 150 ms, `F` > 150 ms).
  - If external **Speedtest Tracker** is configured in Settings, every button and schedule uses it instead so measurements are not mixed.
  - Optional background scheduler (default every 6 hours) compares results against contracted down/up Mbps and minimum SLA % and alerts on breach.
- **Multi-WAN Monitor**:
  - Monitors up to 12 uplinks every 60 seconds, persisting probe state to `settings.json` every 10 minutes. Requires 2 consecutive failed probes before firing a down/failover alert. Tracks RTT, jitter, loss %, SLA %, and active primary/failover state.
- **ISP Uptime Scorecard & Dispute Evidence Pack**:
  - *ISP SLA Scorecard* calculates 30-day uptime and compares speed tests against your ISP plan (`slaTargetPct` default 99.5%).
  - *ISP Dispute Evidence Pack* pings a configured external address every 10 minutes when *Auto-sample* is on (keeping 4,320 probes = 30 days) and exports printable HTML (up to 200 outage rows) and `isp-sla-evidence.csv`.
- **WAN Latency & Visual Traceroute**:
  - Tracks periodic gateway vs. internet (`1.1.1.1`) RTT and DNS latency. Visual Traceroute classifies hops (LAN, CGNAT `100.64.0.0/10`, ISP First Hop, IXP/Transit, Destination) and highlights where latency jumps.
- **Public IP, ASN & ISP History**:
  - Queries `ipinfo.io` (with `api.ipify.org` / `api6.ipify.org` fallback) and reverse DNS, respecting *Settings → Security & API → Outside Lookups & Privacy → Public IP, ASN & Geolocation*. Records up to 40 IP changes (displays newest 15).
- **Ping & Jitter Matrices**:
  - *Live Ping & Jitter Matrix* measures key topology devices (12 samples over 1 hour).
  - *Latency & Cloud / Game-Server Matrix* tracks up to 64 custom targets; *Mesh Ping* tests up to 64 targets × 1–5 samples. Uses ICMP first, falling back to TCP (`443`, `80`, `53`, `22`) if ICMP does not answer, then sticks to the working method so drops count as packet loss.

## Where the data is kept

- `wan_speedtest.json` — speed test config and up to 500 history runs.
- `v52_isp_sla.json` — ISP Dispute Evidence Pack config and up to 4,320 probe samples.
- `v62_wan_trace.json` — last WAN traceroute result.
- `public-ip-history.json` — up to 40 public IP/ASN change records.
- `v46_ping_matrix.json` — up to 64 custom ping targets.
- `settings.json` — `multiWan` (uplinks, probe state, replay clip settings) and `ispSla` (30-day scorecard plan).

## Permissions

- Reading status and history requires sign-in.
- [Z9 Companion](android-companion.md#speed-test) can start a speed test too, on a phone that an administrator has paired.
- Running speed tests, probes, traceroutes, mesh pings, and saving configs or targets require an administrator (an account with the right `settings:write`). No step-up confirmation is required.
- *WAN Speedtest & SLA* is gated by `ops_radars`; ISP Evidence and the custom Ping Matrix are gated by `stats`.

## Limits and what is not supported

- **Multi-WAN routing**: To check a line on its own, enter in *Source IP / iface* the IP address that the Z9 server has on that line. On Linux, the name of the network interface works too; on Windows it is refused. Without a source, the probes use the server's normal route. Then probe a target reachable only via that uplink, such as the ISP gateway/modem IP.
- **Speedtest burst cap**: The built-in Cloudflare test caps at 160 MB per direction (5 s max), which measures short bursts on multi-gigabit lines.
- **Caps**: 12 Multi-WAN uplinks, 500 speed test entries, 4,320 ISP evidence probes, 40 public IP history entries, and 64 custom/mesh ping targets.
- **Privacy switch**: Public IP lookup stops when *Public IP, ASN & Geolocation* is turned off in *Outside Lookups & Privacy* (cached history stays visible).

## Program files

- `modules/automation/z9_wan_latency.py`: Response time of the router, the internet and DNS over time
- `modules/automation/z9_wan_speedtest.py`: The store of all speed tests
- `modules/automation/z9_wan_measure.py`: Measures the internet line: speed both ways, and response time at rest and under load
- `modules/automation/z9_speedtest_tracker.py`: Results from your own Speedtest Tracker, and starting a test there
- `modules/automation/z9_multi_wan.py`: Multi-WAN monitor: are the internet lines up, and has a backup taken over? While it is on, every uplink's address is checked once a minute
- `modules/automation/z9_isp_uptime.py`: The internet connection over the last 30 days: uptime, outages and speed tests beside what the plan promises
- `modules/automation/z9_isp_evidence.py`: ISP evidence pack: what the internet line did, for a dispute with the ISP
- `modules/map/z9_public_ip.py`: The public IP address and when it changed
- `modules/map/z9_ping_matrix.py`: Response time, jitter and loss: one way to measure, for every card that shows them
- `modules/automation/z9_wan_trace.py`: Traceroute from the server to an address on the internet, with the hop where the delay jumps
