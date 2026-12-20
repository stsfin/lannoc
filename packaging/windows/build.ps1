<#
.SYNOPSIS
  Builds the LAN NOC Windows app (PyInstaller, one-folder) and the Inno Setup installer.
.EXAMPLE
  ./packaging/windows/build.ps1 -Version 5.9.0
  Produces dist\LAN-NOC\LAN-NOC.exe and dist-installer\LAN-NOC-Setup-5.9.0.exe
#>
param(
    [string]$Version = "0.0.0",
    [switch]$SkipInstaller
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Push-Location $root
try {
    # Never ship anyone's real network: use an explicit JSON allowlist (never glob *.json).
    $excluded = @("topology.json", "topology-data.js", "public-ip-history.json", "settings.json", "history.json", "mac-cache.json", "scan-results*.json")
    $allowedJson = @("demo-topology.json", "manifest.json")
    $assetExt = @(".html", ".js", ".css", ".ico", ".png")
    $assets = Get-ChildItem -LiteralPath $root -File | Where-Object {
        ($_.Extension -in $assetExt -and $_.Name -notin $excluded) -or ($_.Name -in $allowedJson)
    }
    $assets += Get-Item -LiteralPath (Join-Path $root "lannoc-agent.py")   # served by /api/v52/probe/script
    $assets += Get-Item -LiteralPath (Join-Path $root "lannoc-rmm-agent.py")   # served by /api/v56/rmm-agent/python-agent.py

    # Feature modules are imported by serve_map, some lazily; list them all so none is missed
    # (a missing hidden import is what crashed LAN-NOC-Setup-4.0.0 at startup).
    $skipModules = @("build_bundles")  # lannoc-agent / lannoc-rmm-agent have dashes, so the name filter below skips them
    $modules = Get-ChildItem -LiteralPath $root -File -Filter *.py |
        Where-Object { $_.BaseName -match '^[A-Za-z_][A-Za-z0-9_]*$' -and $_.BaseName -notin $skipModules -and $_.BaseName -notlike "test_*" } |
        ForEach-Object BaseName

    $pyiArgs = @(
        "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", "LAN-NOC",
        "--icon", (Join-Path $root "lannoc-agent.ico"),
        "--paths", $root,
        "--distpath", (Join-Path $root "dist"),
        "--workpath", (Join-Path $root "build\pyinstaller"),
        "--specpath", (Join-Path $root "build\pyinstaller")
    )
    foreach ($m in $modules) { $pyiArgs += @("--hidden-import", $m) }
    foreach ($a in $assets) { $pyiArgs += @("--add-data", "$($a.FullName);.") }
    $pyiArgs += @("--add-data", "$(Join-Path $root 'lang');lang")   # the 31 language packs
if (Test-Path (Join-Path $root "playbooks")) { $pyiArgs += @("--add-data", "$(Join-Path $root 'playbooks');playbooks") }

    Write-Host "PyInstaller: $($modules.Count) modules, $($assets.Count) asset files"
    & python -m PyInstaller @pyiArgs (Join-Path $PSScriptRoot "lannoc_win.py")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }

    foreach ($bad in $excluded) {
        if (Get-ChildItem -LiteralPath (Join-Path $root "dist\LAN-NOC") -Recurse -File -Filter $bad -ErrorAction SilentlyContinue) {
            throw "Refusing to package: $bad ended up in the bundle"
        }
    }

    if (-not $SkipInstaller) {
        $iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source
        if (-not $iscc) { $iscc = Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe" }
        if (-not (Test-Path $iscc)) { throw "Inno Setup 6 (ISCC.exe) not found" }
        & $iscc "/DAppVersion=$Version" "/DSourceRoot=$root" (Join-Path $PSScriptRoot "installer.iss")
        if ($LASTEXITCODE -ne 0) { throw "ISCC failed ($LASTEXITCODE)" }
    }
}
finally {
    Pop-Location
}
