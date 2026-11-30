<#
.SYNOPSIS
    Fast (~2-3s) LAN online/offline status check for topology.json.
.DESCRIPTION
    Performs a parallel async ICMP ping sweep across the local /24 subnet plus
    ARP/NetNeighbor verification (catching ICMP-firewalled Windows/Apple/mobile hosts),
    matches devices by bound MAC address (updating DHCP IP changes automatically),
    updates online/lastSeen/pingMs in topology.json, and syncs topology-data.js.
#>

param(
    [string]$TopologyPath = (Join-Path $PSScriptRoot "topology.json"),
    [int]$PingTimeoutMs = 500,
    [switch]$Json
)

$ErrorActionPreference = "SilentlyContinue"
$sw = [System.Diagnostics.Stopwatch]::StartNew()

function Normalize-Mac([string]$m) {
    if (-not $m) { return $null }
    $clean = ($m.Trim().ToUpper() -replace '-', ':')
    if ($clean -match '^([0-9A-F]{2}:){5}[0-9A-F]{2}$') {
        if ($clean -eq '00:00:00:00:00:00' -or $clean -eq 'FF:FF:FF:FF:FF:FF') { return $null }
        return $clean
    }
    return $null
}

$OuiMap = @{
    "08:BF:B8"="ASUS"; "10:7C:61"="ASUS"; "7C:10:C9"="ASUS"; "04:92:26"="ASUS"
    "04:D4:C4"="ASUS"; "2C:FD:A1"="ASUS"; "38:D5:47"="ASUS"; "AC:9E:17"="ASUS"
    "B0:6E:BF"="ASUS"; "F0:2F:74"="ASUS"; "A0:AD:9F"="ASUSTek"
    "40:ED:00"="TP-Link"; "50:C7:BF"="TP-Link"; "60:32:B1"="TP-Link"; "B0:BE:76"="TP-Link"
    "18:E8:29"="Ubiquiti"; "74:83:C2"="Ubiquiti"; "FC:EC:DA"="Ubiquiti"
    "B8:27:EB"="Raspberry Pi"; "DC:A6:32"="Raspberry Pi"; "E4:5F:01"="Raspberry Pi"
    "D8:3A:DD"="Raspberry Pi"; "2C:CF:67"="Raspberry Pi"; "28:CD:C1"="Raspberry Pi"
    "18:B4:30"="Google Nest"; "64:16:66"="Google Nest"; "F4:F5:D8"="Google"
    "1C:53:F9"="Google"; "1C:F2:9A"="Google"; "38:8B:59"="Google"; "54:60:09"="Google"
    "00:1C:B3"="Apple"; "2C:F0:EE"="Apple"; "3C:15:C2"="Apple"; "A4:83:E7"="Apple"
    "DC:A9:04"="Apple"; "F0:18:98"="Apple"; "F4:5C:89"="Apple"
    "04:B9:E3"="Samsung"; "70:2A:D5"="Samsung"; "C8:12:0B"="Samsung"; "D0:C2:4E"="Samsung"
    "00:E4:21"="Sony"; "3C:38:F4"="Sony"; "E0:F6:B5"="Nintendo"
    "80:7D:3A"="Espressif (IoT)"; "BC:DD:C2"="Espressif (IoT)"; "24:0A:C4"="Espressif (IoT)"
    "CC:7B:5C"="Espressif / Prusa"; "88:49:2D"="Bilian / Prusa"
    "D8:A0:11"="WiZ / Espressif"; "D8:1F:12"="Tuya Smart"; "A0:92:08"="Tuya Smart"
    "FC:67:1F"="Tuya / Nedis"; "68:EC:8A"="IKEA"; "B0:4A:39"="Roborock"
    "C8:FF:77"="Dyson"; "98:17:3C"="Govee"; "00:55:DA"="Nanoleaf"
    "38:B4:D3"="BSH Home Connect"; "FC:DD:55"="Toshiba"; "B4:10:7B"="Airthings"
    "00:18:DD"="Silicondust"; "00:A0:98"="NetApp / TrueNAS VM"; "1C:86:0B"="HP"
    "00:E0:4C"="Realtek"; "8C:A6:82"="XikeStor (10GbE)"; "80:6D:97"="Intel"
    "98:BD:80"="Intel"; "44:A3:BB"="Intel"; "18:26:49"="Intel"
    "88:C9:B3"="PC / NIC"; "98:CD:AC"="Shelly"; "E8:68:E7"="Shelly"
    "00:17:88"="Philips Hue"; "EC:B5:FA"="Philips Hue"
}

