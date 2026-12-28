#!/usr/bin/env bash
# Build the Debian/Ubuntu package (uses the system's Python 3).
#   build-deb.sh 5.41.0            z9_5.41.0_all.deb, for new installations: /opt/z9, /var/lib/z9, z9.service
#   build-deb.sh 5.41.0 lannoc     lannoc_5.41.0_all.deb, which updates an installation from before 5.41 where it is
# Neither installs next to the other, and neither moves anything (docs/RENAME-PLAN.md, batch 7).
set -euo pipefail

VERSION="$1"
NAME="${2:-z9}"
case "$NAME" in z9) OTHER=lannoc ;; lannoc) OTHER=z9 ;; *) echo "z9 or lannoc" >&2; exit 2 ;; esac
PKG_ROOT="$(mktemp -d)/${NAME}_${VERSION}_all"
OUT_DEB="${NAME}_${VERSION}_all.deb"

mkdir -p "${PKG_ROOT}/DEBIAN" "${PKG_ROOT}/opt/${NAME}" "${PKG_ROOT}/lib/systemd/system" "${PKG_ROOT}/var/lib/${NAME}"
cp -a serve_map.py sw.js *.html modules lang svg "${PKG_ROOT}/opt/${NAME}/"
for extra in manifest.json favicon.ico lannoc-agent.ico lannoc-icon.png icons; do
  if [ -e "$extra" ]; then cp -a "$extra" "${PKG_ROOT}/opt/${NAME}/"; fi
done
# Topology is user data, made in DATA_DIR; never package a sample network.
rm -f "${PKG_ROOT}/opt/${NAME}/topology-data.js"
sed -E "s#(/opt/|/var/lib/|StateDirectory=)z9#\1${NAME}#" deploy/linux/z9.service > "${PKG_ROOT}/lib/systemd/system/${NAME}.service"

cat > "${PKG_ROOT}/DEBIAN/control" <<EOF
Package: ${NAME}
Version: ${VERSION}
Section: net
Priority: optional
Architecture: all
Depends: python3 (>= 3.9), iproute2 | net-tools, iputils-ping
Recommends: python3-pymssql, openssh-client
Maintainer: Z9 Control Center <https://github.com/stsfin/lannoc>
Description: Z9 Control Center - self-hosted network map, monitoring and RMM
 Network map, router and switch monitoring, automation and remote management
 of computers, on your own server.
EOF

cat > "${PKG_ROOT}/DEBIAN/preinst" <<EOF
#!/bin/sh
set -e
if [ -f /opt/${OTHER}/serve_map.py ]; then
  echo "Z9 Control Center is already installed here in /opt/${OTHER}. Update it with ${OTHER}_${VERSION}_all.deb." >&2
  exit 1
fi
EOF
cat > "${PKG_ROOT}/DEBIAN/postinst" <<EOF
#!/bin/sh
set -e
if [ -d /run/systemd/system ]; then
  systemctl daemon-reload || true
  if [ -n "\$2" ]; then
    systemctl try-restart ${NAME}.service || true   # an update: the running server still has the old program
  else
    systemctl enable --now ${NAME}.service || true
  fi
fi
EOF
cat > "${PKG_ROOT}/DEBIAN/prerm" <<EOF
#!/bin/sh
set -e
if [ "\$1" = remove ]; then
  if [ -d /run/systemd/system ]; then systemctl disable --now ${NAME}.service || true; fi
  find /opt/${NAME} -name __pycache__ -type d -prune -exec rm -rf {} +
fi
EOF
chmod 0755 "${PKG_ROOT}/DEBIAN/preinst" "${PKG_ROOT}/DEBIAN/postinst" "${PKG_ROOT}/DEBIAN/prerm"

dpkg-deb --build --root-owner-group "${PKG_ROOT}" "${OUT_DEB}"
echo "Built ${OUT_DEB}"
