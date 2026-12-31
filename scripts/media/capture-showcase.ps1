#Requires -Version 5.1
<#
.SYNOPSIS
    Captures clean, consistent showcase screenshots into assets/screenshots/.
.DESCRIPTION
    Supports two modes:
      - Guided (default): prompts you to arrange each scene, counts down, and captures PNGs.
      - AutoStage (-AutoStage): automatically orchestrates each scene on an empty GlazeWM
        workspace (never touching your open workspaces/windows), captures DPI-aware PNGs,
        closes only temporary showcase windows, and restores your original workspace and palette.
.EXAMPLE
    # Fully automatic staging + capture of all 7 showcase scenes:
    & ".\scripts\media\capture-showcase.ps1" -Shot all -AutoStage -Optimize

    # Auto-stage a single scene:
    & ".\scripts\media\capture-showcase.ps1" -Shot tiling -AutoStage

    # Preview staging plan without opening/closing any windows:
    & ".\scripts\media\capture-showcase.ps1" -Shot all -AutoStage -DryRun

    # Guided manual mode:
    & ".\scripts\media\capture-showcase.ps1" -Shot all -Optimize
#>
param(
    [ValidateSet("desktop", "terminal", "tiling", "browser", "editor", "switcher", "light", "overview", "control-center", "explorer", "core", "all")]
    [string]$Shot = "desktop",
    [int]$MonitorIndex = 0,
    [int]$DelaySeconds = 3,
    [string]$OutputDir = "",
    [string]$StageWorkspace = "",
    [ValidateSet("dawn", "paper-minimal")]
    [string]$LightMode = "dawn",
    [ValidateSet("webp", "png")]
    [string]$Format = "webp",
    [switch]$AutoStage,
    [switch]$SkipLightSwitch,
    [switch]$Immediate,
    [switch]$Optimize,
    [switch]$RefreshAssets,
    [switch]$CopyPath,
    [switch]$NoAudio,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not $OutputDir) {
    $OutputDir = Join-Path $RepoRoot "assets\screenshots"
}

$ShotSpecs = [ordered]@{
    desktop          = "Clean desktop (empty workspace showing YASB bar + wallpaper)"
    terminal         = "WezTerm frosted Acrylic with Starship prompt + fastfetch"
    tiling           = "GlazeWM tiling layout (WezTerm fastfetch + btop + yazi + cava audio visualizer + tacky-borders)"
    browser          = "Zen Browser with Nebula CSS + offline Startpage"
    editor           = "Neovim read-only inside WezTerm (palette.lua + lualine)"
    switcher         = "Palette Switcher modal (Alt+Shift+T) showing ^L Dark/Light & ^B Corner toggles"
    light            = "Light variant (Ctrl+L dawn synthesis or Paper Minimal + terminal)"
    overview         = "Fullscreen Workspace Overview (Alt+W hyprexpo 5x2 grid with live previews)"
    "control-center" = "Flow Control Center modal (quick toggles, media, brightness & audio)"
    explorer         = "Frosted Acrylic Windows Explorer styled via Windhawk & Nilesoft Shell"
}

$CoreShots = @("desktop", "terminal", "tiling", "browser", "editor", "switcher", "light")
$targets = switch ($Shot) {
    "all"  { @($ShotSpecs.Keys) }
    "core" { $CoreShots }
    default { @($Shot) }
}

function Get-GlazeWorkspaces {
    $glaze = Get-Command glazewm -ErrorAction SilentlyContinue
    if (-not $glaze) { return @() }
    try {
        $raw = & $glaze.Source query workspaces 2>$null
        $parsed = ($raw -join "`n") | ConvertFrom-Json
        if ($parsed -and $parsed.data -and $parsed.data.workspaces) {
            return @($parsed.data.workspaces)
        }
    } catch {
    }
    return @()
}

