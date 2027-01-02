#Requires -Version 5.1
<#
.SYNOPSIS
    Aplica o tema nativo do Windows sincronizado com palette.yaml sem UAC e sem abrir Configuracoes.
.DESCRIPTION
    Le extras/windows-themes/windows-theme.json (gerado por scripts/sync_palette.py) e aplica:
      1. Personalize (AppsUseLightTheme, SystemUsesLightTheme, EnableTransparency, ColorPrevalence=0)
      2. DWM + Explorer\Accent (AccentPalette 32 bytes RGB, AccentColor/AccentColorMenu/StartColorMenu ABGR, ColorizationColor ARGB)
      3. Propagacao ao vivo (uxtheme.dll #122 SetUserColorPreference + WM_SETTINGCHANGE "ImmersiveColorSet" + WM_DWMCOLORIZATIONCOLORCHANGED)
      4. Cores Win32 (HKCU:\Control Panel\Colors + user32::SetSysColors)
      5. Troca silenciosa de .msstyles via uxtheme.dll #65 (SetSystemVisualStyle), apenas quando DllName mudar
      6. Copia Custom.theme para %LOCALAPPDATA%\Microsoft\Windows\Themes\Custom.theme (sem abrir Settings)
      7. Cursor adaptativo via apply-bibata-cursor.ps1 (Bibata-Modern-Ice / Bibata-Modern-Classic)
      8. WindowMetrics enxutos (PaddedBorderWidth, ScrollWidth, ScrollHeight) de forma idempotente
#>
param(
    [string]$ConfigPath = "",
    [string]$ThemePath = "",
    [string]$RepoRoot = "",
    [switch]$DryRun,
    [switch]$ForceVisualStyle,
    [switch]$UseBaseVisualStyle,
    [switch]$SkipVisualStyle,
    [switch]$SkipCursor,
    [switch]$SkipFont,
    [switch]$SkipMetrics,
    [switch]$SkipWallpaper,
    [switch]$SkipLockScreen,
    [switch]$SkipLockHygiene,
    [switch]$KeepWindowsSounds
)

$ErrorActionPreference = "Stop"
$nativeThemeHelper = Join-Path $env:USERPROFILE ".glzr\wallpaper-transition\glazewm-wallpaper-transition.exe"
$useNativeHelper = (Test-Path -LiteralPath $nativeThemeHelper)

if (-not $ConfigPath) {
    $ConfigPath = Join-Path $PSScriptRoot "windows-theme.json"
}
if (-not $ThemePath) {
    $ThemePath = Join-Path $PSScriptRoot "Custom.theme"
}
if (-not $RepoRoot) {
    $RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
}

if (-not (Test-Path -LiteralPath $ConfigPath)) {
    throw "Windows theme config not found: $ConfigPath"
}

$cfg = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json

function ConvertTo-RegDword {
    param([Parameter(Mandatory = $true)][uint64]$Value)
    $u32 = [uint32]($Value -band 0xFFFFFFFF)
    return [BitConverter]::ToInt32([BitConverter]::GetBytes($u32), 0)
}

function ConvertTo-ColorRef {
    param([Parameter(Mandatory = $true)][string]$RgbSpace)
    $parts = $RgbSpace.Trim() -split '\s+'
    if ($parts.Count -ne 3) {
        throw "Invalid RGB triplet: '$RgbSpace'"
    }
    $r = [uint32][int]$parts[0]
    $g = [uint32][int]$parts[1]
    $b = [uint32][int]$parts[2]
    return [uint32](($b -shl 16) -bor ($g -shl 8) -bor $r)
}

function Normalize-PathSafe {
    param([string]$RawPath)
    if (-not $RawPath) { return "" }
    $expanded = [Environment]::ExpandEnvironmentVariables($RawPath.Trim())
    try {
        return [System.IO.Path]::GetFullPath($expanded)
    } catch {
        return $expanded
    }
}

function Test-DwmReadableVisualStyle {
    <#
    .SYNOPSIS
        Hard safety guard: verifies a .msstyles path is outside %USERPROFILE% and grants
        ReadAndExecute to Everyone (S-1-1-0 / DWM-1) and ALL APPLICATION PACKAGES (S-1-15-2-1).
        Prevents dwm.exe 0x80070005 (E_ACCESSDENIED) black-screen / logon crash loops.
    #>
    param([Parameter(Mandatory = $true)][string]$Path)
    $norm = Normalize-PathSafe $Path
    $userProfileNorm = Normalize-PathSafe $env:USERPROFILE
    if ($userProfileNorm -and ($norm.Equals($userProfileNorm, [System.StringComparison]::OrdinalIgnoreCase) -or $norm.StartsWith("$userProfileNorm\", [System.StringComparison]::OrdinalIgnoreCase))) {
        return $false
    }
    $probePath = if (Test-Path -LiteralPath $norm) { $norm } else { Split-Path -Parent $norm }
    if (-not $probePath -or -not (Test-Path -LiteralPath $probePath)) {
        return $false
    }
    try {
        $acl = Get-Acl -LiteralPath $probePath
        $rules = $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])
        $rxMask = [System.Security.AccessControl.FileSystemRights]::ReadAndExecute
        $rxSids = @(
            $rules |
                Where-Object { $_.AccessControlType -eq "Allow" -and (($_.FileSystemRights -band $rxMask) -eq $rxMask) } |
                ForEach-Object { $_.IdentityReference.Value }
        )
        return (($rxSids -contains "S-1-1-0") -and ($rxSids -contains "S-1-15-2-1"))
    } catch {
        return $false
    }
}

function Ensure-WinThemeNative {
    if ("WinThemeNative" -as [type]) { return }
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public static class WinThemeNative {
    [StructLayout(LayoutKind.Sequential)]
    public struct IMMERSIVE_COLOR_PREFERENCE {
        public uint dwColor1;
        public uint dwColor2;
    }

    [DllImport("uxtheme.dll", EntryPoint = "#120", ExactSpelling = true)]
    public static extern int GetUserColorPreference(out IMMERSIVE_COLOR_PREFERENCE pcpPreference, bool fForceReload);

    [DllImport("uxtheme.dll", EntryPoint = "#122", ExactSpelling = true)]
    public static extern int SetUserColorPreference(ref IMMERSIVE_COLOR_PREFERENCE pcpPreference, bool fForceCommitInRegistry);

    [DllImport("uxtheme.dll", EntryPoint = "#65", CharSet = CharSet.Unicode)]
    public static extern int SetSystemVisualStyle(string pszFilename, string pszColor, string pszSize, int dwReserved);

    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern IntPtr SendMessageTimeout(
        IntPtr hWnd,
        uint Msg,
        UIntPtr wParam,
        string lParam,
        uint fuFlags,
        uint uTimeout,
        out UIntPtr lpdwResult
    );

    [DllImport("user32.dll", EntryPoint = "SendMessageTimeoutW", SetLastError = true)]
    public static extern IntPtr SendMessageTimeoutDwm(
        IntPtr hWnd,
        uint Msg,
        UIntPtr wParam,
        IntPtr lParam,
        uint fuFlags,
        uint uTimeout,
        out UIntPtr lpdwResult
    );

    [DllImport("user32.dll", SetLastError = true)]
    public static extern bool SetSysColors(int cElements, int[] lpaElements, uint[] lpaRgbValues);

    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern bool SystemParametersInfoW(uint uiAction, uint uiParam, string pvParam, uint fWinIni);

    public static bool SetStaticWallpaper(string imagePath) {
        const uint SPI_SETDESKWALLPAPER = 0x0014;
        const uint SPIF_UPDATEINIFILE = 0x01;
        const uint SPIF_SENDCHANGE = 0x02;
        return SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, imagePath, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE);
    }

    public static void BroadcastThemeChange(uint colorizationArgb) {
        IntPtr HWND_BROADCAST = new IntPtr(0xFFFF);
        const uint WM_SETTINGCHANGE = 0x001A;
        const uint WM_DWMCOLORIZATIONCOLORCHANGED = 0x0320;
        const uint SMTO_ABORTIFHUNG = 0x0002;
        UIntPtr res;
        SendMessageTimeout(HWND_BROADCAST, WM_SETTINGCHANGE, UIntPtr.Zero, "ImmersiveColorSet", SMTO_ABORTIFHUNG, 250, out res);
        SendMessageTimeoutDwm(HWND_BROADCAST, WM_DWMCOLORIZATIONCOLORCHANGED, new UIntPtr(colorizationArgb), new IntPtr(1), SMTO_ABORTIFHUNG, 250, out res);
    }
}
"@
}

