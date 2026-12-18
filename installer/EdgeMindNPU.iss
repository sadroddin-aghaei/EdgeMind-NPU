; EdgeMind NPU - Inno Setup script (built by .github/workflows/release.yml)
; Local build:  iscc /DAppVersion=1.1.0 installer\EdgeMindNPU.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{8E1F5B6C-3A44-4C0D-9B7E-2D5A61C0E9A7}
AppName=EdgeMind NPU
AppVersion={#AppVersion}
AppPublisher=Sadroddin Aghaei
AppPublisherURL=https://github.com/sadroddin-aghaei/EdgeMind-NPU
AppSupportURL=https://github.com/sadroddin-aghaei/EdgeMind-NPU/issues
AppUpdatesURL=https://github.com/sadroddin-aghaei/EdgeMind-NPU/releases
DefaultDirName={autopf}\EdgeMind NPU
DefaultGroupName=EdgeMind NPU
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=EdgeMindNPU-{#AppVersion}-win-x64-setup
SetupIconFile=..\icons\app.ico
UninstallDisplayIcon={app}\EdgeMindNPU.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; 64-bit Windows only: PySide6, OpenVINO and llama.cpp provide no 32-bit builds
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Installs for the current user by default (no admin prompt); the user may choose "all users"
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "..\dist\EdgeMindNPU\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\EdgeMind NPU"; Filename: "{app}\EdgeMindNPU.exe"
Name: "{autodesktop}\EdgeMind NPU"; Filename: "{app}\EdgeMindNPU.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\EdgeMindNPU.exe"; Description: "Launch EdgeMind NPU"; Flags: nowait postinstall skipifsilent

; User data (chats, models, settings in %APPDATA%\EdgeMindNPU) is intentionally NOT removed on uninstall.
