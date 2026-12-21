"""Virtual Display Driver installer script, shared by the Windows agent installers and Fix Headless Display.

The canonical file is agent-rust/installer/install-virtual-display.ps1 (shipped with the Inno Setup
installer); tests check that this copy is identical.
"""
from __future__ import annotations

import base64

VIRTUAL_DISPLAY_PS1 = r'''# LAN NOC: install the Virtual Display Driver (MikeTheTech / VirtualDrivers, MIT licence).
#
# Gives a Windows computer without a monitor (headless server, VM, mini PC) a virtual screen, so remote
# desktop shows a real desktop at a usable resolution instead of a black or tiny picture. Computers with a
# monitor do not need it. Run as Administrator or SYSTEM. Safe to run again: it does nothing when the
# virtual display is already there.
#
# What it does:
#   1. downloads one pinned release of the driver package (189 KB) from GitHub and checks its SHA-256;
#   2. checks that the driver files carry a valid signature from SignPath Foundation;
#   3. trusts that signer for driver installs only (Trusted Publishers store of this computer), because
#      Windows asks a person to approve non-Microsoft driver publishers otherwise;
#   4. installs the driver and creates its device (Root\MttVDD), like Microsoft's devcon would.
# Remove it again: Device Manager > Display adapters > Virtual Display Driver > Uninstall device
# (tick "Attempt to remove the driver"), or `pnputil /remove-device` plus `pnputil /delete-driver`.
param(
    [switch]$Force
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$VddVersion = '26.12.3'
$VddUrlX64 = "https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/download/$VddVersion/VirtualDisplayDriver-x64.Driver.Only.zip"
$VddShaX64 = '9238068c6288e05445381e7bfb111d71e1a554d44f5f9293d5156d181c83c066'
$VddUrlArm = "https://github.com/VirtualDrivers/Virtual-Display-Driver/releases/download/$VddVersion/VirtualDisplayDriver-ARM64.Driver.Only.zip"
$VddShaArm = '7cab01391c58219fd37d04d01114a1f9b55241c321b3b0b074ffbaa3868c2274'
$HardwareId = 'Root\MttVDD'
$SignerName = 'SignPath Foundation'

function Write-Vdd([string]$m) { Write-Output "[Virtual display] $m" }

$existing = @(Get-PnpDevice -Class Display -ErrorAction SilentlyContinue | Where-Object { $_.HardwareID -contains $HardwareId -or $_.InstanceId -like 'ROOT\DISPLAY\*' -and $_.FriendlyName -like '*Virtual Display*' })
if ($existing.Count -gt 0 -and -not $Force) {
    Write-Vdd "already installed: $($existing[0].FriendlyName) ($($existing[0].Status))"
    exit 0
}

$isArm = $env:PROCESSOR_ARCHITECTURE -eq 'ARM64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'ARM64'
$url = if ($isArm) { $VddUrlArm } else { $VddUrlX64 }
$sha = if ($isArm) { $VddShaArm } else { $VddShaX64 }

$work = Join-Path $env:ProgramData 'LAN-NOC-Agent\virtual-display'
New-Item -ItemType Directory -Force -Path $work | Out-Null
$zip = Join-Path $work 'driver.zip'
$pkg = Join-Path $work $VddVersion

try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor 3072 } catch {}
Write-Vdd "downloading driver $VddVersion..."
Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing -TimeoutSec 120
$got = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
if ($got -ne $sha) {
    Remove-Item $zip -Force -ErrorAction SilentlyContinue
    throw "driver download has the wrong SHA-256 ($got), not installing"
}
if (Test-Path $pkg) { Remove-Item $pkg -Recurse -Force }
Expand-Archive -Path $zip -DestinationPath $pkg -Force
Remove-Item $zip -Force -ErrorAction SilentlyContinue

$inf = Get-ChildItem $pkg -Recurse -Filter 'MttVDD.inf' | Select-Object -First 1
$cat = Get-ChildItem $pkg -Recurse -Filter 'MttVDD.cat' | Select-Object -First 1
$dll = Get-ChildItem $pkg -Recurse -Filter 'MttVDD.dll' | Select-Object -First 1
if (-not ($inf -and $cat -and $dll)) { throw 'driver package is incomplete' }
$cert = $null
foreach ($f in @($cat, $dll)) {
    $sig = Get-AuthenticodeSignature $f.FullName
    if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notlike "CN=$SignerName,*") {
        throw "$($f.Name) is not validly signed by $SignerName ($($sig.Status))"
    }
    $cert = $sig.SignerCertificate
}
Write-Vdd "package verified (SHA-256 and signature by $SignerName)"

# Without this, Windows waits for a person to approve the publisher and a silent install fails.
$store = New-Object System.Security.Cryptography.X509Certificates.X509Store('TrustedPublisher', 'LocalMachine')
$store.Open('ReadWrite')
if (-not ($store.Certificates | Where-Object { $_.Thumbprint -eq $cert.Thumbprint })) { $store.Add($cert) }
$store.Close()

# The driver reads its settings (resolutions, number of screens) from here.
$cfgDir = 'C:\VirtualDisplayDriver'
New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null
$xml = Get-ChildItem $pkg -Recurse -Filter 'vdd_settings.xml' | Select-Object -First 1
if ($xml -and -not (Test-Path (Join-Path $cfgDir 'vdd_settings.xml'))) { Copy-Item $xml.FullName $cfgDir }

$out = & pnputil.exe /add-driver $inf.FullName /install 2>&1 | Out-String
Write-Vdd ("driver store: " + (($out -split "`r?`n" | Where-Object { $_ -match 'Published|added|Added|already|Failed|fail' }) -join ' / ').Trim())

if (-not ('LanNoc.DevSetup' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
namespace LanNoc {
public static class DevSetup {
    [StructLayout(LayoutKind.Sequential)]
    struct SP_DEVINFO_DATA { public int cbSize; public Guid ClassGuid; public int DevInst; public IntPtr Reserved; }
    [DllImport("setupapi.dll", SetLastError = true)]
    static extern IntPtr SetupDiCreateDeviceInfoList(ref Guid g, IntPtr hwnd);
    [DllImport("setupapi.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool SetupDiCreateDeviceInfoW(IntPtr set, string name, ref Guid g, string desc, IntPtr hwnd, int flags, ref SP_DEVINFO_DATA d);
    [DllImport("setupapi.dll", SetLastError = true)]
    static extern bool SetupDiSetDeviceRegistryPropertyW(IntPtr set, ref SP_DEVINFO_DATA d, int prop, byte[] buf, int size);
    [DllImport("setupapi.dll", SetLastError = true)]
    static extern bool SetupDiCallClassInstaller(int fn, IntPtr set, ref SP_DEVINFO_DATA d);
    [DllImport("setupapi.dll", SetLastError = true)]
    static extern bool SetupDiDestroyDeviceInfoList(IntPtr set);
    [DllImport("newdev.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool UpdateDriverForPlugAndPlayDevicesW(IntPtr hwnd, string hwid, string inf, int flags, out bool reboot);

    // Same steps as `devcon install <inf> <hwid>`: create a root-enumerated device, then bind the driver.
    public static string Install(string inf, string hwid) {
        Guid display = new Guid("4d36e968-e325-11ce-bfc1-08002be10318");
        IntPtr set = SetupDiCreateDeviceInfoList(ref display, IntPtr.Zero);
        if (set == new IntPtr(-1)) return "SetupDiCreateDeviceInfoList failed: " + Marshal.GetLastWin32Error();
        try {
            SP_DEVINFO_DATA d = new SP_DEVINFO_DATA();
            d.cbSize = Marshal.SizeOf(typeof(SP_DEVINFO_DATA));
            if (!SetupDiCreateDeviceInfoW(set, "Display", ref display, null, IntPtr.Zero, 1, ref d))
                return "SetupDiCreateDeviceInfo failed: " + Marshal.GetLastWin32Error();
            byte[] ids = System.Text.Encoding.Unicode.GetBytes(hwid + "\0\0");
            if (!SetupDiSetDeviceRegistryPropertyW(set, ref d, 1, ids, ids.Length))
                return "setting the hardware ID failed: " + Marshal.GetLastWin32Error();
            if (!SetupDiCallClassInstaller(0x19, set, ref d))
                return "registering the device failed: " + Marshal.GetLastWin32Error();
        } finally { SetupDiDestroyDeviceInfoList(set); }
        bool reboot;
        if (!UpdateDriverForPlugAndPlayDevicesW(IntPtr.Zero, hwid, inf, 1, out reboot))
            return "installing the driver on the device failed: " + Marshal.GetLastWin32Error();
        return reboot ? "ok, restart needed" : "ok";
    }
}
}
'@
}

$have = @(Get-PnpDevice -ErrorAction SilentlyContinue | Where-Object { $_.HardwareID -contains $HardwareId })
if ($have.Count -eq 0) {
    $r = [LanNoc.DevSetup]::Install($inf.FullName, $HardwareId)
    if ($r -notlike 'ok*') { throw "virtual display device: $r" }
    Write-Vdd "device created: $r"
} else {
    Write-Vdd 'device already present, driver updated'
}
Start-Sleep -Seconds 3
$dev = Get-PnpDevice -ErrorAction SilentlyContinue | Where-Object { $_.HardwareID -contains $HardwareId } | Select-Object -First 1
if ($dev) { Write-Vdd "$($dev.FriendlyName): $($dev.Status)" } else { throw 'virtual display device not found after install' }
'''


