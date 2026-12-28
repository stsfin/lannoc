"""Z9 Control Center: the firewall scripts behind "Isolate host" and "Restore network".

An isolated endpoint reaches only the Z9 Control Center servers its agent reports to (and the DNS servers it uses, for
their names). The addresses come from the agent's own configuration on the endpoint, never from the address a browser
happens to use, and the script puts everything back when the server cannot be reached afterwards: an endpoint that is
cut off from Z9 Control Center could not be restored from it.
"""
from __future__ import annotations

ISOLATE_TIMEOUT_SEC = 120

# --- Windows ----------------------------------------------------------------------------------------------------------
# Blocking by default is not enough: programs with an allow rule of their own would still get out, and open ports (SMB,
# Remote Desktop) would stay open. So allowed inbound rules are switched off, and block rules (which win over allow
# rules) cover every address except the servers, and every other port of the servers.
_WIN_COMMON = r"""$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
$z9State = Join-Path $env:ProgramData 'LAN-NOC-Agent\z9_isolate.json'
function Z9Restore {
  Get-NetFirewallRule -DisplayName 'Z9_Isolate_*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
  if (Test-Path -LiteralPath $z9State) {
    foreach ($p in @(Get-Content -LiteralPath $z9State -Raw | ConvertFrom-Json)) {
      Set-NetFirewallProfile -Name $p.Name -Enabled $p.Enabled -DefaultInboundAction $p.In -DefaultOutboundAction $p.Out -AllowInboundRules $p.Rules
    }
    Remove-Item -LiteralPath $z9State -Force
  } else {
    Set-NetFirewallProfile -All -DefaultOutboundAction Allow -AllowInboundRules NotConfigured
  }
}
"""

_WIN_RESTORE = _WIN_COMMON + r"""Z9Restore
if (Get-NetFirewallRule -DisplayName 'Z9_Isolate_*' -ErrorAction SilentlyContinue) { throw 'The isolation rules could not be removed' }
Write-Output 'OK:unisolated'
"""

