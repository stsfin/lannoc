<#
.SYNOPSIS
    Read-only local LAN discovery script for building a network map.
.DESCRIPTION
    Discovers local network interfaces, gateways, ARP neighbors, active hosts,
    hostnames, SSDP/UPnP advertisements, open service ports, HTTP titles, and
    basic MAC vendor prefixes on private RFC1918 subnets.
    Outputs scan-results.json in the current directory.
#>

param(
    [string]$OutputPath = (Join-Path $PSScriptRoot "scan-results.json"),
    [int]$PingTimeoutMs = 500,
    [int]$PortTimeoutMs = 350,
    [switch]$Merge,
    [switch]$AddNew
)

$ErrorActionPreference = "SilentlyContinue"
$scanStart = Get-Date

function Convert-IpToInt64([string]$Ip) {
    $bytes = ([System.Net.IPAddress]::Parse($Ip)).GetAddressBytes()
    return ([int64]$bytes[0] * 16777216) + ([int64]$bytes[1] * 65536) + ([int64]$bytes[2] * 256) + [int64]$bytes[3]
}

function Convert-Int64ToIp([int64]$Num) {
    $b0 = [int]([math]::Floor($Num / 16777216) % 256)
    $b1 = [int]([math]::Floor($Num / 65536) % 256)
    $b2 = [int]([math]::Floor($Num / 256) % 256)
    $b3 = [int]($Num % 256)
    return "$b0.$b1.$b2.$b3"
}

function Get-PrefixLength([string]$Mask) {
    $maskInt = Convert-IpToInt64 $Mask
    $bin = [Convert]::ToString($maskInt, 2)
    return ($bin.ToCharArray() | Where-Object { $_ -eq '1' }).Count
}

function Test-PrivateIp([string]$Ip) {
    if ($Ip -match '^10\.') { return $true }
    if ($Ip -match '^192\.168\.') { return $true }
    if ($Ip -match '^172\.(1[6-9]|2[0-9]|3[0-1])\.') { return $true }
    return $false
}

function Normalize-Mac([string]$Mac) {
    if (-not $Mac) { return $null }
    $clean = ($Mac.Trim().ToUpper() -replace '-', ':')
    if ($clean -match '^([0-9A-F]{2}:){5}[0-9A-F]{2}$') {
        if ($clean -eq '00:00:00:00:00:00' -or $clean -eq 'FF:FF:FF:FF:FF:FF') { return $null }
        return $clean
    }
    return $null
}

function Test-RandomizedMac([string]$Mac) {
    if (-not $Mac -or $Mac.Length -lt 2) { return $false }
    $secondNibble = $Mac.Substring(1, 1).ToUpper()
    return ($secondNibble -in @('2', '6', 'A', 'E'))
}

