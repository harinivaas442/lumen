; Lumen Face Unlock - Inno Setup script
; Build: ISCC.exe /DMyAppVersion=1.21 installer\\lumen.iss
; Expects the PyInstaller app, scanner, provider DLL and generated artwork.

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
DefaultDirName={autopf}\\Lumen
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
WizardImageFile=assets\\wizard.bmp
WizardSmallImageFile=assets\\wizard_small.bmp
SetupIconFile=assets\\lumen.ico
UninstallDisplayIcon={app}\\Lumen.exe
CloseApplications=force
RestartApplications=no

[Messages]
WelcomeLabel1=Welcome to Lumen
WelcomeLabel2=Lumen adds an experimental RGB webcam face sign-in option to the Windows sign-in screen.%n%nThis installer includes a short first-time guide. After installation, Lumen opens so you can verify your account, enroll your face and test recognition.%n%nKeep your Windows password available. Your normal Windows sign-in methods remain important.

[Files]
Source: "..\\app\\dist\\Lumen\\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\\app\\dist\\LumenScanner\\*"; DestDir: "{app}\\scanner"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\\provider\\build\\Release\\LumenProvider.dll"; DestDir: "{app}"; Flags: ignoreversion restartreplace uninsrestartdelete

[Dirs]
; Shared biometric/authentication data is ACL-restricted after files are installed.
Name: "{commonappdata}\\Lumen"
Name: "{commonappdata}\\Lumen\\data"
Name: "{commonappdata}\\Lumen\\users"
Name: "{commonappdata}\\Lumen\\guard"

[UninstallDelete]
Type: filesandordirs; Name: "{commonappdata}\\Lumen"

[Icons]
Name: "{autoprograms}\\Lumen"; Filename: "{app}\\Lumen.exe"

[Registry]
; COM registration of the credential provider (64-bit view)
Root: HKLM; Subkey: "SOFTWARE\\Classes\\CLSID\\{#ProviderGuid}"; ValueType: string; ValueData: "Lumen Face Unlock"; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\\Classes\\CLSID\\{#ProviderGuid}\\InprocServer32"; ValueType: string; ValueData: "{app}\\LumenProvider.dll"; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\\Classes\\CLSID\\{#ProviderGuid}\\InprocServer32"; ValueType: string; ValueName: "ThreadingModel"; ValueData: "Apartment"
Root: HKLM; Subkey: "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Authentication\\Credential Providers\\{#ProviderGuid}"; ValueType: string; ValueData: "Lumen Face Unlock"; Flags: uninsdeletekey
; Remove the obsolete background auto-start entry from older versions.
Root: HKCU; Subkey: "Software\\Microsoft\\Windows\\CurrentVersion\\Run"; ValueType: none; ValueName: "Lumen"; Flags: deletevalue

[Run]
Filename: "{app}\\Lumen.exe"; Description: "Open Lumen and start first-time setup"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{sys}\\taskkill.exe"; Parameters: "/F /IM Lumen.exe"; Flags: runhidden; RunOnceId: "KillLumen"

[Code]
var
  LumenGuidePage: TWizardPage;

procedure AddGuideText(const CaptionText: String; TopPos, TextHeight: Integer; IsHeading: Boolean);
var
  Item: TNewStaticText;
begin
  Item := TNewStaticText.Create(WizardForm);
  Item.Parent := LumenGuidePage.Surface;
  Item.Left := ScaleX(0);
  Item.Top := ScaleY(TopPos);
  Item.Width := LumenGuidePage.SurfaceWidth;
  Item.Height := ScaleY(TextHeight);
  Item.AutoSize := False;
  Item.WordWrap := True;
  Item.Caption := CaptionText;
  if IsHeading then
  begin
    Item.Font.Style := [fsBold];
    Item.Font.Size := 10;
  end;
end;

procedure InitializeWizard;
begin
  LumenGuidePage := CreateCustomPage(
    wpWelcome,
    'Your first-time setup guide',
    'A few quick checks will make your Lumen setup smoother.');

  AddGuideText('1. Have your Windows account password ready', 8, 34, True);
  AddGuideText('Lumen asks you to verify the password for the Windows account you are setting up. Do not continue if you do not know that password.', 32, 42, False);

  AddGuideText('2. Connect and check your webcam', 82, 24, True);
  AddGuideText('Use a working RGB webcam. Position it at eye level in a well-lit room. Lumen does not require an infrared camera.', 106, 42, False);

  AddGuideText('3. Install, then complete the Lumen setup', 156, 24, True);
  AddGuideText('After installation, leave “Open Lumen and start first-time setup” selected. Lumen will guide you through account verification, face enrollment and a recognition test.', 180, 48, False);

  AddGuideText('4. Keep your normal Windows sign-in available', 236, 24, True);
  AddGuideText('Lumen adds an experimental face sign-in option; it does not replace Windows Hello. Keep your PIN or password working. Test lock-screen sign-in in a virtual machine first, and create a restore point before changing sign-in settings.', 260, 56, False);
end;

function LockDownSharedData: Boolean;
var
  DataRoot, UserName, UserDomain: String;
  ResultCode: Integer;
begin
  Result := False;
  UserName := GetUserNameString;
  UserDomain := GetEnv('USERDOMAIN');
  if UserDomain <> '' then
    UserName := UserDomain + '\\' + UserName;
  if UserName = '' then
  begin
    Log('Lumen security setup failed: could not determine installing user account.');
    Exit;
  end;

  DataRoot := ExpandConstant('{commonappdata}\\Lumen');
  if not Exec(ExpandConstant('{sys}\\icacls.exe'),
    '"' + DataRoot +
    '" /inheritance:r /remove:g *S-1-5-32-545 *S-1-5-11' +
    ' /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F"' +
    ' "' + UserName + ':(OI)(CI)M" /T /C',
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
var
  DataRoot: String;
begin
  if CurStep = ssInstall then
  begin
    DataRoot := ExpandConstant('{commonappdata}\\Lumen');
    if not ForceDirectories(DataRoot + '\\data') or
       not ForceDirectories(DataRoot + '\\users') or
       not ForceDirectories(DataRoot + '\\guard') then
      RaiseException(
        'Lumen could not create its shared sign-in data folders. ' +
        'Setup has been stopped before registering the sign-in provider.');

    if not LockDownSharedData then
      RaiseException(
        'Lumen could not secure its shared sign-in data folder. ' +
        'Setup has been stopped before registering the sign-in provider. ' +
        'Run the installer again as an administrator.');
  end;
end;