# 1. Silent Visual Style (.msstyles) switch via uxtheme.dll #65 (only when DllName changes)
# Runs FIRST because SetSystemVisualStyle resets DWM\ColorizationColor and Win32 colors.
if (-not $SkipVisualStyle -and $cfg.msstyles_active) {
    $baseMsstyles = Normalize-PathSafe ([string]$cfg.msstyles_active)
    $targetMsstyles = $baseMsstyles
    $recolorPendingDryRun = $false

    if (-not $UseBaseVisualStyle -and $cfg.msstyles_recolor -and $cfg.msstyles_recolor.output_path) {
        $recolorOut = Normalize-PathSafe ([string]$cfg.msstyles_recolor.output_path)
        $recolorDir = Split-Path -Parent $recolorOut
        if (-not (Test-DwmReadableVisualStyle $recolorOut)) {
            Write-Output "WARN: Recolored msstyles location '$recolorDir' is missing DWM-1 ReadAndExecute ACL (S-1-1-0 + S-1-15-2-1) or is inside USERPROFILE; falling back to base visual style"
        } elseif (Test-Path -LiteralPath $recolorOut) {
            # Cache hit: zero Python spawn
            $targetMsstyles = $recolorOut
        } else {
            $recolorScript = Join-Path $RepoRoot "scripts\msstyles_recolor.py"
            if (-not (Test-Path -LiteralPath $recolorScript)) {
                Write-Output "WARN: msstyles_recolor.py not found at $recolorScript; falling back to base visual style"
            } elseif ($DryRun) {
                Write-Output "DRY-RUN RECOLOR: python `"$recolorScript`" --config `"$ConfigPath`" --repo-root `"$RepoRoot`""
                $targetMsstyles = $recolorOut
                $recolorPendingDryRun = $true
            } else {
                try {
                    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
                    if (-not $pyCmd) {
                        Write-Output "WARN: python not found on PATH; falling back to base visual style"
                    } else {
                        $prevErr = $ErrorActionPreference
                        $ErrorActionPreference = "Continue"
                        try {
                            $recOut = & $pyCmd.Source $recolorScript --config $ConfigPath --repo-root $RepoRoot 2>&1
                            $recCode = $LASTEXITCODE
                        } finally {
                            $ErrorActionPreference = $prevErr
                        }
                        if ($recCode -eq 0 -and (Test-Path -LiteralPath $recolorOut) -and (Test-DwmReadableVisualStyle $recolorOut)) {
                            $targetMsstyles = $recolorOut
                        } else {
                            $recDetail = ((@($recOut) | ForEach-Object { "$_" }) -join " ").Trim()
                            Write-Output "WARN: msstyles recolor failed or failed ACL check (exit $recCode): $recDetail; falling back to base visual style"
                        }
                    }
                } catch {
                    Write-Output "WARN: msstyles recolor failed: $($_.Exception.Message); falling back to base visual style"
                }
            }
        }
    }

    $currentDll = ""
    try {
        $tm = Get-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\ThemeManager" -Name "DllName" -ErrorAction SilentlyContinue
        if ($tm -and $tm.DllName) {
            $currentDll = Normalize-PathSafe ([string]$tm.DllName)
        }
    } catch {
        $currentDll = ""
    }

    if (-not $ForceVisualStyle -and $currentDll -and ($currentDll.Equals($targetMsstyles, [System.StringComparison]::OrdinalIgnoreCase))) {
        if ($DryRun) {
            Write-Output "SKIP VISUALSTYLE: $targetMsstyles (already active)"
        }
    } elseif (-not $recolorPendingDryRun -and -not (Test-Path -LiteralPath $targetMsstyles)) {
        Write-Output "WARN: Visual style not found: $targetMsstyles"
    } elseif ($DryRun) {
        Write-Output "DRY-RUN VISUALSTYLE: $targetMsstyles"
    } else {
        if ($useNativeHelper) {
            try {
                $vsOut = & $nativeThemeHelper --mode wintheme-native --visual-style $targetMsstyles --skip-wallpaper 2>&1
                foreach ($line in @($vsOut)) {
                    $s = "$line"
                    if ($s -like "WARN:*") { Write-Output $s }
                }
            } catch {
                Write-Output "WARN: SetSystemVisualStyle helper failed: $($_.Exception.Message)"
            }
        } else {
            Ensure-WinThemeNative
            try {
                # dwReserved MUST be 0 on Windows 11 25H2: non-zero flags (e.g. 65 / 0x41) cause the
                # Theme Service to asynchronously overwrite HKCU:\Control Panel\Colors with the .msstyles SYSMETRICS.
                $hrStyle = [WinThemeNative]::SetSystemVisualStyle($targetMsstyles, "NormalColor", "NormalSize", 0)
                if ($hrStyle -ne 0) {
                    Write-Output ("WARN: SetSystemVisualStyle returned 0x{0:X8} for {1}" -f $hrStyle, $targetMsstyles)
                }
            } catch {
                Write-Output "WARN: SetSystemVisualStyle failed: $($_.Exception.Message)"
            }
        }
    }
}

