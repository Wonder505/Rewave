#ifndef PayloadDir
  #error Define PayloadDir with the staged Rewave files.
#endif
#ifndef OutputPath
  #error Define OutputPath for Rewave-Setup.exe.
#endif
#ifndef ReleaseVersion
  #define ReleaseVersion "1.0.0"
#endif

[Setup]
AppId={{F0432F61-5B7B-42A5-8FD8-2C081970C5AF}
AppName=Rewave
AppVersion={#ReleaseVersion}
VersionInfoVersion={#ReleaseVersion}
AppPublisher=Reimukhan (Wonder505)
AppPublisherURL=https://github.com/Wonder505
DefaultDirName={localappdata}\Rewave\app
DefaultGroupName=Rewave
DisableWelcomePage=no
DisableDirPage=no
DisableProgramGroupPage=yes
WizardStyle=modern
WizardImageFile=..\assets\wizard.bmp
WizardSmallImageFile=..\assets\wizard-small.bmp
SetupIconFile=..\assets\Rewave.ico
; CC BY-SA 4.0 is a license for the Apollo code and weights, not an end-user
; agreement: show it for information instead of asking to accept it.
InfoBeforeFile=..\LICENSE
OutputDir={#OutputPath}
OutputBaseFilename=Rewave-Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.19041
UninstallDisplayIcon={app}\Rewave.exe
; Each upgrade writes a fresh uninstall log instead of appending to the old one.
UninstallLogMode=overwrite
CloseApplications=yes
RestartApplications=no
SetupMutex=RewaveSetup

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
russian.DataTitle=Папка данных и движка
russian.DataDescription=Выберите место для загружаемых компонентов и данных студии.
russian.DataPrompt=При первом запуске Rewave загрузит движок, модель и другие компоненты в эту папку. Для NVIDIA потребуется несколько гигабайт свободного места и подключение к интернету.%n%nНастройки, история и кэш также сохраняются здесь. Выберите отдельную папку с достаточным свободным местом.
english.DataTitle=Data and engine folder
english.DataDescription=Choose where to store downloaded components and studio data.
english.DataPrompt=On first launch, Rewave downloads the engine, model and other components to this folder. NVIDIA installation requires several gigabytes of free space and an internet connection.%n%nSettings, history and cache are also stored here. Choose a separate folder with enough free space.
russian.InvalidDataDir=Выберите полный путь к отдельной папке данных. Она не должна совпадать с папкой приложения, находиться внутри неё или содержать её.
english.InvalidDataDir=Choose a full path to a separate data folder. It must not be the application folder, be inside it, or contain it.
russian.DataMemo=Папка данных и движка:
english.DataMemo=Data and engine folder:

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; Code from an earlier version must not linger next to the new one.
Type: filesandordirs; Name: "{app}\look2hear"
Type: filesandordirs; Name: "{app}\ui"
Type: filesandordirs; Name: "{app}\asserts"

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Registry]
Root: HKCU; Subkey: "Software\Rewave"; ValueType: string; ValueName: "DataDir"; ValueData: "{code:GetDataDir}"

[Icons]
Name: "{autoprograms}\Rewave"; Filename: "{app}\Rewave.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\Rewave"; Filename: "{app}\Rewave.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Rewave.exe"; Description: "{cm:LaunchProgram,Rewave}"; Flags: nowait postinstall skipifsilent

[Code]
var
  DataPage: TInputDirWizardPage;

procedure InitializeWizard;
var
  DataDir: String;
begin
  DataPage := CreateInputDirPage(wpSelectDir, CustomMessage('DataTitle'),
    CustomMessage('DataDescription'), CustomMessage('DataPrompt'), False, '');
  DataPage.Add('');
  if not RegQueryStringValue(HKCU, 'Software\Rewave', 'DataDir', DataDir) or (DataDir = '') then
    DataDir := ExpandConstant('{localappdata}\Rewave\managed');
  DataPage.Values[0] := DataDir;
end;

function GetDataDir(Param: String): String;
begin
  Result := RemoveBackslashUnlessRoot(ExpandFileName(DataPage.Values[0]));
end;

function ValidDataDir: Boolean;
var
  DataDir, AppDir: String;
begin
  DataDir := AddBackslash(Lowercase(GetDataDir('')));
  AppDir := AddBackslash(Lowercase(RemoveBackslashUnlessRoot(ExpandFileName(WizardDirValue))));
  Result := (ExtractFileDrive(DataPage.Values[0]) <> '') and
    (DataDir <> AddBackslash(Lowercase(ExtractFileDrive(DataDir)))) and
    (Pos(DataDir, AppDir) <> 1) and (Pos(AppDir, DataDir) <> 1);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = DataPage.ID) and not ValidDataDir then begin
    MsgBox(CustomMessage('InvalidDataDir'), mbError, MB_OK);
    Result := False;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not ValidDataDir then Result := CustomMessage('InvalidDataDir');
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo,
  MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine + CustomMessage('DataMemo') + NewLine +
    Space + GetDataDir('');
  if MemoTasksInfo <> '' then Result := Result + NewLine + NewLine + MemoTasksInfo;
end;
