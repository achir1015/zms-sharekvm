; 資料助秘共用鍵盤滑鼠螢幕工具 — Windows 安裝程式（Inno Setup 6）
; 建置：python tools\build_windows.py（會先打包程式再呼叫 ISCC）
#ifndef AppVer
  #define AppVer "0.9.0"
#endif
#define AppName "資料助秘共用鍵盤滑鼠螢幕工具"
#define AppExe "ZMSShareKVM.exe"

[Setup]
AppId={{9064C894-A716-47D4-892D-FCDE4080C451}
AppName={#AppName}
AppVersion={#AppVer}
AppVerName={#AppName} {#AppVer}
AppPublisher=吳玉柱
AppCopyright=開發：吳玉柱 先生 與 Claude AI Opus 5.6
VersionInfoVersion={#AppVer}
DefaultDirName={autopf}\ZMSShareKVM
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline dialog
OutputDir=..\dist-installer
OutputBaseFilename=ZMSShareKVM-Setup-{#AppVer}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; 安裝時先顯示隱私說明（程式內更新是靜默安裝，不會再顯示）
InfoBeforeFile=privacy.txt
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
CloseApplications=force
RestartApplications=no

[Languages]
Name: "cht"; MessagesFile: "ChineseTraditional.isl"

[Tasks]
Name: "desktopicon"; Description: "建立桌面捷徑"; GroupDescription: "捷徑："
Name: "updatecheck"; Description: "打開程式時自動檢查新版本（會連線到 GitHub）"; GroupDescription: "網路："

[Files]
Source: "..\dist\ZMSShareKVM\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "mariadb\*"; DestDir: "{app}\mariadb"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\{#AppExe}"
Name: "{group}\資料與資料庫位置"; Filename: "{localappdata}\ZMSShareKVM"
Name: "{group}\解除安裝 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\{#AppExe}"; Tasks: desktopicon

[Dirs]
Name: "{localappdata}\ZMSShareKVM"

[Registry]
; 解除安裝時一併移除「開機自動啟動」（由程式內的設定寫入）
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "ZMSShareKVM"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "立即開啟 {#AppName}"; Flags: nowait postinstall skipifsilent
; 程式內「版本更新」以靜默模式安裝後，自動重新開啟
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: WizardSilent

[Messages]
cht.FinishedLabel=安裝完成。%n%n帳號、設定、配對的裝置與資料庫存放在：%n%LOCALAPPDATA%\ZMSShareKVM%n（更新或解除安裝都不會刪除資料，請記得定期備份）

[Code]
{ 沒有勾「自動檢查新版本」：留一個記號，程式第一次開啟時讀取並關閉這項設定。靜默更新不處理，沿用程式裡的設定。 }
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and (not WizardSilent) and (not WizardIsTaskSelected('updatecheck')) then
    SaveStringToFile(ExpandConstant('{localappdata}\ZMSShareKVM\no-update-check'), '1', False);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    if not UninstallSilent then
      MsgBox('程式已移除。您的帳號、設定與資料庫仍保留在：' + #13#10 + ExpandConstant('{localappdata}\ZMSShareKVM') + #13#10 + '如確定不再需要，可自行刪除。', mbInformation, MB_OK);
end;
