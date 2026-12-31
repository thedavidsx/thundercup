; Instalador de Windows de VideoScriptio: un solo archivo, por usuario y sin PowerShell.
; Lo compila tools/build.py con la misma carpeta que arma PyInstaller y que viaja en el ZIP.
;
; Actualizar no escribe sobre la instalación: copia la versión nueva al lado (VideoScriptio.nuevo) y,
; ya completa, la cambia por la anterior con dos cambios de nombre. Un corte durante la copia deja la
; anterior como estaba. packaging/instalar.ps1 hace lo mismo, con los mismos nombres.

#ifndef Version
  #error Falta /DVersion
#endif
#ifndef SourceDir
  #error Falta /DSourceDir
#endif
#ifndef OutputDir
  #error Falta /DOutputDir
#endif

; La variante de prueba de tools/build.py no puede usar nada del programa real.
#ifdef TestBuild
  #ifndef AppId
    #error La variante de prueba necesita su propio AppId
  #endif
  #ifndef InstallDir
    #error La variante de prueba necesita su propia carpeta
  #endif
  #ifndef DesktopDir
    #error La variante de prueba necesita su propio escritorio
  #endif
  #ifndef MenuDir
    #error La variante de prueba necesita su propio menu
  #endif
#endif

#ifndef AppId
  #define AppId "{{B3C9A6F4-52D1-4E7B-9C3A-6F1D2E8A4B70}"
#endif
#ifndef AppName
  #define AppName "VideoScriptio"
#endif
#ifndef ShortcutName
  #define ShortcutName "VideoScriptio"
#endif
#ifndef InstallDir
  #define InstallDir "{localappdata}\Programs\VideoScriptio"
#endif
#ifndef DesktopDir
  #define DesktopDir "{userdesktop}"
#endif
#ifndef MenuDir
  #define MenuDir "{userprograms}"
#endif
#ifndef OutputName
  #define OutputName "VideoScriptio-" + Version + "-instalador"
#endif
#ifndef Compression
  #define Compression "lzma2/normal"
#endif
#ifndef RunFlags
  #define RunFlags ""
