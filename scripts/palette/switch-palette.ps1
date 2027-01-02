#Requires -Version 5.1
<#
.SYNOPSIS
    Out-of-git safe-mode palette switcher orchestrator:
    fast pre-flight -> multi-monitor Hyprland GPU reveal freeze -> parallel Wallpaper Engine + sync_palette.py
    -> fast visual reloads -> atomic GPU circular reveal -> detached OS/Windhawk/Flow/bat background sync.
#>
param(
    [Parameter(Mandatory = $true)][string]$Preset,
    [ValidateSet("", "dark", "light")][string]$Variant = "",
    [string]$RepoRoot = "",
    [string]$HomeDir = "",
    [string]$LocalWallpapersPath = "",
    [string]$WallpaperEngineExe = "",
    [string]$WorkshopDir = "",
    [string]$OriginXY = "",
    [switch]$Force,
    [switch]$SkipWallpaper,
    [switch]$SkipFlowRestart,
    [switch]$SkipWindowsTheme,
    [switch]$SkipWindhawkTheme,
    [switch]$NoAutoApproveWindhawkPrompts,
    [switch]$UseBaseVisualStyle,
    [switch]$NoTransition,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    [Console]::InputEncoding = [System.Text.Encoding]::UTF8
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

$presetStem = if ($Preset.EndsWith(".yaml", [System.StringComparison]::OrdinalIgnoreCase)) { $Preset.Substring(0, $Preset.Length - 5) } else { $Preset }
if ($presetStem -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]*$') {
    [Console]::Error.WriteLine("Invalid preset name: $Preset")
    exit 1
}

$presetPath = Join-Path $RepoRoot "home\dot_config\colors\palettes\$presetStem.yaml"
if (-not (Test-Path -LiteralPath $presetPath)) {
    $localPresetPath = Join-Path $effectiveHome ".config\colors\palettes\$presetStem.yaml"
    if (Test-Path -LiteralPath $localPresetPath) {
        $presetPath = $localPresetPath
    } else {
        [Console]::Error.WriteLine("Preset not found: $presetStem ($presetPath)")
        exit 1
    }
}

function Invoke-Native {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$Arguments = @()
    )
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $lines = & $Exe @Arguments 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    $text = (@($lines) | ForEach-Object { "$_" }) -join "`n"
    return @{
        ExitCode = $code
        Output   = $text
        Lines    = @($lines | ForEach-Object { "$_" })
    }
}

function Invoke-NativeSeparate {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$Arguments = @()
    )
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Exe
    $psi.Arguments = (($Arguments | ForEach-Object {
        if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ }
    }) -join ' ')
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true

    $proc = [System.Diagnostics.Process]::Start($psi)
    try {
        $errTask = $proc.StandardError.ReadToEndAsync()
        $stdout = $proc.StandardOutput.ReadToEnd()
        $proc.WaitForExit()
        $stderr = $errTask.GetAwaiter().GetResult()
        $stdoutLines = @()
        if ($stdout) {
            $stdoutLines = @($stdout -replace "`r`n", "`n" -split "`n" | Where-Object { $_ -ne "" })
        }
        return @{
            ExitCode    = $proc.ExitCode
            Stdout      = $stdout
            Stderr      = $stderr
            StdoutLines = $stdoutLines
        }
    } finally {
        $proc.Dispose()
    }
}

