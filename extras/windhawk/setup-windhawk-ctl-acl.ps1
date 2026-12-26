#Requires -Version 5.1
<#
.SYNOPSIS
    One-time elevated setup for zero-UAC Windhawk control (windhawk-ctl).
.DESCRIPTION
    Grants a strictly additive, canonical Registry ACE (QueryValues, SetValue,
    EnumerateSubKeys, CreateSubKey — never key-level Delete) for the target user
    on all installed NON-CRITICAL Windhawk mods (+ \Settings) and on
    HKLM\SOFTWARE\Windhawk\Engine\Settings.

    Fail-closed: skips static critical mods (uxtheme-hook, lock-screen-clock-styler,
    custom-corner-radius, wobbly-windows) AND any mod whose Include or IncludeCustom
    targets critical system/login/compositor processes (winlogon, logonui, LockApp,
    dwm, csrss, lsass, etc.). Never touches C:\ProgramData\Windhawk.
#>
param(
    [string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine",
    [string]$TargetUser = "",
    [string]$BackupDir = "",
    [switch]$SkipRestorePoint,
    [switch]$SkipBackup,
    [switch]$VerifyOnly,
    [switch]$DryRun,
    [switch]$Revoke,
    [switch]$IncludePaletteMods
)

$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "windhawk-common.ps1")

if (-not $TargetUser) {
    $TargetUser = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
}
if (-not $BackupDir) {
    $BackupDir = Join-Path $env:LOCALAPPDATA "chezmoi-theme-sync\windhawk-backups"
}

$rootInfo = Split-WindhawkRegistryPath $RegistryRoot
$isHklm = $rootInfo.IsHklm
$targetSid = Resolve-WindhawkTargetSid $TargetUser

$modsBaseSub = "$($rootInfo.SubPath)\Mods"
$engineSettingsSub = "$($rootInfo.SubPath)\Settings"

$modsKey = $rootInfo.Hive.OpenSubKey($modsBaseSub, $false)
if ($null -eq $modsKey) {
    throw "Windhawk Mods registry key not found: $RegistryRoot\Mods"
}

$eligibleMods = New-Object System.Collections.Generic.List[string]
$criticalMods = New-Object System.Collections.Generic.List[object]

try {
    $modNames = @($modsKey.GetSubKeyNames() | Sort-Object)
    foreach ($modName in $modNames) {
        try {
            Assert-WindhawkSafeModName $modName
        } catch {
            Write-Output "SKIP-INVALID: $modName ($($_.Exception.Message))"
            continue
        }
        $mk = $modsKey.OpenSubKey($modName, $false)
        try {
            $reason = Get-WindhawkModCriticalReason -ModName $modName -ModKey $mk
        } finally {
            if ($mk) { $mk.Close() }
        }
        if ($reason) {
            $criticalMods.Add(@{ Name = $modName; Reason = $reason })
        } else {
            $eligibleMods.Add($modName)
        }
    }
} finally {
    $modsKey.Close()
}

if ($DryRun) {
    Write-Output "DRY-RUN SETUP-CTL-ACL: targetUser=$TargetUser ($($targetSid.Value)) root=$RegistryRoot eligible=$($eligibleMods.Count) critical=$($criticalMods.Count)"
    if ($isHklm -and -not $SkipRestorePoint -and -not $Revoke) {
        Write-Output "DRY-RUN RESTORE-POINT: Checkpoint-Computer 'Pre-Windhawk-Ctl-ACL'"
    }
    if ($isHklm -and -not $SkipBackup -and -not $Revoke) {
        Write-Output "DRY-RUN BACKUP: $BackupDir\ctl-acl-<timestamp>\{mods-settings.reg,engine-settings.reg,userprofile.json}"
    }
    foreach ($c in $criticalMods) {
        Write-Output "SKIP-CRITICAL: $($c.Name) ($($c.Reason))"
    }
    if ($Revoke) {
        foreach ($m in $eligibleMods) {
            if (-not $IncludePaletteMods -and ($script:WindhawkPaletteWhitelist -contains $m)) {
                Write-Output "DRY-RUN KEEP-PALETTE: $RegistryRoot\Mods\$m"
            } else {
                Write-Output "DRY-RUN REVOKE: $RegistryRoot\Mods\$m (+ \Settings)"
            }
        }
        if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $engineSettingsSub) {
            Write-Output "DRY-RUN REVOKE: $RegistryRoot\Settings"
        }
    } else {
        foreach ($m in $eligibleMods) {
            Write-Output "DRY-RUN ACL: $RegistryRoot\Mods\$m (+ \Settings)"
        }
        if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $engineSettingsSub) {
            Write-Output "DRY-RUN ACL: $RegistryRoot\Settings"
        }
    }
    exit 0
}

