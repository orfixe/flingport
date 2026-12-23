; FlingPort for Windows — setup (Inno Setup 6). Built by windows\build.ps1 after PyInstaller:
;   ISCC /DAppVersion=<ver> /DSourceDir=<build\windows\out\Fling> /DOutDir=<dist> windows\fling.iss
; Per-user install, no admin rights: %LOCALAPPDATA%\Programs\Fling. Settings in %APPDATA%\Fling
; stay when FlingPort is uninstalled.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\build\windows\out\Fling"
#endif
#ifndef OutDir
  #define OutDir "..\dist"
#endif

[Setup]
#ifdef SetupCheck
; windows\setup-check.ps1: an installer that touches nothing but its own folder
AppId=FlingportSetupCheck
CreateUninstallRegKey=no
#else
AppId={{6F1C2B9E-6A3D-4C1F-9E57-3B1F7C0D2A61}
#endif
AppName=FlingPort
AppVersion={#AppVersion}
AppVerName=FlingPort {#AppVersion}
AppPublisher=FlingPort for Windows (port by orfixe)
AppCopyright=(c) 2026 orfixe and the Fling port contributors. Fling by Damion Rashford and Tatiana.
AppPublisherURL=https://github.com/orfixe/flingport
AppSupportURL=https://github.com/orfixe/flingport/issues
DefaultDirName={localappdata}\Programs\Fling
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
OutputDir={#OutDir}
OutputBaseFilename=Fling-Setup-{#AppVersion}
#ifndef SetupCheck
SetupIconFile={#SourceDir}\..\..\fling.ico
#endif
; a log of every run in %TEMP% ("Setup Log …"); an update writes it to FlingPort's own logs (fling_update)
SetupLogging=yes
UninstallDisplayIcon={app}\Fling.exe
UninstallDisplayName=FlingPort
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Qt 6 and the bundled Python need Windows 10 1809 (build 17763) or newer. Without this line the
; setup installed on Windows 7 / 8.1 as well, and Fling.exe then stopped with a missing-DLL box
MinVersion=10.0.17763
; a running FlingPort is closed for the update and started again afterwards
CloseApplications=force
; two setups at once (a double click on "Install now" up to 0.13.6) would delete each other's way back
SetupMutex=FlingPortSetup
RestartApplications=no
ChangesEnvironment=yes

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
; said in plain words: 32-bit Windows, Windows 10 on ARM (no x64 emulation), a Windows that is too old
ru.OnlyOnTheseArchitectures=FlingPort работает в 64-разрядной Windows 10 (1809 и новее) и Windows 11. На ARM-компьютерах нужна Windows 11.%n%nЭтот компьютер не подходит (нужна архитектура: %1).
en.OnlyOnTheseArchitectures=FlingPort runs on 64-bit Windows 10 (1809 or newer) and Windows 11. ARM computers need Windows 11.%n%nThis computer doesn't fit (architecture needed: %1).
ru.WinVersionTooLowError=FlingPort нужна Windows 10 версии 1809 или новее (у вас более старая: требуется %1 %2).
en.WinVersionTooLowError=FlingPort needs Windows 10 version 1809 or newer (this one is older: %1 %2 is required).

[CustomMessages]
ru.DesktopIcon=Значок на рабочем столе
ru.Autostart=Запускать вместе с Windows
ru.ApkMenu=Пункт «Установить на ТВ (FlingPort)» в меню .apk-файлов
ru.FlingCommand=Команда fling в терминале
ru.InstallOnTv=Установить на ТВ (FlingPort)
ru.LaunchFling=Запустить FlingPort
ru.SendToTv=FlingPort — на ТВ
ru.InUse=FlingPort не закрылся, или его файл занят другой программой (%1). Закройте FlingPort в трее и запустите установку ещё раз. Установленная версия не изменена.
en.DesktopIcon=Desktop icon
en.Autostart=Start with Windows
en.ApkMenu="Install on TV (FlingPort)" in the menu of .apk files
en.FlingCommand=The fling command in the terminal
en.InstallOnTv=Install on TV (FlingPort)
en.LaunchFling=Start FlingPort
en.SendToTv=FlingPort - to the TV
en.InUse=FlingPort didn't close, or another program is using its file (%1). Close FlingPort in the tray and run the setup again. The installed version is unchanged.

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; Flags: unchecked
Name: "autostart"; Description: "{cm:Autostart}"
Name: "apkmenu"; Description: "{cm:ApkMenu}"
Name: "flingcmd"; Description: "{cm:FlingCommand}"

[InstallDelete]
; leftovers of an older build in the same folder
Type: filesandordirs; Name: "{app}\_internal"
; older builds left the extension of every past version here; fling-guard counts a file that
; isn't in the signed list as tampering and closed FlingPort 0.5.3 for it — start the folder afresh
Type: filesandordirs; Name: "{app}\extension"
#ifndef SetupCheck
; shortcuts under the old name (until 0.8.8 the app was called Fling)
Type: files; Name: "{userprograms}\Fling.lnk"
Type: files; Name: "{userdesktop}\Fling.lnk"
Type: files; Name: "{usersendto}\Fling — на ТВ.lnk"
Type: files; Name: "{usersendto}\Fling - to the TV.lnk"
; up to 0.13.4 these said "Flingport": to Windows the same file as "FlingPort", and one that is
; written over keeps its old letters. Both are made again below (not the desktop one: it is a choice)
Type: files; Name: "{userprograms}\Flingport.lnk"
Type: files; Name: "{usersendto}\Flingport — на ТВ.lnk"
Type: files; Name: "{usersendto}\Flingport - to the TV.lnk"
#endif

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

#ifndef SetupCheck
[Icons]
; AppUserModelID: the one the program gives itself (fling_platform.prepare_qt_env), so its windows stand on
; the pinned icon instead of beside it, and Windows' media controls and notices know its name
Name: "{userprograms}\FlingPort"; Filename: "{app}\Fling.exe"; Parameters: "show"; WorkingDir: "{app}"; \
  AppUserModelID: "Fling.Fling"
Name: "{userdesktop}\FlingPort"; Filename: "{app}\Fling.exe"; Parameters: "show"; WorkingDir: "{app}"; \
  AppUserModelID: "Fling.Fling"; Tasks: desktopicon
; Explorer: right-click any files -> Send to -> FlingPort (installs APKs, plays media, copies the rest)
Name: "{usersendto}\{cm:SendToTv}"; Filename: "{app}\Fling.exe"; Parameters: "send"; WorkingDir: "{app}"

[Registry]
; Start with Windows (FlingPort's own tray switch writes the same value)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Fling"; \
  ValueData: """{app}\Fling.exe"" tray --login"; Tasks: autostart; Flags: uninsdeletevalue; \
  Check: AutostartWanted
; Explorer: right-click an .apk -> Install on TV
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.apk\shell\FlingInstallApk"; Tasks: apkmenu; \
  Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.apk\shell\FlingInstallApk"; ValueType: string; \
  ValueName: "MUIVerb"; ValueData: "{cm:InstallOnTv}"; Tasks: apkmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.apk\shell\FlingInstallApk"; ValueType: string; \
  ValueName: "Icon"; ValueData: "{app}\Fling.exe,0"; Tasks: apkmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.apk\shell\FlingInstallApk\command"; \
  ValueType: string; ValueName: ""; ValueData: """{app}\Fling.exe"" install-apk ""%1"""; Tasks: apkmenu
; `fling` command: the install folder on the user's PATH
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}"; \
  Tasks: flingcmd; Check: NeedsAddPath(ExpandConstant('{app}'))
#endif

[Run]
Filename: "{app}\Fling.exe"; Parameters: "show"; Description: "{cm:LaunchFling}"; \
  Flags: nowait postinstall skipifsilent
; an automatic update (fling_update runs this setup with /VERYSILENT /relaunch=1): FlingPort closed
; itself for it, so start it again, quietly in the tray
Filename: "{app}\Fling.exe"; Parameters: "tray"; Flags: nowait; Check: RelaunchAfterUpdate

#ifndef SetupCheck
[UninstallRun]
; ask a running FlingPort to quit before its files go
Filename: "{app}\Fling.exe"; Parameters: "quit"; Flags: runhidden waituntilterminated; RunOnceId: "QuitFling"
Filename: "{sys}\reg.exe"; Parameters: "delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v Fling /f"; \
  Flags: runhidden; RunOnceId: "DropAutostart"
Filename: "{sys}\reg.exe"; \
  Parameters: "delete HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run /v Fling /f"; \
  Flags: runhidden; RunOnceId: "DropAutostartSwitch"
#endif

[Code]
var
  Moved, Installed, Quit: Boolean;

{ The installed program waits beside its folder until the new one is complete, and comes back if that fails.
  Beside it, because fling-guard takes a file in the folder that isn't in the signed list for tampering.
  Only FlingPort's own files: the folder can be one the user chose. }
function Previous: String;
begin
  Result := RemoveBackslash(ExpandConstant('{app}')) + '.previous';
end;

function Own(I: Integer): String;
begin
  case I of
    0: Result := '_internal';
    1: Result := 'Fling.exe';
    2: Result := 'fling-guard.exe';
    3: Result := 'fling.manifest';
    4: Result := 'fling.manifest.minisig';
    5: Result := 'extension';
    6: Result := 'platform-tools';
    7: Result := 'scrcpy';
    8: Result := 'fling.cmd';
    9: Result := 'install-extension.ps1';
    10: Result := 'CREDITS.md';
    11: Result := 'LICENSE';
    12: Result := 'NOTICE';
    13: Result := 'THIRD-PARTY-NOTICES.md';
    14: Result := 'licenses';
  else
    Result := '';
  end;
end;

function Exists(Name: String): Boolean;
begin
  Result := FileExists(Name) or DirExists(Name);
end;

procedure PutBack;
var
  I: Integer;
  App: String;
begin
  App := ExpandConstant('{app}');
  I := 0;
  while Own(I) <> '' do
  begin
    if Exists(Previous + '\' + Own(I)) then
    begin
      DelTree(App + '\' + Own(I), True, True, True);
      if not RenameFile(Previous + '\' + Own(I), App + '\' + Own(I)) then
        Log('Could not put back ' + Own(I));
    end;
    I := I + 1;
  end;
  RemoveDir(Previous);          { only if empty: what could not be put back stays there }
  Moved := False;
  Log('The installed version was put back.');
end;

{ '' or the name that could not be moved; then everything is where it was }
function SetAside: String;
var
  I, Attempt: Integer;
  App: String;
begin
  Result := '';
  App := ExpandConstant('{app}');
  DelTree(Previous, True, True, True);
  { something runs from the version before (the guard's message is still open): its files are in the way,
    and putting back would bring them, not the installed ones }
  I := 0;
  while Own(I) <> '' do
  begin
    if Exists(Previous + '\' + Own(I)) then
    begin
      Result := Previous + '\' + Own(I);
      exit;
    end;
    I := I + 1;
  end;
  ForceDirectories(Previous);
  Moved := True;
  I := 0;
  while (Own(I) <> '') and (Result = '') do
  begin
    if Exists(App + '\' + Own(I)) then
      for Attempt := 1 to 10 do     { an antivirus looks at a file for a moment }
      begin
        Result := '';
        if RenameFile(App + '\' + Own(I), Previous + '\' + Own(I)) then
          break;
        Result := Own(I);
        Sleep(500);
      end;
    I := I + 1;
  end;
  if Result <> '' then
    PutBack;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    Installed := True;
    if Moved then
      DelTree(Previous, True, True, True);
  end;
end;

procedure DeinitializeSetup;
var
  Code: Integer;
begin
  if Installed or not Quit then
    exit;
  if Moved then
    PutBack;
  { an update closed FlingPort: the old one runs on }
  if ExpandConstant('{param:relaunch|0}') = '1' then
    Exec(ExpandConstant('{app}\Fling.exe'), 'tray', ExpandConstant('{app}'), SW_SHOWNORMAL, ewNoWait, Code);
end;

function RelaunchAfterUpdate: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:relaunch|0}') = '1');
end;

{ Before the files are replaced: ask a running FlingPort to quit (it closes its remote session and
  its helpers), then stop the adb server running from this install — it outlives FlingPort and
  held the setup up ~30 s in Restart Manager's forced shutdown. Only FlingPort's own adb: an
  Android SDK adb (Android Studio) on the same port is left alone, so no `adb kill-server`. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code, I: Integer;
  App, Mine, Ps: String;
begin
  Result := '';
  App := ExpandConstant('{app}');
  { the computer was switched off in the middle of the last setup }
  if FileExists(Previous + '\Fling.exe') and not FileExists(App + '\_internal\base_library.zip') then
    PutBack;
  if not FileExists(App + '\Fling.exe') then
    exit;
  Quit := True;
  Mine := App;
  StringChangeEx(Mine, '''', '''''', True);      { C:\Users\O'Neil in PowerShell's quotes }
  { 15 s at most: a damaged FlingPort may never answer }
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
       '-NoProfile -NonInteractive -Command "$p = Start-Process -FilePath ''' + Mine + '\Fling.exe'' -ArgumentList quit ' +
       '-WindowStyle Hidden -PassThru; if (-not $p.WaitForExit(15000)) { $p.Kill() }"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  { exit 1 while a FlingPort from this folder is still closing; its adb goes either way }
  Ps := 'Get-Process adb -ErrorAction SilentlyContinue | Where-Object { $_.Path -like ''' + Mine + '\*'' } | ' +
        'Stop-Process -Force; if (Get-Process Fling -ErrorAction SilentlyContinue | ' +
        'Where-Object { $_.Path -like ''' + Mine + '\*'' }) { exit 1 }';
  for I := 1 to 6 do
  begin
    Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
         '-NoProfile -NonInteractive -Command "' + Ps + '"', '', SW_HIDE, ewWaitUntilTerminated, Code);
    if Code = 0 then
      break;
    Sleep(500);
  end;
  if Code <> 0 then             { it hangs: its files can't be replaced while it runs }
    Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
         '-NoProfile -NonInteractive -Command "Get-Process Fling, fling-guard -ErrorAction SilentlyContinue | ' +
         'Where-Object { $_.Path -like ''' + Mine + '\*'' } | Stop-Process -Force"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Result := SetAside;
  if Result <> '' then
    Result := FmtMessage(CustomMessage('InUse'), [Result]);
end;

{ An automatic update asks nothing and takes the answers of the first install: "Start with Windows",
  switched off in FlingPort since then, came back with every update. It keeps what is there now. }
function AutostartWanted: Boolean;
begin
  Result := not (WizardSilent and Quit)
    or RegValueExists(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Fling');
end;

{ "Cast to TV with FlingPort" in Explorer's menu: switched on inside FlingPort (desktop\fling_explorer.py),
  so the setup has no list of its keys. They all have one name, whatever file types they are on. }
procedure RemoveCastMenu;
var
  Types: TArrayOfString;
  I: Integer;
  Root, Verb: String;
begin
  Root := 'Software\Classes\SystemFileAssociations';
  if not RegGetSubkeyNames(HKEY_CURRENT_USER, Root, Types) then
    exit;
  for I := 0 to GetArrayLength(Types) - 1 do
  begin
    Verb := Root + '\' + Types[I] + '\shell\FlingPortCast';
    if RegKeyExists(HKEY_CURRENT_USER, Verb) then
    begin
      RegDeleteKeyIncludingSubkeys(HKEY_CURRENT_USER, Verb);
      RegDeleteKeyIfEmpty(HKEY_CURRENT_USER, Root + '\' + Types[I] + '\shell');
      RegDeleteKeyIfEmpty(HKEY_CURRENT_USER, Root + '\' + Types[I]);
    end;
  end;
end;

function NeedsAddPath(Dir: string): Boolean;
var
  Path: string;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', Path) then
  begin
    Result := True;
    exit;
  end;
  Result := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Path) + ';') = 0;
end;

procedure RemoveFromPath(Dir: string);
var
  Path: string;
  P: Integer;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', Path) then
    exit;
  P := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Path) + ';');
  if P = 0 then
    exit;
  { P points into ';' + Path + ';' — in Path itself the entry starts at P, its ';' before it at P - 1 }
  if P = 1 then
    Delete(Path, 1, Length(Dir) + 1)        { first entry: "Dir;" }
  else
    Delete(Path, P - 1, Length(Dir) + 1);   { later entry: ";Dir" }
  RegWriteExpandStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', Path);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    RemoveFromPath(ExpandConstant('{app}'));
#ifndef SetupCheck
    RemoveCastMenu;
#endif
  end;
end;
