<#
.SYNOPSIS
    Lightweight local HTTP server for the LAN Network Map with live quick-scan API.
.DESCRIPTION
    Serves network-map.html at http://localhost:8765/ and exposes POST /api/quick-scan
    which runs quick-check.ps1 (~1.5s) to refresh Online/Offline device statuses live.
    Binds strictly to loopback (127.0.0.1 / localhost) and requires no administrator rights.
#>

param(
    [int]$Port = 8765
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$quickScript = Join-Path $root "quick-check.ps1"
$syncScript = Join-Path $root "sync-map-data.ps1"
$topoPath = Join-Path $root "topology.json"
$settingsPath = Join-Path $root "settings.json"
$historyPath = Join-Path $root "history.json"
$macCachePath = Join-Path $root "mac-cache.json"
$backupsDir = Join-Path $root "backups"
$imagesDir = Join-Path $root "images"
$script:lastNewMacs = @()
$script:validAlertProviders = @("discord", "telegram", "homeassistant", "generic")
$script:macLookupCooldownUntil = [datetime]::MinValue
$script:macLookupLastCallUtc = [datetime]::MinValue
$script:authTokens = @{}
$script:wanHistory = [System.Collections.Generic.List[object]]::new()
$script:wanLastCheckUtc = [datetime]::MinValue
$script:dirigeraPendingPair = $null
$script:lastDirigeraStatus = @{
    connected        = $false
    lastSyncAt       = $null
    lastError        = $null
    hubName          = ""
    firmwareVersion  = ""
    totalDevices     = 0
    reachableDevices = 0
}
$script:lastHueStatus = @{
    connected        = $false
    lastSyncAt       = $null
    lastError        = $null
    hubName          = ""
    firmwareVersion  = ""
    totalDevices     = 0
    reachableDevices = 0
}
$script:lastHaStatus = @{
    connected    = $false
    lastSyncAt   = $null
    lastError    = $null
    locationName = ""
    version      = ""
    climateCount = 0
}

$script:OuiMap = @{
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

try {
    [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor [System.Net.SecurityProtocolType]::Tls12
} catch {}
try {
    [System.Net.ServicePointManager]::DefaultConnectionLimit = 64
} catch {}

if (-not ([System.Management.Automation.PSTypeName]'LanMapSsl').Type) {
    Add-Type -TypeDefinition @"
using System.Net.Security;
using System.Security.Cryptography.X509Certificates;
public static class LanMapSsl {
    public static bool AcceptAnyCert(object sender, X509Certificate cert, X509Chain chain, SslPolicyErrors errs) {
        return true;
    }
}
"@
}

function Set-ObjProp($obj, [string]$name, $val) {
    if ($obj.PSObject.Properties[$name]) {
        $obj.$name = $val
    } else {
        $obj | Add-Member -NotePropertyName $name -NotePropertyValue $val
    }
}

function Parse-PortSafe($val, [int]$defaultPort) {
    try {
        $p = [int]$val
        if ($p -ge 1 -and $p -le 65535) { return $p }
    } catch {}
    return $defaultPort
}

function Clamp-Int($val, [int]$minVal, [int]$maxVal, [int]$defaultVal) {
    try {
        $n = [int]$val
        return [Math]::Max($minVal, [Math]::Min($maxVal, $n))
    } catch {
        return $defaultVal
    }
}

function Format-MaskedWebhook([string]$url) {
    if ([string]::IsNullOrWhiteSpace($url)) { return "" }
    $u = $url.Trim()
    $dots = "$([char]0x2022)$([char]0x2022)$([char]0x2022)"
    try {
        $uri = [System.Uri]$u
        if ($uri.IsAbsoluteUri -and ($uri.Scheme -eq 'http' -or $uri.Scheme -eq 'https')) {
            return ("{0}://{1}/{2}" -f $uri.Scheme, $uri.Authority, $dots)
        }
    } catch {}
    if ($u.Length -gt 10) {
        return ($u.Substring(0, 4) + $dots)
    }
    return $dots
}

function Read-JsonFileSafe([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $null }
    $raw = Get-Content -LiteralPath $path -Raw -Encoding UTF8
    if ([string]::IsNullOrWhiteSpace($raw)) { return $null }
    $raw = $raw.TrimStart([char]0xFEFF)
    if ([string]::IsNullOrWhiteSpace($raw)) { return $null }
    return ($raw | ConvertFrom-Json)
}

function Write-JsonFileAtomic([string]$path, $obj, [int]$depth = 10) {
    $tmpPath = "$path.tmp"
    $obj | ConvertTo-Json -Depth $depth | Set-Content -Path $tmpPath -Encoding UTF8
    Move-Item -LiteralPath $tmpPath -Destination $path -Force
}

function Parse-AutoBackupHours($val, [int]$defaultVal) {
    try {
        $n = [int]$val
        if ($n -eq 0 -or $n -eq 24 -or $n -eq 168) { return $n }
    } catch {}
    return $defaultVal
}

function Test-ValidIPv4([string]$ip) {
    if ([string]::IsNullOrWhiteSpace($ip)) { return $null }
    $trimmed = $ip.Trim()
    if ($trimmed -notmatch '^\d{1,3}(\.\d{1,3}){3}$') { return $null }
    $parsedIp = $null
    if ([System.Net.IPAddress]::TryParse($trimmed, [ref]$parsedIp) -and $parsedIp.AddressFamily -eq [System.Net.Sockets.AddressFamily]::InterNetwork) {
        return $parsedIp.ToString()
    }
    return $null
}

function Invoke-Pbkdf2Sha256([string]$pin, [byte[]]$saltBytes, [int]$iterations = 200000, [int]$derivedBytesLen = 32) {
    $pinBytes = [System.Text.Encoding]::UTF8.GetBytes($pin)
    try {
        $kdf = [System.Security.Cryptography.Rfc2898DeriveBytes]::new($pinBytes, $saltBytes, $iterations, [System.Security.Cryptography.HashAlgorithmName]::SHA256)
        try {
            return $kdf.GetBytes($derivedBytesLen)
        } finally {
            $kdf.Dispose()
        }
    } catch {
        $hmac = [System.Security.Cryptography.HMACSHA256]::new($pinBytes)
        try {
            $hashLen = 32
            $blockCount = [int][Math]::Ceiling($derivedBytesLen / $hashLen)
            $out = New-Object byte[] ($blockCount * $hashLen)
            for ($blk = 1; $blk -le $blockCount; $blk++) {
                $blkBytes = [byte[]]@(
                    [byte](($blk -shr 24) -band 0xFF),
                    [byte](($blk -shr 16) -band 0xFF),
                    [byte](($blk -shr 8) -band 0xFF),
                    [byte]($blk -band 0xFF)
                )
                $init = New-Object byte[] ($saltBytes.Length + 4)
                [Array]::Copy($saltBytes, 0, $init, 0, $saltBytes.Length)
                [Array]::Copy($blkBytes, 0, $init, $saltBytes.Length, 4)
                $u = $hmac.ComputeHash($init)
                $t = New-Object byte[] $hashLen
                [Array]::Copy($u, 0, $t, 0, $hashLen)
                for ($iter = 2; $iter -le $iterations; $iter++) {
                    $u = $hmac.ComputeHash($u)
                    for ($j = 0; $j -lt $hashLen; $j++) {
                        $t[$j] = $t[$j] -bxor $u[$j]
                    }
                }
                [Array]::Copy($t, 0, $out, ($blk - 1) * $hashLen, $hashLen)
            }
            if ($out.Length -eq $derivedBytesLen) { return $out }
            $trimmed = New-Object byte[] $derivedBytesLen
            [Array]::Copy($out, 0, $trimmed, 0, $derivedBytesLen)
            return $trimmed
        } finally {
            $hmac.Dispose()
        }
    }
}

function Test-ConstantTimeEquals([byte[]]$a, [byte[]]$b) {
    if ($null -eq $a -or $null -eq $b -or $a.Length -ne $b.Length) { return $false }
    $diff = 0
    for ($i = 0; $i -lt $a.Length; $i++) {
        $diff = $diff -bor ($a[$i] -bxor $b[$i])
    }
    return ($diff -eq 0)
}

function New-PinHashRecord([string]$pin) {
    $saltBytes = New-Object byte[] 16
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($saltBytes) } finally { $rng.Dispose() }
    $hashBytes = Invoke-Pbkdf2Sha256 -pin $pin -saltBytes $saltBytes -iterations 200000 -derivedBytesLen 32
    $saltB64 = [Convert]::ToBase64String($saltBytes)
    $hashB64 = [Convert]::ToBase64String($hashBytes)
    return [pscustomobject][ordered]@{
        pinSalt = $saltB64
        pinHash = ('pbkdf2_sha256${0}${1}' -f $saltB64, $hashB64)
    }
}

function Test-AdminPin([string]$pin, $securityCfg) {
    if ([string]::IsNullOrEmpty($pin) -or -not $securityCfg) { return $false }
    $storedHash = if ($securityCfg.PSObject.Properties['pinHash'] -and $null -ne $securityCfg.pinHash) { [string]$securityCfg.pinHash } else { "" }
    $storedSalt = if ($securityCfg.PSObject.Properties['pinSalt'] -and $null -ne $securityCfg.pinSalt) { [string]$securityCfg.pinSalt } else { "" }
    if ([string]::IsNullOrEmpty($storedHash)) { return $false }

    try {
        if ($storedHash.StartsWith('pbkdf2_sha256$')) {
            $parts = $storedHash.Split('$')
            if ($parts.Count -eq 3) {
                $saltBytes = [Convert]::FromBase64String($parts[1])
                $expected = [Convert]::FromBase64String($parts[2])
                $actual = Invoke-Pbkdf2Sha256 -pin $pin -saltBytes $saltBytes -iterations 200000 -derivedBytesLen $expected.Length
                return (Test-ConstantTimeEquals $actual $expected)
            } elseif ($parts.Count -eq 4) {
                $iters = [int]$parts[1]
                if ($iters -lt 1000 -or $iters -gt 2000000) { return $false }
                $saltBytes = [Convert]::FromBase64String($parts[2])
                $expected = [Convert]::FromBase64String($parts[3])
                $actual = Invoke-Pbkdf2Sha256 -pin $pin -saltBytes $saltBytes -iterations $iters -derivedBytesLen $expected.Length
                return (Test-ConstantTimeEquals $actual $expected)
            }
            return $false
        } elseif (-not [string]::IsNullOrEmpty($storedSalt)) {
            $saltBytes = [Convert]::FromBase64String($storedSalt)
            $expected = [Convert]::FromBase64String($storedHash)
            $actual = Invoke-Pbkdf2Sha256 -pin $pin -saltBytes $saltBytes -iterations 100000 -derivedBytesLen $expected.Length
            return (Test-ConstantTimeEquals $actual $expected)
        }
    } catch {
        return $false
    }
    return $false
}

function New-AuthToken {
    $now = [datetime]::UtcNow
    $expiredKeys = @($script:authTokens.Keys | Where-Object { $script:authTokens[$_] -le $now })
    foreach ($k in $expiredKeys) { $script:authTokens.Remove($k) }

    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $tok = ([Convert]::ToBase64String($bytes) -replace '\+', '-' -replace '/', '_' -replace '=', '')
    $script:authTokens[$tok] = $now.AddSeconds(86400)
    return $tok
}

function Get-RequestToken($request) {
    if (-not $request -or -not $request.Headers) { return "" }
    $val = $request.Headers["X-LanMap-Token"]
    if ([string]::IsNullOrWhiteSpace($val)) { return "" }
    return ([string]$val).Trim()
}

function Test-AuthTokenValid([string]$token) {
    if ([string]::IsNullOrWhiteSpace($token)) { return $false }
    if (-not $script:authTokens.ContainsKey($token)) { return $false }
    $exp = $script:authTokens[$token]
    if ([datetime]::UtcNow -ge $exp) {
        $script:authTokens.Remove($token)
        return $false
    }
    return $true
}

function Read-MacCache {
    $macs = @{}
    $prefixes = @{}
    if (Test-Path -LiteralPath $macCachePath -PathType Leaf) {
        try {
            $parsed = Read-JsonFileSafe $macCachePath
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
        } catch {}
    }
    return [ordered]@{
        macs     = $macs
        prefixes = $prefixes
    }
}

function Write-MacCache($cache) {
    $macsOut = [ordered]@{}
    $prefixesOut = [ordered]@{}
    if ($cache) {
        if ($cache['macs']) {
            foreach ($k in ($cache['macs'].Keys | Sort-Object)) {
                $macsOut[$k] = $cache['macs'][$k]
            }
        }
        if ($cache['prefixes']) {
            foreach ($k in ($cache['prefixes'].Keys | Sort-Object)) {
                $prefixesOut[$k] = $cache['prefixes'][$k]
            }
        }
    }
    $outObj = [pscustomobject][ordered]@{
        macs     = [pscustomobject]$macsOut
        prefixes = [pscustomobject]$prefixesOut
    }
    $tmpPath = "$macCachePath.tmp"
    $outObj | ConvertTo-Json -Depth 8 | Set-Content -Path $tmpPath -Encoding UTF8
    Move-Item -LiteralPath $tmpPath -Destination $macCachePath -Force
}

function Get-MacCacheCount {
    $c = Read-MacCache
    if ($c['macs'].Count -gt 0 -or $c['prefixes'].Count -eq 0) {
        return [int]$c['macs'].Count
    }
    return [int]$c['prefixes'].Count
}

function Clear-MacCache {
    $script:macLookupCooldownUntil = [datetime]::MinValue
    $empty = [ordered]@{
        macs     = @{}
        prefixes = @{}
    }
    Write-MacCache $empty
    return 0
}

function Get-RuntimeSettings {
    $hostVal = ""
    $httpsVal = $true
    $portVal = 8443
    $verifyVal = $false
    $userVal = "admin"
    $passVal = ""
    $roamVal = $true
    $scanIntVal = 0
    $livePollVal = 3
    $autoBackupHours = 0
    $wanMonitorEnabled = $true

    $alertEnabled = $false
    $alertProvider = "discord"
    $alertWebhook = ""
    $alertChatId = ""
    $alertToken = ""
    $alertOnNewMac = $true
    $alertOnCritical = $true
    $alertOnWan = $true
    $alertOnRoam = $false
    $alertOnSvc = $true
    $alertCooldown = 15

    $macEnabled = $true
    $macAutoEnrich = $true
    $macCacheTtlDays = 30
    $macApiKey = ""

    $prusaHost = ""
    $prusaApiKey = ""
    $truenasHost = ""
    $truenasApiKey = ""

    $pinHash = ""
    $pinSalt = ""
    $readOnlyDefault = $false

    $dirigeraEnabled = $true
    $dirigeraHost = ""
    $dirigeraPort = 8443
    $dirigeraToken = ""
    $dirigeraSyncToMap = $true
    $dirigeraAutoSyncOnScan = $true

    $hueEnabled = $true
    $hueHost = ""
    $huePort = 443
    $hueAppKey = ""
    $hueSyncToMap = $true
    $hueAutoSyncOnScan = $true

    $haEnabled = $false
    $haHost = ""
    $haPort = 8123
    $haHttps = $false
    $haToken = ""
    $haSyncToMap = $true
    $haAutoSyncOnScan = $false

    if (Test-Path -LiteralPath $settingsPath -PathType Leaf) {
        try {
            $parsed = Read-JsonFileSafe $settingsPath
            if ($parsed) {
                if ($parsed.PSObject.Properties['scanIntervalSeconds'] -and $null -ne $parsed.scanIntervalSeconds) {
                    $scanIntVal = Clamp-Int $parsed.scanIntervalSeconds 0 86400 0
                }
                if ($parsed.PSObject.Properties['livePollSeconds'] -and $null -ne $parsed.livePollSeconds) {
                    $livePollVal = Clamp-Int $parsed.livePollSeconds 2 30 3
                }
                if ($parsed.PSObject.Properties['autoBackupHours'] -and $null -ne $parsed.autoBackupHours) {
                    $autoBackupHours = Parse-AutoBackupHours $parsed.autoBackupHours 0
                }
                if ($parsed.PSObject.Properties['wanMonitorEnabled'] -and $null -ne $parsed.wanMonitorEnabled) {
                    $wanMonitorEnabled = [bool]$parsed.wanMonitorEnabled
                }
                if ($parsed.PSObject.Properties['asus'] -and $parsed.asus) {
                    $a = $parsed.asus
                    if ($a.PSObject.Properties['host'] -and $null -ne $a.host) { $hostVal = ([string]$a.host).Trim() }
                    if ($a.PSObject.Properties['https'] -and $null -ne $a.https) { $httpsVal = [bool]$a.https }
                    $defP = if ($httpsVal) { 8443 } else { 80 }
                    $portVal = if ($a.PSObject.Properties['port']) { Parse-PortSafe $a.port $defP } else { $defP }
                    if ($a.PSObject.Properties['verifySsl'] -and $null -ne $a.verifySsl) { $verifyVal = [bool]$a.verifySsl }
                    if ($a.PSObject.Properties['user'] -and ([string]$a.user).Trim()) { $userVal = ([string]$a.user).Trim() }
                    if ($a.PSObject.Properties['password'] -and $null -ne $a.password) { $passVal = [string]$a.password }
                    if ($a.PSObject.Properties['autoRoam'] -and $null -ne $a.autoRoam) { $roamVal = [bool]$a.autoRoam }
                }
                if ($parsed.PSObject.Properties['alerts'] -and $parsed.alerts) {
                    $al = $parsed.alerts
                    if ($al.PSObject.Properties['enabled'] -and $null -ne $al.enabled) { $alertEnabled = [bool]$al.enabled }
                    if ($al.PSObject.Properties['provider'] -and $null -ne $al.provider) {
                        $pNorm = ([string]$al.provider).Trim().ToLowerInvariant()
                        if ($pNorm -in $script:validAlertProviders) { $alertProvider = $pNorm }
                    }
                    if ($al.PSObject.Properties['webhookUrl'] -and $null -ne $al.webhookUrl) { $alertWebhook = ([string]$al.webhookUrl).Trim() }
                    if ($al.PSObject.Properties['telegramChatId'] -and $null -ne $al.telegramChatId) { $alertChatId = ([string]$al.telegramChatId).Trim() }
                    if ($al.PSObject.Properties['authToken'] -and $null -ne $al.authToken) { $alertToken = ([string]$al.authToken).Trim() }
                    if ($al.PSObject.Properties['onNewMac'] -and $null -ne $al.onNewMac) { $alertOnNewMac = [bool]$al.onNewMac }
                    if ($al.PSObject.Properties['onCriticalOffline'] -and $null -ne $al.onCriticalOffline) { $alertOnCritical = [bool]$al.onCriticalOffline }
                    if ($al.PSObject.Properties['onWanDown'] -and $null -ne $al.onWanDown) { $alertOnWan = [bool]$al.onWanDown }
                    if ($al.PSObject.Properties['onRoam'] -and $null -ne $al.onRoam) { $alertOnRoam = [bool]$al.onRoam }
                    if ($al.PSObject.Properties['onServiceDown'] -and $null -ne $al.onServiceDown) { $alertOnSvc = [bool]$al.onServiceDown }
                    if ($al.PSObject.Properties['cooldownMinutes'] -and $null -ne $al.cooldownMinutes) {
                        $alertCooldown = Clamp-Int $al.cooldownMinutes 0 1440 15
                    }
                }
                if ($parsed.PSObject.Properties['maclookup'] -and $parsed.maclookup) {
                    $ml = $parsed.maclookup
                    if ($ml.PSObject.Properties['enabled'] -and $null -ne $ml.enabled) { $macEnabled = [bool]$ml.enabled }
                    if ($ml.PSObject.Properties['autoEnrich'] -and $null -ne $ml.autoEnrich) { $macAutoEnrich = [bool]$ml.autoEnrich }
                    if ($ml.PSObject.Properties['cacheTtlDays'] -and $null -ne $ml.cacheTtlDays) {
                        $macCacheTtlDays = Clamp-Int $ml.cacheTtlDays 1 365 30
                    }
                    if ($ml.PSObject.Properties['apiKey'] -and $null -ne $ml.apiKey) { $macApiKey = ([string]$ml.apiKey).Trim() }
                }
                if ($parsed.PSObject.Properties['integrations'] -and $parsed.integrations) {
                    $ig = $parsed.integrations
                    if ($ig.PSObject.Properties['prusaHost'] -and $null -ne $ig.prusaHost) { $prusaHost = ([string]$ig.prusaHost).Trim() }
                    if ($ig.PSObject.Properties['prusaApiKey'] -and $null -ne $ig.prusaApiKey) { $prusaApiKey = ([string]$ig.prusaApiKey).Trim() }
                    if ($ig.PSObject.Properties['truenasHost'] -and $null -ne $ig.truenasHost) { $truenasHost = ([string]$ig.truenasHost).Trim() }
                    if ($ig.PSObject.Properties['truenasApiKey'] -and $null -ne $ig.truenasApiKey) { $truenasApiKey = ([string]$ig.truenasApiKey).Trim() }
                }
                if ($parsed.PSObject.Properties['security'] -and $parsed.security) {
                    $sc = $parsed.security
                    if ($sc.PSObject.Properties['pinHash'] -and $null -ne $sc.pinHash) { $pinHash = ([string]$sc.pinHash).Trim() }
                    if ($sc.PSObject.Properties['pinSalt'] -and $null -ne $sc.pinSalt) { $pinSalt = ([string]$sc.pinSalt).Trim() }
                    if ($sc.PSObject.Properties['readOnlyDefault'] -and $null -ne $sc.readOnlyDefault) { $readOnlyDefault = [bool]$sc.readOnlyDefault }
                }
                if ($parsed.PSObject.Properties['dirigera'] -and $parsed.dirigera) {
                    $dg = $parsed.dirigera
                    if ($dg.PSObject.Properties['enabled'] -and $null -ne $dg.enabled) { $dirigeraEnabled = [bool]$dg.enabled }
                    if ($dg.PSObject.Properties['host'] -and $null -ne $dg.host) { $dirigeraHost = ([string]$dg.host).Trim() }
                    if ($dg.PSObject.Properties['port'] -and $null -ne $dg.port) { $dirigeraPort = Parse-PortSafe $dg.port 8443 }
                    if ($dg.PSObject.Properties['token'] -and $null -ne $dg.token) { $dirigeraToken = ([string]$dg.token).Trim() }
                    if ($dg.PSObject.Properties['syncToMap'] -and $null -ne $dg.syncToMap) { $dirigeraSyncToMap = [bool]$dg.syncToMap }
                    if ($dg.PSObject.Properties['autoSyncOnScan'] -and $null -ne $dg.autoSyncOnScan) { $dirigeraAutoSyncOnScan = [bool]$dg.autoSyncOnScan }
                }
                if ($parsed.PSObject.Properties['hue'] -and $parsed.hue) {
                    $hu = $parsed.hue
                    if ($hu.PSObject.Properties['enabled'] -and $null -ne $hu.enabled) { $hueEnabled = [bool]$hu.enabled }
                    if ($hu.PSObject.Properties['host'] -and $null -ne $hu.host) { $hueHost = ([string]$hu.host).Trim() }
                    if ($hu.PSObject.Properties['port'] -and $null -ne $hu.port) { $huePort = Parse-PortSafe $hu.port 443 }
                    if ($hu.PSObject.Properties['appKey'] -and $null -ne $hu.appKey) { $hueAppKey = ([string]$hu.appKey).Trim() }
                    if ($hu.PSObject.Properties['syncToMap'] -and $null -ne $hu.syncToMap) { $hueSyncToMap = [bool]$hu.syncToMap }
                    if ($hu.PSObject.Properties['autoSyncOnScan'] -and $null -ne $hu.autoSyncOnScan) { $hueAutoSyncOnScan = [bool]$hu.autoSyncOnScan }
                }
                if ($parsed.PSObject.Properties['homeAssistant'] -and $parsed.homeAssistant) {
                    $ha = $parsed.homeAssistant
                    if ($ha.PSObject.Properties['enabled'] -and $null -ne $ha.enabled) { $haEnabled = [bool]$ha.enabled }
                    if ($ha.PSObject.Properties['host'] -and $null -ne $ha.host) { $haHost = ([string]$ha.host).Trim() }
                    if ($ha.PSObject.Properties['port'] -and $null -ne $ha.port) { $haPort = Parse-PortSafe $ha.port 8123 }
                    if ($ha.PSObject.Properties['https'] -and $null -ne $ha.https) { $haHttps = [bool]$ha.https }
                    if ($ha.PSObject.Properties['token'] -and $null -ne $ha.token) { $haToken = ([string]$ha.token).Trim() }
                    if ($ha.PSObject.Properties['syncToMap'] -and $null -ne $ha.syncToMap) { $haSyncToMap = [bool]$ha.syncToMap }
                    if ($ha.PSObject.Properties['autoSyncOnScan'] -and $null -ne $ha.autoSyncOnScan) { $haAutoSyncOnScan = [bool]$ha.autoSyncOnScan }
                }
            }
        } catch {}
    }

    return [pscustomobject][ordered]@{
        asus = [pscustomobject][ordered]@{
            host      = $hostVal
            port      = $portVal
            https     = $httpsVal
            verifySsl = $verifyVal
            user      = $userVal
            password  = $passVal
            autoRoam  = $roamVal
        }
        scanIntervalSeconds = $scanIntVal
        livePollSeconds     = $livePollVal
        autoBackupHours     = $autoBackupHours
        wanMonitorEnabled   = $wanMonitorEnabled
        alerts = [pscustomobject][ordered]@{
            enabled           = $alertEnabled
            provider          = $alertProvider
            webhookUrl        = $alertWebhook
            telegramChatId    = $alertChatId
            authToken         = $alertToken
            onNewMac          = $alertOnNewMac
            onCriticalOffline = $alertOnCritical
            onWanDown         = $alertOnWan
            onRoam            = $alertOnRoam
            onServiceDown     = $alertOnSvc
            cooldownMinutes   = $alertCooldown
        }
        maclookup = [pscustomobject][ordered]@{
            enabled      = $macEnabled
            autoEnrich   = $macAutoEnrich
            cacheTtlDays = $macCacheTtlDays
            apiKey       = $macApiKey
        }
        integrations = [pscustomobject][ordered]@{
            prusaHost     = $prusaHost
            prusaApiKey   = $prusaApiKey
            truenasHost   = $truenasHost
            truenasApiKey = $truenasApiKey
        }
        security = [pscustomobject][ordered]@{
            pinHash         = $pinHash
            pinSalt         = $pinSalt
            readOnlyDefault = $readOnlyDefault
        }
        dirigera = [pscustomobject][ordered]@{
            enabled        = $dirigeraEnabled
            host           = $dirigeraHost
            port           = $dirigeraPort
            token          = $dirigeraToken
            syncToMap      = $dirigeraSyncToMap
            autoSyncOnScan = $dirigeraAutoSyncOnScan
        }
        hue = [pscustomobject][ordered]@{
            enabled        = $hueEnabled
            host           = $hueHost
            port           = $huePort
            appKey         = $hueAppKey
            syncToMap      = $hueSyncToMap
            autoSyncOnScan = $hueAutoSyncOnScan
        }
        homeAssistant = [pscustomobject][ordered]@{
            enabled        = $haEnabled
            host           = $haHost
            port           = $haPort
            https          = $haHttps
            token          = $haToken
            syncToMap      = $haSyncToMap
            autoSyncOnScan = $haAutoSyncOnScan
        }
    }
}

function Save-RuntimeSettings($rt) {
    $toSave = [pscustomobject][ordered]@{
        asus = [pscustomobject][ordered]@{
            host      = $rt.asus.host
            port      = [int]$rt.asus.port
            https     = [bool]$rt.asus.https
            verifySsl = [bool]$rt.asus.verifySsl
            user      = $rt.asus.user
            password  = $rt.asus.password
            autoRoam  = [bool]$rt.asus.autoRoam
        }
        scanIntervalSeconds = [int]$rt.scanIntervalSeconds
        livePollSeconds     = [int]$rt.livePollSeconds
        autoBackupHours     = [int]$rt.autoBackupHours
        wanMonitorEnabled   = [bool]$rt.wanMonitorEnabled
        alerts = [pscustomobject][ordered]@{
            enabled           = [bool]$rt.alerts.enabled
            provider          = $rt.alerts.provider
            webhookUrl        = $rt.alerts.webhookUrl
            telegramChatId    = $rt.alerts.telegramChatId
            authToken         = $rt.alerts.authToken
            onNewMac          = [bool]$rt.alerts.onNewMac
            onCriticalOffline = [bool]$rt.alerts.onCriticalOffline
            onWanDown         = [bool]$rt.alerts.onWanDown
            onRoam            = [bool]$rt.alerts.onRoam
            onServiceDown     = [bool]$rt.alerts.onServiceDown
            cooldownMinutes   = [int]$rt.alerts.cooldownMinutes
        }
        maclookup = [pscustomobject][ordered]@{
            enabled      = [bool]$rt.maclookup.enabled
            autoEnrich   = [bool]$rt.maclookup.autoEnrich
            cacheTtlDays = [int]$rt.maclookup.cacheTtlDays
            apiKey       = $rt.maclookup.apiKey
        }
        integrations = [pscustomobject][ordered]@{
            prusaHost     = $rt.integrations.prusaHost
            prusaApiKey   = $rt.integrations.prusaApiKey
            truenasHost   = $rt.integrations.truenasHost
            truenasApiKey = $rt.integrations.truenasApiKey
        }
        security = [pscustomobject][ordered]@{
            pinHash         = $rt.security.pinHash
            pinSalt         = $rt.security.pinSalt
            readOnlyDefault = [bool]$rt.security.readOnlyDefault
        }
        dirigera = [pscustomobject][ordered]@{
            enabled        = [bool]$rt.dirigera.enabled
            host           = [string]$rt.dirigera.host
            port           = [int]$rt.dirigera.port
            token          = [string]$rt.dirigera.token
            syncToMap      = [bool]$rt.dirigera.syncToMap
            autoSyncOnScan = [bool]$rt.dirigera.autoSyncOnScan
        }
        hue = [pscustomobject][ordered]@{
            enabled        = [bool]$rt.hue.enabled
            host           = [string]$rt.hue.host
            port           = [int]$rt.hue.port
            appKey         = [string]$rt.hue.appKey
            syncToMap      = [bool]$rt.hue.syncToMap
            autoSyncOnScan = [bool]$rt.hue.autoSyncOnScan
        }
        homeAssistant = [pscustomobject][ordered]@{
            enabled        = [bool]$rt.homeAssistant.enabled
            host           = [string]$rt.homeAssistant.host
            port           = [int]$rt.homeAssistant.port
            https          = [bool]$rt.homeAssistant.https
            token          = [string]$rt.homeAssistant.token
            syncToMap      = [bool]$rt.homeAssistant.syncToMap
            autoSyncOnScan = [bool]$rt.homeAssistant.autoSyncOnScan
        }
    }
    Write-JsonFileAtomic $settingsPath $toSave 8
}

function Get-SanitizedSettings {
    $rt = Get-RuntimeSettings
    $a = $rt.asus
    $al = $rt.alerts
    $ml = $rt.maclookup
    $ig = $rt.integrations
    $sc = $rt.security
    $dg = $rt.dirigera
    $haCfg = $rt.homeAssistant
    $hasPw = -not [string]::IsNullOrEmpty($a.password)
    $configured = (-not [string]::IsNullOrEmpty($a.host)) -and (-not [string]::IsNullOrEmpty($a.user)) -and $hasPw
    $hasWh = -not [string]::IsNullOrEmpty($al.webhookUrl)
    $hasTok = -not [string]::IsNullOrEmpty($al.authToken)
    $hasMacKey = -not [string]::IsNullOrEmpty($ml.apiKey)
    $hasPrusaKey = -not [string]::IsNullOrEmpty($ig.prusaApiKey)
    $hasTruenasKey = -not [string]::IsNullOrEmpty($ig.truenasApiKey)
    $pinEnabled = -not [string]::IsNullOrEmpty($sc.pinHash)
    $hasDirigeraTok = -not [string]::IsNullOrEmpty($dg.token)
    $dirigeraConfigured = (-not [string]::IsNullOrEmpty($dg.host)) -and $hasDirigeraTok
    $hasHaTok = -not [string]::IsNullOrEmpty($haCfg.token)
    $haConfigured = (-not [string]::IsNullOrEmpty($haCfg.host)) -and $hasHaTok
    $cacheCount = Get-MacCacheCount
    return [pscustomobject][ordered]@{
        ok            = $true
        platform      = "windows"
        asusSupported = $false
        settingsPath  = $settingsPath
        asus          = [pscustomobject][ordered]@{
            host        = $a.host
            port        = $a.port
            https       = $a.https
            verifySsl   = $a.verifySsl
            user        = $a.user
            hasPassword = $hasPw
            autoRoam    = $a.autoRoam
            configured  = $configured
            connected   = $false
            lastSyncAt  = $null
            lastError   = $null
        }
        scanIntervalSeconds = [int]$rt.scanIntervalSeconds
        livePollSeconds     = [int]$rt.livePollSeconds
        autoBackupHours     = [int]$rt.autoBackupHours
        wanMonitorEnabled   = [bool]$rt.wanMonitorEnabled
        alerts              = [pscustomobject][ordered]@{
            enabled           = [bool]$al.enabled
            provider          = $al.provider
            hasWebhookUrl     = $hasWh
            webhookMasked     = (Format-MaskedWebhook $al.webhookUrl)
            telegramChatId    = $al.telegramChatId
            hasAuthToken      = $hasTok
            onNewMac          = [bool]$al.onNewMac
            onCriticalOffline = [bool]$al.onCriticalOffline
            onWanDown         = [bool]$al.onWanDown
            onRoam            = [bool]$al.onRoam
            onServiceDown     = [bool]$al.onServiceDown
            cooldownMinutes   = [int]$al.cooldownMinutes
        }
        maclookup           = [pscustomobject][ordered]@{
            enabled      = [bool]$ml.enabled
            autoEnrich   = [bool]$ml.autoEnrich
            cacheTtlDays = [int]$ml.cacheTtlDays
            hasApiKey    = $hasMacKey
            cacheCount   = [int]$cacheCount
        }
        integrations        = [pscustomobject][ordered]@{
            prusaHost        = $ig.prusaHost
            hasPrusaApiKey   = $hasPrusaKey
            truenasHost      = $ig.truenasHost
            hasTruenasApiKey = $hasTruenasKey
        }
        security            = [pscustomobject][ordered]@{
            pinEnabled      = $pinEnabled
            readOnlyDefault = [bool]$sc.readOnlyDefault
        }
        dirigera            = [pscustomobject][ordered]@{
            enabled          = [bool]$dg.enabled
            host             = [string]$dg.host
            port             = [int]$dg.port
            hasToken         = $hasDirigeraTok
            configured       = $dirigeraConfigured
            syncToMap        = [bool]$dg.syncToMap
            autoSyncOnScan   = [bool]$dg.autoSyncOnScan
            connected        = [bool]$script:lastDirigeraStatus['connected']
            lastSyncAt       = $script:lastDirigeraStatus['lastSyncAt']
            lastError        = $script:lastDirigeraStatus['lastError']
            hubName          = [string]$script:lastDirigeraStatus['hubName']
            firmwareVersion  = [string]$script:lastDirigeraStatus['firmwareVersion']
            totalDevices     = [int]$script:lastDirigeraStatus['totalDevices']
            reachableDevices = [int]$script:lastDirigeraStatus['reachableDevices']
        }
        hue                 = [pscustomobject][ordered]@{
            enabled          = [bool]$rt.hue.enabled
            host             = [string]$rt.hue.host
            port             = [int]$rt.hue.port
            hasAppKey        = (-not [string]::IsNullOrEmpty($rt.hue.appKey))
            configured       = ((-not [string]::IsNullOrEmpty($rt.hue.host)) -and (-not [string]::IsNullOrEmpty($rt.hue.appKey)))
            syncToMap        = [bool]$rt.hue.syncToMap
            autoSyncOnScan   = [bool]$rt.hue.autoSyncOnScan
            connected        = [bool]$script:lastHueStatus['connected']
            lastSyncAt       = $script:lastHueStatus['lastSyncAt']
            lastError        = $script:lastHueStatus['lastError']
            hubName          = [string]$script:lastHueStatus['hubName']
            firmwareVersion  = [string]$script:lastHueStatus['firmwareVersion']
            totalDevices     = [int]$script:lastHueStatus['totalDevices']
            reachableDevices = [int]$script:lastHueStatus['reachableDevices']
        }
        homeAssistant       = [pscustomobject][ordered]@{
            enabled        = [bool]$haCfg.enabled
            host           = [string]$haCfg.host
            port           = [int]$haCfg.port
            https          = [bool]$haCfg.https
            hasToken       = $hasHaTok
            configured     = $haConfigured
            syncToMap      = [bool]$haCfg.syncToMap
            autoSyncOnScan = [bool]$haCfg.autoSyncOnScan
            connected      = [bool]$script:lastHaStatus['connected']
            lastSyncAt     = $script:lastHaStatus['lastSyncAt']
            lastError      = $script:lastHaStatus['lastError']
            locationName   = [string]$script:lastHaStatus['locationName']
            version        = [string]$script:lastHaStatus['version']
            climateCount   = [int]$script:lastHaStatus['climateCount']
        }
    }
}

function Normalize-Mac([string]$m) {
    if (-not $m) { return $null }
    $clean = ($m.Trim().ToUpper() -replace '-', ':')
    if ($clean -match '^([0-9A-F]{2}:){5}[0-9A-F]{2}$' -and $clean -ne '00:00:00:00:00:00' -and $clean -ne 'FF:FF:FF:FF:FF:FF') {
        return $clean
    }
    return $null
}

function Get-NodeMacs($node) {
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

function Send-WolPacket([string]$Mac, [string]$Subnet = "192.168.0.0/24") {
    $nm = Normalize-Mac $Mac
    if (-not $nm) { throw "Invalid MAC address: $Mac" }
    $hexBytes = $nm.Split(':') | ForEach-Object { [Convert]::ToByte($_, 16) }
    $packet = New-Object byte[] 102
    for ($i = 0; $i -lt 6; $i++) { $packet[$i] = 0xFF }
    for ($r = 0; $r -lt 16; $r++) {
        [Array]::Copy($hexBytes, 0, $packet, 6 + ($r * 6), 6)
    }

    $targets = [System.Collections.Generic.List[string]]::new()
    $targets.Add("255.255.255.255")
    if ($Subnet -match '^(\d+\.\d+\.\d+)\.') {
        $subBcast = "$($matches[1]).255"
        if (-not $targets.Contains($subBcast)) { $targets.Add($subBcast) }
    }

    $udp = [System.Net.Sockets.UdpClient]::new()
    $udp.EnableBroadcast = $true
    $sentTo = @()
    try {
        foreach ($dest in $targets) {
            try {
                [void]$udp.Send($packet, $packet.Length, $dest, 9)
                $sentTo += "${dest}:9"
            } catch {}
        }
    } finally {
        $udp.Close()
    }
    if ($sentTo.Count -eq 0) { throw "Failed to send Wake-on-LAN broadcast" }
    return $sentTo
}

function Read-RequestBody($request) {
    $reader = [System.IO.StreamReader]::new($request.InputStream, [System.Text.Encoding]::UTF8)
    try { return $reader.ReadToEnd() } finally { $reader.Dispose() }
}

function Invoke-SyncTopologyData {
    if (Test-Path $syncScript) {
        & $syncScript -JsonPath $topoPath | Out-Null
    }
}

function Test-BackupFileName([string]$name) {
    if ([string]::IsNullOrWhiteSpace($name)) { return $false }
    return ($name -match '^topology-v\d+-\d{8}T\d{6}\.json$')
}

function Get-BackupSortKey([System.IO.FileInfo]$fileInfo) {
    if ($fileInfo.Name -match '^topology-v(\d+)-(\d{8}T\d{6})\.json$') {
        return ("{0}_{1:D18}_{2:D10}" -f $matches[2], $fileInfo.LastWriteTimeUtc.Ticks, [int]$matches[1])
    }
    return ("00000000T000000_{0:D18}_0000000000" -f $fileInfo.LastWriteTimeUtc.Ticks)
}

function Get-BackupMeta([System.IO.FileInfo]$fileInfo) {
    $ver = 1
    $savedAt = $fileInfo.LastWriteTime.ToString("o")
    if ($fileInfo.Name -match '^topology-v(\d+)-(\d{8}T\d{6})\.json$') {
        $ver = [int]$matches[1]
        try {
            $dt = [datetime]::ParseExact($matches[2], "yyyyMMddTHHmmss", [System.Globalization.CultureInfo]::InvariantCulture)
            $savedAt = $dt.ToString("o")
        } catch {}
    }
    $nodeCount = 0
    $linkCount = 0
    try {
        $raw = Get-Content -LiteralPath $fileInfo.FullName -Raw -Encoding UTF8
        if ($raw) {
            $parsed = $raw | ConvertFrom-Json
            if ($parsed) {
                if ($parsed.PSObject.Properties['meta'] -and $parsed.meta -and $parsed.meta.PSObject.Properties['version'] -and $null -ne $parsed.meta.version) {
                    try { $ver = [int]$parsed.meta.version } catch {}
                }
                if ($parsed.PSObject.Properties['nodes'] -and $parsed.nodes) { $nodeCount = @($parsed.nodes).Count }
                if ($parsed.PSObject.Properties['links'] -and $parsed.links) { $linkCount = @($parsed.links).Count }
            }
        }
    } catch {}
    return [pscustomobject][ordered]@{
        name      = $fileInfo.Name
        version   = $ver
        savedAt   = $savedAt
        sizeBytes = [int64]$fileInfo.Length
        nodeCount = $nodeCount
        linkCount = $linkCount
    }
}

function Get-TopologyBackups {
    if (-not (Test-Path $backupsDir -PathType Container)) {
        return @()
    }
    $files = @(Get-ChildItem -LiteralPath $backupsDir -File | Where-Object { Test-BackupFileName $_.Name } | Sort-Object -Property @{ Expression = { Get-BackupSortKey $_ }; Descending = $true })
    $list = [System.Collections.Generic.List[object]]::new()
    foreach ($f in $files) {
        $list.Add((Get-BackupMeta $f))
    }
    return @($list)
}

function Create-TopologyBackup($topo) {
    if (-not (Test-Path $backupsDir -PathType Container)) {
        New-Item -ItemType Directory -Path $backupsDir -Force | Out-Null
    }
    $ver = 1
    if ($topo -and $topo.PSObject.Properties['meta'] -and $topo.meta -and $topo.meta.PSObject.Properties['version'] -and $null -ne $topo.meta.version) {
        try { $ver = [int]$topo.meta.version } catch { $ver = 1 }
    }
    $dt = Get-Date
    $fileName = "topology-v{0}-{1}.json" -f $ver, $dt.ToString("yyyyMMddTHHmmss")
    $destPath = Join-Path $backupsDir $fileName
    $guard = 0
    while ((Test-Path -LiteralPath $destPath) -and $guard -lt 60) {
        $dt = $dt.AddSeconds(1)
        $fileName = "topology-v{0}-{1}.json" -f $ver, $dt.ToString("yyyyMMddTHHmmss")
        $destPath = Join-Path $backupsDir $fileName
        $guard++
    }
    $topo | ConvertTo-Json -Depth 10 | Set-Content -Path $destPath -Encoding UTF8

    $allFiles = @(Get-ChildItem -LiteralPath $backupsDir -File | Where-Object { Test-BackupFileName $_.Name } | Sort-Object -Property @{ Expression = { Get-BackupSortKey $_ }; Descending = $true })
    if ($allFiles.Count -gt 10) {
        for ($i = 10; $i -lt $allFiles.Count; $i++) {
            try { Remove-Item -LiteralPath $allFiles[$i].FullName -Force } catch {}
        }
    }
    return (Get-BackupMeta (Get-Item -LiteralPath $destPath))
}

function Restore-TopologyBackup([string]$name) {
    if (-not (Test-BackupFileName $name)) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid backup filename" }
    }
    if (-not (Test-Path $backupsDir -PathType Container)) {
        return [pscustomobject]@{ ok = $false; status = 404; error = "Backup not found" }
    }
    $bkFull = [System.IO.Path]::GetFullPath((Join-Path $backupsDir $name))
    $dirFull = [System.IO.Path]::GetFullPath($backupsDir).TrimEnd('\', '/') + [System.IO.Path]::DirectorySeparatorChar
    if (-not $bkFull.StartsWith($dirFull, [System.StringComparison]::OrdinalIgnoreCase) -or -not (Test-Path -LiteralPath $bkFull -PathType Leaf)) {
        return [pscustomobject]@{ ok = $false; status = 404; error = "Backup not found" }
    }
    $item = Get-Item -LiteralPath $bkFull -Force
    if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid backup file" }
    }

    $restored = $null
    try {
        $rawBk = Get-Content -LiteralPath $bkFull -Raw -Encoding UTF8
        $restored = $rawBk | ConvertFrom-Json
    } catch {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Corrupt backup JSON" }
    }
    if (-not $restored -or $null -eq $restored.nodes -or $null -eq $restored.links) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid topology structure in backup" }
    }

    $curVer = 1
    if (Test-Path -LiteralPath $topoPath -PathType Leaf) {
        try {
            $curTopo = Get-Content -LiteralPath $topoPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($curTopo) {
                if ($curTopo.PSObject.Properties['meta'] -and $curTopo.meta -and $curTopo.meta.PSObject.Properties['version'] -and $null -ne $curTopo.meta.version) {
                    $curVer = [int]$curTopo.meta.version
                }
                [void](Create-TopologyBackup $curTopo)
            }
        } catch {}
    }

    if (-not $restored.PSObject.Properties['meta'] -or -not $restored.meta) {
        $restored | Add-Member -NotePropertyName meta -NotePropertyValue ([pscustomobject]@{ version = 1 })
    }
    $restoredVer = if ($restored.meta.PSObject.Properties['version'] -and $null -ne $restored.meta.version) { [int]$restored.meta.version } else { 1 }
    $newVer = [Math]::Max($curVer, $restoredVer) + 1
    Set-ObjProp $restored.meta "version" $newVer

    $restored | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
    Invoke-SyncTopologyData

    $knownSet = [System.Collections.Generic.HashSet[string]]::new()
    foreach ($n in @($restored.nodes)) {
        foreach ($m in @(Get-NodeMacs $n)) { [void]$knownSet.Add($m) }
    }
    $script:lastNewMacs = @($script:lastNewMacs | Where-Object { -not $knownSet.Contains($_.mac) })

    $backupsList = @(Get-TopologyBackups)
    return [pscustomobject][ordered]@{
        ok           = $true
        status       = 200
        version      = $newVer
        restoredFrom = $name
        topology     = $restored
        backups      = @($backupsList)
    }
}

function Invoke-ServiceCheck {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    if (-not (Test-Path -LiteralPath $topoPath -PathType Leaf)) {
        return [pscustomobject]@{ ok = $false; status = 404; error = "topology.json not found" }
    }
    $topo = Get-Content -LiteralPath $topoPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $topo -or $null -eq $topo.nodes) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid topology.json" }
    }

    $serviceDefs = @(
        [ordered]@{ port = 8123; name = "Home Assistant"; proto = "http" },
        [ordered]@{ port = 32400; name = "Plex"; proto = "http" },
        [ordered]@{ port = 80; name = "HTTP"; proto = "http" },
        [ordered]@{ port = 443; name = "HTTPS"; proto = "https" },
        [ordered]@{ port = 8443; name = "HTTPS"; proto = "https" },
        [ordered]@{ port = 9100; name = "Metrics"; proto = "http" },
        [ordered]@{ port = 22; name = "SSH"; proto = "tcp" },
        [ordered]@{ port = 3389; name = "RDP"; proto = "tcp" }
    )

    $jobs = [System.Collections.Generic.List[object]]::new()
    $nodeById = @{}
    foreach ($node in @($topo.nodes)) {
        if (-not $node -or -not $node.PSObject.Properties['id']) { continue }
        $nodeById[[string]$node.id] = $node
        $isOnline = ($node.PSObject.Properties['online'] -and ($node.online -eq $true))
        if (-not $isOnline) { continue }

        $ip = $null
        if ($node.PSObject.Properties['ips'] -and $node.ips) {
            foreach ($cand in @($node.ips)) {
                $s = ([string]$cand).Trim()
                if ($s -match '^\d+\.\d+\.\d+\.\d+$') { $ip = $s; break }
            }
        }
        if (-not $ip) { continue }

        $nodePorts = [System.Collections.Generic.HashSet[int]]::new()
        if ($node.PSObject.Properties['ports'] -and $node.ports) {
            foreach ($pRaw in @($node.ports)) {
                try { [void]$nodePorts.Add([int]$pRaw) } catch {}
            }
        }
        if ($nodePorts.Count -eq 0) { continue }

        $countForNode = 0
        foreach ($def in $serviceDefs) {
            if ($nodePorts.Contains([int]$def.port)) {
                $jobs.Add([pscustomobject]@{
                    nodeId = [string]$node.id
                    ip     = $ip
                    port   = [int]$def.port
                    name   = [string]$def.name
                    proto  = [string]$def.proto
                })
                $countForNode++
                if ($countForNode -ge 3) { break }
            }
        }
    }

    $checked = 0
    $up = 0
    $down = 0
    $resultsByNode = @{}

    if ($jobs.Count -gt 0) {
        $timeoutMs = 900
        $probeScript = {
            param([string]$nodeId, [string]$ip, [int]$port, [string]$name, [string]$proto, [int]$timeoutMs)
            $ErrorActionPreference = "SilentlyContinue"
            $pSw = [System.Diagnostics.Stopwatch]::StartNew()
            $ok = $false
            $statusCode = $null

            if ($proto -eq "tcp") {
                $tcp = [System.Net.Sockets.TcpClient]::new()
                try {
                    $iar = $tcp.BeginConnect($ip, $port, $null, $null)
                    if ($iar.AsyncWaitHandle.WaitOne($timeoutMs, $false)) {
                        try {
                            $tcp.EndConnect($iar)
                            $ok = $true
                        } catch {
                            $ok = $false
                        }
                    }
                } catch {
                    $ok = $false
                } finally {
                    try { $tcp.Close() } catch {}
                }
            } else {
                $uri = "{0}://{1}:{2}/" -f $proto, $ip, $port
                try {
                    $req = [System.Net.HttpWebRequest]::Create($uri)
                    $req.Method = "GET"
                    $req.Timeout = $timeoutMs
                    $req.ReadWriteTimeout = $timeoutMs
                    $req.AllowAutoRedirect = $false
                    $req.KeepAlive = $false
                    $req.UserAgent = "LanMap-ServiceCheck/1.0"
                    if ($proto -eq "https") {
                        $req.ServerCertificateValidationCallback = [System.Delegate]::CreateDelegate(
                            [System.Net.Security.RemoteCertificateValidationCallback],
                            [LanMapSsl].GetMethod("AcceptAnyCert")
                        )
                    }
                    try {
                        $resp = [System.Net.HttpWebResponse]$req.GetResponse()
                        $statusCode = [int]$resp.StatusCode
                        $ok = ($statusCode -lt 500)
                        $resp.Close()
                    } catch [System.Net.WebException] {
                        $errResp = $_.Exception.Response
                        if ($errResp -is [System.Net.HttpWebResponse]) {
                            $statusCode = [int]$errResp.StatusCode
                            $ok = ($statusCode -lt 500)
                            $errResp.Close()
                        } else {
                            $ok = $false
                        }
                    }
                } catch {
                    $ok = $false
                }
            }

            $pSw.Stop()
            return [pscustomobject][ordered]@{
                nodeId     = $nodeId
                name       = $name
                port       = $port
                proto      = $proto
                ok         = $ok
                statusCode = $statusCode
                latencyMs  = [int]$pSw.ElapsedMilliseconds
                checkedAt  = (Get-Date).ToString("o")
            }
        }

        $pool = [runspacefactory]::CreateRunspacePool(1, [Math]::Min(16, $jobs.Count))
        $pool.Open()
        $handles = [System.Collections.Generic.List[object]]::new()
        try {
            foreach ($job in $jobs) {
                $ps = [powershell]::Create()
                $ps.RunspacePool = $pool
                [void]$ps.AddScript($probeScript).AddArgument($job.nodeId).AddArgument($job.ip).AddArgument($job.port).AddArgument($job.name).AddArgument($job.proto).AddArgument($timeoutMs)
                $asyncResult = $ps.BeginInvoke()
                $handles.Add([pscustomobject]@{ ps = $ps; async = $asyncResult })
            }
            foreach ($h in $handles) {
                try {
                    $out = $h.ps.EndInvoke($h.async)
                    foreach ($item in $out) {
                        if (-not $item) { continue }
                        $nid = [string]$item.nodeId
                        if (-not $resultsByNode.ContainsKey($nid)) {
                            $resultsByNode[$nid] = [System.Collections.Generic.List[object]]::new()
                        }
                        $resultsByNode[$nid].Add([pscustomobject][ordered]@{
                            name       = $item.name
                            port       = $item.port
                            proto      = $item.proto
                            ok         = [bool]$item.ok
                            statusCode = $item.statusCode
                            latencyMs  = [int]$item.latencyMs
                            checkedAt  = $item.checkedAt
                        })
                        $checked++
                        if ($item.ok) { $up++ } else { $down++ }
                    }
                } finally {
                    $h.ps.Dispose()
                }
            }
        } finally {
            $pool.Close()
            $pool.Dispose()
        }
    }

    foreach ($nid in $resultsByNode.Keys) {
        if ($nodeById.ContainsKey($nid)) {
            $svcArr = [object[]]@($resultsByNode[$nid].ToArray())
            Set-ObjProp $nodeById[$nid] "services" $svcArr
        }
    }

    $topo | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
    Invoke-SyncTopologyData
    $sw.Stop()

    return [pscustomobject][ordered]@{
        ok         = $true
        status     = 200
        checked    = $checked
        up         = $up
        down       = $down
        durationMs = [int]$sw.ElapsedMilliseconds
        topology   = $topo
    }
}