function Test-RandomizedMac([string]$mac) {
    if (-not $mac -or $mac.Length -lt 2) { return $false }
    return ($mac.Substring(1, 1).ToUpper() -in @('2', '6', 'A', 'E'))
}

function Lookup-Vendor([string]$mac) {
    if (-not $mac -or $mac.Length -lt 8) { return "Unknown Vendor" }
    $prefix = $mac.Substring(0, 8).ToUpper()
    if ($OuiMap.ContainsKey($prefix)) { return $OuiMap[$prefix] }
    if (Test-RandomizedMac $mac) { return "Private / Randomized MAC" }
    return "Unknown Vendor"
}

function Resolve-ShortHost([string]$ip) {
    if (-not $ip) { return "" }
    try {
        $entry = [System.Net.Dns]::GetHostEntry($ip)
        if ($entry -and $entry.HostName -and $entry.HostName -ne $ip) {
            return ($entry.HostName -split '\.')[0]
        }
    } catch {}
    return ""
}

function Test-InternetConnectivity {
    $pingTasks = [System.Collections.Generic.List[object]]::new()
    foreach ($target in @("1.1.1.1", "8.8.8.8")) {
        try {
            $p = [System.Net.NetworkInformation.Ping]::new()
            $pingTasks.Add([pscustomobject]@{
                Pinger = $p
                Task   = $p.SendPingAsync($target, 800)
            })
        } catch {}
    }

    $bestRtt = $null
    if ($pingTasks.Count -gt 0) {
        $taskArr = [System.Threading.Tasks.Task[]]@($pingTasks | ForEach-Object { $_.Task })
        try { [System.Threading.Tasks.Task]::WaitAll($taskArr, 1000) | Out-Null } catch {}
        foreach ($pt in $pingTasks) {
            try {
                if ($pt.Task.IsCompleted -and -not $pt.Task.IsFaulted -and $pt.Task.Result.Status -eq 'Success') {
                    $rtt = [int]$pt.Task.Result.RoundtripTime
                    if ($null -eq $bestRtt -or $rtt -lt $bestRtt) {
                        $bestRtt = $rtt
                    }
                }
            } catch {}
            try { $pt.Pinger.Dispose() } catch {}
        }
    }

    if ($null -ne $bestRtt) {
        return @{ online = $true; pingMs = $bestRtt }
    }

    $tcpEndpoints = @(
        @{ host = "1.1.1.1"; port = 443 },
        @{ host = "8.8.8.8"; port = 53 }
    )
    foreach ($ep in $tcpEndpoints) {
        $client = $null
        try {
            $swTcp = [System.Diagnostics.Stopwatch]::StartNew()
            $client = [System.Net.Sockets.TcpClient]::new()
            $ar = $client.BeginConnect([string]$ep.host, [int]$ep.port, $null, $null)
            if ($ar.AsyncWaitHandle.WaitOne(1200, $false)) {
                $client.EndConnect($ar)
                $swTcp.Stop()
                if ($client.Connected) {
                    return @{ online = $true; pingMs = [int]$swTcp.ElapsedMilliseconds }
                }
            }
        } catch {} finally {
            if ($client) {
                try { $client.Close() } catch {}
                try { $client.Dispose() } catch {}
            }
        }
    }

    return @{ online = $false; pingMs = $null }
}

function Set-Prop($obj, [string]$name, $val) {
    if ($obj.PSObject.Properties[$name]) {
        $obj.$name = $val
    } else {
        $obj | Add-Member -NotePropertyName $name -NotePropertyValue $val
    }
}

function Get-NodeMacList($node) {
    $list = [System.Collections.Generic.List[string]]::new()
    if ($node.PSObject.Properties['macs'] -and $node.macs) {
        foreach ($m in @($node.macs)) {
            $nm = Normalize-Mac $m
            if ($nm -and -not $list.Contains($nm)) { $list.Add($nm) }
        }
    }
    if ($node.PSObject.Properties['mac'] -and $node.mac) {
        foreach ($part in ($node.mac -split '[/,; ]+')) {
            $nm = Normalize-Mac $part
            if ($nm -and -not $list.Contains($nm)) { $list.Add($nm) }
        }
    }
    return @($list)
}

