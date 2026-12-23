; The setup: installs dist\Gestura for the current user, without administrator rights.
; Built by installer\build.py --package, which passes the version.
#ifndef Version
  #error Pass /DVersion=x.y.z
#endif

[Setup]
AppId={{6A0C5D5E-3B0E-4C36-9A55-7D1B8F2E4C11}
AppName=Gestura
AppVersion={#Version}
AppPublisher=Mohamed Ali CHOUIKH
AppPublisherURL=https://github.com/DalyChouikh/gestura
AppSupportURL=https://github.com/DalyChouikh/gestura/issues
DefaultDirName={autopf}\Gestura
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
DisableDirPage=auto
DisableReadyPage=yes
OutputBaseFilename=Gestura-{#Version}-setup
SetupIconFile=..\src\gestura\ui\assets\gestura.ico
UninstallDisplayIcon={app}\Gestura.exe
WizardStyle=modern dynamic
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; 1.0.0 and 1.0.1 kept running without a window after it was closed, and such an app doesn't end when asked to.
CloseApplications=force

[Tasks]
Name: desktop; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; An update must not leave the last version's libraries beside the new ones.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Gestura\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Gestura"; Filename: "{app}\Gestura.exe"
Name: "{autodesktop}\Gestura"; Filename: "{app}\Gestura.exe"; Tasks: desktop

[UninstallRun]
; It may be beside the clock.
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM Gestura.exe"; Flags: runhidden; RunOnceId: "End"

[Run]
Filename: "{app}\Gestura.exe"; Description: "{cm:LaunchProgram,Gestura}"; Flags: nowait postinstall skipifsilent
