; PulseDeck Studio 2.0 — Inno Setup Windows Installer Script
; Produces dist\PulseDeck-Setup.exe (includes PulseDeck Studio, Webcam App, Native PulseDeck Camera DLL & PulseDeck.apk)

#define MyAppName "PulseDeck"
#define MyAppVersion "2.0.0"
#define MyAppPublisher "PulseDeck"
#define MyAppURL "https://github.com/pulsedeck/PulseDeck"

[Setup]
AppId={{9B7C4E12-4F5A-4D3E-8E21-9C0A12345678}
AppName={#MyAppName} Studio
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=PulseDeck-Setup
SetupIconFile=..\assets\pulsedeck.ico
UninstallDisplayName=PulseDeck Studio
UninstallDisplayIcon={app}\PulseDeck\PulseDeck.exe
AppMutex=PulseDeckStudioMutex
CloseApplications=force
RestartApplications=no
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "registercam"; Description: "PulseDeck Virtual Camera für Discord / Zoom / Teams aktivieren (empfohlen)"; GroupDescription: "Webcam & Treiber:"

[Files]
Source: "..\dist\PulseDeck\*"; DestDir: "{app}\PulseDeck"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\PulseDeckWebcam\*"; DestDir: "{app}\PulseDeckWebcam"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\dist\PulseDeck.apk"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\Uninstall_PulseDeck.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\assets\PulseDeckCamera64.dll"; DestDir: "{app}\PulseDeck\assets"; Flags: ignoreversion

[Icons]
Name: "{group}\PulseDeck Studio"; Filename: "{app}\PulseDeck\PulseDeck.exe"
Name: "{group}\PulseDeck Webcam"; Filename: "{app}\PulseDeckWebcam\PulseDeckWebcam.exe"
Name: "{group}\PulseDeck Deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\PulseDeck Studio"; Filename: "{app}\PulseDeck\PulseDeck.exe"; Tasks: desktopicon

[Run]
Filename: "{sys}\regsvr32.exe"; Parameters: "/s ""{app}\PulseDeck\assets\PulseDeckCamera64.dll"""; Tasks: registercam; Flags: runhidden
Filename: "{app}\PulseDeck\PulseDeck.exe"; Description: "PulseDeck Studio jetzt starten"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "taskkill.exe"; Parameters: "/F /IM PulseDeck.exe"; Flags: runhidden; RunOnceId: "KillPulseDeckMain"
Filename: "taskkill.exe"; Parameters: "/F /IM PulseDeckWebcam.exe"; Flags: runhidden; RunOnceId: "KillPulseDeckCam"
Filename: "{sys}\regsvr32.exe"; Parameters: "/s /u ""{app}\PulseDeck\assets\PulseDeckCamera64.dll"""; Flags: runhidden; RunOnceId: "UnregisterPulseDeckCam"

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\PulseDeck"
Type: filesandordirs; Name: "{app}"
