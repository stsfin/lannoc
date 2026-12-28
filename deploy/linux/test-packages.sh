#!/usr/bin/env bash
# Installs, updates and removes the built packages on this computer. Only for a throwaway one: GitHub's build runs it.
#   test-packages.sh <folder with the packages> <version>
set -Eeuo pipefail
LOG="$(mktemp)"; exec 3>&1 > >(tee "$LOG") 2>&1
# GitHub shows ::error:: to everybody, the log only to people who are signed in.
failed() { sleep 1; echo "::error::line $1 (exit $2): $(tail -n 8 "$LOG" | cut -c1-250 | tr -d "\r%" | tr "\n" "|")" >&3; exit 1; }
trap 'failed "$LINENO" "$?"' ERR
PKGS="$(cd "$1" && pwd)"; V="$2"; OLD=5.40.0   # the last version that had only the old names
say() { echo "=== $*"; }
up() { for _ in $(seq 60); do curl -fsS -m 2 http://127.0.0.1:8765/api/ping >/dev/null 2>&1 && return 0; sleep 0.5; done
       systemctl status "$1" --no-pager || true; journalctl -u "$1" --no-pager | tail -30; return 1; }
not() { if "$@"; then echo "should have failed: $*" >&2; return 1; fi; }   # set -e does not look at "! command"
pid() { systemctl show -p MainPID --value "$1"; }
apt_in() { sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "$1"; }

say "an installation from before the new names"
curl -fsSL -o "/tmp/lannoc_${OLD}_all.deb" "https://github.com/stsfin/lannoc/releases/download/v${OLD}/lannoc_${OLD}_all.deb"
apt_in "/tmp/lannoc_${OLD}_all.deb"; up lannoc
# The map is kept, with a line more than a new one has. The token is made anew at every start, in the folder that is in use.
echo | sudo tee -a /var/lib/lannoc/topology.json >/dev/null
map() { sudo sha256sum /var/lib/lannoc/topology.json; }
MAP="$(map)"; TOKEN="$(sudo cat /var/lib/lannoc/setup-token.txt)"; BEFORE="$(pid lannoc)"

say "the package for new installations leaves it alone"
not apt_in "$PKGS/z9_${V}_all.deb"
sudo dpkg --remove --force-remove-reinstreq z9 >/dev/null 2>&1 || true
up lannoc; test "$(pid lannoc)" = "$BEFORE"; test ! -e /opt/z9/serve_map.py

say "its update keeps the folders, the service and the data, and starts the new program"
apt_in "$PKGS/lannoc_${V}_all.deb"; up lannoc
test "$(pid lannoc)" != "$BEFORE"; test "$(map)" = "$MAP"; test "$(sudo cat /var/lib/lannoc/setup-token.txt)" != "$TOKEN"; test ! -e /opt/z9; test ! -e /var/lib/z9
grep -q "APP_VERSION = \"" /opt/lannoc/serve_map.py; test -z "$(find /opt/lannoc/modules -name 'lannoc_*.py')"

say "removing it stops it and keeps the data"
sudo apt-get remove -y -qq lannoc
not systemctl is-active --quiet lannoc; test ! -e /opt/lannoc; test "$(map)" = "$MAP"

say "a new installation has the new names"
apt_in "$PKGS/z9_${V}_all.deb"; up z9
test -f /opt/z9/serve_map.py; sudo test -s /var/lib/z9/setup-token.txt; systemctl is-enabled z9
CODE="$(sudo DATA_DIR=/var/lib/z9 python3 /opt/z9/serve_map.py --break-glass)"; case "$CODE" in *bg_*) ;; *) echo "no emergency code"; false ;; esac
not apt_in "$PKGS/lannoc_${V}_all.deb"
sudo dpkg --remove --force-remove-reinstreq lannoc >/dev/null 2>&1 || true
sudo apt-get remove -y -qq z9; not systemctl is-active --quiet z9; test ! -e /opt/z9

say "the .rpm packages, without systemd"
# With dnf: rpm 6 (new Fedora) refuses packages without a signature when it is asked itself, and ours have none.
docker run --rm -v "$PKGS:/p:ro" fedora:latest sh -euxc "
  not() { if \"\$@\"; then exit 1; fi; }
  if dnf -yq install /p/z9-${V}-1.noarch.rpm; then echo 'RESULT dnf install works without an option'; else
    dnf -yq --no-gpgchecks install /p/z9-${V}-1.noarch.rpm; echo 'RESULT dnf install needs --no-gpgchecks'; fi
  test -f /opt/z9/serve_map.py; test -d /var/lib/z9; grep -q /var/lib/z9 /usr/lib/systemd/system/z9.service
  not dnf -yq --no-gpgchecks install /p/lannoc-${V}-1.noarch.rpm; test ! -e /opt/lannoc/serve_map.py
  dnf -yq remove z9; test ! -e /opt/z9
  dnf -yq --no-gpgchecks install /p/lannoc-${V}-1.noarch.rpm; grep -q /var/lib/lannoc /usr/lib/systemd/system/lannoc.service
  not dnf -yq --no-gpgchecks install /p/z9-${V}-1.noarch.rpm; test ! -e /opt/z9/serve_map.py; rpm -q lannoc"
sleep 1; echo "::notice::Fedora: $(grep '^RESULT' "$LOG")" >&3
say "all passed"
