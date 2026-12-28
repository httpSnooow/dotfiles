#Requires -Version 5.1
<#
.SYNOPSIS
    Syncs Windows 11 Lock Screen wallpaper (hyprlock-style render + PersonalizationCSP),
    optional lock-screen-clock-styler (Admin-only), and optional LogonUI policies (Admin-only).
.DESCRIPTION
    - Lock Screen wallpaper sync runs ZERO-UAC once setup-phase3-admin.ps1 has created
      C:\ProgramData\chezmoi-theme-sync\lockscreen with user Modify + SYSTEM/DWM RX ACL
      and granted user SetValue on HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\PersonalizationCSP.
    - NEVER modifies or removes source wallpapers in %USERPROFILE%\Pictures\wallpapers\ or
      HKCU:\Control Panel\Desktop\WallPaper (used by desktop Mica/Acrylic and alt-tab-flip-3d).
    - lock-screen-clock-styler remains strictly Admin-only (fail-closed security boundary on
      LockApp.exe). When invoked with -ApplyClockStyler as Admin, configures macOS Liquid Glass
      (or -ClockStyle override), Inter font, palette color, alignment, and widget hygiene.
    - HKLM\SOFTWARE\Policies\Microsoft\Windows\System policies remain strictly Admin-only.
      When invoked with -ApplyLogonPolicies as Admin, disables Lock Screen app notifications
      and aligns DisableAcrylicBackgroundOnLogon with palette surface_style (glass vs solid).
