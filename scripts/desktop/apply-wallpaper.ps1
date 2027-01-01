#Requires -Version 5.1
<#
.SYNOPSIS
    Out-of-git live wallpaper switcher (Hyprland swww/hyprpaper parity):
    updates ~/.config/colors/wallpapers.local.json, transitions Wallpaper Engine,
    updates static Windows desktop wallpaper (for Mica/Acrylic/Alt+Tab), and
    re-renders the hyprlock-style Lock Screen wallpaper (zero-UAC).
#>
param(
    [string]$File = "",
    [switch]$Reset,
    [string]$Preset = "",
    [string]$RepoRoot = "",
    [string]$HomeDir = "",
    [string]$LocalWallpapersPath = "",
    [string]$WallpaperEngineExe = "",
    [switch]$SkipLockScreen,
    [switch]$NoTransition,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
} catch {
}

$effectiveHome = if ($HomeDir) { $HomeDir } else { $env:USERPROFILE }
$effectiveLocalApp = if ($HomeDir) { Join-Path $HomeDir "AppData\Local" } else { $env:LOCALAPPDATA }
if (-not $RepoRoot) {
    $RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
}
if (-not $LocalWallpapersPath) {
    $LocalWallpapersPath = Join-Path $effectiveHome ".config\colors\wallpapers.local.json"
}

function Resolve-ActivePresetSlug([string]$homeDir) {
    $localJson = Join-Path $homeDir ".config\colors\palette.local.json"
    if (Test-Path -LiteralPath $localJson) {
        try {
            $obj = Get-Content -LiteralPath $localJson -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($obj.preset) { return [string]$obj.preset }
        } catch {
        }
    }
    $palYaml = Join-Path $homeDir ".config\colors\palette.yaml"
    if (Test-Path -LiteralPath $palYaml) {
        $raw = Get-Content -LiteralPath $palYaml -Raw -Encoding UTF8
        if ($raw -match '(?m)^\s*name:\s*["'']?([^"''\r\n]+)["'']?') {
            return ($Matches[1].Trim().ToLowerInvariant() -replace '[^a-z0-9]+', '-').Trim('-')
        }
    }
    return "rose-pine-nebula"
}

function Find-WallpaperEngineExe([string]$explicit) {
    if ($explicit) { return $explicit }
    $libs = New-Object System.Collections.Generic.List[string]
    if (Test-Path "C:\Program Files (x86)\Steam") { $libs.Add("C:\Program Files (x86)\Steam") }
    try {
        $regPath = (Get-ItemProperty -Path "HKCU:\Software\Valve\Steam" -Name "SteamPath" -ErrorAction SilentlyContinue).SteamPath
        if ($regPath) {
            $norm = $regPath -replace '/', '\'
            if ((Test-Path $norm) -and -not $libs.Contains($norm)) { $libs.Add($norm) }
            $vdf = Join-Path $norm "steamapps\libraryfolders.vdf"
            if (Test-Path $vdf) {
                foreach ($line in (Get-Content -LiteralPath $vdf -Encoding UTF8 -ErrorAction SilentlyContinue)) {
                    if ($line -match '"path"\s+"([^"]+)"') {
                        $p = $Matches[1] -replace '\\\\', '\'
                        if ((Test-Path $p) -and -not $libs.Contains($p)) { $libs.Add($p) }
                    }
                }
            }
        }
    } catch {
    }
    foreach ($lib in $libs) {
        foreach ($exe in @("wallpaper64.exe", "wallpaper32.exe")) {
            $cand = Join-Path $lib "steamapps\common\wallpaper_engine\$exe"
            if (Test-Path -LiteralPath $cand) { return $cand }
        }
    }
    return ""
}