function Invoke-TestAlert($payload) {
    $saved = (Get-RuntimeSettings).alerts
    $inc = $null
    if ($payload) {
        if ($payload.PSObject.Properties['alerts'] -and $payload.alerts) {
            $inc = $payload.alerts
        } else {
            $inc = $payload
        }
    }

    $provider = $saved.provider
    $webhookUrl = $saved.webhookUrl
    $chatId = $saved.telegramChatId
    $authToken = $saved.authToken

    if ($inc) {
        if ($inc.PSObject.Properties['provider'] -and $null -ne $inc.provider) {
            $pStr = ([string]$inc.provider).Trim().ToLowerInvariant()
            if ($pStr -ne "") {
                if ($pStr -notin $script:validAlertProviders) {
                    return [pscustomobject]@{ ok = $false; status = 400; error = "Unsupported alert provider: $pStr" }
                }
                $provider = $pStr
            }
        }
        if ($inc.PSObject.Properties['clearWebhookUrl'] -and [bool]$inc.clearWebhookUrl) {
            $webhookUrl = ""
        } elseif ($inc.PSObject.Properties['webhookUrl'] -and -not [string]::IsNullOrWhiteSpace([string]$inc.webhookUrl)) {
            $webhookUrl = ([string]$inc.webhookUrl).Trim()
        }
        if ($inc.PSObject.Properties['telegramChatId'] -and $null -ne $inc.telegramChatId) {
            $chatId = ([string]$inc.telegramChatId).Trim()
        }
        if ($inc.PSObject.Properties['clearAuthToken'] -and [bool]$inc.clearAuthToken) {
            $authToken = ""
        } elseif ($inc.PSObject.Properties['authToken'] -and -not [string]::IsNullOrWhiteSpace([string]$inc.authToken)) {
            $authToken = ([string]$inc.authToken).Trim()
        }
    }

    $hostLabel = if ($env:COMPUTERNAME) { $env:COMPUTERNAME } else { "Windows" }
    $msgText = "[LAN Map] Test alert verified from $hostLabel at $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    $targetUrl = ""
    $headers = @{}
    $bodyObj = $null
    $detailLabel = ""

    switch ($provider) {
        "discord" {
            if ([string]::IsNullOrWhiteSpace($webhookUrl) -or $webhookUrl -notmatch '^https?://') {
                return [pscustomobject]@{ ok = $false; status = 400; error = "Valid Discord webhook URL (http/https) is required" }
            }
            $targetUrl = $webhookUrl
            $bodyObj = [ordered]@{ content = "**LAN Map Test Alert** - $msgText" }
            $detailLabel = "Discord test alert delivered"
        }
        "telegram" {
            $rawTg = if (-not [string]::IsNullOrWhiteSpace($webhookUrl)) { $webhookUrl } else { $authToken }
            if ([string]::IsNullOrWhiteSpace($rawTg)) {
                return [pscustomobject]@{ ok = $false; status = 400; error = "Telegram bot token or webhook URL is required" }
            }
            if ($rawTg -match '^https?://') {
                if ($rawTg -match '^https?://api\.telegram\.org/bot[^/]+/?$') {
                    $targetUrl = $rawTg.TrimEnd('/') + "/sendMessage"
                } else {
                    $targetUrl = $rawTg
                }
            } else {
                $tok = if ($rawTg.StartsWith("bot")) { $rawTg.Substring(3) } else { $rawTg }
                $targetUrl = "https://api.telegram.org/bot$tok/sendMessage"
            }
            if ([string]::IsNullOrWhiteSpace($chatId)) {
                return [pscustomobject]@{ ok = $false; status = 400; error = "Telegram chat ID is required" }
            }
            $bodyObj = [ordered]@{ chat_id = $chatId; text = $msgText }
            $detailLabel = "Telegram test alert delivered"
        }
        "homeassistant" {
            if ([string]::IsNullOrWhiteSpace($webhookUrl) -or $webhookUrl -notmatch '^https?://') {
                return [pscustomobject]@{ ok = $false; status = 400; error = "Valid Home Assistant URL (http/https) is required" }
            }
            $targetUrl = $webhookUrl
            if (-not [string]::IsNullOrWhiteSpace($authToken)) {
                $headers["Authorization"] = "Bearer $authToken"
            }
            $bodyObj = [ordered]@{ title = "LAN Map Test Alert"; message = $msgText }
            $detailLabel = "Home Assistant test alert delivered"
        }
        "generic" {
            if ([string]::IsNullOrWhiteSpace($webhookUrl) -or $webhookUrl -notmatch '^https?://') {
                return [pscustomobject]@{ ok = $false; status = 400; error = "Valid webhook URL (http/https) is required" }
            }
            $targetUrl = $webhookUrl
            if (-not [string]::IsNullOrWhiteSpace($authToken)) {
                $headers["Authorization"] = "Bearer $authToken"
            }
            $bodyObj = [ordered]@{
                event     = "test"
                title     = "LAN Map Test Alert"
                message   = $msgText
                text      = $msgText
                timestamp = (Get-Date).ToString("o")
            }
            $detailLabel = "Generic webhook test alert delivered"
        }
    }

    try {
        $jsonBody = $bodyObj | ConvertTo-Json -Depth 4 -Compress
        $bodyBytes = [System.Text.Encoding]::UTF8.GetBytes($jsonBody)
        $irmParams = @{
            Uri         = $targetUrl
            Method      = "Post"
            ContentType = "application/json; charset=utf-8"
            Body        = $bodyBytes
            TimeoutSec  = 6
        }
        if ($headers.Count -gt 0) { $irmParams["Headers"] = $headers }
        [void](Invoke-RestMethod @irmParams)
        return [pscustomobject]@{ ok = $true; status = 200; detail = $detailLabel }
    } catch {
        $errMsg = $_.Exception.Message
        if ($_.Exception.Response -and ($_.Exception.Response -is [System.Net.HttpWebResponse])) {
            try {
                $code = [int]$_.Exception.Response.StatusCode
                $errMsg = "HTTP $code - $errMsg"
            } catch {}
        }
        if (-not [string]::IsNullOrEmpty($webhookUrl)) { $errMsg = $errMsg.Replace($webhookUrl, "***") }
        if (-not [string]::IsNullOrEmpty($authToken)) { $errMsg = $errMsg.Replace($authToken, "***") }
        if (-not [string]::IsNullOrEmpty($targetUrl)) { $errMsg = $errMsg.Replace($targetUrl, "***") }
        return [pscustomobject]@{ ok = $false; status = 400; error = $errMsg }
    }
}

function Test-IsRandomizedMacHex([string]$hexClean) {
    if ([string]::IsNullOrEmpty($hexClean) -or $hexClean.Length -lt 2) { return $false }
    return ($hexClean.Substring(1, 1).ToUpperInvariant() -in @('2', '6', 'A', 'E'))
}

function Format-CleanMacHex([string]$hexClean) {
    if ([string]::IsNullOrEmpty($hexClean)) { return "" }
    if (($hexClean.Length % 2) -eq 0) {
        return ($hexClean -replace '(.{2})(?=.)', '$1:')
    }
    return $hexClean
}

function ConvertTo-NormalizedMacInfo($rawObj, [string]$formattedMac, [string]$fallbackPrefix = "", [string]$defaultSource = "maclookup.app") {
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
    $source = if ($rawObj -and $rawObj.PSObject.Properties['source'] -and -not [string]::IsNullOrWhiteSpace([string]$rawObj.source)) { ([string]$rawObj.source).Trim() } else { $defaultSource }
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

function Test-MacCacheEntryFresh($entry, [int]$cacheTtlDays) {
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

function New-LocalOuiMacInfo([string]$hexClean, [string]$formattedMac) {
    $pfx6 = $hexClean.Substring(0, 6)
    $ouiKey = ($pfx6 -replace '(.{2})(?=.)', '$1:')
    $matchedVendor = ""
    $isFound = $false
    $blkType = ""
    if ($script:OuiMap.ContainsKey($ouiKey)) {
        $matchedVendor = [string]$script:OuiMap[$ouiKey]
        $isFound = $true
        $blkType = "MA-L"
    }
    return [pscustomobject][ordered]@{
        mac        = $formattedMac
        found      = $isFound
        company    = $matchedVendor
        country    = ""
        address    = ""
        macPrefix  = $pfx6
        blockType  = $blkType
        blockStart = ""
        blockEnd   = ""
        blockSize  = [int64]0
        updated    = ""
        isRand     = $false
        isPrivate  = $false
        source     = "local-oui"
        fetchedAt  = [datetime]::UtcNow.ToString("o")
    }
}

function Invoke-MacLookup {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Mac,
        [switch]$ForceRefresh
    )

    $hexClean = ($Mac -replace '[:\-\.\s]', '').ToUpperInvariant()
    if ($hexClean -notmatch '^[0-9A-F]{6,12}$') {
        throw "Invalid MAC address or prefix (expected 6-12 hex characters)"
    }
    $formattedMac = Format-CleanMacHex $hexClean
    $pfx6 = $hexClean.Substring(0, 6)

    if (Test-IsRandomizedMacHex $hexClean) {
        $randInfo = [pscustomobject][ordered]@{
            mac        = $formattedMac
            found      = $false
            company    = ""
            country    = ""
            address    = ""
            macPrefix  = $pfx6
            blockType  = ""
            blockStart = ""
            blockEnd   = ""
            blockSize  = [int64]0
            updated    = ""
            isRand     = $true
            isPrivate  = $false
            source     = "local-rand"
            fetchedAt  = [datetime]::UtcNow.ToString("o")
        }
        return [pscustomobject][ordered]@{
            ok        = $true
            mac       = $formattedMac
            cached    = $false
            apiCalled = $false
            apiError  = $null
            info      = $randInfo
        }
    }

    $rt = Get-RuntimeSettings
    $ml = $rt.maclookup
    $ttlDays = [int]$ml.cacheTtlDays
    $cache = Read-MacCache

    if (-not $ForceRefresh) {
        if ($cache['macs'].ContainsKey($hexClean)) {
            $cand = $cache['macs'][$hexClean]
            if (Test-MacCacheEntryFresh $cand $ttlDays) {
                $hitInfo = ConvertTo-NormalizedMacInfo $cand $formattedMac $pfx6 "maclookup.app"
                return [pscustomobject][ordered]@{
                    ok        = $true
                    mac       = $formattedMac
                    cached    = $true
                    apiCalled = $false
                    apiError  = $null
                    info      = $hitInfo
                }
            }
        }
        foreach ($plen in @(9, 7, 6)) {
            if ($hexClean.Length -ge $plen) {
                $pfxCand = $hexClean.Substring(0, $plen)
                if ($cache['prefixes'].ContainsKey($pfxCand)) {
                    $cand = $cache['prefixes'][$pfxCand]
                    if (Test-MacCacheEntryFresh $cand $ttlDays) {
                        $hitInfo = ConvertTo-NormalizedMacInfo $cand $formattedMac $pfxCand "maclookup.app"
                        return [pscustomobject][ordered]@{
                            ok        = $true
                            mac       = $formattedMac
                            cached    = $true
                            apiCalled = $false
                            apiError  = $null
                            info      = $hitInfo
                        }
                    }
                }
            }
        }
    }

    $apiCalled = $false
    $apiError = $null
    $inCooldown = ([datetime]::UtcNow -lt $script:macLookupCooldownUntil)

    if ([bool]$ml.enabled -and -not $inCooldown) {
        try {
            [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        } catch {}

        if ($script:macLookupLastCallUtc -ne [datetime]::MinValue) {
            $gapMs = ([datetime]::UtcNow - $script:macLookupLastCallUtc).TotalMilliseconds
            if ($gapMs -lt 120) {
                Start-Sleep -Milliseconds ([int](120 - $gapMs))
            }
        }
        $script:macLookupLastCallUtc = [datetime]::UtcNow
        $apiCalled = $true

        $apiUrl = "https://api.maclookup.app/v2/macs/$hexClean"
        $apiKey = [string]$ml.apiKey
        if (-not [string]::IsNullOrWhiteSpace($apiKey)) {
            $apiUrl = "{0}?apiKey={1}" -f $apiUrl, [System.Uri]::EscapeDataString($apiKey.Trim())
        }

        try {
            $webResp = Invoke-WebRequest -Uri $apiUrl -Method Get -TimeoutSec 4 -UseBasicParsing -Headers @{
                "Accept"     = "application/json"
                "User-Agent" = "LanMap/1.0"
            } -ErrorAction Stop

            $jsonText = ""
            if ($webResp.RawContentStream -is [System.IO.MemoryStream]) {
                $jsonText = [System.Text.Encoding]::UTF8.GetString($webResp.RawContentStream.ToArray())
            } else {
                $jsonText = [string]$webResp.Content
            }
            $apiData = $jsonText | ConvertFrom-Json
            if ($apiData -and (-not $apiData.PSObject.Properties['success'] -or $apiData.success -ne $false)) {
                $freshInfo = ConvertTo-NormalizedMacInfo $apiData $formattedMac "" "maclookup.app"
                $cache['macs'][$hexClean] = $freshInfo
                if ($freshInfo.macPrefix -match '^[0-9A-F]{6,12}$') {
                    $cache['prefixes'][$freshInfo.macPrefix] = $freshInfo
                }
                Write-MacCache $cache
                return [pscustomobject][ordered]@{
                    ok        = $true
                    mac       = $formattedMac
                    cached    = $false
                    apiCalled = $true
                    apiError  = $null
                    info      = $freshInfo
                }
            } else {
                $errDetail = if ($apiData -and $apiData.PSObject.Properties['error'] -and $apiData.error) { [string]$apiData.error } else { "MACLookup API returned success=false" }
                if (-not [string]::IsNullOrEmpty($apiKey)) {
                    $errDetail = $errDetail.Replace($apiKey, "***")
                    $errDetail = $errDetail.Replace([System.Uri]::EscapeDataString($apiKey), "***")
                }
                $errDetail = $errDetail -replace 'apiKey=[^&\s]+', 'apiKey=***'
                if ($errDetail -match 'rate|limit|429') {
                    $script:macLookupCooldownUntil = [datetime]::UtcNow.AddSeconds(60)
                }
                $apiError = $errDetail
            }
        } catch {
            $errMsg = $_.Exception.Message
            if (-not [string]::IsNullOrEmpty($apiKey)) {
                $errMsg = $errMsg.Replace($apiKey, "***")
                $errMsg = $errMsg.Replace([System.Uri]::EscapeDataString($apiKey), "***")
            }
            $errMsg = $errMsg -replace 'apiKey=[^&\s]+', 'apiKey=***'
            $statusCode = 0
            try {
                $errResp = $_.Exception.Response
                if ($errResp -is [System.Net.HttpWebResponse]) {
                    $statusCode = [int]$errResp.StatusCode
                    if ($statusCode -eq 429) {
                        $retrySec = 60
                        $ra = $errResp.Headers["Retry-After"]
                        $parsedInt = 0
                        $parsedDate = [datetimeoffset]::MinValue
                        if ($ra -and [int]::TryParse(([string]$ra).Trim(), [ref]$parsedInt) -and $parsedInt -gt 0) {
                            $retrySec = [Math]::Max(1, [Math]::Min(300, $parsedInt))
                        } elseif ($ra -and [datetimeoffset]::TryParse(([string]$ra).Trim(), [ref]$parsedDate)) {
                            $delta = [int][Math]::Ceiling(($parsedDate.ToUniversalTime() - [datetimeoffset]::UtcNow).TotalSeconds)
                            if ($delta -gt 0) { $retrySec = [Math]::Max(1, [Math]::Min(300, $delta)) }
                        }
                        $script:macLookupCooldownUntil = [datetime]::UtcNow.AddSeconds($retrySec)
                    }
                }
            } catch {}
            $apiError = if ($statusCode -gt 0) { "HTTP $statusCode ($errMsg)" } else { $errMsg }
        }
    } elseif ($inCooldown) {
        $apiError = "MACLookup API rate-limit cooldown active"
    }

    $fallbackInfo = New-LocalOuiMacInfo $hexClean $formattedMac
    return [pscustomobject][ordered]@{
        ok        = $true
        mac       = $formattedMac
        cached    = $false
        apiCalled = $apiCalled
        apiError  = $apiError
        info      = $fallbackInfo
    }
}

function Enrich-TopologyMacs {
    param(
        [string]$NodeId = "",
        [switch]$Force
    )

    if (-not (Test-Path -LiteralPath $topoPath -PathType Leaf)) {
        return [pscustomobject]@{ ok = $false; status = 404; error = "topology.json not found" }
    }
    $topo = Get-Content -LiteralPath $topoPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $topo -or $null -eq $topo.nodes) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid topology.json" }
    }

    $targetNodes = @()
    if (-not [string]::IsNullOrWhiteSpace($NodeId)) {
        $matched = $topo.nodes | Where-Object { $_.id -eq $NodeId } | Select-Object -First 1
        if (-not $matched) {
            return [pscustomobject]@{ ok = $false; status = 404; error = "Node not found: $NodeId" }
        }
        $targetNodes = @($matched)
    } else {
        $targetNodes = @($topo.nodes)
    }

    $enriched = 0
    $fromCache = 0
    $apiCalls = 0
    $errors = 0
    $topoDirty = $false
    $genericVendors = @("", "unknown", "unknown vendor", "private / randomized mac", "randomized mac", "private")

    foreach ($node in $targetNodes) {
        if (-not $node) { continue }
        $macs = @(Get-NodeMacs $node)
        if ($macs.Count -eq 0) { continue }

        $bestRes = $null
        foreach ($m in $macs) {
            try {
                $lk = Invoke-MacLookup -Mac $m -ForceRefresh:$Force
                if ($lk.cached) { $fromCache++ }
                if ($lk.apiCalled) { $apiCalls++ }
                if ($lk.apiError) { $errors++ }

                if (-not $bestRes) {
                    $bestRes = $lk
                } elseif ($bestRes.info.isRand -and -not $lk.info.isRand) {
                    $bestRes = $lk
                } elseif (-not $bestRes.info.found -and $lk.info.found -and -not $lk.info.isRand) {
                    $bestRes = $lk
                }

                if (-not $lk.info.isRand -and $lk.info.found) {
                    break
                }
            } catch {
                $errors++
            }
        }

        if ($bestRes -and $bestRes.info) {
            $chosenInfo = $bestRes.info
            $hasRichExisting = ($node.PSObject.Properties['macInfo'] -and $node.macInfo -and $node.macInfo.PSObject.Properties['found'] -and [bool]$node.macInfo.found -and $node.macInfo.PSObject.Properties['source'] -and $node.macInfo.source -eq "maclookup.app")
            if ($hasRichExisting -and $bestRes.apiError -and -not $chosenInfo.found) {
                continue
            }

            Set-ObjProp $node "macInfo" $chosenInfo
            $enriched++
            $topoDirty = $true

            if ($chosenInfo.found -and -not [string]::IsNullOrWhiteSpace([string]$chosenInfo.company)) {
                $curVendor = if ($node.PSObject.Properties['vendor'] -and $null -ne $node.vendor) { ([string]$node.vendor).Trim() } else { "" }
                if ($curVendor.ToLowerInvariant() -in $genericVendors) {
                    Set-ObjProp $node "vendor" ([string]$chosenInfo.company).Trim()
                }
            }
        }
    }

    if ($topoDirty) {
        if (-not $topo.PSObject.Properties['meta'] -or -not $topo.meta) {
            $topo | Add-Member -NotePropertyName meta -NotePropertyValue ([pscustomobject]@{ version = 1 })
        }
        $curVer = if ($topo.meta.PSObject.Properties['version'] -and $null -ne $topo.meta.version) { [int]$topo.meta.version } else { 1 }
        Set-ObjProp $topo.meta "version" ($curVer + 1)
        $topo | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
        Invoke-SyncTopologyData
    }

    return [pscustomobject][ordered]@{
        ok         = $true
        status     = 200
        totalNodes = @($topo.nodes).Count
        enriched   = $enriched
        fromCache  = $fromCache
        apiCalls   = $apiCalls
        errors     = $errors
        cacheCount = (Get-MacCacheCount)
        topology   = $topo
    }
}

