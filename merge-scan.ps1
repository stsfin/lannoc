<#
.SYNOPSIS
    Merges scan-results.json into topology.json using MAC addresses as the primary device identity.
.DESCRIPTION
    Matches discovered LAN hosts to existing topology.json nodes by MAC address (`macs` array / `macIpMap`),
    so DHCP IP changes automatically update the right node without breaking names, rooms, icons, coordinates,
    or switch/AP connections. Falls back to IP matching only for nodes that do not yet have a recorded MAC.
    Automatically syncs topology-data.js after saving.
#>

param(
    [string]$ScanPath = (Join-Path $PSScriptRoot "scan-results.json"),
    [string]$TopologyPath = (Join-Path $PSScriptRoot "topology.json"),
    [switch]$AddNew,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

function Normalize-Mac([string]$m) {
    if (-not $m) { return $null }
    $clean = ($m.Trim().ToUpper() -replace '-', ':')
    if ($clean -match '^([0-9A-F]{2}:){5}[0-9A-F]{2}$') { return $clean }
    return $null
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

function Set-Prop($obj, [string]$name, $val) {
    if ($obj.PSObject.Properties[$name]) {
        $obj.$name = $val
    } else {
        $obj | Add-Member -NotePropertyName $name -NotePropertyValue $val
    }
}

$scan = Get-Content -Path $ScanPath -Raw -Encoding UTF8 | ConvertFrom-Json
$topo = Get-Content -Path $TopologyPath -Raw -Encoding UTF8 | ConvertFrom-Json

# 1. Ensure every node has normalized `macs` array and `macIpMap`
$macToNode = @{}
$ipOnlyToNode = @{}

foreach ($node in $topo.nodes) {
    $macs = @(Get-NodeMacList $node)
    Set-Prop $node "macs" $macs
    if ($macs.Count -gt 0) {
        Set-Prop $node "mac" ($macs -join " / ")
    }

    # Build/preserve macIpMap (MAC -> array of IPs seen for that MAC)
    $map = [ordered]@{}
    if ($node.PSObject.Properties['macIpMap'] -and $node.macIpMap) {
        foreach ($p in $node.macIpMap.PSObject.Properties) {
            $nm = Normalize-Mac $p.Name
            if ($nm) { $map[$nm] = @($p.Value) }
        }
    }
    if ($map.Count -eq 0 -and $macs.Count -gt 0 -and $node.ips) {
        $ipsArr = @($node.ips)
        if ($macs.Count -eq 1) {
            $map[$macs[0]] = $ipsArr
        } elseif ($macs.Count -eq $ipsArr.Count) {
            for ($k = 0; $k -lt $macs.Count; $k++) {
                $map[$macs[$k]] = @($ipsArr[$k])
            }
        }
    }
    Set-Prop $node "macIpMap" $map

    foreach ($m in $macs) {
        $macToNode[$m] = $node
    }
    if ($macs.Count -eq 0 -and $node.ips) {
        foreach ($ip in @($node.ips)) {
            $ipOnlyToNode[$ip] = $node
        }
    }
}

# Group scanned hosts by MAC (supports multi-IP hosts like TrueNAS .2/.3/.26 or Pi .105/.159)
$scanByMac = @{}
foreach ($h in $scan.hosts) {
    $m = Normalize-Mac $h.mac
    if (-not $m) { continue }
    if (-not $scanByMac.ContainsKey($m)) {
        $scanByMac[$m] = [System.Collections.Generic.List[object]]::new()
    }
    $scanByMac[$m].Add($h)
}

$seenNodeIds = [System.Collections.Generic.HashSet[string]]::new()
$ipChanges = @()
$macCaptured = @()
$newDevices = @()

foreach ($mac in $scanByMac.Keys) {
    $entries = @($scanByMac[$mac])
    $scannedIps = @($entries | ForEach-Object { $_.ip } | Select-Object -Unique)
    $matchedNode = $null

    if ($macToNode.ContainsKey($mac)) {
        $matchedNode = $macToNode[$mac]
    } else {
        # Fallback: match MAC-less node by IP and bind the newly observed MAC to it
        foreach ($sip in $scannedIps) {
            if ($ipOnlyToNode.ContainsKey($sip)) {
                $matchedNode = $ipOnlyToNode[$sip]
                $newMacs = @($matchedNode.macs) + @($mac) | Select-Object -Unique
                Set-Prop $matchedNode "macs" @($newMacs)
                Set-Prop $matchedNode "mac" ($newMacs -join " / ")
                $macToNode[$mac] = $matchedNode
                $macCaptured += "$($matchedNode.label) ($sip) -> bound MAC $mac"
                break
            }
        }
    }

    if ($matchedNode) {
        [void]$seenNodeIds.Add($matchedNode.id)
        $oldIps = @($matchedNode.ips)

        # Update this specific MAC's IPs inside macIpMap
        $matchedNode.macIpMap[$mac] = $scannedIps

        # Rebuild combined `ips` across all bound MACs (preserving other NICs' last known IPs)
        $combinedIps = [System.Collections.Generic.List[string]]::new()
        foreach ($mKey in $matchedNode.macs) {
            if ($matchedNode.macIpMap.Contains($mKey)) {
                foreach ($ipVal in @($matchedNode.macIpMap[$mKey])) {
                    if ($ipVal -and -not $combinedIps.Contains($ipVal)) { $combinedIps.Add($ipVal) }
                }
            }
        }
        $newIps = @($combinedIps)
        if (($oldIps -join ',') -ne ($newIps -join ',')) {
            $ipChanges += "$($matchedNode.label) [$mac]: $($oldIps -join ',') -> $($newIps -join ',')"
            Set-Prop $matchedNode "ips" $newIps
        }

        # Update telemetry (ports, pingMs, lastSeen, online)
        $allPorts = @($entries | ForEach-Object { $_.openPorts } | Where-Object { $_ -is [int] -or $_ -is [long] } | Select-Object -Unique | Sort-Object)
        if ($allPorts.Count -gt 0) {
            $mergedPorts = @(@($matchedNode.ports) + $allPorts | Where-Object { $_ -is [int] -or $_ -is [long] } | Select-Object -Unique | Sort-Object)
            Set-Prop $matchedNode "ports" $mergedPorts
        }
        $firstPing = ($entries | Where-Object { $null -ne $_.pingMs } | Select-Object -First 1).pingMs
        if ($null -ne $firstPing) { Set-Prop $matchedNode "pingMs" $firstPing }
        Set-Prop $matchedNode "lastSeen" $scan.scannedAt
        Set-Prop $matchedNode "online" $true
    } else {
        $first = $entries[0]
        $newDevices += [pscustomobject]@{
            ip       = ($scannedIps -join ', ')
            mac      = $mac
            vendor   = $first.vendor
            hostname = $first.hostname
            ports    = (@($entries | ForEach-Object { $_.openPorts } | Where-Object { $_ -is [int] -or $_ -is [long] } | Select-Object -Unique | Sort-Object) -join ',')
            entries  = $entries
            ips      = $scannedIps
        }
    }
}

# Mark online/offline status on all IP-bearing / discovered nodes (Layer-2 switches stay unmarked)
$offlineNodes = @()
foreach ($node in $topo.nodes) {
    $hasIp = $node.PSObject.Properties['ips'] -and $node.ips -and (@($node.ips).Count -gt 0)
    if ($seenNodeIds.Contains($node.id)) {
        Set-Prop $node "online" $true
    } elseif ($node.discovered -or $hasIp) {
        Set-Prop $node "online" $false
        $offlineNodes += $node
    }
}

# Optionally append brand-new MACs to topology.json
if ($AddNew -and $newDevices.Count -gt 0) {
    $maxY = ($topo.nodes | Measure-Object -Property y -Maximum).Maximum
    $nextX = 1940
    $nextY = [int]$maxY + 115
    foreach ($nd in $newDevices) {
        $ipSlug = ($nd.ips[0] -split '\.')[-1]
        $newId = "dev-$ipSlug-" + ($nd.mac.Substring($nd.mac.Length - 5) -replace ':', '').ToLower()
        $label = if ($nd.hostname) { "$($nd.hostname) (.$ipSlug)" } elseif ($nd.vendor) { "$($nd.vendor) (.$ipSlug)" } else { "New Device (.$ipSlug)" }
        $newNode = [pscustomobject][ordered]@{
            id         = $newId
            label      = $label
            category   = "unknown"
            discovered = $true
            confirmed  = $false
            ips        = @($nd.ips)
            mac        = $nd.mac
            macs       = @($nd.mac)
            macIpMap   = @{ $nd.mac = @($nd.ips) }
            vendor     = if ($nd.vendor) { $nd.vendor } else { "Unknown" }
            ports      = @($nd.entries | ForEach-Object { $_.openPorts } | Where-Object { $_ -is [int] -or $_ -is [long] } | Select-Object -Unique | Sort-Object)
            pingMs     = ($nd.entries | Where-Object { $null -ne $_.pingMs } | Select-Object -First 1).pingMs
            room       = ""
            notes      = "Auto-discovered by MAC merge on $($scan.scannedAt)."
            lastSeen   = $scan.scannedAt
            online     = $true
            x          = $nextX
            y          = $nextY
        }
        $topo.nodes = @($topo.nodes) + @($newNode)
        $topo.links = @($topo.links) + @([pscustomobject][ordered]@{
            id        = "l-$newId"
            from      = "gw-1"
            to        = $newId
            type      = "wifi"
            label     = "New?"
            confirmed = $false
        })
        $nextX += 180
        if ($nextX > 2200) { $nextX = 1760; $nextY += 115 }
    }
}

Write-Host "=== MAC-Bound Topology Merge Summary ===" -ForegroundColor Cyan
Write-Host ("Matched online nodes : {0}" -f $seenNodeIds.Count) -ForegroundColor Green
Write-Host ("Offline since scan   : {0}" -f $offlineNodes.Count) -ForegroundColor $(if ($offlineNodes.Count -gt 0) { "Red" } else { "Gray" })
foreach ($off in $offlineNodes) {
    $offIp = if ($off.ips -and @($off.ips).Count -gt 0) { (@($off.ips) -join ', ') } else { "-" }
    Write-Host ("  - {0} ({1})" -f $off.label, $offIp) -ForegroundColor Red
}
Write-Host ("MACs bound to nodes  : {0}" -f $macToNode.Count) -ForegroundColor Green
Write-Host ("IP changes (by MAC)  : {0}" -f $ipChanges.Count) -ForegroundColor $(if ($ipChanges.Count -gt 0) { "Yellow" } else { "Gray" })
foreach ($c in $ipChanges) { Write-Host "  - $c" -ForegroundColor Yellow }
if ($macCaptured.Count -gt 0) {
    Write-Host ("MACs newly captured  : {0}" -f $macCaptured.Count) -ForegroundColor Cyan
    foreach ($mc in $macCaptured) { Write-Host "  - $mc" -ForegroundColor Cyan }
}
Write-Host ("Brand-new MACs found : {0}" -f $newDevices.Count) -ForegroundColor $(if ($newDevices.Count -gt 0) { "Magenta" } else { "Gray" })
foreach ($nd in $newDevices) {
    Write-Host ("  - {0} | {1} | {2} | {3}" -f $nd.ip, $nd.mac, $nd.vendor, $nd.hostname) -ForegroundColor Magenta
}

if (-not $DryRun) {
    $topo.meta.scannedAt = $scan.scannedAt
    $topo.meta.version = ([int]$topo.meta.version) + 1
    $topo | ConvertTo-Json -Depth 8 | Set-Content -Path $TopologyPath -Encoding UTF8
    Write-Host ("Saved MAC-bound topology v{0} to {1}" -f $topo.meta.version, $TopologyPath) -ForegroundColor Green

    $syncScript = Join-Path $PSScriptRoot "sync-map-data.ps1"
    if (Test-Path $syncScript) {
        & $syncScript -JsonPath $TopologyPath
    }
}
