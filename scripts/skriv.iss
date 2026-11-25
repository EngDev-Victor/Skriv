; Script do Inno Setup 6 para o Skriv.
; Rode sempre via build.bat (ele gera dist\Skriv antes de chamar o ISCC).

#define MyAppName "Skriv"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "RakTarks"
#define MyAppExeName "Skriv.exe"
#define MyAppId "{{B6F2A1D4-7C39-4E8A-9D51-0C3F2E6A4B10}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\installer
OutputBaseFilename=SkrivSetup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64os
PrivilegesRequired=admin
UninstallDisplayIcon={app}\{#MyAppExeName}
#if FileExists("..\assets\Skriv.ico")
SetupIconFile=..\assets\Skriv.ico
#endif

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na area de trabalho"; GroupDescription: "Atalhos:"

[Files]
Source: "..\dist\Skriv\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Desinstalar {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Iniciar {#MyAppName} agora"; Flags: nowait postinstall skipifsilent skipifdoesntexist

[Code]
{ Verifica pré-requisitos que não entram no instalador: WebView2 e VC++. }

function RegTemValor(RootKey: Integer; SubKey, Nome: String): Boolean;
var
  Valor: String;
begin
  Result := RegQueryStringValue(RootKey, SubKey, Nome, Valor) and (Valor <> '');
end;

function WebView2Instalado(): Boolean;
begin
  Result :=
    RegTemValor(HKLM,
      'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
      'pv') or
    RegTemValor(HKCU,
      'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}',
      'pv');
end;

function VCRedistInstalado(): Boolean;
begin
  Result :=
    RegTemValor(HKLM, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\X64', 'Version') or
    RegTemValor(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\X64', 'Version');
end;

procedure AbrirUrl(Url: String);
var
  Codigo: Integer;
begin
  ShellExec('open', Url, '', '', SW_SHOWNORMAL, ewWaitUntilTerminated, Codigo);
end;

function InitializeSetup(): Boolean;
var
  BaixarVC: Boolean;
begin
  Result := True;

  if not WebView2Instalado() then
  begin
    if MsgBox(
      'O Microsoft Edge WebView2 Runtime não foi encontrado.' + #13#10 +
      'O Skriv precisa dele para mostrar a interface.' + #13#10 + #13#10 +
      'Abrir a página de download agora? Sem ele o app não vai abrir.',
      mbConfirmation, MB_YESNO) = IDYES then
      AbrirUrl('https://go.microsoft.com/fwlink/p/?LinkId=2124703')
    else
      Result := False;
  end;

  BaixarVC := (not VCRedistInstalado()) and
              (not FileExists(ExpandConstant('{src}\..\installer\vc_redist.x64.exe')));

  if Result and BaixarVC then
  begin
    if MsgBox(
      'O Visual C++ 2015-2022 Redistributable (x64) não foi encontrado.' + #13#10 +
      'CTranslate2 e ONNX Runtime precisam dele.' + #13#10 + #13#10 +
      'Abrir a página de download agora?',
      mbConfirmation, MB_YESNO) = IDYES then
      AbrirUrl('https://aka.ms/vs/17/release/vc_redist.x64.exe')
    else
      Result := False;
  end;
end;

#if FileExists("..\installer\vc_redist.x64.exe")
procedure CurStepChanged(CurStep: TSetupStep);
var
  Codigo: Integer;
begin
  if (CurStep = ssInstall) and (not VCRedistInstalado()) then
  begin
    WizardForm.StatusLabel.Caption := 'Instalando Visual C++ 2015-2022...';
    ShellExec('open', ExpandConstant('{src}\..\installer\vc_redist.x64.exe'),
      '/install /quiet /norestart', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
  end;
end;
#endif
