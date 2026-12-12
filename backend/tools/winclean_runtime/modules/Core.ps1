# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

#Requires -Version 5.1
# Core.ps1 - Root, taille, log, exclusions utilisateur (fondation commune)

function Get-WinCleanBaseDir {
    if ($Global:WinCleanRoot -and (Test-Path -LiteralPath $Global:WinCleanRoot)) {
        return $Global:WinCleanRoot
    }
    if ($PSScriptRoot -and (Split-Path $PSScriptRoot -Leaf) -eq 'modules') {
        return (Split-Path $PSScriptRoot -Parent)
    }
    if ($PSScriptRoot -and (Split-Path $PSScriptRoot -Leaf) -eq 'api') {
        return (Split-Path $PSScriptRoot -Parent)
    }
    if ($PSScriptRoot) { return $PSScriptRoot }
    return (Get-Location).Path
}

# Alias historique (évite double Split-Path incorrect)
function Get-WinCleanRoot {
    Get-WinCleanBaseDir
}

function Format-WinCleanSize {
    param([long]$Bytes)
    if ($null -eq $Bytes) { $Bytes = 0 }
    if ($Bytes -lt 1KB) { return "$Bytes B" }
    if ($Bytes -lt 1MB) { return "{0:N1} KB" -f ($Bytes / 1KB) }
    if ($Bytes -lt 1GB) { return "{0:N1} MB" -f ($Bytes / 1MB) }
    return "{0:N2} GB" -f ($Bytes / 1GB)
}

function Write-WinCleanLog {
    param(
        [string]$Message,
        [string]$LogPath,
        [ValidateSet('INFO', 'WARN', 'ERROR', 'SKIP', 'OK')]
        [string]$Level = 'INFO'
    )
    $line = "[{0}] [{1}] {2}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level, $Message
    if ($LogPath) {
        Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8 -ErrorAction SilentlyContinue
    }
    if ($Global:WinCleanLogCallback) {
        try { & $Global:WinCleanLogCallback $line } catch { }
    }
}

function Get-WinCleanPathSizeBytes {
    param([string]$Path)
    if (-not $Path -or -not (Test-Path -LiteralPath $Path)) { return 0L }
    try {
        $item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
        if (-not $item.PSIsContainer) { return [long]$item.Length }
        $sum = [long]0
        Get-ChildItem -LiteralPath $Path -Recurse -Force -File -ErrorAction SilentlyContinue |
            ForEach-Object { $sum += $_.Length }
        return $sum
    }
    catch { return 0L }
}

function Get-WinCleanExclusionsPath {
    param([string]$BaseDir = $(Get-WinCleanBaseDir))
    Join-Path $BaseDir 'lists\user-exclusions.txt'
}

function Get-WinCleanUserExclusions {
    param([string]$BaseDir = $(Get-WinCleanBaseDir))
    $file = Get-WinCleanExclusionsPath -BaseDir $BaseDir
    if (-not (Test-Path -LiteralPath $file)) { return @() }
    Get-Content -LiteralPath $file -Encoding UTF8 -ErrorAction SilentlyContinue |
        ForEach-Object { $_.Trim() } |
        Where-Object { $_ -and $_ -notmatch '^\s*#' }
}

function Save-WinCleanUserExclusions {
    param(
        [string[]]$Patterns,
        [string]$BaseDir = $(Get-WinCleanBaseDir)
    )
    $file = Get-WinCleanExclusionsPath -BaseDir $BaseDir
    $dir = Split-Path $file -Parent
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $header = @(
        '# WinCleaner — exclusions utilisateur (un motif ou chemin par ligne)'
        '# Les chemins contenant un motif sont ignorés au nettoyage / purge'
        ''
    )
    $body = @($Patterns | ForEach-Object { $_.Trim() } | Where-Object { $_ } | Select-Object -Unique)
    ($header + $body) | Set-Content -LiteralPath $file -Encoding UTF8
    return $file
}

