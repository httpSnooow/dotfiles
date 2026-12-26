#Requires -Version 5.1
<#
.SYNOPSIS
    Applies the Hyprland-coherent Windhawk mod profile (Bloco 2):
    disables the 3 macOS-style overlay/animation mods while preserving
    alt-tab-flip-3d and windows-11-taskbar-styler (WindowGlass).
#>
param(
    [string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine\Mods",
    [string]$BackupDir = "",
    [switch]$SkipBackup,
    [switch]$VerifyOnly,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

# Strict whitelist of macOS-style mods to disable (never touches alt-tab-flip-3d, taskbar-styler, uxtheme-hook, lock-screen)
$ModsToDisable = @(
    "volu-macos-volume-hud",
    "macos-minimize-animation",
    "taskbar-dock-animation-plus"
)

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
    throw "Unsupported registry root: '$Path'"
}

$rootInfo = Split-RegistryPath $RegistryRoot
$isHklm = $rootInfo.IsHklm

function Test-IsAdministrator {
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object System.Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)
}

if ($DryRun) {
    Write-Output "DRY-RUN HYPRLAND-MOD-PROFILE: root=$RegistryRoot"
    foreach ($m in $ModsToDisable) {
        Write-Output "DRY-RUN DISABLE: $m (Disabled=1)"
    }
    exit 0
}

if ($VerifyOnly) {
    $allOk = $true
    foreach ($m in $ModsToDisable) {
        $sub = "$($rootInfo.SubPath)\$m"
        $k = $rootInfo.Hive.OpenSubKey($sub, $false)
        if ($null -eq $k) {
            Write-Output "SKIP: $m (not installed)"
            continue
        }
        $dis = $k.GetValue("Disabled", 0)
        $k.Close()
        if ([int]$dis -eq 1) {
            Write-Output "OK: $m is disabled"
        } else {
            Write-Output "FAIL: $m is still active (Disabled=$dis)"
            $allOk = $false
        }
    }
    if ($allOk) { exit 0 } else { exit 1 }
}

$rwValueRights = [System.Security.AccessControl.RegistryRights]::QueryValues `
    -bor [System.Security.AccessControl.RegistryRights]::SetValue

if ($isHklm -and -not $SkipBackup) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $dest = Join-Path $BackupDir "hyprland-profile-$stamp"
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    $regOut = Join-Path $dest "mods-settings.reg"
    $regOutTxt = & reg.exe export "HKLM\SOFTWARE\Windhawk\Engine\Mods" $regOut /y 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "reg export failed (exit $LASTEXITCODE): $regOutTxt"
    }
    Write-Output "OK: Backup saved to $dest"
}

foreach ($m in $ModsToDisable) {
    $sub = "$($rootInfo.SubPath)\$m"
    $ro = $rootInfo.Hive.OpenSubKey($sub, $false)
    if ($null -eq $ro) {
        Write-Output "SKIP: $m (not installed)"
        continue
    }
    $cur = $ro.GetValue("Disabled", 0)
    $ro.Close()
    if ([int]$cur -eq 1) {
        Write-Output "SKIP: $m (already disabled)"
        continue
    }
    $k = $null
    try {
        try {
            $k = $rootInfo.Hive.OpenSubKey(
                $sub,
                [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
                $rwValueRights
            )
        } catch [System.UnauthorizedAccessException], [System.Security.SecurityException] {
            throw "Permission denied modifying '$sub'. Run extras\windhawk\setup-windhawk-ctl-acl.ps1 as Admin once (or run this script elevated)."
        }
        $k.SetValue("Disabled", 1, [Microsoft.Win32.RegistryValueKind]::DWord)
        Write-Output "OK: Disabled $m"
    } finally {
        if ($k) { $k.Close() }
    }
}

Write-Output "OK: Hyprland Windhawk mod profile applied (kept alt-tab-flip-3d and WindowGlass taskbar)"
exit 0