# Compact offline OUI vendor prefix table (uppercase XX:XX:XX)
$OuiMap = @{
    # Networking / Routers / Switches / APs
    "00:15:6D"="Ubiquiti"; "04:18:D6"="Ubiquiti"; "18:E8:29"="Ubiquiti"; "24:5A:4C"="Ubiquiti"
    "24:A4:3C"="Ubiquiti"; "44:D9:E7"="Ubiquiti"; "68:72:51"="Ubiquiti"; "68:D7:9A"="Ubiquiti"
    "70:A7:41"="Ubiquiti"; "74:83:C2"="Ubiquiti"; "74:AC:B9"="Ubiquiti"; "78:45:58"="Ubiquiti"
    "78:8A:20"="Ubiquiti"; "80:2A:A8"="Ubiquiti"; "9C:05:D6"="Ubiquiti"; "AC:8B:A9"="Ubiquiti"
    "B4:FB:E4"="Ubiquiti"; "D0:21:F9"="Ubiquiti"; "DC:9F:DB"="Ubiquiti"; "E0:63:DA"="Ubiquiti"
    "F0:9F:C2"="Ubiquiti"; "FC:EC:DA"="Ubiquiti"
    "00:0C:42"="MikroTik"; "08:55:31"="MikroTik"; "18:FD:74"="MikroTik"; "2C:C8:1B"="MikroTik"
    "48:8F:5A"="MikroTik"; "48:A9:8A"="MikroTik"; "4C:5E:0C"="MikroTik"; "64:D1:54"="MikroTik"
    "6C:3B:6B"="MikroTik"; "74:4D:28"="MikroTik"; "B8:69:F4"="MikroTik"; "C4:AD:34"="MikroTik"
    "CC:2D:E0"="MikroTik"; "D4:01:C3"="MikroTik"; "D4:CA:6D"="MikroTik"; "DC:2C:6E"="MikroTik"
    "E4:8D:8C"="MikroTik"
    "00:1D:0F"="TP-Link"; "14:CC:20"="TP-Link"; "14:EB:B6"="TP-Link"; "1C:3B:F3"="TP-Link"
    "30:B5:C2"="TP-Link"; "3C:52:A1"="TP-Link"; "50:C7:BF"="TP-Link"; "54:AF:97"="TP-Link"
    "60:32:B1"="TP-Link"; "68:FF:7B"="TP-Link"; "74:DA:88"="TP-Link"; "84:16:F9"="TP-Link"
    "98:DA:C4"="TP-Link"; "A4:2B:B0"="TP-Link"; "AC:84:C6"="TP-Link"; "B0:4E:26"="TP-Link"
    "B0:95:75"="TP-Link"; "B0:BE:76"="TP-Link"; "C0:06:C3"="TP-Link"; "C0:25:E9"="TP-Link"
    "D8:07:B6"="TP-Link"; "E4:FA:C4"="TP-Link"; "EC:08:6B"="TP-Link"; "F4:F2:6D"="TP-Link"
    "00:09:5B"="Netgear"; "00:14:6C"="Netgear"; "00:1B:2F"="Netgear"; "00:1E:2A"="Netgear"
    "00:24:B2"="Netgear"; "00:26:F2"="Netgear"; "10:0C:6B"="Netgear"; "10:DA:43"="Netgear"
    "20:4E:7F"="Netgear"; "28:80:88"="Netgear"; "2C:30:33"="Netgear"; "38:94:ED"="Netgear"
    "44:94:FC"="Netgear"; "6C:B0:CE"="Netgear"; "84:1B:5E"="Netgear"; "9C:3D:CF"="Netgear"
    "A0:04:60"="Netgear"; "A4:2B:8C"="Netgear"; "B0:7F:B9"="Netgear"; "C0:3F:0E"="Netgear"
    "C4:04:15"="Netgear"; "CC:40:D0"="Netgear"; "E0:46:9A"="Netgear"; "E4:F4:C6"="Netgear"
    "04:92:26"="ASUS"; "04:D4:C4"="ASUS"; "04:D9:F5"="ASUS"; "08:60:6E"="ASUS"
    "0C:9D:92"="ASUS"; "10:7B:44"="ASUS"; "10:BF:48"="ASUS"; "10:C3:7B"="ASUS"
    "14:DA:E9"="ASUS"; "1C:87:2C"="ASUS"; "24:4B:FE"="ASUS"; "2C:4D:54"="ASUS"
    "2C:56:DC"="ASUS"; "2C:FD:A1"="ASUS"; "30:5A:3A"="ASUS"; "30:85:A9"="ASUS"
    "38:D5:47"="ASUS"; "3C:7C:3F"="ASUS"; "40:B0:76"="ASUS"; "4C:ED:FB"="ASUS"
    "50:46:5D"="ASUS"; "54:04:A6"="ASUS"; "60:45:CB"="ASUS"; "70:4D:7B"="ASUS"
    "70:8B:CD"="ASUS"; "74:D0:2B"="ASUS"; "88:D7:F6"="ASUS"; "9C:5C:8E"="ASUS"
    "A8:5E:45"="ASUS"; "AC:22:0B"="ASUS"; "AC:9E:17"="ASUS"; "B0:6E:BF"="ASUS"
    "BC:EE:7B"="ASUS"; "C8:60:00"="ASUS"; "C8:7F:54"="ASUS"; "D4:5D:64"="ASUS"
    "D8:50:E6"="ASUS"; "E0:3F:49"="ASUS"; "F0:2F:74"="ASUS"; "F4:6D:04"="ASUS"
    "FC:34:97"="ASUS"
    "00:1F:33"="Netgear"; "00:22:6B"="Cisco/Linksys"; "00:1A:70"="Cisco/Linksys"
    "C0:56:27"="Linksys"; "20:AA:4B"="Linksys"; "58:6D:8F"="Cisco/Linksys"
    "00:05:5D"="D-Link"; "00:17:9A"="D-Link"; "1C:7E:E5"="D-Link"; "28:10:7B"="D-Link"
    "B8:A3:86"="D-Link"; "C8:BE:19"="D-Link"
    "00:13:49"="ZyXEL"; "00:19:CB"="ZyXEL"; "50:67:F0"="ZyXEL"; "CC:5D:4E"="ZyXEL"
    "00:04:0E"="AVM Fritz!Box"; "00:15:0C"="AVM Fritz!Box"; "00:1C:4A"="AVM Fritz!Box"
    "00:1F:3F"="AVM Fritz!Box"; "00:24:FE"="AVM Fritz!Box"; "24:65:11"="AVM Fritz!Box"
    "34:31:C4"="AVM Fritz!Box"; "34:81:C4"="AVM Fritz!Box"; "38:10:D5"="AVM Fritz!Box"
    "44:4E:6D"="AVM Fritz!Box"; "5C:49:79"="AVM Fritz!Box"; "7C:FF:4D"="AVM Fritz!Box"
    "9C:C7:A6"="AVM Fritz!Box"; "B0:F2:08"="AVM Fritz!Box"; "BC:05:43"="AVM Fritz!Box"
    "C0:25:06"="AVM Fritz!Box"; "C8:0E:14"="AVM Fritz!Box"; "CC:CE:1E"="AVM Fritz!Box"
    "DC:39:6F"="AVM Fritz!Box"; "E0:28:6D"="AVM Fritz!Box"
    # NAS / Servers / SBCs / Virtualization
    "00:11:32"="Synology"; "90:09:D0"="Synology"
    "00:08:9B"="QNAP"; "24:5E:BE"="QNAP"
    "B8:27:EB"="Raspberry Pi"; "DC:A6:32"="Raspberry Pi"; "E4:5F:01"="Raspberry Pi"
    "D8:3A:DD"="Raspberry Pi"; "2C:CF:67"="Raspberry Pi"; "28:CD:C1"="Raspberry Pi"
    "00:0C:29"="VMware"; "00:50:56"="VMware"; "00:15:5D"="Microsoft Hyper-V"
    "08:00:27"="VirtualBox"; "52:54:00"="QEMU/KVM"; "BC:24:11"="Proxmox"
    # Smart Home / IoT / Media
    "00:17:88"="Philips Hue"; "EC:B5:FA"="Philips Hue"
    "00:0E:58"="Sonos"; "34:7E:5C"="Sonos"; "48:A6:B8"="Sonos"; "54:2A:1B"="Sonos"
    "5C:AA:FD"="Sonos"; "78:28:CA"="Sonos"; "94:9F:3E"="Sonos"; "B8:E9:37"="Sonos"
    "C4:38:75"="Sonos"; "F0:F6:C1"="Sonos"
    "18:B4:30"="Google Nest"; "64:16:66"="Google Nest"; "F4:F5:D8"="Google"
    "54:60:09"="Google"; "A4:77:33"="Google"; "D8:6C:63"="Google"; "E4:F0:42"="Google"
    "30:FD:38"="Google"; "48:D6:D5"="Google"; "7C:D9:5C"="Google"; "F8:0F:F9"="Google"
    "00:FC:8B"="Amazon"; "34:D2:70"="Amazon"; "40:B4:CD"="Amazon"; "44:65:0D"="Amazon"
    "50:DC:E7"="Amazon"; "68:54:FD"="Amazon"; "74:C2:46"="Amazon"; "84:D6:D0"="Amazon"
    "A0:02:DC"="Amazon"; "AC:63:BE"="Amazon"; "B4:7C:9C"="Amazon"; "F0:27:2D"="Amazon"
    "FC:65:DE"="Amazon"
    "24:0A:C4"="Espressif (IoT)"; "24:62:AB"="Espressif (IoT)"; "24:6F:28"="Espressif (IoT)"
    "30:AE:A4"="Espressif (IoT)"; "3C:61:05"="Espressif (IoT)"; "3C:71:BF"="Espressif (IoT)"
    "40:F5:20"="Espressif (IoT)"; "48:3F:DA"="Espressif (IoT)"; "5C:CF:7F"="Espressif (IoT)"
    "60:01:94"="Espressif (IoT)"; "68:C6:3A"="Espressif (IoT)"; "7C:9E:BD"="Espressif (IoT)"
    "80:7D:3A"="Espressif (IoT)"; "84:0D:8E"="Espressif (IoT)"; "84:CC:A8"="Espressif (IoT)"
    "84:F3:EB"="Espressif (IoT)"; "8C:AA:B5"="Espressif (IoT)"; "94:B9:7E"="Espressif (IoT)"
    "A4:CF:12"="Espressif (IoT)"; "AC:67:B2"="Espressif (IoT)"; "B4:E6:2D"="Espressif (IoT)"
    "BC:DD:C2"="Espressif (IoT)"; "C4:4F:33"="Espressif (IoT)"; "C8:2B:96"="Espressif (IoT)"
    "CC:50:E3"="Espressif (IoT)"; "D8:A0:1D"="Espressif (IoT)"; "D8:BF:C0"="Espressif (IoT)"
    "DC:4F:22"="Espressif (IoT)"; "E0:98:06"="Espressif (IoT)"; "E8:DB:84"="Espressif (IoT)"
    "EC:FA:BC"="Espressif (IoT)"; "F4:CF:A2"="Espressif (IoT)"
    "98:CD:AC"="Shelly"; "E8:68:E7"="Shelly"; "34:94:54"="Shelly"
    # Apple / Phones / PCs / Consoles / TVs / Printers
    "00:1C:B3"="Apple"; "00:25:00"="Apple"; "14:10:9F"="Apple"; "28:CF:E9"="Apple"
    "3C:15:C2"="Apple"; "40:A6:D9"="Apple"; "60:03:08"="Apple"; "70:56:81"="Apple"
    "8C:85:90"="Apple"; "A4:83:E7"="Apple"; "AC:BC:32"="Apple"; "B8:E8:56"="Apple"
    "D0:03:4B"="Apple"; "DC:A9:04"="Apple"; "F0:18:98"="Apple"; "F4:5C:89"="Apple"
    "00:1B:21"="Intel"; "00:1E:67"="Intel"; "3C:97:0E"="Intel"; "48:51:B7"="Intel"
    "68:05:CA"="Intel"; "8C:8D:28"="Intel"; "A0:36:9F"="Intel"; "B4:2E:99"="Giga-Byte"
    "D8:BB:C1"="MSI"; "00:E0:4C"="Realtek"
    "00:15:99"="Samsung"; "00:24:54"="Samsung"; "30:CD:A7"="Samsung"; "50:CC:F8"="Samsung"
    "78:BD:BC"="Samsung"; "84:25:DB"="Samsung"; "A0:82:1F"="Samsung"; "CC:07:AB"="Samsung"
    "00:1E:75"="LG"; "10:F9:6F"="LG"; "34:4D:F7"="LG"; "64:99:5D"="LG"; "A8:23:FE"="LG"
    "00:04:1F"="Sony"; "00:1D:BA"="Sony"; "28:0D:FC"="Sony"; "70:9E:29"="Sony"
    "00:09:BF"="Nintendo"; "00:17:AB"="Nintendo"; "34:AF:2C"="Nintendo"; "40:D2:8A"="Nintendo"
    "58:BD:A3"="Nintendo"; "7C:BB:8A"="Nintendo"; "98:B6:E9"="Nintendo"; "B8:AE:6E"="Nintendo"
    "00:50:F2"="Microsoft"; "28:18:78"="Microsoft"; "7C:1E:52"="Microsoft"; "98:5F:D3"="Microsoft"
    "00:14:38"="HP"; "00:1E:0B"="HP"; "3C:D9:2B"="HP"; "6C:C2:17"="HP"; "A0:D3:C1"="HP"
    "00:1B:A9"="Brother"; "00:80:77"="Brother"; "30:05:5C"="Brother"; "70:5A:0F"="HP"
    "00:00:48"="Epson"; "00:26:AB"="Epson"; "44:D2:44"="Epson"; "AC:18:26"="Epson"
    "00:00:85"="Canon"; "00:1E:8F"="Canon"; "18:0C:AC"="Canon"; "88:87:17"="Canon"
}