function Resolve-StageWorkspace {
    param([string]$Requested, [int]$MonIdx)
    if ($Requested) { return $Requested }
    $candidates = if ($MonIdx -eq 0) { @("5", "4", "3", "2") } else { @("9", "8", "7") }
    $active = Get-GlazeWorkspaces
    $occupied = @{}
    foreach ($ws in $active) {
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
    $preset = "gruvbox-dark"
    $variant = "dark"
    if (Test-Path -LiteralPath $statePath) {
        try {
            $d = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($d.preset) { $preset = [string]$d.preset }
            if ($d.variant) { $variant = [string]$d.variant }
        } catch {
        }
    }
    return @{ Preset = $preset; Variant = $variant }
}

function Find-WezTermExe {
    $cmd = Get-Command wezterm-gui -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $cand = Join-Path $env:LOCALAPPDATA "Programs\WezTerm\wezterm-gui.exe"
    if (Test-Path -LiteralPath $cand) { return $cand }
    return "wezterm-gui.exe"
}

function Find-ZenExe {
    foreach ($p in @(
        "C:\Program Files\Zen Browser\zen.exe",
        (Join-Path $env:LOCALAPPDATA "Programs\Zen Browser\zen.exe")
    )) {
        if (Test-Path -LiteralPath $p) { return $p }
    }
    $cmd = Get-Command zen -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

$resolvedStageWs = Resolve-StageWorkspace -Requested $StageWorkspace -MonIdx $MonitorIndex

if ($DryRun) {
    if ($AutoStage) {
        $palState = Get-ActiveLocalPaletteState
        Write-Output "DRY-RUN AUTOSTAGE: monitor=$MonitorIndex stage_workspace=$resolvedStageWs light_mode=$LightMode active_palette=$($palState.Preset)($($palState.Variant))"
    }
    foreach ($name in $targets) {
        $outFile = Join-Path $OutputDir "$name.$Format"
        $stageNote = ""
        if ($AutoStage) {
            switch ($name) {
                "desktop"  { $stageNote = " [stage: focus ws $resolvedStageWs]" }
                "terminal" { $stageNote = " [stage: wezterm-gui -> fastfetch]" }
                "tiling"   { $stageNote = " [stage: 4x wezterm-gui -> btop + fastfetch + yazi + cava (with ambient audio)]" }
                "browser"  { $stageNote = " [stage: zen --new-window startpage/index.html]" }
                "editor"   { $stageNote = " [stage: wezterm-gui -> nvim -R scripts/palette_targets.py]" }
                "switcher" { $stageNote = " [stage: wezterm-gui + glazewm-palette-switcher --auto-close-ms 3500]" }
                "light"    { $stageNote = if ($SkipLightSwitch) { " [stage: skipped switch]" } else { " [stage: switch_palette ($LightMode) + wezterm fastfetch -> restore]" } }
                "overview" { $stageNote = " [stage: glazewm-workspace-overview-send.exe toggle -> capture -> toggle]" }
                "control-center" { $stageNote = " [stage: glazewm-control-center --auto-close-ms 3200]" }
                "explorer" { $stageNote = " [stage: explorer.exe $RepoRoot]" }
            }
        }
        Write-Output "DRY-RUN CAPTURE: $name -> $outFile ($($ShotSpecs[$name]))$stageNote"
    }
    if ($RefreshAssets) {
        Write-Output "DRY-RUN REFRESH-ASSETS: python scripts/generate_assets.py"
    }
    if ($AutoStage) {
        Write-Output "DRY-RUN CLEANUP: close temporary showcase windows and restore original workspace & palette"
    }
    exit 0
}

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
public static class ShowcaseWin32 {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);
    private const uint WM_CLOSE = 0x0010;

    public static void EnableDpi() {
        try {
            if (!SetProcessDpiAwarenessContext(new IntPtr(-4))) SetProcessDPIAware();
        } catch {
            try { SetProcessDPIAware(); } catch {}
        }
    }

    public static HashSet<long> SnapshotVisibleWindowsByPids(HashSet<uint> pids) {
        var set = new HashSet<long>();
        EnumWindows((h, l) => {
            if (IsWindowVisible(h)) {
                uint p; GetWindowThreadProcessId(h, out p);
                if (pids.Contains(p)) set.Add(h.ToInt64());
            }
            return true;
        }, IntPtr.Zero);
        return set;
    }

    public static void CloseWindowHandle(long hwndVal) {
        if (hwndVal != 0) PostMessageW(new IntPtr(hwndVal), WM_CLOSE, IntPtr.Zero, IntPtr.Zero);
    }
}
"@
[ShowcaseWin32]::EnableDpi()

$screens = [System.Windows.Forms.Screen]::AllScreens
if ($MonitorIndex -lt 0 -or $MonitorIndex -ge $screens.Length) {
    throw "MonitorIndex $MonitorIndex out of range (detected $($screens.Length) monitor(s))."
}
$screen = $screens[$MonitorIndex]
$bounds = $screen.Bounds

if (-not (Test-Path -LiteralPath $OutputDir)) {
    New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
}

$magick = Get-Command magick -ErrorAction SilentlyContinue
$glazeCmd = Get-Command glazewm -ErrorAction SilentlyContinue
$wezExe = Find-WezTermExe
$zenExe = Find-ZenExe
$switcherExe = Join-Path $env:USERPROFILE ".glzr\palette-switcher\glazewm-palette-switcher.exe"
$overviewSendExe = Join-Path $env:USERPROFILE ".glzr\workspace-overview\glazewm-workspace-overview-send.exe"
$controlCenterExe = Join-Path $env:USERPROFILE ".glzr\control-center\glazewm-control-center.exe"
$switchScript = Join-Path $RepoRoot "scripts\switch_palette.ps1"
$audioGenScript = Join-Path $PSScriptRoot "generate_showcase_audio.py"
$cavaConfigPath = Join-Path $env:USERPROFILE ".config\cava\config"
$cavaCmd = Get-Command cava -ErrorAction SilentlyContinue
$ffplayCmd = Get-Command ffplay -ErrorAction SilentlyContinue

function Start-ShowcaseAudio([string]$WavPath) {
    if ($NoAudio -or -not $ffplayCmd -or -not (Test-Path -LiteralPath $audioGenScript)) { return $null }
    & python $audioGenScript --out $WavPath --duration 12 --volume 0.30 | Out-Null
    if (-not (Test-Path -LiteralPath $WavPath)) { return $null }
    return Start-Process -FilePath $ffplayCmd.Source -ArgumentList @(
        "-nodisp", "-loglevel", "quiet", "-loop", "0", "-volume", "65", $WavPath
    ) -WindowStyle Hidden -PassThru
}

function Save-MonitorScreenshot([string]$OutPath) {
    $tmpPng = if ($Format -eq "webp") { "$OutPath.tmp.png" } else { $OutPath }
    $bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
    try {
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        try {
            $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
        } finally {
            $g.Dispose()
        }
        $bmp.Save($tmpPng, [System.Drawing.Imaging.ImageFormat]::Png)
    } finally {
        $bmp.Dispose()
    }
    if ($Format -eq "webp") {
        if ($magick) {
            & $magick.Source $tmpPng -strip -quality 86 $OutPath
        } else {
            & python -c "from PIL import Image; Image.open(r'$tmpPng').save(r'$OutPath', 'WEBP', quality=86, method=6)"
        }
        Remove-Item -LiteralPath $tmpPng -Force -ErrorAction SilentlyContinue
    } elseif ($Optimize -and $magick) {
        & $magick.Source $OutPath -strip -define png:compression-level=9 $OutPath
    }
    $sizeKb = [math]::Round((Get-Item -LiteralPath $OutPath).Length / 1KB, 1)
    Write-Output "OK: Saved $OutPath ($sizeKb KB)"
}

function Focus-GlazeWorkspace([string]$WsName) {
    if (-not ($glazeCmd -and $WsName)) { return }
    for ($attempt = 0; $attempt -lt 3; $attempt++) {
        & $glazeCmd.Source command focus --workspace $WsName 2>&1 | Out-Null
        Start-Sleep -Milliseconds 350
        if ((Get-FocusedWorkspaceName) -eq $WsName) { return }
    }
}

function Start-TempWezTerm([string[]]$CmdArgs, [string[]]$WezConfigArgs = @()) {
    $allArgs = @() + $WezConfigArgs + @("start", "--always-new-process", "--cwd", $RepoRoot, "--") + $CmdArgs
    return Start-Process -FilePath $wezExe -ArgumentList $allArgs -PassThru
}

function Close-TempProcesses([System.Collections.Generic.List[object]]$Procs, [System.Collections.Generic.List[long]]$ExtraHwnds) {
    foreach ($h in $ExtraHwnds) {
        try { [ShowcaseWin32]::CloseWindowHandle($h) } catch {}
    }
    $ExtraHwnds.Clear()
    foreach ($p in $Procs) {
        if ($null -eq $p) { continue }
        try {
            if (-not $p.HasExited) {
                $null = $p.CloseMainWindow()
            }
        } catch {}
    }
    Start-Sleep -Milliseconds 350
    foreach ($p in $Procs) {
        if ($null -eq $p) { continue }
        try {
            if (-not $p.HasExited) {
                Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
            }
        } catch {}
    }
    $Procs.Clear()
}

$origWorkspace = if ($AutoStage) { Get-FocusedWorkspaceName } else { "" }
$origPalette = if ($AutoStage) { Get-ActiveLocalPaletteState } else { $null }
$paletteSwitched = $false
$tempProcs = New-Object System.Collections.Generic.List[object]
$tempHwnds = New-Object System.Collections.Generic.List[long]

try {
    foreach ($name in $targets) {
        $outFile = Join-Path $OutputDir "$name.$Format"
        Write-Output ""
        Write-Output "=== Shot: $name ($($bounds.Width)x$($bounds.Height)) ==="
        Write-Output "Scene: $($ShotSpecs[$name])"

        if ($AutoStage) {
            Focus-GlazeWorkspace $resolvedStageWs
            Start-Sleep -Milliseconds 450

            try {
                switch ($name) {
                    "desktop" {
                        Start-Sleep -Milliseconds 1200
                        Save-MonitorScreenshot $outFile
                    }
                    "terminal" {
                        $tempProcs.Add((Start-TempWezTerm @("pwsh", "-NoLogo", "-NoExit", "-Command", "Clear-Host; fastfetch")))
                        Start-Sleep -Milliseconds 1900
                        Save-MonitorScreenshot $outFile
                    }
                    "tiling" {
                        $audioWav = Join-Path $env:TEMP "dotfiles-showcase-audio.wav"
                        $audioProc = Start-ShowcaseAudio $audioWav
                        if ($audioProc) { $tempProcs.Add($audioProc) }
                        try {
                            $tempProcs.Add((Start-TempWezTerm @("btop") @("--config", "font_size=10.0")))
                            Start-Sleep -Milliseconds 1100
                            $tempProcs.Add((Start-TempWezTerm @("pwsh", "-NoLogo", "-NoExit", "-Command", "Clear-Host; fastfetch") @("--config", "font_size=10.5")))
                            Start-Sleep -Milliseconds 1100
                            $tempProcs.Add((Start-TempWezTerm @("yazi", $RepoRoot)))
                            Start-Sleep -Milliseconds 1100
                            if ($cavaCmd) {
                                if ($glazeCmd) {
                                    & $glazeCmd.Source command set-tiling-direction vertical 2>&1 | Out-Null
                                    Start-Sleep -Milliseconds 200
                                }
                                $cavaArgs = if (Test-Path -LiteralPath $cavaConfigPath) { @($cavaCmd.Source, "-p", $cavaConfigPath) } else { @($cavaCmd.Source) }
                                $tempProcs.Add((Start-TempWezTerm $cavaArgs))
                                Start-Sleep -Milliseconds 2200
                            } else {
                                Start-Sleep -Milliseconds 1600
                            }
                            Save-MonitorScreenshot $outFile
                        } finally {
                            Close-TempProcesses $tempProcs $tempHwnds
                            Remove-Item -LiteralPath $audioWav -Force -ErrorAction SilentlyContinue
                        }
                    }
                    "browser" {
                        if (-not $zenExe) {
                            Write-Warning "Zen Browser not found; skipping auto-stage for 'browser'."
                        } else {
                            $startpage = "file:///" + ((Join-Path $env:USERPROFILE ".config\zen\startpage\index.html") -replace '\\', '/')
                            $zenPidsBefore = New-Object System.Collections.Generic.HashSet[uint32]
                            foreach ($zp in (Get-Process -Name "zen" -ErrorAction SilentlyContinue)) { [void]$zenPidsBefore.Add([uint32]$zp.Id) }
                            $zenHwndsBefore = [ShowcaseWin32]::SnapshotVisibleWindowsByPids($zenPidsBefore)

                            $zpNew = Start-Process -FilePath $zenExe -ArgumentList @("--new-window", $startpage) -PassThru
                            Start-Sleep -Milliseconds 2600
                            Save-MonitorScreenshot $outFile

                            $zenPidsAfter = New-Object System.Collections.Generic.HashSet[uint32]
                            foreach ($zp in (Get-Process -Name "zen" -ErrorAction SilentlyContinue)) { [void]$zenPidsAfter.Add([uint32]$zp.Id) }
                            $zenHwndsAfter = [ShowcaseWin32]::SnapshotVisibleWindowsByPids($zenPidsAfter)
                            foreach ($h in $zenHwndsAfter) {
                                if (-not $zenHwndsBefore.Contains($h)) { $tempHwnds.Add($h) }
                            }
                            if ($zenPidsBefore.Count -eq 0 -and $zpNew) { $tempProcs.Add($zpNew) }
                        }
                    }
                    "editor" {
                        $sampleFile = Join-Path $RepoRoot "home\dot_wezterm.lua"
                        $tempProcs.Add((Start-TempWezTerm @("nvim", "-R", "+25", $sampleFile)))
                        Start-Sleep -Milliseconds 3800
                        Save-MonitorScreenshot $outFile
                    }
                    "switcher" {
                        $tempProcs.Add((Start-TempWezTerm @("pwsh", "-NoLogo", "-NoExit", "-Command", "Clear-Host; fastfetch")))
                        Start-Sleep -Milliseconds 1400
                        if (Test-Path -LiteralPath $switcherExe) {
                            $swProc = Start-Process -FilePath $switcherExe -ArgumentList @("--auto-close-ms", "3200", "--dry-run") -PassThru
                            Start-Sleep -Milliseconds 1100
                            Save-MonitorScreenshot $outFile
                            if ($swProc -and -not $swProc.HasExited) {
                                Start-Sleep -Milliseconds 400
                                $tempProcs.Add($swProc)
                            }
                        } else {
                            Write-Warning "glazewm-palette-switcher.exe not found at $switcherExe"
                        }
                    }
                    "light" {
                        try {
                            if (-not $SkipLightSwitch -and (Test-Path -LiteralPath $switchScript)) {
                                $targetPreset = if ($LightMode -eq "paper-minimal") { "paper-minimal" } else { $origPalette.Preset }
                                $targetVariant = if ($LightMode -eq "paper-minimal") { "dark" } else { "light" }
                                Write-Output "Switching temporarily to $targetPreset ($targetVariant)..."
                                & pwsh -NoProfile -ExecutionPolicy Bypass -File $switchScript -Preset $targetPreset -Variant $targetVariant -Force -SkipFlowRestart | Out-Null
                                $paletteSwitched = $true
                                Start-Sleep -Milliseconds 2600
                            }
                            # Re-resolve an empty workspace AFTER palette switch so any transient icon-cache console stays isolated
                            $lightWs = Resolve-StageWorkspace -Requested "" -MonIdx $MonitorIndex
                            Focus-GlazeWorkspace $lightWs
                            Start-Sleep -Milliseconds 500
                            $tempProcs.Add((Start-TempWezTerm @("pwsh", "-NoLogo", "-NoExit", "-Command", "Clear-Host; fastfetch")))
                            Start-Sleep -Milliseconds 2000
                            Save-MonitorScreenshot $outFile
                        } finally {
                            Close-TempProcesses $tempProcs $tempHwnds
                            if ($paletteSwitched -and $origPalette -and (Test-Path -LiteralPath $switchScript)) {
                                Write-Output "Restoring original palette immediately after 'light' shot: $($origPalette.Preset) ($($origPalette.Variant))..."
                                & pwsh -NoProfile -ExecutionPolicy Bypass -File $switchScript -Preset $origPalette.Preset -Variant $origPalette.Variant -Force -SkipFlowRestart | Out-Null
                                $paletteSwitched = $false
                                Start-Sleep -Milliseconds 3200
                            }
                        }
                    }
                    "overview" {
                        if (Test-Path -LiteralPath $overviewSendExe) {
                            & $overviewSendExe toggle 2>&1 | Out-Null
                            Start-Sleep -Milliseconds 1200
                            try {
                                Save-MonitorScreenshot $outFile
                            } finally {
                                & $overviewSendExe toggle 2>&1 | Out-Null
                                Start-Sleep -Milliseconds 350
                            }
                        } else {
                            Write-Warning "glazewm-workspace-overview-send.exe not found at $overviewSendExe"
                        }
                    }
                    "control-center" {
                        if (Test-Path -LiteralPath $controlCenterExe) {
                            $ccProc = Start-Process -FilePath $controlCenterExe -ArgumentList @("--auto-close-ms", "3200") -PassThru
                            Start-Sleep -Milliseconds 1000
                            Save-MonitorScreenshot $outFile
                            if ($ccProc -and -not $ccProc.HasExited) {
                                Start-Sleep -Milliseconds 350
                                $tempProcs.Add($ccProc)
                            }
                        } else {
                            Write-Warning "glazewm-control-center.exe not found at $controlCenterExe"
                        }
                    }
                    "explorer" {
                        $expPidsBefore = New-Object System.Collections.Generic.HashSet[uint32]
                        foreach ($ep in (Get-Process -Name "explorer" -ErrorAction SilentlyContinue)) { [void]$expPidsBefore.Add([uint32]$ep.Id) }
                        $expHwndsBefore = [ShowcaseWin32]::SnapshotVisibleWindowsByPids($expPidsBefore)

                        Start-Process -FilePath "explorer.exe" -ArgumentList @($RepoRoot) | Out-Null
                        Start-Sleep -Milliseconds 2600
                        Save-MonitorScreenshot $outFile

                        $expPidsAfter = New-Object System.Collections.Generic.HashSet[uint32]
                        foreach ($ep in (Get-Process -Name "explorer" -ErrorAction SilentlyContinue)) { [void]$expPidsAfter.Add([uint32]$ep.Id) }
                        $expHwndsAfter = [ShowcaseWin32]::SnapshotVisibleWindowsByPids($expPidsAfter)
                        foreach ($h in $expHwndsAfter) {
                            if (-not $expHwndsBefore.Contains($h)) { $tempHwnds.Add($h) }
                        }
                    }
                }
            } finally {
                Close-TempProcesses $tempProcs $tempHwnds
                Start-Sleep -Milliseconds 300
            }
        } else {
            if ($Shot -eq "all" -and -not $Immediate) {
                Read-Host "Prepare the scene above and press Enter to start countdown"
            }

            if (-not $Immediate -and $DelaySeconds -gt 0) {
                for ($s = $DelaySeconds; $s -ge 1; $s--) {
                    Write-Output "Capturing in $s..."
                    Start-Sleep -Seconds 1
                }
            }

            Save-MonitorScreenshot $outFile
        }
    }
} finally {
    Close-TempProcesses $tempProcs $tempHwnds
    if ($paletteSwitched -and $origPalette -and (Test-Path -LiteralPath $switchScript)) {
        Write-Output "Restoring original palette: $($origPalette.Preset) ($($origPalette.Variant))..."
        & pwsh -NoProfile -ExecutionPolicy Bypass -File $switchScript -Preset $origPalette.Preset -Variant $origPalette.Variant -Force -SkipFlowRestart | Out-Null
    }
    if ($AutoStage -and $origWorkspace) {
        Focus-GlazeWorkspace $origWorkspace
    }
}

if ($RefreshAssets) {
    $genScript = Join-Path $RepoRoot "scripts\generate_assets.py"
    if (Test-Path -LiteralPath $genScript) {
        Write-Output "Refreshing README SVGs & .github/assets/social-preview.png..."
        & python $genScript
    }
}

if ($CopyPath) {
    $clipTarget = if ($targets.Count -eq 1) { Join-Path $OutputDir "$($targets[0]).$Format" } else { $OutputDir }
    try {
        Set-Clipboard -Value $clipTarget
        Write-Output "Copied path to clipboard: $clipTarget"
    } catch {}
}

exit 0