function Invoke-PingBurst([string]$ip, [int]$count = 5, [int]$timeoutMs = 800) {
    $rtts = [System.Collections.Generic.List[double]]::new()
    $ping = [System.Net.NetworkInformation.Ping]::new()
    try {
        for ($i = 0; $i -lt $count; $i++) {
            try {
                $sw = [System.Diagnostics.Stopwatch]::StartNew()
                $reply = $ping.Send($ip, $timeoutMs)
                $sw.Stop()
                if ($reply -and $reply.Status -eq [System.Net.NetworkInformation.IPStatus]::Success) {
                    $ms = if ($reply.RoundtripTime -gt 0) { [double]$reply.RoundtripTime } else { [Math]::Round($sw.Elapsed.TotalMilliseconds, 2) }
                    $rtts.Add([Math]::Round($ms, 2))
                }
            } catch {}
            if ($i -lt ($count - 1)) { Start-Sleep -Milliseconds 40 }
        }
    } finally {
        $ping.Dispose()
    }

    $received = $rtts.Count
    $lossPct = [Math]::Round((($count - $received) / [double]$count) * 100.0, 1)
    $minMs = $null
    $avgMs = $null
    $maxMs = $null
    $jitterMs = $null
    if ($received -gt 0) {
        $arr = @($rtts.ToArray())
        $stats = $arr | Measure-Object -Minimum -Maximum -Average
        $minMs = [Math]::Round([double]$stats.Minimum, 2)
        $maxMs = [Math]::Round([double]$stats.Maximum, 2)
        $avgMs = [Math]::Round([double]$stats.Average, 2)
        if ($received -ge 2) {
            $diffSum = 0.0
            for ($j = 1; $j -lt $received; $j++) {
                $diffSum += [Math]::Abs($arr[$j] - $arr[$j - 1])
            }
            $jitterMs = [Math]::Round($diffSum / ($received - 1), 2)
        } else {
            $jitterMs = 0.0
        }
    }
    return [pscustomobject][ordered]@{
        sent     = $count
        received = $received
        lossPct  = $lossPct
        minMs    = $minMs
        avgMs    = $avgMs
        maxMs    = $maxMs
        jitterMs = $jitterMs
        rtts     = [object[]]@($rtts.ToArray())
    }
}

function Invoke-PortScan([string]$ip, [int[]]$ports, [int]$timeoutMs = 350) {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $openPorts = [System.Collections.Generic.List[int]]::new()
    $probes = [System.Collections.Generic.List[object]]::new()
    try {
        foreach ($p in $ports) {
            $tcp = [System.Net.Sockets.TcpClient]::new()
            try {
                $iar = $tcp.BeginConnect($ip, $p, $null, $null)
                $probes.Add([pscustomobject]@{ port = [int]$p; tcp = $tcp; iar = $iar })
            } catch {
                try { $tcp.Close() } catch {}
                try { $tcp.Dispose() } catch {}
            }
        }
        foreach ($pr in $probes) {
            $rem = [Math]::Max(0, $timeoutMs - [int]$sw.ElapsedMilliseconds)
            try {
                if ($pr.iar.AsyncWaitHandle.WaitOne($rem, $false)) {
                    try {
                        $pr.tcp.EndConnect($pr.iar)
                        if ($pr.tcp.Connected) {
                            $openPorts.Add([int]$pr.port)
                        }
                    } catch {}
                }
            } catch {}
        }
    } finally {
        foreach ($pr in $probes) {
            try { $pr.iar.AsyncWaitHandle.Close() } catch {}
            try { $pr.tcp.Close() } catch {}
            try { $pr.tcp.Dispose() } catch {}
        }
    }
    $sw.Stop()
    $sorted = @($openPorts.ToArray() | Sort-Object -Unique)
    return [pscustomobject][ordered]@{
        openPorts    = [object[]]@($sorted)
        scannedCount = $ports.Count
        durationMs   = [int]$sw.ElapsedMilliseconds
    }
}

function Invoke-Diagnostics($payload) {
    if (-not $payload) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid diagnostics JSON" }
    }
    $rawIp = if ($payload.PSObject.Properties['ip'] -and $null -ne $payload.ip) { [string]$payload.ip } else { "" }
    $cleanIp = Test-ValidIPv4 $rawIp
    if (-not $cleanIp) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Valid IPv4 address is required" }
    }

    $mode = if ($payload.PSObject.Properties['mode'] -and $null -ne $payload.mode) { ([string]$payload.mode).Trim().ToLowerInvariant() } else { "ping" }
    if ($mode -notin @("ping", "ports", "dns", "traceroute", "speedtest")) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid diagnostics mode (expected ping, ports, dns, traceroute, or speedtest)" }
    }

    if ($mode -eq "ping") {
        $pRes = Invoke-PingBurst -ip $cleanIp -count 5 -timeoutMs 800
        return [pscustomobject][ordered]@{
            ok       = $true
            status   = 200
            mode     = "ping"
            ip       = $cleanIp
            sent     = $pRes.sent
            received = $pRes.received
            lossPct  = $pRes.lossPct
            minMs    = $pRes.minMs
            avgMs    = $pRes.avgMs
            maxMs    = $pRes.maxMs
            jitterMs = $pRes.jitterMs
            rtts     = [object[]]@($pRes.rtts)
        }
    }

    if ($mode -eq "ports") {
        $diagPorts = [int[]]@(21, 22, 23, 25, 53, 80, 111, 139, 443, 445, 515, 548, 631, 1883, 3000, 3389, 5000, 8000, 8008, 8080, 8123, 8443, 9000, 9090, 9100, 32400)
        $scanRes = Invoke-PortScan -ip $cleanIp -ports $diagPorts -timeoutMs 350
        $savePorts = ($payload.PSObject.Properties['savePorts'] -and [bool]$payload.savePorts)
        $nodeId = if ($payload.PSObject.Properties['nodeId'] -and $null -ne $payload.nodeId) { ([string]$payload.nodeId).Trim() } else { "" }

        $updatedTopo = $null
        if ($savePorts -and -not [string]::IsNullOrWhiteSpace($nodeId) -and (Test-Path -LiteralPath $topoPath -PathType Leaf)) {
            try {
                $topo = Read-JsonFileSafe $topoPath
                if ($topo -and $topo.PSObject.Properties['nodes'] -and $topo.nodes) {
                    $targetNode = $topo.nodes | Where-Object { $_ -and $_.PSObject.Properties['id'] -and $_.id -eq $nodeId } | Select-Object -First 1
                    if ($targetNode) {
                        $existingPorts = @()
                        if ($targetNode.PSObject.Properties['ports'] -and $targetNode.ports) {
                            foreach ($ep in @($targetNode.ports)) {
                                try { $existingPorts += [int]$ep } catch {}
                            }
                        }
                        $mergedPorts = @((@($existingPorts | Where-Object { $_ -notin $diagPorts }) + @($scanRes.openPorts)) | Sort-Object -Unique)
                        Set-ObjProp $targetNode "ports" ([int[]]@($mergedPorts))
                        $topo | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
                        Invoke-SyncTopologyData
                        $updatedTopo = $topo
                    }
                }
            } catch {}
        }

        $out = [ordered]@{
            ok           = $true
            status       = 200
            mode         = "ports"
            ip           = $cleanIp
            openPorts    = [object[]]@($scanRes.openPorts)
            scannedCount = $scanRes.scannedCount
            durationMs   = $scanRes.durationMs
        }
        if ($updatedTopo) { $out["topology"] = $updatedTopo }
        return [pscustomobject]$out
    }

    if ($mode -eq "traceroute") {
        $hops = @()
        try {
            $rawOut = & tracert.exe -d -h 12 -w 450 $cleanIp 2>&1
            foreach ($line in @($rawOut)) {
                $s = [string]$line
                if ($s -match '^\s*(\d+)\s+(.+)$') {
                    $hopNum = [int]$Matches[1]
                    $rest = $Matches[2].Trim()
                    $hopIp = ""
                    if ($rest -match '(\d{1,3}(?:\.\d{1,3}){3}|[0-9a-fA-F:]+:[0-9a-fA-F:]+)') {
                        $hopIp = $Matches[1]
                    } elseif ($rest -match '\*\s+\*\s+\*') {
                        $hopIp = "*"
                    }
                    $rtts = @()
                    $msMatches = [regex]::Matches($rest, '(<\s*1|\d+(?:\.\d+)?)\s*ms')
                    foreach ($m in $msMatches) {
                        $val = $m.Groups[1].Value -replace '\s+', ''
                        if ($val -eq '<1') { $rtts += 0.5 } else { $rtts += [double]$val }
                    }
                    $avgHop = if ($rtts.Count -gt 0) { [math]::Round((($rtts | Measure-Object -Average).Average), 2) } else { $null }
                    $hops += [pscustomobject]@{
                        hop   = $hopNum
                        ip    = $hopIp
                        avgMs = $avgHop
                        raw   = $rest
                    }
                }
            }
        } catch {}
        return [pscustomobject]@{
            ok     = $true
            status = 200
            mode   = "traceroute"
            ip     = $cleanIp
            hops   = [object[]]@($hops)
        }
    }

    if ($mode -eq "speedtest") {
        $iperfOpen = $false
        try {
            $ipCheck = Invoke-PortScan -ip $cleanIp -ports ([int[]]@(5201)) -timeoutMs 350
            if ($ipCheck -and @($ipCheck.openPorts) -contains 5201) { $iperfOpen = $true }
        } catch {}
        $bytes = 0
        $durMs = 0.0
        $mbps = 0.0
        $usedPort = $null
        $candidatePorts = [int[]]@(80, 8080, 8123, 9100, 32400, 3000)
        $sw = [System.Diagnostics.Stopwatch]::StartNew()
        foreach ($p in $candidatePorts) {
            try {
                $req = [System.Net.HttpWebRequest]::Create(("http://{0}:{1}/" -f $cleanIp, $p))
                $req.Method = "GET"
                $req.Timeout = 1500
                $req.ReadWriteTimeout = 2000
                $resp = $req.GetResponse()
                $stream = $resp.GetResponseStream()
                $buf = New-Object byte[] 65536
                $t0 = $sw.Elapsed.TotalMilliseconds
                $total = 0
                while ($total -lt 2097152) {
                    $read = $stream.Read($buf, 0, $buf.Length)
                    if ($read -le 0) { break }
                    $total += $read
                    if (($sw.Elapsed.TotalMilliseconds - $t0) -gt 2000) { break }
                }
                $elapsed = [math]::Max(1.0, ($sw.Elapsed.TotalMilliseconds - $t0))
                $stream.Close()
                $resp.Close()
                if ($total -gt 0) {
                    $bytes = $total
                    $durMs = [math]::Round($elapsed, 1)
                    $mbps = [math]::Round((($bytes * 8.0) / ($elapsed / 1000.0)) / 1000000.0, 2)
                    $usedPort = $p
                    break
                }
            } catch {}
        }
        return [pscustomobject]@{
            ok         = $true
            status     = 200
            mode       = "speedtest"
            ip         = $cleanIp
            mbps       = $mbps
            bytes      = $bytes
            port       = $usedPort
            iperf3Open = $iperfOpen
            durationMs = $durMs
        }
    }

    # mode = dns
    $hostname = ""
    $aliases = @()
    try {
        $entry = [System.Net.Dns]::GetHostEntry($cleanIp)
        if ($entry) {
            if ($entry.HostName -and $entry.HostName -ne $cleanIp) {
                $hostname = [string]$entry.HostName
            }
            if ($entry.Aliases) {
                $aliases = @($entry.Aliases | Where-Object { -not [string]::IsNullOrWhiteSpace($_) -and $_ -ne $cleanIp })
            }
        }
    } catch {
        $hostname = ""
        $aliases = @()
    }
    return [pscustomobject][ordered]@{
        ok       = $true
        status   = 200
        mode     = "dns"
        ip       = $cleanIp
        hostname = $hostname
        aliases  = [object[]]@($aliases)
    }
}

function Get-WanLatency([switch]$ForceRefresh) {
    $rt = Get-RuntimeSettings
    $enabled = [bool]$rt.wanMonitorEnabled
    $stale = ($script:wanHistory.Count -eq 0) -or (([datetime]::UtcNow - $script:wanLastCheckUtc).TotalSeconds -ge 55)

    if ($enabled -and ($ForceRefresh -or $stale)) {
        $gwIp = "192.168.0.1"
        try {
            $topo = Read-JsonFileSafe $topoPath
            if ($topo -and $topo.PSObject.Properties['meta'] -and $topo.meta -and $topo.meta.PSObject.Properties['gateway'] -and $topo.meta.gateway) {
                $candGw = Test-ValidIPv4 ([string]$topo.meta.gateway)
                if ($candGw) { $gwIp = $candGw }
            }
        } catch {}

        $wanTarget = "1.1.1.1"
        $gwPing = Invoke-PingBurst -ip $gwIp -count 3 -timeoutMs 650
        $wanPing = Invoke-PingBurst -ip $wanTarget -count 3 -timeoutMs 650

        $dnsMs = $null
        $dnsSw = [System.Diagnostics.Stopwatch]::StartNew()
        try {
            [void][System.Net.Dns]::GetHostAddresses("cloudflare.com")
            $dnsSw.Stop()
            $dnsMs = [Math]::Round($dnsSw.Elapsed.TotalMilliseconds, 2)
        } catch {
            $dnsSw.Stop()
            $dnsMs = $null
        }

        $sample = [pscustomobject][ordered]@{
            ts          = [datetime]::UtcNow.ToString("o")
            gwIp        = $gwIp
            gwMs        = $gwPing.avgMs
            gwLossPct   = $gwPing.lossPct
            wanTarget   = $wanTarget
            wanMs       = $wanPing.avgMs
            wanJitterMs = $wanPing.jitterMs
            wanLossPct  = $wanPing.lossPct
            dnsMs       = $dnsMs
        }
        $script:wanHistory.Add($sample)
        while ($script:wanHistory.Count -gt 120) {
            $script:wanHistory.RemoveAt(0)
        }
        $script:wanLastCheckUtc = [datetime]::UtcNow
    }

    $current = if ($script:wanHistory.Count -gt 0) { $script:wanHistory[$script:wanHistory.Count - 1] } else { $null }
    return [pscustomobject][ordered]@{
        ok      = $true
        enabled = $enabled
        current = $current
        history = [object[]]@($script:wanHistory.ToArray())
    }
}

function Invoke-HttpTextGet([string]$url, [hashtable]$headers = @{}, [int]$timeoutMs = 1500, [switch]$AllowAnyCert) {
    $req = [System.Net.HttpWebRequest]::Create($url)
    $req.Method = "GET"
    $req.Proxy = $null
    $req.Timeout = $timeoutMs
    $req.ReadWriteTimeout = $timeoutMs
    $req.AllowAutoRedirect = $true
    $req.KeepAlive = $false
    $req.UserAgent = "LanMap-Metrics/1.0"
    if ($AllowAnyCert -and $url.StartsWith("https://", [System.StringComparison]::OrdinalIgnoreCase)) {
        $req.ServerCertificateValidationCallback = [System.Delegate]::CreateDelegate(
            [System.Net.Security.RemoteCertificateValidationCallback],
            [LanMapSsl].GetMethod("AcceptAnyCert")
        )
    }
    if ($headers) {
        foreach ($k in $headers.Keys) {
            $req.Headers[$k] = [string]$headers[$k]
        }
    }
    $resp = [System.Net.HttpWebResponse]$req.GetResponse()
    try {
        $stream = $resp.GetResponseStream()
        $reader = [System.IO.StreamReader]::new($stream, [System.Text.Encoding]::UTF8)
        try {
            return $reader.ReadToEnd()
        } finally {
            $reader.Dispose()
        }
    } finally {
        $resp.Close()
    }
}

function Parse-NodeExporterMetrics([string]$text) {
    $res = @{}
    if ([string]::IsNullOrWhiteSpace($text)) { return $res }

    $memTotal = $null
    $memAvail = $null
    $rootSize = $null
    $rootAvail = $null
    $fallbackSize = $null
    $fallbackAvail = $null
    $maxTemp = $null

    foreach ($line in ($text -split '\r?\n')) {
        $t = $line.Trim()
        if ([string]::IsNullOrEmpty($t) -or $t.StartsWith("#")) { continue }
        if ($t -match '^([a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{([^}]*)\})?\s+([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)(?:\s+\d+)?$') {
            $name = $matches[1]
            $labels = if ($matches[2]) { $matches[2] } else { "" }
            $val = 0.0
            if (-not [double]::TryParse($matches[3], [System.Globalization.NumberStyles]::Float, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$val)) {
                continue
            }
            if ([double]::IsNaN($val) -or [double]::IsInfinity($val)) { continue }

            switch ($name) {
                "node_load1" {
                    $res["cpuLoad1"] = [Math]::Round($val, 2)
                }
                "node_memory_MemTotal_bytes" {
                    $memTotal = $val
                }
                "node_memory_MemAvailable_bytes" {
                    $memAvail = $val
                }
                "node_filesystem_size_bytes" {
                    if ($labels -match 'mountpoint="/"') {
                        if ($null -eq $rootSize) { $rootSize = $val }
                    } elseif ($labels -notmatch 'fstype="(?:tmpfs|devtmpfs|squashfs|overlay|proc|sysfs)"') {
                        if ($null -eq $fallbackSize) { $fallbackSize = $val }
                    }
                }
                "node_filesystem_avail_bytes" {
                    if ($labels -match 'mountpoint="/"') {
                        if ($null -eq $rootAvail) { $rootAvail = $val }
                    } elseif ($labels -notmatch 'fstype="(?:tmpfs|devtmpfs|squashfs|overlay|proc|sysfs)"') {
                        if ($null -eq $fallbackAvail) { $fallbackAvail = $val }
                    }
                }
                "node_hwmon_temp_celsius" {
                    $tVal = if ($val -ge 1000 -and $val -le 150000) { $val / 1000.0 } else { $val }
                    if ($tVal -gt -20 -and $tVal -lt 150) {
                        if ($null -eq $maxTemp -or $tVal -gt $maxTemp) { $maxTemp = $tVal }
                    }
                }
                "node_thermal_zone_temp" {
                    $tVal = if ($val -ge 1000 -and $val -le 150000) { $val / 1000.0 } else { $val }
                    if ($tVal -gt -20 -and $tVal -lt 150) {
                        if ($null -eq $maxTemp -or $tVal -gt $maxTemp) { $maxTemp = $tVal }
                    }
                }
            }
        }
    }

    if ($null -ne $memTotal -and $memTotal -gt 0 -and $null -ne $memAvail) {
        $res["memPct"] = [Math]::Round((($memTotal - $memAvail) / $memTotal) * 100.0, 1)
    }
    $useSize = if ($null -ne $rootSize) { $rootSize } else { $fallbackSize }
    $useAvail = if ($null -ne $rootAvail) { $rootAvail } else { $fallbackAvail }
    if ($null -ne $useSize -and $useSize -gt 0 -and $null -ne $useAvail) {
        $res["diskPct"] = [Math]::Round((($useSize - $useAvail) / $useSize) * 100.0, 1)
    }
    if ($null -ne $maxTemp) {
        $res["tempC"] = [Math]::Round($maxTemp, 1)
    }
    return $res
}

function Invoke-NodeMetrics([string]$NodeId = "") {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    if (-not (Test-Path -LiteralPath $topoPath -PathType Leaf)) {
        return [pscustomobject]@{ ok = $false; status = 404; error = "topology.json not found" }
    }
    $topo = Read-JsonFileSafe $topoPath
    if (-not $topo -or $null -eq $topo.nodes) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid topology.json" }
    }

    $targetNodes = @()
    if (-not [string]::IsNullOrWhiteSpace($NodeId)) {
        $matched = $topo.nodes | Where-Object { $_ -and $_.PSObject.Properties['id'] -and $_.id -eq $NodeId } | Select-Object -First 1
        if (-not $matched) {
            return [pscustomobject]@{ ok = $false; status = 404; error = "Node not found: $NodeId" }
        }
        $targetNodes = @($matched)
    } else {
        $targetNodes = @($topo.nodes)
    }

    $rt = Get-RuntimeSettings
    $ig = $rt.integrations
    $prusaHost = [string]$ig.prusaHost
    $prusaKey = [string]$ig.prusaApiKey
    $truenasHost = [string]$ig.truenasHost
    $truenasKey = [string]$ig.truenasApiKey

    $prusaClean = ($prusaHost -replace '^https?://', '' -replace '/.*$', '' -replace ':\d+$', '').Trim()
    $truenasClean = ($truenasHost -replace '^https?://', '' -replace '/.*$', '' -replace ':\d+$', '').Trim()

    $prusaIpMatchedAny = $false
    $truenasIpMatchedAny = $false
    foreach ($n in @($topo.nodes)) {
        if (-not $n -or -not $n.PSObject.Properties['ips'] -or -not $n.ips) { continue }
        $nIps = @($n.ips | ForEach-Object { ([string]$_).Trim() })
        if ($prusaClean -and ($nIps -contains $prusaClean)) { $prusaIpMatchedAny = $true }
        if ($truenasClean -and ($nIps -contains $truenasClean)) { $truenasIpMatchedAny = $true }
    }

    $promJobs = [System.Collections.Generic.List[object]]::new()
    foreach ($node in $targetNodes) {
        if (-not $node -or -not $node.PSObject.Properties['id']) { continue }
        $isExplicit = (-not [string]::IsNullOrWhiteSpace($NodeId))
        $isOnline = ($node.PSObject.Properties['online'] -and ($node.online -eq $true))
        $hasPort9100 = $false
        if ($node.PSObject.Properties['ports'] -and $node.ports) {
            foreach ($pRaw in @($node.ports)) {
                try {
                    if ([int]$pRaw -eq 9100) { $hasPort9100 = $true; break }
                } catch {}
            }
        }
        if (-not $hasPort9100 -or (-not $isOnline -and -not $isExplicit)) { continue }
        $primaryIp = $null
        if ($node.PSObject.Properties['ips'] -and $node.ips) {
            foreach ($cand in @($node.ips)) {
                $v = Test-ValidIPv4 ([string]$cand)
                if ($v) { $primaryIp = $v; break }
            }
        }
        if ($primaryIp) {
            $promJobs.Add([pscustomobject]@{ nodeId = [string]$node.id; url = ("http://{0}:9100/metrics" -f $primaryIp) })
        }
    }

    $promTextsByNodeId = @{}
    if ($promJobs.Count -gt 0) {
        $promScript = {
            param([string]$nid, [string]$url, [int]$timeoutMs)
            $ErrorActionPreference = "SilentlyContinue"
            $txt = ""
            try {
                $req = [System.Net.HttpWebRequest]::Create($url)
                $req.Method = "GET"
                $req.Proxy = $null
                $req.Timeout = $timeoutMs
                $req.ReadWriteTimeout = $timeoutMs
                $req.AllowAutoRedirect = $true
                $req.KeepAlive = $false
                $req.UserAgent = "LanMap-Metrics/1.0"
                $resp = [System.Net.HttpWebResponse]$req.GetResponse()
                try {
                    $sr = [System.IO.StreamReader]::new($resp.GetResponseStream(), [System.Text.Encoding]::UTF8)
                    try { $txt = $sr.ReadToEnd() } finally { $sr.Dispose() }
                } finally {
                    $resp.Close()
                }
            } catch {}
            return [pscustomobject]@{ nodeId = $nid; text = $txt }
        }
        $pool = [runspacefactory]::CreateRunspacePool(1, [Math]::Min(12, $promJobs.Count))
        $pool.Open()
        $handles = [System.Collections.Generic.List[object]]::new()
        try {
            foreach ($pj in $promJobs) {
                $ps = [powershell]::Create()
                $ps.RunspacePool = $pool
                [void]$ps.AddScript($promScript).AddArgument($pj.nodeId).AddArgument($pj.url).AddArgument(1200)
                $ar = $ps.BeginInvoke()
                $handles.Add([pscustomobject]@{ ps = $ps; async = $ar })
            }
            foreach ($h in $handles) {
                try {
                    $out = $h.ps.EndInvoke($h.async)
                    foreach ($item in $out) {
                        if ($item -and -not [string]::IsNullOrWhiteSpace([string]$item.text)) {
                            $promTextsByNodeId[[string]$item.nodeId] = [string]$item.text
                        }
                    }
                } finally {
                    $h.ps.Dispose()
                }
            }
        } finally {
            $pool.Close()
            $pool.Dispose()
        }
    }

    $updated = 0
    foreach ($node in $targetNodes) {
        if (-not $node -or -not $node.PSObject.Properties['id']) { continue }

        $nodeIps = @()
        if ($node.PSObject.Properties['ips'] -and $node.ips) {
            foreach ($cand in @($node.ips)) {
                $v = Test-ValidIPv4 ([string]$cand)
                if ($v) { $nodeIps += $v }
            }
        }

        $nodeMetrics = [ordered]@{}
        $gotAny = $false

        # 1. Prometheus Node Exporter (:9100)
        $nidStr = [string]$node.id
        if ($promTextsByNodeId.ContainsKey($nidStr)) {
            $parsedProm = Parse-NodeExporterMetrics $promTextsByNodeId[$nidStr]
            foreach ($k in $parsedProm.Keys) {
                $nodeMetrics[$k] = $parsedProm[$k]
                $gotAny = $true
            }
        }

        # 2. Optional PrusaLink integration
        $lbl = if ($node.PSObject.Properties['label'] -and $null -ne $node.label) { [string]$node.label } else { "" }
        $vnd = if ($node.PSObject.Properties['vendor'] -and $null -ne $node.vendor) { [string]$node.vendor } else { "" }
        $isPrusaTarget = $false
        if (-not [string]::IsNullOrWhiteSpace($prusaHost)) {
            if ($prusaClean -and ($nodeIps -contains $prusaClean)) {
                $isPrusaTarget = $true
            } elseif (-not $prusaIpMatchedAny -and ($node.id -eq "iot-183" -or ($nodeIps -contains "192.168.0.183") -or ($nodeIps | Where-Object { $_.EndsWith('.183') }))) {
                $isPrusaTarget = $true
            }
        }
        if ($isPrusaTarget) {
            $prusaBase = if ($prusaHost -match '^https?://') { $prusaHost.TrimEnd('/') } else { "http://" + $prusaHost.TrimEnd('/') }
            $pHeaders = @{}
            if (-not [string]::IsNullOrWhiteSpace($prusaKey)) { $pHeaders["X-Api-Key"] = $prusaKey }
            $prusaParsed = $null
            try {
                $pTxt = Invoke-HttpTextGet -url "$prusaBase/api/v1/status" -headers $pHeaders -timeoutMs 2000 -AllowAnyCert
                if ($pTxt) { $prusaParsed = $pTxt | ConvertFrom-Json }
            } catch {
                try {
                    $pTxt2 = Invoke-HttpTextGet -url "$prusaBase/api/printer" -headers $pHeaders -timeoutMs 2000 -AllowAnyCert
                    if ($pTxt2) { $prusaParsed = $pTxt2 | ConvertFrom-Json }
                } catch {}
            }
            if ($prusaParsed) {
                if ($prusaParsed.PSObject.Properties['printer'] -and $prusaParsed.printer) {
                    $pr = $prusaParsed.printer
                    if ($pr.PSObject.Properties['state'] -and $null -ne $pr.state) {
                        $nodeMetrics["printerState"] = [string]$pr.state
                        $gotAny = $true
                    }
                    if ($pr.PSObject.Properties['temp_nozzle'] -and $null -ne $pr.temp_nozzle) {
                        try { $nodeMetrics["nozzleTemp"] = [Math]::Round([double]$pr.temp_nozzle, 1); $gotAny = $true } catch {}
                    }
                    if ($pr.PSObject.Properties['temp_bed'] -and $null -ne $pr.temp_bed) {
                        try { $nodeMetrics["bedTemp"] = [Math]::Round([double]$pr.temp_bed, 1); $gotAny = $true } catch {}
                    }
                } elseif ($prusaParsed.PSObject.Properties['state'] -and $prusaParsed.state) {
                    if ($prusaParsed.state.PSObject.Properties['text'] -and $null -ne $prusaParsed.state.text) {
                        $nodeMetrics["printerState"] = [string]$prusaParsed.state.text
                        $gotAny = $true
                    }
                    if ($prusaParsed.PSObject.Properties['temperature'] -and $prusaParsed.temperature) {
                        $tm = $prusaParsed.temperature
                        if ($tm.PSObject.Properties['tool0'] -and $tm.tool0 -and $tm.tool0.PSObject.Properties['actual'] -and $null -ne $tm.tool0.actual) {
                            try { $nodeMetrics["nozzleTemp"] = [Math]::Round([double]$tm.tool0.actual, 1); $gotAny = $true } catch {}
                        }
                        if ($tm.PSObject.Properties['bed'] -and $tm.bed -and $tm.bed.PSObject.Properties['actual'] -and $null -ne $tm.bed.actual) {
                            try { $nodeMetrics["bedTemp"] = [Math]::Round([double]$tm.bed.actual, 1); $gotAny = $true } catch {}
                        }
                    }
                }
                if ($prusaParsed.PSObject.Properties['job'] -and $prusaParsed.job -and $prusaParsed.job.PSObject.Properties['progress'] -and $null -ne $prusaParsed.job.progress) {
                    try { $nodeMetrics["jobProgress"] = [Math]::Round([double]$prusaParsed.job.progress, 1); $gotAny = $true } catch {}
                }
            }
        }

        # 3. Optional TrueNAS integration
        $isTruenasTarget = $false
        if (-not [string]::IsNullOrWhiteSpace($truenasHost)) {
            if ($truenasClean -and ($nodeIps -contains $truenasClean)) {
                $isTruenasTarget = $true
            } elseif (-not $truenasIpMatchedAny -and ($node.id -eq "srv-nas" -or $lbl -match 'truenas' -or $vnd -match 'truenas')) {
                $isTruenasTarget = $true
            }
        }
        if ($isTruenasTarget) {
            $tnBase = if ($truenasHost -match '^https?://') { $truenasHost.TrimEnd('/') } else { "https://" + $truenasHost.TrimEnd('/') }
            $tnHeaders = @{}
            if (-not [string]::IsNullOrWhiteSpace($truenasKey)) { $tnHeaders["Authorization"] = "Bearer $truenasKey" }
            try {
                $tnTxt = Invoke-HttpTextGet -url "$tnBase/api/v2.0/pool" -headers $tnHeaders -timeoutMs 2500 -AllowAnyCert
                if (-not [string]::IsNullOrWhiteSpace($tnTxt)) {
                    $tnPoolsRaw = $tnTxt | ConvertFrom-Json
                    $poolsList = [System.Collections.Generic.List[object]]::new()
                    foreach ($pool in @($tnPoolsRaw)) {
                        if (-not $pool) { continue }
                        $pName = if ($pool.PSObject.Properties['name'] -and $null -ne $pool.name) { [string]$pool.name } else { "pool" }
                        $pStatus = if ($pool.PSObject.Properties['status'] -and $null -ne $pool.status) { [string]$pool.status } else { "UNKNOWN" }
                        $pHealthy = if ($pool.PSObject.Properties['healthy'] -and $null -ne $pool.healthy) { [bool]$pool.healthy } else { ($pStatus -eq "ONLINE") }
                        $poolsList.Add([pscustomobject][ordered]@{
                            name    = $pName
                            status  = $pStatus
                            healthy = $pHealthy
                        })
                    }
                    if ($poolsList.Count -gt 0) {
                        $nodeMetrics["pools"] = [object[]]@($poolsList.ToArray())
                        $gotAny = $true
                    }
                }
            } catch {}
        }

        if ($gotAny) {
            $outMetrics = [ordered]@{ updatedAt = [datetime]::UtcNow.ToString("o") }
            foreach ($mk in $nodeMetrics.Keys) { $outMetrics[$mk] = $nodeMetrics[$mk] }
            Set-ObjProp $node "metrics" ([pscustomobject]$outMetrics)
            $updated++
        }
    }

    if ($updated -gt 0) {
        $topo | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
        Invoke-SyncTopologyData
    }
    $sw.Stop()
    return [pscustomobject][ordered]@{
        ok         = $true
        status     = 200
        updated    = $updated
        durationMs = [int]$sw.ElapsedMilliseconds
        topology   = $topo
    }
}