if ($VerifyOnly) {
    $allOk = $true
    $checked = 0

    foreach ($m in $eligibleMods) {
        $modSub = "$modsBaseSub\$m"
        foreach ($sub in @($modSub, "$modSub\Settings")) {
            if (-not (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $sub)) { continue }
            $checked++
            $hasWrite = Test-WindhawkUserWriteAce -RootInfo $rootInfo -SubPath $sub -UserSid $targetSid
            $missingSys = if ($isHklm) { @(Test-WindhawkSystemAcesIntact -RootInfo $rootInfo -SubPath $sub) } else { @() }
            if ($hasWrite -and $missingSys.Count -eq 0) {
                Write-Output "OK: $sub"
            } else {
                $allOk = $false
                Write-Output ("FAIL: {0} (userWrite={1}, missingSysSids=[{2}])" -f $sub, $hasWrite, ($missingSys -join ","))
            }
        }
    }

    if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $engineSettingsSub) {
        $checked++
        $hasWrite = Test-WindhawkUserWriteAce -RootInfo $rootInfo -SubPath $engineSettingsSub -UserSid $targetSid
        $missingSys = if ($isHklm) { @(Test-WindhawkSystemAcesIntact -RootInfo $rootInfo -SubPath $engineSettingsSub) } else { @() }
        if ($hasWrite -and $missingSys.Count -eq 0) {
            Write-Output "OK: $engineSettingsSub"
        } else {
            $allOk = $false
            Write-Output ("FAIL: {0} (userWrite={1}, missingSysSids=[{2}])" -f $engineSettingsSub, $hasWrite, ($missingSys -join ","))
        }
    }

    # Negative verification: critical mods MUST NOT have user write ACE
    foreach ($c in $criticalMods) {
        $modSub = "$modsBaseSub\$($c.Name)"
        foreach ($sub in @($modSub, "$modSub\Settings")) {
            if (-not (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $sub)) { continue }
            $hasWrite = Test-WindhawkUserWriteAce -RootInfo $rootInfo -SubPath $sub -UserSid $targetSid -IncludeInheritOnly
            if ($hasWrite) {
                $allOk = $false
                Write-Output "FAIL: Critical mod key MUST NOT have user write ACE: $sub ($($c.Reason))"
            } else {
                Write-Output "OK-PROTECTED: $sub ($($c.Reason))"
            }
        }
    }

    if ($checked -eq 0) {
        Write-Output "FAIL: No eligible Windhawk keys found under $RegistryRoot"
        exit 1
    }
    if ($allOk) { exit 0 } else { exit 1 }
}

if ($isHklm -and -not (Test-WindhawkIsAdministrator)) {
    throw "setup-windhawk-ctl-acl.ps1 must be run as Administrator when modifying HKLM."
}

$grantRights = [System.Security.AccessControl.RegistryRights]::SetValue `
    -bor [System.Security.AccessControl.RegistryRights]::QueryValues `
    -bor [System.Security.AccessControl.RegistryRights]::EnumerateSubKeys `
    -bor [System.Security.AccessControl.RegistryRights]::CreateSubKey

$writeOnlyRights = [System.Security.AccessControl.RegistryRights]::SetValue `
    -bor [System.Security.AccessControl.RegistryRights]::CreateSubKey