function Get-MacLookupConfig {
    $enabled = $true
    $ttlDays = 30
    $apiKey = ""
    $sPath = Join-Path $PSScriptRoot "settings.json"
    if (Test-Path -LiteralPath $sPath -PathType Leaf) {
        try {
            $raw = Get-Content -LiteralPath $sPath -Raw -Encoding UTF8 -ErrorAction Stop
            if (-not [string]::IsNullOrWhiteSpace($raw)) {
                $parsed = $raw | ConvertFrom-Json -ErrorAction Stop
                if ($parsed -and $parsed.PSObject.Properties['maclookup'] -and $parsed.maclookup) {
                    $ml = $parsed.maclookup
                    if ($ml.PSObject.Properties['enabled'] -and $null -ne $ml.enabled) {
                        $enabled = [bool]$ml.enabled
                    }
                    if ($ml.PSObject.Properties['cacheTtlDays'] -and $null -ne $ml.cacheTtlDays) {
                        try {
                            $ttlDays = [Math]::Max(1, [Math]::Min(365, [int]$ml.cacheTtlDays))
                        } catch {}
                    }
                    if ($ml.PSObject.Properties['apiKey'] -and $null -ne $ml.apiKey) {
                        $apiKey = ([string]$ml.apiKey).Trim()
                    }
                }
            }
        } catch {}
    }
    return @{ enabled = $enabled; cacheTtlDays = $ttlDays; apiKey = $apiKey }
}

function Read-MacCacheQuick {
    $macs = @{}
    $prefixes = @{}
    $cPath = Join-Path $PSScriptRoot "mac-cache.json"
    if (Test-Path -LiteralPath $cPath -PathType Leaf) {
        try {
            $raw = Get-Content -LiteralPath $cPath -Raw -Encoding UTF8 -ErrorAction Stop
            if (-not [string]::IsNullOrWhiteSpace($raw)) {
                $parsed = $raw | ConvertFrom-Json -ErrorAction Stop
                if ($parsed) {
                    if ($parsed.PSObject.Properties['macs'] -and $parsed.macs) {
                        foreach ($p in $parsed.macs.PSObject.Properties) {
                            $k = ([string]$p.Name).Trim().ToUpperInvariant()
                            if ($k) { $macs[$k] = $p.Value }
                        }
                    }
                    if ($parsed.PSObject.Properties['prefixes'] -and $parsed.prefixes) {
                        foreach ($p in $parsed.prefixes.PSObject.Properties) {
                            $k = ([string]$p.Name).Trim().ToUpperInvariant()
                            if ($k) { $prefixes[$k] = $p.Value }
                        }
                    }
                }
            }
        } catch {}
    }
    return @{ macs = $macs; prefixes = $prefixes }
}

function Write-MacCacheQuick($cache) {
    $cPath = Join-Path $PSScriptRoot "mac-cache.json"
    $macsOut = [ordered]@{}
    $prefixesOut = [ordered]@{}
    if ($cache) {
        if ($cache['macs']) {
            foreach ($k in ($cache['macs'].Keys | Sort-Object)) { $macsOut[$k] = $cache['macs'][$k] }
        }
        if ($cache['prefixes']) {
            foreach ($k in ($cache['prefixes'].Keys | Sort-Object)) { $prefixesOut[$k] = $cache['prefixes'][$k] }
        }
    }
    $outObj = [pscustomobject][ordered]@{
        macs     = [pscustomobject]$macsOut
        prefixes = [pscustomobject]$prefixesOut
    }
    try {
        $tmpPath = "$cPath.tmp"
        $outObj | ConvertTo-Json -Depth 8 | Set-Content -Path $tmpPath -Encoding UTF8 -ErrorAction Stop
        Move-Item -LiteralPath $tmpPath -Destination $cPath -Force -ErrorAction Stop
    } catch {}
}

function Test-MacCacheEntryFreshQuick($entry, [int]$cacheTtlDays) {
    if (-not $entry) { return $false }
    if ($entry.PSObject.Properties['source'] -and $entry.source -in @("local-oui", "local-rand")) {
        return $false
    }
    if (-not $entry.PSObject.Properties['fetchedAt'] -or [string]::IsNullOrWhiteSpace([string]$entry.fetchedAt)) {
        return $false
    }
    $parsedDt = [datetimeoffset]::MinValue
    if (-not [datetimeoffset]::TryParse(([string]$entry.fetchedAt), [System.Globalization.CultureInfo]::InvariantCulture, [System.Globalization.DateTimeStyles]::RoundtripKind, [ref]$parsedDt)) {
        return $false
    }
    $isFound = ($entry.PSObject.Properties['found'] -and $null -ne $entry.found -and [bool]$entry.found)
    $ttlDays = if ($isFound) { $cacheTtlDays } else { [Math]::Min(7, $cacheTtlDays) }
    $ageDays = ([datetimeoffset]::UtcNow - $parsedDt.ToUniversalTime()).TotalDays
    return ($ageDays -ge -1.0 -and $ageDays -lt $ttlDays)
}

