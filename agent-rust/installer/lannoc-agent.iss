; LAN NOC Native Rust RMM Agent — Windows Service Silent Installer (Inno Setup 6)
; Supports GPO / Intune unattended deployment:
;   LAN-NOC-Agent-Setup.exe /VERYSILENT /NORESTART /SERVER="https://noc.example.com" /TOKEN="lnrmm_enr_..."
; Computers without a monitor (headless servers, VMs): add /TASKS="virtualdisplay" to also install the
; Virtual Display Driver, so remote desktop has a screen to show.

[Setup]
AppName=LAN NOC Zero-Trust RMM Agent
AppVersion=1.0.0
AppPublisher=LAN NOC
DefaultDirName={autopf}\LAN-NOC-Agent
DefaultGroupName=LAN NOC Agent
OutputBaseFilename=LAN-NOC-Agent-Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\lannoc-agent.ico

[Tasks]
Name: "virtualdisplay"; Description: "Install a virtual display (only for computers without a monitor: gives remote desktop a screen to show; checked fixed version of the free Virtual Display Driver)"; Flags: unchecked

[Files]
Source: "install-virtual-display.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\target\x86_64-pc-windows-msvc\release\lannoc-agent.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\..\icons\favicon.ico"; DestDir: "{app}"; DestName: "lannoc-agent.ico"; Flags: ignoreversion skipifsourcedoesntexist

[Registry]
Root: HKLM; Subkey: "SOFTWARE\LAN-NOC\Agent"; ValueType: dword; ValueName: "ShowTrayIcon"; ValueData: "1"; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\LAN-NOC\Agent"; ValueType: string; ValueName: "IconPath"; ValueData: "{app}\lannoc-agent.ico"
Root: HKLM; Subkey: "SOFTWARE\LAN-NOC\Agent"; ValueType: string; ValueName: "ServerUrl"; ValueData: "{param:SERVER|http://127.0.0.1:8765}"
Root: HKLM; Subkey: "SOFTWARE\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "LANNOCAgentTray"; ValueData: """{app}\lannoc-agent.exe"" tray"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\lannoc-agent.exe"; Parameters: "enroll --server ""{param:SERVER|http://127.0.0.1:8765}"" --token ""{param:TOKEN|}"" --config ""{commonappdata}\LAN-NOC-Agent\config.json"""; Flags: runhidden waituntilterminated; Check: HasEnrollToken
Filename: "sc.exe"; Parameters: "create LANNOCAgent binPath= ""\""{app}\lannoc-agent.exe\"" run --config \""{commonappdata}\LAN-NOC-Agent\config.json\"""" start= auto DisplayName= ""LAN NOC Zero-Trust RMM Agent"""; Flags: runhidden waituntilterminated
Filename: "sc.exe"; Parameters: "failure LANNOCAgent reset= 86400 actions= restart/5000/restart/10000/restart/30000"; Flags: runhidden waituntilterminated
Filename: "sc.exe"; Parameters: "failureflag LANNOCAgent 1"; Flags: runhidden waituntilterminated
Filename: "schtasks.exe"; Parameters: "/Delete /TN LANNOCAgent /F"; Flags: runhidden waituntilterminated
Filename: "sc.exe"; Parameters: "start LANNOCAgent"; Flags: runhidden waituntilterminated
Filename: "powershell.exe"; Parameters: "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File ""{app}\install-virtual-display.ps1"""; StatusMsg: "Installing the virtual display..."; Flags: runhidden waituntilterminated; Tasks: virtualdisplay

[UninstallRun]
Filename: "sc.exe"; Parameters: "stop LANNOCAgent"; Flags: runhidden waituntilterminated
Filename: "sc.exe"; Parameters: "delete LANNOCAgent"; Flags: runhidden waituntilterminated

[Code]
function HasEnrollToken: Boolean;
begin
  Result := ExpandConstant('{param:TOKEN|}') <> '';
end;
