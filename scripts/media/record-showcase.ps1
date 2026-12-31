#Requires -Version 5.1
<#
.SYNOPSIS
    Records smooth, GitHub-ready showcase videos (MP4 / GIF / WebM) of the Windows 11 desktop.
.DESCRIPTION
    Uses FFmpeg (gdigrab) with DPI-aware monitor bounds to record clean desktop demos
    optimized for GitHub README drag-and-drop (H.264 yuv420p +faststart, targeting <10 MB),
    high-quality 2-pass palette GIFs, or compact VP9 WebM clips.

    Supports three presets:
      - free (default): countdown and record whatever you demonstrate (press 'q' to stop early).
      - demo (-AutoStage): hands-free choreography on an empty GlazeWM workspace showcasing
        tiling (btop + fastfetch + yazi), Palette Switcher (Alt+Shift+T), Workspace Overview
        (Alt+W), and Control Center — then closes temporary windows and restores your workspace.
      - palette-reel (-AutoStage): records live out-of-git theme switching across dark, dawn
        light, and secondary palettes, then restores your original active palette.
.EXAMPLE
    # Guided 20s GitHub MP4 recording:
    & ".\scripts\media\record-showcase.ps1" -Preset free -DurationSeconds 20

    # Hands-free automated showcase demo (MP4, copies full path to clipboard):
    & ".\scripts\media\record-showcase.ps1" -Preset demo -AutoStage -OpenFolder

    # Live palette-switching reel as 2-pass high-quality GIF:
    & ".\scripts\media\record-showcase.ps1" -Preset palette-reel -AutoStage -Format gif

    # Preview choreography & exact FFmpeg command without recording:
    & ".\scripts\media\record-showcase.ps1" -Preset demo -AutoStage -DryRun
#>
param(
    [ValidateSet("free", "demo", "palette-reel")]
    [string]$Preset = "free",
    [ValidateSet("mp4", "webp", "gif", "webm")]
    [string]$Format = "mp4",
    [int]$DurationSeconds = 20,
    [int]$Fps = 0,
    [int]$MaxWidth = 0,
    [int]$Crf = 22,
    [int]$MonitorIndex = 0,
    [int]$DelaySeconds = 3,
    [string]$OutputDir = "",
    [string]$OutputName = "",
    [string]$StageWorkspace = "",
    [string[]]$ReelPresets = @("gruvbox-dark", "tokyo-night"),
    [double]$MaxSizeMB = 9.5,
    [switch]$AutoStage,
    [switch]$IncludeCursor,
    [switch]$NoAudio,
    [switch]$NoClipboard,
    [switch]$OpenFolder,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not $OutputDir) {
    $OutputDir = Join-Path $RepoRoot "assets\recordings"
}
if ($Fps -le 0) {
    $Fps = if ($Format -eq "gif") { 15 } elseif ($Format -eq "webp") { 12 } else { 30 }
}
if ($MaxWidth -le 0) {
    $MaxWidth = if ($Format -in @("gif", "webp")) { 1280 } else { 1920 }
}
if (-not $OutputName) {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $OutputName = "showcase-$Preset-$stamp"
}
$OutputName = [System.IO.Path]::GetFileNameWithoutExtension($OutputName)
$OutPath = Join-Path $OutputDir "$OutputName.$Format"

function Get-GlazeWorkspaces {
    $glaze = Get-Command glazewm -ErrorAction SilentlyContinue
    if (-not $glaze) { return @() }
    try {
        $raw = & $glaze.Source query workspaces 2>$null
        $parsed = ($raw -join "`n") | ConvertFrom-Json
        if ($parsed -and $parsed.data -and $parsed.data.workspaces) {
            return @($parsed.data.workspaces)
        }
    } catch {}
    return @()
}

