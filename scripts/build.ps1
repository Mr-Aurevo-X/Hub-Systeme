#Requires -Version 5.1
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Mr-Aurevo-X
<#
.SYNOPSIS
  Build dist\Launch-Hub-Systeme\ (exe + _internal) and the portable dist\Launch-Hub-Systeme.zip from source.

.DESCRIPTION
  1. Creates .venv (gitignored) from the base Python 3 and installs ONLY requirements.txt,
     so nothing from the global site-packages ends up in the exe.
  2. Stages the git-tracked files of ui/ and backend/ (never local logs or settings).
  3. Runs PyInstaller: one folder (onedir), no console, UAC admin manifest, product icon.
     Not onefile: the Hub runs as admin, and a onefile exe unpacks itself into %TEMP%\_MEI...,
     a folder any program of the session can change. The installer puts this folder in
     Program Files, where only administrators can write.
  4. Packs the zip: the onedir folder, version.json and the license files.

  The Windows installer is built afterwards by installer\Build-Installer.ps1 (Build.cmd setup).

.PARAMETER RecreateVenv
  Delete and recreate .venv before installing requirements.
#>
param(
    [switch]$RecreateVenv
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$OutName = "Launch-Hub-Systeme"
$Dist = Join-Path $Root "dist"
$Work = Join-Path $Root "build\pyinstaller"
$ZipExtras = @("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md", "TRADEMARK.md")

function Invoke-Native {
    param([string]$What, [string]$Exe, [string[]]$Arguments)
    # stderr of pip / PyInstaller is progress output, not an error: only the exit code counts.
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $Exe @Arguments 2>&1 | ForEach-Object { "$_" } | Out-Host
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($code -ne 0) { throw "$What failed (exit $code)" }
}

function Resolve-BasePython {
    foreach ($candidate in @(@("py", "-3"), @("python"))) {
        $exe = $candidate[0]
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $cmdArgs = @($candidate | Select-Object -Skip 1) + @("-c", "import sys; print(sys.executable)")
        $path = & $exe @cmdArgs 2>$null
        if ($LASTEXITCODE -eq 0 -and $path) { return "$path".Trim() }
    }
    throw "Python 3 not found (tried 'py -3' and 'python'). Install Python 3.12 or later."
}

function Initialize-Venv {
    $venv = Join-Path $Root ".venv"
    $venvPy = Join-Path $venv "Scripts\python.exe"
    if ($RecreateVenv -and (Test-Path -LiteralPath $venv)) {
        Remove-Item -LiteralPath $venv -Recurse -Force
    }
    if (-not (Test-Path -LiteralPath $venvPy)) {
        Write-Host ">> Creating $venv"
        Invoke-Native "venv creation" (Resolve-BasePython) @("-m", "venv", $venv)
    }
    Write-Host ">> pip install -r requirements.txt"
    Invoke-Native "pip install" $venvPy @("-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", (Join-Path $Root "requirements.txt"))
    return $venvPy
}

function New-Stage {
    $stage = Join-Path $Work "stage"
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    foreach ($sub in @("ui", "backend")) {
        $tracked = @(& git -C $Root ls-files -- $sub)
        if ($LASTEXITCODE -ne 0 -or $tracked.Count -eq 0) {
            throw "git ls-files found nothing under $sub (build from a git clone of the repository)."
        }
        foreach ($rel in $tracked) {
            $src = Join-Path $Root $rel
            if (-not (Test-Path -LiteralPath $src -PathType Leaf)) { continue }
            $dst = Join-Path $stage $rel
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
            Copy-Item -LiteralPath $src -Destination $dst -Force
        }
    }
    return $stage
}

$py = Initialize-Venv
$stage = New-Stage
New-Item -ItemType Directory -Force -Path $Dist | Out-Null
$cfgDir = Join-Path $Work "config"
New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null

function New-VersionFile {
    # Windows "Details" tab of the exe: publisher, product, copyright and version from version.json.
    $tag = [string]((Get-Content -LiteralPath (Join-Path $Root "version.json") -Raw | ConvertFrom-Json).tag)
    $parts = @(($tag.TrimStart("v") -split "[.-]") | Select-Object -First 3 | ForEach-Object { [int]$_ })
    while ($parts.Count -lt 4) { $parts += 0 }
    $tuple = ($parts -join ", ")
    $dotted = ($parts -join ".")
    $path = Join-Path $Work "version-info.txt"
    $text = @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($tuple), prodvers=($tuple), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Mr-Aurevo-X'),
      StringStruct('FileDescription', 'PC Command | System'),
      StringStruct('FileVersion', '$dotted'),
      StringStruct('InternalName', '$OutName'),
      StringStruct('LegalCopyright', 'Copyright (C) 2026 Mr-Aurevo-X. GPL-3.0-or-later.'),
      StringStruct('OriginalFilename', '$OutName.exe'),
      StringStruct('ProductName', 'PC Command | System (Hub-Systeme)'),
      StringStruct('ProductVersion', '$dotted'),
      StringStruct('Comments', 'https://github.com/Mr-Aurevo-X/Hub-Systeme')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"@
    # No BOM: PyInstaller evaluates this file as Python.
    [IO.File]::WriteAllText($path, $text, (New-Object System.Text.UTF8Encoding($false)))
    return $path
}

$pyiArgs = @(
    "-m", "PyInstaller",
    "--version-file", (New-VersionFile),
    "--noconfirm", "--clean",
    "--onedir", "--noconsole", "--uac-admin", "--noupx",
    "--name", $OutName,
    "--icon", (Join-Path $Root "ui\brand-icon.ico"),
    "--paths", $Root,
    "--paths", (Join-Path $Root "backend"),
    "--add-data", ("{0};ui" -f (Join-Path $stage "ui")),
    "--add-data", ("{0};backend" -f (Join-Path $stage "backend")),
    "--add-data", ("{0};." -f (Join-Path $Root "version.json")),
    "--hidden-import", "webview",
    "--hidden-import", "clr",
    "--collect-all", "webview",
    "--distpath", $Dist,
    "--workpath", (Join-Path $Work "work"),
    "--specpath", $Work
)
# Build-time packages pulled in by pywebview's PyInstaller hooks: never ship them.
foreach ($mod in @("PyInstaller", "_pyinstaller_hooks_contrib", "altgraph", "pefile", "ordlookup", "setuptools", "pkg_resources")) {
    $pyiArgs += @("--exclude-module", $mod)
}
$pyiArgs += (Join-Path $Root "host.py")

Write-Host ">> PyInstaller"
$prevCfg = $env:PYINSTALLER_CONFIG_DIR
$prevPath = $env:PATH
$env:PYINSTALLER_CONFIG_DIR = $cfgDir
# PyInstaller looks for DLLs on PATH: keep it to Windows so other tools' copies never ship.
$env:PATH = "$env:SystemRoot\System32;$env:SystemRoot"
try {
    Invoke-Native "PyInstaller" $py $pyiArgs
} finally {
    $env:PYINSTALLER_CONFIG_DIR = $prevCfg
    $env:PATH = $prevPath
}
$appDir = Join-Path $Dist $OutName
$exe = Join-Path $appDir "$OutName.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "Expected output missing: $exe" }
# The onedir output must hold everything the exe loads: no stray copy next to dist\.
$stray = Join-Path $Dist "$OutName.exe"
if (Test-Path -LiteralPath $stray) { Remove-Item -LiteralPath $stray -Force }

Write-Host ">> Packing $OutName.zip"
$zipStage = Join-Path $Work "zipstage"
if (Test-Path -LiteralPath $zipStage) { Remove-Item -LiteralPath $zipStage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $zipStage | Out-Null
Copy-Item -Path (Join-Path $appDir "*") -Destination $zipStage -Recurse
Copy-Item -LiteralPath (Join-Path $Root "version.json") -Destination $zipStage
foreach ($name in $ZipExtras) {
    Copy-Item -LiteralPath (Join-Path $Root $name) -Destination $zipStage
}
$zip = Join-Path $Dist "$OutName.zip"
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
Compress-Archive -Path (Join-Path $zipStage "*") -DestinationPath $zip -CompressionLevel Optimal

foreach ($f in @($exe, $zip)) {
    $item = Get-Item -LiteralPath $f
    $hash = (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash
    Write-Host ("OK {0} ({1:N1} MB)  SHA256 {2}" -f $item.FullName, ($item.Length / 1MB), $hash)
}