# 2. Personalize (Dark/Light + Transparency + ColorPrevalence=0)
$appsLight = [int]$cfg.apps_use_light_theme
$sysLight = [int]$cfg.system_uses_light_theme
$enableTrans = [int]$cfg.enable_transparency
$colorPrev = [int]$cfg.color_prevalence
$personalizePath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"

if ($DryRun) {
    Write-Output "DRY-RUN PERSONALIZE: AppsUseLightTheme=$appsLight SystemUsesLightTheme=$sysLight EnableTransparency=$enableTrans ColorPrevalence=$colorPrev"
} else {
    if (-not (Test-Path $personalizePath)) { New-Item -Path $personalizePath -Force | Out-Null }
    Set-ItemProperty -Path $personalizePath -Name "AppsUseLightTheme" -Value $appsLight -Type DWord
    Set-ItemProperty -Path $personalizePath -Name "SystemUsesLightTheme" -Value $sysLight -Type DWord
    Set-ItemProperty -Path $personalizePath -Name "EnableTransparency" -Value $enableTrans -Type DWord
    Set-ItemProperty -Path $personalizePath -Name "ColorPrevalence" -Value $colorPrev -Type DWord
}

# 2. DWM & AccentPalette (32 bytes RGB + ABGR/ARGB DWORDs)
$acc = $cfg.accent
$accentHex = [string]$acc.hex
$accentAbgr = [uint64]$acc.dwm_accent_abgr
$colorizationArgb = [uint64]$acc.dwm_colorization_argb
$accentMenuAbgr = [uint64]$acc.accent_color_menu_abgr
$startMenuAbgr = [uint64]$acc.start_color_menu_abgr
[byte[]]$paletteBytes = @($acc.palette_bytes | ForEach-Object { [byte]$_ })
if ($paletteBytes.Length -ne 32) {
    throw "Invalid AccentPalette byte length: $($paletteBytes.Length) (expected 32)"
}

