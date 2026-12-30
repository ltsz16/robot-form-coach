; Inno Setup script:  iscc /DAppVersion=0.1.0 packaging\windows.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
; Never change AppId: it is how an update finds the installed copy
AppId={{6B0E3B5E-3E0C-4C1B-9D53-9A6E2F7C41D8}
AppName=FormCoach
AppVersion={#AppVersion}
AppPublisherURL=https://github.com/ltsz16/robot-form-coach
DefaultDirName={autopf}\FormCoach
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\out
OutputBaseFilename=FormCoach-Windows-Setup
UninstallDisplayIcon={app}\FormCoach.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: desktopicon; Description: "Create a &desktop shortcut"

[InstallDelete]
; clear files left over from the previous version
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\FormCoach\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\FormCoach"; Filename: "{app}\FormCoach.exe"
Name: "{autodesktop}\FormCoach"; Filename: "{app}\FormCoach.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\FormCoach.exe"; Description: "Start FormCoach"; Flags: nowait postinstall skipifsilent
