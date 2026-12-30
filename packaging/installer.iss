; Inno Setup script for the Windows installer.
; Build:  ISCC /DAppVersion=1.2.0 packaging\installer.iss   (after PyInstaller)
;
; The user's contacts live in %LOCALAPPDATA%\phone-directory. This script never installs
; files there, and removes the folder only when the user chooses so while uninstalling.

#ifndef AppVersion
  #error Pass the version: /DAppVersion=x.y.z
#endif
#define AppName "Phone Directory"
#define AppExe "Phone Directory.exe"

[Setup]
; Never change AppId: Windows uses it to recognise an update of the same program.
AppId={{6E0B7C1B-6C0D-4C1E-9A53-2B7E3D0C5F41}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Ammar Banna
AppPublisherURL=https://github.com/Ammar-Banna/Contact-Business-Card-Manager
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; Setup and the uninstaller ask the user to close the app first (see app.py).
AppMutex=PhoneDirectoryIsRunning
SetupIconFile=..\assets\branding\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
OutputDir=..\dist\release
OutputBaseFilename=Phone-Directory-{#AppVersion}-Setup

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ar"; MessagesFile: "compiler:Languages\Arabic.isl"

[CustomMessages]
en.DataTitle=Keep your contacts?
ar.DataTitle=هل تريد الاحتفاظ بجهات الاتصال؟
en.DataText=Phone Directory was removed. Your contact files and settings are still in:%n%1%n%nDeleting them cannot be undone.
ar.DataText=أُزيل البرنامج. ما زالت ملفات جهات الاتصال والإعدادات في:%n%1%n%nلا يمكن التراجع عن حذفها.
en.DataKeep=Keep my contacts%nThey will be there if you install the program again.
ar.DataKeep=الاحتفاظ بجهات الاتصال%nستجدها كما هي إذا ثبّت البرنامج مرة أخرى.
en.DataDelete=Delete my contacts and settings%nPermanently removes the folder above.
ar.DataDelete=حذف جهات الاتصال والإعدادات%nيحذف المجلد أعلاه نهائيًا.
en.DataFailed=Some files could not be deleted. Remove this folder yourself:%n%1
ar.DataFailed=تعذر حذف بعض الملفات. احذف هذا المجلد بنفسك:%n%1

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Program files of the previous version only. Never add {app}\data here: a version that was
; unpacked in this folder may have kept contacts in it, and the app moves them on first start.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\licenses"
Type: files; Name: "{app}\portable.txt"

[Files]
Source: "..\dist\Phone Directory\*"; DestDir: "{app}"; Excludes: "\data,\portable.txt"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Folder: String;
  Buttons: TArrayOfString;
begin
  { A silent uninstall cannot ask, so it always keeps the contacts. }
  if (CurUninstallStep <> usPostUninstall) or UninstallSilent then
    Exit;
  Folder := ExpandConstant('{localappdata}\phone-directory');
  if not DirExists(Folder) then
    Exit;
  SetArrayLength(Buttons, 2);
  Buttons[0] := CustomMessage('DataKeep');
  Buttons[1] := CustomMessage('DataDelete');
  { Keeping is the first, default button; only an explicit choice of the second deletes. }
  if TaskDialogMsgBox(CustomMessage('DataTitle'), FmtMessage(CustomMessage('DataText'), [Folder]),
       mbConfirmation, MB_YESNO, Buttons, 0) = IDNO then
    if not DelTree(Folder, True, True, True) then
      MsgBox(FmtMessage(CustomMessage('DataFailed'), [Folder]), mbError, MB_OK);
end;