function ConvertTo-NormalizedMacInfoQuick($rawObj, [string]$formattedMac, [string]$fallbackPrefix = "") {
    $found = if ($rawObj -and $rawObj.PSObject.Properties['found'] -and $null -ne $rawObj.found) { [bool]$rawObj.found } else { $false }
    $company = if ($rawObj -and $rawObj.PSObject.Properties['company'] -and $null -ne $rawObj.company) { ([string]$rawObj.company).Trim() } else { "" }
    $country = if ($rawObj -and $rawObj.PSObject.Properties['country'] -and $null -ne $rawObj.country) { ([string]$rawObj.country).Trim() } else { "" }
    $address = if ($rawObj -and $rawObj.PSObject.Properties['address'] -and $null -ne $rawObj.address) { ([string]$rawObj.address).Trim() } else { "" }
    $rawPfx = if ($rawObj -and $rawObj.PSObject.Properties['macPrefix'] -and $null -ne $rawObj.macPrefix) { (([string]$rawObj.macPrefix) -replace '[:\-\.\s]', '').ToUpperInvariant() } else { "" }
    if (-not $rawPfx -and $found -and $fallbackPrefix) { $rawPfx = $fallbackPrefix }
    $blockType = if ($rawObj -and $rawObj.PSObject.Properties['blockType'] -and $null -ne $rawObj.blockType) { ([string]$rawObj.blockType).Trim() } else { "" }
    $blockStart = if ($rawObj -and $rawObj.PSObject.Properties['blockStart'] -and $null -ne $rawObj.blockStart) { (([string]$rawObj.blockStart) -replace '[:\-\.\s]', '').ToUpperInvariant() } else { "" }
    $blockEnd = if ($rawObj -and $rawObj.PSObject.Properties['blockEnd'] -and $null -ne $rawObj.blockEnd) { (([string]$rawObj.blockEnd) -replace '[:\-\.\s]', '').ToUpperInvariant() } else { "" }
    $blockSize = [int64]0
    if ($rawObj -and $rawObj.PSObject.Properties['blockSize'] -and $null -ne $rawObj.blockSize) {
        try { $blockSize = [int64]$rawObj.blockSize } catch { $blockSize = [int64]0 }
    }
    $updated = if ($rawObj -and $rawObj.PSObject.Properties['updated'] -and $null -ne $rawObj.updated) { ([string]$rawObj.updated).Trim() } else { "" }
    $isRand = if ($rawObj -and $rawObj.PSObject.Properties['isRand'] -and $null -ne $rawObj.isRand) { [bool]$rawObj.isRand } else { $false }
    $isPrivate = if ($rawObj -and $rawObj.PSObject.Properties['isPrivate'] -and $null -ne $rawObj.isPrivate) { [bool]$rawObj.isPrivate } else { $false }
    $source = if ($rawObj -and $rawObj.PSObject.Properties['source'] -and -not [string]::IsNullOrWhiteSpace([string]$rawObj.source)) { ([string]$rawObj.source).Trim() } else { "maclookup.app" }
    $fetchedAt = if ($rawObj -and $rawObj.PSObject.Properties['fetchedAt'] -and -not [string]::IsNullOrWhiteSpace([string]$rawObj.fetchedAt)) { ([string]$rawObj.fetchedAt).Trim() } else { [datetime]::UtcNow.ToString("o") }

    return [pscustomobject][ordered]@{
        mac        = $formattedMac
        found      = $found
        company    = $company
        country    = $country
        address    = $address
        macPrefix  = $rawPfx
        blockType  = $blockType
        blockStart = $blockStart
        blockEnd   = $blockEnd
        blockSize  = $blockSize
        updated    = $updated
        isRand     = $isRand
        isPrivate  = $isPrivate
        source     = $source
        fetchedAt  = $fetchedAt
    }
}

