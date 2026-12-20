%{!?pkg_version: %define pkg_version 4.6.1}
%{!?src_dir: %define src_dir .}
%{!?_unitdir: %define _unitdir /usr/lib/systemd/system}

Name:           lannoc
Version:        %{pkg_version}
Release:        1
Summary:        LAN NOC — Self-Hosted Network Topology, Monitoring & Automation
License:        MIT
URL:            https://github.com/stsfin/lannoc
BuildArch:      noarch
Requires:       python3 >= 3.9, iproute, iputils

%description
Zero-dependency self-hosted LAN topology mapper, multi-vendor router/switch/cloud
monitor, visual automation flow builder, and local AI NOC Copilot.

%install
mkdir -p %{buildroot}/opt/lannoc %{buildroot}%{_unitdir} %{buildroot}/var/lib/lannoc
cp -a %{src_dir}/*.py %{src_dir}/*.js %{src_dir}/*.html %{src_dir}/*.css %{src_dir}/lang %{buildroot}/opt/lannoc/
rm -f %{buildroot}/opt/lannoc/topology-data.js
[ -f %{src_dir}/manifest.json ] && cp -a %{src_dir}/manifest.json %{buildroot}/opt/lannoc/ || true
[ -d %{src_dir}/icons ] && cp -a %{src_dir}/icons %{buildroot}/opt/lannoc/ || true
install -m 0644 %{src_dir}/deploy/linux/lannoc.service %{buildroot}%{_unitdir}/lannoc.service

%files
/opt/lannoc
%{_unitdir}/lannoc.service
%dir /var/lib/lannoc

%post
if command -v systemctl >/dev/null 2>&1; then
  systemctl daemon-reload || true
  systemctl enable --now lannoc.service || true
fi

%preun
if [ "$1" = "0" ] && command -v systemctl >/dev/null 2>&1; then
  systemctl disable --now lannoc.service || true
fi

%postun
if [ "$1" -ge 1 ] && command -v systemctl >/dev/null 2>&1; then
  systemctl try-restart lannoc.service || true
fi
