#Requires -Version 5.1
<#
.SYNOPSIS
    Syncs portable Wallpaper Engine profiles from extras/wallpaper-engine/profiles.json
    into Wallpaper Engine's config.json, pointing all images at ~/Pictures/wallpapers/.
#>
param(
    [string]$ManifestPath = "",
    [string]$WallpapersDir = "",
    [string]$ConfigPath = "",
    [string]$UserKey = "",
    [switch]$NoRestart
)

$ErrorActionPreference = "Stop"

if (-not $ManifestPath) {
    $ManifestPath = Join-Path $PSScriptRoot "profiles.json"
}
if (-not $WallpapersDir) {
    $WallpapersDir = Join-Path $env:USERPROFILE "Pictures\wallpapers"
}

function Find-SteamLibraries {
    $libs = New-Object System.Collections.Generic.List[string]
    $defaultSteam = "C:\Program Files (x86)\Steam"
    if (Test-Path $defaultSteam) { $libs.Add($defaultSteam) }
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
    return $libs
}

function Resolve-WallpaperEngineConfig([string]$explicitCfg) {
    if ($explicitCfg) { return $explicitCfg }
    foreach ($lib in (Find-SteamLibraries)) {
        $cand = Join-Path $lib "steamapps\common\wallpaper_engine\config.json"
        if (Test-Path -LiteralPath $cand) { return $cand }
    }
    return ""
}

$pyScript = Join-Path $PSScriptRoot "sync_profiles.py"
if (-not (Test-Path -LiteralPath $pyScript) -or -not (Test-Path -LiteralPath $ManifestPath)) {
    Write-Warning "Wallpaper Engine sync assets missing in $PSScriptRoot"
    exit 0
}

$weConfig = Resolve-WallpaperEngineConfig $ConfigPath
if (-not $weConfig -or -not (Test-Path -LiteralPath $weConfig)) {
    Write-Output "Wallpaper Engine config.json not found — skipping profile sync."
    exit 0
}

$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pyCmd) {
    Write-Warning "python not found on PATH — skipping Wallpaper Engine profile sync."
    exit 0
}

$commonArgs = @($pyScript, "--manifest", $ManifestPath, "--config", $weConfig, "--wallpapers-dir", $WallpapersDir)
if ($UserKey) {
    $commonArgs += @("--user", $UserKey)
}

# Fast idempotent check: avoid touching/restarting Wallpaper Engine when already synced
$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
try {
    $checkOut = & python @($commonArgs + @("--check")) 2>&1
    $checkCode = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $prevEap
}

if ($checkCode -eq 0) {
    Write-Output "Wallpaper Engine profiles already up to date."
    exit 0
}
if ($checkCode -ne 2) {
    Write-Warning "Wallpaper Engine profile check failed (exit $checkCode): $($checkOut | Out-String)"
    exit $checkCode
}

$weDir = Split-Path -Parent $weConfig
$weExe = Join-Path $weDir "wallpaper64.exe"
if (-not (Test-Path -LiteralPath $weExe)) {
    $weExe = Join-Path $weDir "wallpaper32.exe"
}

$wasRunning = $false
if (-not $NoRestart) {
    $running = @(Get-Process -Name "wallpaper64", "wallpaper32" -ErrorAction SilentlyContinue)
    if ($running.Count -gt 0) {
        $wasRunning = $true
        # Graceful WM_CLOSE shutdown (no forced termination) so Wallpaper Engine
        # writes clean shutdown state and never shows the crash-recovery dialog on restart.
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        try {
            foreach ($procBase in @("ui32", "wallpaper64", "wallpaper32")) {
                if (@(Get-Process -Name $procBase -ErrorAction SilentlyContinue).Count -gt 0) {
                    $null = & taskkill /IM "$procBase.exe" 2>&1
                }
            }
        } finally {
            $ErrorActionPreference = $prevEap
        }
        $deadline = (Get-Date).AddSeconds(6)
        while ((Get-Date) -lt $deadline) {
            if (@(Get-Process -Name "wallpaper64", "wallpaper32" -ErrorAction SilentlyContinue).Count -eq 0) {
                break
            }
            Start-Sleep -Milliseconds 200
        }
        if (@(Get-Process -Name "wallpaper64", "wallpaper32" -ErrorAction SilentlyContinue).Count -gt 0) {
            Write-Warning "Wallpaper Engine did not exit cleanly within 6s — skipping config.json write to avoid crash dialog."
            exit 0
        }
        Start-Sleep -Milliseconds 300
    }
}

try {
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $syncOut = & python @commonArgs 2>&1
        $syncCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevEap
    }
    if ($syncCode -ne 0) {
        throw "sync_profiles.py failed (exit $syncCode): $($syncOut | Out-String)"
    }
    Write-Output ($syncOut | Out-String).Trim()
} finally {
    if ($wasRunning -and (Test-Path -LiteralPath $weExe)) {
        Start-Process -FilePath $weExe -WorkingDirectory $weDir -WindowStyle Hidden
    }
}