function Resolve-MacInfoQuick {
    param(
        [string]$Mac,
        $Cache,
        $Config,
        $State,
        [switch]$CacheOnly
    )

    $hexClean = ($Mac -replace '[:\-\.\s]', '').ToUpperInvariant()
    if ($hexClean -notmatch '^[0-9A-F]{6,12}$') { return $null }
    $formattedMac = if (($hexClean.Length % 2) -eq 0) { $hexClean -replace '(.{2})(?=.)', '$1:' } else { $hexClean }
    $pfx6 = $hexClean.Substring(0, 6)
    $ttlDays = [int]$Config['cacheTtlDays']

    if ($Cache['macs'].ContainsKey($hexClean)) {
        $cand = $Cache['macs'][$hexClean]
        if (Test-MacCacheEntryFreshQuick $cand $ttlDays) {
            return (ConvertTo-NormalizedMacInfoQuick $cand $formattedMac $pfx6)
        }
    }
    foreach ($plen in @(9, 7, 6)) {
        if ($hexClean.Length -ge $plen) {
            $pfxCand = $hexClean.Substring(0, $plen)
            if ($Cache['prefixes'].ContainsKey($pfxCand)) {
                $cand = $Cache['prefixes'][$pfxCand]
                if (Test-MacCacheEntryFreshQuick $cand $ttlDays) {
                    return (ConvertTo-NormalizedMacInfoQuick $cand $formattedMac $pfxCand)
                }
            }
        }
    }

    if ($CacheOnly -or -not [bool]$Config['enabled'] -or [bool]$State['rateLimited']) {
        return $null
    }

    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    } catch {}

    if ($State['lastCallUtc'] -ne [datetime]::MinValue) {
        $gapMs = ([datetime]::UtcNow - $State['lastCallUtc']).TotalMilliseconds
        if ($gapMs -lt 120) { Start-Sleep -Milliseconds ([int](120 - $gapMs)) }
    }
    $State['lastCallUtc'] = [datetime]::UtcNow

    $apiUrl = "https://api.maclookup.app/v2/macs/$hexClean"
    $apiKey = [string]$Config['apiKey']
    if (-not [string]::IsNullOrWhiteSpace($apiKey)) {
        $apiUrl = "{0}?apiKey={1}" -f $apiUrl, [System.Uri]::EscapeDataString($apiKey)
    }

    try {
        $req = [System.Net.HttpWebRequest]::Create($apiUrl)
        $req.Method = "GET"
        $req.Timeout = 2500
        $req.ReadWriteTimeout = 2500
        $req.KeepAlive = $false
        $req.Accept = "application/json"
        $req.UserAgent = "LanMap/1.0"
        $resp = [System.Net.HttpWebResponse]$req.GetResponse()
        $jsonText = ""
        try {
            $sr = [System.IO.StreamReader]::new($resp.GetResponseStream(), [System.Text.Encoding]::UTF8)
            try { $jsonText = $sr.ReadToEnd() } finally { $sr.Dispose() }
        } finally {
            $resp.Close()
        }
        $apiData = $jsonText | ConvertFrom-Json -ErrorAction Stop
        if ($apiData -and (-not $apiData.PSObject.Properties['success'] -or $apiData.success -ne $false)) {
            $info = ConvertTo-NormalizedMacInfoQuick $apiData $formattedMac ""
            $Cache['macs'][$hexClean] = $info
            if ($info.macPrefix -match '^[0-9A-F]{6,12}$') {
                $Cache['prefixes'][$info.macPrefix] = $info
            }
            Write-MacCacheQuick $Cache
            return $info
        } elseif ($apiData -and $apiData.PSObject.Properties['error'] -and ([string]$apiData.error -match 'rate|limit|429')) {
            $State['rateLimited'] = $true
        }
    } catch {
        $errMsg = $_.Exception.Message
        if (-not [string]::IsNullOrEmpty($apiKey)) {
            $errMsg = $errMsg.Replace($apiKey, "***")
            $errMsg = $errMsg.Replace([System.Uri]::EscapeDataString($apiKey), "***")
        }
        try {
            $errResp = $_.Exception.Response
            if ($errResp -is [System.Net.HttpWebResponse]) {
                if ([int]$errResp.StatusCode -eq 429) { $State['rateLimited'] = $true }
                $errResp.Close()
            }
        } catch {}
    }
    return $null
}

$topo = Get-Content -Path $TopologyPath -Raw -Encoding UTF8 | ConvertFrom-Json

# Determine subnet prefix from topology.meta.subnet (default 192.168.0)
$subnetPrefix = "192.168.0"
if ($topo.meta.subnet -match '^(\d+\.\d+\.\d+)\.') {
    $subnetPrefix = $matches[1]
}

# 1. Capture local machine IP(s) and MAC(s) on this subnet
$liveByMac = @{}   # MAC -> List of @{ ip; pingMs }
$liveByIp  = @{}   # IP  -> @{ mac; pingMs }