function Resolve-SafeImagePath([string]$filename) {
    if ([string]::IsNullOrWhiteSpace($filename)) { return $null }
    $f = $filename.Trim()
    if ($f.Contains("..") -or $f.Contains("/") -or $f.Contains("\")) { return $null }
    if ($f -cnotmatch '^[a-zA-Z0-9._-]+\.(?:jpg|jpeg|png|webp|svg)$') { return $null }
    $dirFull = [System.IO.Path]::GetFullPath($imagesDir).TrimEnd('\', '/') + [System.IO.Path]::DirectorySeparatorChar
    $imgFull = [System.IO.Path]::GetFullPath((Join-Path $imagesDir $f))
    if (-not $imgFull.StartsWith($dirFull, [System.StringComparison]::OrdinalIgnoreCase)) { return $null }
    return $imgFull
}

function Save-UploadedImage($payload) {
    if (-not $payload -or -not $payload.PSObject.Properties['dataUrl'] -or [string]::IsNullOrWhiteSpace([string]$payload.dataUrl)) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Missing image dataUrl" }
    }

    $rawPrefix = if ($payload.PSObject.Properties['prefix'] -and $null -ne $payload.prefix) { ([string]$payload.prefix).ToLowerInvariant() } else { "device" }
    $safePrefix = ($rawPrefix -replace '[^a-z0-9_-]', '').Trim('-', '_')
    if ($safePrefix.Length -gt 32) { $safePrefix = $safePrefix.Substring(0, 32) }
    if ([string]::IsNullOrEmpty($safePrefix)) { $safePrefix = "device" }

    $dataUrl = ([string]$payload.dataUrl).Trim()
    $maxBytes = 2 * 1024 * 1024
    $ext = ""
    $bytes = $null

    if ($dataUrl -match '^(?is)data:image/(jpeg|jpg|png|webp|svg\+xml)(?:;charset=[^;,]+)?;base64,(.+)$') {
        $kind = $matches[1].ToLowerInvariant()
        $b64 = ($matches[2] -replace '\s+', '')
        if ($b64.Length -gt 2900000) {
            return [pscustomobject]@{ ok = $false; status = 400; error = "Image exceeds 2 MB limit" }
        }
        try {
            $bytes = [Convert]::FromBase64String($b64)
        } catch {
            return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid base64 image payload" }
        }
        $ext = switch ($kind) {
            "jpeg" { "jpg" }
            "jpg" { "jpg" }
            "png" { "png" }
            "webp" { "webp" }
            "svg+xml" { "svg" }
        }
    } elseif ($dataUrl -match '^(?is)data:image/svg\+xml(?:;charset=[^;,]+)?,(.+)$') {
        $svgRaw = $matches[1]
        if ($svgRaw -notmatch '<svg' -and $svgRaw -match '%3[cC]') {
            try { $svgRaw = [System.Uri]::UnescapeDataString($svgRaw) } catch {}
        }
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($svgRaw)
        $ext = "svg"
    } else {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Unsupported image dataUrl format (expected jpeg, png, webp, or svg+xml)" }
    }

    if ($null -eq $bytes -or $bytes.Length -eq 0) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Empty image payload" }
    }
    if ($bytes.Length -gt $maxBytes) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Image exceeds 2 MB limit" }
    }

    $validMagic = $false
    switch ($ext) {
        "jpg" {
            $validMagic = ($bytes.Length -ge 3 -and $bytes[0] -eq 0xFF -and $bytes[1] -eq 0xD8 -and $bytes[2] -eq 0xFF)
        }
        "png" {
            $validMagic = ($bytes.Length -ge 8 -and $bytes[0] -eq 0x89 -and $bytes[1] -eq 0x50 -and $bytes[2] -eq 0x4E -and $bytes[3] -eq 0x47 -and $bytes[4] -eq 0x0D -and $bytes[5] -eq 0x0A -and $bytes[6] -eq 0x1A -and $bytes[7] -eq 0x0A)
        }
        "webp" {
            $validMagic = ($bytes.Length -ge 12 -and $bytes[0] -eq 0x52 -and $bytes[1] -eq 0x49 -and $bytes[2] -eq 0x46 -and $bytes[3] -eq 0x46 -and $bytes[8] -eq 0x57 -and $bytes[9] -eq 0x45 -and $bytes[10] -eq 0x42 -and $bytes[11] -eq 0x50)
        }
        "svg" {
            $svgText = [System.Text.Encoding]::UTF8.GetString($bytes).TrimStart([char]0xFEFF)
            if ($svgText -match '(?i)<svg\b') {
                $cleanSvg = $svgText -replace "`0", ""
                $cleanSvg = [regex]::Replace($cleanSvg, '(?is)<!(?:DOCTYPE|ENTITY)\b[^>]*>', '')
                $cleanSvg = [regex]::Replace($cleanSvg, '(?is)<script\b[^>]*>.*?</script>', '')
                $cleanSvg = [regex]::Replace($cleanSvg, '(?is)<script\b[^>]*>', '')
                $cleanSvg = [regex]::Replace($cleanSvg, '(?is)<foreignObject\b[^>]*>.*?</foreignObject>', '')
                $cleanSvg = [regex]::Replace($cleanSvg, '(?is)<(iframe|object|embed|meta|link)\b[^>]*>.*?</\1>', '')
                $cleanSvg = [regex]::Replace($cleanSvg, '(?is)<(iframe|object|embed|meta|link)\b[^>]*>', '')
                $cleanSvg = [regex]::Replace($cleanSvg, '(?is)\s+on[a-z]+\s*=\s*(?:"[^"]*"|''[^'']*''|[^\s>]+)', '')
                $cleanSvg = [regex]::Replace($cleanSvg, '(?is)(?:javascript|vbscript)\s*:', 'blocked:')
                $cleanSvg = [regex]::Replace($cleanSvg, '(?is)data\s*:\s*text/html', 'blocked:')
                if ($cleanSvg -match '(?i)<svg\b') {
                    $bytes = [System.Text.UTF8Encoding]::new($false).GetBytes($cleanSvg)
                    $validMagic = ($bytes.Length -le $maxBytes)
                }
            }
        }
    }

    if (-not $validMagic) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid image magic bytes or malformed SVG" }
    }

    $rngBytes = New-Object byte[] 4
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($rngBytes) } finally { $rng.Dispose() }
    $randHex = ([BitConverter]::ToString($rngBytes) -replace '-', '').ToLowerInvariant()
    $filename = "{0}-{1}.{2}" -f $safePrefix, $randHex, $ext
    $destPath = Resolve-SafeImagePath $filename
    if (-not $destPath) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid generated image filename" }
    }

    if (-not (Test-Path -LiteralPath $imagesDir -PathType Container)) {
        New-Item -ItemType Directory -Path $imagesDir -Force | Out-Null
    }
    $tmpPath = "$destPath.tmp"
    [System.IO.File]::WriteAllBytes($tmpPath, $bytes)
    Move-Item -LiteralPath $tmpPath -Destination $destPath -Force

    return [pscustomobject][ordered]@{
        ok        = $true
        status    = 200
        filename  = $filename
        url       = "/api/images/$filename"
        sizeBytes = [int64]$bytes.Length
    }
}

function Remove-UploadedImage($payload) {
    $fn = if ($payload -and $payload.PSObject.Properties['filename'] -and $null -ne $payload.filename) { [string]$payload.filename } else { "" }
    $imgPath = Resolve-SafeImagePath $fn
    if (-not $imgPath) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid image filename" }
    }
    $deleted = $false
    if (Test-Path -LiteralPath $imgPath -PathType Leaf) {
        $item = Get-Item -LiteralPath $imgPath -Force
        if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid image file" }
        }
        Remove-Item -LiteralPath $imgPath -Force
        $deleted = $true
    }
    return [pscustomobject][ordered]@{
        ok      = $true
        status  = 200
        deleted = $deleted
    }
}

function Test-ValidDirigeraHost([string]$rawHost) {
    if ([string]::IsNullOrWhiteSpace($rawHost)) { return $null }
    $h = $rawHost.Trim()
    if ($h -match '[\s/\?#@\\:]') { return $null }
    $v4 = Test-ValidIPv4 $h
    if ($v4) { return $v4 }
    if ($h -notmatch '^[A-Za-z0-9](?:[A-Za-z0-9.\-]{0,251}[A-Za-z0-9])?$' -or $h.Contains('..')) {
        return $null
    }
    return $h
}

function Protect-DirigeraSecret([string]$text, [string]$secret) {
    if ([string]::IsNullOrEmpty($text) -or [string]::IsNullOrEmpty($secret)) { return $text }
    $out = $text.Replace($secret, "***")
    try {
        $esc = [System.Uri]::EscapeDataString($secret)
        if (-not [string]::IsNullOrEmpty($esc)) {
            $out = $out.Replace($esc, "***")
        }
    } catch {}
    return $out
}

function New-DirigeraCodeVerifier {
    $chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
    $buf = New-Object byte[] 128
    $rng = [System.Security.Cryptography.RNGCryptoServiceProvider]::new()
    try {
        $rng.GetBytes($buf)
    } finally {
        $rng.Dispose()
    }
    $sb = [System.Text.StringBuilder]::new(128)
    foreach ($b in $buf) {
        [void]$sb.Append($chars[$b % $chars.Length])
    }
    return $sb.ToString()
}

function Get-DirigeraCodeChallenge([string]$verifier) {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $hash = $sha.ComputeHash([System.Text.Encoding]::ASCII.GetBytes($verifier))
    } finally {
        $sha.Dispose()
    }
    return ([Convert]::ToBase64String($hash).TrimEnd('=').Replace('+', '-').Replace('/', '_'))
}

function Invoke-DirigeraHttp {
    param(
        [string]$Url,
        [string]$Method = "GET",
        [string]$Token = "",
        [string]$BodyText = "",
        [string]$ContentType = "",
        [int]$TimeoutMs = 6000
    )

    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    } catch {}

    $req = [System.Net.HttpWebRequest]::Create($Url)
    $req.Method = $Method
    $req.Proxy = $null
    $req.Timeout = $TimeoutMs
    $req.ReadWriteTimeout = $TimeoutMs
    $req.KeepAlive = $false
    $req.Accept = "application/json"
    $req.UserAgent = "LanMap-DIRIGERA/1.0"
    if ($Url.StartsWith("https://", [System.StringComparison]::OrdinalIgnoreCase)) {
        $req.ServerCertificateValidationCallback = [System.Delegate]::CreateDelegate(
            [System.Net.Security.RemoteCertificateValidationCallback],
            [LanMapSsl].GetMethod("AcceptAnyCert")
        )
    }
    if (-not [string]::IsNullOrWhiteSpace($Token)) {
        $req.Headers["Authorization"] = "Bearer $Token"
    }
    if (-not [string]::IsNullOrEmpty($BodyText)) {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($BodyText)
        if ($ContentType) { $req.ContentType = $ContentType }
        $req.ContentLength = $bytes.Length
        $st = $req.GetRequestStream()
        try {
            $st.Write($bytes, 0, $bytes.Length)
        } finally {
            $st.Dispose()
        }
    }

    try {
        $resp = [System.Net.HttpWebResponse]$req.GetResponse()
        $raw = ""
        try {
            $sr = [System.IO.StreamReader]::new($resp.GetResponseStream(), [System.Text.Encoding]::UTF8)
            try { $raw = $sr.ReadToEnd() } finally { $sr.Dispose() }
        } finally {
            $resp.Close()
        }
        $parsed = if ([string]::IsNullOrWhiteSpace($raw)) { @{} } else { ($raw | ConvertFrom-Json) }
        return [pscustomobject]@{
            ok         = $true
            statusCode = [int]$resp.StatusCode
            data       = $parsed
            raw        = $raw
        }
    } catch [System.Net.WebException] {
        $wex = $_.Exception
        $code = 0
        $errBody = ""
        if ($wex.Response -is [System.Net.HttpWebResponse]) {
            $errResp = [System.Net.HttpWebResponse]$wex.Response
            $code = [int]$errResp.StatusCode
            try {
                $sr = [System.IO.StreamReader]::new($errResp.GetResponseStream(), [System.Text.Encoding]::UTF8)
                try { $errBody = $sr.ReadToEnd() } finally { $sr.Dispose() }
            } finally {
                $errResp.Close()
            }
        }
        $msg = Protect-DirigeraSecret $wex.Message $Token
        return [pscustomobject]@{
            ok         = $false
            statusCode = $code
            error      = $msg
            body       = (Protect-DirigeraSecret $errBody $Token)
        }
    } catch {
        return [pscustomobject]@{
            ok         = $false
            statusCode = 0
            error      = (Protect-DirigeraSecret $_.Exception.Message $Token)
            body       = ""
        }
    }
}

function Start-DirigeraPairing([string]$RawHost, $PortVal) {
    $cleanHost = Test-ValidDirigeraHost $RawHost
    if (-not $cleanHost) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Valid DIRIGERA host / IP is required (without http://, port, or path)" }
    }
    $cleanPort = 8443
    if ($null -ne $PortVal -and "$PortVal" -ne "") {
        $pTry = 0
        if (-not [int]::TryParse("$PortVal", [ref]$pTry) -or $pTry -lt 1 -or $pTry -gt 65535) {
            return [pscustomobject]@{ ok = $false; status = 400; error = "DIRIGERA port must be between 1 and 65535" }
        }
        $cleanPort = $pTry
    }

    $verifier = New-DirigeraCodeVerifier
    $challenge = Get-DirigeraCodeChallenge $verifier
    $url = "https://{0}:{1}/v1/oauth/authorize?audience=homesmart.local&response_type=code&code_challenge={2}&code_challenge_method=S256" -f `
        $cleanHost, $cleanPort, [System.Uri]::EscapeDataString($challenge)

    $resp = Invoke-DirigeraHttp -Url $url -Method "GET" -TimeoutMs 6000
    if (-not $resp.ok) {
        $detail = if ($resp.statusCode -gt 0) { "DIRIGERA authorize HTTP $($resp.statusCode): $($resp.error)" } else { "DIRIGERA unreachable: $($resp.error)" }
        return [pscustomobject]@{ ok = $false; status = 400; error = $detail }
    }

    $code = ""
    if ($resp.data -and $resp.data.PSObject.Properties['code'] -and $null -ne $resp.data.code) {
        $code = ([string]$resp.data.code).Trim()
    }
    if ([string]::IsNullOrWhiteSpace($code)) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "DIRIGERA hub did not return an OAuth pairing code" }
    }

    $script:dirigeraPendingPair = @{
        host       = $cleanHost
        port       = $cleanPort
        code       = $code
        verifier   = $verifier
        createdUtc = [datetime]::UtcNow
    }

    return [pscustomobject]@{
        ok           = $true
        status       = 200
        host         = $cleanHost
        port         = $cleanPort
        step         = "press_button"
        expiresInSec = 60
    }
}

function Complete-DirigeraPairing([string]$ClientName = "LanMap") {
    $pending = $script:dirigeraPendingPair
    if (-not $pending -or (([datetime]::UtcNow - $pending.createdUtc).TotalSeconds -gt 120)) {
        $script:dirigeraPendingPair = $null
        return [pscustomobject]@{ ok = $false; status = 400; error = "No active pairing session — click Start Pairing first." }
    }

    $cleanName = ($ClientName -replace '[^A-Za-z0-9 _\.-]', '').Trim()
    if ($cleanName.Length -gt 64) { $cleanName = $cleanName.Substring(0, 64) }
    if ([string]::IsNullOrWhiteSpace($cleanName)) { $cleanName = "LanMap" }

    $form = ("code={0}&name={1}&grant_type=authorization_code&code_verifier={2}" -f `
        [System.Uri]::EscapeDataString([string]$pending.code),
        [System.Uri]::EscapeDataString($cleanName),
        [System.Uri]::EscapeDataString([string]$pending.verifier))

    $url = "https://{0}:{1}/v1/oauth/token" -f $pending.host, $pending.port
    $resp = Invoke-DirigeraHttp -Url $url -Method "POST" -BodyText $form -ContentType "application/x-www-form-urlencoded" -TimeoutMs 6000
    if (-not $resp.ok) {
        if ($resp.statusCode -in @(400, 401, 403)) {
            return [pscustomobject]@{
                ok     = $false
                status = 400
                error  = "Action button on the bottom of the IKEA DIRIGERA hub was not pressed yet (or pairing timed out). Short-press the button on the bottom of the hub and click Complete Pairing again."
            }
        }
        return [pscustomobject]@{ ok = $false; status = 400; error = "DIRIGERA token exchange failed ($($resp.error))" }
    }

    $tok = ""
    if ($resp.data -and $resp.data.PSObject.Properties['access_token'] -and $null -ne $resp.data.access_token) {
        $tok = ([string]$resp.data.access_token).Trim()
    }
    if ([string]::IsNullOrWhiteSpace($tok)) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "DIRIGERA hub did not return an access_token" }
    }

    $pairedHost = [string]$pending.host
    $pairedPort = [int]$pending.port
    $script:dirigeraPendingPair = $null

    return [pscustomobject]@{
        ok     = $true
        status = 200
        host   = $pairedHost
        port   = $pairedPort
        token  = $tok
    }
}

function Get-DirigeraSnapshot([string]$HostOverride = "", $PortOverride = $null, [string]$TokenOverride = "") {
    $rt = Get-RuntimeSettings
    $dg = $rt.dirigera
    $haCfg = $rt.homeAssistant
    $rawHost = if (-not [string]::IsNullOrWhiteSpace($HostOverride)) { $HostOverride } else { [string]$dg.host }
    $cleanHost = Test-ValidDirigeraHost $rawHost
    if (-not $cleanHost) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Valid DIRIGERA host / IP is required" }
    }
    $cleanPort = if ($null -ne $PortOverride -and "$PortOverride" -ne "") { Parse-PortSafe $PortOverride 8443 } else { [int]$dg.port }
    $token = if (-not [string]::IsNullOrWhiteSpace($TokenOverride)) { $TokenOverride.Trim() } else { ([string]$dg.token).Trim() }
    if ([string]::IsNullOrWhiteSpace($token)) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "DIRIGERA access token is required (pair the hub first)" }
    }

    $url = "https://{0}:{1}/v1/devices" -f $cleanHost, $cleanPort
    $resp = Invoke-DirigeraHttp -Url $url -Method "GET" -Token $token -TimeoutMs 6000
    if (-not $resp.ok) {
        if ($resp.statusCode -in @(401, 403)) {
            return [pscustomobject]@{ ok = $false; status = 400; error = "DIRIGERA rejected the access token (HTTP $($resp.statusCode)) — re-pair the hub" }
        }
        return [pscustomobject]@{ ok = $false; status = 400; error = $resp.error }
    }

    $items = @($resp.data)
    $hubInfo = [pscustomobject][ordered]@{
        id              = ""
        name            = "DIRIGERA Hub"
        model           = "DIRIGERA Hub for smart products"
        manufacturer    = "IKEA of Sweden"
        firmwareVersion = ""
        hardwareVersion = ""
        serialNumber    = ""
        isConnected     = $true
    }

    $devices = [System.Collections.Generic.List[object]]::new()
    foreach ($item in $items) {
        if (-not $item) { continue }
        $itemType = if ($item.PSObject.Properties['type'] -and $null -ne $item.type) { ([string]$item.type).Trim() } else { "" }
        $attrs = if ($item.PSObject.Properties['attributes'] -and $item.attributes) { $item.attributes } else { $null }

        if ($itemType -eq "gateway") {
            $gwName = if ($attrs -and $attrs.PSObject.Properties['customName'] -and $attrs.customName) { [string]$attrs.customName } elseif ($attrs -and $attrs.PSObject.Properties['model'] -and $attrs.model) { [string]$attrs.model } else { "DIRIGERA Hub" }
            $hubInfo = [pscustomobject][ordered]@{
                id              = if ($item.PSObject.Properties['id']) { [string]$item.id } else { "" }
                name            = $gwName.Trim()
                model           = if ($attrs -and $attrs.PSObject.Properties['model'] -and $attrs.model) { ([string]$attrs.model).Trim() } else { "DIRIGERA Hub for smart products" }
                manufacturer    = if ($attrs -and $attrs.PSObject.Properties['manufacturer'] -and $attrs.manufacturer) { ([string]$attrs.manufacturer).Trim() } else { "IKEA of Sweden" }
                firmwareVersion = if ($attrs -and $attrs.PSObject.Properties['firmwareVersion'] -and $attrs.firmwareVersion) { ([string]$attrs.firmwareVersion).Trim() } else { "" }
                hardwareVersion = if ($attrs -and $attrs.PSObject.Properties['hardwareVersion'] -and $attrs.hardwareVersion) { ([string]$attrs.hardwareVersion).Trim() } else { "" }
                serialNumber    = if ($attrs -and $attrs.PSObject.Properties['serialNumber'] -and $attrs.serialNumber) { ([string]$attrs.serialNumber).Trim() } else { "" }
                isConnected     = if ($attrs -and $attrs.PSObject.Properties['isConnected'] -and $null -ne $attrs.isConnected) { [bool]$attrs.isConnected } else { $true }
            }
            continue
        }

        $devId = if ($item.PSObject.Properties['id'] -and $null -ne $item.id) { ([string]$item.id).Trim() } else { "" }
        if ([string]::IsNullOrWhiteSpace($devId)) { continue }
        $devType = if ($item.PSObject.Properties['deviceType'] -and $null -ne $item.deviceType) { ([string]$item.deviceType).Trim() } elseif ($itemType) { $itemType } else { "device" }
        $roomName = ""
        if ($item.PSObject.Properties['room'] -and $item.room -and $item.room.PSObject.Properties['name'] -and $item.room.name) {
            $roomName = ([string]$item.room.name).Trim()
        }
        $reachable = if ($item.PSObject.Properties['isReachable'] -and $null -ne $item.isReachable) { [bool]$item.isReachable } else { $true }
        $lastSeen = if ($item.PSObject.Properties['lastSeen'] -and $null -ne $item.lastSeen) { ([string]$item.lastSeen).Trim() } else { "" }
        $relId = if ($item.PSObject.Properties['relationId'] -and $null -ne $item.relationId) { ([string]$item.relationId).Trim() } else { "" }

        $batPct = $null
        if ($attrs -and $attrs.PSObject.Properties['batteryPercentage'] -and $null -ne $attrs.batteryPercentage) {
            try {
                $bNum = [int][Math]::Round([double]$attrs.batteryPercentage)
                $batPct = [Math]::Max(0, [Math]::Min(100, $bNum))
            } catch {}
        }

        $proto = "zigbee"
        if ($itemType -eq "speaker") {
            $proto = "wifi"
        } elseif (($devType -match 'matter') -or ($itemType -match 'matter')) {
            $proto = "matter"
        } elseif ($attrs) {
            foreach ($ap in $attrs.PSObject.Properties) {
                if ($ap.Name -match 'matter') { $proto = "matter"; break }
            }
        }

        $stateParts = [System.Collections.Generic.List[string]]::new()
        if ($attrs) {
            if ($attrs.PSObject.Properties['isOn'] -and $attrs.isOn -is [bool]) {
                $stateParts.Add($(if ($attrs.isOn) { "On" } else { "Off" }))
            }
            if ($attrs.PSObject.Properties['lightLevel'] -and $null -ne $attrs.lightLevel) {
                try { $stateParts.Add(("{0}%" -f [int][Math]::Round([double]$attrs.lightLevel))) } catch {}
            }
            if ($attrs.PSObject.Properties['currentTemperature'] -and $null -ne $attrs.currentTemperature) {
                try { $stateParts.Add(("{0}°C" -f [Math]::Round([double]$attrs.currentTemperature, 1))) } catch {}
            }
            if ($attrs.PSObject.Properties['currentRH'] -and $null -ne $attrs.currentRH) {
                try { $stateParts.Add(("{0}% RH" -f [int][Math]::Round([double]$attrs.currentRH))) } catch {}
            }
            if ($attrs.PSObject.Properties['currentPM25'] -and $null -ne $attrs.currentPM25) {
                try { $stateParts.Add(("PM2.5 {0}" -f [int][Math]::Round([double]$attrs.currentPM25))) } catch {}
            }
            if ($attrs.PSObject.Properties['isOpen'] -and $attrs.isOpen -is [bool]) {
                $stateParts.Add($(if ($attrs.isOpen) { "Open" } else { "Closed" }))
            }
            if ($attrs.PSObject.Properties['isDetected'] -and $attrs.isDetected -is [bool]) {
                $stateParts.Add($(if ($attrs.isDetected) { "Motion" } else { "Clear" }))
            }
            if ($attrs.PSObject.Properties['blindsCurrentLevel'] -and $null -ne $attrs.blindsCurrentLevel) {
                try { $stateParts.Add(("Blinds {0}%" -f [int][Math]::Round([double]$attrs.blindsCurrentLevel))) } catch {}
            }
            if ($attrs.PSObject.Properties['fanMode'] -and $null -ne $attrs.fanMode) {
                $stateParts.Add(("Fan {0}" -f [string]$attrs.fanMode))
            }
        }

        $customName = if ($attrs -and $attrs.PSObject.Properties['customName'] -and $attrs.customName) { ([string]$attrs.customName).Trim() } else { "" }
        $modelVal = if ($attrs -and $attrs.PSObject.Properties['model'] -and $attrs.model) { ([string]$attrs.model).Trim() } else { "" }
        $mfgVal = if ($attrs -and $attrs.PSObject.Properties['manufacturer'] -and $attrs.manufacturer) { ([string]$attrs.manufacturer).Trim() } else { "IKEA of Sweden" }
        $fwVal = if ($attrs -and $attrs.PSObject.Properties['firmwareVersion'] -and $attrs.firmwareVersion) { ([string]$attrs.firmwareVersion).Trim() } else { "" }
        $snVal = if ($attrs -and $attrs.PSObject.Properties['serialNumber'] -and $attrs.serialNumber) { ([string]$attrs.serialNumber).Trim() } else { "" }
        $dispName = if ($customName) { $customName } elseif ($modelVal) { $modelVal } elseif ($devType) { $devType } else { $devId }

        $devices.Add([pscustomobject][ordered]@{
            id              = $devId
            name            = $dispName
            type            = $(if ($itemType) { $itemType } else { "unknown" })
            deviceType      = $devType
            manufacturer    = $mfgVal
            model           = $modelVal
            firmwareVersion = $fwVal
            serialNumber    = $snVal
            room            = $roomName
            reachable       = $reachable
            lastSeen        = $lastSeen
            batteryPct      = $batPct
            protocol        = $proto
            stateSummary    = ($stateParts -join " · ")
            relationId      = $relId
        })
    }

    $devArr = @($devices.ToArray())
    $total = $devArr.Count
    $reachableCnt = @($devArr | Where-Object { $_.reachable -eq $true }).Count
    $lowBatCnt = @($devArr | Where-Object { $null -ne $_.batteryPct -and [int]$_.batteryPct -le 20 }).Count

    return [pscustomobject][ordered]@{
        ok                 = $true
        status             = 200
        host               = $cleanHost
        port               = $cleanPort
        hub                = $hubInfo
        devices            = [object[]]$devArr
        totalDevices       = $total
        reachableDevices   = $reachableCnt
        unreachableDevices = ($total - $reachableCnt)
        lowBatteryCount    = $lowBatCnt
    }
}

function Get-DirigeraNodeId([string]$devId) {
    $sha1 = [System.Security.Cryptography.SHA1]::Create()
    try {
        $bytes = $sha1.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($devId))
    } finally {
        $sha1.Dispose()
    }
    $hex = ($bytes | ForEach-Object { $_.ToString("x2") }) -join ""
    return ("dirigera-" + $hex.Substring(0, 10))
}

function Find-DirigeraHubNode($topo, [string]$hostIp = "") {
    if (-not $topo -or -not $topo.nodes) { return $null }
    if (-not [string]::IsNullOrWhiteSpace($hostIp)) {
        foreach ($n in @($topo.nodes)) {
            if ($n -and $n.PSObject.Properties['ips'] -and $n.ips -and (@($n.ips) -contains $hostIp)) {
                return $n
            }
        }
    }
    foreach ($n in @($topo.nodes)) {
        if ($n -and $n.PSObject.Properties['id'] -and $n.id -eq "iot-174") {
            return $n
        }
    }
    foreach ($n in @($topo.nodes)) {
        if ($n -and $n.PSObject.Properties['category'] -and $n.category -eq "smarthome") {
            $txt = ("{0} {1}" -f $(if ($n.PSObject.Properties['label']) { $n.label } else { "" }), $(if ($n.PSObject.Properties['vendor']) { $n.vendor } else { "" })).ToLowerInvariant()
            if ($txt.Contains("ikea") -or $txt.Contains("dirigera")) { return $n }
        }
    }
    return $null
}

function Find-FreeDirigeraSlot($nodes, [double]$hubX, [double]$hubY, [int]$startIdx = 0) {
    $idx = [Math]::Max(0, $startIdx)
    $baseX = [int][Math]::Round($hubX) - 360
    $baseY = [int][Math]::Round($hubY) + 110
    while ($idx -lt 500) {
        $col = $idx % 5
        $row = [int][Math]::Floor($idx / 5)
        $cx = $baseX + ($col * 180)
        $cy = $baseY + ($row * 90)
        $collision = $false
        foreach ($n in @($nodes)) {
            if (-not $n) { continue }
            $nx = if ($n.PSObject.Properties['x'] -and $null -ne $n.x) { [double]$n.x } else { 0.0 }
            $ny = if ($n.PSObject.Properties['y'] -and $null -ne $n.y) { [double]$n.y } else { 0.0 }
            if ([Math]::Abs($nx - $cx) -lt 165 -and [Math]::Abs($ny - $cy) -lt 68) {
                $collision = $true
                break
            }
        }
        if (-not $collision) {
            return @{ x = $cx; y = $cy }
        }
        $idx++
    }
    return @{ x = $baseX; y = ($baseY + 300) }
}

