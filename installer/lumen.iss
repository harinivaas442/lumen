; Lumen Face Unlock - Inno Setup script
; Build:  ISCC.exe /DMyAppVersion=1.15 installer\lumen.iss
; Expects (relative to this file):
;   ..\app\dist\Lumen\*                              (PyInstaller output)
;   ..\provider\build\Release\LumenProvider.dll       (credential provider)
;   assets\lumen.ico, assets\wizard.bmp, assets\wizard_small.bmp   (make_assets.py)

#ifndef MyAppVersion
  #define MyAppVersion "1.15"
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
WelcomeLabel2=Lumen lets you unlock your PC with your face, right on the Windows lock screen.%n%nAfter installing, a short setup will ask for your Windows password and scan your face.%n%nTip: create a System Restore point first, and keep your password handy.

[Files]
Source: "..\app\dist\Lumen\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\provider\build\Release\LumenProvider.dll"; DestDir: "{app}"; Flags: ignoreversion restartreplace uninsrestartdelete

[Icons]
Name: "{autoprograms}\Lumen"; Filename: "{app}\Lumen.exe"

[Registry]
; COM registration of the credential provider (64-bit view)
Root: HKLM; Subkey: "SOFTWARE\Classes\CLSID\{#ProviderGuid}"; ValueType: string; ValueData: "Lumen Face Unlock"; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\Classes\CLSID\{#ProviderGuid}\InprocServer32"; ValueType: string; ValueData: "{app}\LumenProvider.dll"; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\Classes\CLSID\{#ProviderGuid}\InprocServer32"; ValueType: string; ValueName: "ThreadingModel"; ValueData: "Apartment"
; Tell Windows' sign-in UI to load it
Root: HKLM; Subkey: "SOFTWARE\Microsoft\Windows\CurrentVersion\Authentication\Credential Providers\{#ProviderGuid}"; ValueType: string; ValueData: "Lumen Face Unlock"; Flags: uninsdeletekey
; Remove this user's per-account tile marker on uninstall
Root: HKCU; Subkey: "Software\Lumen"; ValueType: dword; ValueName: "FaceUnlockEnabled"; ValueData: "0"; Flags: uninsdeletevalue
; Start the background agent at sign-in (the setup app also manages this)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Lumen"; ValueData: """{app}\Lumen.exe"" --agent"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\Lumen.exe"; Description: "Set up Face Unlock now"; Flags: nowait postinstall skipifsilent runasoriginaluser

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM Lumen.exe"; Flags: runhidden; RunOnceId: "KillLumen"