_WIN_ISOLATE = _WIN_COMMON + r"""if (-not $script:_lmCfg) { throw 'Agent config not found' }
function Z9Num([string]$a) { $b = ([Net.IPAddress]::Parse($a)).GetAddressBytes(); [array]::Reverse($b); New-Object Numerics.BigInteger (,[byte[]]($b + [byte]0)) }
function Z9Ip([Numerics.BigInteger]$n, [int]$len) { $b = $n.ToByteArray(); $r = New-Object byte[] $len; for ($i = 0; $i -lt $len -and $i -lt $b.Length; $i++) { $r[$len - 1 - $i] = $b[$i] }; (New-Object Net.IPAddress (,$r)).ToString() }
# Every address outside the given (from, to) pairs, as "from-to" ranges.
function Z9Gaps($pairs, [int]$len) {
  $max = [Numerics.BigInteger]::Pow(2, 8 * $len) - 1; $cur = [Numerics.BigInteger]::Zero; $out = @()
  foreach ($p in @($pairs | Sort-Object { $_.F })) { if ($p.F -gt $cur) { $out += (Z9Ip $cur $len) + '-' + (Z9Ip ($p.F - 1) $len) }; if ($p.T -ge $cur) { $cur = $p.T + 1 } }
  if ($cur -le $max) { $out += (Z9Ip $cur $len) + '-' + (Z9Ip $max $len) }
  $out
}
function Z9Ports($allowed) {
  $cur = 0; $out = @()
  foreach ($p in @($allowed | Sort-Object -Unique)) { if ($p -gt $cur) { $out += "$cur-$($p - 1)" }; $cur = $p + 1 }
  if ($cur -le 65535) { $out += "$cur-65535" }
  $out
}
function Z9Rule([string]$n, [hashtable]$h) { New-NetFirewallRule -DisplayName "Z9_Isolate_$n" -Direction Outbound @h | Out-Null }
$srv = @(); $tcp = @{}; $udp = @{}
foreach ($u in @($script:_lmCfg.server) + @($script:_lmCfg.failover_urls)) {
  if (-not $u) { continue }
  $x = [Uri][string]$u; $lit = $null
  if ([Net.IPAddress]::TryParse($x.DnsSafeHost, [ref]$lit)) { $ips = @($lit) } else { try { $ips = @([Net.Dns]::GetHostAddresses($x.DnsSafeHost)) } catch { $ips = @() } }
  foreach ($ip in $ips) { $a = $ip.ToString(); $srv += @{ A = $a; P = $x.Port }; $tcp[$a] = @($tcp[$a]) + $x.Port }
}
if (-not $srv.Count) { throw 'The address of the Z9 Control Center server could not be found' }
$dns = @(Get-DnsClientServerAddress -ErrorAction SilentlyContinue | ForEach-Object { $_.ServerAddresses } | Where-Object { $_ -and $_ -notlike 'fec0:*' -and $_ -notlike '127.*' -and $_ -ne '::1' } | Select-Object -Unique)
foreach ($a in $dns) { $a = ([Net.IPAddress]::Parse(($a -replace '%.*$', ''))).ToString(); $tcp[$a] = @($tcp[$a]) + 53; $udp[$a] = @($udp[$a]) + 53 }
if (-not (Test-Path -LiteralPath $z9State)) {
  New-Item -ItemType Directory -Force -Path (Split-Path $z9State) | Out-Null
  $prev = @(Get-NetFirewallProfile | ForEach-Object { @{ Name = [string]$_.Name; Enabled = [string]$_.Enabled; In = [string]$_.DefaultInboundAction; Out = [string]$_.DefaultOutboundAction; Rules = [string]$_.AllowInboundRules } })
  ConvertTo-Json -InputObject $prev -Compress | Set-Content -LiteralPath $z9State -Encoding UTF8
}
try {
  Get-NetFirewallRule -DisplayName 'Z9_Isolate_*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
  $v4 = @(); $v6 = @(); $i = 0
  foreach ($a in $tcp.Keys) {
    $i++; $n = Z9Num $a; $t = @($tcp[$a] | Where-Object { $_ }); $d = @($udp[$a] | Where-Object { $_ })
    if ($a.Contains(':')) { $v6 += @{ F = $n; T = $n } } else { $v4 += @{ F = $n; T = $n } }
    Z9Rule "AllowTcp$i" @{ Action = 'Allow'; Protocol = 'TCP'; RemoteAddress = $a; RemotePort = $t }
    Z9Rule "BlockTcp$i" @{ Action = 'Block'; Protocol = 'TCP'; RemoteAddress = $a; RemotePort = (Z9Ports $t) }
    if ($d.Count) { Z9Rule "AllowUdp$i" @{ Action = 'Allow'; Protocol = 'UDP'; RemoteAddress = $a; RemotePort = $d }
      Z9Rule "BlockUdp$i" @{ Action = 'Block'; Protocol = 'UDP'; RemoteAddress = $a; RemotePort = (Z9Ports $d) }
    } else { Z9Rule "BlockUdp$i" @{ Action = 'Block'; Protocol = 'UDP'; RemoteAddress = $a } }
  }
  # Keeps the lease of the address: DHCP by broadcast, nothing else to the broadcast address.
  $n = Z9Num '255.255.255.255'; $v4 += @{ F = $n; T = $n }
  Z9Rule 'AllowDhcp' @{ Action = 'Allow'; Protocol = 'UDP'; LocalPort = 68; RemotePort = 67; RemoteAddress = '255.255.255.255' }
  Z9Rule 'BlockBroadcast' @{ Action = 'Block'; Protocol = 'UDP'; RemoteAddress = '255.255.255.255'; RemotePort = (Z9Ports @(67)) }
  if ($v6.Count) {
    # A server on IPv6 needs neighbour discovery on the local link, but nothing else there.
    foreach ($r in @('fe80::', 'febf:ffff:ffff:ffff:ffff:ffff:ffff:ffff'), @('ff02::', 'ff02:ffff:ffff:ffff:ffff:ffff:ffff:ffff')) {
      $v6 += @{ F = (Z9Num $r[0]); T = (Z9Num $r[1]) }
      Z9Rule 'BlockLinkTcp' @{ Action = 'Block'; Protocol = 'TCP'; RemoteAddress = ($r -join '-') }
      Z9Rule 'BlockLinkUdp' @{ Action = 'Block'; Protocol = 'UDP'; RemoteAddress = ($r -join '-'); RemotePort = (Z9Ports @(547)) }
    }
  }
  Z9Rule 'Block4' @{ Action = 'Block'; RemoteAddress = @(Z9Gaps $v4 4) }
  Z9Rule 'Block6' @{ Action = 'Block'; RemoteAddress = @(Z9Gaps $v6 16) }
  Set-NetFirewallProfile -All -Enabled True -DefaultInboundAction Block -DefaultOutboundAction Block -AllowInboundRules False
  $bad = @(Get-NetFirewallProfile -PolicyStore ActiveStore | Where-Object { [string]$_.Enabled -ne 'True' -or [string]$_.DefaultOutboundAction -ne 'Block' -or [string]$_.AllowInboundRules -ne 'False' })
  if ($bad.Count) { throw 'A group policy decides the firewall settings of this computer, so it cannot be isolated' }
  $up = $false
  for ($k = 0; $k -lt 3 -and -not $up; $k++) { foreach ($s in $srv) { if ($up) { break }
    $c = New-Object Net.Sockets.TcpClient ([Net.IPAddress]::Parse($s.A).AddressFamily)
    try { $up = $c.ConnectAsync([Net.IPAddress]::Parse($s.A), $s.P).Wait(6000) } catch {} finally { $c.Close() } } }
  if (-not $up) { throw 'The Z9 Control Center server cannot be reached while isolated' }
} catch {
  $why = $_.Exception.Message
  Z9Restore
  [Console]::Error.WriteLine("Not isolated, the network is back as it was: $why")
  exit 1
}
Write-Output ('OK:isolated, allowed: ' + (($srv | ForEach-Object { $_.A + ' port ' + $_.P }) -join ', '))
"""

