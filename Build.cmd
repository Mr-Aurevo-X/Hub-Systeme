:: Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
:: SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
:: Author: Mr-Aurevo-X

@echo off
REM Builds Launch-Hub-Systeme.exe + portable zip via the shared tree script (own .venv,
REM PyInstaller onefile, UAC admin) and copies both to dist\. "Build.cmd setup" also builds dist\Hub-Systeme-Setup-<version>.exe
REM (Inno Setup 6, DevTreeTemplates/installer).
cd /d "%~dp0"
set "TREE_SCRIPT=%~dp0..\..\scripts\Build-PCCommand-Binaries.ps1"
if not exist "%TREE_SCRIPT%" (
  echo Build script introuvable: %TREE_SCRIPT%
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%TREE_SCRIPT%" -Hub Systeme -PackZip
if errorlevel 1 (
  echo Build failed.
  exit /b 1
)
if not exist "dist" mkdir "dist"
copy /Y "%~dp0..\..\_artifacts\hub-ship\Launch-Hub-Systeme.exe" "dist\Launch-Hub-Systeme.exe" >nul
if errorlevel 1 (
  echo Build failed: Launch-Hub-Systeme.exe missing in _artifacts\hub-ship.
  exit /b 1
)
copy /Y "%~dp0..\..\_artifacts\hub-ship\Launch-Hub-Systeme.zip" "dist\Launch-Hub-Systeme.zip" >nul
if errorlevel 1 (
  echo Build failed: Launch-Hub-Systeme.zip missing in _artifacts\hub-ship.
  exit /b 1
)
echo OK: dist\Launch-Hub-Systeme.exe + dist\Launch-Hub-Systeme.zip
REM Optional: "Build.cmd setup" also builds dist\Hub-Systeme-Setup-<version>.exe (Inno Setup 6, DevTreeTemplates/installer)
if /i "%~1"=="setup" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\Build-Installer.ps1"
  if errorlevel 1 exit /b 1
)