function Resolve-StageWorkspace {
    param([string]$Requested, [int]$MonIdx)
    if ($Requested) { return $Requested }
    $candidates = if ($MonIdx -eq 0) { @("5", "4", "3", "2") } else { @("9", "8", "7") }
    $occupied = @{}
    foreach ($ws in (Get-GlazeWorkspaces)) {
        if ($ws.children -and $ws.children.Count -gt 0) {
            $occupied[[string]$ws.name] = $true
        }
    }
    foreach ($c in $candidates) {
        if (-not $occupied.ContainsKey($c)) { return $c }
    }
    return $candidates[0]
}

function Get-FocusedWorkspaceName {
    foreach ($ws in (Get-GlazeWorkspaces)) {
        if ($ws.hasFocus) { return [string]$ws.name }
    }
    return ""
}

function Get-ActiveLocalPaletteState {
    $statePath = Join-Path $env:USERPROFILE ".config\colors\palette.local.json"
    $pName = "rose-pine-nebula"
    $variant = "dark"
    if (Test-Path -LiteralPath $statePath) {
        try {
            $d = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($d.preset) { $pName = [string]$d.preset }
            if ($d.variant) { $variant = [string]$d.variant }
        } catch {}
    }
    return @{ Preset = $pName; Variant = $variant }
}

function Find-WezTermExe {
    $cmd = Get-Command wezterm-gui -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $cand = Join-Path $env:LOCALAPPDATA "Programs\WezTerm\wezterm-gui.exe"
    if (Test-Path -LiteralPath $cand) { return $cand }
    return "wezterm-gui.exe"
}

function Build-CaptureArgs {
    param(
        [int]$X, [int]$Y, [int]$W, [int]$H,
        [int]$FrameRate, [int]$Seconds, [bool]$DrawMouse,
        [string]$RawOutPath
    )
    $mouseFlag = if ($DrawMouse) { "1" } else { "0" }
    return @(
        "-y",
        "-hide_banner",
        "-loglevel", "warning",
        "-f", "gdigrab",
        "-framerate", "$FrameRate",
        "-draw_mouse", $mouseFlag,
        "-offset_x", "$X",
        "-offset_y", "$Y",
        "-video_size", "${W}x${H}",
        "-t", "$Seconds",
        "-i", "desktop",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "16",
        "-pix_fmt", "yuv420p",
        $RawOutPath
    )
}

function Build-EncodeArgs {
    param([string]$InputPath, [string]$FinalPath, [string]$TargetFormat, [int]$WidthCap, [int]$QualityCrf, [int]$TargetFps, [string]$AudioPath = "")
    # Clamp width to <= WidthCap while keeping even dimensions required by yuv420p
    $scaleFilter = "scale='min($WidthCap,iw)':-2:flags=lanczos"
    $hasAudio = ($AudioPath -and (Test-Path -LiteralPath $AudioPath))
    switch ($TargetFormat) {
        "mp4" {
            if ($hasAudio) {
                return @(
                    "-y", "-hide_banner", "-loglevel", "warning",
                    "-i", $InputPath,
                    "-stream_loop", "-1", "-i", $AudioPath,
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-vf", $scaleFilter,
                    "-c:v", "libx264",
                    "-preset", "slow",
                    "-crf", "$QualityCrf",
                    "-pix_fmt", "yuv420p",
                    "-c:a", "aac",
                    "-b:a", "128k",
                    "-shortest",
                    "-movflags", "+faststart",
                    $FinalPath
                )
            }
            return @(
                "-y", "-hide_banner", "-loglevel", "warning",
                "-i", $InputPath,
                "-vf", $scaleFilter,
                "-c:v", "libx264",
                "-preset", "slow",
                "-crf", "$QualityCrf",
                "-pix_fmt", "yuv420p",
                "-movflags", "+faststart",
                "-an",
                $FinalPath
            )
        }
        "webm" {
            if ($hasAudio) {
                return @(
                    "-y", "-hide_banner", "-loglevel", "warning",
                    "-i", $InputPath,
                    "-stream_loop", "-1", "-i", $AudioPath,
                    "-map", "0:v:0", "-map", "1:a:0",
                    "-vf", $scaleFilter,
                    "-c:v", "libvpx-vp9",
                    "-b:v", "0",
                    "-crf", "$([math]::Min(40, $QualityCrf + 8))",
                    "-row-mt", "1",
                    "-pix_fmt", "yuv420p",
                    "-c:a", "libopus",
                    "-b:a", "96k",
                    "-shortest",
                    $FinalPath
                )
            }
            return @(
                "-y", "-hide_banner", "-loglevel", "warning",
                "-i", $InputPath,
                "-vf", $scaleFilter,
                "-c:v", "libvpx-vp9",
                "-b:v", "0",
                "-crf", "$([math]::Min(40, $QualityCrf + 8))",
                "-row-mt", "1",
                "-pix_fmt", "yuv420p",
                "-an",
                $FinalPath
            )
        }
        "webp" {
            return @(
                "-y", "-hide_banner", "-loglevel", "warning",
                "-i", $InputPath,
                "-vf", "fps=$TargetFps,${scaleFilter}",
                "-c:v", "libwebp_anim",
                "-lossless", "0",
                "-compression_level", "5",
                "-q:v", "72",
                "-loop", "0",
                $FinalPath
            )
        }
        "gif" {
            $gifFilter = "fps=$TargetFps,${scaleFilter},split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=3"
            return @(
                "-y", "-hide_banner", "-loglevel", "warning",
                "-i", $InputPath,
                "-lavfi", $gifFilter,
                "-loop", "0",
                $FinalPath
            )
        }
    }
}

