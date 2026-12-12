; LAN NOC Native Rust RMM Agent — Windows Service Silent Installer (Inno Setup 6)
; Supports GPO / Intune unattended deployment:
;   LAN-NOC-Agent-Setup.exe /VERYSILENT /NORESTART /SERVER="https://noc.example.com" /TOKEN="lnrmm_enr_..."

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

[Files]
Source: "..\target\x86_64-pc-windows-msvc\release\lannoc-agent.exe"; DestDir: "{app}"; Flags: ignoreversion

[Run]
Filename: "{app}\lannoc-agent.exe"; Parameters: "enroll --server ""{param:SERVER|http://127.0.0.1:8765}"" --token ""{param:TOKEN|}"" --config ""{commonappdata}\LAN-NOC-Agent\config.json"""; Flags: runhidden waituntilterminated; Check: HasEnrollToken
Filename: "sc.exe"; Parameters: "create LANNOCAgent binPath= ""\""{app}\lannoc-agent.exe\"" run --config \""{commonappdata}\LAN-NOC-Agent\config.json\"""" start= auto DisplayName= ""LAN NOC Zero-Trust RMM Agent"""; Flags: runhidden waituntilterminated
Filename: "sc.exe"; Parameters: "start LANNOCAgent"; Flags: runhidden waituntilterminated

[UninstallRun]
Filename: "sc.exe"; Parameters: "stop LANNOCAgent"; Flags: runhidden waituntilterminated
Filename: "sc.exe"; Parameters: "delete LANNOCAgent"; Flags: runhidden waituntilterminated

[Code]
function HasEnrollToken: Boolean;
begin
  Result := ExpandConstant('{param:TOKEN|}') <> '';
end;
