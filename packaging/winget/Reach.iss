; Inno Setup script for the Reach Windows installer.
;
; Compile it with the Inno Setup command-line compiler:
;
;   ISCC.exe packaging\winget\Reach.iss
;
; Every path below is relative to the directory that holds this script, so the
; script can be compiled from any working directory. The paths assume the
; release preset `reach-release-x64`:
;
;   ../../dist/reach-release-x64/bin      the installed application tree
;   ../../dist/reach-release-x64/assets   the shipped fonts and images
;   ../../build/reach-release-x64/packaging/reach.ico   the generated icon
;
; The icon is generated from assets/images/logo.svg by
; packaging/winget/generate_installer_icon.py and is never committed: the
; repository keeps generated files out of version control.
;
; The version in this script is the release version. `lint/check_version.py`
; fails the build when it disagrees with the CMake project version, the vcpkg
; manifest version, or the Windows Package Manager manifest version.

#define MyAppName "Reach"
#define MyAppPublisher "zuudevs"
#define MyAppURL "https://github.com/zuudevs/reach"
#define MyAppVersion "0.1.0"
#define MyAppExeName "reach.exe"
#define MyReleasePreset "reach-release-x64"

[Setup]
; The App Id names the Add or Remove Programs entry. Inno Setup appends
; "_is1" to it, so the uninstall registry key is "zuudevs_Reach_is1" and
; the Windows Package Manager manifest has to use that name as its
; ProductCode.
AppId=zuudevs_Reach
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\Reach
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Install per user so the package never needs an elevated prompt. The
; Windows Package Manager passes /CURRENTUSER, which the override list
; below allows. Only the command line override is listed, so neither an
; interactive nor an unattended install can ever elevate.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
OutputDir=..\..\dist\{#MyReleasePreset}\release
OutputBaseFilename=Reach-{#MyAppVersion}-x64-setup
SetupIconFile=..\..\build\{#MyReleasePreset}\packaging\reach.ico
UninstallDisplayIcon={app}\assets\images\reach.ico
UninstallDisplayName={#MyAppName}
LicenseFile=..\..\LICENSE
VersionInfoVersion={#MyAppVersion}
VersionInfoDescription={#MyAppName} installer
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\{#MyReleasePreset}\bin\*"; DestDir: "{app}\bin"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\dist\{#MyReleasePreset}\assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs createallsubdirs
; The application executable carries no icon resource, so the icon is shipped
; as a file and used for the shortcut and the Add or Remove Programs entry.
Source: "..\..\build\{#MyReleasePreset}\packaging\reach.ico"; DestDir: "{app}\assets\images"; Flags: ignoreversion

[Icons]
; Reach resolves its fonts and images relative to the current working
; directory, so the shortcut has to start the application from the bin folder.
Name: "{group}\{#MyAppName}"; Filename: "{app}\bin\{#MyAppExeName}"; WorkingDir: "{app}\bin"; IconFilename: "{app}\assets\images\reach.ico"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\bin\{#MyAppExeName}"; WorkingDir: "{app}\bin"; IconFilename: "{app}\assets\images\reach.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\bin\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; WorkingDir: "{app}\bin"; Flags: nowait postinstall skipifsilent
