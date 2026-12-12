#define AppTitle "小米标签打印机 /米家标签打印机 电脑端打印软件"
#define AppExe "MijiaLabelStudio.exe"
#define ProjectURL "https://github.com/LUMEN-Commune/MijiaLabelStudio"
#define ReleaseDir "..\dist\MijiaLabelStudio"
#define AppVer GetStringFileInfo(AddBackslash(SourcePath) + ReleaseDir + "\" + AppExe, "ProductVersion")
#if AppVer == ""
  #error Run build_release.py before compiling the installer.
#endif

[Setup]
AppId={{CE3171BB-EE97-4588-844D-1EA405F8F9C6}
AppName={#AppTitle}
AppVersion={#AppVer}
AppPublisher=LUMEN-Commune
AppPublisherURL={#ProjectURL}
AppSupportURL={#ProjectURL}/issues
AppUpdatesURL={#ProjectURL}/releases
VersionInfoDescription={#AppTitle}
VersionInfoVersion={#AppVer}.0
VersionInfoProductName=标签工坊
DefaultDirName={localappdata}\Programs\MijiaLabelStudio
DefaultGroupName=标签工坊
DisableProgramGroupPage=yes
AllowNoIcons=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupArchitecture=x64
MinVersion=10.0.22000
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName=标签工坊 · 米家标签打印机 {#AppVer}
OutputDir=..\dist
OutputBaseFilename=MijiaLabelStudio-{#AppVer}-Setup-x64
WizardStyle=modern dynamic
Compression=lzma2/normal
SolidCompression=yes
DisableDirPage=no
CloseApplications=no
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "zhcn"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式"

[Files]
Source: "{#ReleaseDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\标签工坊"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Comment: "{#AppTitle}"
Name: "{group}\示例模板"; Filename: "{app}\示例模板"
Name: "{userdesktop}\标签工坊 · 米家标签打印机"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon; Comment: "{#AppTitle}"

[Run]
Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Description: "启动标签工坊"; Flags: postinstall nowait skipifsilent