$dwmPath = "HKCU:\Software\Microsoft\Windows\DWM"
$accentPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"

if ($DryRun) {
    Write-Output ("DRY-RUN ACCENT: hex={0} AccentColor=0x{1:X8} ColorizationColor=0x{2:X8} StartColorMenu=0x{3:X8} bytes=32" -f $accentHex, [uint32]$accentAbgr, [uint32]$colorizationArgb, [uint32]$startMenuAbgr)
} else {
    if (-not (Test-Path $dwmPath)) { New-Item -Path $dwmPath -Force | Out-Null }
    if (-not (Test-Path $accentPath)) { New-Item -Path $accentPath -Force | Out-Null }

    Set-ItemProperty -Path $dwmPath -Name "AccentColor" -Value (ConvertTo-RegDword $accentAbgr) -Type DWord
    Set-ItemProperty -Path $dwmPath -Name "ColorizationColor" -Value (ConvertTo-RegDword $colorizationArgb) -Type DWord
    Set-ItemProperty -Path $dwmPath -Name "ColorizationAfterglow" -Value (ConvertTo-RegDword $colorizationArgb) -Type DWord
    Set-ItemProperty -Path $dwmPath -Name "ColorPrevalence" -Value $colorPrev -Type DWord

    Set-ItemProperty -Path $accentPath -Name "AccentPalette" -Value $paletteBytes -Type Binary
    Set-ItemProperty -Path $accentPath -Name "AccentColorMenu" -Value (ConvertTo-RegDword $accentMenuAbgr) -Type DWord
    Set-ItemProperty -Path $accentPath -Name "StartColorMenu" -Value (ConvertTo-RegDword $startMenuAbgr) -Type DWord

    if ($useNativeHelper) {
        try {
            $prefOut = & $nativeThemeHelper --mode wintheme-native --skip-visual-style --skip-wallpaper --config $ConfigPath --broadcast-timeout 250 2>&1
            foreach ($line in @($prefOut)) {
                $s = "$line"
                if ($s -like "WARN:*") { Write-Output $s }
            }
            # Re-assert unconstrained AccentPalette & DWM values in case SetUserColorPreference quantized them
            Set-ItemProperty -Path $accentPath -Name "AccentPalette" -Value $paletteBytes -Type Binary
            Set-ItemProperty -Path $accentPath -Name "AccentColorMenu" -Value (ConvertTo-RegDword $accentMenuAbgr) -Type DWord
            Set-ItemProperty -Path $accentPath -Name "StartColorMenu" -Value (ConvertTo-RegDword $startMenuAbgr) -Type DWord
            Set-ItemProperty -Path $dwmPath -Name "AccentColor" -Value (ConvertTo-RegDword $accentAbgr) -Type DWord
            Set-ItemProperty -Path $dwmPath -Name "ColorizationColor" -Value (ConvertTo-RegDword $colorizationArgb) -Type DWord
            Set-ItemProperty -Path $dwmPath -Name "ColorizationAfterglow" -Value (ConvertTo-RegDword $colorizationArgb) -Type DWord
        } catch {
            Write-Output "WARN: Native color preference apply failed: $($_.Exception.Message)"
        }
    } else {
        Ensure-WinThemeNative
        try {
            $pref = New-Object WinThemeNative+IMMERSIVE_COLOR_PREFERENCE
            $pref.dwColor1 = [uint32]$startMenuAbgr
            $pref.dwColor2 = [uint32]$accentAbgr
            $hrPref = [WinThemeNative]::SetUserColorPreference([ref]$pref, $true)
            if ($hrPref -ne 0) {
                Write-Output ("WARN: SetUserColorPreference returned 0x{0:X8}" -f $hrPref)
            }
            # Re-assert unconstrained AccentPalette & DWM values in case SetUserColorPreference quantized them
            Set-ItemProperty -Path $accentPath -Name "AccentPalette" -Value $paletteBytes -Type Binary
            Set-ItemProperty -Path $accentPath -Name "AccentColorMenu" -Value (ConvertTo-RegDword $accentMenuAbgr) -Type DWord
            Set-ItemProperty -Path $accentPath -Name "StartColorMenu" -Value (ConvertTo-RegDword $startMenuAbgr) -Type DWord
            Set-ItemProperty -Path $dwmPath -Name "AccentColor" -Value (ConvertTo-RegDword $accentAbgr) -Type DWord
            Set-ItemProperty -Path $dwmPath -Name "ColorizationColor" -Value (ConvertTo-RegDword $colorizationArgb) -Type DWord
            Set-ItemProperty -Path $dwmPath -Name "ColorizationAfterglow" -Value (ConvertTo-RegDword $colorizationArgb) -Type DWord
        } catch {
            Write-Output "WARN: SetUserColorPreference failed: $($_.Exception.Message)"
        }
        [WinThemeNative]::BroadcastThemeChange([uint32]$colorizationArgb)
    }
}