$resolvedStageWs = Resolve-StageWorkspace -Requested $StageWorkspace -MonIdx $MonitorIndex
$effectiveDuration = if ($AutoStage -and $Preset -eq "demo" -and $DurationSeconds -lt 18) { 18 }
    elseif ($AutoStage -and $Preset -eq "palette-reel" -and $DurationSeconds -lt 22) { 22 }
    else { $DurationSeconds }

if ($DryRun) {
    $palState = Get-ActiveLocalPaletteState
    Write-Output "DRY-RUN RECORD: preset=$Preset format=$Format fps=$Fps duration=${effectiveDuration}s max_width=$MaxWidth crf=$Crf monitor=$MonitorIndex out=$OutPath"
    if ($AutoStage) {
        Write-Output "DRY-RUN AUTOSTAGE: stage_workspace=$resolvedStageWs active_palette=$($palState.Preset)($($palState.Variant))"
        if ($Preset -eq "demo") {
            Write-Output "DRY-RUN CHOREOGRAPHY: focus ws $resolvedStageWs -> 4x wezterm (btop + fastfetch + yazi + cava with ambient audio) -> palette-switcher (Alt+Shift+T) -> workspace-overview (Alt+W) -> control-center -> cleanup"
        } elseif ($Preset -eq "palette-reel") {
            $reelList = ($ReelPresets -join ", ")
            Write-Output "DRY-RUN CHOREOGRAPHY: focus ws $resolvedStageWs -> wezterm fastfetch -> dawn light -> [$reelList] -> restore $($palState.Preset)($($palState.Variant))"
        }
    }
    $sampleCapture = Build-CaptureArgs -X 0 -Y 0 -W 1920 -H 1080 -FrameRate $Fps -Seconds $effectiveDuration -DrawMouse ([bool]$IncludeCursor) -RawOutPath "$OutPath.raw.mp4"
    $sampleEncode = Build-EncodeArgs -InputPath "$OutPath.raw.mp4" -FinalPath $OutPath -TargetFormat $Format -WidthCap $MaxWidth -QualityCrf $Crf -TargetFps $Fps
    Write-Output "DRY-RUN FFMPEG-CAPTURE: ffmpeg $($sampleCapture -join ' ')"
    Write-Output "DRY-RUN FFMPEG-ENCODE: ffmpeg $($sampleEncode -join ' ')"
    exit 0
}

$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $ffmpeg) {
    throw "ffmpeg not found in PATH. Install with: winget install Gyan.FFmpeg  (or: scoop install ffmpeg)"
}

