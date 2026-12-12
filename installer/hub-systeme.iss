; Copyright (C) 2026 Mr-Aurevo-X
; SPDX-License-Identifier: GPL-3.0-or-later
; Hub-Systeme only: included by app.iss through installer.json "customIss".
;
; The Hub runs as administrator. It is installed only in Program Files, a folder that
; only administrators can change, so no other program of the session can swap its files.
; An earlier copy in another folder (chosen in an older setup) is not reused: the setup
; says where it is, and the settings in %LOCALAPPDATA%\Mr-Aurevo-X are kept.

[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
; WebView2 data of the elevated Hub, normally deleted when it closes.
Type: filesandordirs; Name: "{app}\webview"

#define CustomPrepare

[Code]
var
  HubOldDir: String;

function HubTargetDir(): String;
begin
  Result := ExpandConstant('{autopf}\{#AppName}');
end;

function HubSameDir(A, B: String): Boolean;
begin
  Result := CompareText(RemoveBackslashUnlessRoot(Trim(A)), RemoveBackslashUnlessRoot(Trim(B))) = 0;
end;

function HubPreviousDir(): String;
var
  Key: String;
begin
  Result := '';
  Key := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{' + '{#AppGuid}' + '}_is1';
  if not RegQueryStringValue(HKLM64, Key, 'InstallLocation', Result) then
    if not RegQueryStringValue(HKLM32, Key, 'InstallLocation', Result) then
      if not RegQueryStringValue(HKCU, Key, 'InstallLocation', Result) then
        Result := '';
end;

procedure InitializeWizard();
var
  Prev: String;
begin
  Prev := HubPreviousDir();
  if (Prev <> '') and not HubSameDir(Prev, HubTargetDir()) then
  begin
    HubOldDir := RemoveBackslashUnlessRoot(Trim(Prev));
    Log('Hub-Systeme: earlier copy in ' + HubOldDir + ' is not reused');
  end;
  WizardForm.DirEdit.Text := HubTargetDir();
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = wpSelectDir);
end;

function Custom_Prepare(): String;
begin
  Result := '';
  if not HubSameDir(ExpandConstant('{app}'), HubTargetDir()) then
  begin
    if ActiveLanguage() = 'fr' then
      Result := '{#AppName} tourne en administrateur : il s''installe seulement dans ' + HubTargetDir() + '.'
    else
      Result := '{#AppName} runs as administrator: it is installed only in ' + HubTargetDir() + '.';
  end;
end;

function HubOldCopyMessage(): String;
begin
  if ActiveLanguage() = 'fr' then
    Result := 'Une ancienne copie de {#AppName} est dans :' + #13#10 + HubOldDir + #13#10#13#10 +
              'Elle n''est plus utilis' + #$00E9 + 'e. Cette version est install' + #$00E9 + 'e dans :' + #13#10 +
              HubTargetDir() + #13#10 +
              '(un dossier que seuls les administrateurs peuvent modifier).' + #13#10#13#10 +
              'Vos r' + #$00E9 + 'glages sont gard' + #$00E9 + 's. Vous pouvez supprimer l''ancien dossier, ' +
              'et un ancien raccourci du Bureau qui pointerait encore dessus.'
  else
    Result := 'An earlier copy of {#AppName} is in:' + #13#10 + HubOldDir + #13#10#13#10 +
              'It is no longer used. This version is installed in:' + #13#10 +
              HubTargetDir() + #13#10 +
              '(a folder only administrators can change).' + #13#10#13#10 +
              'Your settings are kept. You can delete the old folder, ' +
              'and an old desktop shortcut that still points to it.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and (HubOldDir <> '') and DirExists(HubOldDir) then
  begin
    Log('Hub-Systeme: told the user about ' + HubOldDir);
    SuppressibleMsgBox(HubOldCopyMessage(), mbInformation, MB_OK, IDOK);
  end;
end;
