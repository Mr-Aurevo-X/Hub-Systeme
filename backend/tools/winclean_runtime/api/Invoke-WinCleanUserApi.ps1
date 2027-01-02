# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

#Requires -Version 5.1
<#
.SYNOPSIS
  SystemClean worker WITHOUT admin rights: every delete in the user's own files.
.DESCRIPTION
  The Hub runs as administrator. It starts this script with the desktop's own token
  (backend/unelevated.py, start_as_user), writes one JSON request
  { "action": "...", "payload": { } } to its stdin and reads one JSON answer from its stdout.
  A junction in the user's folders can then only lead to what the user may delete anyway.
  The script writes no file of its own (log lines go back in the answer), refuses to run with
  admin rights, and cleans only the categories marked Scope = 'User' (Cleanup.Categories.ps1).
#>

$ErrorActionPreference = 'Continue'
$utf8 = New-Object System.Text.UTF8Encoding $false
try {
    [Console]::InputEncoding = $utf8
    [Console]::OutputEncoding = $utf8
} catch { }

$Global:WinCleanUserLog = New-Object System.Collections.Generic.List[string]
$Global:WinCleanLogCallback = {
    param($line)
    if ($Global:WinCleanUserLog.Count -lt 2000) { $Global:WinCleanUserLog.Add([string]$line) }
}
$Global:WinCleanProgressPath = $null
$Global:WinCleanAdminOnlyMode = $false
$Global:WinCleanRoot = Split-Path $PSScriptRoot -Parent
function Test-WinCleanAdmin { return $false }  # refused below otherwise; Elevate.ps1 is not loaded

function Send-Answer($Obj) {
    $Obj.log = @($Global:WinCleanUserLog)
    [Console]::Out.Write(($Obj | ConvertTo-Json -Depth 8 -Compress))
    [Console]::Out.Flush()
}
function Ok($data = $null) { Send-Answer @{ ok = $true; error = $null; data = $data } }
function Fail([string]$msg) { Send-Answer @{ ok = $false; error = $msg; data = $null } }

$principal = New-Object Security.Principal.WindowsPrincipal ([Security.Principal.WindowsIdentity]::GetCurrent())
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Fail 'Refusé : ce processus doit tourner sans droits admin.'
    exit 3
}

$modDir = Join-Path $Global:WinCleanRoot 'modules'
foreach ($modName in @(
        'Core.ps1'
        'Cleanup.Categories.ps1'
        'Cleanup.Scanner.ps1'
        'Cleanup.Cleaner.ps1'
        'Traces.ps1'
        'Startup.ps1'
        'Debloat.Apps.ps1'  # Read-WinCleanListFile, for Purge's protected lists
        'Purge.ps1'
        'Recycle.ps1'
    )) {
    $code = [System.IO.File]::ReadAllText((Join-Path $modDir $modName), $utf8)
    if ($code.Length -gt 0 -and [int][char]$code[0] -eq 0xFEFF) { $code = $code.Substring(1) }
    . ([scriptblock]::Create($code))
}

function Get-UserScopeIds {
    # Requested ids split into the user's own categories and the refused ones.
    param($Ids, $Categories)
    $ok = @()
    $refused = @()
    foreach ($id in @($Ids | Where-Object { $_ } | ForEach-Object { [string]$_ })) {
        if ($Categories.Contains($id) -and $Categories[$id].Scope -eq 'User') { $ok += $id }
        else { $refused += $id }
    }
    return @{ Ok = $ok; Refused = $refused }
}

function Test-PlainName {
    # A single file name: no folder, drive or stream part.
    param([string]$Name)
    return ($Name -and $Name -notmatch '[\\/:*?"<>|]' -and $Name -ne '.' -and $Name -ne '..' -and $Name.Trim() -eq $Name)
}

