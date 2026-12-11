Name:           lannoc
Version:        4.5.9
Release:        1%{?dist}
Summary:        LAN NOC — Self-Hosted Network Topology, Monitoring & Automation
License:        MIT
URL:            https://github.com/stsfin/lannoc
BuildArch:      noarch
Requires:       python3 >= 3.8, iproute, iputils

%description
Zero-dependency self-hosted LAN topology mapper, multi-vendor router/switch/cloud
monitor, visual automation flow builder, and local AI NOC Copilot.

%install
mkdir -p %{buildroot}/opt/lannoc %{buildroot}%{_unitdir} %{buildroot}/var/lib/lannoc
cp -a *.py *.js *.html %{buildroot}/opt/lannoc/
install -m 0644 deploy/linux/lannoc.service %{buildroot}%{_unitdir}/lannoc.service

%files
/opt/lannoc
%{_unitdir}/lannoc.service
%dir /var/lib/lannoc

%post
%systemd_post lannoc.service

%preun
%systemd_preun lannoc.service

%postun
%systemd_postun_with_restart lannoc.service