function Set-StaticDesktopWallpaper([string]$imagePath) {
    if (-not ("DotfilesNativeWp" -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class DotfilesNativeWp {
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern bool SystemParametersInfoW(uint uiAction, uint uiParam, string pvParam, uint fWinIni);
}
"@
    }
    [void][DotfilesNativeWp]::SystemParametersInfoW(0x0014, 0, $imagePath, 0x03)
}

$slug = if ($Preset) { $Preset.Trim().ToLowerInvariant() } else { Resolve-ActivePresetSlug $effectiveHome }

if (-not $Reset) {
    if (-not $File) {
        [Console]::Error.WriteLine("Specify -File <path> or -Reset.")
        exit 1
    }
    if (-not (Test-Path -LiteralPath $File)) {
        [Console]::Error.WriteLine("Wallpaper file not found: $File")
        exit 1
    }
    $File = (Resolve-Path -LiteralPath $File).Path
}

# 1. Load & update ~/.config/colors/wallpapers.local.json (out-of-git)
$overrides = [ordered]@{}
if (Test-Path -LiteralPath $LocalWallpapersPath) {
    try {
        $loaded = Get-Content -LiteralPath $LocalWallpapersPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($loaded) {
            foreach ($prop in $loaded.PSObject.Properties) {
                $overrides[$prop.Name] = $prop.Value
            }
        }
    } catch {
        $overrides = [ordered]@{}
    }
}

if ($Reset) {
    if ($overrides.Contains($slug)) {
        $overrides.Remove($slug)
    }
    if ($DryRun) {
        Write-Output "DRY-RUN: Would remove wallpaper override for '$slug' in $LocalWallpapersPath"
        exit 0
    }
} else {
    $entry = [ordered]@{
        file       = $File
        preview    = $File
        lockscreen = $File
    }
    $overrides[$slug] = $entry
    if ($DryRun) {
        Write-Output "DRY-RUN: Would set wallpaper override for '$slug' -> $File"
        exit 0
    }
}

$parentDir = Split-Path -Parent $LocalWallpapersPath
if ($parentDir -and -not (Test-Path -LiteralPath $parentDir)) {
    New-Item -ItemType Directory -Force -Path $parentDir | Out-Null
}
$jsonOut = if ($overrides.Count -eq 0) { "{}" } else { ($overrides | ConvertTo-Json -Depth 5) }
Set-Content -LiteralPath $LocalWallpapersPath -Value $jsonOut -Encoding UTF8

function Invoke-WallpaperTransition([string]$oldPath, [string]$newPath) {
    if ($NoTransition -or $DryRun -or [bool]$HomeDir) { return }
    if (-not $newPath -or -not (Test-Path -LiteralPath $newPath)) { return }
    $trExe = Join-Path $effectiveHome ".glzr\wallpaper-transition\glazewm-wallpaper-transition.exe"
    if (-not (Test-Path -LiteralPath $trExe)) { return }
    try {
        $trArgs = @("--mode", "grow", "--origin", "top-right", "--duration", "320", "--new", $newPath)
        if ($oldPath -and (Test-Path -LiteralPath $oldPath)) {
            $trArgs += @("--old", $oldPath)
        }
        Start-Process -FilePath $trExe -ArgumentList $trArgs -WindowStyle Hidden
    } catch {
    }
}

$prevStaticWallpaper = ""
try {
    $prevStaticWallpaper = [string](Get-ItemProperty -Path "HKCU:\Control Panel\Desktop" -Name "WallPaper" -ErrorAction SilentlyContinue).WallPaper
} catch {
}

# 2. Apply via Wallpaper Engine + static desktop wallpaper
$weExe = Find-WallpaperEngineExe $WallpaperEngineExe
if ($Reset) {
    # Re-apply default profile/static wallpaper from windows-theme.json
    $wtCfgPath = Join-Path $effectiveLocalApp "chezmoi-theme-sync\windows-theme.runtime.json"
    if (-not (Test-Path -LiteralPath $wtCfgPath)) {
        $wtCfgPath = Join-Path $RepoRoot "extras\windows-themes\windows-theme.json"
    }
    if ($weExe) {
        $profName = switch ($slug) {
            "everforest-dark" { "everforest" }
            "kanagawa-wave"   { "kanagawa" }
            default           { $slug }
        }
        Start-Process -FilePath $weExe -ArgumentList @("-control", "applyProfile", "-profile", $profName) -WindowStyle Hidden
    }
    if (Test-Path -LiteralPath $wtCfgPath) {
        try {
            $wt = Get-Content -LiteralPath $wtCfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
            $staticWp = [Environment]::ExpandEnvironmentVariables([string]$wt.wallpaper_static)
            if ($staticWp -and (Test-Path -LiteralPath $staticWp)) {
                Invoke-WallpaperTransition $prevStaticWallpaper $staticWp
                Set-StaticDesktopWallpaper $staticWp
            }
        } catch {
        }
    }
} else {
    if ($weExe) {
        Start-Process -FilePath $weExe -ArgumentList @("-control", "openWallpaper", "-file", $File) -WindowStyle Hidden
    }
    try {
        Invoke-WallpaperTransition $prevStaticWallpaper $File
        Set-StaticDesktopWallpaper $File
    } catch {
    }
}

# 3. Re-render Lock Screen wallpaper (zero-UAC)
if (-not $SkipLockScreen) {
    $lsScript = Join-Path $RepoRoot "extras\windows-themes\apply-lockscreen-theme.ps1"
    $wtCfgPath = Join-Path $effectiveLocalApp "chezmoi-theme-sync\windows-theme.runtime.json"
    if (-not (Test-Path -LiteralPath $wtCfgPath)) {
        $wtCfgPath = Join-Path $RepoRoot "extras\windows-themes\windows-theme.json"
    }
    if ((Test-Path -LiteralPath $lsScript) -and (Test-Path -LiteralPath $wtCfgPath)) {
        try {
            & $lsScript -ConfigPath $wtCfgPath -RepoRoot $RepoRoot -OverridesPath $LocalWallpapersPath | Out-Null
        } catch {
            Write-Warning "Lock screen wallpaper sync warning: $($_.Exception.Message)"
        }
    }
}

if ($Reset) {
    Write-Output "OK: Restored default wallpaper for '$slug'."
} else {
    Write-Output "OK: Applied wallpaper '$(Split-Path -Leaf $File)' for '$slug'."
}
exit 0
