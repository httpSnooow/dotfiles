#Requires -Version 5.1
<#
.SYNOPSIS
    One-time elevated setup for zero-UAC Windhawk palette sync (Bloco 1 / Phase 2B).
.DESCRIPTION
    1. Optionally creates a Windows System Restore Point before touching HKLM.
    2. Exports a timestamped backup of HKLM\SOFTWARE\Windhawk\Engine\Mods and C:\ProgramData\Windhawk\userprofile.json.
    3. Adds a strictly additive Registry ACE (SetValue, QueryValues, EnumerateSubKeys, CreateSubKey, Delete)
       for the target user ONLY on the 7 whitelisted visual mod keys (and their \Settings subkeys),
       verifying that all required system/AppContainer read ACEs remain intact before and after.
    Uses direct .NET Microsoft.Win32.Registry APIs so it works identically in PowerShell 5.1 and 7
    regardless of PSModulePath.
#>
param(
    [string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine\Mods",
    [string]$TargetUser = "",
    [string]$BackupDir = "",
    [bool]$CreateRestorePoint = $true,
    [switch]$SkipBackup,
    [switch]$VerifyOnly,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$Whitelist = @(
    "translucent-windows",
    "windows-11-file-explorer-styler",
    "windows-11-settings-styler",
    "windows-11-notification-center-styler",
    "windows-11-start-menu-styler",
    "windows-11-taskbar-styler",
    "taskbar-elastic-pill",
    "winui-context-menu-animation",
    "alt-tab-flip-3d",
    "modern-run-dialog-ui",
    "mond-desktop-clock",
    "icon-resource-redirect"
)

# Required system / AppContainer SIDs that MUST keep ReadKey on HKLM Windhawk mod keys
$RequiredSystemSids = @(
    "S-1-5-18",     # NT AUTHORITY\SYSTEM
    "S-1-5-32-544", # BUILTIN\Administrators
    "S-1-5-32-545", # BUILTIN\Users
    "S-1-1-0",      # Everyone
    "S-1-15-2-1",   # ALL APPLICATION PACKAGES
    "S-1-15-2-2"    # ALL RESTRICTED APPLICATION PACKAGES
)

if (-not $TargetUser) {
    $TargetUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
}
if (-not $BackupDir) {
    $BackupDir = Join-Path $env:LOCALAPPDATA "chezmoi-theme-sync\windhawk-backups"
}

function Split-RegistryPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    if ($Path -match '^(HKLM|HKEY_LOCAL_MACHINE):?\\(.+)$') {
        return @{
            Hive    = [Microsoft.Win32.Registry]::LocalMachine
            SubPath = $Matches[2].TrimStart('\')
            IsHklm  = $true
        }
    } elseif ($Path -match '^(HKCU|HKEY_CURRENT_USER):?\\(.+)$') {
        return @{
            Hive    = [Microsoft.Win32.Registry]::CurrentUser
            SubPath = $Matches[2].TrimStart('\')
            IsHklm  = $false
        }
    }
    throw "Unsupported registry root: '$Path' (expected HKLM:\... or HKCU:\...)"
}

$rootInfo = Split-RegistryPath $RegistryRoot
$isHklm = $rootInfo.IsHklm

function Test-IsAdministrator {
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object System.Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Resolve-TargetSid {
    param([Parameter(Mandatory = $true)][string]$AccountName)
    $nt = New-Object System.Security.Principal.NTAccount($AccountName)
    return $nt.Translate([System.Security.Principal.SecurityIdentifier])
}

function Get-RegistryKeyAcl {
    param([Parameter(Mandatory = $true)][string]$SubPath)
    $key = $rootInfo.Hive.OpenSubKey($SubPath, $false)
    if (-not $key) { return $null }
    try {
        return $key.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
    } finally {
        $key.Close()
    }
}

function Test-SystemAcesIntact {
    param([Parameter(Mandatory = $true)][string]$SubPath)
    $acl = Get-RegistryKeyAcl -SubPath $SubPath
    if (-not $acl) { return $RequiredSystemSids }
    $rules = $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])
    $readMask = [System.Security.AccessControl.RegistryRights]::ReadKey
    $readableSids = @(
        $rules |
            Where-Object {
                $_.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow -and
                (($_.RegistryRights -band $readMask) -eq $readMask)
            } |
            ForEach-Object { $_.IdentityReference.Value }
    )
    $missing = @()
    foreach ($sid in $RequiredSystemSids) {
        if ($readableSids -notcontains $sid) {
            $missing += $sid
        }
    }
    return $missing
}

function Test-UserWriteAce {
    param(
        [Parameter(Mandatory = $true)][string]$SubPath,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$UserSid
    )
    $acl = Get-RegistryKeyAcl -SubPath $SubPath
    if (-not $acl) { return $false }
    $rules = $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])
    $needMask = [System.Security.AccessControl.RegistryRights]::SetValue -bor [System.Security.AccessControl.RegistryRights]::QueryValues
    foreach ($r in $rules) {
        if ($r.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow -and
            $r.IdentityReference.Value -eq $UserSid.Value -and
            (($r.RegistryRights -band $needMask) -eq $needMask)) {
            return $true
        }
    }
    return $false
}