try {
    $raw = [Console]::In.ReadToEnd()
    if ($raw.Length -gt 4MB) { Fail 'Requête trop grande'; exit 1 }
    $req = $raw | ConvertFrom-Json
    $action = [string]$req.action
    $p = $req.payload
    if (-not $p) { $p = [pscustomobject]@{} }

    switch ($action) {
        'ping' {
            Ok @{ admin = $false; user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value }
        }

        'scan' {
            $cats = Get-WinCleanCategories
            $sel = Get-UserScopeIds -Ids $p.ids -Categories $cats
            $scan = Invoke-WinCleanScan -CategoryIds $sel.Ok -Categories $cats
            $list = @()
            foreach ($k in $scan.Categories.Keys) {
                $c = $scan.Categories[$k]
                $list += @{ Id = $c.Id; Label = $c.Label; Bytes = [long]$c.Bytes; Count = [int]$c.Count; SizeText = $c.SizeText }
            }
            Ok @{ categories = $list; totalBytes = [long]$scan.TotalBytes; refused = @($sel.Refused) }
        }

        'listTraces' {
            # Listed by the process that deletes them: same rights, same files.
            $cats = Get-WinCleanCategories
            $traceIds = @(Get-WinCleanTraceCategoryIds)
            $sel = Get-UserScopeIds -Ids (@($p.ids) | Where-Object { $traceIds -contains $_ }) -Categories $cats
            if (-not $sel.Ok.Count) { Ok @{ categories = @() }; break }
            Ok (Invoke-WinCleanListTraces -CategoryIds $sel.Ok)
        }

        'clean' {
            $cats = Get-WinCleanCategories
            $sel = Get-UserScopeIds -Ids $p.ids -Categories $cats
            $ids = $sel.Ok
            if ($p.tracesOnly) {
                $traceIds = @(Get-WinCleanTraceCategoryIds)
                $ids = @($ids | Where-Object { $traceIds -contains $_ })
            }
            $r = Invoke-WinCleanCleanup -CategoryIds $ids -Categories $cats -LogPath $null
            Ok @{ FreedBytes = [long]$r.FreedBytes; cleaned = @($ids); refused = @($sel.Refused) }
        }

        'emptyRecycleBin' {
            if (Clear-WinCleanRecycleBin -LogPath $null) { Ok @{ emptied = $true } }
            else { Fail 'Corbeille : échec du vidage' }
        }

        'clearRecent' {
            $dir = [Environment]::GetFolderPath('Recent')
            if (-not $dir -or -not (Test-Path -LiteralPath $dir)) { Ok @{ deleted = 0 }; break }
            if (-not (Test-WinCleanSafeRoot -Path $dir)) { Fail "Refusé (lien ou dossier inattendu): $dir"; break }
            $deleted = 0
            foreach ($f in @(Get-ChildItem -LiteralPath $dir -Filter '*.lnk' -File -Force -ErrorAction SilentlyContinue)) {
                $r = Remove-WinCleanItemSafe -Path $f.FullName -LogPath $null
                if ($r.Ok -and -not (Test-Path -LiteralPath $f.FullName)) { $deleted++ }
            }
            Ok @{ deleted = $deleted }
        }

        'iconCache' {
            # Explorer of this session only, then the icon and thumbnail caches of this account.
            $session = (Get-Process -Id $PID).SessionId
            Get-Process -Name explorer -ErrorAction SilentlyContinue |
                Where-Object { $_.SessionId -eq $session } |
                Stop-Process -Force -ErrorAction SilentlyContinue
            Start-Sleep -Milliseconds 800
            $local = [Environment]::GetFolderPath('LocalApplicationData')
            $explorerDir = Join-Path $local 'Microsoft\Windows\Explorer'
            $files = @()
            if (Test-Path -LiteralPath (Join-Path $local 'IconCache.db')) { $files += (Join-Path $local 'IconCache.db') }
            if ((Test-Path -LiteralPath $explorerDir) -and (Test-WinCleanSafeRoot -Path $explorerDir)) {
                foreach ($pat in @('iconcache_*.db', 'thumbcache_*.db')) {
                    $files += @(Get-ChildItem -LiteralPath $explorerDir -Filter $pat -File -Force -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
                }
            }
            $deleted = 0
            foreach ($f in $files) {
                if (-not (Test-WinCleanNoLinkOnPath -Path $f)) { continue }
                $r = Remove-WinCleanItemSafe -Path $f -LogPath $null
                if ($r.Ok -and -not (Test-Path -LiteralPath $f)) { $deleted++ }
            }
            $sys32 = [Environment]::SystemDirectory
            try { Start-Process -FilePath (Join-Path $sys32 'ie4uinit.exe') -ArgumentList '-show' -WindowStyle Hidden -Wait -ErrorAction Stop } catch { }
            # Windows usually restarts the shell by itself; start it if it has not.
            $deadline = (Get-Date).AddSeconds(4)
            while ((Get-Date) -lt $deadline -and -not (Get-Process -Name explorer -ErrorAction SilentlyContinue | Where-Object { $_.SessionId -eq $session })) {
                Start-Sleep -Milliseconds 250
            }
            if (-not (Get-Process -Name explorer -ErrorAction SilentlyContinue | Where-Object { $_.SessionId -eq $session })) {
                Start-Process -FilePath (Join-Path (Split-Path $sys32 -Parent) 'explorer.exe')
            }
            Ok @{ deleted = $deleted }
        }

        'startupToggle' {
            # Rename one entry of the user's Startup folder to or from "<name>.disabled".
            $name = [string]$p.name
            if (-not (Test-PlainName $name)) { Fail 'Nom invalide'; break }
            $root = [Environment]::GetFolderPath('Startup')
            if (-not $root -or -not (Test-WinCleanSafeRoot -Path $root)) { Fail 'Dossier Démarrage introuvable ou inattendu'; break }
            $src = Join-Path $root $name
            $item = Get-Item -LiteralPath $src -Force -ErrorAction SilentlyContinue
            if (-not $item -or $item.PSIsContainer) { Fail 'Chemin Startup invalide'; break }
            $suffix = '.disabled'
            $isOff = $name.EndsWith($suffix, [StringComparison]::OrdinalIgnoreCase)
            $enable = [bool]$p.enable
            if ($enable -eq (-not $isOff)) { Ok @{ name = $name; path = $src; enabled = $enable; noop = $true }; break }
            $dstName = if ($enable) { $name.Substring(0, $name.Length - $suffix.Length) } else { $name + $suffix }
            if (-not (Test-PlainName $dstName)) { Fail 'Nom invalide'; break }
            $dst = Join-Path $root $dstName
            if (Test-Path -LiteralPath $dst) { Fail "Cible existe deja: $dstName"; break }
            Rename-Item -LiteralPath $src -NewName $dstName -ErrorAction Stop
            Ok @{ name = $dstName; path = $dst; enabled = $enable }
        }

        'disableStartup' {
            # The user's own entries: HKCU Run key and their Startup folder.
            $all = @(Get-WinCleanStartupItems | Where-Object { $_.Source -in @('Registry User', 'UserStartup') })
            $sel = @()
            foreach ($k in @($p.items)) {
                $hit = $all | Where-Object {
                    $_.Name -eq $k.name -and $_.Source -eq $k.source -and $_.Kind -eq $k.kind
                } | Select-Object -First 1
                if ($hit) { $hit.Selected = $true; $sel += $hit }
            }
            $r = Disable-WinCleanStartupItems -Items $sel -LogPath $null -BaseDir $null
            Ok @{ Disabled = [int]$r.Disabled; Failed = [int]$r.Failed }
        }

        'purge' {
            # Leftovers the administrator PowerShell found and left to this process (purgeLeftovers).
            $hits = @()
            foreach ($h in @($p.hits)) {
                if (-not $h -or [string]$h.Kind -eq 'Process' -or -not $h.Path) { continue }
                $hits += [PSCustomObject]@{
                    Selected = $true
                    Verdict  = [string]$h.Verdict
                    Kind     = [string]$h.Kind
                    Name     = [string]$h.Name
                    Path     = [string]$h.Path
                    Bytes    = [long]$h.Bytes
                }
            }
            $r = Remove-WinCleanLeftoverHits -Hits $hits -LogPath $null -BaseDir $Global:WinCleanRoot -NoUndoFile
            Ok @{ Removed = [int]$r.Removed; Skipped = [int]$r.Skipped; Failed = [int]$r.Failed }
        }

        'recycle' {
            # DiskMap: move files or folders to the Recycle Bin, with this account's rights.
            # Never a permanent delete: see modules\Recycle.ps1.
            $results = @()
            foreach ($raw in @($p.paths | Select-Object -First 5000)) {
                $path = [string]$raw
                $res = @{ path = $path; ok = $false; error = $null }
                try {
                    if (-not $path -or -not [IO.Path]::IsPathRooted($path)) { throw 'Chemin invalide' }
                    if (-not ([IO.Directory]::Exists($path) -or [IO.File]::Exists($path))) { throw 'Chemin introuvable' }
                    $why = Move-WinCleanToRecycleBin -Path $path
                    if ($why) { throw $why }
                    $res.ok = $true
                }
                catch {
                    $res.error = [string]$_.Exception.Message
                    if (-not $res.error) { $res.error = [string]$_ }
                }
                $results += $res
            }
            Ok @{ results = $results }
        }

        default {
            Fail "Action inconnue: $action"
        }
    }
}
catch {
    Fail $_.Exception.Message
    exit 1
}