# 3. Win32 Control Panel\Colors + SetSysColors
$sysColorIndexMap = [ordered]@{
    "Scrollbar"             = 0
    "Background"            = 1
    "ActiveTitle"           = 2
    "InactiveTitle"         = 3
    "Menu"                  = 4
    "Window"                = 5
    "WindowFrame"           = 6
    "MenuText"              = 7
    "WindowText"            = 8
    "TitleText"             = 9
    "ActiveBorder"          = 10
    "InactiveBorder"        = 11
    "AppWorkspace"          = 12
    "Hilight"               = 13
    "HilightText"           = 14
    "ButtonFace"            = 15
    "ButtonShadow"          = 16
    "GrayText"              = 17
    "ButtonText"            = 18
    "InactiveTitleText"     = 19
    "ButtonHilight"         = 20
    "ButtonDkShadow"        = 21
    "ButtonLight"           = 22
    "InfoText"              = 23
    "InfoWindow"            = 24
    "HotTrackingColor"      = 26
    "GradientActiveTitle"   = 27
    "GradientInactiveTitle" = 28
    "MenuHilight"           = 29
    "MenuBar"               = 30
}

$colorsPath = "HKCU:\Control Panel\Colors"
$win32Props = @($cfg.win32_colors.PSObject.Properties)

