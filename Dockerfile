FROM python:3.12-alpine

# Install iputils (ICMP ping), iproute2 (`ip neigh` / `ip addr`), and openssh-client + sshpass for Windows Server PowerShell metrics
RUN apk add --no-cache iputils iproute2 tzdata openssh-client sshpass

WORKDIR /app

ARG BUILD_BRANCH=""
ARG BUILD_SHA=""
ENV LANNOC_BUILD_BRANCH=${BUILD_BRANCH}
ENV LANNOC_BUILD_SHA=${BUILD_SHA}

# Copy daemon, ASUS router client, backend services, and interactive web UI
COPY serve_map.py /app/serve_map.py
COPY asus_client.py /app/asus_client.py
COPY dirigera_client.py /app/dirigera_client.py
COPY hue_client.py /app/hue_client.py
COPY sagemcom_client.py /app/sagemcom_client.py
COPY snmp_client.py /app/snmp_client.py
COPY ilo_client.py /app/ilo_client.py
COPY swos_client.py /app/swos_client.py
COPY routeros_client.py /app/routeros_client.py
COPY nebula_client.py /app/nebula_client.py
COPY aruba_client.py /app/aruba_client.py
COPY aruba_central_client.py /app/aruba_central_client.py
COPY homey_client.py /app/homey_client.py
COPY ha_client.py /app/ha_client.py
COPY lanmap_services.py /app/lanmap_services.py
COPY lanmap_ops.py /app/lanmap_ops.py
COPY lanmap_noc_features.py /app/lanmap_noc_features.py
COPY lanmap_vendor_clients.py /app/lanmap_vendor_clients.py
COPY lanmap_v23_features.py /app/lanmap_v23_features.py
COPY lanmap_v24_features.py /app/lanmap_v24_features.py
COPY lanmap_v25_features.py /app/lanmap_v25_features.py
COPY lanmap_v26_features.py /app/lanmap_v26_features.py
COPY lanmap_v28_features.py /app/lanmap_v28_features.py
COPY lanmap_v29_features.py /app/lanmap_v29_features.py
COPY lanmap_ansible.py /app/lanmap_ansible.py
COPY rmm_client.py /app/rmm_client.py
COPY azure_client.py /app/azure_client.py
COPY fiber_ont_client.py /app/fiber_ont_client.py
COPY lanmap_v33_features.py /app/lanmap_v33_features.py
COPY pg_client.py /app/pg_client.py
COPY sqlite_client.py /app/sqlite_client.py
COPY mysql_client.py /app/mysql_client.py
COPY mssql_client.py /app/mssql_client.py
COPY business_mode.py /app/business_mode.py
COPY lanmap_v35_features.py /app/lanmap_v35_features.py
COPY lanmap_git_backup.py /app/lanmap_git_backup.py
COPY gcp_client.py /app/gcp_client.py
COPY lanmap_v37_features.py /app/lanmap_v37_features.py
COPY router_fw_client.py /app/router_fw_client.py
COPY lanmap_v38_features.py /app/lanmap_v38_features.py
COPY lanmap_v39_features.py /app/lanmap_v39_features.py
COPY lanmap_self_update.py /app/lanmap_self_update.py
COPY lanmap_v40_features.py /app/lanmap_v40_features.py
COPY lanmap_v41_features.py /app/lanmap_v41_features.py
COPY lanmap_v42_features.py /app/lanmap_v42_features.py
COPY lanmap_v43_features.py /app/lanmap_v43_features.py
COPY lanmap_v44_features.py /app/lanmap_v44_features.py
COPY lanmap_v45_features.py /app/lanmap_v45_features.py
COPY lanmap_v46_features.py /app/lanmap_v46_features.py
COPY lanmap_v47_features.py /app/lanmap_v47_features.py
COPY lanmap_*.py /app/
COPY nokia_client.py /app/nokia_client.py
# Agents handed out by the server: the network probe (/api/v52/probe/script) and the Python RMM agent.
COPY lannoc-agent.py lannoc-rmm-agent.py /app/
# Tray icon the Windows agent installer downloads from the server.
COPY lannoc-agent.ico /app/lannoc-agent.ico
COPY checkmk_client.py /app/checkmk_client.py
COPY cert_domain_tracker.py /app/cert_domain_tracker.py
COPY report_mailer.py /app/report_mailer.py
COPY network-map.html /app/network-map.html
COPY setup.html /app/setup.html
COPY mobile.html /app/mobile.html
COPY lanmap-viz.js /app/lanmap-viz.js
COPY lanmap-live.js /app/lanmap-live.js
COPY lanmap-pro.js /app/lanmap-pro.js
COPY lanmap-noc-plus.js /app/lanmap-noc-plus.js
COPY lanmap-v24.js /app/lanmap-v24.js
COPY lanmap-v25.js /app/lanmap-v25.js
COPY lanmap-v26.js /app/lanmap-v26.js
COPY lanmap-v28.js /app/lanmap-v28.js
COPY lanmap-v29.js /app/lanmap-v29.js
COPY lanmap-ansible.js /app/lanmap-ansible.js
COPY lanmap-rmm.js /app/lanmap-rmm.js
COPY lanmap-azure.js /app/lanmap-azure.js
COPY lanmap-fiber.js /app/lanmap-fiber.js
COPY lanmap-v33.js /app/lanmap-v33.js
COPY lanmap-business.js /app/lanmap-business.js
COPY lanmap-v35.js /app/lanmap-v35.js
COPY lanmap-gcp.js /app/lanmap-gcp.js
COPY lanmap-v38.js /app/lanmap-v38.js
COPY lanmap-v39.js /app/lanmap-v39.js
COPY lanmap-v40.js /app/lanmap-v40.js
COPY lanmap-v41.js /app/lanmap-v41.js
COPY lanmap-v42.js /app/lanmap-v42.js
COPY lanmap-v43.js /app/lanmap-v43.js
COPY lanmap-v44.js /app/lanmap-v44.js
COPY lanmap-v45.js /app/lanmap-v45.js
COPY lanmap-v46.js /app/lanmap-v46.js
COPY lanmap-v47.js /app/lanmap-v47.js
COPY lanmap-*.js /app/
COPY sw.js /app/sw.js
COPY lanmap-media.js /app/lanmap-media.js
COPY lanmap-dirigera.js /app/lanmap-dirigera.js
COPY lanmap-hue.js /app/lanmap-hue.js
COPY lanmap-ha.js /app/lanmap-ha.js
COPY lanmap-rack.js /app/lanmap-rack.js
COPY lanmap-merge.js /app/lanmap-merge.js
COPY lanmap-flyby.js /app/lanmap-flyby.js
COPY lanmap-replay.js /app/lanmap-replay.js
COPY lanmap-onboarding.js /app/lanmap-onboarding.js
COPY demo-topology.json /app/demo-topology.json
COPY manifest.json /app/manifest.json
COPY lanmap-extras.css /app/lanmap-extras.css
COPY lanmap-i18n.js /app/lanmap-i18n.js
COPY lanmap-i18n-en.js /app/lanmap-i18n-en.js
COPY lanmap-i18n-fi.js /app/lanmap-i18n-fi.js
COPY lanmap-i18n-sv.js /app/lanmap-i18n-sv.js
COPY lanmap-i18n-de.js /app/lanmap-i18n-de.js
COPY lanmap-i18n-fr.js /app/lanmap-i18n-fr.js
COPY lanmap-i18n-cs.js /app/lanmap-i18n-cs.js
COPY lanmap-i18n-it.js /app/lanmap-i18n-it.js
COPY lanmap-i18n-pl.js /app/lanmap-i18n-pl.js
COPY lanmap-i18n-et.js /app/lanmap-i18n-et.js
COPY lanmap-i18n-lv.js /app/lanmap-i18n-lv.js
COPY lanmap-i18n-lt.js /app/lanmap-i18n-lt.js
COPY lanmap-i18n-nb.js /app/lanmap-i18n-nb.js
COPY lanmap-i18n-da.js /app/lanmap-i18n-da.js
COPY lanmap-i18n-nl.js /app/lanmap-i18n-nl.js
COPY lanmap-i18n-el.js /app/lanmap-i18n-el.js
COPY lanmap-i18n-bg.js /app/lanmap-i18n-bg.js
COPY lanmap-i18n-hu.js /app/lanmap-i18n-hu.js
COPY lanmap-i18n-sk.js /app/lanmap-i18n-sk.js
COPY lanmap-i18n-sl.js /app/lanmap-i18n-sl.js
COPY lanmap-i18n-ga.js /app/lanmap-i18n-ga.js
COPY lanmap-i18n-mt.js /app/lanmap-i18n-mt.js
COPY lanmap-i18n-uk.js /app/lanmap-i18n-uk.js
COPY lanmap-i18n-sq.js /app/lanmap-i18n-sq.js
COPY lanmap-i18n-is.js /app/lanmap-i18n-is.js
COPY lanmap-i18n-sr.js /app/lanmap-i18n-sr.js
COPY lanmap-i18n-es.js /app/lanmap-i18n-es.js
COPY lanmap-i18n-pt.js /app/lanmap-i18n-pt.js
COPY lanmap-i18n-hi.js /app/lanmap-i18n-hi.js
COPY lanmap-i18n-th.js /app/lanmap-i18n-th.js
COPY lanmap-i18n-ko.js /app/lanmap-i18n-ko.js
COPY lanmap-i18n-ja.js /app/lanmap-i18n-ja.js
# Seed for new installs (copied into /data/topology.json on first boot if absent): the demo map,
# never a real network.
COPY demo-topology.json /app/topology.seed.json

RUN mkdir -p /data && chmod +x /app/serve_map.py

ENV APP_DIR=/app \
    DATA_DIR=/data \
    TOPOLOGY_PATH=/data/topology.json \
    HOST=0.0.0.0 \
    PORT=8765 \
    SCAN_INTERVAL_SECONDS=300 \
    TZ=Europe/Helsinki

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${PORT:-8765}/api/ping', timeout=2)" || exit 1

CMD ["python3", "-u", "/app/serve_map.py"]
