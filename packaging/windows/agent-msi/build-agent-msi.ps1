<#
.SYNOPSIS
  Builds the MSI of the Windows agent with WiX 5 (the last version without a maintenance fee).
#>
param(
    [Parameter(Mandatory)][string]$Exe,
    [Parameter(Mandatory)][string]$Out,
    [ValidateSet("x64", "arm64")][string]$Arch = "x64",
    [string]$Version = ""   # empty: the version of the agent
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path "$PSScriptRoot\..\..\..").Path
if (-not $Version) {
    $Version = [regex]::Match((Get-Content "$root\agent-rust\Cargo.toml" -Raw), '(?m)^version = "([^"]+)"').Groups[1].Value
}
if (-not (Get-Command wix -ErrorAction SilentlyContinue)) {
    dotnet tool install --global wix --version 5.0.2
    if ($LASTEXITCODE -ne 0) { throw "WiX was not installed" }
    $env:PATH += ";$env:USERPROFILE\.dotnet\tools"
}
wix build "$PSScriptRoot\z9-agent.wxs" -arch $Arch -pdbtype none -o $Out `
    -d "Version=$Version" -d "Exe=$((Resolve-Path $Exe).Path)" -d "Ico=$root\lannoc-agent.ico" -d "Uninstaller=$PSScriptRoot\uninstall-agent.ps1"
if ($LASTEXITCODE -ne 0) { throw "The MSI was not built" }
Write-Host "Built $Out ($Arch, $Version)"