function Apply-DirigeraSnapshot($topo, $snap, [string]$nowIso, [string]$hostIp = "", [bool]$syncToMap = $true) {
    $nodesList = [System.Collections.Generic.List[object]]::new()
    foreach ($n in @($topo.nodes)) { if ($n) { $nodesList.Add($n) } }
    $linksList = [System.Collections.Generic.List[object]]::new()
    foreach ($l in @($topo.links)) { if ($l) { $linksList.Add($l) } }

    $hubInfo = $snap.hub
    $devices = @($snap.devices)
    $hubNode = Find-DirigeraHubNode $topo $hostIp

    $summaryDevs = [System.Collections.Generic.List[object]]::new()
    foreach ($d in $devices) {
        $summaryDevs.Add([pscustomobject][ordered]@{
            id              = [string]$d.id
            nodeId          = (Get-DirigeraNodeId ([string]$d.id))
            name            = [string]$d.name
            type            = [string]$d.type
            deviceType      = [string]$d.deviceType
            model           = [string]$d.model
            firmwareVersion = [string]$d.firmwareVersion
            room            = [string]$d.room
            reachable       = [bool]$d.reachable
            batteryPct      = $d.batteryPct
            protocol        = [string]$d.protocol
            stateSummary    = [string]$d.stateSummary
        })
    }

    if ($hubNode) {
        $hubHostVal = if (-not [string]::IsNullOrWhiteSpace($hostIp)) { $hostIp } elseif ($hubNode.PSObject.Properties['ips'] -and $hubNode.ips -and @($hubNode.ips).Count -gt 0) { [string]$hubNode.ips[0] } else { "" }
        $dirObj = [pscustomobject][ordered]@{
            host             = $hubHostVal
            hubName          = $(if ($hubInfo -and $hubInfo.name) { [string]$hubInfo.name } else { [string]$hubNode.label })
            model            = $(if ($hubInfo -and $hubInfo.model) { [string]$hubInfo.model } else { "DIRIGERA Hub for smart products" })
            firmwareVersion  = $(if ($hubInfo -and $hubInfo.firmwareVersion) { [string]$hubInfo.firmwareVersion } else { "" })
            serialNumber     = $(if ($hubInfo -and $hubInfo.serialNumber) { [string]$hubInfo.serialNumber } else { "" })
            syncedAt         = $nowIso
            totalDevices     = [int]$snap.totalDevices
            reachableDevices = [int]$snap.reachableDevices
            lowBatteryCount  = [int]$snap.lowBatteryCount
            devices          = [object[]]@($summaryDevs.ToArray())
        }
        Set-ObjProp $hubNode "dirigera" $dirObj
    }

    $added = 0
    $updated = 0
    $cameOnline = [System.Collections.Generic.List[object]]::new()
    $wentOffline = [System.Collections.Generic.List[object]]::new()

    if ($syncToMap -and $hubNode) {
        $hubId = [string]$hubNode.id
        $hubX = if ($hubNode.PSObject.Properties['x'] -and $null -ne $hubNode.x) { [double]$hubNode.x } else { 1180.0 }
        $hubY = if ($hubNode.PSObject.Properties['y'] -and $null -ne $hubNode.y) { [double]$hubNode.y } else { 660.0 }

        $byDirigeraId = @{}
        $byNodeId = @{}
        foreach ($n in $nodesList) {
            if ($n.PSObject.Properties['id'] -and $n.id) { $byNodeId[[string]$n.id] = $n }
            if ($n.PSObject.Properties['dirigeraId'] -and $n.dirigeraId) { $byDirigeraId[[string]$n.dirigeraId] = $n }
        }

        $activeIds = [System.Collections.Generic.HashSet[string]]::new()
        $slotCursor = 0

        foreach ($dev in $devices) {
            $devId = ([string]$dev.id).Trim()
            if ([string]::IsNullOrWhiteSpace($devId)) { continue }
            [void]$activeIds.Add($devId)
            $nid = Get-DirigeraNodeId $devId

            $existing = $null
            if ($byDirigeraId.ContainsKey($devId)) { $existing = $byDirigeraId[$devId] }
            elseif ($byNodeId.ContainsKey($nid)) { $existing = $byNodeId[$nid] }

            $isReach = [bool]$dev.reachable
            $proto = if ($dev.protocol) { [string]$dev.protocol } else { "zigbee" }
            $metaObj = [pscustomobject][ordered]@{
                type            = [string]$dev.type
                deviceType      = [string]$dev.deviceType
                model           = [string]$dev.model
                firmwareVersion = [string]$dev.firmwareVersion
                serialNumber    = [string]$dev.serialNumber
                stateSummary    = [string]$dev.stateSummary
                relationId      = [string]$dev.relationId
            }
            $linkLabel = if ($proto -eq "matter") { "Matter" } elseif ($proto -eq "wifi") { "Wi-Fi" } else { "Zigbee" }
            $linkType = if ($proto -eq "wifi") { "wifi" } else { "zigbee" }

            if ($existing) {
                $prevOn = if ($existing.PSObject.Properties['online']) { $existing.online } else { $null }
                $exId = [string]$existing.id
                Set-ObjProp $existing "dirigeraId" $devId
                Set-ObjProp $existing "hubId" $hubId
                Set-ObjProp $existing "protocol" $proto
                Set-ObjProp $existing "online" $isReach
                if ($isReach) {
                    Set-ObjProp $existing "lastSeen" $nowIso
                } elseif (-not [string]::IsNullOrWhiteSpace([string]$dev.lastSeen)) {
                    Set-ObjProp $existing "lastSeen" ([string]$dev.lastSeen)
                }
                if ($null -ne $dev.batteryPct) {
                    Set-ObjProp $existing "batteryPct" ([int]$dev.batteryPct)
                } elseif ($existing.PSObject.Properties['batteryPct']) {
                    [void]$existing.PSObject.Properties.Remove('batteryPct')
                }
                Set-ObjProp $existing "dirigeraMeta" $metaObj
                if ([string]::IsNullOrWhiteSpace([string]$existing.label)) { Set-ObjProp $existing "label" ([string]$dev.name) }
                if ([string]::IsNullOrWhiteSpace([string]$existing.room) -and -not [string]::IsNullOrWhiteSpace([string]$dev.room)) {
                    Set-ObjProp $existing "room" ([string]$dev.room)
                }
                if ([string]::IsNullOrWhiteSpace([string]$existing.vendor)) {
                    $vStr = if (-not [string]::IsNullOrWhiteSpace([string]$dev.model)) { [string]$dev.model } else { [string]$dev.manufacturer }
                    Set-ObjProp $existing "vendor" $vStr
                }

                if ($prevOn -eq $false -and $isReach) {
                    $cameOnline.Add([pscustomobject]@{ id = $exId; label = [string]$existing.label })
                } elseif ($prevOn -eq $true -and -not $isReach) {
                    $wentOffline.Add([pscustomobject]@{ id = $exId; label = [string]$existing.label })
                }

                $hasLink = $false
                foreach ($lnk in $linksList) {
                    if (($lnk.from -eq $hubId -and $lnk.to -eq $exId) -or ($lnk.from -eq $exId -and $lnk.to -eq $hubId)) {
                        $hasLink = $true
                        break
                    }
                }
                if (-not $hasLink) {
                    $linksList.Add([pscustomobject][ordered]@{
                        id        = ("l-{0}" -f $exId)
                        from      = $hubId
                        to        = $exId
                        type      = $linkType
                        label     = $linkLabel
                        confirmed = $true
                    })
                }
                $updated++
            } else {
                $slot = Find-FreeDirigeraSlot $nodesList $hubX $hubY $slotCursor
                $slotCursor++
                $cat = if ($dev.type -eq "speaker") { "media" } else { "iot" }
                $vStr = if (-not [string]::IsNullOrWhiteSpace([string]$dev.model)) { [string]$dev.model } else { [string]$dev.manufacturer }
                $nodeHT = [ordered]@{
                    id           = $nid
                    label        = [string]$dev.name
                    category     = $cat
                    discovered   = $false
                    confirmed    = $true
                    ips          = [object[]]@()
                    mac          = $null
                    macs         = [object[]]@()
                    macIpMap     = [pscustomobject]@{}
                    vendor       = $vStr
                    ports        = [object[]]@()
                    pingMs       = $null
                    room         = [string]$dev.room
                    notes        = ("Synced from IKEA DIRIGERA ({0})." -f $(if ($dev.deviceType) { $dev.deviceType } else { $proto }))
                    x            = [int]$slot.x
                    y            = [int]$slot.y
                    dirigeraId   = $devId
                    hubId        = $hubId
                    protocol     = $proto
                    dirigeraMeta = $metaObj
                    online       = $isReach
                    lastSeen     = $(if ($isReach) { $nowIso } elseif ($dev.lastSeen) { [string]$dev.lastSeen } else { $nowIso })
                }
                if ($null -ne $dev.batteryPct) {
                    $nodeHT["batteryPct"] = [int]$dev.batteryPct
                }
                $newNodeObj = [pscustomobject]$nodeHT
                $nodesList.Add($newNodeObj)
                $byDirigeraId[$devId] = $newNodeObj
                $byNodeId[$nid] = $newNodeObj

                $linksList.Add([pscustomobject][ordered]@{
                    id        = ("l-{0}" -f $nid)
                    from      = $hubId
                    to        = $nid
                    type      = $linkType
                    label     = $linkLabel
                    confirmed = $true
                })
                $added++
            }
        }

        foreach ($n in $nodesList) {
            if ($n.PSObject.Properties['dirigeraId'] -and -not [string]::IsNullOrWhiteSpace([string]$n.dirigeraId)) {
                $did = [string]$n.dirigeraId
                if (-not $activeIds.Contains($did)) {
                    $prevOn = if ($n.PSObject.Properties['online']) { $n.online } else { $null }
                    Set-ObjProp $n "online" $false
                    if ($prevOn -eq $true) {
                        $wentOffline.Add([pscustomobject]@{ id = [string]$n.id; label = [string]$n.label })
                    }
                }
            }
        }
    }

    Set-ObjProp $topo "nodes" ([object[]]@($nodesList.ToArray()))
    Set-ObjProp $topo "links" ([object[]]@($linksList.ToArray()))

    return [pscustomobject][ordered]@{
        hubNodeId        = $(if ($hubNode) { [string]$hubNode.id } else { $null })
        addedCount       = $added
        updatedCount     = $updated
        totalDevices     = [int]$snap.totalDevices
        reachableDevices = [int]$snap.reachableDevices
        lowBatteryCount  = [int]$snap.lowBatteryCount
    }
}

function Remove-DirigeraMapNodes($topo) {
    $removedIds = [System.Collections.Generic.HashSet[string]]::new()
    $keptNodes = [System.Collections.Generic.List[object]]::new()
    foreach ($n in @($topo.nodes)) {
        if ($n -and $n.PSObject.Properties['dirigeraId'] -and -not [string]::IsNullOrWhiteSpace([string]$n.dirigeraId) -and $n.id) {
            [void]$removedIds.Add([string]$n.id)
        } elseif ($n) {
            $keptNodes.Add($n)
        }
    }
    if ($removedIds.Count -eq 0) { return 0 }

    $keptLinks = [System.Collections.Generic.List[object]]::new()
    foreach ($lnk in @($topo.links)) {
        if (-not $lnk) { continue }
        $f = if ($lnk.PSObject.Properties['from']) { [string]$lnk.from } else { "" }
        $t = if ($lnk.PSObject.Properties['to']) { [string]$lnk.to } else { "" }
        if (-not ($removedIds.Contains($f) -or $removedIds.Contains($t))) {
            $keptLinks.Add($lnk)
        }
    }
    Set-ObjProp $topo "nodes" ([object[]]@($keptNodes.ToArray()))
    Set-ObjProp $topo "links" ([object[]]@($keptLinks.ToArray()))
    return $removedIds.Count
}

function Invoke-HuePair([string]$RawHost, $PortVal, [string]$AppName = "lanmap#server") {
    $cleanHost = Test-ValidDirigeraHost $RawHost
    if (-not $cleanHost) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Valid Philips Hue Bridge host / IP is required" }
    }
    $cleanPort = Parse-PortSafe $PortVal 443
    $scheme = if ($cleanPort -eq 80) { "http" } else { "https" }
    $url = "{0}://{1}:{2}/api" -f $scheme, $cleanHost, $cleanPort
    $body = (@{ devicetype = $AppName; generateclientkey = $true } | ConvertTo-Json -Compress)
    $resp = Invoke-DirigeraHttp -Url $url -Method "POST" -BodyText $body -ContentType "application/json" -TimeoutMs 6000
    if (-not $resp.ok -and $cleanPort -eq 443) {
        $resp = Invoke-DirigeraHttp -Url ("http://{0}:80/api" -f $cleanHost) -Method "POST" -BodyText $body -ContentType "application/json" -TimeoutMs 6000
        if ($resp.ok) { $cleanPort = 80 }
    }
    if (-not $resp.ok) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Philips Hue Bridge unreachable: $($resp.error)" }
    }
    try {
        $arr = $resp.body | ConvertFrom-Json
    } catch {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Invalid JSON response from Philips Hue Bridge" }
    }
    $first = if ($arr -is [System.Array] -and $arr.Count -gt 0) { $arr[0] } else { $arr }
    if ($first -and $first.PSObject.Properties['error'] -and $first.error) {
        $etype = $first.error.type
        if ($etype -eq 101) {
            return [pscustomobject]@{
                ok = $false; status = 400
                error = "Link button on top of the Philips Hue Bridge has not been pressed yet. Press the round Link button on top of the Hue Bridge, then click Pair within 30 seconds."
            }
        }
        return [pscustomobject]@{ ok = $false; status = 400; error = "Philips Hue pairing error ($etype): $($first.error.description)" }
    }
    if (-not ($first -and $first.PSObject.Properties['success'] -and $first.success.username)) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Philips Hue Bridge did not return an application key" }
    }
    return [pscustomobject]@{
        ok     = $true
        host   = $cleanHost
        port   = $cleanPort
        appKey = [string]$first.success.username
    }
}

function Get-HueClipResource([string]$BaseUrl, [string]$Resource, [string]$AppKey) {
    $resp = Invoke-DirigeraHttp -Url ("$BaseUrl/clip/v2/resource/$Resource") -Method "GET" -Headers @{ "hue-application-key" = $AppKey } -TimeoutMs 6000 -Token $AppKey
    if (-not $resp.ok) { return @() }
    try {
        $parsed = $resp.body | ConvertFrom-Json
        if ($parsed -and $parsed.PSObject.Properties['data'] -and $parsed.data) {
            return @($parsed.data)
        }
    } catch {}
    return @()
}

function Get-HueSnapshot([string]$HostOverride = "", $PortOverride = $null, [string]$KeyOverride = "") {
    $rt = Get-RuntimeSettings
    $rawHost = if (-not [string]::IsNullOrWhiteSpace($HostOverride)) { $HostOverride } else { [string]$rt.hue.host }
    $cleanHost = Test-ValidDirigeraHost $rawHost
    if (-not $cleanHost) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Valid Philips Hue Bridge host / IP is required" }
    }
    $cleanPort = if ($null -ne $PortOverride) { Parse-PortSafe $PortOverride 443 } else { [int]$rt.hue.port }
    $appKey = if (-not [string]::IsNullOrWhiteSpace($KeyOverride)) { $KeyOverride.Trim() } else { [string]$rt.hue.appKey }
    if ([string]::IsNullOrWhiteSpace($appKey)) {
        return [pscustomobject]@{ ok = $false; status = 400; error = "Philips Hue application key is required (pair the Bridge first)" }
    }
    $scheme = if ($cleanPort -eq 80) { "http" } else { "https" }
    $baseUrl = "{0}://{1}:{2}" -f $scheme, $cleanHost, $cleanPort

    $devResp = Invoke-DirigeraHttp -Url ("$baseUrl/clip/v2/resource/device") -Method "GET" -Headers @{ "hue-application-key" = $appKey } -TimeoutMs 6000 -Token $appKey
    if (-not $devResp.ok) {
        if ($devResp.statusCode -in @(401, 403)) {
            return [pscustomobject]@{ ok = $false; status = 400; error = "Philips Hue Bridge rejected the application key (HTTP $($devResp.statusCode)) — re-pair the Bridge" }
        }
        return [pscustomobject]@{ ok = $false; status = 400; error = "Philips Hue CLIP v2 error: $($devResp.error)" }
    }
    $rawDevices = @()
    try { $rawDevices = @((($devResp.body | ConvertFrom-Json).data)) } catch { $rawDevices = @() }
    $rawConn = Get-HueClipResource $baseUrl "zigbee_connectivity" $appKey
    $rawPower = Get-HueClipResource $baseUrl "device_power" $appKey
    $rawLights = Get-HueClipResource $baseUrl "light" $appKey
    $rawRooms = Get-HueClipResource $baseUrl "room" $appKey

    $connByOwner = @{}
    foreach ($c in $rawConn) { if ($c.owner -and $c.owner.rid) { $connByOwner[[string]$c.owner.rid] = $c } }
    $pwrByOwner = @{}
    foreach ($p in $rawPower) { if ($p.owner -and $p.owner.rid) { $pwrByOwner[[string]$p.owner.rid] = $p } }
    $lightByOwner = @{}
    foreach ($lt in $rawLights) { if ($lt.owner -and $lt.owner.rid) { $lightByOwner[[string]$lt.owner.rid] = $lt } }
    $roomByRid = @{}
    foreach ($rm in $rawRooms) {
        $rmName = if ($rm.metadata -and $rm.metadata.name) { [string]$rm.metadata.name } else { "" }
        if ($rmName -and $rm.children) {
            foreach ($ch in $rm.children) { if ($ch.rid) { $roomByRid[[string]$ch.rid] = $rmName } }
        }
    }

    $hubInfo = [pscustomobject]@{ id = $cleanHost; name = "Philips Hue Bridge"; model = "Hue Bridge"; manufacturer = "Signify Netherlands B.V."; firmwareVersion = ""; isConnected = $true }
    $devices = [System.Collections.Generic.List[object]]::new()
    $reachCount = 0
    $lowBattCount = 0

    foreach ($item in $rawDevices) {
        $devId = [string]$item.id
        if (-not $devId) { continue }
        $meta = $item.metadata
        $prod = $item.product_data
        $arch = if ($prod -and $prod.product_archetype) { ([string]$prod.product_archetype).ToLower() } else { "" }
        $rtypes = @($item.services | ForEach-Object { ([string]$_.rtype).ToLower() })
        if ($arch -like "*bridge*" -or ($rtypes -contains "bridge_v2")) {
            $hubInfo.name = if ($meta -and $meta.name) { [string]$meta.name } else { "Philips Hue Bridge" }
            if ($prod -and $prod.product_name) { $hubInfo.model = [string]$prod.product_name }
            if ($prod -and $prod.software_version) { $hubInfo.firmwareVersion = [string]$prod.software_version }
            continue
        }
        $devType = if ($arch -like "*plug*") { "outlet" } elseif ($rtypes -contains "motion") { "motionSensor" } elseif ($rtypes -contains "button" -or $arch -like "*switch*" -or $arch -like "*dimmer*") { "controller" } else { "light" }
        $conn = $connByOwner[$devId]
        $reachable = $true
        $macAddr = ""
        if ($conn) {
            if ($conn.status) { $reachable = ([string]$conn.status).ToLower() -eq "connected" }
            if ($conn.mac_address) { $macAddr = ([string]$conn.mac_address).ToUpper() }
        }
        if ($reachable) { $reachCount++ }
        $pwr = $pwrByOwner[$devId]
        $batt = $null
        if ($pwr -and $pwr.power_state -and $null -ne $pwr.power_state.battery_level) {
            $batt = [int]$pwr.power_state.battery_level
            if ($batt -le 20) { $lowBattCount++ }
        }
        $lt = $lightByOwner[$devId]
        $sum = if ($lt) {
            $isOn = [bool]($lt.on -and $lt.on.on)
            if ($isOn -and $lt.dimming -and $null -ne $lt.dimming.brightness) { "On ($([int]$lt.dimming.brightness)%)" } elseif ($isOn) { "On" } else { "Off" }
        } elseif ($reachable) { "Connected" } else { "Unreachable" }
        $roomName = if ($roomByRid.ContainsKey($devId)) { $roomByRid[$devId] } else { "" }

        $devices.Add([pscustomobject]@{
            id              = $devId
            name            = if ($meta -and $meta.name) { [string]$meta.name } else { "Hue Device" }
            type            = $devType
            deviceType      = if ($prod -and $prod.product_name) { [string]$prod.product_name } else { $devType }
            model           = if ($prod -and $prod.model_id) { [string]$prod.model_id } else { "" }
            manufacturer    = if ($prod -and $prod.manufacturer_name) { [string]$prod.manufacturer_name } else { "Signify Netherlands B.V." }
            firmwareVersion = if ($prod -and $prod.software_version) { [string]$prod.software_version } else { "" }
            room            = $roomName
            reachable       = $reachable
            batteryPct      = $batt
            stateSummary    = $sum
            protocol        = "zigbee"
            mac             = $macAddr
        })
    }

    return [pscustomobject]@{
        ok               = $true
        host             = $cleanHost
        port             = $cleanPort
        hub              = $hubInfo
        devices          = @($devices.ToArray())
        totalDevices     = $devices.Count
        reachableDevices = $reachCount
        lowBatteryCount  = $lowBattCount
    }
}

function Apply-HueSnapshot($topo, $snap, [string]$nowIso, [string]$host = "", [bool]$syncToMap = $true) {
    $nodesList = [System.Collections.Generic.List[object]]::new()
    foreach ($n in @($topo.nodes)) { if ($n) { $nodesList.Add($n) } }
    $linksList = [System.Collections.Generic.List[object]]::new()
    foreach ($l in @($topo.links)) { if ($l) { $linksList.Add($l) } }

    $hubNode = $null
    foreach ($n in $nodesList) {
        if ($n.PSObject.Properties['hue'] -and $n.hue) { $hubNode = $n; break }
    }
    if (-not $hubNode -and $host) {
        foreach ($n in $nodesList) {
            if ($n.ips -and ($n.ips -contains $host)) { $hubNode = $n; break }
        }
    }
    if (-not $hubNode -and ($syncToMap -or $host)) {
        $hubNode = [pscustomobject]@{
            id = "smarthome-hue-bridge"; label = $snap.hub.name; category = "smarthome"; discovered = $false; confirmed = $true
            ips = $(if ($host) { @($host) } else { @() }); mac = $null; macs = @(); macIpMap = [pscustomobject]@{}
            vendor = "Signify Netherlands B.V."; ports = @([int]$snap.port); pingMs = $null; room = ""
            notes = "Philips Hue Bridge (synced via CLIP API v2)."; x = 980; y = 660; online = $true; lastSeen = $nowIso
        }
        $nodesList.Add($hubNode)
    }

    if ($hubNode) {
        Set-ObjProp $hubNode "hue" ([pscustomobject]@{
            host             = $host
            hubName          = $snap.hub.name
            model            = $snap.hub.model
            firmwareVersion  = $snap.hub.firmwareVersion
            syncedAt         = $nowIso
            totalDevices     = $snap.totalDevices
            reachableDevices = $snap.reachableDevices
            lowBatteryCount  = $snap.lowBatteryCount
            devices          = $snap.devices
        })
    }

    $added = 0; $updated = 0
    if ($syncToMap -and $hubNode) {
        $hubId = [string]$hubNode.id
        $hubX = if ($null -ne $hubNode.x) { [double]$hubNode.x } else { 980 }
        $hubY = if ($null -ne $hubNode.y) { [double]$hubNode.y } else { 660 }
        $byHueId = @{}; $byNodeId = @{}
        foreach ($n in $nodesList) {
            if ($n.id) { $byNodeId[[string]$n.id] = $n }
            if ($n.PSObject.Properties['hueId'] -and $n.hueId) { $byHueId[[string]$n.hueId] = $n }
        }
        $slotIdx = 0
        foreach ($dev in @($snap.devices)) {
            $did = [string]$dev.id
            if (-not $did) { continue }
            $slug = ($did -replace '[^A-Za-z0-9_-]', '')
            if ($slug.Length -gt 24) { $slug = $slug.Substring(0, 24) }
            $nid = "hue-$slug"
            $ex = if ($byHueId.ContainsKey($did)) { $byHueId[$did] } elseif ($byNodeId.ContainsKey($nid)) { $byNodeId[$nid] } else { $null }
            $metaObj = [pscustomobject]@{
                type = $dev.type; deviceType = $dev.deviceType; model = $dev.model
                firmwareVersion = $dev.firmwareVersion; stateSummary = $dev.stateSummary; mac = $dev.mac
            }
            if ($ex) {
                Set-ObjProp $ex "hueId" $did
                Set-ObjProp $ex "hubId" $hubId
                Set-ObjProp $ex "protocol" "zigbee"
                Set-ObjProp $ex "online" ([bool]$dev.reachable)
                if ($dev.reachable) { Set-ObjProp $ex "lastSeen" $nowIso }
                if ($null -ne $dev.batteryPct) { Set-ObjProp $ex "batteryPct" ([int]$dev.batteryPct) }
                Set-ObjProp $ex "hueMeta" $metaObj
                $updated++
            } else {
                $px = [int][Math]::Round($hubX - 210 + ($slotIdx % 4) * 140)
                $py = [int][Math]::Round($hubY + 130 + [Math]::Floor($slotIdx / 4) * 95)
                $slotIdx++
                $newN = [pscustomobject]@{
                    id = $nid; label = $dev.name; category = "iot"; discovered = $false; confirmed = $true
                    ips = @(); mac = $null; macs = @(); macIpMap = [pscustomobject]@{}
                    vendor = $(if ($dev.model) { $dev.model } else { "Philips Hue" }); ports = @(); pingMs = $null
                    room = $dev.room; notes = "Synced from Philips Hue Bridge."; x = $px; y = $py
                    hueId = $did; hubId = $hubId; protocol = "zigbee"; hueMeta = $metaObj
                    online = ([bool]$dev.reachable); lastSeen = $nowIso
                }
                if ($null -ne $dev.batteryPct) { Set-ObjProp $newN "batteryPct" ([int]$dev.batteryPct) }
                $nodesList.Add($newN)
                $linksList.Add([pscustomobject]@{ id = "l-$nid"; from = $hubId; to = $nid; type = "zigbee"; label = "Zigbee"; confirmed = $true })
                $added++
            }
        }
    }
    Set-ObjProp $topo "nodes" ([object[]]@($nodesList.ToArray()))
    Set-ObjProp $topo "links" ([object[]]@($linksList.ToArray()))
    return [pscustomobject]@{
        addedCount = $added; updatedCount = $updated
        totalDevices = $snap.totalDevices; reachableDevices = $snap.reachableDevices; lowBatteryCount = $snap.lowBatteryCount
    }
}

function Remove-HueMapNodes($topo) {
    $removedIds = [System.Collections.Generic.HashSet[string]]::new()
    $keptNodes = [System.Collections.Generic.List[object]]::new()
    foreach ($n in @($topo.nodes)) {
        if ($n -and $n.PSObject.Properties['hueId'] -and -not [string]::IsNullOrWhiteSpace([string]$n.hueId) -and $n.id) {
            [void]$removedIds.Add([string]$n.id)
        } elseif ($n) {
            $keptNodes.Add($n)
        }
    }
    if ($removedIds.Count -eq 0) { return 0 }
    $keptLinks = [System.Collections.Generic.List[object]]::new()
    foreach ($lnk in @($topo.links)) {
        if (-not $lnk) { continue }
        $f = if ($lnk.PSObject.Properties['from']) { [string]$lnk.from } else { "" }
        $t = if ($lnk.PSObject.Properties['to']) { [string]$lnk.to } else { "" }
        if (-not ($removedIds.Contains($f) -or $removedIds.Contains($t))) { $keptLinks.Add($lnk) }
    }
    Set-ObjProp $topo "nodes" ([object[]]@($keptNodes.ToArray()))
    Set-ObjProp $topo "links" ([object[]]@($keptLinks.ToArray()))
    return $removedIds.Count
}

$listener = [System.Net.HttpListener]::new()
$listener.Prefixes.Add("http://127.0.0.1:$Port/")
$listener.Prefixes.Add("http://localhost:$Port/")
$listener.Start()

Write-Host "LAN Map Server running at http://localhost:$Port/" -ForegroundColor Green
Write-Host "  Quick-scan API : POST http://127.0.0.1:$Port/api/quick-scan" -ForegroundColor Cyan
Write-Host "  Press Ctrl+C to stop." -ForegroundColor Gray

function Send-Response($response, [int]$statusCode, [string]$contentType, [byte[]]$bytes) {
    $response.StatusCode = $statusCode
    $response.ContentType = $contentType
    $response.Headers["Cache-Control"] = "no-store"
    # No CORS / Private-Network-Access headers: the UI is same-origin, and the old
    # "Allow-Origin: *" + "Allow-Private-Network: true" let any website drive this server.
    $response.ContentLength64 = $bytes.Length
    $response.OutputStream.Write($bytes, 0, $bytes.Length)
    $response.OutputStream.Close()
}

function Send-JsonResponse($response, [int]$statusCode, $payload, [int]$depth = 10) {
    $json = if ($payload -is [string]) { $payload } else { $payload | ConvertTo-Json -Depth $depth -Compress }
    Send-Response $response $statusCode "application/json; charset=utf-8" ([System.Text.Encoding]::UTF8.GetBytes($json))
}

$mimeTypes = @{
    ".html" = "text/html; charset=utf-8"
    ".js"   = "application/javascript; charset=utf-8"
    ".json" = "application/json; charset=utf-8"
    ".css"  = "text/css; charset=utf-8"
    ".svg"  = "image/svg+xml"
    ".png"  = "image/png"
    ".jpg"  = "image/jpeg"
    ".jpeg" = "image/jpeg"
    ".webp" = "image/webp"
    ".ico"  = "image/x-icon"
}

$adminPostRoutes = @(
    "/api/save-topology",
    "/api/settings",
    "/api/wol",
    "/api/backups",
    "/api/backups/restore",
    "/api/import-bundle",
    "/api/images",
    "/api/images/delete",
    "/api/alerts/test",
    "/api/mac-cache/clear",
    "/api/dirigera/pair/start",
    "/api/dirigera/pair/complete",
    "/api/dirigera/test",
    "/api/dirigera/sync",
    "/api/dirigera/clear-nodes",
    "/api/ha/test",
    "/api/ha/sync",
    "/api/ha/clear-nodes",
    "/api/ha/mdns-discover"
)

