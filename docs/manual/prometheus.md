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
| `z9_nodes_total`, `z9_nodes_online`, `z9_nodes_offline` | Devices on the map |
| `z9_wan_rx_mbps`, `z9_wan_tx_mbps` | Internet traffic now, when the router tells it |
| `z9_wan_latency_ms` | Round trip to the internet |
| `z9_truenas_pool_free_bytes`, `z9_truenas_pool_healthy` | Free space, and 1 for a healthy pool, with the labels `nas`, `node` and `pool` |

A value Z9 does not know is left out, not sent as 0.

## Dashboards from before 5.41

The names began with `lanmap_`. Z9 sends every value under both names [at least until the end of June 2027](old-names.md), so dashboards and alerts go on working. To change a Grafana dashboard:

1. Open it, then *Settings → JSON Model*.
2. Replace `lanmap_` with `z9_` everywhere, and save.

Do the same in the files with your alert rules. The new name has values only from the update on, so a graph that has to show older ones can ask for both: `z9_nodes_online or lanmap_nodes_online`.

## Program files

- `modules/integrations/z9_prometheus_metrics.py`: The page `/metrics` for Prometheus
