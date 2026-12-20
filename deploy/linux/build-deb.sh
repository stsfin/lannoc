#!/usr/bin/env bash
# Build a lightweight (~1.5 MB) native Debian/Ubuntu .deb package for LAN NOC (uses system Python 3).
set -euo pipefail

VERSION="${1:-4.6.0}"
ARCH="all"
PKG_ROOT="$(mktemp -d)/lannoc_${VERSION}_${ARCH}"
OUT_DEB="lannoc_${VERSION}_${ARCH}.deb"

mkdir -p "${PKG_ROOT}/DEBIAN" "${PKG_ROOT}/opt/lannoc" "${PKG_ROOT}/lib/systemd/system" "${PKG_ROOT}/var/lib/lannoc"

# Copy application files (zero external pip dependencies)
cp -a serve_map.py sw.js *.html *.css core map iot integrations automation security rmm lang "${PKG_ROOT}/opt/lannoc/"
for extra in demo-topology.json manifest.json favicon.ico lannoc-agent.ico z9-logo.svg z9-favicon.svg z9-wordmark.svg; do
  [ -f "$extra" ] && cp -a "$extra" "${PKG_ROOT}/opt/lannoc/"
done
# Topology is user data, generated at runtime from DATA_DIR; never package a sample network.
rm -f "${PKG_ROOT}/opt/lannoc/topology-data.js"
[ -d icons ] && cp -a icons "${PKG_ROOT}/opt/lannoc/"
cp -a deploy/linux/lannoc.service "${PKG_ROOT}/lib/systemd/system/lannoc.service"

cat > "${PKG_ROOT}/DEBIAN/control" <<EOF
Package: lannoc
Version: ${VERSION}
Section: net
Priority: optional
Architecture: ${ARCH}
Depends: python3 (>= 3.9), iproute2 | net-tools, iputils-ping
Maintainer: LAN NOC <https://github.com/stsfin/lannoc>
Description: LAN NOC — Self-hosted Network Topology, Monitoring & Automation
 Zero-dependency self-hosted LAN topology mapper, switch/router/cloud controller
 monitor, visual automation flow builder, and local AI NOC Copilot.
EOF

cat > "${PKG_ROOT}/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
mkdir -p /var/lib/lannoc
if command -v systemctl >/dev/null 2>&1; then
  systemctl daemon-reload || true
  systemctl enable --now lannoc.service || true
fi
EOF
chmod 0755 "${PKG_ROOT}/DEBIAN/postinst"

dpkg-deb --build --root-owner-group "${PKG_ROOT}" "${OUT_DEB}"
echo "Built ${OUT_DEB}"