Add-Type -AssemblyName System.Windows.Forms
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class RecordWin32 {
    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    public static void EnableDpi() {
        try {
            if (!SetProcessDpiAwarenessContext(new IntPtr(-4))) SetProcessDPIAware();
        } catch {
            try { SetProcessDPIAware(); } catch {}
        }
    }
}
"@
[RecordWin32]::EnableDpi()

$screens = [System.Windows.Forms.Screen]::AllScreens
if ($MonitorIndex -lt 0 -or $MonitorIndex -ge $screens.Length) {
    throw "MonitorIndex $MonitorIndex out of range (detected $($screens.Length) monitor(s))."
}
$bounds = $screens[$MonitorIndex].Bounds
# Ensure even width/height for H.264 yuv420p
$capW = $bounds.Width - ($bounds.Width % 2)
$capH = $bounds.Height - ($bounds.Height % 2)

if (-not (Test-Path -LiteralPath $OutputDir)) {
    New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
}

$glazeCmd = Get-Command glazewm -ErrorAction SilentlyContinue
$wezExe = Find-WezTermExe
$switcherExe = Join-Path $env:USERPROFILE ".glzr\palette-switcher\glazewm-palette-switcher.exe"
$overviewSendExe = Join-Path $env:USERPROFILE ".glzr\workspace-overview\glazewm-workspace-overview-send.exe"
$controlCenterExe = Join-Path $env:USERPROFILE ".glzr\control-center\glazewm-control-center.exe"
$switchScript = Join-Path $RepoRoot "scripts\switch_palette.ps1"
$audioGenScript = Join-Path $PSScriptRoot "generate_showcase_audio.py"
$cavaConfigPath = Join-Path $env:USERPROFILE ".config\cava\config"
$cavaCmd = Get-Command cava -ErrorAction SilentlyContinue
$ffplayCmd = Get-Command ffplay -ErrorAction SilentlyContinue

function Focus-GlazeWorkspace([string]$WsName) {
    if ($glazeCmd -and $WsName) {
        & $glazeCmd.Source command focus --workspace $WsName 2>&1 | Out-Null
    }
}

function Start-TempWezTerm([string[]]$CmdArgs, [string[]]$WezConfigArgs = @()) {
    $allArgs = @() + $WezConfigArgs + @("start", "--always-new-process", "--cwd", $RepoRoot, "--") + $CmdArgs
    return Start-Process -FilePath $wezExe -ArgumentList $allArgs -PassThru
}

function Close-TempProcesses([System.Collections.Generic.List[object]]$Procs) {
    foreach ($p in $Procs) {
        if ($null -eq $p) { continue }
        try { if (-not $p.HasExited) { $null = $p.CloseMainWindow() } } catch {}
    }
    Start-Sleep -Milliseconds 350
    foreach ($p in $Procs) {
        if ($null -eq $p) { continue }
        try { if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } } catch {}
    }
    $Procs.Clear()
}

$rawPath = "$OutPath.raw.mp4"
$audioWav = Join-Path $env:TEMP "dotfiles-record-audio.wav"
$useAudio = (-not $NoAudio) -and (Test-Path -LiteralPath $audioGenScript)
$origWorkspace = if ($AutoStage) { Get-FocusedWorkspaceName } else { "" }
$origPalette = if ($AutoStage) { Get-ActiveLocalPaletteState } else { $null }
$paletteSwitched = $false
$tempProcs = New-Object System.Collections.Generic.List[object]
$ffProc = $null
$audioProc = $null

Write-Host ""
Write-Host "=== Showcase Recorder ($Preset · $Format · ${capW}x${capH} @ ${Fps}fps · ${effectiveDuration}s) ===" -ForegroundColor Cyan
Write-Host "Output: $OutPath" -ForegroundColor DarkGray

if (-not $AutoStage -and $DelaySeconds -gt 0) {
    Write-Host "Prepare your desktop. Press 'q' in the FFmpeg console anytime to stop early." -ForegroundColor Yellow
    for ($s = $DelaySeconds; $s -ge 1; $s--) {
        Write-Host "  Recording starts in $s..." -ForegroundColor DarkGray
        Start-Sleep -Seconds 1
    }
}