if ($DryRun) {
    Write-Output "DRY-RUN SYSCOLORS: $($win32Props.Count) registry keys, $($sysColorIndexMap.Count) SetSysColors indices"
} else {
    if (-not (Test-Path $colorsPath)) { New-Item -Path $colorsPath -Force | Out-Null }
    foreach ($prop in $win32Props) {
        Set-ItemProperty -Path $colorsPath -Name $prop.Name -Value ([string]$prop.Value)
    }
    $indices = New-Object System.Collections.Generic.List[int]
    $rgbVals = New-Object System.Collections.Generic.List[uint32]
    foreach ($entry in $sysColorIndexMap.GetEnumerator()) {
        $val = $cfg.win32_colors.$($entry.Key)
        if ($val) {
            $indices.Add([int]$entry.Value)
            $rgbVals.Add((ConvertTo-ColorRef ([string]$val)))
        }
    }
    if ($indices.Count -gt 0 -and -not $useNativeHelper) {
        Ensure-WinThemeNative
        try {
            $okColors = [WinThemeNative]::SetSysColors($indices.Count, $indices.ToArray(), $rgbVals.ToArray())
            if (-not $okColors) {
                Write-Output "WARN: SetSysColors returned false"
            }
        } catch {
            Write-Output "WARN: SetSysColors failed: $($_.Exception.Message)"
        }
    }
}

# 5. Persist Custom.theme silently (never launch Settings UI)
if ($ThemePath -and (Test-Path -LiteralPath $ThemePath)) {
    $themesDstDir = Join-Path $env:LOCALAPPDATA "Microsoft\Windows\Themes"
    $themesDstFile = Join-Path $themesDstDir "Custom.theme"
    if ($DryRun) {
        Write-Output "DRY-RUN THEMEFILE: copy $ThemePath -> $themesDstFile"
    } else {
        New-Item -ItemType Directory -Force -Path $themesDstDir | Out-Null
        Copy-Item -LiteralPath $ThemePath -Destination $themesDstFile -Force
    }
}

# 6. Adaptive Bibata cursor (Ice on dark, Classic on light)
if (-not $SkipCursor -and $cfg.cursor_theme) {
    $cursorTheme = [string]$cfg.cursor_theme
    $cursorVariant = if ($cfg.cursor_variant) { [string]$cfg.cursor_variant } else { "Regular" }
    $cursorScript = Join-Path $PSScriptRoot "apply-bibata-cursor.ps1"
    if ($DryRun) {
        Write-Output "DRY-RUN CURSOR: $cursorTheme ($cursorVariant)"
    } elseif (Test-Path -LiteralPath $cursorScript) {
        try {
            & $cursorScript -Theme $cursorTheme -Variant $cursorVariant
        } catch {
            Write-Output "WARN: Bibata cursor apply failed: $($_.Exception.Message)"
        }
    } else {
        Write-Output "WARN: Cursor script not found: $cursorScript"
    }
}

# 6b. Hyprland-standard GUI font (Inter per-user, idempotent fast-path)
if (-not $SkipFont -and $cfg.ui_font_family -eq "Inter") {
    $fontScript = Join-Path $PSScriptRoot "apply-inter-font.ps1"
    if (Test-Path -LiteralPath $fontScript) {
        if ($DryRun) {
            & $fontScript -DryRun
        } else {
            try {
                & $fontScript
            } catch {
                Write-Output "WARN: Inter font ensure failed: $($_.Exception.Message)"
            }
        }
    }
}

# 7. Slim WindowMetrics (idempotent HKCU write)
if (-not $SkipMetrics -and $cfg.window_metrics) {
    $metricsPath = "HKCU:\Control Panel\Desktop\WindowMetrics"
    $metricProps = @($cfg.window_metrics.PSObject.Properties)
    if ($DryRun) {
        $summary = ($metricProps | ForEach-Object { "$($_.Name)=$($_.Value)" }) -join " "
        Write-Output "DRY-RUN METRICS: $summary"
    } else {
        if (-not (Test-Path $metricsPath)) { New-Item -Path $metricsPath -Force | Out-Null }
        $existingMetrics = Get-ItemProperty -Path $metricsPath -ErrorAction SilentlyContinue
        foreach ($mp in $metricProps) {
            $desired = [string]$mp.Value
            $curVal = if ($existingMetrics) { [string]$existingMetrics.$($mp.Name) } else { "" }
            if ($curVal -ne $desired) {
                Set-ItemProperty -Path $metricsPath -Name $mp.Name -Value $desired
            }
        }
    }
}