#>
param(
    [string]$ConfigPath = "",
    [string]$RepoRoot = "",
    [string]$OverridesPath = "",
    [string]$ClockStyle = "",
    [switch]$UseNeutralClockColor,
    [switch]$SkipRender,
    [switch]$ForceRender,
    [switch]$ApplyClockStyler,
    [switch]$ApplyLogonPolicies,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

if (-not $ConfigPath) {
    $ConfigPath = Join-Path $PSScriptRoot "windows-theme.json"
}
if (-not $RepoRoot) {
    $RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
}
if (-not $OverridesPath) {
    $OverridesPath = Join-Path $env:USERPROFILE ".config\colors\wallpapers.local.json"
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
#    Source wallpapers in %USERPROFILE%\Pictures\wallpapers\ are read-only (never modified/deleted).
$srcWp = Normalize-PathSafe ([string]$cfg.wallpaper_static)
$dstWp = Normalize-PathSafe ([string]$ls.wallpaper_cache_path)
$dstDir = Split-Path -Parent $dstWp
$cspSub = "SOFTWARE\Microsoft\Windows\CurrentVersion\PersonalizationCSP"
$renderScript = Join-Path $RepoRoot "scripts\render_lockscreen_wallpaper.py"
$useRender = (-not $SkipRender) -and ($null -ne $ls.render) -and ([bool]$ls.render.enabled)

if ($srcWp -and $dstWp) {
    $effectiveDst = $dstWp
    if ($DryRun) {
        if ($useRender -and (Test-Path -LiteralPath $renderScript)) {
            $pyCmd = Get-Command python -ErrorAction SilentlyContinue
            if ($pyCmd) {
                $prevErr = $ErrorActionPreference
                $ErrorActionPreference = "Continue"
                try {
                    $rOut = & $pyCmd.Source $renderScript --config $ConfigPath --overrides $OverridesPath --output-dir $dstDir --dry-run 2>&1
                    $rCode = $LASTEXITCODE
                } finally {
                    $ErrorActionPreference = $prevErr
                }
                if ($rCode -eq 0 -and $rOut) {
                    $effectiveDst = Normalize-PathSafe ((@($rOut) | Select-Object -Last 1).ToString())
                }
            }
            Write-Output "DRY-RUN LOCKSCREEN-WP (RENDER): $srcWp -> $effectiveDst"
        } else {
            Write-Output "DRY-RUN LOCKSCREEN-WP: $srcWp -> $dstWp"
        }
    } elseif (-not (Test-Path -LiteralPath $dstDir)) {
        Write-Output "SKIP: Lock screen cache dir not provisioned ($dstDir). Run extras\windows-themes\setup-phase3-admin.ps1 as Admin once."
    } else {
        try {
            $renderedOk = $false
            if ($useRender -and (Test-Path -LiteralPath $renderScript)) {
                $pyCmd = Get-Command python -ErrorAction SilentlyContinue
                if ($pyCmd) {
                    $pyArgs = @($renderScript, "--config", $ConfigPath, "--overrides", $OverridesPath, "--output-dir", $dstDir)
                    if ($ForceRender) { $pyArgs += "--force" }
                    $prevErr = $ErrorActionPreference
                    $ErrorActionPreference = "Continue"
                    try {
                        $rOut = & $pyCmd.Source @pyArgs 2>&1
                        $rCode = $LASTEXITCODE
                    } finally {
                        $ErrorActionPreference = $prevErr
                    }
                    if ($rCode -eq 0 -and $rOut) {
                        $cand = Normalize-PathSafe ((@($rOut) | Select-Object -Last 1).ToString())
                        if ($cand -and (Test-Path -LiteralPath $cand)) {
                            $effectiveDst = $cand
                            $renderedOk = $true
                        }
                    } else {
                        $detail = ((@($rOut) | ForEach-Object { "$_" }) -join " ").Trim()
                        Write-Output "WARN: Lock screen wallpaper render failed (exit $rCode): $detail; falling back to raw copy"
                    }
                }
            }

            if (-not $renderedOk) {
                if (-not (Test-Path -LiteralPath $srcWp)) {
                    Write-Output "WARN: Lock screen source wallpaper not found: $srcWp"
                    $effectiveDst = ""
                } else {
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
                    $effectiveDst = $dstWp
                }
            }

            if ($effectiveDst) {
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
                        if (-not $curPath.Equals($effectiveDst, [System.StringComparison]::OrdinalIgnoreCase)) {
                            $cspKey.SetValue("LockScreenImagePath", $effectiveDst, [Microsoft.Win32.RegistryValueKind]::String)
                            $cspKey.SetValue("LockScreenImageUrl", $effectiveDst, [Microsoft.Win32.RegistryValueKind]::String)
                            $cspKey.SetValue("LockScreenImageStatus", 1, [Microsoft.Win32.RegistryValueKind]::DWord)
                            Write-Output "OK: Lock screen wallpaper updated -> $effectiveDst"
                        }
                    } finally {
                        $cspKey.Close()
                    }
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
    $targetStyle = if ($ClockStyle) { $ClockStyle } elseif ($ls.clock_style) { [string]$ls.clock_style } else { "macos" }
    $clockAlign = if ($ls.clock_alignment) { [string]$ls.clock_alignment } else { "topCenter" }
    $vertOffset = if ($null -ne $ls.vertical_offset) { [int]$ls.vertical_offset } else { 40 }
    $showSec = if ($ls.show_seconds) { [string]$ls.show_seconds } else { "off" }
    $showDate = if ($null -ne $ls.show_date_capsule) { [int]$ls.show_date_capsule } else { 1 }
    $hideWidgets = if ($null -ne $ls.hide_default_widgets) { [int]$ls.hide_default_widgets } else { 1 }
    $showBattery = if ($null -ne $ls.show_battery_status) { [int]$ls.show_battery_status } else { 0 }
    $ansiPreset = if ($ls.ansi_color_preset) { [string]$ls.ansi_color_preset } else { "white" }
    $minColor = if ($UseNeutralClockColor) { "default" } elseif ($ls.minimalist_text_color) { [string]$ls.minimalist_text_color } else { "default" }
    $minFont = if ($ls.minimalist_font_family) { [string]$ls.minimalist_font_family } else { "Inter" }
    $minWeight = if ($ls.minimalist_font_weight) { [string]$ls.minimalist_font_weight } else { "semibold" }
    $minGlass = if ($null -ne $ls.minimalist_liquid_glass) { [int]$ls.minimalist_liquid_glass } else { 82 }
    $minShadow = if ($null -ne $ls.minimalist_show_shadow) { [int]$ls.minimalist_show_shadow } else { 1 }
    $minStretch = if ($null -ne $ls.minimalist_vertical_stretch) { [int]$ls.minimalist_vertical_stretch } else { 175 }

    if ($DryRun) {
        Write-Output "DRY-RUN LOCK-CLOCK: style=$targetStyle align=$clockAlign offset=$vertOffset sec=$showSec font=$minFont/$minWeight color=$minColor glass=$minGlass ansi=$ansiPreset"
    } else {
        if (-not (Test-IsAdmin)) {
            throw "Updating lock-screen-clock-styler requires Administrator privileges (LockApp.exe fail-closed boundary)."
        }
        $mk = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey($modSub, $true)
        $sk = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey($settingsSub, $true)
        if ($null -eq $mk -or $null -eq $sk) {
            Write-Output "WARN: lock-screen-clock-styler registry key not found; skipping."
        } else {
            try {
                $sk.SetValue("clockStyle", $targetStyle, [Microsoft.Win32.RegistryValueKind]::String)
                $sk.SetValue("clockAlignment", $clockAlign, [Microsoft.Win32.RegistryValueKind]::String)
                $sk.SetValue("verticalOffset", $vertOffset, [Microsoft.Win32.RegistryValueKind]::DWord)
                $sk.SetValue("showSeconds", $showSec, [Microsoft.Win32.RegistryValueKind]::String)
                $sk.SetValue("showDateCapsule", $showDate, [Microsoft.Win32.RegistryValueKind]::DWord)
                $sk.SetValue("hideDefaultWidgets", $hideWidgets, [Microsoft.Win32.RegistryValueKind]::DWord)
                $sk.SetValue("showBatteryStatus", $showBattery, [Microsoft.Win32.RegistryValueKind]::DWord)
                $sk.SetValue("ansiSettings.colorPreset", $ansiPreset, [Microsoft.Win32.RegistryValueKind]::String)
                $sk.SetValue("minimalistSettings.textColor", $minColor, [Microsoft.Win32.RegistryValueKind]::String)
                $sk.SetValue("minimalistSettings.fontFamily", $minFont, [Microsoft.Win32.RegistryValueKind]::String)
                $sk.SetValue("minimalistSettings.fontWeight", $minWeight, [Microsoft.Win32.RegistryValueKind]::String)
                $sk.SetValue("minimalistSettings.liquidGlass", $minGlass, [Microsoft.Win32.RegistryValueKind]::DWord)
                $sk.SetValue("minimalistSettings.showShadow", $minShadow, [Microsoft.Win32.RegistryValueKind]::DWord)
                $sk.SetValue("minimalistSettings.verticalStretch", $minStretch, [Microsoft.Win32.RegistryValueKind]::DWord)
                $nowUnix = [int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
                $curSct = [int64]($mk.GetValue("SettingsChangeTime", 0))
                if ($nowUnix -le $curSct) { $nowUnix = $curSct + 1 }
                $mk.SetValue("SettingsChangeTime", [BitConverter]::ToInt32([BitConverter]::GetBytes([uint32]$nowUnix), 0), [Microsoft.Win32.RegistryValueKind]::DWord)
                Write-Output "OK: lock-screen-clock-styler updated (style=$targetStyle, align=$clockAlign, font=$minFont/$minWeight, color=$minColor, glass=$minGlass)"
            } finally {
                $sk.Close()
                $mk.Close()
            }
        }
    }
}

# 3. Optional Admin-only HKLM Logon/Lock policies (notifications + palette-synced acrylic blur)
#    When DisableAcrylicBackgroundOnLogon is absent (for glass palettes), Windows follows HKCU
#    EnableTransparency (1 on glass, 0 on solid -> sharp logon on paper-minimal without weakening HKLM Policies ACL).
if ($ApplyLogonPolicies) {
    $polSysSub = "SOFTWARE\Policies\Microsoft\Windows\System"
    $disableNotif = if ($null -ne $ls.disable_lock_app_notifications) { [int]$ls.disable_lock_app_notifications } else { 1 }
    $disableAcrylic = if ($null -ne $ls.logon_disable_acrylic) { [int]$ls.logon_disable_acrylic } else { 0 }

    if ($DryRun) {
        $acrylicMode = if ($disableAcrylic -eq 1) { "DisableAcrylicBackgroundOnLogon=1" } else { "follow HKCU EnableTransparency (clear stale override)" }
        Write-Output "DRY-RUN LOGON-POLICIES: DisableLockScreenAppNotifications=$disableNotif, $acrylicMode"
    } else {
        if (-not (Test-IsAdmin)) {
            throw "Updating HKLM Logon/Lock policies requires Administrator privileges."
        }
        $pk = [Microsoft.Win32.Registry]::LocalMachine.CreateSubKey(
            $polSysSub,
            [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree
        )
        try {
            $pk.SetValue("DisableLockScreenAppNotifications", $disableNotif, [Microsoft.Win32.RegistryValueKind]::DWord)
            if ($disableAcrylic -eq 1) {
                $pk.SetValue("DisableAcrylicBackgroundOnLogon", 1, [Microsoft.Win32.RegistryValueKind]::DWord)
            } else {
                # Remove any stale forced-disable value so HKCU EnableTransparency governs glass (blur) vs solid (sharp)
                $existing = $pk.GetValue("DisableAcrylicBackgroundOnLogon", $null)
                if ($null -ne $existing) {
                    $pk.DeleteValue("DisableAcrylicBackgroundOnLogon", $false)
                }
            }
            Write-Output "OK: Logon policies updated (DisableLockScreenAppNotifications=$disableNotif, logon_disable_acrylic=$disableAcrylic)"
        } finally {
            $pk.Close()
        }
    }
}

exit 0