foreach ($nic in [System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()) {
    if ($nic.OperationalStatus -ne 'Up') { continue }
    $macBytes = $nic.GetPhysicalAddress().GetAddressBytes()
    $nicMac = if ($macBytes.Length -eq 6) { ($macBytes | ForEach-Object { $_.ToString("X2") }) -join ":" } else { $null }
    foreach ($ua in $nic.GetIPProperties().UnicastAddresses) {
        if ($ua.Address.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) { continue }
        $ipStr = $ua.Address.IPAddressToString
        if ($ipStr.StartsWith("$subnetPrefix.")) {
            $liveByIp[$ipStr] = @{ mac = $nicMac; pingMs = 0 }
        }
    }
}

# 2. Fast parallel async ICMP ping sweep across the /24 (triggers ARP on LAN too)
$tasks = [System.Collections.Generic.List[object]]::new()
for ($i = 1; $i -le 254; $i++) {
    $targetIp = "$subnetPrefix.$i"
    if ($liveByIp.ContainsKey($targetIp)) { continue }
    $pinger = [System.Net.NetworkInformation.Ping]::new()
    $tasks.Add([pscustomobject]@{
        Ip     = $targetIp
        Pinger = $pinger
        Task   = $pinger.SendPingAsync($targetIp, $PingTimeoutMs)
    })
}

$allTasks = [System.Threading.Tasks.Task[]]@($tasks | ForEach-Object { $_.Task })
try { [System.Threading.Tasks.Task]::WaitAll($allTasks, 2500) | Out-Null } catch {}

$pingResponders = @{}
foreach ($t in $tasks) {
    try {
        if ($t.Task.IsCompleted -and -not $t.Task.IsFaulted -and $t.Task.Result.Status -eq 'Success') {
            $pingResponders[$t.Ip] = [int]$t.Task.Result.RoundtripTime
        }
    } catch {}
    $t.Pinger.Dispose()
}

$inetCheck = Test-InternetConnectivity

# Brief pause so Windows finishes transitioning Delay/Probe ARP entries for ICMP-firewalled hosts
Start-Sleep -Milliseconds 350

# 3. Read Windows IPv4 neighbor (ARP) table
$arpByIp = @{}
try {
    $neighbors = Get-NetNeighbor -AddressFamily IPv4 -ErrorAction Stop | Where-Object {
        $_.IPAddress.StartsWith("$subnetPrefix.") -and $_.IPAddress -ne "$subnetPrefix.255"
    }
    foreach ($n in $neighbors) {
        $mac = Normalize-Mac $n.LinkLayerAddress
        if (-not $mac) { continue }
        $state = $n.State.ToString()
        if ($state -in @('Reachable', 'Delay', 'Probe', 'Stale')) {
            $arpByIp[$n.IPAddress] = @{ mac = $mac; state = $state }
        }
    }
} catch {}

# Combine ping responders + active ARP entries into liveByIp & liveByMac
foreach ($ip in $pingResponders.Keys) {
    $mac = if ($arpByIp.ContainsKey($ip)) { $arpByIp[$ip].mac } else { $null }
    $liveByIp[$ip] = @{ mac = $mac; pingMs = $pingResponders[$ip] }
}
foreach ($ip in $arpByIp.Keys) {
    if (-not $liveByIp.ContainsKey($ip)) {
        # Include Reachable/Delay/Probe/Stale (same criteria as scan-network.ps1)
        $liveByIp[$ip] = @{ mac = $arpByIp[$ip].mac; pingMs = $null }
    } elseif (-not $liveByIp[$ip].mac) {
        $liveByIp[$ip].mac = $arpByIp[$ip].mac
    }
}

foreach ($ip in $liveByIp.Keys) {
    $entry = $liveByIp[$ip]
    if ($entry.mac) {
        if (-not $liveByMac.ContainsKey($entry.mac)) {
            $liveByMac[$entry.mac] = [System.Collections.Generic.List[object]]::new()
        }
        $liveByMac[$entry.mac].Add([pscustomobject]@{ ip = $ip; pingMs = $entry.pingMs })
    }
}

# 4. Match against topology.json nodes (MAC primary, IP fallback for MAC-less nodes)
$nowIso = (Get-Date).ToString("o")
$macToNode = @{}
$ipOnlyToNode = @{}
$prevStatus = @{}

foreach ($node in $topo.nodes) {
    if ($node.PSObject.Properties['online']) { $prevStatus[$node.id] = $node.online }
    $macs = @(Get-NodeMacList $node)
    Set-Prop $node "macs" $macs
    if ($macs.Count -gt 0) { Set-Prop $node "mac" ($macs -join " / ") }

    $map = [ordered]@{}
    if ($node.PSObject.Properties['macIpMap'] -and $node.macIpMap) {
        foreach ($p in $node.macIpMap.PSObject.Properties) {
            $nm = Normalize-Mac $p.Name
            if ($nm) { $map[$nm] = @($p.Value) }
        }
    }
    Set-Prop $node "macIpMap" $map

    foreach ($m in $macs) { $macToNode[$m] = $node }
    if ($macs.Count -eq 0 -and $node.ips) {
        foreach ($ip in @($node.ips)) { $ipOnlyToNode[$ip] = $node }
    }
}

$seenNodeIds = [System.Collections.Generic.HashSet[string]]::new()
$ipChanges = @()
$newMacs = @()
$macLookupConfig = Get-MacLookupConfig
$macLookupCache = Read-MacCacheQuick
$macLookupState = @{ rateLimited = $false; lastCallUtc = [datetime]::MinValue }

foreach ($mac in $liveByMac.Keys) {
    $entries = @($liveByMac[$mac])
    $scannedIps = @($entries | ForEach-Object { $_.ip } | Select-Object -Unique | Sort-Object { [int]($_ -split '\.')[-1] })
    $matchedNode = $null

    if ($macToNode.ContainsKey($mac)) {
        $matchedNode = $macToNode[$mac]
    } else {
        foreach ($sip in $scannedIps) {
            if ($ipOnlyToNode.ContainsKey($sip)) {
                $matchedNode = $ipOnlyToNode[$sip]
                $updatedNodeMacs = @($matchedNode.macs) + @($mac) | Select-Object -Unique
                Set-Prop $matchedNode "macs" @($updatedNodeMacs)
                Set-Prop $matchedNode "mac" ($updatedNodeMacs -join " / ")
                $macToNode[$mac] = $matchedNode
                break
            }
        }
    }

    if ($matchedNode) {
        [void]$seenNodeIds.Add($matchedNode.id)
        $oldIps = @($matchedNode.ips)
        $matchedNode.macIpMap[$mac] = $scannedIps

        $combinedIps = [System.Collections.Generic.List[string]]::new()
        foreach ($mKey in $matchedNode.macs) {
            if ($matchedNode.macIpMap.Contains($mKey)) {
                foreach ($ipVal in @($matchedNode.macIpMap[$mKey])) {
                    if ($ipVal -and -not $combinedIps.Contains($ipVal)) { $combinedIps.Add($ipVal) }
                }
            }
        }
        $newIps = @($combinedIps)
        if ($newIps.Count -gt 0 -and (($oldIps -join ',') -ne ($newIps -join ','))) {
            $ipChanges += "$($matchedNode.label): $($oldIps -join ',') -> $($newIps -join ',')"
            Set-Prop $matchedNode "ips" $newIps
        }

        $firstPing = ($entries | Where-Object { $null -ne $_.pingMs } | Select-Object -First 1).pingMs
        if ($null -ne $firstPing) { Set-Prop $matchedNode "pingMs" $firstPing }
        Set-Prop $matchedNode "lastSeen" $nowIso
        Set-Prop $matchedNode "online" $true
    } else {
        $firstIp = if ($scannedIps.Count -gt 0) { $scannedIps[0] } else { "" }
        $firstPing = ($entries | Where-Object { $null -ne $_.pingMs } | Select-Object -First 1).pingMs
        $vendor = Lookup-Vendor $mac
        $isRand = Test-RandomizedMac $mac
        $macInfoObj = $null
        if (-not $isRand) {
            if ($vendor -eq "Unknown Vendor") {
                $macInfoObj = Resolve-MacInfoQuick -Mac $mac -Cache $macLookupCache -Config $macLookupConfig -State $macLookupState
                if ($macInfoObj -and $macInfoObj.found -and -not [string]::IsNullOrWhiteSpace([string]$macInfoObj.company)) {
                    $vendor = [string]$macInfoObj.company
                }
            } else {
                $macInfoObj = Resolve-MacInfoQuick -Mac $mac -Cache $macLookupCache -Config $macLookupConfig -State $macLookupState -CacheOnly
            }
        }
        $newItem = [pscustomobject][ordered]@{
            mac        = $mac
            ips        = @($scannedIps)
            vendor     = $vendor
            randomized = $isRand
            hostname   = (Resolve-ShortHost $firstIp)
            pingMs     = $firstPing
            seenAt     = $nowIso
        }
        if ($null -ne $macInfoObj) {
            Set-Prop $newItem "macInfo" $macInfoObj
        }
        $newMacs += $newItem
    }
}

# Also catch any ping-only responders without ARP entry by IP match
foreach ($ip in $liveByIp.Keys) {
    if ($liveByIp[$ip].mac) { continue }
    foreach ($node in $topo.nodes) {
        if ($node.ips -and (@($node.ips) -contains $ip)) {
            [void]$seenNodeIds.Add($node.id)
            if ($null -ne $liveByIp[$ip].pingMs) { Set-Prop $node "pingMs" $liveByIp[$ip].pingMs }
            Set-Prop $node "lastSeen" $nowIso
            Set-Prop $node "online" $true
            break
        }
    }
}

$cameOnline = @()
$wentOffline = @()
$onlineCount = 0
$offlineCount = 0

foreach ($node in $topo.nodes) {
    $hasIp = $node.PSObject.Properties['ips'] -and $node.ips -and (@($node.ips).Count -gt 0)
    $isWanNode = $node.PSObject.Properties['category'] -and ($node.category -in @('wan', 'modem'))
    $isMeshChild = ($node.PSObject.Properties['dirigeraId'] -and -not [string]::IsNullOrWhiteSpace([string]$node.dirigeraId)) -or ($node.PSObject.Properties['protocol'] -and ($node.protocol -in @('zigbee', 'matter')))
    if ($isWanNode) {
        if ($inetCheck.online) {
            Set-Prop $node "online" $true
            Set-Prop $node "lastSeen" $nowIso
            if ($node.category -eq 'wan' -and $null -ne $inetCheck.pingMs) {
                Set-Prop $node "pingMs" ([int]$inetCheck.pingMs)
            }
            $onlineCount++
            if ($prevStatus.ContainsKey($node.id) -and $prevStatus[$node.id] -eq $false) {
                $cameOnline += $node.label
            }
        } else {
            Set-Prop $node "online" $false
            $offlineCount++
            if ($prevStatus.ContainsKey($node.id) -and $prevStatus[$node.id] -eq $true) {
                $wentOffline += $node.label
            }
        }
    } elseif ($isMeshChild) {
        if ($node.PSObject.Properties['online']) {
            if ($node.online -eq $true) { $onlineCount++ }
            elseif ($node.online -eq $false) { $offlineCount++ }
        }
    } elseif ($seenNodeIds.Contains($node.id)) {
        Set-Prop $node "online" $true
        $onlineCount++
        if ($prevStatus.ContainsKey($node.id) -and $prevStatus[$node.id] -eq $false) {
            $cameOnline += $node.label
        }
    } elseif ($node.discovered -or $hasIp) {
        Set-Prop $node "online" $false
        $offlineCount++
        if ($prevStatus.ContainsKey($node.id) -and $prevStatus[$node.id] -eq $true) {
            $wentOffline += $node.label
        }
    }
}

$topo.meta.scannedAt = $nowIso
$topo.meta.version = ([int]$topo.meta.version) + 1
$topo | ConvertTo-Json -Depth 8 | Set-Content -Path $TopologyPath -Encoding UTF8

$syncScript = Join-Path $PSScriptRoot "sync-map-data.ps1"
if (Test-Path $syncScript) {
    & $syncScript -JsonPath $TopologyPath | Out-Null
}

$sw.Stop()

$result = [pscustomobject][ordered]@{
    ok             = $true
    scannedAt      = $nowIso
    durationMs     = [int]$sw.ElapsedMilliseconds
    version        = $topo.meta.version
    internetOnline = [bool]$inetCheck.online
    online         = $onlineCount
    offline        = $offlineCount
    cameOnline     = @($cameOnline)
    wentOffline    = @($wentOffline)
    ipChanges      = @($ipChanges)
    newMacs        = @($newMacs)
    topology       = $topo
}

if ($Json) {
    $result | ConvertTo-Json -Depth 10 -Compress
} else {
    Write-Host ("Quick status check completed in {0} ms (v{1}): {2} online, {3} offline" -f $result.durationMs, $result.version, $onlineCount, $offlineCount) -ForegroundColor Cyan
    if ($cameOnline.Count -gt 0)  { Write-Host ("  Came online : " + ($cameOnline -join ', ')) -ForegroundColor Green }
    if ($wentOffline.Count -gt 0) { Write-Host ("  Went offline: " + ($wentOffline -join ', ')) -ForegroundColor Red }
    if ($ipChanges.Count -gt 0)   { Write-Host ("  IP changes  : " + ($ipChanges -join '; ')) -ForegroundColor Yellow }
}
