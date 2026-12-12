:: SPDX-License-Identifier: GPL-3.0-or-later
:: Copyright (C) 2026 Mr-Aurevo-X

@echo off
REM Builds dist\Launch-Hub-Systeme\ (onedir: exe + _internal) + dist\Launch-Hub-Systeme.zip (scripts\build.ps1).
REM "Build.cmd setup" also builds dist\Hub-Systeme-Setup-<version>.exe (needs Inno Setup 6).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\build.ps1"
if errorlevel 1 (
  echo Build failed.
  exit /b 1
)
if /i "%~1"=="setup" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0installer\Build-Installer.ps1"
  if errorlevel 1 exit /b 1
)
