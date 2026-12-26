# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

#Requires -Version 5.1
# Purge.ps1 - Désinstalleur intelligent
# Verdicts:
#   Safe      — exclusif au mot-clé, suppression autorisée (défaut sélectionné)
#   Shared    — zone ambiguë / partagée, confirmation manuelle
#   Protected — SystemGuard, listes protect-paths/keep, exclusions user — jamais auto
# Exclusions utilisateur (lists\user-exclusions.txt) → Protected via SystemGuard + skip purge.

function Get-WinCleanProtectPatterns {
    param([string]$BaseDir = $Global:WinCleanRoot)
    if (-not $BaseDir) { $BaseDir = Get-WinCleanBaseDir }
    $file = Join-Path $BaseDir 'lists\protect-paths.txt'
    $patterns = @(Read-WinCleanListFile $file)
    $keep = Join-Path $BaseDir 'lists\keep-apps.txt'
    $patterns += @(Read-WinCleanListFile $keep)
    $patterns += @(Get-WinCleanUserExclusions -BaseDir $BaseDir)
    return @($patterns | Select-Object -Unique)
}

function Test-WinCleanSystemGuard {
    param(
        [string]$Path = $null,
        [string]$Name = $null,
        [string]$ProcessName = $null,
        [string]$BaseDir = $Global:WinCleanRoot
    )

    $criticalProcs = @(
        'csrss', 'lsass', 'services', 'winlogon', 'smss', 'svchost', 'System',
        'explorer', 'fontdrvhost', 'dwm', 'RuntimeBroker', 'SearchHost',
        'StartMenuExperienceHost', 'SystemSettings', 'SecurityHealthService',
        'MsMpEng', 'NisSrv', 'Idle'
    )
    if ($ProcessName) {
        $pn = ($ProcessName -replace '\.exe$', '')
        if ($criticalProcs -contains $pn) {
            return @{ Blocked = $true; Reason = "Processus critique Windows ($pn)" }
        }
    }

    $patterns = Get-WinCleanProtectPatterns -BaseDir $BaseDir
    $check = @()
    if ($Path) { $check += $Path }
    if ($Name) { $check += $Name }
    if ($ProcessName) { $check += $ProcessName }

    foreach ($c in $check) {
        if ([string]::IsNullOrWhiteSpace($c)) { continue }
        $full = $c
        try {
            if ($Path -and (Test-Path -LiteralPath $Path)) {
                $full = [IO.Path]::GetFullPath($Path)
            }
        } catch { }

        # Hub containers (exact-ish)
        $hubs = @(
            $env:USERPROFILE
            $env:LOCALAPPDATA
            $env:APPDATA
            $env:ProgramData
            ${env:ProgramFiles}
            ${env:ProgramFiles(x86)}
            $env:WINDIR
            (Join-Path $env:USERPROFILE 'AppData')
        ) | Where-Object { $_ }
        foreach ($h in $hubs) {
            try {
                $hn = [IO.Path]::GetFullPath($h).TrimEnd('\')
                $fn = $full.TrimEnd('\')
                if ($fn -eq $hn) {
                    return @{ Blocked = $true; Reason = 'Conteneur système / profil (hub) - interdit' }
                }
            } catch { }
        }

        # Drive roots
        if ($full -match '^[A-Za-z]:\\?$') {
            return @{ Blocked = $true; Reason = 'Racine de lecteur - interdit' }
        }

        foreach ($p in $patterns) {
            if ($full -like "*$p*" -or ($Name -and $Name -like "*$p*") -or ($ProcessName -and $ProcessName -like "*$p*")) {
                # Allow dedicated child folders under AppData that only match keep for unrelated names
                if ($p -match '^(Steam|Epic|Discord|NVIDIA|AMD|Docker)$' -and $Name -and $Name -notlike "*$p*") {
                    continue
                }
                return @{ Blocked = $true; Reason = "Protégé (liste / OS) : $p" }
            }
        }

        if ($full -match '(?i)\\Windows(\\|$)' -or $full -match '(?i)\\System32(\\|$)' -or $full -match '(?i)\\WinSxS(\\|$)') {
            return @{ Blocked = $true; Reason = 'Dossier Windows critique' }
        }
    }

    return @{ Blocked = $false; Reason = '' }
}

# Get-WinCleanPathSizeBytes : Core.ps1

function Resolve-WinCleanLnkTarget {
    param([string]$LnkPath)
    try {
        $sh = New-Object -ComObject WScript.Shell
        $sc = $sh.CreateShortcut($LnkPath)
        return [string]$sc.TargetPath
    }
    catch { return $null }
}

function Get-WinCleanHitVerdict {
    param(
        [string]$Keyword,
        [string]$Kind,
        [string]$Name,
        [string]$Path,
        [string]$BaseDir = $Global:WinCleanRoot
    )

    $kw = $Keyword.Trim()
    $guard = Test-WinCleanSystemGuard -Path $Path -Name $Name -BaseDir $BaseDir
    if ($guard.Blocked) {
        return @{ Verdict = 'Protected'; Reason = $guard.Reason; Confidence = 0; Selected = $false }
    }

    if ($kw.Length -lt 3) {
        return @{ Verdict = 'Shared'; Reason = 'Mot-clé trop court - prudence'; Confidence = 40; Selected = $false }
    }

    $nameOk = $Name -and ($Name -like "*$kw*")
    $pathOk = $Path -and ($Path -like "*$kw*")
    $leaf = if ($Path) { Split-Path $Path -Leaf } else { '' }
    $leafExact = $leaf -and ($leaf -eq $kw -or $leaf -like "$kw*" -or $leaf -like "*$kw")

    $sharedHints = @(
        'Common Files', 'Microsoft Shared', 'dotnet', 'Microsoft.NET',
        'WindowsApps', 'Package Cache', 'Installer', 'Temp\Win'
    )
    foreach ($h in $sharedHints) {
        if ($Path -like "*$h*") {
            return @{ Verdict = 'Shared'; Reason = "Zone partagée ($h)"; Confidence = 45; Selected = $false }
        }
    }

    # Sibling check: parent has other dirs not matching keyword
    if ($Path -and (Test-Path -LiteralPath $Path)) {
        try {
            $parent = Split-Path $Path -Parent
            if ($parent -and (Test-Path -LiteralPath $parent)) {
                $siblings = @(Get-ChildItem -LiteralPath $parent -Directory -Force -ErrorAction SilentlyContinue |
                    Where-Object { $_.Name -notlike "*$kw*" -and $_.FullName -ne $Path })
                $parentLeaf = Split-Path $parent -Leaf
                $parentIsHub = $parentLeaf -match '^(AppData|Local|Roaming|LocalLow|Programs|Program Files|Program Files \(x86\)|ProgramData)$'
                if ($siblings.Count -gt 0 -and -not $leafExact -and -not $parentIsHub) {
                    # under a non-hub parent with unrelated siblings → shared-ish unless leaf exact
                    if (-not $leafExact) {
                        return @{
                            Verdict    = 'Shared'
                            Reason     = 'Dossier voisin d''autres apps (pas exclusif)'
                            Confidence = 50
                            Selected   = $false
                        }
                    }
                }
            }
        } catch { }
    }

    $dedicatedRoots = @(
        $env:LOCALAPPDATA
        $env:APPDATA
        (Join-Path $env:USERPROFILE 'AppData\LocalLow')
        ${env:ProgramFiles}
        ${env:ProgramFiles(x86)}
        [Environment]::GetFolderPath('Desktop')
        [Environment]::GetFolderPath('StartMenu')
        (Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu')
    ) | Where-Object { $_ }

    $underDedicated = $false
    foreach ($r in $dedicatedRoots) {
        if ($Path -and $Path.StartsWith($r, [StringComparison]::OrdinalIgnoreCase)) {
            $underDedicated = $true
            break
        }
    }

    if ($Kind -eq 'Process') {
        if ($pathOk -or $nameOk) {
            return @{ Verdict = 'Safe'; Reason = 'Processus lié au mot-clé (hors critiques)'; Confidence = 80; Selected = $true }
        }
        return @{ Verdict = 'Shared'; Reason = 'Processus ambigu'; Confidence = 40; Selected = $false }
    }

    if ($Kind -in @('Uninstall', 'AppX')) {
        if ($nameOk -and ($pathOk -or -not $Path)) {
            return @{ Verdict = 'Safe'; Reason = 'Programme / package nommé explicitement'; Confidence = 90; Selected = $true }
        }
        if ($nameOk) {
            return @{ Verdict = 'Safe'; Reason = 'Entrée désinstall nommée'; Confidence = 85; Selected = $true }
        }
    }

    if ($Kind -eq 'Shortcut') {
        if ($nameOk -or $pathOk) {
            return @{ Verdict = 'Safe'; Reason = 'Raccourci dédié'; Confidence = 85; Selected = $true }
        }
    }

    if ($Kind -eq 'Folder' -or $Kind -eq 'File') {
        if ($leafExact -and $underDedicated) {
            return @{ Verdict = 'Safe'; Reason = "Dossier/fichier exclusif ($leaf)"; Confidence = 95; Selected = $true }
        }
        if ($pathOk -and $underDedicated -and $nameOk) {
            return @{ Verdict = 'Safe'; Reason = 'Chemin AppData/Program Files dédié'; Confidence = 80; Selected = $true }
        }
        if ($pathOk -or $nameOk) {
            return @{ Verdict = 'Shared'; Reason = 'Correspondance partielle - vérifier'; Confidence = 55; Selected = $false }
        }
    }

    return @{ Verdict = 'Shared'; Reason = 'Ambigu - non coché'; Confidence = 35; Selected = $false }
}

function Find-WinCleanInstalledApps {
    param(
        [Parameter(Mandatory)][string]$Keyword,
        [string]$BaseDir = $Global:WinCleanRoot
    )

    $kw = $Keyword.Trim()
    $apps = @()

    $uninstallRoots = @(
        'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
        'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall'
    )

    foreach ($root in $uninstallRoots) {
        if (-not (Test-Path $root)) { continue }
        Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue | ForEach-Object {
            try {
                $p = Get-ItemProperty -LiteralPath $_.PSPath -ErrorAction Stop
                $dn = [string]$p.DisplayName
                if (-not $dn -or $dn -notlike "*$kw*") { return }
                $loc = [string]$p.InstallLocation
                $quiet = [string]$p.QuietUninstallString
                $uninst = if ($quiet) { $quiet } else { [string]$p.UninstallString }
                $bytes = 0L
                if ($p.EstimatedSize) { $bytes = [long]$p.EstimatedSize * 1KB }
                elseif ($loc) { $bytes = Get-WinCleanPathSizeBytes $loc }

                $v = Get-WinCleanHitVerdict -Keyword $kw -Kind 'Uninstall' -Name $dn -Path $loc -BaseDir $BaseDir
                $apps += [PSCustomObject]@{
                    Selected        = [bool]$v.Selected
                    Verdict         = $v.Verdict
                    Reason          = $v.Reason
                    Kind            = 'Uninstall'
                    Name            = $dn
                    Version         = [string]$p.DisplayVersion
                    Publisher       = [string]$p.Publisher
                    Path            = $loc
                    UninstallString = $uninst
                    MachineEntry    = $root.StartsWith('HKLM:')
                    Bytes           = $bytes
                    SizeText        = (Format-WinCleanSize $bytes)
                    PackageFullName = $null
                }
            }
            catch { }
        }
    }

    try {
        $pkgs = @()
        try { $pkgs += Get-AppxPackage -ErrorAction SilentlyContinue } catch { }
        try { $pkgs += Get-AppxPackage -AllUsers -ErrorAction SilentlyContinue } catch { }
        $pkgs | Where-Object { $_.Name -like "*$kw*" -or $_.PackageFullName -like "*$kw*" } |
            Sort-Object PackageFullName -Unique |
            ForEach-Object {
                $v = Get-WinCleanHitVerdict -Keyword $kw -Kind 'AppX' -Name $_.Name -Path $_.InstallLocation -BaseDir $BaseDir
                $bytes = Get-WinCleanPathSizeBytes $_.InstallLocation
                $apps += [PSCustomObject]@{
                    Selected        = [bool]$v.Selected
                    Verdict         = $v.Verdict
                    Reason          = $v.Reason
                    Kind            = 'AppX'
                    Name            = $_.Name
                    Version         = [string]$_.Version
                    Publisher       = [string]$_.Publisher
                    Path            = $_.InstallLocation
                    UninstallString = $null
                    Bytes           = $bytes
                    SizeText        = (Format-WinCleanSize $bytes)
                    PackageFullName = $_.PackageFullName
                }
            }
    }
    catch { }

    return @($apps | Sort-Object Verdict, Name)
}

function Find-WinCleanLeftovers {
    param(
        [Parameter(Mandatory)][string]$Keyword,
        [string[]]$InstallLocations = @(),
        [string]$BaseDir = $Global:WinCleanRoot,
        [int]$TimeoutSec = 40
    )

    $kw = $Keyword.Trim()
    $hits = New-Object System.Collections.Generic.List[object]
    $seen = @{}
    $sw = [Diagnostics.Stopwatch]::StartNew()

    function Add-Hit {
        param($Kind, $Name, $Path, $Extra = '')
        if (-not $Path -and -not $Name) { return }
        $key = "$Kind|$Path|$Name"
        if ($seen.ContainsKey($key)) { return }
        $seen[$key] = $true
        $bytes = if ($Path -and (Test-Path -LiteralPath $Path)) { Get-WinCleanPathSizeBytes $Path } else { 0L }
        $v = Get-WinCleanHitVerdict -Keyword $kw -Kind $Kind -Name $Name -Path $Path -BaseDir $BaseDir
        $hits.Add([PSCustomObject]@{
            Selected = [bool]$v.Selected
            Verdict  = $v.Verdict
            Reason   = $v.Reason
            Kind     = $Kind
            Name     = $Name
            Path     = $Path
            Bytes    = $bytes
            SizeText = (Format-WinCleanSize $bytes)
            Extra    = $Extra
        })
    }

    $roots = @(
        $env:LOCALAPPDATA
        $env:APPDATA
        (Join-Path $env:USERPROFILE 'AppData\LocalLow')
        $env:ProgramData
        ${env:ProgramFiles}
        ${env:ProgramFiles(x86)}
        (Join-Path $env:USERPROFILE 'Downloads')
        (Join-Path $env:USERPROFILE 'Documents')
        [Environment]::GetFolderPath('Desktop')
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_) }

    foreach ($loc in $InstallLocations) {
        if ($loc -and (Test-Path -LiteralPath $loc)) {
            Add-Hit -Kind 'Folder' -Name (Split-Path $loc -Leaf) -Path $loc -Extra 'InstallLocation'
        }
    }

    foreach ($root in $roots) {
        if ($sw.Elapsed.TotalSeconds -gt $TimeoutSec) { break }
        try {
            # Depth 1-2: direct children matching keyword
            Get-ChildItem -LiteralPath $root -Force -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -like "*$kw*" } |
                ForEach-Object {
                    $kind = if ($_.PSIsContainer) { 'Folder' } else { 'File' }
                    Add-Hit -Kind $kind -Name $_.Name -Path $_.FullName
                }

            # One level deeper for AppData-style
            Get-ChildItem -LiteralPath $root -Directory -Force -ErrorAction SilentlyContinue |
                ForEach-Object {
                    if ($sw.Elapsed.TotalSeconds -gt $TimeoutSec) { return }
                    Get-ChildItem -LiteralPath $_.FullName -Force -ErrorAction SilentlyContinue |
                        Where-Object { $_.Name -like "*$kw*" } |
                        ForEach-Object {
                            $kind = if ($_.PSIsContainer) { 'Folder' } else { 'File' }
                            Add-Hit -Kind $kind -Name $_.Name -Path $_.FullName
                        }
                }
        }
        catch { }
    }

    # Shortcuts
    $lnkDirs = @(
        [Environment]::GetFolderPath('Desktop')
        [Environment]::GetFolderPath('StartMenu')
        (Join-Path $env:ProgramData 'Microsoft\Windows\Start Menu\Programs')
        (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs')
    ) | Where-Object { $_ -and (Test-Path -LiteralPath $_) }

    foreach ($ld in $lnkDirs) {
        Get-ChildItem -LiteralPath $ld -Recurse -Filter '*.lnk' -Force -ErrorAction SilentlyContinue |
            ForEach-Object {
                $target = Resolve-WinCleanLnkTarget $_.FullName
                if ($_.BaseName -like "*$kw*" -or ($target -and $target -like "*$kw*")) {
                    Add-Hit -Kind 'Shortcut' -Name $_.Name -Path $_.FullName -Extra $target
                }
            }
    }

    # Processes
    Get-Process -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessName -like "*$kw*" } |
        ForEach-Object {
            $ppath = $null
            try { $ppath = $_.Path } catch { }
            $g = Test-WinCleanSystemGuard -ProcessName $_.ProcessName -Path $ppath -BaseDir $BaseDir
            if ($g.Blocked) {
                $hits.Add([PSCustomObject]@{
                    Selected = $false
                    Verdict  = 'Protected'
                    Reason   = $g.Reason
                    Kind     = 'Process'
                    Name     = $_.ProcessName
                    Path     = $ppath
                    Bytes    = 0L
                    SizeText = '-'
                    Extra    = "PID $($_.Id)"
                })
            }
            else {
                Add-Hit -Kind 'Process' -Name $_.ProcessName -Path $ppath -Extra "PID $($_.Id)"
            }
        }

    return @($hits | Sort-Object @{ Expression = {
        switch ($_.Verdict) { 'Safe' { 0 } 'Shared' { 1 } default { 2 } }
    } }, Name)
}

function Get-WinCleanAdminOnlyRoots {
    # Folders only an administrator can write to, as Windows reports them (not from the environment).
    $roots = @()
    try {
        $cv = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion' -ErrorAction Stop
        foreach ($n in @('ProgramFilesDir', 'ProgramFilesDir (x86)', 'ProgramW6432Dir')) {
            $v = $cv.$n
            if ($v) { $roots += [string]$v }
        }
    } catch { }
    $sys = [Environment]::SystemDirectory
    $roots += $sys
    $roots += (Join-Path (Split-Path -Parent $sys) 'SysWOW64')
    return @($roots | Where-Object { $_ } | ForEach-Object { [IO.Path]::GetFullPath($_).TrimEnd('\') + '\' } | Select-Object -Unique)
}

function Test-WinCleanAdminOnlyPath {
    param([string]$Path, [string[]]$Roots)
    try { $full = [IO.Path]::GetFullPath($Path.Trim().Trim('"')) } catch { return $false }
    foreach ($r in $Roots) {
        if ($full.StartsWith($r, [StringComparison]::OrdinalIgnoreCase)) { return $true }
    }
    return $false
}

function Get-WinCleanUninstallRefusal {
    # UninstallString comes from the registry, and HKCU entries can be written by any program the
    # user runs. This runtime runs as admin, so only an uninstaller nobody but an admin can swap is
    # started here: "msiexec /x {product code}", or an exe in Program Files with every path in its
    # arguments there too. Other Windows programs (schtasks, net...) are refused. Returns $null
    # when allowed, else the reason. UninstX starts the others with the user's normal rights.
    param([string]$Exe, [string]$ArgText, [bool]$MachineEntry = $false, [string[]]$Roots = (Get-WinCleanAdminOnlyRoots))
    if (-not $MachineEntry) { return 'entree du compte utilisateur : utilise UninstX, qui la lance sans droits admin' }
    $name = [IO.Path]::GetFileName($Exe.Trim().Trim('"')).ToLowerInvariant()
    if (-not $name.EndsWith('.exe')) { $name += '.exe' }
    $blocked = @('cmd.exe', 'powershell.exe', 'pwsh.exe', 'wscript.exe', 'cscript.exe', 'mshta.exe',
        'rundll32.exe', 'regsvr32.exe', 'reg.exe', 'regedit.exe', 'bitsadmin.exe', 'certutil.exe',
        'curl.exe', 'wget.exe', 'bash.exe', 'msbuild.exe', 'installutil.exe', 'regasm.exe',
        'regsvcs.exe', 'msxsl.exe', 'cmstp.exe', 'control.exe', 'conhost.exe', 'forfiles.exe')
    if ($blocked -contains $name) { return "programme refuse: $name" }
    $path = $Exe.Trim().Trim('"')
    if (-not [IO.Path]::IsPathRooted($path)) {
        $cmd = Get-Command -Name $path -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $cmd) { return "introuvable: $path" }
        $path = $cmd.Source
    }
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return "introuvable: $path" }
    if (-not (Test-WinCleanAdminOnlyPath -Path $path -Roots $Roots)) {
        return 'hors Program Files / System32 : utilise UninstX, qui le lance sans droits admin'
    }
    $sysDir = [Environment]::SystemDirectory
    $isMsi = $name -eq 'msiexec.exe'
    if ($isMsi -and $path -ne "$sysDir\msiexec.exe") { return "programme refuse: $path" }
    if (-not $isMsi -and [IO.Path]::GetFullPath($path) -match '(?i)\\Windows\\(System32|SysWOW64)\\') {
        return "programme refuse: $name"
    }
    if ($ArgText -match '%') { return 'variable d''environnement dans la commande' }
    foreach ($m in [regex]::Matches([string]$ArgText, '(?:[A-Za-z]:[\\/]|[\\/]{2})[^"*?<>|]*')) {
        if (-not (Test-WinCleanAdminOnlyPath -Path $m.Value -Roots $Roots)) {
            return "fichier hors Program Files / System32 : $($m.Value.Trim())"
        }
    }
    if ($isMsi) {
        $guid = '\{[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\}'
        $rule = '^(?i)\s*[/-](x|uninstall)\s*' + $guid + '(\s+[/-](q[nbrf]?[+!-]{0,2}|quiet|passive|norestart|promptrestart))*\s*$'
        if ($ArgText -notmatch $rule) { return 'msiexec : seul /x {code produit} est accepte' }
    }
    return $null
}

function Invoke-WinCleanOfficialUninstall {
    param(
        [Parameter(Mandatory)]$App,
        [string]$LogPath,
        [string]$BaseDir = $Global:WinCleanRoot
    )

    $guard = Test-WinCleanSystemGuard -Path $App.Path -Name $App.Name -BaseDir $BaseDir
    if ($guard.Blocked -or $App.Verdict -eq 'Protected') {
        Write-WinCleanLog -Message "Uninstall BLOQUÉ (Protected): $($App.Name) - $($guard.Reason)" -LogPath $LogPath -Level WARN
        return @{ Success = $false; Message = "Protégé - désinstall refusée: $($App.Name)" }
    }

    Write-WinCleanLog -Message "=== Désinstall officiel: $($App.Name) ($($App.Kind)) ===" -LogPath $LogPath

    try {
        if ($App.Kind -eq 'AppX' -and $App.PackageFullName) {
            Remove-AppxPackage -Package $App.PackageFullName -ErrorAction Stop
            try { Remove-AppxPackage -Package $App.PackageFullName -AllUsers -ErrorAction SilentlyContinue } catch { }
            Write-WinCleanLog -Message "AppX retiré: $($App.PackageFullName)" -LogPath $LogPath -Level OK
            return @{ Success = $true; Message = "AppX désinstallé: $($App.Name)" }
        }

        if ($App.Kind -eq 'Uninstall' -and $App.UninstallString) {
            $cmd = $App.UninstallString.Trim()
            # msiexec
            if ($cmd -match '(?i)msiexec') {
                if ($cmd -notmatch '/quiet|/qn') {
                    if ($cmd -match '/I\{') { $cmd = $cmd -replace '/I', '/X' }
                    $cmd = "$cmd /qn /norestart"
                }
            }
            if ($cmd.StartsWith('"')) {
                $exe = $cmd -replace '^"([^"]+)".*', '$1'
                $argText = ($cmd.Substring($exe.Length + 2)).Trim()
            }
            else {
                $parts = $cmd -split '\s+', 2
                $exe = $parts[0]
                $argText = if ($parts.Count -gt 1) { $parts[1] } else { '' }
            }
            $refusal = Get-WinCleanUninstallRefusal -Exe $exe -ArgText $argText -MachineEntry ([bool]$App.MachineEntry)
            if ($refusal) {
                Write-WinCleanLog -Message "Desinstall refusee ($($App.Name)): $refusal" -LogPath $LogPath -Level WARN
                return @{ Success = $false; Message = "Desinstall refusee: $refusal" }
            }
            Write-WinCleanLog -Message "Lancement: $cmd" -LogPath $LogPath
            if ($argText) {
                Start-Process -FilePath $exe -ArgumentList $argText -Wait -NoNewWindow -ErrorAction Stop
            }
            else {
                Start-Process -FilePath $exe -Wait -NoNewWindow -ErrorAction Stop
            }
            Write-WinCleanLog -Message "Désinstall terminée: $($App.Name)" -LogPath $LogPath -Level OK
            return @{ Success = $true; Message = "Désinstall officiel lancé: $($App.Name)" }
        }

        return @{ Success = $false; Message = ("Pas de desinstalleur officiel pour {0} - utilise Purger restes." -f $App.Name) }
    }
    catch {
        Write-WinCleanLog -Message "Uninstall échec: $($_.Exception.Message)" -LogPath $LogPath -Level ERROR
        return @{ Success = $false; Message = $_.Exception.Message }
    }
}

function Test-WinCleanAdminOnlyHit {
    # A leftover the administrator PowerShell may delete: a folder that just administrators can
    # change, with the folders above it, or a file in such a folder (Test-WinCleanAdminOnlyFolder).
    param([Parameter(Mandatory)][string]$Path)
    try { $full = [IO.Path]::GetFullPath($Path.Trim().Trim('"')) } catch { return $false }
    if ([IO.Directory]::Exists($full)) { return (Test-WinCleanAdminOnlyFolder -Path $full -Strict) }
    $parent = [IO.Path]::GetDirectoryName($full)
    if (-not $parent) { return $false }
    return (Test-WinCleanAdminOnlyFolder -Path $parent)
}

function Remove-WinCleanLeftoverHits {
    param(
        [object[]]$Hits,
        [string]$LogPath,
        [string]$BaseDir = $Global:WinCleanRoot,
        [switch]$KillProcesses,
        # The worker without admin rights writes no file: the list comes back in the answer.
        [switch]$NoUndoFile
    )

    $removed = 0
    $skipped = 0
    $failed = 0
    $undo = @(
        "# WinClean leftover purge - $(Get-Date -Format o)"
        '# Les fichiers/dossiers listés ont été retirés (restauration manuelle si backup).'
        ''
    )

    foreach ($h in $Hits) {
        if (-not $h.Selected) { continue }

        if ($h.Path -and (Test-WinCleanPathExcluded -Path $h.Path -BaseDir $BaseDir)) {
            Write-WinCleanLog -Message "SKIP exclusion user: $($h.Path)" -LogPath $LogPath -Level SKIP
            $skipped++
            continue
        }

        $guard = Test-WinCleanSystemGuard -Path $h.Path -Name $h.Name -ProcessName $(if ($h.Kind -eq 'Process') { $h.Name } else { $null }) -BaseDir $BaseDir
        if ($guard.Blocked -or $h.Verdict -eq 'Protected') {
            Write-WinCleanLog -Message "SKIP Protected: $($h.Name) - $($guard.Reason)" -LogPath $LogPath -Level WARN
            $skipped++
            continue
        }

        try {
            if ($h.Kind -eq 'Process') {
                if (-not $KillProcesses) {
                    Write-WinCleanLog -Message "Process ignoré (option off): $($h.Name)" -LogPath $LogPath -Level SKIP
                    $skipped++
                    continue
                }
                Get-Process -Name $h.Name -ErrorAction SilentlyContinue | ForEach-Object {
                    Stop-Process -Id $_.Id -Force -ErrorAction Stop
                    Write-WinCleanLog -Message "Process stoppé: $($h.Name) PID $($_.Id)" -LogPath $LogPath -Level OK
                }
                $removed++
                continue
            }

            if ($h.Path -and (Test-Path -LiteralPath $h.Path)) {
                if (-not (Test-WinCleanNoLinkOnPath -Path $h.Path)) {
                    # A junction above the leftover would turn this delete into one elsewhere.
                    Write-WinCleanLog -Message "Refusé (lien sur le chemin): $($h.Path)" -LogPath $LogPath -Level SKIP
                    $failed++
                    continue
                }
                $undo += "# $($h.Kind) $($h.Path)"
                $r = Remove-WinCleanItemSafe -Path $h.Path -LogPath $LogPath
                if ($r.Ok) {
                    $removed++
                    Write-WinCleanLog -Message "Supprimé ($($h.Verdict)): $($h.Path)" -LogPath $LogPath -Level OK
                }
                else {
                    $failed++
                }
            }
            else {
                $skipped++
            }
        }
        catch {
            $failed++
            Write-WinCleanLog -Message "Suppression échouée ($($h.Name)): $($_.Exception.Message)" -LogPath $LogPath -Level WARN
        }
    }

    if ($NoUndoFile) {
        return @{ Removed = $removed; Skipped = $skipped; Failed = $failed; Undo = @($undo) }
    }
    if ($removed -gt 0) {
        $logs = Join-Path $BaseDir 'logs'
        if (-not (Test-Path $logs)) { New-Item -ItemType Directory -Path $logs -Force | Out-Null }
        $undoPath = Join-Path $logs ("undo-purge-{0}.txt" -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
        $undo | Set-Content -LiteralPath $undoPath -Encoding UTF8
        Write-WinCleanLog -Message "Trace purge: $undoPath" -LogPath $LogPath
    }

    return @{ Removed = $removed; Skipped = $skipped; Failed = $failed }
}