function Get-MacVendor([string]$Mac) {
    if (-not $Mac) { return $null }
    $oui = $Mac.Substring(0, 8).ToUpper()
    if ($OuiMap.ContainsKey($oui)) { return $OuiMap[$oui] }
    if (Test-RandomizedMac $Mac) { return "Private/Randomized MAC" }
    return $null
}

Write-Host "=== 1. Inspecting local network interfaces ===" -ForegroundColor Cyan

$interfaces = @()
$gateways = @()
$dnsServers = @()
$localIps = @()
$subnetsToScan = @()

$nics = [System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces() |
    Where-Object {
        $_.OperationalStatus -eq [System.Net.NetworkInformation.OperationalStatus]::Up -and
        $_.NetworkInterfaceType -ne [System.Net.NetworkInformation.NetworkInterfaceType]::Loopback
    }

foreach ($nic in $nics) {
    $ipProps = $nic.GetIPProperties()
    $v4Unicast = $ipProps.UnicastAddresses | Where-Object {
        $_.Address.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork -and
        $_.Address.ToString() -notmatch '^169\.254\.'
    }
    if (-not $v4Unicast) { continue }

    $nicMac = $null
    $phys = $nic.GetPhysicalAddress().ToString()
    if ($phys -and $phys.Length -eq 12) {
        $nicMac = ($phys -replace '(.{2})(?=.)', '$1:').ToUpper()
    }

    $nicGws = @($ipProps.GatewayAddresses |
        Where-Object { $_.Address.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork } |
        ForEach-Object { $_.Address.ToString() })
    $nicDns = @($ipProps.DnsAddresses |
        Where-Object { $_.Address.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork } |
        ForEach-Object { $_.Address.ToString() })

    foreach ($addr in $v4Unicast) {
        $ipStr = $addr.Address.ToString()
        $maskStr = $addr.IPv4Mask.ToString()
        $prefix = Get-PrefixLength $maskStr
        $ipInt = Convert-IpToInt64 $ipStr
        $maskInt = Convert-IpToInt64 $maskStr
        $netInt = $ipInt -band $maskInt
        $bcastInt = $netInt + ([int64]4294967295 - $maskInt)
        $netIp = Convert-Int64ToIp $netInt

        $isVirtual = ($nic.Description -match 'Hyper-V|VMware|VirtualBox|WSL|vEthernet|Tailscale|WireGuard|OpenVPN|ZeroTier|Loopback|TAP-|TUN') -or
                     ($nic.Name -match 'WSL|vEthernet|Tailscale|ZeroTier|Docker')

        $ifaceObj = [pscustomobject][ordered]@{
            name        = $nic.Name
            description = $nic.Description
            type        = $nic.NetworkInterfaceType.ToString()
            mac         = $nicMac
            speedMbps   = [math]::Round($nic.Speed / 1MB, 1)
            ip          = $ipStr
            mask        = $maskStr
            cidr        = "$netIp/$prefix"
            gateways    = $nicGws
            dnsServers  = $nicDns
            isVirtual   = $isVirtual
        }
        $interfaces += $ifaceObj
        $localIps += $ipStr
        $gateways += $nicGws
        $dnsServers += $nicDns

        # Queue private non-virtual subnets (or subnets with a default gateway) for active scan
        if ((Test-PrivateIp $ipStr) -and (-not $isVirtual -or $nicGws.Count -gt 0)) {
            # Cap active sweep to /24 around host IP if prefix < 23
            $sweepStart = $netInt + 1
            $sweepEnd = $bcastInt - 1
            if ($prefix -lt 23) {
                $c24Mask = Convert-IpToInt64 "255.255.255.0"
                $c24Net = $ipInt -band $c24Mask
                $sweepStart = $c24Net + 1
                $sweepEnd = $c24Net + 254
            }
            $subnetsToScan += [pscustomobject][ordered]@{
                cidr       = "$netIp/$prefix"
                interface  = $nic.Name
                startInt   = $sweepStart
                endInt     = $sweepEnd
                hostCount  = ($sweepEnd - $sweepStart + 1)
            }
        }
    }
}

$gateways = @($gateways | Select-Object -Unique)
$dnsServers = @($dnsServers | Select-Object -Unique)
$localIps = @($localIps | Select-Object -Unique)

Write-Host ("Found {0} active IPv4 interface(s); Gateways: {1}" -f $interfaces.Count, ($gateways -join ', '))

Write-Host "=== 2. Running fast parallel ping sweep to populate ARP table ===" -ForegroundColor Cyan

$pingAlive = [System.Collections.Generic.HashSet[string]]::new()
$pingRtt = @{}

foreach ($sub in $subnetsToScan) {
    Write-Host ("  Sweeping {0} ({1} hosts on {2})..." -f $sub.cidr, $sub.hostCount, $sub.interface)
    $tasks = @()
    for ($i = [int64]$sub.startInt; $i -le [int64]$sub.endInt; $i++) {
        $targetIp = Convert-Int64ToIp $i
        $pinger = [System.Net.NetworkInformation.Ping]::new()
        $tasks += [pscustomobject]@{
            Ip     = $targetIp
            Pinger = $pinger
            Task   = $pinger.SendPingAsync($targetIp, $PingTimeoutMs)
        }
    }

    # Wait for all async pings
    $allTasks = [System.Threading.Tasks.Task[]]@($tasks | ForEach-Object { $_.Task })
    try { [System.Threading.Tasks.Task]::WaitAll($allTasks, 5000) | Out-Null } catch {}

    foreach ($t in $tasks) {
        try {
            if ($t.Task.IsCompleted -and -not $t.Task.IsFaulted -and $t.Task.Result.Status -eq 'Success') {
                [void]$pingAlive.Add($t.Ip)
                $pingRtt[$t.Ip] = $t.Task.Result.RoundtripTime
            }
        } catch {}
        $t.Pinger.Dispose()
    }
}

Write-Host ("  Ping responders: {0}" -f $pingAlive.Count)

Write-Host "=== 3. Listening for SSDP / UPnP advertisements ===" -ForegroundColor Cyan
$ssdpMap = @{}
try {
    $udp = [System.Net.Sockets.UdpClient]::new()
    $udp.Client.ReceiveTimeout = 400
    $msearch = "M-SEARCH * HTTP/1.1`r`nHOST: 239.255.255.250:1900`r`nMAN: `"ssdp:discover`"`r`nMX: 1`r`nST: ssdp:all`r`n`r`n"
    $bytes = [System.Text.Encoding]::ASCII.GetBytes($msearch)
    $ep = [System.Net.IPEndPoint]::new([System.Net.IPAddress]::Parse("239.255.255.250"), 1900)
    [void]$udp.Send($bytes, $bytes.Length, $ep)
    [void]$udp.Send($bytes, $bytes.Length, $ep)

    $deadline = (Get-Date).AddSeconds(2)
    while ((Get-Date) -lt $deadline) {
        try {
            $remote = [System.Net.IPEndPoint]::new([System.Net.IPAddress]::Any, 0)
            $respBytes = $udp.Receive([ref]$remote)
            $respText = [System.Text.Encoding]::ASCII.GetString($respBytes)
            $rip = $remote.Address.ToString()
            if (-not $ssdpMap.ContainsKey($rip)) { $ssdpMap[$rip] = [System.Collections.Generic.List[string]]::new() }
            $server = if ($respText -match '(?im)^SERVER:\s*(.+)$') { $matches[1].Trim() } else { $null }
            $st = if ($respText -match '(?im)^ST:\s*(.+)$') { $matches[1].Trim() } else { $null }
            $loc = if ($respText -match '(?im)^LOCATION:\s*(.+)$') { $matches[1].Trim() } else { $null }
            $entry = (@($server, $st, $loc) | Where-Object { $_ }) -join " | "
            if ($entry -and -not $ssdpMap[$rip].Contains($entry)) {
                $ssdpMap[$rip].Add($entry)
            }
        } catch {
            # Timeout waiting for next packet
        }
    }
    $udp.Close()
} catch {}
Write-Host ("  SSDP responders: {0}" -f $ssdpMap.Count)

Write-Host "=== 4. Reading ARP / Neighbor table ===" -ForegroundColor Cyan
$arpMap = @{}

# Try Get-NetNeighbor first
try {
    $neighbors = Get-NetNeighbor -AddressFamily IPv4 -ErrorAction Stop |
        Where-Object { $_.State -notin @('Unreachable', 'Incomplete', 'Permanent') -or $_.LinkLayerAddress -match '^[0-9A-Fa-f]{2}' }
    foreach ($n in $neighbors) {
        $ip = $n.IPAddress
        if ($ip -match '^(22[4-9]|23\d|255)\.' -or $ip -match '\.255$') { continue }
        $mac = Normalize-Mac $n.LinkLayerAddress
        if ($mac) {
            $arpMap[$ip] = @{
                mac   = $mac
                state = $n.State.ToString()
                iface = $n.InterfaceAlias
            }
        }
    }
} catch {}

# Fallback / supplement with arp -a
try {
    $arpOut = arp -a 2>$null
    $currIface = $null
    foreach ($line in $arpOut) {
        if ($line -match 'Interface:\s*([0-9\.]+)') {
            $currIface = $matches[1]
        } elseif ($line -match '^\s*([0-9]+\.[0-9]+\.[0-9]+\.[0-9]+)\s+([0-9a-fA-F\-]{17})\s+(\w+)') {
            $ip = $matches[1]
            $mac = Normalize-Mac $matches[2]
            $kind = $matches[3]
            if ($ip -match '^(22[4-9]|23\d|255)\.' -or $ip -match '\.255$') { continue }
            if ($mac -and -not $arpMap.ContainsKey($ip)) {
                $arpMap[$ip] = @{
                    mac   = $mac
                    state = $kind
                    iface = $currIface
                }
            }
        }
    }
} catch {}

# Collect all discovered unique IPs (local + ping + ARP + gateways + SSDP on private IPs)
$allIps = [System.Collections.Generic.HashSet[string]]::new()
foreach ($ip in $localIps) { [void]$allIps.Add($ip) }
foreach ($ip in $gateways) { [void]$allIps.Add($ip) }
foreach ($ip in $pingAlive) { [void]$allIps.Add($ip) }
foreach ($ip in $arpMap.Keys) {
    if (Test-PrivateIp $ip) { [void]$allIps.Add($ip) }
}
foreach ($ip in $ssdpMap.Keys) {
    if (Test-PrivateIp $ip) { [void]$allIps.Add($ip) }
}

$sortedIps = @($allIps | Sort-Object { Convert-IpToInt64 $_ })
Write-Host ("Total unique LAN hosts discovered: {0}" -f $sortedIps.Count) -ForegroundColor Green

Write-Host "=== 5. Probing hostnames, key service ports & HTTP banners ===" -ForegroundColor Cyan

$portsToProbe = @(22, 23, 53, 80, 139, 443, 445, 548, 554, 631, 1883, 3389, 5000, 5001, 8008, 8080, 8123, 8443, 9100, 32400, 62078)

$pool = [RunspaceFactory]::CreateRunspacePool(1, 24)
$pool.Open()

$probeScript = {
    param($Ip, $Ports, $PortTimeoutMs)
    $hostname = $null
    try {
        $entry = [System.Net.Dns]::GetHostEntry($Ip)
        if ($entry -and $entry.HostName -and $entry.HostName -ne $Ip) {
            $hostname = $entry.HostName
        }
    } catch {}

    # Async TCP port probe
    $openPorts = @()
    $probes = @()
    foreach ($p in $Ports) {
        $client = [System.Net.Sockets.TcpClient]::new()
        try {
            $t = $client.ConnectAsync($Ip, $p)
            $probes += [pscustomobject]@{ Port = $p; Client = $client; Task = $t }
        } catch {
            $client.Dispose()
        }
    }
    $waitUntil = (Get-Date).AddMilliseconds($PortTimeoutMs)
    while ((Get-Date) -lt $waitUntil) {
        if (($probes | Where-Object { -not $_.Task.IsCompleted }).Count -eq 0) { break }
        Start-Sleep -Milliseconds 25
    }
    foreach ($pr in $probes) {
        try {
            if ($pr.Task.IsCompleted -and -not $pr.Task.IsFaulted -and $pr.Client.Connected) {
                $openPorts += $pr.Port
            }
        } catch {}
        try { $pr.Client.Close(); $pr.Client.Dispose() } catch {}
    }

    # Grab HTTP title/server header if 80 or 8080 open
    $httpInfo = $null
    foreach ($hp in @(80, 8080)) {
        if ($hp -in $openPorts) {
            try {
                $req = [System.Net.HttpWebRequest]::Create("http://${Ip}:${hp}/")
                $req.Timeout = 1000
                $req.ReadWriteTimeout = 1000
                $req.AllowAutoRedirect = $true
                $req.UserAgent = "LanMapScanner/1.0"
                $resp = $req.GetResponse()
                $srv = $resp.Headers["Server"]
                $stream = $resp.GetResponseStream()
                $reader = [System.IO.StreamReader]::new($stream)
                $buf = New-Object char[] 4096
                $readLen = $reader.Read($buf, 0, 4096)
                $body = -join $buf[0..([math]::Max(0, $readLen - 1))]
                $reader.Close(); $resp.Close()
                $title = $null
                if ($body -match '(?is)<title[^>]*>(.*?)</title>') {
                    $title = ($matches[1] -replace '\s+', ' ').Trim()
                }
                $httpInfo = [ordered]@{ port = $hp; server = $srv; title = $title }
                break
            } catch {
                if ($_.Exception.Response) {
                    $srv = $_.Exception.Response.Headers["Server"]
                    if ($srv) { $httpInfo = [ordered]@{ port = $hp; server = $srv; title = $null } }
                }
            }
        }
    }

    # Quick NetBIOS check if SMB ports open and no hostname yet
    $netbios = $null
    if (-not $hostname -and ((139 -in $openPorts) -or (445 -in $openPorts))) {
        try {
            $nbOut = nbtstat -A $Ip 2>$null
            foreach ($line in $nbOut) {
                if ($line -match '^\s*([^\s]+)\s+<00>\s+UNIQUE') {
                    $netbios = $matches[1].Trim()
                    break
                }
            }
        } catch {}
    }

    return [pscustomobject]@{
        ip        = $Ip
        hostname  = $hostname
        netbios   = $netbios
        openPorts = @($openPorts | Sort-Object)
        http      = $httpInfo
    }
}

$jobs = @()
foreach ($ip in $sortedIps) {
    $ps = [powershell]::Create()
    $ps.RunspacePool = $pool
    [void]$ps.AddScript($probeScript).AddArgument($ip).AddArgument($portsToProbe).AddArgument($PortTimeoutMs)
    $jobs += [pscustomobject]@{ Ip = $ip; PS = $ps; Handle = $ps.BeginInvoke() }
}

$probeResults = @{}
foreach ($j in $jobs) {
    try {
        $res = $j.PS.EndInvoke($j.Handle)
        if ($res) { $probeResults[$j.Ip] = $res[0] }
    } catch {}
    $j.PS.Dispose()
}
$pool.Close()
$pool.Dispose()

# Assemble final host records
$hosts = @()
foreach ($ip in $sortedIps) {
    $isLocal = $ip -in $localIps
    $isGw = $ip -in $gateways
    $isDns = $ip -in $dnsServers

    $mac = $null
    $arpState = $null
    $arpIface = $null
    if ($isLocal) {
        $matchedIface = $interfaces | Where-Object { $_.ip -eq $ip } | Select-Object -First 1
        if ($matchedIface) {
            $mac = $matchedIface.mac
            $arpIface = $matchedIface.name
        }
        $arpState = "Local"
    } elseif ($arpMap.ContainsKey($ip)) {
        $mac = $arpMap[$ip].mac
        $arpState = $arpMap[$ip].state
        $arpIface = $arpMap[$ip].iface
    }

    $probe = $probeResults[$ip]
    $vendor = Get-MacVendor $mac
    $openPorts = if ($probe) { @($probe.openPorts) } else { @() }
    $ssdpList = if ($ssdpMap.ContainsKey($ip)) { @($ssdpMap[$ip] | Select-Object -First 3) } else { @() }

    $hostname = $null
    if ($isLocal) { $hostname = $env:COMPUTERNAME }
    elseif ($probe -and $probe.hostname) { $hostname = $probe.hostname }
    elseif ($probe -and $probe.netbios) { $hostname = $probe.netbios }

    # Heuristic role/type guess
    $guess = "Unknown Device"
    $httpStr = if ($probe -and $probe.http) { "$($probe.http.server) $($probe.http.title)" } else { "" }
    $ssdpStr = ($ssdpList -join " ")
    $allHints = "$hostname $vendor $httpStr $ssdpStr"

    if ($isGw) { $guess = "Router / Gateway" }
    elseif ($isLocal) { $guess = "This PC (Scanner)" }
    elseif ((9100 -in $openPorts) -or (631 -in $openPorts) -or ($allHints -match 'Brother|Epson|Canon|LaserJet|OfficeJet|Printer|HP ')) { $guess = "Printer" }
    elseif ((5000 -in $openPorts) -or (5001 -in $openPorts) -or ($allHints -match 'Synology|QNAP|TrueNAS|Unraid|NAS')) { $guess = "NAS / Storage" }
    elseif (8123 -in $openPorts -or $allHints -match 'Home Assistant') { $guess = "Smart Home Hub" }
    elseif (62078 -in $openPorts) { $guess = "iPhone / iPad" }
    elseif (8008 -in $openPorts -or $allHints -match 'Chromecast|Google Home|Nest') { $guess = "Google / Cast Device" }
    elseif ($allHints -match 'Sonos') { $guess = "Sonos Speaker" }
    elseif ($allHints -match 'Philips Hue|Hue Bridge') { $guess = "Philips Hue Bridge" }
    elseif ($allHints -match 'Espressif|Shelly|Tuya|Tasmota') { $guess = "Smart Home / IoT" }
    elseif ($allHints -match 'Ubiquiti|UniFi|MikroTik|Netgear|TP-Link|ASUS|ZyXEL|Fritz|OpenWrt|pfSense|OPNsense|Switch|Access Point') { $guess = "Network Device (AP/Switch/Router)" }
    elseif (554 -in $openPorts) { $guess = "IP Camera / NVR" }
    elseif (3389 -in $openPorts -or (445 -in $openPorts -and 139 -in $openPorts)) { $guess = "Windows PC / Server" }
    elseif (548 -in $openPorts -or $vendor -eq 'Apple') { $guess = "Apple Device" }
    elseif (22 -in $openPorts) { $guess = "Linux / Server / SBC" }
    elseif ($allHints -match 'PlayStation|Xbox|Nintendo|Sony|LG|Samsung|TV|Roku|AppleTV') { $guess = "TV / Media / Console" }
    elseif ($vendor -eq 'Private/Randomized MAC') { $guess = "Mobile / Laptop (Randomized MAC)" }

    $hosts += [pscustomobject][ordered]@{
        ip            = $ip
        mac           = $mac
        vendor        = $vendor
        randomizedMac = (Test-RandomizedMac $mac)
        hostname      = $hostname
        netbios       = if ($probe) { $probe.netbios } else { $null }
        isLocalHost   = $isLocal
        isGateway     = $isGw
        isDns         = $isDns
        pingAlive     = $pingAlive.Contains($ip)
        pingMs        = if ($pingRtt.ContainsKey($ip)) { $pingRtt[$ip] } else { $null }
        arpState      = $arpState
        interface     = $arpIface
        openPorts     = $openPorts
        http          = if ($probe) { $probe.http } else { $null }
        ssdp          = $ssdpList
        guessedType   = $guess
    }
}

$result = [ordered]@{
    scannedAt   = $scanStart.ToString("o")
    durationSec = [math]::Round(((Get-Date) - $scanStart).TotalSeconds, 2)
    scannerHost = $env:COMPUTERNAME
    interfaces  = $interfaces
    gateways    = $gateways
    dnsServers  = $dnsServers
    hostCount   = $hosts.Count
    hosts       = $hosts
}

$result | ConvertTo-Json -Depth 6 | Set-Content -Path $OutputPath -Encoding UTF8
Write-Host ("Saved scan results to {0} ({1}s)" -f $OutputPath, $result.durationSec) -ForegroundColor Green

$hosts | Select-Object ip, mac, vendor, hostname, guessedType, @{N='ports';E={$_.openPorts -join ','}} | Format-Table -AutoSize

if ($Merge) {
    $mergeScript = Join-Path $PSScriptRoot "merge-scan.ps1"
    if (Test-Path $mergeScript) {
        & $mergeScript -ScanPath $OutputPath -AddNew:$AddNew
    }
}