function ConvertTo-CanonicalRegistrySecurity {
    param([Parameter(Mandatory = $true)][System.Security.AccessControl.RegistrySecurity]$Acl)
    if ($Acl.AreAccessRulesCanonical) {
        return $Acl
    }
    $raw = New-Object System.Security.AccessControl.RawSecurityDescriptor($Acl.GetSecurityDescriptorBinaryForm(), 0)
    $dacl = $raw.DiscretionaryAcl
    if ($null -eq $dacl -or $dacl.Count -eq 0) {
        return $Acl
    }
    $expDeny = New-Object System.Collections.Generic.List[System.Security.AccessControl.GenericAce]
    $expAllow = New-Object System.Collections.Generic.List[System.Security.AccessControl.GenericAce]
    $inhDeny = New-Object System.Collections.Generic.List[System.Security.AccessControl.GenericAce]
    $inhAllow = New-Object System.Collections.Generic.List[System.Security.AccessControl.GenericAce]
    $other = New-Object System.Collections.Generic.List[System.Security.AccessControl.GenericAce]

    foreach ($ace in $dacl) {
        $isInh = $ace.IsInherited
        if ($ace -is [System.Security.AccessControl.QualifiedAce]) {
            if ($ace.AceQualifier -eq [System.Security.AccessControl.AceQualifier]::AccessDenied) {
                if ($isInh) { $inhDeny.Add($ace) } else { $expDeny.Add($ace) }
            } elseif ($ace.AceQualifier -eq [System.Security.AccessControl.AceQualifier]::AccessAllowed) {
                if ($isInh) { $inhAllow.Add($ace) } else { $expAllow.Add($ace) }
            } else {
                $other.Add($ace)
            }
        } else {
            $other.Add($ace)
        }
    }

    $ordered = New-Object System.Security.AccessControl.RawAcl($dacl.Revision, $dacl.Count)
    foreach ($bucket in @($expDeny, $expAllow, $inhDeny, $inhAllow, $other)) {
        foreach ($ace in $bucket) {
            $ordered.InsertAce($ordered.Count, $ace)
        }
    }
    $raw.DiscretionaryAcl = $ordered
    $bytes = New-Object byte[] $raw.BinaryLength
    $raw.GetBinaryForm($bytes, 0)
    $canon = New-Object System.Security.AccessControl.RegistrySecurity
    $canon.SetSecurityDescriptorBinaryForm($bytes, [System.Security.AccessControl.AccessControlSections]::Access)
    return $canon
}

function Test-SubKeyExists {
    param([Parameter(Mandatory = $true)][string]$SubPath)
    $key = $rootInfo.Hive.OpenSubKey($SubPath, $false)
    if ($null -eq $key) { return $false }
    $key.Close()
    return $true
}

$targetSid = Resolve-TargetSid $TargetUser

if ($DryRun) {
    Write-Output "DRY-RUN SETUP-ACL: targetUser=$TargetUser ($($targetSid.Value)) root=$RegistryRoot"
    if ($isHklm -and $CreateRestorePoint) {
        Write-Output "DRY-RUN RESTORE-POINT: Checkpoint-Computer 'Pre-Windhawk-PaletteSync-Phase2B'"
    }
    if (-not $SkipBackup -and $isHklm) {
        Write-Output "DRY-RUN BACKUP: $BackupDir\<timestamp>\{mods-settings.reg,userprofile.json}"
    }
    foreach ($mod in $Whitelist) {
        Write-Output "DRY-RUN ACL: $RegistryRoot\$mod (+ \Settings)"
    }
    exit 0
}

