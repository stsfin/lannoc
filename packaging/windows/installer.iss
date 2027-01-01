; Z9 Control Center desktop installer (Inno Setup 6). Built by packaging/windows/build.ps1 in CI.
;   ISCC /DAppVersion=5.9.0 /DSourceRoot=<repo root> installer.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceRoot
  #define SourceRoot "..\.."
#endif

[Setup]
; Keep AppId stable forever: it is how upgrades find the existing install. An installation from before 5.41 also keeps
; its folder, LAN-NOC.exe, its start menu group and its entries (IsOld below); a new one gets the new names.
AppId={{8F6C3B52-6B1E-4C1D-9F3A-5A7E2C1D9B40}
AppName=Z9 Control Center
AppVersion={#AppVersion}
AppVerName=Z9 Control Center {#AppVersion}
AppPublisher=Z9 Control Center
AppPublisherURL=https://z9.fi
AppSupportURL=https://github.com/stsfin/lannoc/issues
DefaultDirName={autopf}\Z9 Control Center
DefaultGroupName=Z9 Control Center
DisableProgramGroupPage=yes
OutputDir={#SourceRoot}\dist-installer
; Every installed version looks for this name to update itself.
OutputBaseFilename=LAN-NOC-Setup-{#AppVersion}
SetupIconFile={#SourceRoot}\lannoc-agent.ico
UninstallDisplayIcon={app}\{code:ExeName}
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
Name: "autostart"; Description: "Start Z9 Control Center in the background when I sign in"; Flags: unchecked; Check: not IsServer

[Files]
Source: "{#SourceRoot}\dist\Z9\Z9.exe"; DestDir: "{app}"; Flags: ignoreversion; Check: not IsOld
Source: "{#SourceRoot}\dist\Z9\Z9.exe"; DestDir: "{app}"; DestName: "LAN-NOC.exe"; Flags: ignoreversion; Check: IsOld
Source: "{#SourceRoot}\dist\Z9\*"; DestDir: "{app}"; Excludes: "\Z9.exe"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Drop the previous version's bundled modules so removed files cannot linger after an upgrade.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{group}\{code:Title}"; Filename: "{app}\{code:ExeName}"
Name: "{group}\{code:Title} data folder"; Filename: "{code:DataFolder}"
Name: "{group}\{code:UninstallTitle}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{code:Title}"; Filename: "{app}\{code:ExeName}"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{code:Title}"; ValueData: """{app}\{code:ExeName}"" --no-browser"; Tasks: autostart; Flags: uninsdeletevalue; Check: not IsServer

[Run]
Filename: "{app}\{code:ExeName}"; Description: "{cm:LaunchProgram,Z9 Control Center}"; Flags: nowait postinstall skipifsilent; Check: not IsServer
Filename: "{code:StartPage}"; Description: "{cm:LaunchProgram,Z9 Control Center}"; Flags: shellexec nowait postinstall skipifsilent runasoriginaluser; Check: ServerRuns

[UninstallRun]
Filename: "{app}\{code:ExeName}"; Parameters: "--remove-service"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveService"; Check: IsServer
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM {code:ExeName}"; Flags: runhidden; RunOnceId: "StopZ9"

; User data (topology, settings, PIN) is intentionally kept on uninstall. See _default_data_dir in z9_win.py for its folder.

[Code]
const
  ServiceKey = 'SYSTEM\CurrentControlSet\Services\Z9ControlCenter';  // see z9_win_service.py

var
  WherePage, StoreCopyPage: TInputOptionWizardPage;
  Relaunched, ServiceFailed, CopiedFromStore: Boolean;

function ServiceExists: Boolean;
begin
  Result := RegKeyExists(HKEY_LOCAL_MACHINE, ServiceKey);
end;

function UserData: String;
begin
  Result := ExpandConstant('{localappdata}\LAN NOC');
  if not DirExists(Result) then Result := ExpandConstant('{localappdata}\Z9 Control Center');
end;

function StoreData: String;
begin
  Result := ExpandConstant('{param:STOREDATA|}');
  if Result = '' then Result := GetEnv('USERPROFILE') + '\Z9 Control Center';
end;

function HasStoreData: Boolean;
begin
  Result := FileExists(StoreData + '\topology.json');
end;

// One line of the service's own environment, such as PORT=8765.
function ServiceSetting(Name, Otherwise: String): String;
var
  All: String;
  At: Integer;
begin
  Result := Otherwise;
  if not RegQueryMultiStringValue(HKEY_LOCAL_MACHINE, ServiceKey, 'Environment', All) then Exit;
  All := #0 + All + #0;
  At := Pos(#0 + Name + '=', All);
  if At = 0 then Exit;
  Delete(All, 1, At + Length(Name) + 1);
  Result := Copy(All, 1, Pos(#0, All) - 1);
end;

function ServerData: String;
begin
  Result := ServiceSetting('DATA_DIR', ExpandConstant('{commonappdata}\Z9 Control Center'));
end;

// Unattended: /ALLUSERS /SERVER=1 (add /COPYSTORE=1 to copy Microsoft Store data). An update keeps what is there.
procedure InitializeWizard;
begin
  WherePage := CreateInputOptionPage(wpLicense, 'Where will Z9 be used?', 'Choose how Z9 Control Center runs on this computer.',
    'A server needs administrator rights: Windows asks for them, and this installer starts again. The map, accounts and settings of an '
    + 'installation that only you use (or the Microsoft Store version) can be copied to the server. Remove the old version afterwards in Windows settings.', True, False);
  WherePage.Add('Only on this computer, started by me');
  WherePage.Add('Server for the whole network: a Windows service that other computers and agents can reach');
  if ServiceExists or (ExpandConstant('{param:SERVER|0}') = '1') then
    WherePage.SelectedValueIndex := 1
  else
    WherePage.SelectedValueIndex := 0;

  StoreCopyPage := CreateInputOptionPage(WherePage.ID, 'Microsoft Store data found',
    'Move your existing Z9 Control Center data to the new server.',
    'This installer found a map from the Microsoft Store version in:' + #13#10 + StoreData + #13#10 + #13#10
    + 'Quit the Store version first. Copying brings your map, accounts, settings and endpoints to the server. Your Store data folder stays untouched as a backup.',
    False, False);
  StoreCopyPage.Add('Copy map, accounts and settings from the Microsoft Store version');
  StoreCopyPage.Values[0] := True;
end;

function IsServer: Boolean;
begin
  Result := IsAdminInstallMode and (WherePage.SelectedValueIndex = 1);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if PageID = StoreCopyPage.ID then
    Result := (not IsServer) or (not HasStoreData) or FileExists(ServerData + '\topology.json');
end;

function ServerRuns: Boolean;
begin
  Result := IsServer and not ServiceFailed;
end;

// The administrator who confirms can be somebody else: the folders of the user who started the installer are handed on.
function OldData: String;
begin
  CopiedFromStore := False;
  if HasStoreData and not FileExists(ServerData + '\topology.json') then
  begin
    if (ExpandConstant('{param:COPYSTORE|0}') = '1') or (not WizardSilent and StoreCopyPage.Values[0]) then
    begin
      Result := StoreData;
      CopiedFromStore := True;
      Exit;
    end;
  end;
  Result := ExpandConstant('{param:OLDDATA|}');
  if Result = '' then Result := UserData;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Rc: Integer;
begin
  Result := True;
  if (CurPageID = WherePage.ID) and (WherePage.SelectedValueIndex = 1) and not IsAdminInstallMode then
  begin
    Result := False;
    if WizardSilent then
      Log('A server needs /ALLUSERS.')
    else if ShellExec('', ExpandConstant('{srcexe}'), '/ALLUSERS /SERVER=1 /OLDDATA="' + UserData + '" /STOREDATA="' + StoreData + '"', '', SW_SHOWNORMAL, ewNoWait, Rc) then
    begin
      Relaunched := True;
      WizardForm.Close;
    end;
  end;
end;

procedure CancelButtonClick(CurPageID: Integer; var Cancel, Confirm: Boolean);
begin
  if Relaunched then Confirm := False;
end;

// On a new server the page for the first account, with its token filled in: nobody but an administrator may read the token.
function StartPage(Param: String): String;
var
  Token: AnsiString;
begin
  Result := 'http://127.0.0.1:' + ServiceSetting('PORT', '8765') + '/';
  if LoadStringFromFile(ServerData + '\setup-token.txt', Token) and (Trim(String(Token)) <> '') then
    Result := Result + 'setup.html#token=' + Trim(String(Token));
end;

// An installation from before 5.41: the program in its folder has the old name.
function IsOld: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\LAN-NOC.exe'));
end;

function ExeName(Param: String): String;
begin
  if IsOld then Result := 'LAN-NOC.exe' else Result := 'Z9.exe';
end;

function Title(Param: String): String;
begin
  if IsOld then Result := 'LAN NOC' else Result := 'Z9 Control Center';
end;

function UninstallTitle(Param: String): String;
begin
  Result := FmtMessage(CustomMessage('UninstallProgram'), [Title('')]);
end;

function DataFolder(Param: String): String;
begin
  if IsServer then Result := ExpandConstant('{commonappdata}\Z9 Control Center') else Result := UserData;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Rc: Integer;
begin
  // Stop a running instance so its files can be replaced during an upgrade.
  if IsServer then
  begin
    if ServiceExists then Exec(ExpandConstant('{sys}\net.exe'), 'stop Z9ControlCenter', '', SW_HIDE, ewWaitUntilTerminated, Rc);
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Z9.exe /IM LAN-NOC.exe', '', SW_HIDE, ewWaitUntilTerminated, Rc);
  end
  else
    Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM ' + ExeName(''), '', SW_HIDE, ewWaitUntilTerminated, Rc);
  Result := '';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Rc: Integer;
  Note, Why, Params, Src: String;
  Lines: TArrayOfString;
begin
  if (CurStep <> ssPostInstall) or not IsServer then Exit;
  Note := ExpandConstant('{tmp}\service.txt');
  Src := OldData;
  Params := '--install-service --tell "' + Note + '" --copy-from "' + Src + '"';
  if ExpandConstant('{param:PORT|}') <> '' then Params := Params + ' --port ' + ExpandConstant('{param:PORT|}');
  WizardForm.StatusLabel.Caption := 'Starting the service...';
  ServiceFailed := not Exec(ExpandConstant('{app}\') + ExeName(''), Params, '', SW_HIDE, ewWaitUntilTerminated, Rc) or (Rc <> 0);
  if not ServiceFailed then
  begin
    if CopiedFromStore then
      SuppressibleMsgBox(
        'Your map, accounts and settings were copied from the Microsoft Store version to the new server.' + #13#10 + #13#10
        + 'What is left to do:' + #13#10
        + '1. Point your RMM agents and paired phones to this server''s address.' + #13#10
        + '2. Remove the Microsoft Store version under Windows Settings -> Apps.',
        mbInformation, MB_OK, IDOK);
    Exit;
  end;
  if LoadStringsFromFile(Note, Lines) and (GetArrayLength(Lines) > 0) then Why := Lines[0];
  Log('The service was not set up: ' + Why);
  SuppressibleMsgBox('The program is installed, but not as a service: ' + Why, mbError, MB_OK, IDOK);
end;

// Unattended installations see that the service does not run.
function GetCustomSetupExitCode: Integer;
begin
  if ServiceFailed then Result := 1 else Result := 0;
end;
