param(
    [string]$JsonPath = (Join-Path $PSScriptRoot "topology.json"),
    [string]$JsPath = (Join-Path $PSScriptRoot "topology-data.js")
)

$raw = Get-Content -Path $JsonPath -Raw -Encoding UTF8
"window.TOPOLOGY_DATA = $raw;" | Set-Content -Path $JsPath -Encoding UTF8
Write-Host "Synced $JsPath from $JsonPath" -ForegroundColor Green
