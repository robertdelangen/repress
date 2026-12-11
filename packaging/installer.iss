; Inno Setup script for the Windows installer.
;   ISCC.exe /DAppVersion=0.1.0 packaging\installer.iss     (after PyInstaller has filled dist\Repress)
#define AppName "Repress"
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#ifndef AppUrl
  #define AppUrl "https://github.com/"
#endif

[Setup]
AppId={{8A7C2F4E-3B1D-4E2A-9C51-0F6D7E8B9A10}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Repress contributors
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename=Repress-{#AppVersion}-setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
SetupIconFile=repress.ico
UninstallDisplayIcon={app}\Repress.exe
LicenseFile=..\LICENSE
ShowLanguageDialog=auto
ChangesAssociations=yes
CloseApplications=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"

[CustomMessages]
en.ContextMenu=Add "Restore with Repress" to the right-click menu of audio files
nl.ContextMenu="Opknappen met Repress" toevoegen aan het rechtsklikmenu van audiobestanden
en.ContextVerb=Restore with Repress
nl.ContextVerb=Opknappen met Repress
en.NoWebView=Repress needs the Microsoft Edge WebView2 Runtime, which is missing on this PC. Setup will open Microsoft's download page; install the "Evergreen Bootstrapper", then start Repress.
nl.NoWebView=Repress heeft de Microsoft Edge WebView2 Runtime nodig, en die ontbreekt op deze pc. De installatie opent de downloadpagina van Microsoft; installeer de "Evergreen Bootstrapper" en start daarna Repress.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "contextmenu"; Description: "{cm:ContextMenu}"

[Files]
Source: "..\dist\Repress\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\Repress.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Repress.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\Repress"; ValueType: string; ValueName: ""; ValueData: "{cm:ContextVerb}"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\Repress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Repress.exe"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\Repress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.mp3\shell\Repress\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Repress.exe"" ""%1"""; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\Repress"; ValueType: string; ValueName: ""; ValueData: "{cm:ContextVerb}"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\Repress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Repress.exe"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\Repress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.flac\shell\Repress\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Repress.exe"" ""%1"""; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\Repress"; ValueType: string; ValueName: ""; ValueData: "{cm:ContextVerb}"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\Repress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Repress.exe"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\Repress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.wav\shell\Repress\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Repress.exe"" ""%1"""; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\Repress"; ValueType: string; ValueName: ""; ValueData: "{cm:ContextVerb}"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\Repress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Repress.exe"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\Repress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.aif\shell\Repress\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Repress.exe"" ""%1"""; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\Repress"; ValueType: string; ValueName: ""; ValueData: "{cm:ContextVerb}"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\Repress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Repress.exe"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\Repress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.aiff\shell\Repress\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Repress.exe"" ""%1"""; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\Repress"; ValueType: string; ValueName: ""; ValueData: "{cm:ContextVerb}"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\Repress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Repress.exe"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\Repress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.m4a\shell\Repress\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Repress.exe"" ""%1"""; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\Repress"; ValueType: string; ValueName: ""; ValueData: "{cm:ContextVerb}"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\Repress"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\Repress.exe"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\Repress"; ValueType: string; ValueName: "MultiSelectModel"; ValueData: "Player"; Tasks: contextmenu
Root: HKA; Subkey: "Software\Classes\SystemFileAssociations\.ogg\shell\Repress\command"; ValueType: string; ValueName: ""; ValueData: """{app}\Repress.exe"" ""%1"""; Tasks: contextmenu

[Run]
Filename: "{app}\Repress.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{userappdata}\Repress\instance.json"
Type: files; Name: "{userappdata}\Repress\instance.lock"

[Code]
function WebView2Present(): Boolean;
var
  v: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v) and (v <> '') and (v <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v) and (v <> '') and (v <> '0.0.0.0'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  code: Integer;
begin
  if (CurStep = ssPostInstall) and (not WebView2Present()) then
  begin
    MsgBox(CustomMessage('NoWebView'), mbInformation, MB_OK);
    ShellExec('open', 'https://developer.microsoft.com/microsoft-edge/webview2/', '', '', SW_SHOWNORMAL, ewNoWait, code);
  end;
end;
