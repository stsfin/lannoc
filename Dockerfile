FROM python:3.12-alpine

# iputils (ICMP ping), iproute2 (`ip neigh` / `ip addr`), openssh-client + sshpass (Windows Server PowerShell metrics), openssl (Google Cloud service accounts), iperf3 (LAN speed test)
RUN apk add --no-cache iputils iproute2 tzdata openssh-client sshpass openssl iperf3

# pymssql: Business Mode on Microsoft SQL Server. Only the ready-made builds whose checksums are listed.
COPY deploy/docker/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --root-user-action=ignore --only-binary=:all: --require-hashes -r /tmp/requirements.txt && rm /tmp/requirements.txt

WORKDIR /app

ARG BUILD_BRANCH=""
ARG BUILD_SHA=""
ENV LANNOC_BUILD_BRANCH=${BUILD_BRANCH}
ENV LANNOC_BUILD_SHA=${BUILD_SHA}

# Copy entrypoint, modular backend/frontend directories, language packs, and static web assets
COPY serve_map.py /app/
COPY modules/ /app/modules/
COPY lang/ /app/lang/
COPY svg/ /app/svg/
# Tray / desktop icons the Windows and macOS agent installers download from the server.
COPY lannoc-agent.ico lannoc-icon.png /app/
COPY network-map.html setup.html mobile.html sw.js /app/
COPY manifest.json lannoc-extras.css favicon.ico /app/
# Seed for new installs (copied into /data/topology.json on first boot if absent): the demo map,
# never a real network.
COPY modules/demo/demo-topology.json /app/topology.seed.json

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
