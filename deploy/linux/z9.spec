# rpmbuild -bb z9.spec --define "pkg_version 5.41.0" --define "src_dir <repository>"
#   --define "pkg_name lannoc" makes the package that updates an installation from before 5.41 where it is.
%{!?pkg_version: %define pkg_version 0.0.0}
%{!?pkg_name: %define pkg_name z9}
%{!?src_dir: %define src_dir .}
%{!?_unitdir: %define _unitdir /usr/lib/systemd/system}
%if "%{pkg_name}" == "z9"
%define other_name lannoc
%else
%define other_name z9
%endif

Name:           %{pkg_name}
Version:        %{pkg_version}
Release:        1
Summary:        Z9 Control Center - self-hosted network map, monitoring and RMM
License:        MIT
URL:            https://github.com/stsfin/lannoc
BuildArch:      noarch
Requires:       python3 >= 3.9, iproute, iputils
Requires(preun): findutils
Recommends:     python3-pymssql
Recommends:     openssh-clients

%description
Network map, router and switch monitoring, automation and remote management
of computers, on your own server.

%install
mkdir -p %{buildroot}/opt/%{name} %{buildroot}%{_unitdir} %{buildroot}/var/lib/%{name}
cp -a %{src_dir}/serve_map.py %{src_dir}/sw.js %{src_dir}/*.html %{src_dir}/modules %{src_dir}/lang %{src_dir}/svg %{buildroot}/opt/%{name}/
for extra in manifest.json favicon.ico lannoc-agent.ico lannoc-icon.png icons; do
  if [ -e %{src_dir}/$extra ]; then cp -a %{src_dir}/$extra %{buildroot}/opt/%{name}/; fi
done
rm -f %{buildroot}/opt/%{name}/topology-data.js
sed -E 's#(/opt/|/var/lib/|StateDirectory=)z9#\1%{name}#' %{src_dir}/deploy/linux/z9.service > %{buildroot}%{_unitdir}/%{name}.service
chmod 0644 %{buildroot}%{_unitdir}/%{name}.service

%files
/opt/%{name}
%{_unitdir}/%{name}.service
%dir /var/lib/%{name}

%pre
if [ -f /opt/%{other_name}/serve_map.py ]; then
  echo "Z9 Control Center is already installed here in /opt/%{other_name}. Update it with %{other_name}-%{version}-1.noarch.rpm." >&2
  exit 1
fi

%post
if [ "$1" = "1" ] && [ -d /run/systemd/system ]; then
  systemctl daemon-reload || true
  systemctl enable --now %{name}.service || true
fi

%preun
if [ "$1" = "0" ]; then
  if [ -d /run/systemd/system ]; then systemctl disable --now %{name}.service || true; fi
  find /opt/%{name} -name __pycache__ -type d -prune -exec rm -rf {} + || true
fi

%postun
if [ "$1" -ge 1 ] && [ -d /run/systemd/system ]; then
  systemctl daemon-reload || true
  systemctl try-restart %{name}.service || true
fi