$openRights = [System.Security.AccessControl.RegistryRights]::ReadPermissions `
    -bor [System.Security.AccessControl.RegistryRights]::ChangePermissions

function Update-KeyAcl {
    param(
        [Parameter(Mandatory = $true)][string]$SubPath,
        [Parameter(Mandatory = $true)][bool]$IsRevoke
    )
    if ($isHklm) {
        $missingBefore = @(Test-WindhawkSystemAcesIntact -RootInfo $rootInfo -SubPath $SubPath)
        if ($missingBefore.Count -gt 0) {
            throw "Safety abort: $SubPath is missing required system ACEs before edit: $($missingBefore -join ', ')"
        }
    }

    $key = $rootInfo.Hive.OpenSubKey(
        $SubPath,
        [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
        $openRights
    )
    if ($null -eq $key) {
        throw "Failed to open $SubPath for ChangePermissions"
    }
    try {
        $acl = $key.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
        $acl = ConvertTo-WindhawkCanonicalRegistrySecurity -Acl $acl
        if ($IsRevoke) {
            # If the user's explicit Allow rule(s) only contain our grantRights subset, remove cleanly;
            # otherwise subtract only SetValue|CreateSubKey so any owner ReadKey/Permissions remain intact.
            $explicitUserRules = @(
                $acl.GetAccessRules($true, $false, [System.Security.Principal.SecurityIdentifier]) |
                    Where-Object {
                        $_.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow -and
                        $_.IdentityReference.Value -eq $targetSid.Value
                    }
            )
            foreach ($r in $explicitUserRules) {
                $extraBits = ($r.RegistryRights -band (-bnot $grantRights))
                $toRemove = if ([int]$extraBits -eq 0) { $grantRights } else { $writeOnlyRights }
                $remRule = New-Object System.Security.AccessControl.RegistryAccessRule(
                    $targetSid,
                    $toRemove,
                    $r.InheritanceFlags,
                    $r.PropagationFlags,
                    [System.Security.AccessControl.AccessControlType]::Allow
                )
                [void]$acl.RemoveAccessRule($remRule)
            }
        } else {
            $accessRule = New-Object System.Security.AccessControl.RegistryAccessRule(
                $targetSid,
                $grantRights,
                [System.Security.AccessControl.InheritanceFlags]::None,
                [System.Security.AccessControl.PropagationFlags]::None,
                [System.Security.AccessControl.AccessControlType]::Allow
            )
            $acl.AddAccessRule($accessRule)
        }
        $key.SetAccessControl($acl)
    } finally {
        $key.Close()
    }

    if ($isHklm) {
        $missingAfter = @(Test-WindhawkSystemAcesIntact -RootInfo $rootInfo -SubPath $SubPath)
        if ($missingAfter.Count -gt 0) {
            throw "Safety abort: $SubPath lost system ACEs after edit: $($missingAfter -join ', ')"
        }
    }
}

if ($Revoke) {
    $revokedCount = 0
    foreach ($m in $eligibleMods) {
        if (-not $IncludePaletteMods -and ($script:WindhawkPaletteWhitelist -contains $m)) {
            Write-Output "KEEP-PALETTE: $m"
            continue
        }
        $modSub = "$modsBaseSub\$m"
        foreach ($sub in @($modSub, "$modSub\Settings")) {
            if (-not (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $sub)) { continue }
            Update-KeyAcl -SubPath $sub -IsRevoke $true
            Write-Output "OK: Revoked user write ACE from $sub"
            $revokedCount++
        }
    }
    if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $engineSettingsSub) {
        Update-KeyAcl -SubPath $engineSettingsSub -IsRevoke $true
        Write-Output "OK: Revoked user write ACE from $engineSettingsSub"
        $revokedCount++
    }
    Write-Output "OK: Windhawk ctl ACL revoke complete (keys=$revokedCount target=$TargetUser)"
    exit 0
}

# 1. Optional Windows System Restore Point (HKLM only)
if ($isHklm -and -not $SkipRestorePoint) {
    try {
        Checkpoint-Computer -Description "Pre-Windhawk-Ctl-ACL" -RestorePointType "MODIFY_SETTINGS" -ErrorAction Stop
        Write-Output "OK: Windows System Restore Point created (Pre-Windhawk-Ctl-ACL)"
    } catch {
        Write-Output "WARN: Restore point skipped/declined by Windows (e.g. 24h cooldown or policy): $($_.Exception.Message)"
    }
}

# 2. Timestamped backup (HKLM only)
if ($isHklm -and -not $SkipBackup) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $dest = Join-Path $BackupDir "ctl-acl-$stamp"
    New-Item -ItemType Directory -Force -Path $dest | Out-Null

    $modsReg = Join-Path $dest "mods-settings.reg"
    $out1 = & reg.exe export "HKLM\$modsBaseSub" $modsReg /y 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "reg export Mods failed (exit $LASTEXITCODE): $out1"
    }
    if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $engineSettingsSub) {
        $engReg = Join-Path $dest "engine-settings.reg"
        $out2 = & reg.exe export "HKLM\$engineSettingsSub" $engReg /y 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw "reg export Engine\Settings failed (exit $LASTEXITCODE): $out2"
        }
    }
    $whProfile = "C:\ProgramData\Windhawk\userprofile.json"
    if (Test-Path -LiteralPath $whProfile) {
        Copy-Item -LiteralPath $whProfile -Destination (Join-Path $dest "userprofile.json") -Force
    }
    Write-Output "OK: Windhawk backup saved to $dest"
}

# 3. Apply strictly additive ACE on all eligible non-critical mods + Engine\Settings
foreach ($c in $criticalMods) {
    Write-Output "SKIP-CRITICAL: $($c.Name) ($($c.Reason))"
}

$appliedCount = 0
foreach ($m in $eligibleMods) {
    $modSub = "$modsBaseSub\$m"
    foreach ($sub in @($modSub, "$modSub\Settings")) {
        if (-not (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $sub)) { continue }
        Update-KeyAcl -SubPath $sub -IsRevoke $false
        Write-Output "OK: Additive write ACE applied to $sub"
        $appliedCount++
    }
}

if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $engineSettingsSub) {
    Update-KeyAcl -SubPath $engineSettingsSub -IsRevoke $false
    Write-Output "OK: Additive write ACE applied to $engineSettingsSub"
    $appliedCount++
}

Write-Output "OK: Windhawk ctl ACL setup complete (keys=$appliedCount eligibleMods=$($eligibleMods.Count) skippedCritical=$($criticalMods.Count) target=$TargetUser)"
exit 0
