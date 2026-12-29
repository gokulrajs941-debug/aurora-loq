; Builds AuroraLOQ-Setup.exe:  iscc /DVersion=2.0.0 installer\aurora.iss
#ifndef Version
  #define Version "0.0.0"
#endif
#define Exe "Aurora LOQ.exe"

[Setup]
AppId={{B0B8B6C5-6C5E-4A0E-9D53-2F6E4B7F3A91}
AppName=Aurora LOQ
AppVersion={#Version}
AppPublisher=Aurora LOQ
AppPublisherURL=https://github.com/gokulrajs941-debug/aurora-loq
DefaultDirName={autopf}\Aurora LOQ
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
DisableDirPage=no
SetupIconFile=aurora.ico
UninstallDisplayIcon={app}\{#Exe}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no
OutputDir=..\dist
OutputBaseFilename=AuroraLOQ-Setup

[Tasks]
Name: startup; Description: "Start with Windows, hidden next to the clock"
Name: desktop; Description: "Add an icon to the desktop"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Aurora LOQ\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\Aurora LOQ"; Filename: "{app}\{#Exe}"
Name: "{userdesktop}\Aurora LOQ"; Filename: "{app}\{#Exe}"; Tasks: desktop
; The same name as the shortcut of the older version, so it takes its place.
Name: "{userstartup}\Aurora LOQ"; Filename: "{app}\{#Exe}"; Parameters: "--no-window"; Tasks: startup

[Run]
Filename: "{app}\{#Exe}"; Description: "Open Aurora LOQ"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#Exe}"; Parameters: "--no-window"; Flags: nowait; Check: QuietStart
Filename: "{app}\{#Exe}"; Flags: nowait; Check: OpenStart

[UninstallRun]
Filename: "{app}\{#Exe}"; Parameters: "--quit"; RunOnceId: "Quit"

[Code]
function OpenStart: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:show|0}') = '1');
end;

function QuietStart: Boolean;
begin
  Result := WizardSilent and not OpenStart;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  if FileExists(ExpandConstant('{app}\{#Exe}')) then
    Exec(ExpandConstant('{app}\{#Exe}'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := '';
end;
