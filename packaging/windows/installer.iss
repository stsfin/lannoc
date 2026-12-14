; LAN NOC desktop installer (Inno Setup 6). Built by packaging/windows/build.ps1 in CI.
;   ISCC /DAppVersion=5.9.0 /DSourceRoot=<repo root> installer.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceRoot
  #define SourceRoot "..\.."
#endif

[Setup]
; Keep AppId stable forever: it is how upgrades find the existing install.
AppId={{8F6C3B52-6B1E-4C1D-9F3A-5A7E2C1D9B40}
AppName=LAN NOC
AppVersion={#AppVersion}
AppVerName=LAN NOC {#AppVersion}
AppPublisher=LAN NOC
AppPublisherURL=https://github.com/stsfin/lannoc
AppSupportURL=https://github.com/stsfin/lannoc/issues
DefaultDirName={autopf}\LAN NOC
DefaultGroupName=LAN NOC
DisableProgramGroupPage=yes
OutputDir={#SourceRoot}\dist-installer
OutputBaseFilename=LAN-NOC-Setup-{#AppVersion}
SetupIconFile={#SourceRoot}\lannoc-agent.ico
UninstallDisplayIcon={app}\LAN-NOC.exe
LicenseFile={#SourceRoot}\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Per-user install by default (no UAC prompt); the user may choose all-users in the dialog.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "Start LAN NOC in the background when I sign in"; Flags: unchecked

[Files]
Source: "{#SourceRoot}\dist\LAN-NOC\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Drop the previous version's bundled modules so removed files cannot linger after an upgrade.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\LAN NOC"; Filename: "{app}\LAN-NOC.exe"
Name: "{group}\LAN NOC data folder"; Filename: "{localappdata}\LAN NOC"
Name: "{group}\{cm:UninstallProgram,LAN NOC}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\LAN NOC"; Filename: "{app}\LAN-NOC.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "LAN NOC"; ValueData: """{app}\LAN-NOC.exe"" --no-browser"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\LAN-NOC.exe"; Description: "{cm:LaunchProgram,LAN NOC}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM LAN-NOC.exe"; Flags: runhidden; RunOnceId: "StopLanNoc"

; User data in %LOCALAPPDATA%\LAN NOC (topology, settings, PIN) is intentionally kept on uninstall.

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Rc: Integer;
begin
  // Stop a running instance so its files can be replaced during an upgrade.
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM LAN-NOC.exe', '', SW_HIDE, ewWaitUntilTerminated, Rc);
  Result := '';
end;