# 8. File Explorer Compact Mode (idempotent HKCU write — Thunar/Yazi-like dense list)
if ($null -ne $cfg.explorer_compact_mode) {
    $compactMode = [int]$cfg.explorer_compact_mode
    $expAdvPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
    if ($DryRun) {
        Write-Output "DRY-RUN EXPLORER: UseCompactMode=$compactMode"
    } else {
        if (-not (Test-Path $expAdvPath)) { New-Item -Path $expAdvPath -Force | Out-Null }
        $curCompact = (Get-ItemProperty -Path $expAdvPath -Name "UseCompactMode" -ErrorAction SilentlyContinue).UseCompactMode
        if ($null -eq $curCompact -or [int]$curCompact -ne $compactMode) {
            Set-ItemProperty -Path $expAdvPath -Name "UseCompactMode" -Value $compactMode -Type DWord
        }
    }
}

# 9. Static Desktop Wallpaper sync (fixes Mica/Acrylic sampling & pre-Wallpaper-Engine boot frame)
if (-not $SkipWallpaper -and $cfg.wallpaper_static) {
    $wpTarget = Normalize-PathSafe ([string]$cfg.wallpaper_static)
    $desktopPath = "HKCU:\Control Panel\Desktop"
    $curWpRaw = (Get-ItemProperty -Path $desktopPath -Name "WallPaper" -ErrorAction SilentlyContinue).WallPaper
    $curWp = Normalize-PathSafe ([string]$curWpRaw)
    if ($DryRun) {
        if ($curWp -and $curWp.Equals($wpTarget, [System.StringComparison]::OrdinalIgnoreCase)) {
            Write-Output "SKIP WALLPAPER: $wpTarget (already active)"
        } else {
            Write-Output "DRY-RUN WALLPAPER: $wpTarget"
        }
    } elseif (-not (Test-Path -LiteralPath $wpTarget)) {
        Write-Output "WARN: Static wallpaper not found: $wpTarget"
    } elseif (-not ($curWp -and $curWp.Equals($wpTarget, [System.StringComparison]::OrdinalIgnoreCase))) {
        Set-ItemProperty -Path $desktopPath -Name "WallpaperStyle" -Value "10"
        Set-ItemProperty -Path $desktopPath -Name "TileWallpaper" -Value "0"
        if ($useNativeHelper) {
            try {
                $wpOut = & $nativeThemeHelper --mode wintheme-native --skip-visual-style --wallpaper $wpTarget 2>&1
                foreach ($line in @($wpOut)) {
                    $s = "$line"
                    if ($s -like "WARN:*") { Write-Output $s }
                }
            } catch {
                Write-Output "WARN: SetStaticWallpaper helper failed: $($_.Exception.Message)"
            }
        } else {
            Ensure-WinThemeNative
            try {
                $okWp = [WinThemeNative]::SetStaticWallpaper($wpTarget)
                if (-not $okWp) {
                    Write-Output "WARN: SetStaticWallpaper returned false for $wpTarget"
                }
            } catch {
                Write-Output "WARN: SetStaticWallpaper failed: $($_.Exception.Message)"
            }
        }
    }
}