# --- Linux and macOS --------------------------------------------------------------------------------------------------
_SH_SERVERS = r"""CFG=""
for c in /etc/lannoc-agent/config.json /etc/lannoc-rmm/config.json "/Library/Application Support/LAN-NOC/agent.json"; do [ -f "$c" ] && { CFG="$c"; break; }; done
[ -n "$CFG" ] || { echo 'Agent config not found' >&2; exit 1; }
J=$(tr -d '\n\r' < "$CFG")
URLS="$(printf '%s' "$J" | sed -n 's/.*"server"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p') $(printf '%s' "$J" | sed -n 's/.*"failover_urls"[[:space:]]*:[[:space:]]*\[\([^]]*\)\].*/\1/p' | tr -d '"' | tr ',' ' ')"
z9_ips() {
  case "$1" in *:*) echo "$1"; return ;; *[!0-9.]*) ;; *) echo "$1"; return ;; esac
  if command -v getent >/dev/null 2>&1; then getent ahosts "$1" | awk '{print $1}' | sort -u
  else dscacheutil -q host -a name "$1" | awk '/^ip(v6)?_address/{print $2}'; fi
}
SRV=""
for u in $URLS; do
  hp=${u#*://}; hp=${hp%%/*}; hp=${hp##*@}
  case "$hp" in \[*) h=${hp#[}; h=${h%%]*}; p=${hp##*]}; p=${p#:} ;; *:*) h=${hp%%:*}; p=${hp##*:} ;; *) h=$hp; p="" ;; esac
  [ -n "$p" ] || case "$u" in http://*) p=80 ;; *) p=443 ;; esac
  case "$p" in *[!0-9]*) continue ;; esac
  for ip in $(z9_ips "$h"); do SRV="$SRV $ip,$p"; done
done
[ -n "$SRV" ] || { echo 'The address of the Z9 Control Center server could not be found' >&2; exit 1; }
DNS=$(cat /run/systemd/resolve/resolv.conf /etc/resolv.conf 2>/dev/null | awk '$1=="nameserver" && $2 !~ /^127\./ && $2 != "::1" {sub(/%.*/,"",$2); print $2}' | sort -u)
z9_open() {
  if command -v bash >/dev/null 2>&1; then ( bash -c 'exec 3<>"/dev/tcp/$0/$1"' "$1" "$2" 2>/dev/null & P=$!; ( sleep 6; kill $P ) >/dev/null 2>&1 & W=$!; wait $P; R=$?; kill $W 2>/dev/null; exit $R )
  elif command -v nc >/dev/null 2>&1; then nc -z -w 6 "$1" "$2" >/dev/null 2>&1
  else python3 -c 'import socket,sys; socket.create_connection((sys.argv[1], int(sys.argv[2])), 6)' "$1" "$2" 2>/dev/null; fi
}
z9_reach() { for _try in 1 2 3; do for s in $SRV; do z9_open "${s%,*}" "${s##*,}" && return 0; done; sleep 1; done; return 1; }
"""

_SH_LINUX_CLEAR = r"""z9_clear() {
  command -v nft >/dev/null 2>&1 && nft delete table inet z9_isolate 2>/dev/null
  for T in iptables ip6tables; do
    command -v $T >/dev/null 2>&1 || continue
    for C in INPUT OUTPUT FORWARD; do while $T -t mangle -D $C -j Z9_ISO_$C 2>/dev/null; do :; done; $T -t mangle -F Z9_ISO_$C 2>/dev/null; $T -t mangle -X Z9_ISO_$C 2>/dev/null; done
    while $T -D OUTPUT -j Z9_ISOLATE 2>/dev/null; do :; done; $T -F Z9_ISOLATE 2>/dev/null; $T -X Z9_ISOLATE 2>/dev/null
  done
  return 0
}
"""

