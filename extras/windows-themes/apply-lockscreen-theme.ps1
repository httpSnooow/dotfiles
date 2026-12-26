#Requires -Version 5.1
<#
.SYNOPSIS
    Syncs Windows 11 Lock Screen wallpaper (PersonalizationCSP) and optional
    lock-screen-clock-styler (Admin-only) with the active palette.yaml.
.DESCRIPTION
    - Lock Screen wallpaper sync runs ZERO-UAC once setup-phase3-admin.ps1 has created
      C:\ProgramData\chezmoi-theme-sync\lockscreen with user Modify + SYSTEM/DWM RX ACL
      and granted user SetValue on HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\PersonalizationCSP.
    - lock-screen-clock-styler remains strictly Admin-only (fail-closed security boundary on
      LockApp.exe). When invoked elevated (or via -ApplyClockStyler as Admin), also syncs
      ansiSettings.colorPreset and minimalistSettings to match the active palette.
#>
param(
    [string]$ConfigPath = "",
    [switch]$ApplyClockStyler,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

if (-not $ConfigPath) {
    $ConfigPath = Join-Path $PSScriptRoot "windows-theme.json"
}
if (-not (Test-Path -LiteralPath $ConfigPath)) {
    throw "Windows theme config not found: $ConfigPath"
}

$cfg = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
$ls = $cfg.lock_screen
if (-not $ls) {
    Write-Output "SKIP: No lock_screen section in $ConfigPath"
    exit 0
}

function Normalize-PathSafe([string]$RawPath) {
    if (-not $RawPath) { return "" }
    $exp = [Environment]::ExpandEnvironmentVariables($RawPath.Trim())
    try { return [System.IO.Path]::GetFullPath($exp) } catch { return $exp }
}

function Test-IsAdmin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return ([Security.Principal.WindowsPrincipal]::new($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# 1. Lock Screen wallpaper sync via ProgramData cache + PersonalizationCSP (zero-UAC after 1x Admin setup)
$srcWp = Normalize-PathSafe ([string]$cfg.wallpaper_static)
$dstWp = Normalize-PathSafe ([string]$ls.wallpaper_cache_path)
$dstDir = Split-Path -Parent $dstWp
$cspSub = "SOFTWARE\Microsoft\Windows\CurrentVersion\PersonalizationCSP"

if ($srcWp -and $dstWp) {
    if ($DryRun) {
        Write-Output "DRY-RUN LOCKSCREEN-WP: $srcWp -> $dstWp"
    } elseif (-not (Test-Path -LiteralPath $srcWp)) {
        Write-Output "WARN: Lock screen source wallpaper not found: $srcWp"
    } elseif (-not (Test-Path -LiteralPath $dstDir)) {
        Write-Output "SKIP: Lock screen cache dir not provisioned ($dstDir). Run extras\windows-themes\setup-phase3-admin.ps1 as Admin once."
    } else {
        try {
            $needsCopy = $true
            if (Test-Path -LiteralPath $dstWp) {
                $srcInfo = Get-Item -LiteralPath $srcWp
                $dstInfo = Get-Item -LiteralPath $dstWp
                if ($srcInfo.Length -eq $dstInfo.Length -and $srcInfo.LastWriteTimeUtc -eq $dstInfo.LastWriteTimeUtc) {
                    $needsCopy = $false
                }
            }
            if ($needsCopy) {
                # Copy bytes via File.Copy so destination inherits ProgramData's SYSTEM/Everyone RX ACL
                [System.IO.File]::Copy($srcWp, $dstWp, $true)
                [System.IO.File]::SetLastWriteTimeUtc($dstWp, (Get-Item -LiteralPath $srcWp).LastWriteTimeUtc)
            }

            $rwRights = [System.Security.AccessControl.RegistryRights]::QueryValues `
                -bor [System.Security.AccessControl.RegistryRights]::SetValue
            $cspKey = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey(
                $cspSub,
                [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
                $rwRights
            )
            if ($null -eq $cspKey) {
                Write-Output "SKIP: HKLM:\$cspSub not provisioned. Run extras\windows-themes\setup-phase3-admin.ps1 as Admin once."
            } else {
                try {
                    $curPath = [string]$cspKey.GetValue("LockScreenImagePath", "")
                    if (-not $curPath.Equals($dstWp, [System.StringComparison]::OrdinalIgnoreCase)) {
                        $cspKey.SetValue("LockScreenImagePath", $dstWp, [Microsoft.Win32.RegistryValueKind]::String)
                        $cspKey.SetValue("LockScreenImageUrl", $dstWp, [Microsoft.Win32.RegistryValueKind]::String)
                        $cspKey.SetValue("LockScreenImageStatus", 1, [Microsoft.Win32.RegistryValueKind]::DWord)
                        Write-Output "OK: Lock screen wallpaper updated -> $dstWp"
                    }
                } finally {
                    $cspKey.Close()
                }
            }
        } catch [System.UnauthorizedAccessException], [System.Security.SecurityException] {
            Write-Output "SKIP: Lock screen PersonalizationCSP not writable without Admin yet. Run extras\windows-themes\setup-phase3-admin.ps1 as Admin once."
        } catch {
            Write-Output "WARN: Lock screen wallpaper sync failed: $($_.Exception.Message)"
        }
    }
}

# 2. Optional Admin-only lock-screen-clock-styler sync (preserves fail-closed LockApp.exe boundary)
if ($ApplyClockStyler) {
    $modSub = "SOFTWARE\Windhawk\Engine\Mods\lock-screen-clock-styler"
    $settingsSub = "$modSub\Settings"
    $ansiPreset = [string]$ls.ansi_color_preset
    $minColor = [string]$ls.minimalist_text_color
    $minFont = [string]$ls.minimalist_font_family
    if ($DryRun) {
        Write-Output "DRY-RUN LOCK-CLOCK: ansiSettings.colorPreset=$ansiPreset minimalistSettings.textColor=$minColor minimalistSettings.fontFamily=$minFont"
        exit 0
    }
    if (-not (Test-IsAdmin)) {
        throw "Updating lock-screen-clock-styler requires Administrator privileges (LockApp.exe fail-closed boundary)."
    }
    $mk = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey($modSub, $true)
    $sk = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey($settingsSub, $true)
    if ($null -eq $mk -or $null -eq $sk) {
        Write-Output "WARN: lock-screen-clock-styler registry key not found; skipping."
    } else {
        try {
            $sk.SetValue("ansiSettings.colorPreset", $ansiPreset, [Microsoft.Win32.RegistryValueKind]::String)
            $sk.SetValue("minimalistSettings.textColor", $minColor, [Microsoft.Win32.RegistryValueKind]::String)
            $sk.SetValue("minimalistSettings.fontFamily", $minFont, [Microsoft.Win32.RegistryValueKind]::String)
            $sk.SetValue("hideDefaultWidgets", 1, [Microsoft.Win32.RegistryValueKind]::DWord)
            $nowUnix = [int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
            $curSct = [int64]($mk.GetValue("SettingsChangeTime", 0))
            if ($nowUnix -le $curSct) { $nowUnix = $curSct + 1 }
            $mk.SetValue("SettingsChangeTime", [BitConverter]::ToInt32([BitConverter]::GetBytes([uint32]$nowUnix), 0), [Microsoft.Win32.RegistryValueKind]::DWord)
            Write-Output "OK: lock-screen-clock-styler updated (ansi=$ansiPreset, minimalist=$minColor/$minFont)"
        } finally {
            $sk.Close()
            $mk.Close()
        }
    }
}

exit 0
