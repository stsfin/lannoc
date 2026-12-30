<#
.SYNOPSIS
  Packs the PyInstaller dist\Z9 folder into a Microsoft Store-ready MSIX package.
.EXAMPLE
  ./packaging/windows/msix/build-msix.ps1 -Version 6.0.3
  Produces dist-msix\Z9-Control-Center-6.0.3-x64.msix
#>
param(
    [string]$Version = "0.0.0",
    [string]$DistDir = ""
)
$ErrorActionPreference = "Stop"
$msixRoot = $PSScriptRoot
$repoRoot = (Resolve-Path (Join-Path $msixRoot "..\..\..")).Path
if (-not $DistDir) { $DistDir = Join-Path $repoRoot "dist\Z9" }
if (-not (Test-Path (Join-Path $DistDir "Z9.exe"))) {
    throw "Z9.exe not found in '$DistDir'. Run packaging/windows/build.ps1 first."
}

# MSIX requires strictly 4 numeric parts (Major.Minor.Build.Revision) and Microsoft Store
# requires the 4th part (Revision) to be 0 for Store submissions.
if ($Version -match '^(\d+)\.(\d+)\.(\d+)') {
    $msixVersion = "$($Matches[1]).$($Matches[2]).$($Matches[3]).0"
    if ($msixVersion -eq "0.0.0.0") { $msixVersion = "0.0.1.0" }
} else {
    throw "Cannot derive 4-part MSIX version from '$Version'"
}

$stage = Join-Path $repoRoot "build\msix-stage"
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force (Join-Path $stage "Z9") | Out-Null
New-Item -ItemType Directory -Force (Join-Path $stage "Assets") | Out-Null

Copy-Item -Recurse -Force (Join-Path $DistDir "*") (Join-Path $stage "Z9")
Copy-Item -Recurse -Force (Join-Path $msixRoot "Assets\*") (Join-Path $stage "Assets")

$manifest = Get-Content -LiteralPath (Join-Path $msixRoot "AppxManifest.xml") -Raw -Encoding UTF8
$manifest = $manifest.Replace("__VERSION__", $msixVersion)
[IO.File]::WriteAllText((Join-Path $stage "AppxManifest.xml"), $manifest, (New-Object System.Text.UTF8Encoding($false)))

$makeappx = (Get-Command makeappx.exe -ErrorAction SilentlyContinue).Source
if (-not $makeappx) {
    $makeappx = (Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin" -Recurse -Filter makeappx.exe -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -match '\\x64\\' } |
        Sort-Object FullName |
        Select-Object -Last 1).FullName
}
if (-not $makeappx) { throw "makeappx.exe not found (install Windows 10/11 SDK)" }

$outDir = Join-Path $repoRoot "dist-msix"
New-Item -ItemType Directory -Force $outDir | Out-Null
$outFile = Join-Path $outDir "Z9-Control-Center-$Version-x64.msix"
if (Test-Path $outFile) { Remove-Item -Force $outFile }

Write-Host "Packing MSIX ($msixVersion) -> $outFile"
& $makeappx pack /o /d $stage /p $outFile
if ($LASTEXITCODE -ne 0) { throw "makeappx pack failed ($LASTEXITCODE)" }

$len = (Get-Item $outFile).Length
if ($len -lt 1000000) { throw "MSIX output looks too small ($len bytes)" }
Write-Host "Built $outFile ($([math]::Round($len / 1MB, 1)) MB)"