try {
    while ($listener.IsListening) {
        $ctx = $listener.GetContext()
        $req = $ctx.Request
        $res = $ctx.Response
        $path = $req.Url.AbsolutePath

        try {
            if ($req.HttpMethod -eq "OPTIONS") {
                Send-Response $res 204 "text/plain" ([byte[]]@())
                continue
            }

            # DNS-rebinding guard: only answer requests addressed to loopback names.
            $hostHdr = ([string]$req.Headers["Host"]).ToLowerInvariant() -replace ':\d+$', ''
            if ($hostHdr -notin @("127.0.0.1", "localhost", "[::1]")) {
                Send-JsonResponse $res 421 '{"ok":false,"error":"Misdirected request"}'
                continue
            }

            # Cross-site POST guard: a browser always sends Origin on cross-origin POSTs.
            $originHdr = [string]$req.Headers["Origin"]
            if ($req.HttpMethod -eq "POST" -and $originHdr -and
                $originHdr -notmatch "^http://(127\.0\.0\.1|localhost|\[::1\]):$Port$") {
                Send-JsonResponse $res 403 '{"ok":false,"error":"Cross-origin request refused"}'
                continue
            }

            # Every state-changing POST needs the PIN once one is set (v5.8.9 protected only
            # 19 of them; /api/cloud-backup, for one, uploaded settings.json without it).
            $openPostRoutes = @("/api/auth/unlock", "/api/auth/lock", "/api/auth/status")
            if ($req.HttpMethod -eq "POST" -and ($path -notin $openPostRoutes)) {
                $rtAuth = Get-RuntimeSettings
                if (-not [string]::IsNullOrEmpty($rtAuth.security.pinHash)) {
                    $reqTok = Get-RequestToken $req
                    if (-not (Test-AuthTokenValid $reqTok)) {
                        Send-JsonResponse $res 401 '{"ok":false,"locked":true,"error":"Admin PIN required"}'
                        continue
                    }
                }
            }

            if ($path -eq "/api/ping") {
                $s = Get-SanitizedSettings
                $pingObj = [pscustomobject][ordered]@{
                    ok                 = $true
                    service            = "lanmap"
                    platform           = "windows"
                    capabilities       = @("quick-scan", "save-topology", "wol", "new-devices", "settings", "history", "backups", "service-check", "alerts", "mac-lookup", "diagnostics", "wan-latency", "node-metrics", "images", "auth", "dirigera")
                    asusConfigured     = $s.asus.configured
                    dirigeraConfigured = $s.dirigera.configured
                    newMacCount        = @($script:lastNewMacs).Count
                }
                Send-JsonResponse $res 200 $pingObj 5
                continue
            }

            if ($path -eq "/api/auth/status" -and $req.HttpMethod -eq "GET") {
                $rt = Get-RuntimeSettings
                $pinEnabled = (-not [string]::IsNullOrEmpty($rt.security.pinHash))
                $tok = Get-RequestToken $req
                $unlocked = if (-not $pinEnabled) { $true } else { Test-AuthTokenValid $tok }
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                    ok              = $true
                    pinEnabled      = $pinEnabled
                    readOnlyDefault = [bool]$rt.security.readOnlyDefault
                    unlocked        = $unlocked
                }) 4
                continue
            }

            if ($path -eq "/api/auth/unlock" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if ($bodyText) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                $pinVal = if ($payload -and $payload.PSObject.Properties['pin'] -and $null -ne $payload.pin) { [string]$payload.pin } else { "" }
                $rt = Get-RuntimeSettings
                $pinEnabled = (-not [string]::IsNullOrEmpty($rt.security.pinHash))
                if (-not $pinEnabled) {
                    $tok = New-AuthToken
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; token = $tok; expiresInSec = 86400 }) 4
                    continue
                }
                if ([string]::IsNullOrEmpty($pinVal) -or -not (Test-AdminPin $pinVal $rt.security)) {
                    Send-JsonResponse $res 401 '{"ok":false,"error":"Invalid PIN"}'
                    continue
                }
                $tok = New-AuthToken
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; token = $tok; expiresInSec = 86400 }) 4
                continue
            }

            if ($path -eq "/api/auth/lock" -and $req.HttpMethod -eq "POST") {
                $tok = Get-RequestToken $req
                if (-not [string]::IsNullOrEmpty($tok) -and $script:authTokens.ContainsKey($tok)) {
                    $script:authTokens.Remove($tok)
                }
                Send-JsonResponse $res 200 '{"ok":true}'
                continue
            }

            if ($path -eq "/api/auth/set-pin" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if ($bodyText) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                if (-not $payload) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid JSON payload"}'
                    continue
                }
                $rt = Get-RuntimeSettings
                $pinEnabled = (-not [string]::IsNullOrEmpty($rt.security.pinHash))
                if ($pinEnabled) {
                    $tok = Get-RequestToken $req
                    $tokValid = Test-AuthTokenValid $tok
                    $curPin = if ($payload.PSObject.Properties['currentPin'] -and $null -ne $payload.currentPin) { [string]$payload.currentPin } else { "" }
                    $curPinValid = (-not [string]::IsNullOrEmpty($curPin)) -and (Test-AdminPin $curPin $rt.security)
                    if (-not $tokValid -and -not $curPinValid) {
                        Send-JsonResponse $res 401 '{"ok":false,"locked":true,"error":"Valid current PIN or session token required"}'
                        continue
                    }
                }

                $clearPin = ($payload.PSObject.Properties['clearPin'] -and [bool]$payload.clearPin)
                if ($clearPin) {
                    $rt.security.pinHash = ""
                    $rt.security.pinSalt = ""
                    Save-RuntimeSettings $rt
                    $script:authTokens.Clear()
                    Write-Host ("[{0}] Cleared Admin PIN" -f (Get-Date -Format "HH:mm:ss")) -ForegroundColor Cyan
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; pinEnabled = $false; token = $null }) 4
                    continue
                }

                $newPin = if ($payload.PSObject.Properties['newPin'] -and $null -ne $payload.newPin) { [string]$payload.newPin } else { "" }
                if ($newPin.Length -lt 4 -or $newPin.Length -gt 128) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"PIN must be 4-128 characters"}'
                    continue
                }
                $rec = New-PinHashRecord $newPin
                $rt.security.pinSalt = $rec.pinSalt
                $rt.security.pinHash = $rec.pinHash
                Save-RuntimeSettings $rt
                $script:authTokens.Clear()
                $freshTok = New-AuthToken
                Write-Host ("[{0}] Updated Admin PIN" -f (Get-Date -Format "HH:mm:ss")) -ForegroundColor Cyan
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; pinEnabled = $true; token = $freshTok }) 4
                continue
            }

            if ($path -eq "/api/settings" -and $req.HttpMethod -eq "GET") {
                Send-JsonResponse $res 200 (Get-SanitizedSettings) 6
                continue
            }

            if ($path -eq "/api/settings" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if ($bodyText) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                if (-not $payload) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid settings JSON"}'
                    continue
                }
                $cur = Get-RuntimeSettings
                $ca = $cur.asus
                $cal = $cur.alerts
                $cml = $cur.maclookup
                $cig = $cur.integrations
                $csc = $cur.security
                $cdg = $cur.dirigera

                $newHost = $ca.host
                $newHttps = $ca.https
                $newPort = $ca.port
                $newVerify = $ca.verifySsl
                $newUser = $ca.user
                $newPass = $ca.password
                $newRoam = $ca.autoRoam
                $newScan = $cur.scanIntervalSeconds
                $newLivePoll = $cur.livePollSeconds
                $newAutoBackup = $cur.autoBackupHours
                $newWanMon = $cur.wanMonitorEnabled

                $newAlertEnabled = $cal.enabled
                $newAlertProvider = $cal.provider
                $newAlertWebhook = $cal.webhookUrl
                $newAlertChatId = $cal.telegramChatId
                $newAlertToken = $cal.authToken
                $newAlertNewMac = $cal.onNewMac
                $newAlertCrit = $cal.onCriticalOffline
                $newAlertWan = $cal.onWanDown
                $newAlertRoam = $cal.onRoam
                $newAlertSvc = $cal.onServiceDown
                $newAlertCooldown = $cal.cooldownMinutes

                $newMacEnabled = $cml.enabled
                $newMacAutoEnrich = $cml.autoEnrich
                $newMacCacheTtlDays = $cml.cacheTtlDays
                $newMacApiKey = $cml.apiKey

                $newPrusaHost = $cig.prusaHost
                $newPrusaKey = $cig.prusaApiKey
                $newTruenasHost = $cig.truenasHost
                $newTruenasKey = $cig.truenasApiKey

                $newReadOnlyDefault = $csc.readOnlyDefault

                $newDirigeraEnabled = $cdg.enabled
                $newDirigeraHost = $cdg.host
                $newDirigeraPort = $cdg.port
                $newDirigeraToken = $cdg.token
                $newDirigeraSyncToMap = $cdg.syncToMap
                $newDirigeraAutoScan = $cdg.autoSyncOnScan

                $chu = $curSet.hue
                $newHueEnabled = $chu.enabled
                $newHueHost = $chu.host
                $newHuePort = $chu.port
                $newHueAppKey = $chu.appKey
                $newHueSyncToMap = $chu.syncToMap
                $newHueAutoScan = $chu.autoSyncOnScan

                $cha = $curSet.homeAssistant
                $newHaEnabled = $cha.enabled
                $newHaHost = $cha.host
                $newHaPort = $cha.port
                $newHaHttps = $cha.https
                $newHaToken = $cha.token
                $newHaSyncToMap = $cha.syncToMap
                $newHaAutoScan = $cha.autoSyncOnScan

                if ($payload.PSObject.Properties['asus'] -and $payload.asus) {
                    $inc = $payload.asus
                    if ($inc.PSObject.Properties['host'] -and $null -ne $inc.host) { $newHost = ([string]$inc.host).Trim() }
                    if ($inc.PSObject.Properties['https'] -and $null -ne $inc.https) { $newHttps = [bool]$inc.https }
                    $defP = if ($newHttps) { 8443 } else { 80 }
                    if ($inc.PSObject.Properties['port']) { $newPort = Parse-PortSafe $inc.port $defP }
                    if ($inc.PSObject.Properties['verifySsl'] -and $null -ne $inc.verifySsl) { $newVerify = [bool]$inc.verifySsl }
                    if ($inc.PSObject.Properties['user'] -and ([string]$inc.user).Trim()) { $newUser = ([string]$inc.user).Trim() }
                    if ($inc.PSObject.Properties['autoRoam'] -and $null -ne $inc.autoRoam) { $newRoam = [bool]$inc.autoRoam }
                    if ($inc.PSObject.Properties['clearPassword'] -and [bool]$inc.clearPassword) {
                        $newPass = ""
                    } elseif ($inc.PSObject.Properties['password'] -and $null -ne $inc.password -and -not [string]::IsNullOrEmpty([string]$inc.password)) {
                        $newPass = [string]$inc.password
                    }
                }
                if ($payload.PSObject.Properties['scanIntervalSeconds'] -and $null -ne $payload.scanIntervalSeconds) {
                    $newScan = Clamp-Int $payload.scanIntervalSeconds 0 86400 $newScan
                }
                if ($payload.PSObject.Properties['livePollSeconds'] -and $null -ne $payload.livePollSeconds) {
                    $newLivePoll = Clamp-Int $payload.livePollSeconds 2 30 $newLivePoll
                }
                if ($payload.PSObject.Properties['autoBackupHours'] -and $null -ne $payload.autoBackupHours) {
                    $newAutoBackup = Parse-AutoBackupHours $payload.autoBackupHours $newAutoBackup
                }
                if ($payload.PSObject.Properties['wanMonitorEnabled'] -and $null -ne $payload.wanMonitorEnabled) {
                    $newWanMon = [bool]$payload.wanMonitorEnabled
                }
                if ($payload.PSObject.Properties['alerts'] -and $payload.alerts) {
                    $ai = $payload.alerts
                    if ($ai.PSObject.Properties['enabled'] -and $null -ne $ai.enabled) { $newAlertEnabled = [bool]$ai.enabled }
                    if ($ai.PSObject.Properties['provider'] -and $null -ne $ai.provider) {
                        $pNorm = ([string]$ai.provider).Trim().ToLowerInvariant()
                        if ($pNorm -ne "") {
                            if ($pNorm -notin $script:validAlertProviders) {
                                Send-JsonResponse $res 400 ([pscustomobject][ordered]@{ ok = $false; error = "Invalid alert provider: $pNorm" })
                                continue
                            }
                            $newAlertProvider = $pNorm
                        }
                    }
                    if ($ai.PSObject.Properties['clearWebhookUrl'] -and [bool]$ai.clearWebhookUrl) {
                        $newAlertWebhook = ""
                    } elseif ($ai.PSObject.Properties['webhookUrl'] -and $null -ne $ai.webhookUrl -and -not [string]::IsNullOrWhiteSpace([string]$ai.webhookUrl)) {
                        $newAlertWebhook = ([string]$ai.webhookUrl).Trim()
                    }
                    if ($ai.PSObject.Properties['telegramChatId'] -and $null -ne $ai.telegramChatId) {
                        $newAlertChatId = ([string]$ai.telegramChatId).Trim()
                    }
                    if ($ai.PSObject.Properties['clearAuthToken'] -and [bool]$ai.clearAuthToken) {
                        $newAlertToken = ""
                    } elseif ($ai.PSObject.Properties['authToken'] -and $null -ne $ai.authToken -and -not [string]::IsNullOrWhiteSpace([string]$ai.authToken)) {
                        $newAlertToken = ([string]$ai.authToken).Trim()
                    }
                    if ($ai.PSObject.Properties['onNewMac'] -and $null -ne $ai.onNewMac) { $newAlertNewMac = [bool]$ai.onNewMac }
                    if ($ai.PSObject.Properties['onCriticalOffline'] -and $null -ne $ai.onCriticalOffline) { $newAlertCrit = [bool]$ai.onCriticalOffline }
                    if ($ai.PSObject.Properties['onWanDown'] -and $null -ne $ai.onWanDown) { $newAlertWan = [bool]$ai.onWanDown }
                    if ($ai.PSObject.Properties['onRoam'] -and $null -ne $ai.onRoam) { $newAlertRoam = [bool]$ai.onRoam }
                    if ($ai.PSObject.Properties['onServiceDown'] -and $null -ne $ai.onServiceDown) { $newAlertSvc = [bool]$ai.onServiceDown }
                    if ($ai.PSObject.Properties['cooldownMinutes'] -and $null -ne $ai.cooldownMinutes) {
                        $newAlertCooldown = Clamp-Int $ai.cooldownMinutes 0 1440 $newAlertCooldown
                    }
                }
                if ($payload.PSObject.Properties['maclookup'] -and $payload.maclookup) {
                    $mi = $payload.maclookup
                    if ($mi.PSObject.Properties['enabled'] -and $null -ne $mi.enabled) { $newMacEnabled = [bool]$mi.enabled }
                    if ($mi.PSObject.Properties['autoEnrich'] -and $null -ne $mi.autoEnrich) { $newMacAutoEnrich = [bool]$mi.autoEnrich }
                    if ($mi.PSObject.Properties['cacheTtlDays'] -and $null -ne $mi.cacheTtlDays) {
                        $newMacCacheTtlDays = Clamp-Int $mi.cacheTtlDays 1 365 $newMacCacheTtlDays
                    }
                    if ($mi.PSObject.Properties['clearApiKey'] -and [bool]$mi.clearApiKey) {
                        $newMacApiKey = ""
                    } elseif ($mi.PSObject.Properties['apiKey'] -and $null -ne $mi.apiKey -and -not [string]::IsNullOrWhiteSpace([string]$mi.apiKey)) {
                        $newMacApiKey = ([string]$mi.apiKey).Trim()
                    }
                }
                if ($payload.PSObject.Properties['integrations'] -and $payload.integrations) {
                    $ii = $payload.integrations
                    if ($ii.PSObject.Properties['prusaHost'] -and $null -ne $ii.prusaHost) { $newPrusaHost = ([string]$ii.prusaHost).Trim() }
                    if ($ii.PSObject.Properties['clearPrusaApiKey'] -and [bool]$ii.clearPrusaApiKey) {
                        $newPrusaKey = ""
                    } elseif ($ii.PSObject.Properties['prusaApiKey'] -and $null -ne $ii.prusaApiKey -and -not [string]::IsNullOrWhiteSpace([string]$ii.prusaApiKey)) {
                        $newPrusaKey = ([string]$ii.prusaApiKey).Trim()
                    }
                    if ($ii.PSObject.Properties['truenasHost'] -and $null -ne $ii.truenasHost) { $newTruenasHost = ([string]$ii.truenasHost).Trim() }
                    if ($ii.PSObject.Properties['clearTruenasApiKey'] -and [bool]$ii.clearTruenasApiKey) {
                        $newTruenasKey = ""
                    } elseif ($ii.PSObject.Properties['truenasApiKey'] -and $null -ne $ii.truenasApiKey -and -not [string]::IsNullOrWhiteSpace([string]$ii.truenasApiKey)) {
                        $newTruenasKey = ([string]$ii.truenasApiKey).Trim()
                    }
                }
                if ($payload.PSObject.Properties['security'] -and $payload.security) {
                    $si = $payload.security
                    if ($si.PSObject.Properties['readOnlyDefault'] -and $null -ne $si.readOnlyDefault) {
                        $newReadOnlyDefault = [bool]$si.readOnlyDefault
                    }
                }
                if ($payload.PSObject.Properties['dirigera'] -and $payload.dirigera) {
                    $di = $payload.dirigera
                    if ($di.PSObject.Properties['enabled'] -and $null -ne $di.enabled) { $newDirigeraEnabled = [bool]$di.enabled }
                    if ($di.PSObject.Properties['host']) {
                        $rawDh = if ($null -ne $di.host) { ([string]$di.host).Trim() } else { "" }
                        if ([string]::IsNullOrWhiteSpace($rawDh)) {
                            $newDirigeraHost = ""
                        } else {
                            $valDh = Test-ValidDirigeraHost $rawDh
                            if (-not $valDh) {
                                Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid DIRIGERA host / IP"}'
                                continue
                            }
                            $newDirigeraHost = $valDh
                        }
                    }
                    if ($di.PSObject.Properties['port']) { $newDirigeraPort = Parse-PortSafe $di.port 8443 }
                    if ($di.PSObject.Properties['syncToMap'] -and $null -ne $di.syncToMap) { $newDirigeraSyncToMap = [bool]$di.syncToMap }
                    if ($di.PSObject.Properties['autoSyncOnScan'] -and $null -ne $di.autoSyncOnScan) { $newDirigeraAutoScan = [bool]$di.autoSyncOnScan }
                    if ($di.PSObject.Properties['clearToken'] -and [bool]$di.clearToken) {
                        $newDirigeraToken = ""
                    } elseif ($di.PSObject.Properties['token'] -and $null -ne $di.token -and -not [string]::IsNullOrWhiteSpace([string]$di.token)) {
                        $newDirigeraToken = ([string]$di.token).Trim()
                    }
                    $script:lastDirigeraStatus['lastError'] = $null
                }
                if ($payload.PSObject.Properties['hue'] -and $payload.hue) {
                    $huIn = $payload.hue
                    if ($huIn.PSObject.Properties['enabled'] -and $null -ne $huIn.enabled) { $newHueEnabled = [bool]$huIn.enabled }
                    if ($huIn.PSObject.Properties['host']) {
                        $rawHh = if ($null -ne $huIn.host) { ([string]$huIn.host).Trim() } else { "" }
                        if ([string]::IsNullOrWhiteSpace($rawHh)) {
                            $newHueHost = ""
                        } else {
                            $valHh = Test-ValidDirigeraHost $rawHh
                            if (-not $valHh) {
                                Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid Philips Hue host / IP"}'
                                continue
                            }
                            $newHueHost = $valHh
                        }
                    }
                    if ($huIn.PSObject.Properties['port']) { $newHuePort = Parse-PortSafe $huIn.port 443 }
                    if ($huIn.PSObject.Properties['syncToMap'] -and $null -ne $huIn.syncToMap) { $newHueSyncToMap = [bool]$huIn.syncToMap }
                    if ($huIn.PSObject.Properties['autoSyncOnScan'] -and $null -ne $huIn.autoSyncOnScan) { $newHueAutoScan = [bool]$huIn.autoSyncOnScan }
                    if ($huIn.PSObject.Properties['clearAppKey'] -and [bool]$huIn.clearAppKey) {
                        $newHueAppKey = ""
                    } elseif ($huIn.PSObject.Properties['appKey'] -and $null -ne $huIn.appKey -and -not [string]::IsNullOrWhiteSpace([string]$huIn.appKey)) {
                        $newHueAppKey = ([string]$huIn.appKey).Trim()
                    }
                    $script:lastHueStatus['lastError'] = $null
                }
                if ($payload.PSObject.Properties['homeAssistant'] -and $payload.homeAssistant) {
                    $haIn = $payload.homeAssistant
                    if ($haIn.PSObject.Properties['enabled'] -and $null -ne $haIn.enabled) { $newHaEnabled = [bool]$haIn.enabled }
                    if ($haIn.PSObject.Properties['host']) { $newHaHost = if ($null -ne $haIn.host) { ([string]$haIn.host).Trim() } else { "" } }
                    if ($haIn.PSObject.Properties['port']) { $newHaPort = Parse-PortSafe $haIn.port 8123 }
                    if ($haIn.PSObject.Properties['https'] -and $null -ne $haIn.https) { $newHaHttps = [bool]$haIn.https }
                    if ($haIn.PSObject.Properties['syncToMap'] -and $null -ne $haIn.syncToMap) { $newHaSyncToMap = [bool]$haIn.syncToMap }
                    if ($haIn.PSObject.Properties['autoSyncOnScan'] -and $null -ne $haIn.autoSyncOnScan) { $newHaAutoScan = [bool]$haIn.autoSyncOnScan }
                    if ($haIn.PSObject.Properties['clearToken'] -and [bool]$haIn.clearToken) {
                        $newHaToken = ""
                    } elseif ($haIn.PSObject.Properties['token'] -and $null -ne $haIn.token -and -not [string]::IsNullOrWhiteSpace([string]$haIn.token)) {
                        $newHaToken = ([string]$haIn.token).Trim()
                    }
                    $script:lastHaStatus['lastError'] = $null
                }

                $toSave = [pscustomobject][ordered]@{
                    asus = [pscustomobject][ordered]@{
                        host      = $newHost
                        port      = $newPort
                        https     = $newHttps
                        verifySsl = $newVerify
                        user      = $newUser
                        password  = $newPass
                        autoRoam  = $newRoam
                    }
                    scanIntervalSeconds = $newScan
                    livePollSeconds     = $newLivePoll
                    autoBackupHours     = $newAutoBackup
                    wanMonitorEnabled   = $newWanMon
                    alerts = [pscustomobject][ordered]@{
                        enabled           = $newAlertEnabled
                        provider          = $newAlertProvider
                        webhookUrl        = $newAlertWebhook
                        telegramChatId    = $newAlertChatId
                        authToken         = $newAlertToken
                        onNewMac          = $newAlertNewMac
                        onCriticalOffline = $newAlertCrit
                        onWanDown         = $newAlertWan
                        onRoam            = $newAlertRoam
                        onServiceDown     = $newAlertSvc
                        cooldownMinutes   = $newAlertCooldown
                    }
                    maclookup = [pscustomobject][ordered]@{
                        enabled      = $newMacEnabled
                        autoEnrich   = $newMacAutoEnrich
                        cacheTtlDays = $newMacCacheTtlDays
                        apiKey       = $newMacApiKey
                    }
                    integrations = [pscustomobject][ordered]@{
                        prusaHost     = $newPrusaHost
                        prusaApiKey   = $newPrusaKey
                        truenasHost   = $newTruenasHost
                        truenasApiKey = $newTruenasKey
                    }
                    security = [pscustomobject][ordered]@{
                        pinHash         = $csc.pinHash
                        pinSalt         = $csc.pinSalt
                        readOnlyDefault = $newReadOnlyDefault
                    }
                    dirigera = [pscustomobject][ordered]@{
                        enabled        = $newDirigeraEnabled
                        host           = $newDirigeraHost
                        port           = $newDirigeraPort
                        token          = $newDirigeraToken
                        syncToMap      = $newDirigeraSyncToMap
                        autoSyncOnScan = $newDirigeraAutoScan
                    }
                    hue = [pscustomobject][ordered]@{
                        enabled        = $newHueEnabled
                        host           = $newHueHost
                        port           = $newHuePort
                        appKey         = $newHueAppKey
                        syncToMap      = $newHueSyncToMap
                        autoSyncOnScan = $newHueAutoScan
                    }
                    homeAssistant = [pscustomobject][ordered]@{
                        enabled        = $newHaEnabled
                        host           = $newHaHost
                        port           = $newHaPort
                        https          = $newHaHttps
                        token          = $newHaToken
                        syncToMap      = $newHaSyncToMap
                        autoSyncOnScan = $newHaAutoScan
                    }
                }
                Save-RuntimeSettings $toSave
                Write-Host ("[{0}] Saved runtime settings (ASUS host={1}, alertsEnabled={2}, macLookup={3})" -f (Get-Date -Format "HH:mm:ss"), $newHost, $newAlertEnabled, $newMacEnabled) -ForegroundColor Cyan
                Send-JsonResponse $res 200 (Get-SanitizedSettings) 6
                continue
            }

            if ($path -eq "/api/new-devices" -and $req.HttpMethod -eq "GET") {
                $ndObj = [pscustomobject][ordered]@{
                    ok      = $true
                    newMacs = @($script:lastNewMacs)
                }
                Send-JsonResponse $res 200 $ndObj 6
                continue
            }

            if ($path -eq "/api/asus-status" -and $req.HttpMethod -eq "GET") {
                $s = Get-SanitizedSettings
                $stObj = [pscustomobject][ordered]@{
                    ok         = $true
                    configured = $s.asus.configured
                    platform   = "windows"
                    host       = $s.asus.host
                    autoRoam   = $s.asus.autoRoam
                }
                Send-JsonResponse $res 200 $stObj 4
                continue
            }

            if ($path -eq "/api/asus-test") {
                Send-JsonResponse $res 400 '{"ok":false,"error":"Live ASUS router API polling runs in the Linux/Docker server (serve_map.py). Save settings here and run in Docker to test & sync live."}'
                continue
            }

            if ($path -eq "/api/asus-sync") {
                Send-JsonResponse $res 400 '{"ok":false,"configured":false,"error":"ASUS API sync runs in the Linux/Docker daemon (serve_map.py) via Settings or .env"}'
                continue
            }

            if ($path -eq "/api/asus-live" -and $req.HttpMethod -eq "GET") {
                $liveObj = [pscustomobject][ordered]@{
                    ok         = $false
                    configured = $false
                    platform   = "windows"
                    error      = "Live ASUS telemetry runs in Linux/Docker (serve_map.py)"
                }
                Send-JsonResponse $res 200 $liveObj 4
                continue
            }

            if ($path -eq "/api/asus-stream" -and $req.HttpMethod -eq "GET") {
                $streamObj = [pscustomobject][ordered]@{
                    ok         = $false
                    configured = $false
                    platform   = "windows"
                    error      = "Live ASUS SSE streaming runs in Linux/Docker (serve_map.py)"
                }
                Send-JsonResponse $res 501 $streamObj 4
                continue
            }

            if ($path -eq "/api/history" -and $req.HttpMethod -eq "GET") {
                $eventsArr = @()
                $rssiObj = [pscustomobject]@{}
                $telArr = @()
                if (Test-Path -LiteralPath $historyPath -PathType Leaf) {
                    try {
                        $hRaw = Get-Content -LiteralPath $historyPath -Raw -Encoding UTF8
                        if ($hRaw) {
                            $hParsed = $hRaw | ConvertFrom-Json
                            if ($hParsed) {
                                if ($hParsed.PSObject.Properties['events'] -and $hParsed.events) {
                                    $eventsArr = @($hParsed.events)
                                }
                                if ($hParsed.PSObject.Properties['rssi'] -and $hParsed.rssi) {
                                    $rssiObj = $hParsed.rssi
                                }
                                if ($hParsed.PSObject.Properties['telemetry'] -and $hParsed.telemetry) {
                                    $telArr = @($hParsed.telemetry)
                                }
                            }
                        }
                    } catch {}
                }
                $histObj = [pscustomobject][ordered]@{
                    ok        = $true
                    events    = @($eventsArr)
                    rssi      = $rssiObj
                    telemetry = @($telArr)
                }
                Send-JsonResponse $res 200 $histObj 10
                continue
            }

            if ($path -eq "/api/backups" -and $req.HttpMethod -eq "GET") {
                $bkList = @(Get-TopologyBackups)
                $bkRes = [pscustomobject][ordered]@{
                    ok      = $true
                    backups = @($bkList)
                }
                Send-JsonResponse $res 200 $bkRes 6
                continue
            }

            if ($path -eq "/api/export-bundle" -and $req.HttpMethod -eq "GET") {
                $rtExp = Get-RuntimeSettings
                if (-not [string]::IsNullOrEmpty($rtExp.security.pinHash)) {
                    $reqTokExp = Get-RequestToken $req
                    if (-not (Test-AuthTokenValid $reqTokExp)) {
                        Send-JsonResponse $res 401 '{"ok":false,"locked":true,"error":"Admin PIN required"}'
                        continue
                    }
                }
                Add-Type -AssemblyName System.IO.Compression -ErrorAction SilentlyContinue
                Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction SilentlyContinue
                $msZip = [System.IO.MemoryStream]::new()
                $zip = [System.IO.Compression.ZipArchive]::new($msZip, [System.IO.Compression.ZipArchiveMode]::Create, $true)
                $verNum = 1
                try {
                    if (Test-Path -LiteralPath $topoPath -PathType Leaf) {
                        $tRaw = [System.IO.File]::ReadAllText($topoPath, [System.Text.Encoding]::UTF8)
                        $tObj = $tRaw | ConvertFrom-Json
                        if ($tObj.meta -and $tObj.meta.version) { $verNum = [int]$tObj.meta.version }
                        $eTopo = $zip.CreateEntry("topology.json")
                        $swT = [System.IO.StreamWriter]::new($eTopo.Open(), [System.Text.UTF8Encoding]::new($false))
                        $swT.Write($tRaw); $swT.Dispose()
                    }
                    foreach ($extraName in @("mac-cache.json", "history.json")) {
                        $ep = Join-Path $root $extraName
                        if (Test-Path -LiteralPath $ep -PathType Leaf) {
                            [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $ep, $extraName) | Out-Null
                        }
                    }
                    if (Test-Path -LiteralPath $imagesDir -PathType Container) {
                        foreach ($imgF in (Get-ChildItem -LiteralPath $imagesDir -File)) {
                            if ($imgF.Name -match '^[a-zA-Z0-9._-]+$') {
                                [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $imgF.FullName, ("images/" + $imgF.Name)) | Out-Null
                            }
                        }
                    }
                    $manifest = ([pscustomobject]@{ exportedAt = (Get-Date).ToString("o"); version = $verNum; format = "lanmap-bundle-v1" }) | ConvertTo-Json
                    $eMan = $zip.CreateEntry("manifest.json")
                    $swM = [System.IO.StreamWriter]::new($eMan.Open(), [System.Text.Encoding]::UTF8)
                    $swM.Write($manifest); $swM.Dispose()
                } finally {
                    $zip.Dispose()
                }
                $zipBytes = $msZip.ToArray()
                $msZip.Dispose()
                $res.StatusCode = 200
                $res.ContentType = "application/zip"
                $res.AddHeader("Content-Disposition", ("attachment; filename=`"lanmap-bundle-v{0}.zip`"" -f $verNum))
                $res.ContentLength64 = $zipBytes.Length
                $res.OutputStream.Write($zipBytes, 0, $zipBytes.Length)
                $res.OutputStream.Close()
                continue
            }

            if ($path -eq "/api/import-bundle" -and $req.HttpMethod -eq "POST") {
                Add-Type -AssemblyName System.IO.Compression -ErrorAction SilentlyContinue
                Add-Type -AssemblyName System.IO.Compression.FileSystem -ErrorAction SilentlyContinue
                $msIn = [System.IO.MemoryStream]::new()
                $req.InputStream.CopyTo($msIn)
                $rawZip = $msIn.ToArray()
                $msIn.Dispose()
                if ($rawZip.Length -le 0 -or $rawZip.Length -gt 26214400) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid bundle size"}'
                    continue
                }
                $msRead = [System.IO.MemoryStream]::new($rawZip)
                $zipIn = [System.IO.Compression.ZipArchive]::new($msRead, [System.IO.Compression.ZipArchiveMode]::Read)
                $restoredImgs = 0
                try {
                    $tEntry = $zipIn.GetEntry("topology.json")
                    if (-not $tEntry) {
                        Send-JsonResponse $res 400 '{"ok":false,"error":"Bundle missing topology.json"}'
                        continue
                    }
                    $sr = [System.IO.StreamReader]::new($tEntry.Open(), [System.Text.Encoding]::UTF8)
                    $newTopoText = $sr.ReadToEnd()
                    $sr.Dispose()
                    $newTopoObj = $newTopoText | ConvertFrom-Json
                    if (-not $newTopoObj -or $null -eq $newTopoObj.nodes) {
                        Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid topology.json in bundle"}'
                        continue
                    }
                    if (Test-Path -LiteralPath $topoPath -PathType Leaf) {
                        try { $oldT = Read-JsonFileSafe $topoPath; if ($oldT) { Create-TopologyBackup $oldT | Out-Null } } catch {}
                    }
                    if (-not $newTopoObj.PSObject.Properties['meta'] -or -not $newTopoObj.meta) {
                        $newTopoObj | Add-Member -NotePropertyName meta -NotePropertyValue ([pscustomobject]@{ version = 1 })
                    }
                    $newTopoObj.meta.version = ([int]$newTopoObj.meta.version) + 1
                    $newTopoObj | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $topoPath -Encoding UTF8
                    Invoke-SyncTopologyData
                    if (-not (Test-Path -LiteralPath $imagesDir)) { New-Item -ItemType Directory -Path $imagesDir -Force | Out-Null }
                    foreach ($ent in $zipIn.Entries) {
                        $enNorm = $ent.FullName.Replace('\', '/')
                        if ($enNorm.StartsWith("images/") -and -not $enNorm.EndsWith("/")) {
                            $leaf = $enNorm.Substring(7)
                            if ($leaf -match '^[a-zA-Z0-9._-]+$' -and $ent.Length -le 5242880) {
                                $destImg = Join-Path $imagesDir $leaf
                                $fsOut = [System.IO.File]::Create($destImg)
                                $es = $ent.Open(); $es.CopyTo($fsOut); $es.Dispose(); $fsOut.Close()
                                $restoredImgs++
                            }
                        }
                    }
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; version = [int]$newTopoObj.meta.version; restoredImages = $restoredImgs; topology = $newTopoObj }) 10
                } finally {
                    $zipIn.Dispose()
                    $msRead.Dispose()
                }
                continue
            }

            if ($path -eq "/api/ha/status" -and $req.HttpMethod -eq "GET") {
                $sanHa = Get-SanitizedSettings
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; homeAssistant = $sanHa.homeAssistant }) 6
                continue
            }

            if ($path -eq "/api/ha/test" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = if ($bodyText) { try { $bodyText | ConvertFrom-Json } catch { $null } } else { $null }
                $rt = Get-RuntimeSettings
                $hHost = if ($payload -and $payload.host) { ([string]$payload.host).Trim() } else { [string]$rt.homeAssistant.host }
                $hPort = if ($payload -and $payload.port) { Parse-PortSafe $payload.port 8123 } else { [int]$rt.homeAssistant.port }
                $hHttps = if ($payload -and $null -ne $payload.https) { [bool]$payload.https } else { [bool]$rt.homeAssistant.https }
                $hTok = if ($payload -and $payload.token) { ([string]$payload.token).Trim() } else { [string]$rt.homeAssistant.token }
                if (-not $hHost -or -not $hTok) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Home Assistant host or token not configured"}'
                    continue
                }
                try {
                    $scheme = if ($hHttps) { "https" } else { "http" }
                    $hdrs = @{ Authorization = "Bearer $hTok" }
                    $cfg = Invoke-RestMethod -Uri ("{0}://{1}:{2}/api/config" -f $scheme, $hHost, $hPort) -Headers $hdrs -TimeoutSec 5
                    $states = Invoke-RestMethod -Uri ("{0}://{1}:{2}/api/states" -f $scheme, $hHost, $hPort) -Headers $hdrs -TimeoutSec 6
                    $cCnt = @($states | Where-Object { ([string]$_.entity_id).StartsWith("climate.") }).Count
                    $script:lastHaStatus['connected'] = $true; $script:lastHaStatus['lastError'] = $null
                    $script:lastHaStatus['locationName'] = [string]$cfg.location_name; $script:lastHaStatus['version'] = [string]$cfg.version; $script:lastHaStatus['climateCount'] = $cCnt
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; locationName = [string]$cfg.location_name; version = [string]$cfg.version; totalEntities = @($states).Count; climateCount = $cCnt }) 6
                } catch {
                    $script:lastHaStatus['connected'] = $false; $script:lastHaStatus['lastError'] = $_.Exception.Message
                    Send-JsonResponse $res 400 ([pscustomobject][ordered]@{ ok = $false; error = $_.Exception.Message }) 4
                }
                continue
            }

            if ($path -eq "/api/ha/sync" -and $req.HttpMethod -eq "POST") {
                $rt = Get-RuntimeSettings
                $hHost = [string]$rt.homeAssistant.host; $hPort = [int]$rt.homeAssistant.port; $hHttps = [bool]$rt.homeAssistant.https; $hTok = [string]$rt.homeAssistant.token
                if (-not $hHost -or -not $hTok) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Home Assistant host or token not configured"}'
                    continue
                }
                try {
                    $scheme = if ($hHttps) { "https" } else { "http" }
                    $states = Invoke-RestMethod -Uri ("{0}://{1}:{2}/api/states" -f $scheme, $hHost, $hPort) -Headers @{ Authorization = "Bearer $hTok" } -TimeoutSec 6
                    $climates = @($states | Where-Object { ([string]$_.entity_id).StartsWith("climate.") })
                    $topoObj = Read-JsonFileSafe $topoPath
                    $nowIsoH = (Get-Date).ToString("o")
                    $added = 0; $updated = 0
                    $hubNode = $topoObj.nodes | Where-Object { ($_.ips -contains $hHost) -or ($_.label -match 'Home Assistant') } | Select-Object -First 1
                    $hubId = if ($hubNode) { [string]$hubNode.id } else { "gw-1" }
                    $hubX = if ($hubNode) { [double]$hubNode.x } else { 600.0 }
                    $hubY = if ($hubNode) { [double]$hubNode.y } else { 900.0 }
                    $idx = 0
                    foreach ($st in $climates) {
                        $eid = [string]$st.entity_id
                        $nid = "ha-" + ($eid -replace '[^a-zA-Z0-9_-]', '-')
                        $fname = if ($st.attributes.friendly_name) { [string]$st.attributes.friendly_name } else { $eid }
                        $onlineH = ([string]$st.state) -notin @("unavailable", "unknown")
                        $curT = $st.attributes.current_temperature; $tgtT = $st.attributes.temperature
                        $sum = @((if ($null -ne $curT) { "${curT}°C" }), (if ($null -ne $tgtT) { "-> ${tgtT}°C" })) -join " "
                        $ex = $topoObj.nodes | Where-Object { $_.haEntityId -eq $eid -or $_.id -eq $nid } | Select-Object -First 1
                        $hcObj = [pscustomobject]@{ state = [string]$st.state; hvacAction = [string]$st.attributes.hvac_action; currentTemp = $curT; targetTemp = $tgtT; summary = $sum }
                        if ($ex) {
                            Set-ObjProp $ex "haEntityId" $eid; Set-ObjProp $ex "online" $onlineH; Set-ObjProp $ex "haClimate" $hcObj
                            $updated++
                        } else {
                            $newN = [pscustomobject]@{ id = $nid; label = $fname; category = "smarthome"; discovered = $true; confirmed = $true; ips = @(); mac = $null; vendor = "Nedis / Home Assistant"; ports = @(); room = ""; notes = "Synced from Home Assistant ($eid)."; x = [int]($hubX - 160 + ($idx % 4) * 175); y = [int]($hubY + 135 + [math]::Floor($idx / 4) * 95); online = $onlineH; haEntityId = $eid; hubId = $hubId; protocol = "zigbee"; haClimate = $hcObj }
                            $topoObj.nodes = @($topoObj.nodes) + @($newN)
                            $added++
                        }
                        if (-not ($topoObj.links | Where-Object { ($_.from -eq $hubId -and $_.to -eq $nid) -or ($_.to -eq $hubId -and $_.from -eq $nid) })) {
                            $topoObj.links = @($topoObj.links) + @([pscustomobject]@{ id = "l-ha-$nid"; from = $hubId; to = $nid; type = "zigbee"; label = $sum; confirmed = $true })
                        }
                        $idx++
                    }
                    $topoObj.meta.version = ([int]$topoObj.meta.version) + 1
                    $topoObj | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $topoPath -Encoding UTF8
                    Invoke-SyncTopologyData
                    $script:lastHaStatus['connected'] = $true; $script:lastHaStatus['lastSyncAt'] = $nowIsoH; $script:lastHaStatus['lastError'] = $null; $script:lastHaStatus['climateCount'] = $climates.Count
                    $sanHa = Get-SanitizedSettings
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; version = [int]$topoObj.meta.version; summary = [pscustomobject]@{ added = $added; updated = $updated; total = $climates.Count }; topology = $topoObj; homeAssistant = $sanHa.homeAssistant }) 10
                } catch {
                    $script:lastHaStatus['connected'] = $false; $script:lastHaStatus['lastError'] = $_.Exception.Message
                    Send-JsonResponse $res 400 ([pscustomobject][ordered]@{ ok = $false; error = $_.Exception.Message }) 4
                }
                continue
            }

            if ($path -eq "/api/ha/clear-nodes" -and $req.HttpMethod -eq "POST") {
                $topoObj = Read-JsonFileSafe $topoPath
                $haIds = @($topoObj.nodes | Where-Object { $_.haEntityId } | ForEach-Object { [string]$_.id })
                if ($haIds.Count -gt 0) {
                    $topoObj.nodes = @($topoObj.nodes | Where-Object { $_.id -notin $haIds })
                    $topoObj.links = @($topoObj.links | Where-Object { $_.from -notin $haIds -and $_.to -notin $haIds })
                    $topoObj.meta.version = ([int]$topoObj.meta.version) + 1
                    $topoObj | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $topoPath -Encoding UTF8
                    Invoke-SyncTopologyData
                }
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; removedCount = $haIds.Count; version = [int]$topoObj.meta.version; topology = $topoObj }) 10
                continue
            }

            if ($path -eq "/api/ha/mdns-discover" -and $req.HttpMethod -eq "POST") {
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; devices = @() }) 4
                continue
            }

            if ($path -eq "/api/backups" -and $req.HttpMethod -eq "POST") {
                if (-not (Test-Path -LiteralPath $topoPath -PathType Leaf)) {
                    Send-JsonResponse $res 404 '{"ok":false,"error":"topology.json not found"}'
                    continue
                }
                $curTopo = Get-Content -LiteralPath $topoPath -Raw -Encoding UTF8 | ConvertFrom-Json
                $bkMeta = Create-TopologyBackup $curTopo
                $bkList = @(Get-TopologyBackups)
                Write-Host ("[{0}] Created topology backup {1}" -f (Get-Date -Format "HH:mm:ss"), $bkMeta.name) -ForegroundColor Cyan
                $bkRes = [pscustomobject][ordered]@{
                    ok      = $true
                    backup  = $bkMeta
                    backups = @($bkList)
                }
                Send-JsonResponse $res 200 $bkRes 6
                continue
            }

            if ($path -eq "/api/backups/restore" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if ($bodyText) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                $bkName = if ($payload -and $payload.PSObject.Properties['name'] -and $null -ne $payload.name) { [string]$payload.name } else { "" }
                $rRes = Restore-TopologyBackup $bkName
                if (-not $rRes.ok) {
                    Send-JsonResponse $res ([int]$rRes.status) ([pscustomobject][ordered]@{ ok = $false; error = $rRes.error }) 4
                    continue
                }
                Write-Host ("[{0}] Restored topology v{1} from {2}" -f (Get-Date -Format "HH:mm:ss"), $rRes.version, $rRes.restoredFrom) -ForegroundColor Cyan
                $outObj = [pscustomobject][ordered]@{
                    ok           = $true
                    version      = $rRes.version
                    restoredFrom = $rRes.restoredFrom
                    topology     = $rRes.topology
                    backups      = @($rRes.backups)
                }
                Send-JsonResponse $res 200 $outObj 10
                continue
            }

            if ($path -eq "/api/service-check" -and $req.HttpMethod -eq "POST") {
                Write-Host ("[{0}] Running service health probes..." -f (Get-Date -Format "HH:mm:ss")) -ForegroundColor Yellow
                $scRes = Invoke-ServiceCheck
                if (-not $scRes.ok) {
                    Send-JsonResponse $res ([int]$scRes.status) ([pscustomobject][ordered]@{ ok = $false; error = $scRes.error }) 4
                    continue
                }
                Write-Host ("[{0}] Service probes done: {1}/{2} up in {3}ms" -f (Get-Date -Format "HH:mm:ss"), $scRes.up, $scRes.checked, $scRes.durationMs) -ForegroundColor Green
                $outObj = [pscustomobject][ordered]@{
                    ok         = $true
                    checked    = $scRes.checked
                    up         = $scRes.up
                    down       = $scRes.down
                    durationMs = $scRes.durationMs
                    topology   = $scRes.topology
                }
                Send-JsonResponse $res 200 $outObj 10
                continue
            }

            if ($path -eq "/api/alerts/test" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if (-not [string]::IsNullOrWhiteSpace($bodyText)) {
                    try {
                        $payload = $bodyText | ConvertFrom-Json
                    } catch {
                        Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid JSON payload"}'
                        continue
                    }
                }
                $alRes = Invoke-TestAlert $payload
                if ($alRes.ok) {
                    Write-Host ("[{0}] Alert test succeeded: {1}" -f (Get-Date -Format "HH:mm:ss"), $alRes.detail) -ForegroundColor Green
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; detail = $alRes.detail }) 4
                } else {
                    Write-Host ("[{0}] Alert test failed: {1}" -f (Get-Date -Format "HH:mm:ss"), $alRes.error) -ForegroundColor Red
                    Send-JsonResponse $res 400 ([pscustomobject][ordered]@{ ok = $false; error = $alRes.error }) 4
                }
                continue
            }

            if ($path -eq "/api/mac-lookup" -and $req.HttpMethod -eq "GET") {
                $rawMac = $req.QueryString["mac"]
                if ([string]::IsNullOrWhiteSpace($rawMac)) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Missing mac query parameter"}'
                    continue
                }
                $rawRefresh = $req.QueryString["refresh"]
                $forceRef = ($rawRefresh -and ($rawRefresh.ToString().Trim().ToLowerInvariant() -in @("true", "1", "yes")))
                try {
                    $lkRes = Invoke-MacLookup -Mac $rawMac -ForceRefresh:$forceRef
                    $outObj = [pscustomobject][ordered]@{
                        ok     = $true
                        mac    = $lkRes.mac
                        cached = [bool]$lkRes.cached
                        info   = $lkRes.info
                    }
                    Send-JsonResponse $res 200 $outObj 6
                } catch {
                    Send-JsonResponse $res 400 ([pscustomobject][ordered]@{ ok = $false; error = $_.Exception.Message }) 4
                }
                continue
            }

            if ($path -eq "/api/mac-enrich" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if (-not [string]::IsNullOrWhiteSpace($bodyText)) {
                    try {
                        $payload = $bodyText | ConvertFrom-Json
                    } catch {
                        Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid JSON payload"}'
                        continue
                    }
                }
                $nodeIdArg = ""
                $forceArg = $false
                if ($payload) {
                    if ($payload.PSObject.Properties['nodeId'] -and $null -ne $payload.nodeId) {
                        $nodeIdArg = ([string]$payload.nodeId).Trim()
                    }
                    if ($payload.PSObject.Properties['force'] -and $null -ne $payload.force) {
                        $forceArg = [bool]$payload.force
                    }
                }
                Write-Host ("[{0}] Enriching topology MAC info (nodeId={1}, force={2})..." -f (Get-Date -Format "HH:mm:ss"), $(if ($nodeIdArg) { $nodeIdArg } else { "ALL" }), $forceArg) -ForegroundColor Yellow
                $emRes = Enrich-TopologyMacs -NodeId $nodeIdArg -Force:$forceArg
                if (-not $emRes.ok) {
                    Send-JsonResponse $res ([int]$emRes.status) ([pscustomobject][ordered]@{ ok = $false; error = $emRes.error }) 4
                    continue
                }
                Write-Host ("[{0}] MAC enrich done: {1} enriched, {2} cached, {3} apiCalls, {4} errors" -f (Get-Date -Format "HH:mm:ss"), $emRes.enriched, $emRes.fromCache, $emRes.apiCalls, $emRes.errors) -ForegroundColor Green
                $outObj = [pscustomobject][ordered]@{
                    ok         = $true
                    totalNodes = $emRes.totalNodes
                    enriched   = $emRes.enriched
                    fromCache  = $emRes.fromCache
                    apiCalls   = $emRes.apiCalls
                    errors     = $emRes.errors
                    cacheCount = $emRes.cacheCount
                    topology   = $emRes.topology
                }
                Send-JsonResponse $res 200 $outObj 10
                continue
            }

            if ($path -eq "/api/mac-cache/clear" -and $req.HttpMethod -eq "POST") {
                $newCnt = Clear-MacCache
                Write-Host ("[{0}] Cleared MAC lookup cache" -f (Get-Date -Format "HH:mm:ss")) -ForegroundColor Cyan
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; cacheCount = [int]$newCnt }) 4
                continue
            }

            if ($path -eq "/api/diagnostics" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if (-not [string]::IsNullOrWhiteSpace($bodyText)) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                if (-not $payload) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid diagnostics JSON"}'
                    continue
                }
                if ($payload.PSObject.Properties['savePorts'] -and [bool]$payload.savePorts) {
                    $rtAuth = Get-RuntimeSettings
                    if (-not [string]::IsNullOrEmpty($rtAuth.security.pinHash)) {
                        $reqTok = Get-RequestToken $req
                        if (-not (Test-AuthTokenValid $reqTok)) {
                            Send-JsonResponse $res 401 '{"ok":false,"locked":true,"error":"Admin PIN required"}'
                            continue
                        }
                    }
                }
                $dRes = Invoke-Diagnostics $payload
                if (-not $dRes.ok) {
                    Send-JsonResponse $res ([int]$dRes.status) ([pscustomobject][ordered]@{ ok = $false; error = $dRes.error }) 4
                    continue
                }
                $outDiag = [ordered]@{ ok = $true; mode = $dRes.mode; ip = $dRes.ip }
                if ($dRes.mode -eq "ping") {
                    $outDiag["sent"] = $dRes.sent
                    $outDiag["received"] = $dRes.received
                    $outDiag["lossPct"] = $dRes.lossPct
                    $outDiag["minMs"] = $dRes.minMs
                    $outDiag["avgMs"] = $dRes.avgMs
                    $outDiag["maxMs"] = $dRes.maxMs
                    $outDiag["jitterMs"] = $dRes.jitterMs
                    $outDiag["rtts"] = [object[]]@($dRes.rtts)
                } elseif ($dRes.mode -eq "ports") {
                    $outDiag["openPorts"] = [object[]]@($dRes.openPorts)
                    $outDiag["scannedCount"] = $dRes.scannedCount
                    $outDiag["durationMs"] = $dRes.durationMs
                    if ($dRes.PSObject.Properties['topology'] -and $dRes.topology) {
                        $outDiag["topology"] = $dRes.topology
                    }
                } elseif ($dRes.mode -eq "dns") {
                    $outDiag["hostname"] = $dRes.hostname
                    $outDiag["aliases"] = [object[]]@($dRes.aliases)
                } elseif ($dRes.mode -eq "traceroute") {
                    $outDiag["hops"] = [object[]]@($dRes.hops)
                } elseif ($dRes.mode -eq "speedtest") {
                    $outDiag["testedPort"] = $dRes.testedPort
                    $outDiag["bytesRead"] = $dRes.bytesRead
                    $outDiag["durationMs"] = $dRes.durationMs
                    $outDiag["mbps"] = $dRes.mbps
                    $outDiag["iperf3Open"] = $dRes.iperf3Open
                }
                Send-JsonResponse $res 200 ([pscustomobject]$outDiag) 10
                continue
            }

            if ($path -eq "/api/docker-containers" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = if ($bodyText) { try { $bodyText | ConvertFrom-Json } catch { $null } } else { $null }
                $dIp = if ($payload -and $payload.ip) { Test-ValidIPv4 ([string]$payload.ip) } else { $null }
                if (-not $dIp) {
                    Send-JsonResponse $res 400 '{"ok":false,"containers":[],"error":"Provide a valid LAN IP with Docker TCP :2375 enabled"}'
                    continue
                }
                try {
                    $cList = Invoke-RestMethod -Uri ("http://{0}:2375/containers/json?all=1" -f $dIp) -TimeoutSec 2
                    $outC = @($cList | ForEach-Object {
                        $stackName = ""
                        if ($_.Labels -and $_.Labels.PSObject.Properties['com.docker.compose.project']) {
                            $stackName = [string]$_.Labels.'com.docker.compose.project'
                        }
                        $pubPorts = @()
                        if ($_.Ports) {
                            $pubPorts = @($_.Ports | Where-Object { $_.PublicPort } | ForEach-Object { [int]$_.PublicPort } | Sort-Object -Unique)
                        }
                        [pscustomobject][ordered]@{
                            id     = ([string]$_.Id).Substring(0, [math]::Min(12, ([string]$_.Id).Length))
                            name   = if ($_.Names -and $_.Names.Count -gt 0) { ([string]$_.Names[0]).TrimStart('/') } else { "" }
                            image  = [string]$_.Image
                            state  = [string]$_.State
                            status = [string]$_.Status
                            stack  = $stackName
                            ports  = @($pubPorts)
                        }
                    })
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; source = "tcp://${dIp}:2375"; containers = @($outC) }) 6
                } catch {
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $false; source = ""; containers = @(); error = "Docker TCP :2375 not reachable on $dIp" }) 4
                }
                continue
            }

            if ($path -eq "/api/baseline" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = if ($bodyText) { try { $bodyText | ConvertFrom-Json } catch { $null } } else { $null }
                $action = if ($payload -and $payload.action) { ([string]$payload.action).Trim().ToLowerInvariant() } else { "diff" }
                $basePath = Join-Path (Split-Path -Parent $topoPath) "baseline.json"
                $topo = Read-JsonFileSafe $topoPath
                if ($action -eq "save") {
                    $snap = [ordered]@{
                        savedAt = (Get-Date).ToUniversalTime().ToString("o")
                        nodes   = @($topo.nodes | ForEach-Object {
                            [ordered]@{
                                id    = [string]$_.id
                                label = [string]$_.label
                                ips   = @($_.ips | Sort-Object)
                                mac   = ([string]$_.mac).ToUpperInvariant()
                                ports = @($_.ports | Sort-Object)
                                vlan  = [string]$_.vlan
                            }
                        })
                        links   = @($topo.links | ForEach-Object { "$($_.from)->$($_.to):$($_.type)" } | Sort-Object)
                    }
                    $snap | ConvertTo-Json -Depth 8 | Set-Content -Path $basePath -Encoding UTF8
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; savedAt = $snap.savedAt; nodeCount = $snap.nodes.Count; linkCount = $snap.links.Count }) 4
                } else {
                    if (-not (Test-Path -LiteralPath $basePath -PathType Leaf)) {
                        Send-JsonResponse $res 200 '{"ok":false,"hasBaseline":false,"error":"No Golden Baseline pinned yet."}'
                        continue
                    }
                    $base = Read-JsonFileSafe $basePath
                    $bMap = @{}; foreach ($bn in @($base.nodes)) { $bMap[[string]$bn.id] = $bn }
                    $cMap = @{}; foreach ($cn in @($topo.nodes)) { $cMap[[string]$cn.id] = $cn }
                    $addedN = @($topo.nodes | Where-Object { -not $bMap.ContainsKey([string]$_.id) } | ForEach-Object { [pscustomobject][ordered]@{ id = [string]$_.id; label = [string]$_.label } })
                    $missN = @($base.nodes | Where-Object { -not $cMap.ContainsKey([string]$_.id) } | ForEach-Object { [pscustomobject][ordered]@{ id = [string]$_.id; label = [string]$_.label } })
                    $chgN = @()
                    foreach ($bn in @($base.nodes)) {
                        $cn = $cMap[[string]$bn.id]
                        if (-not $cn) { continue }
                        $diffs = @()
                        $bIps = (@($bn.ips | Sort-Object) -join ",")
                        $cIps = (@($cn.ips | Sort-Object) -join ",")
                        if ($bIps -ne $cIps) { $diffs += "IP: $bIps -> $cIps" }
                        $bMac = ([string]$bn.mac).ToUpperInvariant()
                        $cMac = ([string]$cn.mac).ToUpperInvariant()
                        if ($bMac -ne $cMac) { $diffs += "MAC: $bMac -> $cMac" }
                        if ($diffs.Count -gt 0) { $chgN += [pscustomobject][ordered]@{ id = [string]$cn.id; label = [string]$cn.label; changes = @($diffs) } }
                    }
                    $bLinks = @($base.links)
                    $cLinks = @($topo.links | ForEach-Object { "$($_.from)->$($_.to):$($_.type)" } | Sort-Object)
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                        ok           = $true
                        hasBaseline  = $true
                        savedAt      = $base.savedAt
                        addedNodes   = @($addedN)
                        missingNodes = @($missN)
                        changedNodes = @($chgN)
                        addedLinks   = @($cLinks | Where-Object { $_ -notin $bLinks })
                        missingLinks = @($bLinks | Where-Object { $_ -notin $cLinks })
                    }) 8
                }
                continue
            }

            if ($path -eq "/api/ha/publish-sensors" -and $req.HttpMethod -eq "POST") {
                $st = Get-RuntimeSettings
                $haCfg = if ($st.PSObject.Properties['homeAssistant']) { $st.homeAssistant } else { $null }
                if (-not $haCfg -or [string]::IsNullOrWhiteSpace([string]$haCfg.host) -or [string]::IsNullOrWhiteSpace([string]$haCfg.token)) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Home Assistant host or token not configured"}'
                    continue
                }
                try {
                    $topo = Read-JsonFileSafe $topoPath
                    $onlineC = @($topo.nodes | Where-Object { $_.online -eq $true }).Count
                    $offlineC = @($topo.nodes | Where-Object { $_.online -eq $false }).Count
                    $scheme = if ($haCfg.useHttps) { "https" } else { "http" }
                    $port = if ($haCfg.port) { [int]$haCfg.port } else { 8123 }
                    $baseHa = "${scheme}://$($haCfg.host):${port}"
                    $hdrs = @{ "Authorization" = "Bearer $($haCfg.token)"; "Content-Type" = "application/json" }
                    $sensors = @(
                        @{ id = "sensor.lanmap_online_nodes"; val = "$onlineC"; name = "LanMap Online Devices" },
                        @{ id = "sensor.lanmap_offline_nodes"; val = "$offlineC"; name = "LanMap Offline Devices" },
                        @{ id = "sensor.lanmap_total_nodes"; val = "$($topo.nodes.Count)"; name = "LanMap Total Devices" }
                    )
                    foreach ($s in $sensors) {
                        $pJson = (@{ state = $s.val; attributes = @{ friendly_name = $s.name } } | ConvertTo-Json -Compress)
                        [void](Invoke-RestMethod -Uri "$baseHa/api/states/$($s.id)" -Method Post -Headers $hdrs -Body $pJson -TimeoutSec 3)
                    }
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; published = $sensors.Count }) 4
                } catch {
                    Send-JsonResponse $res 400 ([pscustomobject][ordered]@{ ok = $false; error = $_.Exception.Message }) 4
                }
                continue
            }

            if ($path -eq "/api/vpn-peers" -and $req.HttpMethod -eq "POST") {
                $peers = @()
                $src = "none"
                try {
                    $tsRaw = & tailscale status --json 2>$null
                    if ($LASTEXITCODE -eq 0 -and $tsRaw) {
                        $ts = $tsRaw | ConvertFrom-Json
                        if ($ts.Peer) {
                            $src = "tailscale"
                            foreach ($prop in $ts.Peer.PSObject.Properties) {
                                $p = $prop.Value
                                $ips = @($p.TailscaleIPs)
                                $peers += [pscustomobject][ordered]@{
                                    id       = "ts-" + $prop.Name.Substring(0, [math]::Min(8, $prop.Name.Length))
                                    name     = [string](if ($p.HostName) { $p.HostName } else { $prop.Name })
                                    kind     = "tailscale"
                                    endpoint = [string]$p.CurAddr
                                    ip       = if ($ips.Count -gt 0) { [string]$ips[0] } else { "" }
                                    online   = [bool]$p.Online
                                }
                            }
                        }
                    }
                } catch {}
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; source = $src; peers = @($peers) }) 6
                continue
            }

            if ($path -eq "/api/dns-guard" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = if ($bodyText) { try { $bodyText | ConvertFrom-Json } catch { $null } } else { $null }
                $st = Get-RuntimeSettings
                $dg = if ($payload -and $payload.url) { $payload } elseif ($st.PSObject.Properties['dnsGuard']) { $st.dnsGuard } else { $null }
                if (-not $dg -or [string]::IsNullOrWhiteSpace([string]$dg.url)) {
                    Send-JsonResponse $res 200 '{"ok":false,"error":"Configure Pi-hole or AdGuard URL in Settings"}'
                    continue
                }
                try {
                    $u = ([string]$dg.url).TrimEnd('/')
                    $tp = if ($dg.type) { ([string]$dg.type).ToLowerInvariant() } else { "pihole" }
                    if ($tp -eq "adguard") {
                        $hdr = @{}
                        if ($dg.token -and ([string]$dg.token).Contains(':')) {
                            $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes([string]$dg.token))
                            $hdr["Authorization"] = "Basic $b64"
                        }
                        $r = Invoke-RestMethod -Uri "$u/control/stats" -Headers $hdr -TimeoutSec 3
                        $tot = [int]$r.num_dns_queries; $blk = [int]$r.num_blocked_filtering
                        $pct = if ($tot -gt 0) { [math]::Round(($blk / $tot) * 100.0, 1) } else { 0 }
                        Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; type = "adguard"; totalQueries = $tot; blockedQueries = $blk; blockedPct = $pct; domainsBlocked = 0 }) 4
                    } else {
                        $tok = if ($dg.token) { "&auth=$([Uri]::EscapeDataString([string]$dg.token))" } else { "" }
                        $r = Invoke-RestMethod -Uri "$u/admin/api.php?summaryRaw$tok" -TimeoutSec 3
                        Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; type = "pihole"; totalQueries = [int]$r.dns_queries_today; blockedQueries = [int]$r.ads_blocked_today; blockedPct = [double]$r.ads_percentage_today; domainsBlocked = [int]$r.domains_being_blocked }) 4
                    }
                } catch {
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $false; error = $_.Exception.Message }) 4
                }
                continue
            }

            if ($path -eq "/api/ups-status" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = if ($bodyText) { try { $bodyText | ConvertFrom-Json } catch { $null } } else { $null }
                $uIp = if ($payload -and $payload.ip) { Test-ValidIPv4 ([string]$payload.ip) } else { $null }
                if (-not $uIp) { Send-JsonResponse $res 400 '{"ok":false,"error":"Valid UPS host IPv4 required"}'; continue }
                $uPort = if ($payload.port) { [int]$payload.port } else { 3493 }
                $uName = if ($payload.upsName) { ([string]$payload.upsName -replace '[^a-zA-Z0-9._-]','') } else { "ups" }
                try {
                    $tcp = New-Object System.Net.Sockets.TcpClient
                    $iar = $tcp.BeginConnect($uIp, $uPort, $null, $null)
                    if (-not $iar.AsyncWaitHandle.WaitOne(2000, $false)) { $tcp.Close(); throw "NUT :$uPort timeout" }
                    $tcp.EndConnect($iar)
                    $ns = $tcp.GetStream(); $ns.ReadTimeout = 2000
                    $cmd = [Text.Encoding]::ASCII.GetBytes("LIST VAR $uName`n")
                    $ns.Write($cmd, 0, $cmd.Length)
                    $sr = New-Object System.IO.StreamReader($ns, [Text.Encoding]::ASCII)
                    $vars = @{}
                    while ($true) {
                        $line = $sr.ReadLine()
                        if ($null -eq $line -or $line -like "END LIST VAR*" -or $line -like "ERR *") { break }
                        if ($line -match '^VAR\s+\S+\s+(\S+)\s+"(.*)"$') { $vars[$Matches[1]] = $Matches[2] }
                    }
                    $tcp.Close()
                    if ($vars.Count -eq 0) { throw "No NUT variables returned for '$uName'" }
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                        ok = $true; host = $uIp; ups = $uName; status = [string]$vars["ups.status"]
                        chargePct = if ($vars.ContainsKey("battery.charge")) { [double]$vars["battery.charge"] } else { $null }
                        runtimeSec = if ($vars.ContainsKey("battery.runtime")) { [int][double]$vars["battery.runtime"] } else { $null }
                        loadPct = if ($vars.ContainsKey("ups.load")) { [double]$vars["ups.load"] } else { $null }
                        realPowerW = if ($vars.ContainsKey("ups.realpower")) { [double]$vars["ups.realpower"] } else { $null }
                        model = [string]$vars["ups.model"]
                    }) 4
                } catch {
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $false; error = $_.Exception.Message }) 4
                }
                continue
            }

            if ($path -eq "/api/integrations/test" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = if ($bodyText) { try { $bodyText | ConvertFrom-Json } catch { $null } } else { $null }
                $kind = if ($payload -and $payload.kind) { ([string]$payload.kind).Trim().ToLowerInvariant() } else { "" }
                $st = Get-RuntimeSettings
                $integ = if ($st.PSObject.Properties['integrations']) { $st.integrations } else { $null }
                $hostVal = if ($payload -and $payload.host) { ([string]$payload.host).Trim() } elseif ($integ) { if ($kind -eq "prusa") { [string]$integ.prusaHost } else { [string]$integ.truenasHost } } else { "" }
                $keyVal = if ($payload -and $payload.apiKey) { ([string]$payload.apiKey).Trim() } elseif ($integ) { if ($kind -eq "prusa") { [string]$integ.prusaApiKey } else { [string]$integ.truenasApiKey } } else { "" }
                if ([string]::IsNullOrWhiteSpace($hostVal)) {
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $false; error = "Enter a $kind host IP or URL first." }) 4
                    continue
                }
                try {
                    if ($kind -eq "prusa") {
                        $base = if ($hostVal -match '^https?://') { $hostVal.TrimEnd('/') } else { "http://$($hostVal.TrimEnd('/'))" }
                        $hdr = @{ "Accept" = "application/json" }
                        if ($keyVal) { $hdr["X-Api-Key"] = $keyVal }
                        $r = Invoke-RestMethod -Uri "$base/api/v1/status" -Headers $hdr -TimeoutSec 3
                        $pst = if ($r.printer -and $r.printer.state) { [string]$r.printer.state } else { "Connected" }
                        Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; message = "PrusaLink connected ($pst) at $base" }) 4
                    } elseif ($kind -eq "truenas") {
                        [System.Net.ServicePointManager]::ServerCertificateValidationCallback = { $true }
                        $base = if ($hostVal -match '^https?://') { $hostVal.TrimEnd('/') } else { "https://$($hostVal.TrimEnd('/'))" }
                        $hdr = @{ "Accept" = "application/json" }
                        if ($keyVal) { $hdr["Authorization"] = "Bearer $keyVal" }
                        $r = Invoke-RestMethod -Uri "$base/api/v2.0/pool" -Headers $hdr -TimeoutSec 3
                        $cnt = @($r).Count
                        Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; message = "TrueNAS connected ($cnt pool(s)) at $base" }) 4
                    } else {
                        Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid integration kind"}'
                    }
                } catch {
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $false; error = $_.Exception.Message }) 4
                }
                continue
            }

            if ($path -eq "/api/isp-speedtest" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = if ($bodyText) { try { $bodyText | ConvertFrom-Json } catch { $null } } else { $null }
                $histPath = Join-Path (Split-Path -Parent $topoPath) "isp-speed.json"
                $hist = @()
                if (Test-Path -LiteralPath $histPath -PathType Leaf) {
                    try { $h = Read-JsonFileSafe $histPath; if ($h) { $hist = @($h) } } catch {}
                }
                if ($payload -and $payload.action -eq "history") {
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; history = @($hist) }) 6
                    continue
                }
                try {
                    $sw = [System.Diagnostics.Stopwatch]::StartNew()
                    $wc = New-Object System.Net.WebClient
                    $bytes = $wc.DownloadData("https://speed.cloudflare.com/__down?bytes=2000000")
                    $sec = [math]::Max(0.01, $sw.Elapsed.TotalSeconds)
                    $mbps = [math]::Round((($bytes.Length * 8.0) / $sec) / 1000000.0, 2)
                    $entry = [pscustomobject][ordered]@{ ts = (Get-Date).ToUniversalTime().ToString("o"); mbps = $mbps; latencyMs = [int]$sw.ElapsedMilliseconds; bytes = $bytes.Length }
                    $hist = @($hist + $entry | Select-Object -Last 30)
                    $hist | ConvertTo-Json -Depth 4 | Set-Content -Path $histPath -Encoding UTF8
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; mbps = $mbps; latencyMs = $entry.latencyMs; history = @($hist) }) 6
                } catch {
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $false; error = $_.Exception.Message; history = @($hist) }) 6
                }
                continue
            }

            if ($path -eq "/api/cloud-backup" -and $req.HttpMethod -eq "POST") {
                $zipPath = Join-Path $env:TEMP ("Lanmap-cloud-" + (Get-Date -Format "yyyy-MM-dd-HHmm") + ".zip")
                try {
                    $dir = Split-Path -Parent $topoPath
                    $files = @("topology.json","settings.json","history.json") | ForEach-Object { Join-Path $dir $_ } | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf }
                    Compress-Archive -Path $files -DestinationPath $zipPath -Force
                    $outTxt = & gdrive mutate upload $zipPath 2>&1
                    if ($LASTEXITCODE -ne 0) { throw ($outTxt -join " ") }
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; message = ($outTxt -join " ").Trim() }) 4
                } catch {
                    Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $false; error = $_.Exception.Message }) 4
                } finally {
                    if (Test-Path $zipPath) { Remove-Item $zipPath -Force -ErrorAction SilentlyContinue }
                }
                continue
            }

            if ($path -eq "/api/docs" -and $req.HttpMethod -eq "GET") {
                $spec = [ordered]@{
                    openapi = "3.0.3"
                    info = [ordered]@{ title = "LAN Network Map API"; version = "1.0.0" }
                    paths = [ordered]@{
                        "/api/v1/summary" = @{ get = @{ summary = "Topology & WAN summary" } }
                        "/api/v1/devices" = @{ get = @{ summary = "List all devices" } }
                        "/api/v1/devices/{id}" = @{ get = @{ summary = "Get single device by ID" } }
                        "/api/v1/devices/{id}/wol" = @{ post = @{ summary = "Send Wake-on-LAN packet" } }
                        "/api/v1/scan" = @{ post = @{ summary = "Trigger quick-scan" } }
                        "/metrics" = @{ get = @{ summary = "Prometheus metrics" } }
                    }
                }
                Send-JsonResponse $res 200 ([pscustomobject]$spec) 6
                continue
            }

            if ($path -eq "/metrics" -and $req.HttpMethod -eq "GET") {
                $topo = Read-JsonFileSafe $topoPath
                $on = @($topo.nodes | Where-Object { $_.online -eq $true }).Count
                $off = @($topo.nodes | Where-Object { $_.online -eq $false }).Count
                $prom = "# TYPE lanmap_nodes_total gauge`nlanmap_nodes_total $($topo.nodes.Count)`nlanmap_nodes_online $on`nlanmap_nodes_offline $off`n"
                $buf = [Text.Encoding]::UTF8.GetBytes($prom)
                $res.StatusCode = 200; $res.ContentType = "text/plain; version=0.0.4; charset=utf-8"; $res.ContentLength64 = $buf.Length
                $res.OutputStream.Write($buf, 0, $buf.Length); $res.Close()
                continue
            }

            if ($path -eq "/api/v1/summary" -and $req.HttpMethod -eq "GET") {
                $topo = Read-JsonFileSafe $topoPath
                $on = @($topo.nodes | Where-Object { $_.online -eq $true }).Count
                $off = @($topo.nodes | Where-Object { $_.online -eq $false }).Count
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; version = $topo.meta.version; scannedAt = $topo.meta.scannedAt; nodesTotal = $topo.nodes.Count; online = $on; offline = $off }) 4
                continue
            }

            if ($path -eq "/api/v1/devices" -and $req.HttpMethod -eq "GET") {
                $topo = Read-JsonFileSafe $topoPath
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; count = $topo.nodes.Count; devices = @($topo.nodes) }) 6
                continue
            }

            if ($path -eq "/api/discover-services" -and $req.HttpMethod -eq "POST") {
                $found = @()
                try {
                    $udp = New-Object System.Net.Sockets.UdpClient
                    $udp.Client.ReceiveTimeout = 500
                    $msg = [Text.Encoding]::ASCII.GetBytes("M-SEARCH * HTTP/1.1`r`nHOST: 239.255.255.250:1900`r`nMAN: `"ssdp:discover`"`r`nMX: 1`r`nST: ssdp:all`r`n`r`n")
                    $ep = New-Object System.Net.IPEndPoint([Net.IPAddress]::Parse("239.255.255.250"), 1900)
                    [void]$udp.Send($msg, $msg.Length, $ep)
                    $seen = @{}
                    $sw = [System.Diagnostics.Stopwatch]::StartNew()
                    while ($sw.ElapsedMilliseconds -lt 1300) {
                        try {
                            $rep = New-Object System.Net.IPEndPoint([Net.IPAddress]::Any, 0)
                            $pkt = $udp.Receive([ref]$rep)
                            $ip = $rep.Address.ToString()
                            if (-not $seen.ContainsKey($ip)) {
                                $seen[$ip] = $true
                                $txt = [Text.Encoding]::UTF8.GetString($pkt)
                                $srv = if ($txt -match '(?im)^SERVER:\s*(.+)$') { $Matches[1].Trim() } else { "" }
                                $st = if ($txt -match '(?im)^ST:\s*(.+)$') { $Matches[1].Trim() } else { "" }
                                $found += [pscustomobject][ordered]@{ ip = $ip; server = $srv; st = $st }
                            }
                        } catch { break }
                    }
                    $udp.Close()
                } catch {}
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; found = @($found) }) 6
                continue
            }

            if ($path -eq "/api/alerts/digest" -and $req.HttpMethod -eq "POST") {
                $topo = Read-JsonFileSafe $topoPath
                $on = @($topo.nodes | Where-Object { $_.online -eq $true }).Count
                $off = @($topo.nodes | Where-Object { $_.online -eq $false }).Count
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; summary = "LanMap Digest: $on/$($topo.nodes.Count) online, $off offline" }) 4
                continue
            }

            if ($path -eq "/api/wan-latency" -and $req.HttpMethod -eq "GET") {
                $rawRefresh = $req.QueryString["refresh"]
                $forceRef = ($rawRefresh -and ($rawRefresh.ToString().Trim().ToLowerInvariant() -in @("true", "1", "yes")))
                $wlRes = Get-WanLatency -ForceRefresh:$forceRef
                Send-JsonResponse $res 200 $wlRes 6
                continue
            }

            if ($path -eq "/api/node-metrics" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if (-not [string]::IsNullOrWhiteSpace($bodyText)) {
                    try {
                        $payload = $bodyText | ConvertFrom-Json
                    } catch {
                        Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid JSON payload"}'
                        continue
                    }
                }
                $nodeIdArg = ""
                if ($payload -and $payload.PSObject.Properties['nodeId'] -and $null -ne $payload.nodeId) {
                    $nodeIdArg = ([string]$payload.nodeId).Trim()
                }
                Write-Host ("[{0}] Polling node metrics (nodeId={1})..." -f (Get-Date -Format "HH:mm:ss"), $(if ($nodeIdArg) { $nodeIdArg } else { "ALL" })) -ForegroundColor Yellow
                $nmRes = Invoke-NodeMetrics -NodeId $nodeIdArg
                if (-not $nmRes.ok) {
                    Send-JsonResponse $res ([int]$nmRes.status) ([pscustomobject][ordered]@{ ok = $false; error = $nmRes.error }) 4
                    continue
                }
                Write-Host ("[{0}] Node metrics updated={1} in {2}ms" -f (Get-Date -Format "HH:mm:ss"), $nmRes.updated, $nmRes.durationMs) -ForegroundColor Green
                $outNm = [pscustomobject][ordered]@{
                    ok         = $true
                    updated    = $nmRes.updated
                    durationMs = $nmRes.durationMs
                    topology   = $nmRes.topology
                }
                Send-JsonResponse $res 200 $outNm 10
                continue
            }

            if ($path -eq "/api/images" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if (-not [string]::IsNullOrWhiteSpace($bodyText)) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                if (-not $payload) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid image JSON payload"}'
                    continue
                }
                $imgRes = Save-UploadedImage $payload
                if (-not $imgRes.ok) {
                    Send-JsonResponse $res ([int]$imgRes.status) ([pscustomobject][ordered]@{ ok = $false; error = $imgRes.error }) 4
                    continue
                }
                Write-Host ("[{0}] Saved uploaded image {1} ({2} B)" -f (Get-Date -Format "HH:mm:ss"), $imgRes.filename, $imgRes.sizeBytes) -ForegroundColor Cyan
                $outImg = [pscustomobject][ordered]@{
                    ok        = $true
                    filename  = $imgRes.filename
                    url       = $imgRes.url
                    sizeBytes = $imgRes.sizeBytes
                }
                Send-JsonResponse $res 200 $outImg 4
                continue
            }

            if ($path -eq "/api/images/delete" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if (-not [string]::IsNullOrWhiteSpace($bodyText)) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                if (-not $payload) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid JSON payload"}'
                    continue
                }
                $delRes = Remove-UploadedImage $payload
                if (-not $delRes.ok) {
                    Send-JsonResponse $res ([int]$delRes.status) ([pscustomobject][ordered]@{ ok = $false; error = $delRes.error }) 4
                    continue
                }
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{ ok = $true; deleted = [bool]$delRes.deleted }) 4
                continue
            }

            if ($req.HttpMethod -eq "GET" -and $path -match '^/api/images/(.+)$') {
                $rawName = ""
                try { $rawName = [System.Uri]::UnescapeDataString($matches[1]) } catch { $rawName = $matches[1] }
                $imgPath = Resolve-SafeImagePath $rawName
                if (-not $imgPath) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid image filename"}'
                    continue
                }
                if (-not (Test-Path -LiteralPath $imgPath -PathType Leaf)) {
                    Send-JsonResponse $res 404 '{"ok":false,"error":"Image not found"}'
                    continue
                }
                $item = Get-Item -LiteralPath $imgPath -Force
                if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid image file"}'
                    continue
                }
                $ext = [System.IO.Path]::GetExtension($imgPath).ToLowerInvariant()
                $ctype = if ($mimeTypes.ContainsKey($ext)) { $mimeTypes[$ext] } else { "application/octet-stream" }
                $imgBytes = [System.IO.File]::ReadAllBytes($imgPath)
                Send-Response $res 200 $ctype $imgBytes
                continue
            }

            if ($path -eq "/api/dirigera/status" -and $req.HttpMethod -eq "GET") {
                $s = Get-SanitizedSettings
                $dOut = [pscustomobject][ordered]@{
                    ok               = $true
                    enabled          = $s.dirigera.enabled
                    configured       = $s.dirigera.configured
                    host             = $s.dirigera.host
                    port             = $s.dirigera.port
                    hasToken         = $s.dirigera.hasToken
                    syncToMap        = $s.dirigera.syncToMap
                    autoSyncOnScan   = $s.dirigera.autoSyncOnScan
                    connected        = $s.dirigera.connected
                    lastSyncAt       = $s.dirigera.lastSyncAt
                    lastError        = $s.dirigera.lastError
                    hubName          = $s.dirigera.hubName
                    firmwareVersion  = $s.dirigera.firmwareVersion
                    totalDevices     = $s.dirigera.totalDevices
                    reachableDevices = $s.dirigera.reachableDevices
                }
                Send-JsonResponse $res 200 $dOut 6
                continue
            }

            if ($path -eq "/api/dirigera/pair/start" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if (-not [string]::IsNullOrWhiteSpace($bodyText)) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                $rt = Get-RuntimeSettings
                $hostArg = if ($payload -and $payload.PSObject.Properties['host'] -and $null -ne $payload.host -and "$($payload.host)".Trim() -ne "") { [string]$payload.host } else { [string]$rt.dirigera.host }
                $portArg = if ($payload -and $payload.PSObject.Properties['port'] -and $null -ne $payload.port) { $payload.port } else { $rt.dirigera.port }
                $pairStart = Start-DirigeraPairing $hostArg $portArg
                if (-not $pairStart.ok) {
                    Send-JsonResponse $res ([int]$pairStart.status) ([pscustomobject][ordered]@{ ok = $false; error = $pairStart.error }) 4
                    continue
                }
                Write-Host ("[{0}] Started DIRIGERA pairing with {1}:{2}" -f (Get-Date -Format "HH:mm:ss"), $pairStart.host, $pairStart.port) -ForegroundColor Cyan
                Send-JsonResponse $res 200 $pairStart 4
                continue
            }

            if ($path -eq "/api/dirigera/pair/complete" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if (-not [string]::IsNullOrWhiteSpace($bodyText)) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                $cName = if ($payload -and $payload.PSObject.Properties['name'] -and $null -ne $payload.name -and "$($payload.name)".Trim() -ne "") { [string]$payload.name } else { "LanMap" }
                $pairDone = Complete-DirigeraPairing $cName
                if (-not $pairDone.ok) {
                    Send-JsonResponse $res ([int]$pairDone.status) ([pscustomobject][ordered]@{ ok = $false; error = $pairDone.error }) 4
                    continue
                }

                $rtSave = Get-RuntimeSettings
                Set-ObjProp $rtSave.dirigera "host" $pairDone.host
                Set-ObjProp $rtSave.dirigera "port" ([int]$pairDone.port)
                Set-ObjProp $rtSave.dirigera "token" $pairDone.token
                Set-ObjProp $rtSave.dirigera "enabled" $true
                Save-RuntimeSettings $rtSave

                $hubNameOut = "DIRIGERA Hub"
                $totOut = 0
                $reachOut = 0
                $snapInit = Get-DirigeraSnapshot -HostOverride $pairDone.host -PortOverride $pairDone.port -TokenOverride $pairDone.token
                if ($snapInit.ok) {
                    $nowIsoD = (Get-Date).ToString("o")
                    $hubNameOut = [string]$snapInit.hub.name
                    $totOut = [int]$snapInit.totalDevices
                    $reachOut = [int]$snapInit.reachableDevices
                    $script:lastDirigeraStatus['connected'] = $true
                    $script:lastDirigeraStatus['lastSyncAt'] = $nowIsoD
                    $script:lastDirigeraStatus['lastError'] = $null
                    $script:lastDirigeraStatus['hubName'] = $hubNameOut
                    $script:lastDirigeraStatus['firmwareVersion'] = [string]$snapInit.hub.firmwareVersion
                    $script:lastDirigeraStatus['totalDevices'] = $totOut
                    $script:lastDirigeraStatus['reachableDevices'] = $reachOut
                } else {
                    $script:lastDirigeraStatus['connected'] = $false
                    $script:lastDirigeraStatus['lastError'] = $snapInit.error
                }

                Write-Host ("[{0}] Completed DIRIGERA pairing ({1}:{2}, {3} devices)" -f (Get-Date -Format "HH:mm:ss"), $pairDone.host, $pairDone.port, $totOut) -ForegroundColor Green
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                    ok               = $true
                    configured       = $true
                    hasToken         = $true
                    host             = $pairDone.host
                    port             = $pairDone.port
                    hubName          = $hubNameOut
                    totalDevices     = $totOut
                    reachableDevices = $reachOut
                }) 6
                continue
            }

            if ($path -eq "/api/dirigera/test" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if (-not [string]::IsNullOrWhiteSpace($bodyText)) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                $inc = if ($payload -and $payload.PSObject.Properties['dirigera'] -and $payload.dirigera) { $payload.dirigera } else { $payload }
                $hostArg = if ($inc -and $inc.PSObject.Properties['host'] -and $null -ne $inc.host -and "$($inc.host)".Trim() -ne "") { [string]$inc.host } else { "" }
                $portArg = if ($inc -and $inc.PSObject.Properties['port'] -and $null -ne $inc.port) { $inc.port } else { $null }
                $tokArg = if ($inc -and $inc.PSObject.Properties['token'] -and $null -ne $inc.token -and "$($inc.token)".Trim() -ne "") { [string]$inc.token } else { "" }

                $snapTest = Get-DirigeraSnapshot -HostOverride $hostArg -PortOverride $portArg -TokenOverride $tokArg
                if (-not $snapTest.ok) {
                    Send-JsonResponse $res ([int]$snapTest.status) ([pscustomobject][ordered]@{ ok = $false; error = $snapTest.error }) 4
                    continue
                }
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                    ok               = $true
                    hubName          = [string]$snapTest.hub.name
                    model            = [string]$snapTest.hub.model
                    firmwareVersion  = [string]$snapTest.hub.firmwareVersion
                    totalDevices     = [int]$snapTest.totalDevices
                    reachableDevices = [int]$snapTest.reachableDevices
                    lowBatteryCount  = [int]$snapTest.lowBatteryCount
                }) 6
                continue
            }

            if ($path -eq "/api/dirigera/sync" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if (-not [string]::IsNullOrWhiteSpace($bodyText)) {
                    try { $payload = $bodyText | ConvertFrom-Json } catch { $payload = $null }
                }
                $rt = Get-RuntimeSettings
                $useSyncMap = [bool]$rt.dirigera.syncToMap
                if ($payload -and $payload.PSObject.Properties['syncToMap'] -and $null -ne $payload.syncToMap) {
                    $useSyncMap = [bool]$payload.syncToMap
                }

                $swDir = [System.Diagnostics.Stopwatch]::StartNew()
                $snapSync = Get-DirigeraSnapshot
                if (-not $snapSync.ok) {
                    $script:lastDirigeraStatus['connected'] = $false
                    $script:lastDirigeraStatus['lastError'] = $snapSync.error
                    Send-JsonResponse $res ([int]$snapSync.status) ([pscustomobject][ordered]@{ ok = $false; error = $snapSync.error }) 4
                    continue
                }

                $topoObj = Read-JsonFileSafe $topoPath
                if (-not $topoObj -or $null -eq $topoObj.nodes) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid topology.json"}'
                    continue
                }
                $nowIsoD = (Get-Date).ToString("o")
                $dRes = Apply-DirigeraSnapshot $topoObj $snapSync $nowIsoD $snapSync.host $useSyncMap
                if (-not $topoObj.PSObject.Properties['meta'] -or -not $topoObj.meta) {
                    $topoObj | Add-Member -NotePropertyName meta -NotePropertyValue ([pscustomobject]@{ version = 1 })
                }
                $newVer = ([int]$(if ($topoObj.meta.version) { $topoObj.meta.version } else { 1 })) + 1
                Set-ObjProp $topoObj.meta "version" $newVer
                $topoObj | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
                Invoke-SyncTopologyData

                $script:lastDirigeraStatus['connected'] = $true
                $script:lastDirigeraStatus['lastSyncAt'] = $nowIsoD
                $script:lastDirigeraStatus['lastError'] = $null
                $script:lastDirigeraStatus['hubName'] = [string]$snapSync.hub.name
                $script:lastDirigeraStatus['firmwareVersion'] = [string]$snapSync.hub.firmwareVersion
                $script:lastDirigeraStatus['totalDevices'] = [int]$snapSync.totalDevices
                $script:lastDirigeraStatus['reachableDevices'] = [int]$snapSync.reachableDevices
                $swDir.Stop()

                Write-Host ("[{0}] DIRIGERA sync v{1}: {2}/{3} reachable (+{4} added, {5} updated)" -f (Get-Date -Format "HH:mm:ss"), $newVer, $dRes.reachableDevices, $dRes.totalDevices, $dRes.addedCount, $dRes.updatedCount) -ForegroundColor Green
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                    ok               = $true
                    configured       = $true
                    durationMs       = [int]$swDir.ElapsedMilliseconds
                    version          = $newVer
                    hub              = $snapSync.hub
                    totalDevices     = $dRes.totalDevices
                    reachableDevices = $dRes.reachableDevices
                    lowBatteryCount  = $dRes.lowBatteryCount
                    addedCount       = $dRes.addedCount
                    updatedCount     = $dRes.updatedCount
                    topology         = $topoObj
                }) 10
                continue
            }

            if ($path -eq "/api/dirigera/clear-nodes" -and $req.HttpMethod -eq "POST") {
                $topoObj = Read-JsonFileSafe $topoPath
                if (-not $topoObj -or $null -eq $topoObj.nodes) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid topology.json"}'
                    continue
                }
                $removed = Remove-DirigeraMapNodes $topoObj
                if (-not $topoObj.PSObject.Properties['meta'] -or -not $topoObj.meta) {
                    $topoObj | Add-Member -NotePropertyName meta -NotePropertyValue ([pscustomobject]@{ version = 1 })
                }
                $curVer = [int]$(if ($topoObj.meta.version) { $topoObj.meta.version } else { 1 })
                if ($removed -gt 0) {
                    $curVer = $curVer + 1
                    Set-ObjProp $topoObj.meta "version" $curVer
                    $topoObj | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
                    Invoke-SyncTopologyData
                }
                Write-Host ("[{0}] Removed {1} synced DIRIGERA node(s)" -f (Get-Date -Format "HH:mm:ss"), $removed) -ForegroundColor Cyan
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                    ok           = $true
                    removedCount = $removed
                    version      = $curVer
                    topology     = $topoObj
                }) 10
                continue
            }

            if ($path -eq "/api/hue/status" -and $req.HttpMethod -eq "GET") {
                $s = Get-SanitizedSettings
                Send-JsonResponse $res 200 $s.hue 6
                continue
            }

            if ($path -eq "/api/hue/discover" -and $req.HttpMethod -eq "POST") {
                $bridges = @()
                try {
                    $disc = Invoke-RestMethod -Uri "https://discovery.meethue.com/" -TimeoutSec 5
                    foreach ($b in @($disc)) {
                        if ($b -and $b.internalipaddress) {
                            $bridges += [pscustomobject]@{ id = [string]$b.id; host = [string]$b.internalipaddress; port = 443 }
                        }
                    }
                } catch {}
                Send-JsonResponse $res 200 ([pscustomobject]@{ ok = $true; bridges = $bridges }) 6
                continue
            }

            if ($path -eq "/api/hue/pair" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if ($bodyText) { try { $payload = $bodyText | ConvertFrom-Json } catch {} }
                $rt = Get-RuntimeSettings
                $hostArg = if ($payload -and $payload.PSObject.Properties['host'] -and "$($payload.host)".Trim() -ne "") { [string]$payload.host } else { [string]$rt.hue.host }
                $portArg = if ($payload -and $payload.PSObject.Properties['port'] -and $null -ne $payload.port) { $payload.port } else { $rt.hue.port }
                $pairRes = Invoke-HuePair $hostArg $portArg
                if (-not $pairRes.ok) {
                    Send-JsonResponse $res 400 ([pscustomobject]@{ ok = $false; error = $pairRes.error })
                    continue
                }
                $rtSave = Get-RuntimeSettings
                Set-ObjProp $rtSave.hue "host" $pairRes.host
                Set-ObjProp $rtSave.hue "port" ([int]$pairRes.port)
                Set-ObjProp $rtSave.hue "appKey" $pairRes.appKey
                Set-ObjProp $rtSave.hue "enabled" $true
                Save-RuntimeSettings $rtSave
                $snapInit = Get-HueSnapshot -HostOverride $pairRes.host -PortOverride $pairRes.port -KeyOverride $pairRes.appKey
                $hubNameOut = "Philips Hue Bridge"; $totOut = 0; $reachOut = 0
                if ($snapInit.ok) {
                    $hubNameOut = [string]$snapInit.hub.name; $totOut = [int]$snapInit.totalDevices; $reachOut = [int]$snapInit.reachableDevices
                    $script:lastHueStatus['connected'] = $true
                    $script:lastHueStatus['lastSyncAt'] = (Get-Date -Format "yyyy-MM-ddTHH:mm:ssK")
                    $script:lastHueStatus['lastError'] = $null
                    $script:lastHueStatus['hubName'] = $hubNameOut
                    $script:lastHueStatus['firmwareVersion'] = [string]$snapInit.hub.firmwareVersion
                    $script:lastHueStatus['totalDevices'] = $totOut
                    $script:lastHueStatus['reachableDevices'] = $reachOut
                }
                Write-Host ("[{0}] Completed Philips Hue pairing ({1}:{2}, {3} devices)" -f (Get-Date -Format "HH:mm:ss"), $pairRes.host, $pairRes.port, $totOut) -ForegroundColor Green
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                    ok = $true; configured = $true; hasAppKey = $true; host = $pairRes.host; port = $pairRes.port
                    hubName = $hubNameOut; totalDevices = $totOut; reachableDevices = $reachOut
                })
                continue
            }

            if ($path -eq "/api/hue/test" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $payload = $null
                if ($bodyText) { try { $payload = $bodyText | ConvertFrom-Json } catch {} }
                $inc = if ($payload -and $payload.PSObject.Properties['hue'] -and $payload.hue) { $payload.hue } else { $payload }
                $hostArg = if ($inc -and $inc.PSObject.Properties['host'] -and "$($inc.host)".Trim() -ne "") { [string]$inc.host } else { "" }
                $portArg = if ($inc -and $inc.PSObject.Properties['port'] -and $null -ne $inc.port) { $inc.port } else { $null }
                $keyArg = if ($inc -and $inc.PSObject.Properties['appKey'] -and "$($inc.appKey)".Trim() -ne "") { [string]$inc.appKey } else { "" }
                $snapTest = Get-HueSnapshot -HostOverride $hostArg -PortOverride $portArg -KeyOverride $keyArg
                if (-not $snapTest.ok) {
                    Send-JsonResponse $res 400 ([pscustomobject]@{ ok = $false; error = $snapTest.error })
                    continue
                }
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                    ok = $true; hubName = $snapTest.hub.name; model = $snapTest.hub.model
                    firmwareVersion = $snapTest.hub.firmwareVersion; totalDevices = $snapTest.totalDevices
                    reachableDevices = $snapTest.reachableDevices; lowBatteryCount = $snapTest.lowBatteryCount
                })
                continue
            }

            if ($path -eq "/api/hue/sync" -and $req.HttpMethod -eq "POST") {
                $rt = Get-RuntimeSettings
                $snapSync = Get-HueSnapshot
                if (-not $snapSync.ok) {
                    $script:lastHueStatus['connected'] = $false
                    $script:lastHueStatus['lastError'] = $snapSync.error
                    Send-JsonResponse $res 400 ([pscustomobject]@{ ok = $false; error = $snapSync.error })
                    continue
                }
                $topoObj = Read-JsonFileSafe $topoPath
                $nowIsoH = (Get-Date -Format "yyyy-MM-ddTHH:mm:ssK")
                $hRes = Apply-HueSnapshot $topoObj $snapSync $nowIsoH $snapSync.host ([bool]$rt.hue.syncToMap)
                $newVer = [int]$(if ($topoObj.meta -and $topoObj.meta.version) { $topoObj.meta.version } else { 1 }) + 1
                Set-ObjProp $topoObj.meta "version" $newVer
                $topoObj | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
                Invoke-SyncTopologyData
                $script:lastHueStatus['connected'] = $true
                $script:lastHueStatus['lastSyncAt'] = $nowIsoH
                $script:lastHueStatus['lastError'] = $null
                $script:lastHueStatus['hubName'] = [string]$snapSync.hub.name
                $script:lastHueStatus['firmwareVersion'] = [string]$snapSync.hub.firmwareVersion
                $script:lastHueStatus['totalDevices'] = [int]$snapSync.totalDevices
                $script:lastHueStatus['reachableDevices'] = [int]$snapSync.reachableDevices
                Write-Host ("[{0}] Philips Hue sync v{1}: {2}/{3} reachable (+{4} added, {5} updated)" -f (Get-Date -Format "HH:mm:ss"), $newVer, $hRes.reachableDevices, $hRes.totalDevices, $hRes.addedCount, $hRes.updatedCount) -ForegroundColor Green
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                    ok = $true; configured = $true; version = $newVer; hub = $snapSync.hub
                    totalDevices = $hRes.totalDevices; reachableDevices = $hRes.reachableDevices
                    lowBatteryCount = $hRes.lowBatteryCount; addedCount = $hRes.addedCount
                    updatedCount = $hRes.updatedCount; topology = $topoObj
                }) 10
                continue
            }

            if ($path -eq "/api/hue/clear-nodes" -and $req.HttpMethod -eq "POST") {
                $topoObj = Read-JsonFileSafe $topoPath
                $removed = Remove-HueMapNodes $topoObj
                $curVer = [int]$(if ($topoObj.meta -and $topoObj.meta.version) { $topoObj.meta.version } else { 1 })
                if ($removed -gt 0) {
                    $curVer = $curVer + 1
                    Set-ObjProp $topoObj.meta "version" $curVer
                    $topoObj | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
                    Invoke-SyncTopologyData
                }
                Write-Host ("[{0}] Removed {1} synced Philips Hue node(s)" -f (Get-Date -Format "HH:mm:ss"), $removed) -ForegroundColor Cyan
                Send-JsonResponse $res 200 ([pscustomobject][ordered]@{
                    ok = $true; removedCount = $removed; version = $curVer; topology = $topoObj
                }) 10
                continue
            }

            if ($path -eq "/api/topology" -and $req.HttpMethod -eq "GET") {
                $raw = (Get-Content -LiteralPath $topoPath -Raw -Encoding UTF8).TrimStart([char]0xFEFF)
                Send-Response $res 200 "application/json; charset=utf-8" ([System.Text.Encoding]::UTF8.GetBytes($raw))
                continue
            }

            if ($path -eq "/api/quick-scan" -and ($req.HttpMethod -eq "POST" -or $req.HttpMethod -eq "GET")) {
                Write-Host ("[{0}] Running quick online status check..." -f (Get-Date -Format "HH:mm:ss")) -ForegroundColor Yellow
                $outJson = & $quickScript -TopologyPath $topoPath -Json
                if ($outJson -is [array]) { $outJson = ($outJson -join "`n") }
                $outJson = $outJson.Trim()
                # Extract JSON line in case any stray output occurred
                $braceIdx = $outJson.IndexOf('{')
                if ($braceIdx -gt 0) { $outJson = $outJson.Substring($braceIdx) }
                try {
                    $parsedScan = $outJson | ConvertFrom-Json
                    if ($parsedScan.PSObject.Properties['newMacs']) {
                        $script:lastNewMacs = @($parsedScan.newMacs)
                    } else {
                        $script:lastNewMacs = @()
                    }
                    $rtScan = Get-RuntimeSettings
                    if ($rtScan.dirigera.enabled -and $rtScan.dirigera.autoSyncOnScan -and -not [string]::IsNullOrWhiteSpace($rtScan.dirigera.host) -and -not [string]::IsNullOrWhiteSpace($rtScan.dirigera.token)) {
                        try {
                            $dsnap = Get-DirigeraSnapshot
                            if ($dsnap.ok) {
                                $topoAfterScan = Read-JsonFileSafe $topoPath
                                if ($topoAfterScan -and $topoAfterScan.nodes) {
                                    $nowIsoD = (Get-Date).ToString("o")
                                    $dRes = Apply-DirigeraSnapshot $topoAfterScan $dsnap $nowIsoD $dsnap.host ([bool]$rtScan.dirigera.syncToMap)
                                    $topoAfterScan | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
                                    Invoke-SyncTopologyData
                                    $script:lastDirigeraStatus['connected'] = $true
                                    $script:lastDirigeraStatus['lastSyncAt'] = $nowIsoD
                                    $script:lastDirigeraStatus['lastError'] = $null
                                    $script:lastDirigeraStatus['hubName'] = [string]$dsnap.hub.name
                                    $script:lastDirigeraStatus['firmwareVersion'] = [string]$dsnap.hub.firmwareVersion
                                    $script:lastDirigeraStatus['totalDevices'] = [int]$dsnap.totalDevices
                                    $script:lastDirigeraStatus['reachableDevices'] = [int]$dsnap.reachableDevices

                                    Set-ObjProp $parsedScan "topology" $topoAfterScan
                                    Set-ObjProp $parsedScan "dirigera" ([pscustomobject][ordered]@{
                                        configured       = $true
                                        synced           = $true
                                        totalDevices     = $dRes.totalDevices
                                        reachableDevices = $dRes.reachableDevices
                                        lowBatteryCount  = $dRes.lowBatteryCount
                                        addedCount       = $dRes.addedCount
                                        updatedCount     = $dRes.updatedCount
                                    })
                                    $outJson = $parsedScan | ConvertTo-Json -Depth 10 -Compress
                                }
                            } else {
                                $script:lastDirigeraStatus['connected'] = $false
                                $script:lastDirigeraStatus['lastError'] = $dsnap.error
                            }
                        } catch {}
                    }
                } catch {}
                Write-Host ("[{0}] Quick check done." -f (Get-Date -Format "HH:mm:ss")) -ForegroundColor Green
                Send-Response $res 200 "application/json; charset=utf-8" ([System.Text.Encoding]::UTF8.GetBytes($outJson))
                continue
            }

            if ($path -eq "/api/save-topology" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $topo = $null
                if ($bodyText) {
                    try { $topo = $bodyText | ConvertFrom-Json } catch { $topo = $null }
                }
                if (-not $topo -or $null -eq $topo.nodes -or $null -eq $topo.links) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"Invalid topology JSON"}'
                    continue
                }
                if (-not $topo.PSObject.Properties['meta'] -or -not $topo.meta) {
                    $topo | Add-Member -NotePropertyName meta -NotePropertyValue ([pscustomobject]@{ version = 1 })
                }
                $currVer = if ($topo.meta.PSObject.Properties['version'] -and $topo.meta.version) { [int]$topo.meta.version } else { 1 }
                $newVer = $currVer + 1
                Set-ObjProp $topo.meta "version" $newVer

                $topo | ConvertTo-Json -Depth 10 | Set-Content -Path $topoPath -Encoding UTF8
                [void](Create-TopologyBackup $topo)
                Invoke-SyncTopologyData

                $knownSet = [System.Collections.Generic.HashSet[string]]::new()
                foreach ($n in @($topo.nodes)) {
                    foreach ($m in @(Get-NodeMacs $n)) { [void]$knownSet.Add($m) }
                }
                $script:lastNewMacs = @($script:lastNewMacs | Where-Object { -not $knownSet.Contains($_.mac) })

                Write-Host ("[{0}] Saved topology v{1} ({2} nodes)" -f (Get-Date -Format "HH:mm:ss"), $newVer, @($topo.nodes).Count) -ForegroundColor Cyan
                $okObj = [pscustomobject][ordered]@{
                    ok      = $true
                    version = $newVer
                    savedAt = (Get-Date).ToString("o")
                }
                Send-JsonResponse $res 200 $okObj 4
                continue
            }

            if ($path -eq "/api/wol" -and $req.HttpMethod -eq "POST") {
                $bodyText = Read-RequestBody $req
                $body = if ($bodyText) { $bodyText | ConvertFrom-Json } else { $null }
                $topo = Get-Content -Path $topoPath -Raw -Encoding UTF8 | ConvertFrom-Json
                $subnet = if ($topo.meta -and $topo.meta.subnet) { $topo.meta.subnet } else { "192.168.0.0/24" }

                $macsToWake = [System.Collections.Generic.List[string]]::new()
                if ($body -and $body.PSObject.Properties['mac'] -and $body.mac) {
                    foreach ($part in ($body.mac -split '[/,; ]+')) {
                        $nm = Normalize-Mac $part
                        if ($nm -and -not $macsToWake.Contains($nm)) { $macsToWake.Add($nm) }
                    }
                } elseif ($body -and $body.PSObject.Properties['nodeId'] -and $body.nodeId) {
                    $targetNode = $topo.nodes | Where-Object { $_.id -eq $body.nodeId } | Select-Object -First 1
                    if ($targetNode) {
                        foreach ($m in @(Get-NodeMacs $targetNode)) {
                            if (-not $macsToWake.Contains($m)) { $macsToWake.Add($m) }
                        }
                    }
                }

                if ($macsToWake.Count -eq 0) {
                    Send-JsonResponse $res 400 '{"ok":false,"error":"No valid MAC address provided"}'
                    continue
                }

                $sentList = @()
                foreach ($m in $macsToWake) {
                    $dests = Send-WolPacket -Mac $m -Subnet $subnet
                    $sentList += [pscustomobject][ordered]@{ mac = $m; targets = @($dests) }
                }
                Write-Host ("[{0}] Sent Wake-on-LAN to {1}" -f (Get-Date -Format "HH:mm:ss"), ($macsToWake -join ', ')) -ForegroundColor Magenta
                $wolObj = [pscustomobject][ordered]@{ ok = $true; sent = @($sentList) }
                Send-JsonResponse $res 200 $wolObj 5
                continue
            }

            if ($path.StartsWith("/api/")) {
                Send-JsonResponse $res 404 '{"ok":false,"error":"Unknown API endpoint"}'
                continue
            }

            # Static file serving (allowlisted web assets only, confined strictly to $root)
            $allowedStaticAssets = @(
                "network-map.html",
                "lanmap-viz.js",
                "lanmap-live.js",
                "lanmap-pro.js",
                "lanmap-media.js",
                "lanmap-dirigera.js",
                "lanmap-hue.js",
                "lanmap-ha.js",
                "lanmap-rack.js",
                "lanmap-merge.js",
                "lanmap-flyby.js",
                "lanmap-replay.js",
                "lanmap-extras.css",
                "manifest.json",
                "topology-data.js",
                "topology.json",
                "favicon.ico"
            )
            $rel = if ($path -eq "/" -or [string]::IsNullOrEmpty($path)) { "network-map.html" } else { $path.TrimStart('/') }
            $relNorm = $rel.Replace('\', '/').ToLowerInvariant()
            if ($relNorm -notin $allowedStaticAssets) {
                $notFound = [System.Text.Encoding]::UTF8.GetBytes("Not Found")
                Send-Response $res 404 "text/plain; charset=utf-8" $notFound
                continue
            }
            $relFs = $rel -replace '/', [System.IO.Path]::DirectorySeparatorChar
            $full = [System.IO.Path]::GetFullPath((Join-Path $root $relFs))
            $rootFull = [System.IO.Path]::GetFullPath($root).TrimEnd('\', '/') + [System.IO.Path]::DirectorySeparatorChar

            if (-not $full.StartsWith($rootFull, [System.StringComparison]::OrdinalIgnoreCase) -or -not (Test-Path $full -PathType Leaf)) {
                $notFound = [System.Text.Encoding]::UTF8.GetBytes("Not Found")
                Send-Response $res 404 "text/plain; charset=utf-8" $notFound
                continue
            }

            $ext = [System.IO.Path]::GetExtension($full).ToLowerInvariant()
            $ctype = if ($mimeTypes.ContainsKey($ext)) { $mimeTypes[$ext] } else { "application/octet-stream" }
            $bytes = [System.IO.File]::ReadAllBytes($full)
            Send-Response $res 200 $ctype $bytes
        } catch {
            $errObj = @{ ok = $false; error = $_.Exception.Message } | ConvertTo-Json -Compress
            try {
                Send-Response $res 500 "application/json; charset=utf-8" ([System.Text.Encoding]::UTF8.GetBytes($errObj))
            } catch {}
        }
    }
} finally {
    $listener.Stop()
    $listener.Close()
}
