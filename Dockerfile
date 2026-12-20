FROM python:3.12-alpine

# Install iputils (ICMP ping), iproute2 (`ip neigh` / `ip addr`), and openssh-client + sshpass for Windows Server PowerShell metrics
RUN apk add --no-cache iputils iproute2 tzdata openssh-client sshpass

WORKDIR /app

ARG BUILD_BRANCH=""
ARG BUILD_SHA=""
ENV LANNOC_BUILD_BRANCH=${BUILD_BRANCH}
ENV LANNOC_BUILD_SHA=${BUILD_SHA}

# Copy daemon, vendor clients, backend modules, and interactive web UI
COPY serve_map.py business_mode.py cert_domain_tracker.py report_mailer.py nokia_sros_mib.py /app/
COPY *_client.py /app/
COPY lannoc_*.py /app/
# Agents handed out by the server: the network probe (/api/v52/probe/script) and the Python RMM agent.
COPY lannoc-agent.py lannoc-rmm-agent.py /app/
# Tray icon the Windows agent installer downloads from the server.
COPY lannoc-agent.ico /app/lannoc-agent.ico
COPY network-map.html setup.html mobile.html /app/
COPY lannoc-*.js sw.js /app/
COPY lang/ /app/lang/
COPY demo-topology.json manifest.json lannoc-extras.css favicon.ico z9-logo.svg z9-favicon.svg z9-wordmark.svg /app/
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