function Get-WinCleanTrustedBases {
    # Windows folder and the user's profile folder, from sources only administrators can change:
    # GetSystemDirectory and HKLM ProfileList. Never from %WINDIR%, %USERPROFILE%, %TEMP% or other
    # environment values: HKCU\Environment sets them for the elevated Hub too.
    if ($script:WinCleanTrustedBases) { return $script:WinCleanTrustedBases }
    $win = [System.IO.Path]::GetFullPath((Split-Path ([Environment]::SystemDirectory) -Parent)).TrimEnd('\')
    $bases = @($win)
    try {
        $sysDrive = [System.IO.Path]::GetPathRoot($win).TrimEnd('\')
        $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
        $key = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey("SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\$sid")
        if ($key) {
            try {
                $raw = [string]$key.GetValue('ProfileImagePath', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
            }
            finally { $key.Close() }
            $raw = $raw -ireplace '%SystemDrive%', $sysDrive
            if ($raw -and $raw -notmatch '%' -and [System.IO.Path]::IsPathRooted($raw)) {
                $bases += [System.IO.Path]::GetFullPath($raw).TrimEnd('\')
            }
        }
    }
    catch { }
    $script:WinCleanTrustedBases = $bases
    return $bases
}

function Get-WinCleanWindowsDir {
    return @(Get-WinCleanTrustedBases)[0]
}

function Test-WinCleanNoLinkOnPath {
    # True when no folder from the drive root down to Path (Path itself too with -IncludeSelf) is a
    # junction, symbolic link or other reparse point. A missing part ends nothing: it cannot redirect.
    param(
        [Parameter(Mandatory)][string]$Path,
        [switch]$IncludeSelf
    )
    try { $cur = [System.IO.Path]::GetFullPath($Path).TrimEnd('\') } catch { return $false }
    if (-not $IncludeSelf) { $cur = [System.IO.Path]::GetDirectoryName($cur) }
    while ($cur) {
        $attrs = $null
        try { $attrs = [System.IO.File]::GetAttributes($cur) }
        catch [System.IO.FileNotFoundException] { }
        catch [System.IO.DirectoryNotFoundException] { }
        catch { return $false }
        if ($null -ne $attrs -and ($attrs -band [System.IO.FileAttributes]::ReparsePoint)) { return $false }
        $parent = [System.IO.Path]::GetDirectoryName($cur)
        if (-not $parent -or $parent -eq $cur) { break }
        $cur = $parent
    }
    return $true
}

function Test-WinCleanSafeRoot {
    # A cleanup root: strictly inside the Windows folder or the user's profile folder (see
    # Get-WinCleanTrustedBases), with no junction or link from the drive root down to it.
    param([Parameter(Mandatory)][string]$Path)
    try { $full = [System.IO.Path]::GetFullPath($Path).TrimEnd('\') } catch { return $false }
    $inside = $false
    foreach ($b in @(Get-WinCleanTrustedBases)) {
        if ($full.StartsWith($b + '\', [System.StringComparison]::OrdinalIgnoreCase)) { $inside = $true; break }
    }
    if (-not $inside) { return $false }
    return (Test-WinCleanNoLinkOnPath -Path $full -IncludeSelf)
}

function Test-WinCleanInsideProfile {
    # Path strictly inside the user's profile folder (HKLM ProfileList, see Get-WinCleanTrustedBases).
    param([Parameter(Mandatory)][string]$Path)
    $bases = @(Get-WinCleanTrustedBases)
    if ($bases.Count -lt 2) { return $false }
    try { $full = [System.IO.Path]::GetFullPath($Path.Trim().Trim('"')).TrimEnd('\') } catch { return $false }
    return $full.StartsWith($bases[1] + '\', [System.StringComparison]::OrdinalIgnoreCase)
}

function Test-WinCleanAdminSid {
    # Accounts that hold admin rights already or run Windows services: SYSTEM, LOCAL SERVICE,
    # NETWORK SERVICE, Administrators and service SIDs (NT SERVICE\..., TrustedInstaller).
    param([string]$Sid)
    if ($Sid -in @('S-1-5-18', 'S-1-5-19', 'S-1-5-20', 'S-1-5-32-544')) { return $true }
    return ($Sid -like 'S-1-5-80-*')
}

function Test-WinCleanAdminOnlySecurity {
    # One folder's owner and permissions (Test-WinCleanAdminOnlyFolder). -Strict: the folder the
    # administrator PowerShell goes into; otherwise a folder above it.
    param(
        [Parameter(Mandatory)][System.Security.AccessControl.FileSystemSecurity]$Security,
        [switch]$Strict
    )
    # DELETE_CHILD, DELETE, WRITE_DAC, WRITE_OWNER, GENERIC_ALL, GENERIC_WRITE
    $replace = 0x40 -bor 0x10000 -bor 0x40000 -bor 0x80000 -bor 0x10000000 -bor 0x40000000
    # + ADD_FILE, ADD_SUBDIRECTORY, WRITE_EA, WRITE_ATTRIBUTES
    $write = $replace -bor 0x2 -bor 0x4 -bor 0x10 -bor 0x100
    $mask = if ($Strict) { $write } else { $replace }
    try {
        $owner = $Security.GetOwner([System.Security.Principal.SecurityIdentifier])
        $rules = @($Security.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]))
    }
    catch { return $false }
    if (-not $owner -or -not (Test-WinCleanAdminSid $owner.Value)) { return $false }
    foreach ($r in $rules) {
        if ($r.AccessControlType -ne [System.Security.AccessControl.AccessControlType]::Allow) { continue }
        $sid = $r.IdentityReference.Value
        if ((Test-WinCleanAdminSid $sid) -or $sid -in @('S-1-3-0', 'S-1-3-1', 'S-1-3-4')) { continue }
        $rights = [long][int]$r.FileSystemRights -band 0xFFFFFFFFL
        $inheritOnly = [bool]($r.PropagationFlags -band [System.Security.AccessControl.PropagationFlags]::InheritOnly)
        $handedDown = $r.InheritanceFlags -ne [System.Security.AccessControl.InheritanceFlags]::None
        if (((-not $inheritOnly) -or ($Strict -and $handedDown)) -and ($rights -band $mask)) { return $false }
    }
    return $true
}

function Get-WinCleanFolderSecurity {
    # Owner and permissions of one folder (replaced in tests).
    param([Parameter(Mandatory)][string]$Path)
    return [System.IO.Directory]::GetAccessControl($Path, [System.Security.AccessControl.AccessControlSections]'Owner, Access')
}

function Test-WinCleanAdminOnlyFolder {
    # True when, by the ACL Windows enforces, only administrators (Test-WinCleanAdminSid) can
    # change Path and every folder above it. Above Path, no other account may own a folder,
    # delete or rename it (DELETE, DELETE_CHILD on its parent), or change its permissions
    # (WRITE_DAC, WRITE_OWNER). With -Strict, Path itself must not take new files, folders or
    # attributes from another account either, nor hand such rights down to what it holds: the
    # administrator PowerShell is about to go inside it. -SelfOnly checks Path alone, for a
    # folder whose parents were checked already. CREATOR OWNER, CREATOR GROUP and OWNER RIGHTS
    # stand for the owner, which is checked.
    param(
        [Parameter(Mandatory)][string]$Path,
        [switch]$Strict,
        [switch]$SelfOnly
    )
    try { $cur = [System.IO.Path]::GetFullPath($Path).TrimEnd('\') } catch { return $false }
    $first = $true
    while ($cur) {
        $dir = $cur
        if ($dir.Length -eq 2 -and $dir[1] -eq ':') { $dir += '\' }
        try {
            $item = Get-Item -LiteralPath $dir -Force -ErrorAction Stop
            if (-not $item.PSIsContainer -or ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint)) { return $false }
            $acl = Get-WinCleanFolderSecurity -Path $dir
        }
        catch { return $false }
        if (-not (Test-WinCleanAdminOnlySecurity -Security $acl -Strict:($first -and $Strict))) { return $false }
        if ($SelfOnly) { break }
        $first = $false
        $parent = [System.IO.Path]::GetDirectoryName($cur)
        if (-not $parent -or $parent -eq $cur) { break }
        $cur = $parent.TrimEnd('\')
    }
    return $true
}

function Test-WinCleanCleanRoot {
    # A folder the cleanup may empty: Test-WinCleanSafeRoot, and in the administrator PowerShell
    # ($Global:WinCleanAdminOnlyMode, set by api\Invoke-WinCleanApi.ps1) only a folder that just
    # administrators can change, with the folders above it (Test-WinCleanAdminOnlyFolder -Strict).
    param([Parameter(Mandatory)][string]$Path)
    if (-not (Test-WinCleanSafeRoot -Path $Path)) { return $false }
    if ($Global:WinCleanAdminOnlyMode -and -not (Test-WinCleanAdminOnlyFolder -Path $Path -Strict)) { return $false }
    return $true
}

function Test-WinCleanMayEnter {
    # A folder met inside a cleanup that may be walked into: not a junction or link and, as
    # administrator, one only administrators can change.
    param([Parameter(Mandatory)]$Item)
    if ($Item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) { return $false }
    if ($Global:WinCleanAdminOnlyMode -and -not (Test-WinCleanAdminOnlyFolder -Path $Item.FullName -Strict -SelfOnly)) { return $false }
    return $true
}

function Get-WinCleanFilesNoLink {
    # Files under Path whose name matches Filter, like Get-ChildItem -Recurse -File, without
    # walking a junction or link (Windows PowerShell 5.1 -Recurse does) and, as administrator,
    # without entering a folder another account can change (Test-WinCleanMayEnter).
    param(
        [Parameter(Mandatory)][string]$Path,
        [string]$Filter = '*'
    )
    $stack = New-Object System.Collections.Generic.Stack[string]
    $stack.Push($Path)
    while ($stack.Count -gt 0) {
        $dir = $stack.Pop()
        foreach ($c in @(Get-ChildItem -LiteralPath $dir -Force -ErrorAction SilentlyContinue)) {
            if ($c.PSIsContainer) {
                if (Test-WinCleanMayEnter -Item $c) { $stack.Push($c.FullName) }
            }
            elseif ($c.Name -like $Filter) {
                $c
            }
        }
    }
}

function Test-WinCleanPathExcluded {
    param(
        [string]$Path,
        [string]$BaseDir = $(Get-WinCleanBaseDir),
        [string[]]$Exclusions = $null
    )
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    if ($null -eq $Exclusions) {
        $Exclusions = @(Get-WinCleanUserExclusions -BaseDir $BaseDir)
    }
    if (-not $Exclusions -or $Exclusions.Count -eq 0) { return $false }
    $full = $Path
    try {
        if (Test-Path -LiteralPath $Path) {
            $full = [IO.Path]::GetFullPath($Path)
        }
    } catch { }
    foreach ($ex in $Exclusions) {
        if ([string]::IsNullOrWhiteSpace($ex)) { continue }
        if ($full -like "*$ex*" -or $full -eq $ex) { return $true }
        # Motif wildcard explicite
        if ($ex -match '[\*\?]' -and $full -like $ex) { return $true }
    }
    return $false
}

function Get-WinCleanSessionLogPath {
    param([string]$BaseDir = $(Get-WinCleanBaseDir))
    $logsDir = Join-Path $BaseDir 'logs'
    if (-not (Test-Path $logsDir)) { New-Item -ItemType Directory -Path $logsDir -Force | Out-Null }
    $marker = Join-Path $logsDir 'current-session.logpath'
    if (Test-Path -LiteralPath $marker) {
        $existing = (Get-Content -LiteralPath $marker -Raw -ErrorAction SilentlyContinue).Trim()
        if ($existing -and (Test-Path -LiteralPath $existing)) {
            return $existing
        }
    }
    $path = Join-Path $logsDir ("winclean-{0}.log" -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
    '' | Set-Content -LiteralPath $path -Encoding UTF8
    Set-Content -LiteralPath $marker -Value $path -Encoding UTF8
    return $path
}

function Get-WinCleanProgressPath {
    param([string]$BaseDir = $(Get-WinCleanBaseDir))
    $logsDir = Join-Path $BaseDir 'logs'
    if (-not (Test-Path $logsDir)) { New-Item -ItemType Directory -Path $logsDir -Force | Out-Null }
    Join-Path $logsDir 'job-progress.json'
}

function Write-WinCleanProgressFile {
    param(
        [string]$Path = $Global:WinCleanProgressPath,
        [int]$Percent = 0,
        [string]$Phase = '',
        [string]$Detail = '',
        [bool]$Done = $false,
        [string]$ErrorMessage = $null
    )
    if (-not $Path) { return }
    $obj = [ordered]@{
        percent   = [Math]::Max(0, [Math]::Min(100, [int]$Percent))
        phase     = [string]$Phase
        detail    = [string]$Detail
        done      = [bool]$Done
        error     = $ErrorMessage
        updatedAt = (Get-Date).ToString('o')
    }
    try {
        $json = ($obj | ConvertTo-Json -Compress)
        [System.IO.File]::WriteAllText($Path, $json, [System.Text.UTF8Encoding]::new($false))
    } catch { }
}

function Write-WinCleanProgress {
    param(
        [int]$Percent = 0,
        [string]$Phase = '',
        [string]$Detail = '',
        [bool]$Done = $false,
        [string]$ErrorMessage = $null
    )
    Write-WinCleanProgressFile -Path $Global:WinCleanProgressPath -Percent $Percent -Phase $Phase -Detail $Detail -Done $Done -ErrorMessage $ErrorMessage
}