# DHCP and DHCPv6 stay open, so that the endpoint keeps its addresses, and so do neighbour discovery and the multicast
# reports (130, 131, 143) without which a switch may stop passing it on.
# nftables when the endpoint has it: one table of its own for IPv4 and IPv6, loaded in one go, that leaves the rules of
# Docker, Kubernetes and the distribution alone. Else iptables and ip6tables, in the mangle table for the same reason.
_LINUX_ISOLATE = _SH_LINUX_CLEAR + _SH_SERVERS + r"""ERR=$(mktemp); trap 'rm -f "$ERR"' EXIT
z9_nft() {
  command -v nft >/dev/null 2>&1 || return 1
  I=""; O=""
  for s in $SRV; do ip=${s%,*}; p=${s##*,}; case "$ip" in *:*) F=ip6 ;; *) F=ip ;; esac
    O="$O $F daddr $ip tcp dport $p accept;"; I="$I $F saddr $ip tcp sport $p ct state established accept;"; done
  for ip in $DNS; do case "$ip" in *:*) F=ip6 ;; *) F=ip ;; esac
    O="$O $F daddr $ip udp dport 53 accept; $F daddr $ip tcp dport 53 accept;"; I="$I $F saddr $ip udp sport 53 ct state established accept; $F saddr $ip tcp sport 53 ct state established accept;"; done
  nft -f - 2>"$ERR" <<EOF
table inet z9_isolate
delete table inet z9_isolate
table inet z9_isolate {
  chain input { type filter hook input priority -150; policy drop; iifname "lo" accept; $I udp sport 67 udp dport 68 accept; ip6 saddr fe80::/10 udp sport 547 udp dport 546 accept; icmpv6 type { nd-neighbor-solicit, nd-neighbor-advert, nd-router-advert, 130 } accept; }
  chain output { type filter hook output priority -150; policy drop; oifname "lo" accept; $O udp sport 68 udp dport 67 accept; ip6 daddr { ff02::1:2, fe80::/10 } udp sport 546 udp dport 547 accept; icmpv6 type { nd-neighbor-solicit, nd-neighbor-advert, nd-router-solicit, 131, 143 } accept; }
  chain forward { type filter hook forward priority -150; policy drop; }
}
EOF
}
z9_ipt() {
  T=$1; V=$2; command -v $T >/dev/null 2>&1 || { echo "$T is not installed" >"$ERR"; return 1; }
  M="$T -t mangle"
  for C in INPUT OUTPUT FORWARD; do $M -N Z9_ISO_$C 2>"$ERR" || return 1; done
  $M -A Z9_ISO_INPUT -i lo -j RETURN && $M -A Z9_ISO_OUTPUT -o lo -j RETURN || return 1
  for s in $SRV; do ip=${s%,*}; p=${s##*,}; case "$ip" in *:*) W=6 ;; *) W=4 ;; esac; [ $W = $V ] || continue
    $M -A Z9_ISO_OUTPUT -p tcp -d $ip --dport $p -j RETURN && $M -A Z9_ISO_INPUT -p tcp -s $ip --sport $p -m conntrack --ctstate ESTABLISHED -j RETURN || return 1; done 2>"$ERR"
  for ip in $DNS; do case "$ip" in *:*) W=6 ;; *) W=4 ;; esac; [ $W = $V ] || continue
    for P in udp tcp; do $M -A Z9_ISO_OUTPUT -p $P -d $ip --dport 53 -j RETURN && $M -A Z9_ISO_INPUT -p $P -s $ip --sport 53 -m conntrack --ctstate ESTABLISHED -j RETURN || return 1; done; done 2>"$ERR"
  if [ $V = 4 ]; then $M -A Z9_ISO_OUTPUT -p udp --sport 68 --dport 67 -j RETURN; $M -A Z9_ISO_INPUT -p udp --sport 67 --dport 68 -j RETURN
  else for D in ff02::1:2 fe80::/10; do $M -A Z9_ISO_OUTPUT -p udp -d $D --sport 546 --dport 547 -j RETURN; done; $M -A Z9_ISO_INPUT -p udp -s fe80::/10 --sport 547 --dport 546 -j RETURN
    for N in 130 134 135 136; do $M -A Z9_ISO_INPUT -p icmpv6 --icmpv6-type $N -j RETURN; done; for N in 131 133 135 136 143; do $M -A Z9_ISO_OUTPUT -p icmpv6 --icmpv6-type $N -j RETURN; done; fi 2>"$ERR"
  for C in INPUT OUTPUT FORWARD; do $M -A Z9_ISO_$C -j DROP 2>"$ERR" && $M -I $C 1 -j Z9_ISO_$C 2>"$ERR" || return 1; done
}
z9_clear
HOW=nftables
if ! z9_nft; then
  HOW=iptables
  # [ -s ] is no test for IPv6 here: files in /proc have the size 0
  if ! z9_ipt iptables 4 || { [ -n "$(cat /proc/net/if_inet6 2>/dev/null)" ] && ! z9_ipt ip6tables 6; }; then
    z9_clear; echo "Not isolated, the network is back as it was: no working firewall: $(cat "$ERR")" >&2; exit 1
  fi
fi
if ! z9_reach; then z9_clear; echo 'Not isolated, the network is back as it was: the Z9 Control Center server cannot be reached while isolated' >&2; exit 1; fi
echo "OK:isolated ($HOW), allowed:$SRV"
"""

