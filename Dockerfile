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
COPY lannoc_services.py /app/lannoc_services.py
COPY lannoc_ops.py /app/lannoc_ops.py
COPY lannoc_noc_features.py /app/lannoc_noc_features.py
COPY lannoc_vendor_clients.py /app/lannoc_vendor_clients.py
COPY lannoc_v23_features.py /app/lannoc_v23_features.py
COPY lannoc_v24_features.py /app/lannoc_v24_features.py
COPY lannoc_v25_features.py /app/lannoc_v25_features.py
COPY lannoc_v26_features.py /app/lannoc_v26_features.py
COPY lannoc_v28_features.py /app/lannoc_v28_features.py
COPY lannoc_v29_features.py /app/lannoc_v29_features.py
COPY lannoc_ansible.py /app/lannoc_ansible.py
COPY rmm_client.py /app/rmm_client.py
COPY azure_client.py /app/azure_client.py
COPY fiber_ont_client.py /app/fiber_ont_client.py
COPY lannoc_v33_features.py /app/lannoc_v33_features.py
COPY pg_client.py /app/pg_client.py
COPY sqlite_client.py /app/sqlite_client.py
COPY mysql_client.py /app/mysql_client.py
COPY mssql_client.py /app/mssql_client.py
COPY business_mode.py /app/business_mode.py
COPY lannoc_v35_features.py /app/lannoc_v35_features.py
COPY lannoc_git_backup.py /app/lannoc_git_backup.py
COPY gcp_client.py /app/gcp_client.py
COPY lannoc_v37_features.py /app/lannoc_v37_features.py
COPY router_fw_client.py /app/router_fw_client.py
COPY lannoc_v38_features.py /app/lannoc_v38_features.py
COPY lannoc_v39_features.py /app/lannoc_v39_features.py
COPY lannoc_self_update.py /app/lannoc_self_update.py
COPY lannoc_v40_features.py /app/lannoc_v40_features.py
COPY lannoc_v41_features.py /app/lannoc_v41_features.py
COPY lannoc_v42_features.py /app/lannoc_v42_features.py
COPY lannoc_v43_features.py /app/lannoc_v43_features.py
COPY lannoc_v44_features.py /app/lannoc_v44_features.py
COPY lannoc_v45_features.py /app/lannoc_v45_features.py
COPY lannoc_v46_features.py /app/lannoc_v46_features.py
COPY lannoc_v47_features.py /app/lannoc_v47_features.py
COPY lannoc_*.py /app/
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
COPY lannoc-viz.js /app/lannoc-viz.js
COPY lannoc-live.js /app/lannoc-live.js
COPY lannoc-pro.js /app/lannoc-pro.js
COPY lannoc-noc-plus.js /app/lannoc-noc-plus.js
COPY lannoc-v24.js /app/lannoc-v24.js
COPY lannoc-v25.js /app/lannoc-v25.js
COPY lannoc-v26.js /app/lannoc-v26.js
COPY lannoc-v28.js /app/lannoc-v28.js
COPY lannoc-v29.js /app/lannoc-v29.js
COPY lannoc-ansible.js /app/lannoc-ansible.js
COPY lannoc-rmm.js /app/lannoc-rmm.js
COPY lannoc-azure.js /app/lannoc-azure.js
COPY lannoc-fiber.js /app/lannoc-fiber.js
COPY lannoc-v33.js /app/lannoc-v33.js
COPY lannoc-business.js /app/lannoc-business.js
COPY lannoc-v35.js /app/lannoc-v35.js
COPY lannoc-gcp.js /app/lannoc-gcp.js
COPY lannoc-v38.js /app/lannoc-v38.js
COPY lannoc-v39.js /app/lannoc-v39.js
COPY lannoc-v40.js /app/lannoc-v40.js
COPY lannoc-v41.js /app/lannoc-v41.js
COPY lannoc-v42.js /app/lannoc-v42.js
COPY lannoc-v43.js /app/lannoc-v43.js
COPY lannoc-v44.js /app/lannoc-v44.js
COPY lannoc-v45.js /app/lannoc-v45.js
COPY lannoc-v46.js /app/lannoc-v46.js
COPY lannoc-v47.js /app/lannoc-v47.js
COPY lannoc-*.js /app/
COPY sw.js /app/sw.js
COPY lannoc-media.js /app/lannoc-media.js
COPY lannoc-dirigera.js /app/lannoc-dirigera.js
COPY lannoc-hue.js /app/lannoc-hue.js
COPY lannoc-ha.js /app/lannoc-ha.js
COPY lannoc-rack.js /app/lannoc-rack.js
COPY lannoc-merge.js /app/lannoc-merge.js
COPY lannoc-flyby.js /app/lannoc-flyby.js
COPY lannoc-replay.js /app/lannoc-replay.js
COPY lannoc-onboarding.js /app/lannoc-onboarding.js
COPY demo-topology.json /app/demo-topology.json
COPY manifest.json /app/manifest.json
COPY lannoc-extras.css /app/lannoc-extras.css
COPY lannoc-i18n.js /app/lannoc-i18n.js
COPY lannoc-i18n-en.js /app/lannoc-i18n-en.js
COPY lannoc-i18n-fi.js /app/lannoc-i18n-fi.js
COPY lannoc-i18n-sv.js /app/lannoc-i18n-sv.js
COPY lannoc-i18n-de.js /app/lannoc-i18n-de.js
COPY lannoc-i18n-fr.js /app/lannoc-i18n-fr.js
COPY lannoc-i18n-cs.js /app/lannoc-i18n-cs.js
COPY lannoc-i18n-it.js /app/lannoc-i18n-it.js
COPY lannoc-i18n-pl.js /app/lannoc-i18n-pl.js
COPY lannoc-i18n-et.js /app/lannoc-i18n-et.js
COPY lannoc-i18n-lv.js /app/lannoc-i18n-lv.js
COPY lannoc-i18n-lt.js /app/lannoc-i18n-lt.js
COPY lannoc-i18n-nb.js /app/lannoc-i18n-nb.js
COPY lannoc-i18n-da.js /app/lannoc-i18n-da.js
COPY lannoc-i18n-nl.js /app/lannoc-i18n-nl.js
COPY lannoc-i18n-el.js /app/lannoc-i18n-el.js
COPY lannoc-i18n-bg.js /app/lannoc-i18n-bg.js
COPY lannoc-i18n-hu.js /app/lannoc-i18n-hu.js
COPY lannoc-i18n-sk.js /app/lannoc-i18n-sk.js
COPY lannoc-i18n-sl.js /app/lannoc-i18n-sl.js
COPY lannoc-i18n-ga.js /app/lannoc-i18n-ga.js
COPY lannoc-i18n-mt.js /app/lannoc-i18n-mt.js
COPY lannoc-i18n-uk.js /app/lannoc-i18n-uk.js
COPY lannoc-i18n-sq.js /app/lannoc-i18n-sq.js
COPY lannoc-i18n-is.js /app/lannoc-i18n-is.js
COPY lannoc-i18n-sr.js /app/lannoc-i18n-sr.js
COPY lannoc-i18n-es.js /app/lannoc-i18n-es.js
COPY lannoc-i18n-pt.js /app/lannoc-i18n-pt.js
COPY lannoc-i18n-hi.js /app/lannoc-i18n-hi.js
COPY lannoc-i18n-th.js /app/lannoc-i18n-th.js
COPY lannoc-i18n-ko.js /app/lannoc-i18n-ko.js
COPY lannoc-i18n-ja.js /app/lannoc-i18n-ja.js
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
