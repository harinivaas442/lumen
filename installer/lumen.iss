; Lumen Face Unlock - Inno Setup script
; Build:  ISCC.exe /DMyAppVersion=1.20 installer\lumen.iss
; Expects (relative to this file):
;   ..\app\dist\Lumen\*                              (PyInstaller output)
;   ..\provider\build\Release\LumenProvider.dll       (credential provider)
;   assets\lumen.ico, assets\wizard.bmp, assets\wizard_small.bmp   (make_assets.py)

#ifndef MyAppVersion
  #define MyAppVersion "1.21"
#endif
#define MyAppName "Lumen"
#define ProviderGuid "{{4EAE7EC7-08EE-4F6E-A902-73D78898180D}"

[Setup]
AppId={{B6D3A0C2-2F0E-4D6B-9C1A-5A5D8E2F7A11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Lumen
DefaultDirName={autopf}\Lumen
DefaultGroupName=Lumen
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=Output
OutputBaseFilename=Lumen-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
WizardImageFile=assets\wizard.bmp
WizardSmallImageFile=assets\wizard_small.bmp
SetupIconFile=assets\lumen.ico
UninstallDisplayIcon={app}\Lumen.exe
CloseApplications=force
RestartApplications=no

[Messages]
WelcomeLabel1=Welcome to Lumen
WelcomeLabel2=Lumen lets you unlock your PC with your face, right on the Windows sign-in screen - including after a restart.%n%nAfter installing, a short setup will ask for your Windows password and scan your face.%n%nTip: create a System Restore point first, and keep your password handy.

[Files]
Source: "..\app\dist\Lumen\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\app\dist\LumenScanner\*"; DestDir: "{app}\scanner"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\provider\build\Release\LumenProvider.dll"; DestDir: "{app}"; Flags: ignoreversion restartreplace uninsrestartdelete

[Dirs]
; Shared biometric/authentication data is ACL-restricted after files are installed.
; Do not grant Users or Authenticated Users write access: the machine-DPAPI
; credential blob must only be readable by SYSTEM, Administrators and this user.
Name: "{commonappdata}\Lumen"
Name: "{commonappdata}\Lumen\data"
Name: "{commonappdata}\Lumen\users"
Name: "{commonappdata}\Lumen\guard"

[UninstallDelete]
Type: filesandordirs; Name: "{commonappdata}\Lumen"

[Icons]
Name: "{autoprograms}\Lumen"; Filename: "{app}\Lumen.exe"

[Registry]
; COM registration of the credential provider (64-bit view)
Root: HKLM; Subkey: "SOFTWARE\Classes\CLSID\{#ProviderGuid}"; ValueType: string; ValueData: "Lumen Face Unlock"; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\Classes\CLSID\{#ProviderGuid}\InprocServer32"; ValueType: string; ValueData: "{app}\LumenProvider.dll"; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\Classes\CLSID\{#ProviderGuid}\InprocServer32"; ValueType: string; ValueName: "ThreadingModel"; ValueData: "Apartment"
; Tell Windows' sign-in UI to load it
Root: HKLM; Subkey: "SOFTWARE\Microsoft\Windows\CurrentVersion\Authentication\Credential Providers\{#ProviderGuid}"; ValueType: string; ValueData: "Lumen Face Unlock"; Flags: uninsdeletekey
; Lumen <= 1.19 started a background app at sign-in. It is no longer needed: the
; lock screen now starts its own scanner. Remove the old auto-start entry.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Lumen"; Flags: deletevalue

[Run]
Filename: "{app}\Lumen.exe"; Description: "Set up Face Unlock now"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM Lumen.exe"; Flags: runhidden; RunOnceId: "KillLumen"


[Code]
function GetCurrentUserSid: String;
var
  TempPath, Output: String;
  ResultCode, Delimiter1, Delimiter2: Integer;
begin
  Result := '';
  TempPath := ExpandConstant('{tmp}\lumen-whoami.txt');
  if Exec(ExpandConstant('{sys}\cmd.exe'),
    '/C whoami /user /fo csv /nh > "' + TempPath + '"',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    if (ResultCode = 0) and LoadStringFromFile(TempPath, Output) then
    begin
      Delimiter1 := Pos('","', Output);
      if Delimiter1 > 0 then
      begin
        Output := Copy(Output, Delimiter1 + 3, Length(Output));
        Delimiter2 := Pos('","', Output);
        if Delimiter2 > 0 then
          Result := Copy(Output, 1, Delimiter2 - 1);
      end;
    end;
  end;
  if Pos('S-1-', Result) <> 1 then
    Result := '';
end;

function LockDownSharedData: Boolean;
var
  DataRoot, UserSid: String;
  ResultCode: Integer;
begin
  Result := False;
  UserSid := GetCurrentUserSid;
  if UserSid = '' then
  begin
    Log('Lumen security setup failed: could not determine installing user SID.');
    Exit;
  end;

  DataRoot := ExpandConstant('{commonappdata}\Lumen');
  if not Exec(ExpandConstant('{sys}\icacls.exe'),
    '"' + DataRoot +
    '" /inheritance:r /remove:g *S-1-5-32-545 *S-1-5-11' +
    ' /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"' +
    ' "*' + UserSid + ':(OI)(CI)M" /T /C',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    Log('Lumen security setup failed: could not start icacls.');
    Exit;
  end;

  if ResultCode <> 0 then
  begin
    Log(Format('Lumen security setup failed: icacls exit code %d.', [ResultCode]));
    Exit;
  end;

  Result := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if not LockDownSharedData then
      RaiseException(
        'Lumen could not secure its shared sign-in data folder. ' +
        'Setup has been stopped to avoid exposing your saved Windows credential. ' +
        'Run the installer again as an administrator.');
  end;
end;