try {
    $captureArgs = Build-CaptureArgs -X $bounds.X -Y $bounds.Y -W $capW -H $capH -FrameRate $Fps -Seconds $effectiveDuration -DrawMouse ([bool]$IncludeCursor) -RawOutPath $rawPath

    if ($AutoStage -and $Preset -ne "free") {
        Focus-GlazeWorkspace $resolvedStageWs
        Start-Sleep -Milliseconds 500

        # Pre-generate ambient WAV BEFORE starting FFmpeg so the video has zero dead startup time
        if ($Preset -eq "demo" -and $useAudio -and $ffplayCmd) {
            & python $audioGenScript --out $audioWav --duration 12 --volume 0.30 | Out-Null
            if (Test-Path -LiteralPath $audioWav) {
                $audioProc = Start-Process -FilePath $ffplayCmd.Source -ArgumentList @(
                    "-nodisp", "-loglevel", "quiet", "-loop", "0", "-volume", "65", $audioWav
                ) -WindowStyle Hidden -PassThru
                if ($audioProc) { $tempProcs.Add($audioProc) }
            }
        }

        $ffProc = Start-Process -FilePath $ffmpeg.Source -ArgumentList $captureArgs -NoNewWindow -PassThru
        Start-Sleep -Milliseconds 600

        if ($Preset -eq "demo") {
            # Beat 1: Clean desktop (1.2s) -> Tiling 4 panes with live Cava visualizer
            Start-Sleep -Milliseconds 1100
            $tempProcs.Add((Start-TempWezTerm @("btop") @("--config", "font_size=10.0")))
            Start-Sleep -Milliseconds 850
            $tempProcs.Add((Start-TempWezTerm @("pwsh", "-NoLogo", "-NoExit", "-Command", "Clear-Host; fastfetch") @("--config", "font_size=10.5")))
            Start-Sleep -Milliseconds 850
            $tempProcs.Add((Start-TempWezTerm @("yazi", $RepoRoot)))
            Start-Sleep -Milliseconds 850
            if ($cavaCmd) {
                if ($glazeCmd) {
                    & $glazeCmd.Source command set-tiling-direction vertical 2>&1 | Out-Null
                    Start-Sleep -Milliseconds 180
                }
                $cavaArgs = if (Test-Path -LiteralPath $cavaConfigPath) { @($cavaCmd.Source, "-p", $cavaConfigPath) } else { @($cavaCmd.Source) }
                $tempProcs.Add((Start-TempWezTerm $cavaArgs))
            }
            Start-Sleep -Milliseconds 2500

            # Beat 2: Palette Switcher modal (3.4s)
            if (Test-Path -LiteralPath $switcherExe) {
                $swProc = Start-Process -FilePath $switcherExe -ArgumentList @("--auto-close-ms", "3400", "--dry-run") -PassThru
                if ($swProc) { $tempProcs.Add($swProc) }
                Start-Sleep -Milliseconds 3700
            }

            # Beat 3: Workspace Overview hyprexpo (3.0s)
            if (Test-Path -LiteralPath $overviewSendExe) {
                & $overviewSendExe toggle 2>&1 | Out-Null
                Start-Sleep -Milliseconds 2900
                & $overviewSendExe toggle 2>&1 | Out-Null
                Start-Sleep -Milliseconds 550
            }

            # Beat 4: Control Center (2.6s)
            if (Test-Path -LiteralPath $controlCenterExe) {
                $ccProc = Start-Process -FilePath $controlCenterExe -ArgumentList @("--auto-close-ms", "2600") -PassThru
                if ($ccProc) { $tempProcs.Add($ccProc) }
                Start-Sleep -Milliseconds 2800
            }
        } elseif ($Preset -eq "palette-reel") {
            $tempProcs.Add((Start-TempWezTerm @("pwsh", "-NoLogo", "-NoExit", "-Command", "Clear-Host; fastfetch")))
            Start-Sleep -Milliseconds 2400

            if (Test-Path -LiteralPath $switchScript) {
                # Dawn Light of active palette
                & pwsh -NoProfile -ExecutionPolicy Bypass -File $switchScript -Preset $origPalette.Preset -Variant light -Force -SkipFlowRestart | Out-Null
                $paletteSwitched = $true
                Start-Sleep -Milliseconds 3500

                # Secondary presets
                foreach ($rp in $ReelPresets) {
                    if ($ffProc.HasExited) { break }
                    & pwsh -NoProfile -ExecutionPolicy Bypass -File $switchScript -Preset $rp -Variant dark -Force -SkipFlowRestart | Out-Null
                    Start-Sleep -Milliseconds 3800
                }
            }
        }

        if ($ffProc -and -not $ffProc.HasExited) {
            Write-Host "Waiting for FFmpeg capture to finish..." -ForegroundColor DarkGray
            $ffProc.WaitForExit()
        }
    } else {
        Write-Host "Recording NOW (${effectiveDuration}s)... Press 'q' to finish early." -ForegroundColor Green
        & $ffmpeg.Source @captureArgs
    }

    if (-not (Test-Path -LiteralPath $rawPath)) {
        throw "Raw capture file was not created: $rawPath"
    }

    Write-Host "Encoding optimized $Format ($MaxWidth px max width)..." -ForegroundColor Cyan
    $muxAudioPath = if ($useAudio -and (Test-Path -LiteralPath $audioWav) -and ($Format -notin @("gif", "webp"))) { $audioWav } else { "" }
    $encodeArgs = Build-EncodeArgs -InputPath $rawPath -FinalPath $OutPath -TargetFormat $Format -WidthCap $MaxWidth -QualityCrf $Crf -TargetFps $Fps -AudioPath $muxAudioPath
    & $ffmpeg.Source @encodeArgs
    if ($LASTEXITCODE -ne 0) {
        throw "FFmpeg encoding failed with exit code $LASTEXITCODE"
    }

    $sizeMB = [math]::Round((Get-Item -LiteralPath $OutPath).Length / 1MB, 2)
    Write-Host "OK: Saved $OutPath ($sizeMB MB)" -ForegroundColor Green
    if ($sizeMB -gt $MaxSizeMB) {
        Write-Warning "File is $sizeMB MB (above GitHub's 10 MB drag-and-drop limit). Re-run with -MaxWidth 1280 -Crf 25 to shrink."
    } else {
        Write-Host "Ready for GitHub README! Drag & drop the file into any GitHub Issue/PR comment to get an embed URL." -ForegroundColor DarkGray
    }

    if (-not $NoClipboard) {
        try {
            Set-Clipboard -Value $OutPath
            Write-Host "Copied full Windows path to clipboard: $OutPath" -ForegroundColor DarkGray
        } catch {}
    }

    if ($OpenFolder) {
        Start-Process -FilePath "explorer.exe" -ArgumentList @("/select,`"$OutPath`"") | Out-Null
    }
} finally {
    if ($ffProc -and -not $ffProc.HasExited) {
        try { Stop-Process -Id $ffProc.Id -Force -ErrorAction SilentlyContinue } catch {}
    }
    Close-TempProcesses $tempProcs
    Remove-Item -LiteralPath $rawPath -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $audioWav -Force -ErrorAction SilentlyContinue
    if ($paletteSwitched -and $origPalette -and (Test-Path -LiteralPath $switchScript)) {
        Write-Host "Restoring original palette: $($origPalette.Preset) ($($origPalette.Variant))..." -ForegroundColor DarkGray
        & pwsh -NoProfile -ExecutionPolicy Bypass -File $switchScript -Preset $origPalette.Preset -Variant $origPalette.Variant -Force -SkipFlowRestart | Out-Null
    }
    if ($AutoStage -and $origWorkspace) {
        Focus-GlazeWorkspace $origWorkspace
    }
}

exit 0
