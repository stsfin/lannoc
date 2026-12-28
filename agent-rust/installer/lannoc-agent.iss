; LAN NOC Native Rust RMM Agent — Windows Service Silent Installer (Inno Setup 6)
; Supports GPO / Intune unattended deployment:
;   LAN-NOC-Agent-Setup.exe /VERYSILENT /NORESTART /SERVER="https://noc.example.com" /TOKEN="lnrmm_enr_..."
; Computers without a monitor (headless servers, VMs): add /TASKS="virtualdisplay" to also install the
; Virtual Display Driver, so remote desktop has a screen to show.

[Setup]
AppId={{8D6B4F3A-5A9E-4B1C-9E2F-1C4D7A8B9E01}
AppName=Z9 Control Center RMM Agent
AppVersion=5.41.0
AppPublisher=Z9 Control Center
DefaultDirName={autopf}\LAN-NOC-Agent
DefaultGroupName=Z9 Control Center Agent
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
Source: "..\..\lannoc-agent.ico"; DestDir: "{app}"; DestName: "lannoc-agent.ico"; Flags: ignoreversion skipifsourcedoesntexist

[Dirs]
; Created here so the permission step below has a folder to lock down on a fresh install too.
Name: "{commonappdata}\LAN-NOC-Agent"

[Registry]
Root: HKLM; Subkey: "SOFTWARE\LAN-NOC\Agent"; ValueType: dword; ValueName: "ShowTrayIcon"; ValueData: "1"; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\LAN-NOC\Agent"; ValueType: string; ValueName: "IconPath"; ValueData: "{app}\lannoc-agent.ico"
Root: HKLM; Subkey: "SOFTWARE\LAN-NOC\Agent"; ValueType: string; ValueName: "ServerUrl"; ValueData: "{param:SERVER|http://127.0.0.1:8765}"
Root: HKLM; Subkey: "SOFTWARE\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "LANNOCAgentTray"; ValueData: "conhost.exe --headless ""{app}\lannoc-agent.exe"" tray"; Flags: uninsdeletevalue

[Run]
; config.json holds the agent token: SYSTEM and Administrators only. SIDs, since group names are localized.
Filename: "{sys}\icacls.exe"; Parameters: """{commonappdata}\LAN-NOC-Agent"" /inheritance:r /grant:r ""*S-1-5-18:(OI)(CI)F"" ""*S-1-5-32-544:(OI)(CI)F"""; Flags: runhidden waituntilterminated
Filename: "{app}\lannoc-agent.exe"; Parameters: "enroll --server ""{param:SERVER|http://127.0.0.1:8765}"" --token ""{param:TOKEN|}"" --config ""{commonappdata}\LAN-NOC-Agent\config.json"""; Flags: runhidden waituntilterminated; Check: HasEnrollToken
Filename: "{sys}\sc.exe"; Parameters: "create LANNOCAgent binPath= ""\""{app}\lannoc-agent.exe\"" run --config \""{commonappdata}\LAN-NOC-Agent\config.json\"""" start= auto DisplayName= ""Z9 Control Center RMM Agent"""; Flags: runhidden waituntilterminated
Filename: "{sys}\sc.exe"; Parameters: "failure LANNOCAgent reset= 86400 actions= restart/5000/restart/10000/restart/30000"; Flags: runhidden waituntilterminated
Filename: "{sys}\sc.exe"; Parameters: "failureflag LANNOCAgent 1"; Flags: runhidden waituntilterminated
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN LANNOCAgent /F"; Flags: runhidden waituntilterminated
Filename: "{sys}\sc.exe"; Parameters: "start LANNOCAgent"; Flags: runhidden waituntilterminated
Filename: "{sys}\WindowsPowerShell\v1.0\powershell.exe"; Parameters: "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File ""{app}\install-virtual-display.ps1"""; StatusMsg: "Installing the virtual display..."; Flags: runhidden waituntilterminated; Tasks: virtualdisplay

[UninstallRun]
Filename: "{sys}\sc.exe"; Parameters: "stop LANNOCAgent"; Flags: runhidden waituntilterminated
Filename: "{sys}\sc.exe"; Parameters: "delete LANNOCAgent"; Flags: runhidden waituntilterminated

[Code]
function HasEnrollToken: Boolean;
begin
  Result := ExpandConstant('{param:TOKEN|}') <> '';
end;