def virtual_display_ps1_b64() -> str:
    """The script as base64 (UTF-8), to embed in another PowerShell script without quoting problems."""
    return base64.b64encode(VIRTUAL_DISPLAY_PS1.encode("utf-8")).decode("ascii")


def virtual_display_install_block(indent: str = "") -> str:
    """PowerShell that writes the script to a temp file and runs it in a child PowerShell, so its
    `exit`/`throw` cannot end the calling script. Output is passed through; failure is only reported."""
    lines = [
        f"$vddB64 = '{virtual_display_ps1_b64()}'",
        "$vddPs1 = Join-Path $env:TEMP ('lannoc-virtual-display-' + [guid]::NewGuid().ToString('N') + '.ps1')",
        "[IO.File]::WriteAllText($vddPs1, [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($vddB64)), (New-Object Text.UTF8Encoding $true))",
        # try/catch: with $ErrorActionPreference = 'Stop', stderr of a native program would end the caller
        "$vddCode = 1",
        "$vddOut = try { & powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $vddPs1 2>&1 | Out-String; $vddCode = $LASTEXITCODE } catch { $_ | Out-String }",
        "Remove-Item $vddPs1 -Force -ErrorAction SilentlyContinue",
        "Write-Output $vddOut.Trim()",
        "if ($vddCode -ne 0) { Write-Output \"[Virtual display] not installed (exit $vddCode). The agent works without it.\" }",
    ]
    return "\n".join(indent + ln for ln in lines) + "\n"