_LINUX_RESTORE = _SH_LINUX_CLEAR + r"""z9_clear
if command -v nft >/dev/null 2>&1 && nft list table inet z9_isolate >/dev/null 2>&1; then echo 'The isolation rules could not be removed' >&2; exit 1; fi
for T in iptables ip6tables; do command -v $T >/dev/null 2>&1 && $T -t mangle -S 2>/dev/null | grep -q Z9_ISO_ && { echo 'The isolation rules could not be removed' >&2; exit 1; }; done
echo OK:unisolated
"""

_MAC_CLEAR = r"""z9_clear() {
  pfctl -f /etc/pf.conf 2>/dev/null; R=$?
  [ -f /etc/pf.z9_isolate.off ] && pfctl -d 2>/dev/null
  rm -f /etc/pf.z9_isolate.conf /etc/pf.z9_isolate.off
  return 0
}
"""

_MAC_ISOLATE = _MAC_CLEAR + _SH_SERVERS + r"""[ -f /etc/pf.z9_isolate.conf ] || { pfctl -s info 2>/dev/null | grep -q 'Status: Enabled' || : > /etc/pf.z9_isolate.off; }
{ echo 'set skip on lo0'; echo 'block drop all'
  for s in $SRV; do echo "pass out quick proto tcp to ${s%,*} port ${s##*,} keep state"; done
  for ip in $DNS; do echo "pass out quick proto { tcp udp } to $ip port 53 keep state"; done
  echo 'pass out quick proto udp from any port 68 to any port 67 keep state'
  echo 'pass out quick inet6 proto udp from fe80::/10 port 546 to { ff02::1:2, fe80::/10 } port 547 keep state'
  echo 'pass in quick inet6 proto udp from fe80::/10 port 547 to fe80::/10 port 546'
  echo 'pass quick inet6 proto icmp6 all icmp6-type { neighbrsol, neighbradv, routersol, routeradv }'
} > /etc/pf.z9_isolate.conf
fail() { z9_clear; echo "Not isolated, the network is back as it was: $1" >&2; exit 1; }
pfctl -f /etc/pf.z9_isolate.conf 2>/dev/null || fail 'the firewall refused the rules'
pfctl -e 2>/dev/null; pfctl -F states 2>/dev/null
pfctl -s info 2>/dev/null | grep -q 'Status: Enabled' || fail 'the firewall could not be switched on'
z9_reach || fail 'the Z9 Control Center server cannot be reached while isolated'
echo "OK:isolated, allowed:$SRV"
"""

_MAC_RESTORE = _MAC_CLEAR + r"""z9_clear
if [ "$R" != 0 ] && ! pfctl -s info 2>/dev/null | grep -q 'Status: Disabled'; then echo 'The isolation rules could not be removed' >&2; exit 1; fi
echo OK:unisolated
"""


def build_isolate_host_script(os_name: str, isolate: bool) -> tuple[str, str]:
    """(shell, script) that isolates an endpoint or restores its network. Needs the SDK preamble on Windows."""
    from z9_rmm_agent import os_kind
    kind = os_kind(os_name)
    if kind == "windows":
        return "powershell", _WIN_ISOLATE if isolate else _WIN_RESTORE
    if kind == "macos":
        return "bash", _MAC_ISOLATE if isolate else _MAC_RESTORE
    return "bash", _LINUX_ISOLATE if isolate else _LINUX_RESTORE