if ($VerifyOnly) {
    $allOk = $true
    $checked = 0
    foreach ($mod in $Whitelist) {
        $modSub = "$($rootInfo.SubPath)\$mod"
        if (-not (Test-SubKeyExists $modSub)) {
            Write-Output "SKIP: $mod (not installed at $RegistryRoot\$mod)"
            continue
        }
        foreach ($sub in @($modSub, "$modSub\Settings")) {
            if (-not (Test-SubKeyExists $sub)) { continue }
            $checked++
            $hasWrite = Test-UserWriteAce -SubPath $sub -UserSid $targetSid
            $missingSys = if ($isHklm) { Test-SystemAcesIntact -SubPath $sub } else { @() }
            if ($hasWrite -and $missingSys.Count -eq 0) {
                Write-Output "OK: $sub"
            } else {
                $allOk = $false
                Write-Output ("FAIL: {0} (userWrite={1}, missingSysSids=[{2}])" -f $sub, $hasWrite, ($missingSys -join ","))
            }
        }
    }
    if ($checked -eq 0) {
        Write-Output "FAIL: No whitelisted mod keys found under $RegistryRoot"
        exit 1
    }
    if ($allOk) { exit 0 } else { exit 1 }
}

if ($isHklm -and -not (Test-IsAdministrator)) {
    throw "setup-palette-sync-acl.ps1 must be run as Administrator when modifying HKLM."
}

# 1. Optional Windows System Restore Point (HKLM only)
if ($isHklm -and $CreateRestorePoint) {
    try {
        Checkpoint-Computer -Description "Pre-Windhawk-PaletteSync-Phase2B" -RestorePointType "MODIFY_SETTINGS" -ErrorAction Stop
        Write-Output "OK: Windows System Restore Point created (Pre-Windhawk-PaletteSync-Phase2B)"
    } catch {
        Write-Output "WARN: Restore point skipped/declined by Windows (e.g. 24h cooldown or policy): $($_.Exception.Message)"
    }
}

# 2. Timestamped full Windhawk backup (HKLM only)
if ($isHklm -and -not $SkipBackup) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $dest = Join-Path $BackupDir $stamp
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $regOut = Join-Path $dest "mods-settings.reg"
    $regProc = & reg.exe export "HKLM\SOFTWARE\Windhawk\Engine\Mods" $regOut /y 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "reg export failed (exit $LASTEXITCODE): $regProc"
    }
    $whProfile = "C:\ProgramData\Windhawk\userprofile.json"
    if (Test-Path -LiteralPath $whProfile) {
        Copy-Item -LiteralPath $whProfile -Destination (Join-Path $dest "userprofile.json") -Force
    }
    Write-Output "OK: Windhawk backup saved to $dest"
}

# 3. Strictly additive ACE on the 7 whitelisted mod keys (+ \Settings)
# Note: deleting values (RegDeleteValue) only requires SetValue — never grant key-level Delete.
$grantRights = [System.Security.AccessControl.RegistryRights]::SetValue `
    -bor [System.Security.AccessControl.RegistryRights]::QueryValues `
    -bor [System.Security.AccessControl.RegistryRights]::EnumerateSubKeys `
    -bor [System.Security.AccessControl.RegistryRights]::CreateSubKey

$accessRule = New-Object System.Security.AccessControl.RegistryAccessRule(
    $targetSid,
    $grantRights,
    [System.Security.AccessControl.InheritanceFlags]::None,
    [System.Security.AccessControl.PropagationFlags]::None,
    [System.Security.AccessControl.AccessControlType]::Allow
)

$openRights = [System.Security.AccessControl.RegistryRights]::ReadPermissions `
    -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions

foreach ($mod in $Whitelist) {
    $modSub = "$($rootInfo.SubPath)\$mod"
    if (-not (Test-SubKeyExists $modSub)) {
        Write-Output "SKIP: $mod (not installed at $RegistryRoot\$mod)"
        continue
    }
    foreach ($sub in @($modSub, "$modSub\Settings")) {
        if (-not (Test-SubKeyExists $sub)) { continue }
        if ($isHklm) {
            $missingBefore = Test-SystemAcesIntact -SubPath $sub
            if ($missingBefore.Count -gt 0) {
                throw "Safety abort: $sub is missing required system ACEs before edit: $($missingBefore -join ', ')"
            }
        }
        $key = $rootInfo.Hive.OpenSubKey(
            $sub,
            [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
            $openRights
        )
        if (-not $key) {
            throw "Failed to open $sub for ChangePermissions"
        }
        try {
            $acl = $key.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
            $acl = ConvertTo-CanonicalRegistrySecurity -Acl $acl
            $acl.AddAccessRule($accessRule)
            $key.SetAccessControl($acl)
        } finally {
            $key.Close()
        }

        if ($isHklm) {
            $missingAfter = Test-SystemAcesIntact -SubPath $sub
            if ($missingAfter.Count -gt 0) {
                throw "Safety abort: $sub lost system ACEs after edit: $($missingAfter -join ', ')"
            }
        }
        Write-Output "OK: Additive write ACE applied to $sub"
    }
}

Write-Output "OK: Windhawk palette-sync ACL setup complete for $TargetUser"
exit 0
