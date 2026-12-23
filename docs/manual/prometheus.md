# Prometheus and Grafana

Z9 gives its numbers to Prometheus at `/metrics`.

## Set it up

1. Make a static API key in **Settings → Security & API**. `/metrics` needs it as long as Z9 asks for a sign-in.
2. Press **Copy prometheus.yml** in **Settings → Telemetry & Metrics → Prometheus & Grafana**, and put the key in place of `<YOUR_Z9_API_KEY>`.
3. For Grafana, import the file from **Grafana Dashboard (.json)**.

With a self-signed certificate, take the `#` away from the two `tls_config` lines.

## The numbers

| Name | What it is |
| --- | --- |
| `lanmap_nodes_total`, `lanmap_nodes_online`, `lanmap_nodes_offline` | Devices on the map |
| `lanmap_wan_rx_mbps`, `lanmap_wan_tx_mbps` | Internet traffic now, when the router tells it |
| `lanmap_wan_latency_ms` | Round trip to the internet |
| `lanmap_truenas_pool_free_bytes`, `lanmap_truenas_pool_healthy` | Free space, and 1 for a healthy pool, with the labels `nas`, `node` and `pool` |

A value Z9 does not know is left out, not sent as 0.