# 10. Lock Screen HKCU hygiene (disable Spotlight tips overlay, default lock widgets, and lock app toasts)
if (-not $SkipLockHygiene -and $cfg.lock_screen_hygiene) {
    $cdmPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager"
    $lsPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Lock Screen"
    $notifPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings"
    if ($DryRun) {
        Write-Output "DRY-RUN LOCK-HYGIENE: RotatingLockScreenOverlayEnabled=0 SubscribedContent-338387Enabled=0 AutoSelectWidgetsOnLockScreen=0 NOC_GLOBAL_SETTING_ALLOW_TOASTS_ABOVE_LOCK=0"
    } else {
        if ([int]$cfg.lock_screen_hygiene.disable_spotlight_overlay -eq 1 -and (Test-Path $cdmPath)) {
            foreach ($name in @("RotatingLockScreenOverlayEnabled", "SubscribedContent-338387Enabled")) {
                $curVal = (Get-ItemProperty -Path $cdmPath -Name $name -ErrorAction SilentlyContinue).$name
                if ($null -eq $curVal -or [int]$curVal -ne 0) {
                    Set-ItemProperty -Path $cdmPath -Name $name -Value 0 -Type DWord
                }
            }
        }
        if ([int]$cfg.lock_screen_hygiene.disable_lock_widgets -eq 1) {
            if (-not (Test-Path $lsPath)) { New-Item -Path $lsPath -Force | Out-Null }
            $curW = (Get-ItemProperty -Path $lsPath -Name "AutoSelectWidgetsOnLockScreen" -ErrorAction SilentlyContinue).AutoSelectWidgetsOnLockScreen
            if ($null -eq $curW -or [int]$curW -ne 0) {
                Set-ItemProperty -Path $lsPath -Name "AutoSelectWidgetsOnLockScreen" -Value 0 -Type DWord
            }
        }
        if ([int]$cfg.lock_screen_hygiene.disable_lock_notifications -eq 1) {
            if (-not (Test-Path $notifPath)) { New-Item -Path $notifPath -Force | Out-Null }
            $curToast = (Get-ItemProperty -Path $notifPath -Name "NOC_GLOBAL_SETTING_ALLOW_TOASTS_ABOVE_LOCK" -ErrorAction SilentlyContinue).NOC_GLOBAL_SETTING_ALLOW_TOASTS_ABOVE_LOCK
            if ($null -eq $curToast -or [int]$curToast -ne 0) {
                Set-ItemProperty -Path $notifPath -Name "NOC_GLOBAL_SETTING_ALLOW_TOASTS_ABOVE_LOCK" -Value 0 -Type DWord
            }
        }
    }
}

# 11. Lock Screen Wallpaper sync (zero-UAC after setup-phase3-admin.ps1; graceful skip otherwise)
if (-not $SkipWallpaper -and -not $SkipLockScreen -and $cfg.lock_screen) {
    $lsScript = Join-Path $PSScriptRoot "apply-lockscreen-theme.ps1"
    if (Test-Path -LiteralPath $lsScript) {
        if ($DryRun) {
            & $lsScript -ConfigPath $ConfigPath -RepoRoot $RepoRoot -DryRun
        } else {
            try {
                & $lsScript -ConfigPath $ConfigPath -RepoRoot $RepoRoot | Where-Object { $_ -like "WARN:*" -or $_ -like "OK:*" }
            } catch {
                Write-Output "WARN: Lock screen sync failed: $($_.Exception.Message)"
            }
        }
    }
}

# 12. Windows Sound Hygiene (Silent `.None` scheme — eliminates jarring Win32 default dings)
if (-not $KeepWindowsSounds) {
    $schemesPath = "HKCU:\AppEvents\Schemes"
    $defaultAppsPath = "HKCU:\AppEvents\Schemes\Apps\.Default"
    $noisyEvents = @(
        ".Default", "SystemAsterisk", "SystemExclamation", "SystemHand",
        "SystemNotification", "WindowsUAC", "MenuCommand", "MenuPopup", "MailBeep"
    )
    if ($DryRun) {
        Write-Output "DRY-RUN SOUND-HYGIENE: Schemes=(default)=.None + mute $($noisyEvents.Count) default Win32 events"
    } else {
        try {
            if (Test-Path -LiteralPath $schemesPath) {
                $curScheme = (Get-ItemProperty -LiteralPath $schemesPath -Name "(default)" -ErrorAction SilentlyContinue)."(default)"
                if ($curScheme -ne ".None") {
                    Set-ItemProperty -LiteralPath $schemesPath -Name "(default)" -Value ".None"
                }
            }
            if (Test-Path -LiteralPath $defaultAppsPath) {
                foreach ($ev in $noisyEvents) {
                    $evCur = Join-Path $defaultAppsPath "$ev\.Current"
                    if (Test-Path -LiteralPath $evCur) {
                        $curWav = (Get-ItemProperty -LiteralPath $evCur -Name "(default)" -ErrorAction SilentlyContinue)."(default)"
                        if (-not [string]::IsNullOrEmpty($curWav)) {
                            Set-ItemProperty -LiteralPath $evCur -Name "(default)" -Value ""
                        }
                    }
                }
            }
        } catch {
            Write-Output "WARN: Sound hygiene failed: $($_.Exception.Message)"
        }
    }
}

Write-Output "OK: Windows theme applied ($($cfg.palette_name))"
exit 0
