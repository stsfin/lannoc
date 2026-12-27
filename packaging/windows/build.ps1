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
    $allowedJson = @("manifest.json")
    $assetExt = @(".html", ".js", ".css", ".ico", ".png", ".svg")
    $moduleDirs = @("modules\core", "modules\map", "modules\iot", "modules\integrations", "modules\automation", "modules\security", "modules\rmm")
    $assets = Get-ChildItem -LiteralPath $root -File | Where-Object {
        ($_.Extension -in $assetExt -and $_.Name -notin $excluded) -or ($_.Name -in $allowedJson)
    }

    # Feature modules live in module subfolders and are imported by serve_map (some lazily);
    # list them all so none is missed (a missing hidden import crashed LAN-NOC-Setup-4.0.0 at startup).
    $skipModules = @("build_bundles")  # lannoc-agent / lannoc-rmm-agent have dashes, so the name filter below skips them
    $pyDirs = @($root) + ($moduleDirs | ForEach-Object { Join-Path $root $_ })
    $modules = foreach ($dir in $pyDirs) {
        if (Test-Path $dir) {
            Get-ChildItem -LiteralPath $dir -File -Filter *.py |
                Where-Object { $_.BaseName -match '^[A-Za-z_][A-Za-z0-9_]*$' -and $_.BaseName -notin $skipModules -and $_.BaseName -notlike "test_*" } |
                ForEach-Object BaseName
        }
    }

    $pyiArgs = @(
        "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", "LAN-NOC",
        "--icon", (Join-Path $root "lannoc-agent.ico"),
        "--paths", $root,
        "--distpath", (Join-Path $root "dist"),
        "--workpath", (Join-Path $root "build\pyinstaller"),
        "--specpath", (Join-Path $root "build\pyinstaller")
    )
    foreach ($d in $moduleDirs) { $pyiArgs += @("--paths", (Join-Path $root $d)) }
    foreach ($m in $modules) { $pyiArgs += @("--hidden-import", $m) }
    foreach ($a in $assets) { $pyiArgs += @("--add-data", "$($a.FullName);.") }
    foreach ($d in $moduleDirs) {
        $dirPath = Join-Path $root $d
        if (Test-Path $dirPath) {
            Get-ChildItem -LiteralPath $dirPath -File | Where-Object { $_.Extension -in ".js", ".css" } | ForEach-Object {
                $pyiArgs += @("--add-data", "$($_.FullName);$d")
            }
        }
    }
    $pyiArgs += @("--add-data", "$(Join-Path $root 'modules\rmm\lannoc-agent.py');modules\rmm")       # served by /api/v52/probe/script
    $pyiArgs += @("--add-data", "$(Join-Path $root 'modules\rmm\lannoc-rmm-agent.py');modules\rmm")   # served by /api/v56/rmm-agent/python-agent.py
    $pyiArgs += @("--add-data", "$(Join-Path $root 'lang');lang")   # the 31 language packs
    $pyiArgs += @("--add-data", "$(Join-Path $root 'svg');svg")     # SVG brand & UI assets
    $pyiArgs += @("--add-data", "$(Join-Path $root 'modules\demo');modules\demo")   # synthetic demo data (demo map, future feature demos)
if (Test-Path (Join-Path $root "playbooks")) { $pyiArgs += @("--add-data", "$(Join-Path $root 'playbooks');playbooks") }

    Write-Host "PyInstaller: $($modules.Count) modules, $($assets.Count) asset files"
    # The options go through a file: with one for every module and script the command line is longer than Windows allows.
    New-Item -ItemType Directory -Force (Join-Path $root "build") | Out-Null
    $optFile = Join-Path $root "build\pyinstaller-options.json"
    ConvertTo-Json -InputObject @($pyiArgs + (Join-Path $PSScriptRoot "lannoc_win.py")) | Set-Content -LiteralPath $optFile -Encoding utf8
    & python -c "import json, sys, PyInstaller.__main__ as p; p.run(json.load(open(sys.argv[1], encoding='utf-8-sig')))" $optFile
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