function Test-IsElevated {
    try {
        $id = [Security.Principal.WindowsIdentity]::GetCurrent()
        $pr = [Security.Principal.WindowsPrincipal]::new($id)
        return $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    } catch {
        return $false
    }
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

function Resolve-WallpaperEngineExe([string]$explicitExe) {
    if ($explicitExe) { return $explicitExe }
    foreach ($lib in (Find-SteamLibraries)) {
        $cand = Join-Path $lib "steamapps\common\wallpaper_engine\wallpaper64.exe"
        if (Test-Path -LiteralPath $cand) { return $cand }
        $cand32 = Join-Path $lib "steamapps\common\wallpaper_engine\wallpaper32.exe"
        if (Test-Path -LiteralPath $cand32) { return $cand32 }
    }
    return "C:\Program Files (x86)\Steam\steamapps\common\wallpaper_engine\wallpaper64.exe"
}

function Resolve-WorkshopDir([string]$explicitDir) {
    if ($explicitDir) { return $explicitDir }
    foreach ($lib in (Find-SteamLibraries)) {
        $cand = Join-Path $lib "steamapps\workshop\content\431960"
        if (Test-Path -LiteralPath $cand) { return $cand }
    }
    return "C:\Program Files (x86)\Steam\steamapps\workshop\content\431960"
}

function Resolve-WallpaperTarget([string]$rawTarget, [string]$workshopRoot) {
    $t = $rawTarget.Trim() -replace '/', '\'
    if ($t -match '^\d+$') {
        return (Join-Path (Join-Path $workshopRoot $t) "project.json")
    }
    if ((Test-Path -LiteralPath $t -PathType Container) -and (Test-Path -LiteralPath (Join-Path $t "project.json"))) {
        return (Join-Path $t "project.json")
    }
    return $t
}

function Get-EffectiveWallpaperConfig([string]$repo, [string]$presetFile, [string]$overridesFile) {
    $pyCode = @"
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
import palette_lib as pl
ov = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else None
meta = pl.load_preset_metadata(sys.argv[2], local_overrides_path=ov)
print(json.dumps(meta["wallpaper"], ensure_ascii=True))
"@
    $res = Invoke-Native -Exe "python" -Arguments @("-c", $pyCode, $repo, $presetFile, $overridesFile)
    if ($res.ExitCode -ne 0 -or -not $res.Output.Trim()) {
        Write-Output "WARN: Could not read wallpaper metadata for ${presetFile}: $($res.Output)"
        return $null
    }
    try {
        return ($res.Output.Trim() | ConvertFrom-Json)
    } catch {
        Write-Output "WARN: Failed to parse wallpaper metadata JSON: $($_.Exception.Message)"
        return $null
    }
}

function Invoke-WallpaperEngineDispatch {
    param(
        $WpConfig,
        [string]$ExplicitWeExe,
        [string]$ExplicitWsDir,
        [switch]$IsDryRun
    )
    if (-not $WpConfig) { return }
    $hasMonitors = $false
    $monProps = @()
    if ($WpConfig.monitors) {
        $monProps = @($WpConfig.monitors.PSObject.Properties)
        $hasMonitors = $monProps.Count -gt 0
    }
    $hasBinding = ($WpConfig.profile -or $WpConfig.playlist -or $hasMonitors -or $WpConfig.file)
    if (-not $hasBinding) { return }

    $weExe = Resolve-WallpaperEngineExe $ExplicitWeExe
    $wsDir = Resolve-WorkshopDir $ExplicitWsDir
    if (-not (Test-Path -LiteralPath $weExe)) {
        Write-Output "WARN: Wallpaper Engine executable not found at $weExe; skipping wallpaper switch."
        return
    }

    $weCalls = New-Object System.Collections.Generic.List[object]
    if ($WpConfig.profile) {
        $weCalls.Add(@("-control", "openProfile", "-profile", [string]$WpConfig.profile))
    } elseif ($WpConfig.playlist) {
        $weCalls.Add(@("-control", "openPlaylist", "-playlist", [string]$WpConfig.playlist))
    } elseif ($hasMonitors) {
        foreach ($prop in $monProps) {
            $resolved = Resolve-WallpaperTarget ([string]$prop.Value) $wsDir
            if (-not (Test-Path -LiteralPath $resolved)) {
                Write-Output "WARN: Wallpaper target not found for monitor $($prop.Name): $resolved"
                continue
            }
            $weCalls.Add(@("-control", "openWallpaper", "-file", $resolved, "-monitor", [string]$prop.Name))
        }
    } elseif ($WpConfig.file) {
        $resolved = Resolve-WallpaperTarget ([string]$WpConfig.file) $wsDir
        if (-not (Test-Path -LiteralPath $resolved)) {
            Write-Output "WARN: Wallpaper target not found: $resolved"
        } else {
            $weCalls.Add(@("-control", "openWallpaper", "-file", $resolved))
        }
    }

    $weDir = Split-Path -Parent $weExe
    if (-not $IsDryRun -and $weCalls.Count -gt 0) {
        # Ensure Wallpaper Engine daemon is running cleanly before sending -control IPC
        if (@(Get-Process -Name "wallpaper64", "wallpaper32" -ErrorAction SilentlyContinue).Count -eq 0) {
            try {
                Start-Process -FilePath $weExe -WorkingDirectory $weDir -WindowStyle Hidden
                Start-Sleep -Milliseconds 1000
            } catch {
            }
        }
    }
    foreach ($callArgs in $weCalls) {
        $formatted = ($callArgs | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }) -join " "
        if ($IsDryRun) {
            Write-Output "DRY-RUN WALLPAPER: `"$weExe`" $formatted"
        } else {
            # Use Start-Process (ShellExecuteEx, no inherited stdout/stderr pipe handles) so
            # launching wallpaper64.exe never holds switch_palette.ps1 pipes open.
            try {
                Start-Process -FilePath $weExe -ArgumentList $formatted -WorkingDirectory $weDir -WindowStyle Hidden
                if ($weCalls.Count -gt 1) {
                    Start-Sleep -Milliseconds 120
                }
            } catch {
                Write-Output "WARN: Wallpaper Engine command failed: $($_.Exception.Message)"
            }
        }
    }
}

$syncScript = Join-Path $RepoRoot "scripts\sync_palette.py"
$runtimeSyncDir = Join-Path $effectiveLocalApp "chezmoi-theme-sync"
$isSandbox = [bool]$HomeDir
$defaultRepo = Join-Path $effectiveHome ".local\share\chezmoi"
$isLiveRepo = $false
if (-not $isSandbox -and (Test-Path -LiteralPath $defaultRepo)) {
    try {
        $normRepo = [System.IO.Path]::GetFullPath($RepoRoot).TrimEnd('\')
        $normDef = [System.IO.Path]::GetFullPath($defaultRepo).TrimEnd('\')
        $isLiveRepo = $normRepo.Equals($normDef, [System.StringComparison]::OrdinalIgnoreCase)
    } catch {
        $isLiveRepo = $false
    }
}
$runtimeHashesFile = Join-Path $runtimeSyncDir "runtime-hashes.json"
$useFastLivePath = (-not $DryRun) -and $isLiveRepo -and (Test-Path -LiteralPath $runtimeHashesFile) -and (Test-Path -LiteralPath $syncScript)
$transitionExe = Join-Path $effectiveHome ".glzr\wallpaper-transition\glazewm-wallpaper-transition.exe"
$wantTransition = (-not $DryRun) -and (-not $isSandbox) -and (-not $NoTransition) -and (Test-Path -LiteralPath $transitionExe)
$useAsyncBackgroundPhase = $useFastLivePath -and $wantTransition -and (-not $SkipWallpaper)

$mutex = New-Object System.Threading.Mutex($false, "Local\GlazeWMPaletteSwitch_ApplyLock")
$hasLock = $false
$transitionStarted = $false
$transitionSignaled = $false
$readyEv = $null
$revealEv = $null

function Signal-TransitionReveal {
    if (-not $script:transitionStarted -or $script:transitionSignaled) { return }
    $script:transitionSignaled = $true
    if ($null -ne $script:revealEv) {
        try {
            [void]$script:revealEv.Set()
            return
        } catch {
        }
    }
    try {
        $ev = [System.Threading.EventWaitHandle]::OpenExisting("Local\GlazeWMWallpaperTransition_Reveal")
        try { [void]$ev.Set() } finally { $ev.Dispose() }
        return
    } catch {
    }
    if ($transitionExe -and (Test-Path -LiteralPath $transitionExe)) {
        try {
            Start-Process -FilePath $transitionExe -ArgumentList @("--signal-reveal") -WindowStyle Hidden
        } catch {
        }
    }
}

try {
    try {
        $hasLock = $mutex.WaitOne(15000)
    } catch [System.Threading.AbandonedMutexException] {
        $hasLock = $true
    }
    if (-not $hasLock) {
        [Console]::Error.WriteLine("Another palette switch is currently in progress.")
        exit 1
    }

    $targetAccentRose = ""
    $preloadedWp = $null
    $wallpaperDispatchedEarly = $false

    # Step 2: Safe-mode pre-flight drift check
    if ($useFastLivePath) {
        # Ultra-fast single-process Python pre-flight (~40-150ms vs 1.7s chezmoi status + re-render)
        $prepArgs = @($syncScript, "--root", $RepoRoot, "--prepare-switch", $presetStem, "--overrides", $LocalWallpapersPath)
        if ($Variant) { $prepArgs += @("--variant", $Variant) }
        if ($Force) { $prepArgs += "--skip-drift" }
        $prepRes = Invoke-NativeSeparate -Exe "python" -Arguments $prepArgs
        if ($prepRes.ExitCode -ne 0) {
            $pErr = if ($prepRes.Stderr.Trim()) { $prepRes.Stderr.Trim() } else { $prepRes.Stdout.Trim() }
            [Console]::Error.WriteLine("sync_palette.py --prepare-switch failed: $pErr")
            exit 1
        }
        $prepObj = $prepRes.Stdout.Trim() | ConvertFrom-Json
        $conflicts = @($prepObj.conflicts)
        if (-not $Force -and $conflicts.Count -gt 0) {
            $sample = ($conflicts | Select-Object -First 5) -join ", "
            $extra = if ($conflicts.Count -gt 5) { " (+$($conflicts.Count - 5) more)" } else { "" }
            [Console]::Error.WriteLine("Conflito local no `$HOME (rode 'chezmoi diff' ou use -Force): $sample$extra")
            exit 2
        }
        if ($prepObj.accent_rose) { $targetAccentRose = [string]$prepObj.accent_rose }
        if ($prepObj.wallpaper) { $preloadedWp = $prepObj.wallpaper }
    } elseif (-not $Force) {
        if ($DryRun) {
            Write-Output "DRY-RUN PREFLIGHT: chezmoi status --exclude scripts"
        }
        $chezmoiCmd = Get-Command chezmoi -ErrorAction SilentlyContinue
        if (-not $chezmoiCmd) {
            [Console]::Error.WriteLine("chezmoi not found on PATH.")
            exit 1
        }
        $statusRes = Invoke-NativeSeparate -Exe $chezmoiCmd.Source -Arguments @("status", "--exclude", "scripts")
        if ($statusRes.ExitCode -ne 0) {
            $errDetail = if ($statusRes.Stderr.Trim()) { $statusRes.Stderr.Trim() } else { $statusRes.Stdout.Trim() }
            [Console]::Error.WriteLine("chezmoi status failed: $errDetail")
            exit 1
        }
        $drifted = New-Object System.Collections.Generic.List[string]
        foreach ($line in $statusRes.StdoutLines) {
            if ($line.Length -ge 3 -and $line[0] -ne ' ') {
                $drifted.Add($line.Substring(2).Trim())
            }
        }
        if ($drifted.Count -gt 0 -and (Test-Path -LiteralPath $syncScript)) {
            $filterArgs = @($syncScript, "--root", $RepoRoot)
            if ($HomeDir) {
                $filterArgs += @("--home", $HomeDir)
            }
            $filterArgs += @("--filter-palette-drift") + $drifted.ToArray()
            $filterRes = Invoke-NativeSeparate -Exe "python" -Arguments $filterArgs
            if ($filterRes.ExitCode -ne 0) {
                $fErr = if ($filterRes.Stderr.Trim()) { $filterRes.Stderr.Trim() } else { $filterRes.Stdout.Trim() }
                [Console]::Error.WriteLine("sync_palette.py --filter-palette-drift failed: $fErr")
                exit 1
            }
            $filtered = New-Object System.Collections.Generic.List[string]
            foreach ($p in $filterRes.StdoutLines) {
                if ($p.Trim()) { $filtered.Add($p.Trim()) }
            }
            $drifted = $filtered
        }
        if ($drifted.Count -gt 0) {
            $sample = ($drifted | Select-Object -First 5) -join ", "
            $extra = if ($drifted.Count -gt 5) { " (+$($drifted.Count - 5) more)" } else { "" }
            [Console]::Error.WriteLine("Conflito local no `$HOME (rode 'chezmoi diff' ou use -Force): $sample$extra")
            exit 2
        }
    }

    # Step 2.5: Freeze ALL monitors with Hyprland GPU circular-reveal overlay BEFORE mutating any config file
    if ($wantTransition) {
        try {
            $readyEv = New-Object System.Threading.EventWaitHandle($false, [System.Threading.EventResetMode]::ManualReset, "Local\GlazeWMWallpaperTransition_Ready")
            $revealEv = New-Object System.Threading.EventWaitHandle($false, [System.Threading.EventResetMode]::ManualReset, "Local\GlazeWMWallpaperTransition_Reveal")
            [void]$readyEv.Reset()
            [void]$revealEv.Reset()

            $trArgs = @("--mode", "screen-reveal", "--duration", "540", "--hold-timeout", "6000", "--feather", "56")
            if ($OriginXY) {
                $trArgs += @("--origin-xy", $OriginXY)
            } else {
                $trArgs += @("--origin", "center")
            }
            if ($targetAccentRose) {
                $trArgs += @("--accent", $targetAccentRose)
            }
            Start-Process -FilePath $transitionExe -ArgumentList $trArgs -WindowStyle Hidden
            $transitionStarted = $true
            # Wait deterministically until BOTH monitors are captured and committed on GPU
            [void]$readyEv.WaitOne(1500)
        } catch {
        }
    }

    # Early Wallpaper Engine dispatch (runs in parallel with sync_palette.py under the frozen GPU overlay!)
    if (-not $DryRun -and -not $SkipWallpaper -and $preloadedWp) {
        Invoke-WallpaperEngineDispatch -WpConfig $preloadedWp -ExplicitWeExe $WallpaperEngineExe -ExplicitWsDir $WorkshopDir
        $wallpaperDispatchedEarly = $true
    }

    # Step 3: Out-of-git runtime palette apply (single-pass composed with corners.local.json; zero repo writes)
    $syncArgs = @($syncScript, "--root", $RepoRoot)
    if ($HomeDir) {
        $syncArgs += @("--home", $HomeDir)
    }
    $syncArgs += @("--set", $presetStem)
    if ($Variant) {
        $syncArgs += @("--variant", $Variant)
    }
    $syncArgs += @("--apply-runtime")
    if ($useAsyncBackgroundPhase) {
        # Skip blocking `bat cache --build` (590ms); rebuilt in detached Phase 2
        $syncArgs += "--files-only"
    }
    $variantFlag = if ($Variant) { " --variant $Variant" } else { "" }
    if ($DryRun) {
        Write-Output "DRY-RUN SYNC: python `"$syncScript`" --root `"$RepoRoot`" --set $presetStem$variantFlag --apply-runtime"
    } else {
        $syncRes = Invoke-Native -Exe "python" -Arguments $syncArgs
        if ($syncRes.ExitCode -ne 0) {
            [Console]::Error.WriteLine("sync_palette.py failed:`n$($syncRes.Output)")
            exit 1
        }
    }

    # Step 5: tacky-borders IPC reload
    $tbExe = Join-Path $effectiveHome ".glzr\tacky-borders\tacky-borders.exe"
    if ($DryRun) {
        Write-Output "DRY-RUN RELOAD: tacky-borders.exe reload"
    } elseif (-not $isSandbox -and (Test-Path -LiteralPath $tbExe) -and (Get-Process -Name "tacky-borders" -ErrorAction SilentlyContinue)) {
        if ($useAsyncBackgroundPhase) {
            try { Start-Process -FilePath $tbExe -ArgumentList @("reload") -WindowStyle Hidden } catch {}
        } else {
            $tbRes = Invoke-Native -Exe $tbExe -Arguments @("reload")
            if ($tbRes.ExitCode -ne 0) {
                Write-Output "WARN: tacky-borders reload failed: $($tbRes.Output)"
            }
        }
    }

    # Step 6: GlazeWM IPC reload-config (never kill/restart GlazeWM)
    if ($DryRun) {
        Write-Output "DRY-RUN RELOAD: glazewm command wm-reload-config"
    } elseif (-not $isSandbox -and (Get-Process -Name "glazewm" -ErrorAction SilentlyContinue)) {
        $glazeCmd = Get-Command glazewm -ErrorAction SilentlyContinue
        if ($glazeCmd) {
            if ($useAsyncBackgroundPhase) {
                try { Start-Process -FilePath $glazeCmd.Source -ArgumentList @("command", "wm-reload-config") -WindowStyle Hidden } catch {}
            } else {
                $gRes = Invoke-Native -Exe $glazeCmd.Source -Arguments @("command", "wm-reload-config")
                if ($gRes.ExitCode -ne 0) {
                    Write-Output "WARN: glazewm wm-reload-config failed: $($gRes.Output)"
                }
            }
        }
    }

    # Step 7: glazewm-window-animations surgical restart (skip when hosted inside glazewm-daemon which hot-reloads config.json)
    $winAnimExe = Join-Path $effectiveHome ".glzr\window-animations\glazewm-window-animations.exe"
    if ($DryRun) {
        Write-Output "DRY-RUN RELOAD: glazewm-window-animations --stop && start"
    } elseif (-not $isSandbox -and (Test-Path -LiteralPath $winAnimExe) -and -not (Get-Process -Name "glazewm-daemon" -ErrorAction SilentlyContinue)) {
        $winAnimRunning = [bool](Get-Process -Name "glazewm-window-animations" -ErrorAction SilentlyContinue)
        $glazeRunning = [bool](Get-Process -Name "glazewm" -ErrorAction SilentlyContinue)
        if ($winAnimRunning -or $glazeRunning) {
            try {
                if ($winAnimRunning) {
                    $null = Invoke-Native -Exe $winAnimExe -Arguments @("--stop")
                    $waited = 0
                    while ($waited -lt 1000 -and (Get-Process -Name "glazewm-window-animations" -ErrorAction SilentlyContinue)) {
                        Start-Sleep -Milliseconds 50
                        $waited += 50
                    }
                    if (Get-Process -Name "glazewm-window-animations" -ErrorAction SilentlyContinue) {
                        Stop-Process -Name "glazewm-window-animations" -Force -ErrorAction SilentlyContinue
                    }
                    Start-Sleep -Milliseconds 150
                }
                Start-Process -FilePath $winAnimExe -WindowStyle Hidden
            } catch {
                Write-Output "WARN: window-animations restart failed: $($_.Exception.Message)"
            }
        }
    }

    # Fast CopyQ reload before reveal when interactive
    if ($useAsyncBackgroundPhase) {
        if (-not (Test-IsElevated) -and (Get-Process -Name "copyq" -ErrorAction SilentlyContinue)) {
            try {
                $scoopRoot = if ($env:SCOOP) { $env:SCOOP } else { Join-Path $effectiveHome "scoop" }
                $copyqExe = Join-Path $scoopRoot "apps\copyq\current\copyq.exe"
                $copyqIni = Join-Path $effectiveHome ".config\copyq\rose-pine-nebula.ini"
                if ((Test-Path -LiteralPath $copyqExe) -and (Test-Path -LiteralPath $copyqIni)) {
                    Start-Process -FilePath $copyqExe -ArgumentList @("eval", "loadTheme(arguments[1])", "--", $copyqIni) -WindowStyle Hidden
                }
            } catch {}
        }

        # Allow WezTerm, YASB, Antigravity CLI, and Wallpaper Engine to finish painting the new frame behind the frozen overlay
        Start-Sleep -Milliseconds 260

        # Atomic Hyprland GPU circular reveal across ALL monitors!
        Signal-TransitionReveal

        # Phase 2 (Detached background post-reveal): Windows Theme, Windhawk (with native pre-launched auto-approver), Flow Launcher, CopyQ geom, bat cache
        $postScript = Join-Path $runtimeSyncDir "post-switch-phase2.ps1"
        $wtScript = Join-Path $RepoRoot "extras\windows-themes\apply-windows-theme.ps1"
        $wtCfg = Join-Path $runtimeSyncDir "windows-theme.runtime.json"
        $wtTheme = Join-Path $runtimeSyncDir "Custom.runtime.theme"
        $whScript = Join-Path $RepoRoot "extras\windhawk\apply-windhawk-theme.ps1"
        $whCfg = Join-Path $runtimeSyncDir "windhawk-theme.runtime.json"
        $flowExe = Join-Path $effectiveHome "scoop\apps\flow-launcher\current\Flow.Launcher.exe"
        $geomExe = Join-Path $effectiveLocalApp "copyq-nebula\copyq-geom.exe"

        $bgLines = New-Object System.Collections.Generic.List[string]
        $bgLines.Add('$ErrorActionPreference = "Continue"')
        $bgLines.Add('$m = New-Object System.Threading.Mutex($false, "Local\GlazeWMPaletteSwitch_Phase2Lock")')
        $bgLines.Add('$got = $false; try { $got = $m.WaitOne(15000) } catch [System.Threading.AbandonedMutexException] { $got = $true }')
        $bgLines.Add('try {')
        $bgLines.Add('  if (-not $got) { exit 0 }')
        if (-not $SkipWindowsTheme -and (Test-Path -LiteralPath $wtScript) -and (Test-Path -LiteralPath $wtCfg)) {
            $ub = if ($UseBaseVisualStyle) { " -UseBaseVisualStyle" } else { "" }
            $bgLines.Add("  & `"$wtScript`" -ConfigPath `"$wtCfg`" -ThemePath `"$wtTheme`" -RepoRoot `"$RepoRoot`"$ub *>&1 | Out-Null")
        }
        if (-not $SkipWindhawkTheme -and (Test-Path -LiteralPath $whScript) -and (Test-Path -LiteralPath $whCfg)) {
            $na = if ($NoAutoApproveWindhawkPrompts) { " -NoAutoApprovePrompts" } else { "" }
            $bgLines.Add("  & `"$whScript`" -ConfigPath `"$whCfg`"$na *>&1 | Out-Null")
        }
        if (-not $SkipFlowRestart -and (Test-Path -LiteralPath $flowExe)) {
            $bgLines.Add('  if (Get-Process -Name "Flow.Launcher" -ErrorAction SilentlyContinue) {')
            $bgLines.Add('    Stop-Process -Name "Flow.Launcher" -Force -ErrorAction SilentlyContinue')
            $bgLines.Add('    Start-Sleep -Milliseconds 180')
            $bgLines.Add("    Start-Process -FilePath `"$flowExe`" -WindowStyle Minimized")
            $bgLines.Add('  }')
        }
        if (Test-Path -LiteralPath $geomExe) {
            $bgLines.Add("  if (Get-Process -Name 'copyq' -ErrorAction SilentlyContinue) { & `"$geomExe`" 640 460 *>&1 | Out-Null }")
        }
        $bgLines.Add("  `$bat = Get-Command bat -ErrorAction SilentlyContinue; if (`$bat) { `$env:BAT_CONFIG_DIR = `"$effectiveHome\.config\bat`"; & `$bat.Source cache --build *>&1 | Out-Null }")
        $bgLines.Add('} finally { if ($got) { try { $m.ReleaseMutex() } catch {} }; $m.Dispose() }')

        try {
            New-Item -ItemType Directory -Force -Path $runtimeSyncDir | Out-Null
            Set-Content -LiteralPath $postScript -Value ($bgLines -join "`r`n") -Encoding UTF8
            $psExe = (Get-Command pwsh.exe -ErrorAction SilentlyContinue).Source
            if (-not $psExe) { $psExe = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source }
            if (-not $psExe) { $psExe = "powershell.exe" }
            Start-Process -FilePath $psExe -ArgumentList @("-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", "`"$postScript`"") -WindowStyle Hidden
        } catch {
            Write-Output "WARN: Phase 2 background sync dispatch failed: $($_.Exception.Message)"
        }

        Write-Output "OK: switched palette to $presetStem"
        exit 0
    }

    # --- Synchronous path (DryRun, Sandbox, -NoTransition, -SkipWallpaper, or custom RepoRoot tests) ---

    # Step 8: Flow Launcher background restart (reloads XAML theme without stealing focus)
    if (-not $SkipFlowRestart) {
        $flowExe = Join-Path $effectiveHome "scoop\apps\flow-launcher\current\Flow.Launcher.exe"
        if ($DryRun) {
            Write-Output "DRY-RUN RELOAD: Flow.Launcher restart"
        } elseif (-not $isSandbox -and (Test-Path -LiteralPath $flowExe) -and (Get-Process -Name "Flow.Launcher" -ErrorAction SilentlyContinue)) {
            try {
                Stop-Process -Name "Flow.Launcher" -Force -ErrorAction SilentlyContinue
                Start-Sleep -Milliseconds 200
                Start-Process -FilePath $flowExe -WindowStyle Minimized
            } catch {
                Write-Output "WARN: Flow.Launcher restart failed: $($_.Exception.Message)"
            }
        }
    }

    # Step 8a: CopyQ live theme + DWM border reload (non-elevated only)
    if ($DryRun) {
        Write-Output "DRY-RUN RELOAD: CopyQ loadTheme + copyq-geom"
    } elseif (-not $isSandbox -and -not (Test-IsElevated) -and (Get-Process -Name "copyq" -ErrorAction SilentlyContinue)) {
        try {
            $scoopRoot = if ($env:SCOOP) { $env:SCOOP } else { Join-Path $effectiveHome "scoop" }
            $copyqExe = Join-Path $scoopRoot "apps\copyq\current\copyq.exe"
            $copyqIni = Join-Path $effectiveHome ".config\copyq\rose-pine-nebula.ini"
            if ((Test-Path -LiteralPath $copyqExe) -and (Test-Path -LiteralPath $copyqIni)) {
                $null = Invoke-Native -Exe $copyqExe -Arguments @("eval", "loadTheme(arguments[1])", "--", $copyqIni)
            }
            $geomExe = Join-Path $effectiveLocalApp "copyq-nebula\copyq-geom.exe"
            if (Test-Path -LiteralPath $geomExe) {
                $null = Invoke-Native -Exe $geomExe -Arguments @("640", "460")
            }
        } catch {
            Write-Output "WARN: CopyQ reload failed: $($_.Exception.Message)"
        }
    }

    # Step 8b: Native Windows theme sync (Accent, Dark/Light, Transparency, Win32 colors, silent .msstyles, Bibata cursor)
    if (-not $SkipWindowsTheme) {
        $wtScript = Join-Path $RepoRoot "extras\windows-themes\apply-windows-theme.ps1"
        $wtRuntimeCfg = Join-Path $runtimeSyncDir "windows-theme.runtime.json"
        $wtRuntimeTheme = Join-Path $runtimeSyncDir "Custom.runtime.theme"
        $wtCfg = if (Test-Path -LiteralPath $wtRuntimeCfg) { $wtRuntimeCfg } else { Join-Path $RepoRoot "extras\windows-themes\windows-theme.json" }
        $wtTheme = if (Test-Path -LiteralPath $wtRuntimeTheme) { $wtRuntimeTheme } else { Join-Path $RepoRoot "extras\windows-themes\Custom.theme" }
        if ($DryRun) {
            Write-Output "DRY-RUN WINTHEME: apply-windows-theme.ps1"
        } elseif (-not (Test-Path -LiteralPath $wtScript)) {
            Write-Output "WARN: Windows theme applier not found: $wtScript"
        } elseif (-not (Test-Path -LiteralPath $wtCfg)) {
            Write-Output "WARN: Windows theme config not found: $wtCfg"
        } else {
            try {
                $global:LASTEXITCODE = 0
                $wtArgs = @{
                    ConfigPath = $wtCfg
                    ThemePath  = $wtTheme
                    RepoRoot   = $RepoRoot
                }
                if ($UseBaseVisualStyle) {
                    $wtArgs["UseBaseVisualStyle"] = $true
                }
                $wtRecords = & $wtScript @wtArgs *>&1
                $wtCode = if ($null -eq $LASTEXITCODE) { 0 } else { [int]$LASTEXITCODE }
                foreach ($rec in @($wtRecords)) {
                    if ($rec -is [System.Management.Automation.ErrorRecord]) {
                        Write-Output "WARN: Windows theme error: $($rec.Exception.Message)"
                    } elseif ($rec -is [System.Management.Automation.WarningRecord]) {
                        Write-Output "WARN: $($rec.Message)"
                    } else {
                        $s = "$rec"
                        if ($s -like "WARN:*") { Write-Output $s }
                    }
                }
                if ($wtCode -ne 0) {
                    Write-Output "WARN: apply-windows-theme.ps1 exited with code $wtCode (re-run: & `"$wtScript`")"
                }
            } catch {
                Write-Output "WARN: Windows theme apply failed: $($_.Exception.Message) (re-run: & `"$wtScript`")"
            }
        }
    }

    # Step 8c: Windhawk WinUI 3 / XAML + DWM tint + Icon Redirect sync (zero-UAC)
    if (-not $SkipWindhawkTheme) {
        $whScript = Join-Path $RepoRoot "extras\windhawk\apply-windhawk-theme.ps1"
        $whRuntimeCfg = Join-Path $runtimeSyncDir "windhawk-theme.runtime.json"
        $whCfg = if (Test-Path -LiteralPath $whRuntimeCfg) { $whRuntimeCfg } else { Join-Path $RepoRoot "extras\windhawk\windhawk-theme.json" }
        if ($DryRun) {
            Write-Output "DRY-RUN WINDHAWK: apply-windhawk-theme.ps1"
        } elseif (-not (Test-Path -LiteralPath $whScript)) {
            Write-Output "WARN: Windhawk theme applier not found: $whScript"
        } elseif (-not (Test-Path -LiteralPath $whCfg)) {
            Write-Output "WARN: Windhawk theme config not found: $whCfg"
        } else {
            try {
                $global:LASTEXITCODE = 0
                $whArgs = @{ ConfigPath = $whCfg }
                if ($NoAutoApproveWindhawkPrompts) {
                    $whArgs["NoAutoApprovePrompts"] = $true
                }
                $whRecords = & $whScript @whArgs *>&1
                $whCode = if ($null -eq $LASTEXITCODE) { 0 } else { [int]$LASTEXITCODE }
                foreach ($rec in @($whRecords)) {
                    if ($rec -is [System.Management.Automation.ErrorRecord]) {
                        Write-Output "WARN: Windhawk theme error: $($rec.Exception.Message)"
                    } elseif ($rec -is [System.Management.Automation.WarningRecord]) {
                        Write-Output "WARN: $($rec.Message)"
                    } else {
                        $s = "$rec"
                        if ($s -like "WARN:*") { Write-Output $s }
                    }
                }
                if ($whCode -ne 0) {
                    Write-Output "WARN: apply-windhawk-theme.ps1 exited with code $whCode (re-run: & `"$whScript`")"
                }
            } catch {
                Write-Output "WARN: Windhawk theme apply failed: $($_.Exception.Message) (re-run: & `"$whScript`")"
            }
        }
    }

    # Step 9: Wallpaper Engine CLI dispatch
    if (-not $SkipWallpaper -and -not $wallpaperDispatchedEarly) {
        $wp = if ($preloadedWp) { $preloadedWp } else { Get-EffectiveWallpaperConfig -repo $RepoRoot -presetFile $presetPath -overridesFile $LocalWallpapersPath }
        $hasMonitors = $false
        $monProps = @()
        if ($wp -and $wp.monitors) {
            $monProps = @($wp.monitors.PSObject.Properties)
            $hasMonitors = $monProps.Count -gt 0
        }
        $hasBinding = ($wp -and ($wp.profile -or $wp.playlist -or $hasMonitors -or $wp.file))
        if ($hasBinding) {
            $weExe = Resolve-WallpaperEngineExe $WallpaperEngineExe
            $wsDir = Resolve-WorkshopDir $WorkshopDir
            if (-not (Test-Path -LiteralPath $weExe)) {
                Write-Output "WARN: Wallpaper Engine executable not found at $weExe; skipping wallpaper switch."
            } else {
                $weCalls = New-Object System.Collections.Generic.List[object]
                if ($wp.profile) {
                    $weCalls.Add(@("-control", "openProfile", "-profile", [string]$wp.profile))
                } elseif ($wp.playlist) {
                    $weCalls.Add(@("-control", "openPlaylist", "-playlist", [string]$wp.playlist))
                } elseif ($hasMonitors) {
                    foreach ($prop in $monProps) {
                        $resolved = Resolve-WallpaperTarget ([string]$prop.Value) $wsDir
                        if (-not (Test-Path -LiteralPath $resolved)) {
                            Write-Output "WARN: Wallpaper target not found for monitor $($prop.Name): $resolved"
                            continue
                        }
                        $weCalls.Add(@("-control", "openWallpaper", "-file", $resolved, "-monitor", [string]$prop.Name))
                    }
                } elseif ($wp.file) {
                    $resolved = Resolve-WallpaperTarget ([string]$wp.file) $wsDir
                    if (-not (Test-Path -LiteralPath $resolved)) {
                        Write-Output "WARN: Wallpaper target not found: $resolved"
                    } else {
                        $weCalls.Add(@("-control", "openWallpaper", "-file", $resolved))
                    }
                }
                $weDir = Split-Path -Parent $weExe
                if (-not $DryRun -and $weCalls.Count -gt 0 -and @(Get-Process -Name "wallpaper64", "wallpaper32" -ErrorAction SilentlyContinue).Count -eq 0) {
                    try {
                        Start-Process -FilePath $weExe -WorkingDirectory $weDir -WindowStyle Hidden
                        Start-Sleep -Milliseconds 1000
                    } catch {
                    }
                }
                foreach ($callArgs in $weCalls) {
                    $formatted = ($callArgs | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }) -join " "
                    if ($DryRun) {
                        Write-Output "DRY-RUN WALLPAPER: `"$weExe`" $formatted"
                    } else {
                        try {
                            Start-Process -FilePath $weExe -ArgumentList $formatted -WorkingDirectory $weDir -WindowStyle Hidden
                            if ($weCalls.Count -gt 1) { Start-Sleep -Milliseconds 120 }
                        } catch {
                            Write-Output "WARN: Wallpaper Engine command failed: $($_.Exception.Message)"
                        }
                    }
                }
            }
        }
    }

    Signal-TransitionReveal

    Write-Output "OK: switched palette to $presetStem"
    exit 0
} finally {
    Signal-TransitionReveal
    if ($null -ne $readyEv) { try { $readyEv.Dispose() } catch {} }
    if ($null -ne $revealEv) { try { $revealEv.Dispose() } catch {} }
    if ($hasLock) {
        try { $mutex.ReleaseMutex() } catch {}
    }
    $mutex.Dispose()
}