#endif

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#Version}
AppPublisher=VideoScriptio
VersionInfoVersion={#Version}
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\VideoScriptio.exe
DefaultDirName={#InstallDir}
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; Nunca cierra programas: si VideoScriptio está abierto, lo dice y no cambia nada.
CloseApplications=no
RestartApplications=no
ChangesEnvironment=no
ChangesAssociations=no
SetupMutex={#AppName}-instalador
WizardStyle=modern
SetupIconFile=..\src\videoscriptio\presentation\resources\VideoScriptio.ico
Compression={#Compression}
SolidCompression=yes
OutputDir={#OutputDir}
OutputBaseFilename={#OutputName}

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{code:StagingDir}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{#MenuDir}\{#ShortcutName}"; Filename: "{app}\VideoScriptio.exe"; WorkingDir: "{app}"; Comment: "VideoScriptio: convierte un video en texto, imágenes y documentos"
Name: "{#DesktopDir}\{#ShortcutName}"; Filename: "{app}\VideoScriptio.exe"; WorkingDir: "{app}"; Comment: "VideoScriptio: convierte un video en texto, imágenes y documentos"

[Run]
Filename: "{app}\VideoScriptio.exe"; Description: "Abrir VideoScriptio"; Flags: nowait postinstall skipifsilent {#RunFlags}; Check: WasReplaced

[UninstallDelete]
; La carpeta del programa es solo del programa: nunca se instala sobre una ajena.
Type: filesandordirs; Name: "{app}"

[Code]
const
  AppExe = 'VideoScriptio.exe';
  VoiceExe = 'videoscriptio-voz.exe';
  Marker = '.videoscriptio-copia';
  ReparsePoint = $400;

var
  StagingPath: String;
  PreviousVersion: String;
  Replaced: Boolean;
  SwapFailed: Boolean;

function AppDir: String;
begin
  Result := RemoveBackslashUnlessRoot(ExpandConstant('{app}'));
end;

function StagingDir(Param: String): String;
begin
  Result := AppDir + '.nuevo';
end;

function PreviousDir: String;
begin
  Result := AppDir + '.anterior';
end;

function UninstallKey: String;
begin
  Result := ExpandConstant('Software\Microsoft\Windows\CurrentVersion\Uninstall\{#AppId}_is1');
end;

function IsLink(Dir: String): Boolean;
var
  Found: TFindRec;
begin
  Result := False;
  if FindFirst(Dir, Found) then
  begin
    Result := (Found.Attributes and ReparsePoint) <> 0;
    FindClose(Found);
  end;
end;

function IsInstallation(Dir: String): Boolean;
begin
  Result := FileExists(Dir + '\' + AppExe) and FileExists(Dir + '\' + VoiceExe)
    and DirExists(Dir + '\_internal');
end;

{ Cierto si está vacía, o si solo quedó el desinstalador de una instalación que se cortó. }
function HoldsNothing(Dir: String): Boolean;
var
  Found: TFindRec;
begin
  Result := True;
  if FindFirst(Dir + '\*', Found) then
  begin
    repeat
      if (Found.Name <> '.') and (Found.Name <> '..')
        and (Pos('unins', Lowercase(Found.Name)) <> 1) then
        Result := False;
    until not FindNext(Found);
    FindClose(Found);
  end;
end;

{ Solo se borra lo que dejó un instalador, y un enlace no se sigue. }
function RemoveLeftover(Dir: String): Boolean;
begin
  Result := True;
  if not DirExists(Dir) then
    Exit;
  Result := (not IsLink(Dir))
    and (FileExists(Dir + '\' + Marker) or IsInstallation(Dir) or HoldsNothing(Dir));
  if Result then
    Result := DelTree(Dir, True, True, True);
end;

{ Un programa en ejecución no se puede abrir para escribir. No se cierra nada. }
function IsInUse(FileName: String): Boolean;
var
  Stream: TFileStream;
begin
  Result := False;
  if not FileExists(FileName) then
    Exit;
  try
    Stream := TFileStream.Create(FileName, fmOpenReadWrite or fmShareExclusive);
    Stream.Free;
  except
    Result := True;
  end;
end;

{ Otro proceso, como un antivirus, puede tener tomado un archivo un instante: se insiste unos
  segundos. El programa en ejecución sigue tomado. }
function IsRunning(Dir: String): Boolean;
var
  Attempt: Integer;
begin
  for Attempt := 1 to 20 do
  begin
    Result := IsInUse(Dir + '\' + AppExe) or IsInUse(Dir + '\' + VoiceExe)
      or IsInUse(Dir + '\bin\ffmpeg.exe') or IsInUse(Dir + '\bin\ffprobe.exe');
    if not Result then
      Exit;
    Sleep(500);
  end;
end;

{ Un corte deja el desinstalador a medias, con su registro (.dat) vacío. No sirve, y la instalación
  siguiente crearía otro al lado. }
procedure RemoveInterrupted(Dir: String);
var
  Found: TFindRec;
begin
  if FindFirst(Dir + '\unins*.dat', Found) then
  begin
    repeat
      if (Found.SizeHigh = 0) and (Found.SizeLow = 0) then
      begin
        DeleteFile(Dir + '\' + ChangeFileExt(Found.Name, '.exe'));
        DeleteFile(Dir + '\' + Found.Name);
      end;
    until not FindNext(Found);
    FindClose(Found);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  { Un corte entre los dos cambios de nombre deja la anterior apartada: vuelve a su lugar. }
  if (not DirExists(AppDir)) and IsInstallation(PreviousDir) then
    RenameFile(PreviousDir, AppDir);

  if DirExists(AppDir) and (IsLink(AppDir)
    or not (IsInstallation(AppDir) or HoldsNothing(AppDir))) then
    Result := 'No se instaló: la carpeta ' + AppDir + ' ya existe y no es una instalación de '
      + 'VideoScriptio. No se cambió nada.'
  else if IsRunning(AppDir) then
    Result := 'VideoScriptio está abierto. Ciérralo y vuelve a ejecutar este instalador. '
      + 'No se cambió nada.'
  else if not (RemoveLeftover(StagingDir('')) and RemoveLeftover(PreviousDir)) then
    Result := 'No se instaló: junto a ' + AppDir + ' hay una carpeta terminada en .nuevo o '
      + '.anterior que no se puede borrar. No se cambió nada.'
  else if not (ForceDirectories(StagingDir(''))
    and SaveStringToFile(StagingDir('') + '\' + Marker, '', False)) then
    Result := 'No se pudo crear la carpeta para la versión nueva. No se cambió nada.'
  else
  begin
    RemoveInterrupted(AppDir);
    StagingPath := StagingDir('');
    if not RegQueryStringValue(HKCU, UninstallKey, 'DisplayVersion', PreviousVersion) then
      PreviousVersion := '';
  end;
end;

{ El desinstalador se escribe en la carpeta vigente: pasa a la nueva antes del cambio. }
function CopyUninstaller(FromDir, ToDir: String): Boolean;
var
  Found: TFindRec;
begin
  Result := True;
  if FindFirst(FromDir + '\unins*', Found) then
  begin
    repeat
      if not CopyFile(FromDir + '\' + Found.Name, ToDir + '\' + Found.Name, False) then
        Result := False;
    until not FindNext(Found);
    FindClose(Found);
  end;
end;

function SetCurrentAside: Boolean;
begin
  repeat
    Result := (not DirExists(AppDir)) or RenameFile(AppDir, PreviousDir);
  until Result or (SuppressibleMsgBox('No se puede reemplazar la versión instalada: cierra '
    + 'VideoScriptio y cualquier ventana que use su carpeta, y pulsa Reintentar.',
    mbError, MB_RETRYCANCEL, IDCANCEL) <> IDRETRY);
end;

procedure ReplaceInstallation;
begin
  DeleteFile(StagingPath + '\' + Marker);
  if CopyUninstaller(AppDir, StagingPath) and SetCurrentAside then
  begin
    Replaced := RenameFile(StagingPath, AppDir);
    if Replaced then
      RemoveLeftover(PreviousDir)
    else
      RenameFile(PreviousDir, AppDir);
  end;
  SwapFailed := not Replaced;
end;

function WasReplaced: Boolean;
begin
  Result := Replaced;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then
    Exit;
  ReplaceInstallation;
  if SwapFailed then
  begin
    RemoveLeftover(StagingPath);
    if PreviousVersion <> '' then
      RegWriteStringValue(HKCU, UninstallKey, 'DisplayVersion', PreviousVersion);
    SuppressibleMsgBox('No se actualizó VideoScriptio. Sigue la versión que tenías.',
      mbError, MB_OK, IDOK);
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and SwapFailed then
    WizardForm.FinishedLabel.Caption :=
      'No se actualizó VideoScriptio. Sigue la versión que tenías.';
end;

function GetCustomSetupExitCode: Integer;
begin
  Result := 0;
  if SwapFailed then
    Result := 9;
end;

{ Cancelado o fallido: la copia a medias sobra. La versión instalada no se tocó. }
procedure DeinitializeSetup;
begin
  if StagingPath <> '' then
    RemoveLeftover(StagingPath);
end;

function InitializeUninstall: Boolean;
begin
  Result := not IsRunning(AppDir);
  if not Result then
    SuppressibleMsgBox('VideoScriptio está abierto. Ciérralo y vuelve a desinstalar. '
      + 'No se borró nada.', mbError, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    RemoveLeftover(StagingDir(''));
    RemoveLeftover(PreviousDir);
  end;
end;
