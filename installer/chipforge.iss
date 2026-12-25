; ChipForge 安装程序 (Inno Setup 6)
; 由 build_release.ps1 呼叫: ISCC.exe /DAppVersion=x.y.z installer\chipforge.iss
; 安装档包含打包好的 ChipForge.exe (内含 Python 与所有套件); ESP-IDF 在安装精灵中下载.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "ChipForge"
#define AppPublisher "ChipForge"
#define AppExe "ChipForge.exe"

[Setup]
AppId={{8C2E5B7A-4F1D-4C7E-9A3B-0C6F0E2026A1}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
VersionInfoVersion={#AppVersion}
VersionInfoDescription=ChipForge ESP32 开发工作台
; ESP-IDF 不支持含空格或中文的路径, 默认装在 C:\ChipForge
DefaultDirName={sd}\ChipForge
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=ChipForge-Setup-{#AppVersion}
SetupIconFile=..\ui\assets\chipforge.ico
UninstallDisplayIcon={app}\ui\assets\chipforge.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesAssociations=yes
; 程序码签章: 取消下一行注解并在 Inno Setup 设定名为 signtool 的签章工具
; SignTool=signtool

[Languages]
; 中文语言档属于 Inno Setup 非官方翻译, 默认不随 Inno 安装.
; 放到 Inno Setup 的 Languages\ 或本资料夹 (installer\) 即会自动启用, 否则只有英文.
#if FileExists(SourcePath + "ChineseSimplified.isl")
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"
#elif FileExists(AddBackslash(CompilerPath) + "Languages\ChineseSimplified.isl")
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
#endif
#if FileExists(SourcePath + "ChineseTraditional.isl")
Name: "chinesetraditional"; MessagesFile: "ChineseTraditional.isl"
#elif FileExists(AddBackslash(CompilerPath) + "Languages\ChineseTraditional.isl")
Name: "chinesetraditional"; MessagesFile: "compiler:Languages\ChineseTraditional.isl"
#endif
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "assoc"; Description: "以 ChipForge 开启 .cfproj 项目档"; GroupDescription: "档案关联"

[Files]
; 由 build_release.ps1 组装的成品资料夹 (ChipForge.exe + ChipForgeCLI.exe + _internal + 资源)
Source: "..\dist\ChipForge\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\ui\assets\chipforge.ico"
Name: "{autoprograms}\{#AppName} 说明书"; Filename: "{app}\docs\index.html"; Check: FileExists(ExpandConstant('{app}\docs\index.html'))
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; IconFilename: "{app}\ui\assets\chipforge.ico"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\.cfproj"; ValueType: string; ValueName: ""; ValueData: "ChipForge.Project"; Flags: uninsdeletevalue; Tasks: assoc
Root: HKA; Subkey: "Software\Classes\ChipForge.Project"; ValueType: string; ValueName: ""; ValueData: "ChipForge 项目"; Flags: uninsdeletekey; Tasks: assoc
Root: HKA; Subkey: "Software\Classes\ChipForge.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\ui\assets\chipforge.ico"; Tasks: assoc
Root: HKA; Subkey: "Software\Classes\ChipForge.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\ChipForge.exe"" --open ""%1"""; Tasks: assoc

[Run]
Filename: "{app}\{#AppExe}"; Description: "启动 ChipForge"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 程序自动建立的 Python 环境与快取
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\data\eim_idf.json"
Type: filesandordirs; Name: "{app}\.cache"
Type: filesandordirs; Name: "{app}\tools\python"
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\ui"
Type: filesandordirs; Name: "{app}\data\webview"
Type: dirifempty; Name: "{app}\data"
Type: dirifempty; Name: "{app}\projects"
Type: dirifempty; Name: "{app}\logs"
Type: dirifempty; Name: "{app}\esp-idf"
Type: dirifempty; Name: "{app}\.espressif"
Type: dirifempty; Name: "{app}"

[Code]
var
  RemoveIdf: Boolean;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  { SuppressibleMsgBox: 静默卸载 (/SUPPRESSMSGBOXES) 时直接回答 IDNO, 保留 ESP-IDF }
  RemoveIdf := SuppressibleMsgBox('是否一并删除 ESP-IDF、工具链 (.espressif) 与日志？' + #13#10 +
    '你的项目 (projects 资料夹) 不会被删除。', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and RemoveIdf then
  begin
    DelTree(ExpandConstant('{app}\esp-idf'), True, True, True);
    DelTree(ExpandConstant('{app}\.espressif'), True, True, True);
    DelTree(ExpandConstant('{app}\logs'), True, True, True);
  end;
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Dir: String;
  I: Integer;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    Dir := WizardDirValue;
    if Pos(' ', Dir) > 0 then
    begin
      MsgBox('安装路径不能包含空格 (ESP-IDF 的限制)，请改用例如 C:\ChipForge。', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    for I := 1 to Length(Dir) do
      if Ord(Dir[I]) > 127 then
      begin
        MsgBox('安装路径不能包含中文或其他非英文字元，请改用例如 C:\ChipForge。', mbError, MB_OK);
        Result := False;
        Exit;
      end;
  end;
end;
