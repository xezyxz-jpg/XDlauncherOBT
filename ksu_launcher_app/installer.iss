#define MyAppName "XDlauncher"
#define MyAppVersion GetEnv("XDLAUNCHER_VERSION")
#if MyAppVersion == ""
  #define MyAppVersion "1.0.0"
#endif
#define MyAppExeName "XDlauncher.exe"

[Setup]
AppId={{A21E1F44-8D4C-4D9A-8E1D-9F4C4E31A001}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=XDlauncher
DefaultDirName={autopf}\XDlauncher
DefaultGroupName=XDlauncher
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=XDlauncher-Setup
SetupIconFile=view\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные значки:"; Flags: checkedonce

[Files]
Source: "ksu_launcher_app\dist\XDlauncher.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\XDlauncher"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\XDlauncher"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить XDlauncher"; Flags: postinstall nowait skipifsilent
