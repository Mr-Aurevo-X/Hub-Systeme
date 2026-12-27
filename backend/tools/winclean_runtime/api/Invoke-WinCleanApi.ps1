# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

#Requires -Version 5.1
<#
.SYNOPSIS
  Pont JSON WinClean — lit une requête, appelle les modules, écrit une réponse.
.PARAMETER InFile
  Chemin JSON entrée { "action": "...", "payload": { } }
.PARAMETER OutFile
  Chemin JSON sortie
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$InFile,
    [Parameter(Mandatory)][string]$OutFile
)

$ErrorActionPreference = 'Continue'
# Forcer UTF-8 pour les chaînes / JSON (accents FR)
try {
    [Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $global:OutputEncoding = [System.Text.UTF8Encoding]::new($false)
} catch { }
# api\ -> parent = Cleaner root
$Global:WinCleanRoot = Split-Path $PSScriptRoot -Parent

$modDir = Join-Path $Global:WinCleanRoot 'modules'
# Charger en UTF-8 au scope script (PS 5.1 + ForEach-Object perdrait les fonctions)
$utf8NoBom = New-Object System.Text.UTF8Encoding $false
foreach ($modName in @(
        'Core.ps1'
        'Elevate.ps1'
        'RestorePoint.ps1'
        'Cleanup.Categories.ps1'
        'Cleanup.Scanner.ps1'
        'Cleanup.Cleaner.ps1'
        'Traces.ps1'
        'Debloat.Apps.ps1'
        'Debloat.Policy.ps1'
        'Features.ps1'
        'Health.ps1'
        'Startup.ps1'
        'Report.ps1'
        'Purge.ps1'
    )) {
    $modPath = Join-Path $modDir $modName
    if (-not (Test-Path -LiteralPath $modPath)) { throw "Module manquant: $modPath" }
    $code = [System.IO.File]::ReadAllText($modPath, $utf8NoBom)
    if ($code.Length -gt 0 -and [int][char]$code[0] -eq 0xFEFF) {
        $code = $code.Substring(1)
    }
    . ([scriptblock]::Create($code))
}

# This PowerShell runs with the Hub's admin rights: it cleans only folders that just
# administrators can change (Test-WinCleanAdminOnlyFolder, Core.ps1). The user's own files are
# cleaned by api\Invoke-WinCleanUserApi.ps1, without admin rights (wincleaner/user_worker.py).
$Global:WinCleanAdminOnlyMode = $true

$logsDir = Join-Path $Global:WinCleanRoot 'logs'
if (-not (Test-Path $logsDir)) { New-Item -ItemType Directory -Path $logsDir -Force | Out-Null }
$Global:WinCleanCurrentLog = Get-WinCleanSessionLogPath -BaseDir $Global:WinCleanRoot
$Global:WinCleanProgressPath = Get-WinCleanProgressPath -BaseDir $Global:WinCleanRoot

function Write-ApiResponse {
    param($Obj)
    $json = $Obj | ConvertTo-Json -Depth 12 -Compress
    [System.IO.File]::WriteAllText($OutFile, $json, [System.Text.UTF8Encoding]::new($false))
}

function Ok($data = $null) {
    Write-WinCleanProgress -Percent 100 -Phase 'Terminé' -Detail '' -Done $true
    Write-ApiResponse @{ ok = $true; error = $null; data = $data }
}

function Fail([string]$msg) {
    Write-WinCleanProgress -Percent 100 -Phase 'Erreur' -Detail $msg -Done $true -ErrorMessage $msg
    Write-ApiResponse @{ ok = $false; error = $msg; data = $null }
}

try {
    if (-not (Test-Path -LiteralPath $InFile)) { Fail "InFile introuvable: $InFile"; exit 1 }
    $raw = [System.IO.File]::ReadAllText($InFile, [System.Text.Encoding]::UTF8)
    $req = $raw | ConvertFrom-Json
    $action = [string]$req.action
    $p = $req.payload
    if (-not $p) { $p = [pscustomobject]@{} }
    Write-WinCleanProgress -Percent 1 -Phase $action -Detail 'Démarrage...' -Done $false

    switch ($action) {
        'ping' {
            Ok @{
                admin = [bool](Test-WinCleanAdmin)
                root  = $Global:WinCleanRoot
                log   = $Global:WinCleanCurrentLog
            }
        }

        'getHealth' {
            Write-WinCleanProgress -Percent 10 -Phase 'Santé' -Detail 'Disques...'
            $disks = @(Get-WinCleanDisks)
            Write-WinCleanProgress -Percent 35 -Phase 'Santé' -Detail 'Dossiers cibles...'
            $folders = @(Get-WinCleanTargetFolders)
            Write-WinCleanProgress -Percent 80 -Phase 'Santé' -Detail 'Stats...'
            $stats = Get-WinCleanSessionStats -BaseDir $Global:WinCleanRoot
            Ok @{
                disks   = $disks
                folders = $folders
                stats   = $stats
                admin   = [bool](Test-WinCleanAdmin)
            }
        }

        'getLargeFiles' {
            Write-WinCleanProgress -Percent 15 -Phase 'Gros fichiers' -Detail 'Scan en cours...'
            $min = 100MB
            if ($p.minBytes) { $min = [long]$p.minBytes }
            $top = 20
            if ($p.top) { $top = [int]$p.top }
            $res = Get-WinCleanLargeFiles -MinBytes $min -Top $top
            Write-WinCleanProgress -Percent 90 -Phase 'Gros fichiers' -Detail ("{0} fichiers" -f $res.Count)
            Ok $res
        }

        'getCategories' {
            $cats = Get-WinCleanCategories
            $list = @()
            foreach ($key in $cats.Keys) {
                $c = $cats[$key]
                $list += @{
                    Id          = $c.Id
                    Label       = $c.Label
                    Description = $c.Description
                    NeedsAdmin  = [bool]$c.NeedsAdmin
                    Scope       = [string]$c.Scope
                    DefaultOn   = [bool]$c.DefaultOn
                    Profiles    = @($c.Profiles)
                    TracesOnly  = [bool]$c.TracesOnly
                    ConfirmStrong = [bool]$c.ConfirmStrong
                }
            }
            Ok @{ categories = $list }
        }

        'listTraces' {
            $ids = @()
            if ($p.ids) { $ids = @($p.ids) }
            Write-WinCleanProgress -Percent 5 -Phase 'Traces' -Detail 'Lecture...'
            $res = Invoke-WinCleanListTraces -CategoryIds $ids
            Ok $res
        }

        'scanClean' {
            # Admin categories only (Invoke-WinCleanScan); userBytes is what the worker without
            # admin rights found in the user's own files (added by host_api.py, for the stats).
            $ids = @($p.ids | Where-Object { $_ })
            $userBytes = [long]0
            if ($p.userBytes) { $userBytes = [Math]::Max([long]0, [long]$p.userBytes) }
            Write-WinCleanProgress -Percent 5 -Phase 'Analyse' -Detail 'Démarrage...'
            $scan = Invoke-WinCleanScan -CategoryIds $ids
            Save-WinCleanSessionStats -BaseDir $Global:WinCleanRoot -ScanBytes ([long]$scan.TotalBytes + $userBytes)
            $catList = @()
            foreach ($k in $scan.Categories.Keys) {
                $c = $scan.Categories[$k]
                $catList += @{
                    Id       = $c.Id
                    Label    = $c.Label
                    Bytes    = [long]$c.Bytes
                    Count    = [int]$c.Count
                    SizeText = $c.SizeText
                }
            }
            Ok @{
                categories = $catList
                totalBytes = [long]$scan.TotalBytes
                totalText  = $scan.TotalText
            }
        }

        'runClean' {
            # Admin categories only (Invoke-WinCleanCleanup); host_api.py sends the user's own to the
            # worker without admin rights first, and its count as userFreedBytes, for the stats.
            $ids = @($p.ids | Where-Object { $_ })
            $userFreed = [long]0
            if ($p.userFreedBytes) { $userFreed = [Math]::Max([long]0, [long]$p.userFreedBytes) }
            # UI Traces segment sends TracesOnly=true — keep only trace category ids.
            $tracesOnly = $false
            if ($null -ne $p.TracesOnly) { $tracesOnly = [bool]$p.TracesOnly }
            elseif ($null -ne $p.tracesOnly) { $tracesOnly = [bool]$p.tracesOnly }
            if ($tracesOnly) {
                $traceIds = @(Get-WinCleanTraceCategoryIds)
                $ids = @($ids | Where-Object { $traceIds -contains $_ })
            }
            # Disk free space before / after: measured by host_api.py around both processes.
            $result = Invoke-WinCleanCleanup -CategoryIds $ids -LogPath $Global:WinCleanCurrentLog
            Save-WinCleanSessionStats -BaseDir $Global:WinCleanRoot -FreedBytes ([long]$result.FreedBytes + $userFreed)
            Ok @{
                FreedBytes = [long]$result.FreedBytes
                FreedText  = $result.FreedText
                tracesOnly = $tracesOnly
            }
        }

        'getBloatApps' {
            Write-WinCleanProgress -Percent 20 -Phase 'Debloat' -Detail 'Scan AppX...'
            $apps = @(Get-WinCleanBloatApps -BaseDir $Global:WinCleanRoot)
            Write-WinCleanProgress -Percent 90 -Phase 'Debloat' -Detail ("{0} apps" -f $apps.Count)
            Ok @{ apps = $apps }
        }

        'removeBloat' {
            $names = @($p.names)
            if (-not $names) { Fail 'names requis'; break }
            Write-WinCleanProgress -Percent 10 -Phase 'Debloat' -Detail 'Préparation...'
            $all = @(Get-WinCleanBloatApps -BaseDir $Global:WinCleanRoot)
            $sel = @($all | Where-Object { $names -contains $_.Name })
            foreach ($a in $sel) { $a.Selected = $true }
            Write-WinCleanProgress -Percent 30 -Phase 'Debloat' -Detail ("Suppression {0}..." -f $sel.Count)
            $r = Remove-WinCleanBloatApps -Apps $sel -LogPath $Global:WinCleanCurrentLog -BaseDir $Global:WinCleanRoot
            Ok $r
        }

        'runOptimizations' {
            # Missing keys must NOT coerce to $false ([bool]$null → $false) — defaults = all on.
            $doPrivacy = if ($null -ne $p.privacy) { [bool]$p.privacy } else { $true }
            $doTasks = if ($null -ne $p.tasks) { [bool]$p.tasks } else { $true }
            $doServices = if ($null -ne $p.services) { [bool]$p.services } else { $true }
            $doFeatures = if ($null -ne $p.features) { [bool]$p.features } else { $true }
            $doComponent = if ($null -ne $p.componentCleanup) { [bool]$p.componentCleanup } else { $true }
            Write-WinCleanProgress -Percent 10 -Phase 'Optimisations' -Detail 'Application...'
            Invoke-WinCleanOptimizations `
                -Privacy:$doPrivacy `
                -Tasks:$doTasks `
                -Services:$doServices `
                -BaseDir $Global:WinCleanRoot `
                -LogPath $Global:WinCleanCurrentLog
            Write-WinCleanProgress -Percent 60 -Phase 'Optimisations' -Detail 'Features...'
            if ($doFeatures -or $doComponent) {
                Invoke-WinCleanFeatures `
                    -OptionalFeatures:$doFeatures `
                    -ComponentCleanup:$doComponent `
                    -LogPath $Global:WinCleanCurrentLog
            }
            Ok @{
                message = 'Optimisations appliquées'
                privacy = $doPrivacy
                tasks = $doTasks
                services = $doServices
                features = $doFeatures
                componentCleanup = $doComponent
            }
        }

        'analyzeWinSxS' {
            Write-WinCleanProgress -Percent 20 -Phase 'WinSxS' -Detail 'Analyse DISM...'
            Ok (Invoke-WinCleanAnalyzeComponentStore -LogPath $Global:WinCleanCurrentLog)
        }

        'dismRestoreHealth' {
            Write-WinCleanProgress -Percent 5 -Phase 'DISM' -Detail 'RestoreHealth (long)...'
            Ok (Invoke-WinCleanDismRestoreHealth -LogPath $Global:WinCleanCurrentLog)
        }

        'sfcScan' {
            Write-WinCleanProgress -Percent 5 -Phase 'SFC' -Detail 'scannow (long)...'
            Ok (Invoke-WinCleanSfcScan -LogPath $Global:WinCleanCurrentLog)
        }

        'getStartup' {
            Ok @{ items = @(Get-WinCleanStartupItems) }
        }

        'disableStartup' {
            $keys = @($p.items)
            if (-not $keys) { Fail 'items requis'; break }
            # Machine-wide entries only (HKLM Run keys, all-users Startup folder): the user's own
            # (HKCU Run, their Startup folder) are turned off by the worker without admin rights.
            $all = @(Get-WinCleanStartupItems | Where-Object { $_.Source -in @('Registry Machine', 'Registry Machine32', 'CommonStartup') })
            $sel = @()
            foreach ($k in $keys) {
                $hit = $all | Where-Object {
                    $_.Name -eq $k.name -and $_.Source -eq $k.source -and $_.Kind -eq $k.kind
                } | Select-Object -First 1
                if ($hit) {
                    $hit.Selected = $true
                    $sel += $hit
                }
            }
            $r = Disable-WinCleanStartupItems -Items $sel -LogPath $Global:WinCleanCurrentLog -BaseDir $Global:WinCleanRoot
            Ok $r
        }

        'findPurge' {
            $kw = [string]$p.keyword
            if ([string]::IsNullOrWhiteSpace($kw)) { Fail 'keyword requis'; break }
            Write-WinCleanProgress -Percent 15 -Phase 'Purge' -Detail 'Apps installées...'
            $apps = @(Find-WinCleanInstalledApps -Keyword $kw -BaseDir $Global:WinCleanRoot)
            $locs = @($apps | Where-Object { $_.Path } | ForEach-Object { $_.Path } | Select-Object -Unique)
            Write-WinCleanProgress -Percent 45 -Phase 'Purge' -Detail 'Restes...'
            $left = @(Find-WinCleanLeftovers -Keyword $kw -InstallLocations $locs -BaseDir $Global:WinCleanRoot)
            Write-WinCleanProgress -Percent 90 -Phase 'Purge' -Detail ("{0} apps / {1} restes" -f $apps.Count, $left.Count)
            Ok @{ apps = $apps; leftovers = $left }
        }

        'officialUninstall' {
            # Uninstall commands are never taken from the caller: they are read again from the
            # registry / AppX for the keyword, and the caller only picks entries by index.
            $kw = [string]$p.keyword
            $picks = @($p.picks | Where-Object { $_ -ne $null } | ForEach-Object { [int]$_ })
            $names = @($p.names | ForEach-Object { [string]$_ })
            # Count, not -not: @(0), the first line alone, is false in PowerShell.
            if ([string]::IsNullOrWhiteSpace($kw) -or $picks.Count -eq 0 -or $names.Count -ne $picks.Count) { Fail 'keyword et selection requis'; break }
            $found = @(Find-WinCleanInstalledApps -Keyword $kw -BaseDir $Global:WinCleanRoot)
            $results = @()
            for ($n = 0; $n -lt $picks.Count; $n++) {
                $i = $picks[$n]
                # The list may have changed since the search: the name the user confirmed must match.
                if ($i -lt 0 -or $i -ge $found.Count -or [string]$found[$i].Name -cne $names[$n]) { continue }
                $results += (Invoke-WinCleanOfficialUninstall -App $found[$i] -LogPath $Global:WinCleanCurrentLog -BaseDir $Global:WinCleanRoot)
            }
            if (-not $results) { Fail 'selection invalide'; break }
            Ok @{ results = $results }
        }

        'purgeLeftovers' {
            # Same rule for paths: only leftovers found again for this keyword can be deleted.
            $kw = [string]$p.keyword
            $picks = @($p.picks | Where-Object { $_ -ne $null } | ForEach-Object { [int]$_ })
            $names = @($p.names | ForEach-Object { [string]$_ })
            # Count, not -not: @(0), the first line alone, is false in PowerShell.
            if ([string]::IsNullOrWhiteSpace($kw) -or $picks.Count -eq 0 -or $names.Count -ne $picks.Count) { Fail 'keyword et selection requis'; break }
            $apps = @(Find-WinCleanInstalledApps -Keyword $kw -BaseDir $Global:WinCleanRoot)
            $locs = @($apps | Where-Object { $_.Path } | ForEach-Object { $_.Path } | Select-Object -Unique)
            $found = @(Find-WinCleanLeftovers -Keyword $kw -InstallLocations $locs -BaseDir $Global:WinCleanRoot)
            $hits = @()
            for ($n = 0; $n -lt $picks.Count; $n++) {
                $i = $picks[$n]
                if ($i -lt 0 -or $i -ge $found.Count) { continue }
                $h = $found[$i]
                $shown = if ($h.Path) { [string]$h.Path } else { [string]$h.Name }
                if ($shown -cne $names[$n]) { continue }
                $hits += [PSCustomObject]@{
                    Selected = $true
                    Verdict  = [string]$h.Verdict
                    Kind     = [string]$h.Kind
                    Name     = [string]$h.Name
                    Path     = [string]$h.Path
                    Bytes    = [long]$h.Bytes
                }
            }
            if (-not $hits) { Fail 'selection invalide'; break }
            # Deleted here only in folders that just administrators can change; every other
            # leftover goes back to host_api.py for the worker without admin rights.
            $adminHits = @()
            $userHits = @()
            foreach ($h in $hits) {
                if ($h.Kind -eq 'Process' -or -not $h.Path -or (Test-WinCleanAdminOnlyHit -Path $h.Path)) { $adminHits += $h }
                else { $userHits += $h }
            }
            $r = @{ Removed = 0; Skipped = 0; Failed = 0 }
            if ($adminHits) {
                $r = Remove-WinCleanLeftoverHits -Hits $adminHits -LogPath $Global:WinCleanCurrentLog -BaseDir $Global:WinCleanRoot
            }
            Ok @{
                Removed  = $r.Removed
                Skipped  = $r.Skipped
                Failed   = $r.Failed
                userHits = @($userHits)
            }
        }

        'getExclusions' {
            Ok @{ exclusions = @(Get-WinCleanUserExclusions -BaseDir $Global:WinCleanRoot) }
        }

        'setExclusions' {
            $patterns = @($p.exclusions)
            if ($null -eq $patterns) { $patterns = @() }
            $path = Save-WinCleanUserExclusions -Patterns $patterns -BaseDir $Global:WinCleanRoot
            Ok @{
                path = $path
                exclusions = @(Get-WinCleanUserExclusions -BaseDir $Global:WinCleanRoot)
            }
        }

        'getSessions' {
            Ok @{
                undo    = @(Get-WinCleanUndoFiles -BaseDir $Global:WinCleanRoot)
                logs    = @(Get-WinCleanSessionLogs -BaseDir $Global:WinCleanRoot)
                stats   = (Get-WinCleanSessionStats -BaseDir $Global:WinCleanRoot)
            }
        }

        'exportReport' {
            $path = Export-WinCleanHtmlReport -BaseDir $Global:WinCleanRoot `
                -Disks @(Get-WinCleanDisks) `
                -Stats (Get-WinCleanSessionStats -BaseDir $Global:WinCleanRoot)
            Ok @{ path = $path }
        }

        'createRestorePoint' {
            Ok (New-WinCleanRestorePoint)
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
