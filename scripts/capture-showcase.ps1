#Requires -Version 5.1
<#
.SYNOPSIS
    Captures clean, consistent showcase screenshots into assets/screenshots/.
.DESCRIPTION
    Supports capturing individual showcase shots or an interactive guided sequence
    for the dotfiles README (desktop, terminal, tiling, browser, editor, switcher, light).
    Uses .NET System.Drawing (DPI-aware) with optional ImageMagick optimization if `magick` is on PATH.
.EXAMPLE
    # Capture a single shot after a 3-second countdown:
    & ".\scripts\capture-showcase.ps1" -Shot desktop
    # Capture immediately without countdown:
    & ".\scripts\capture-showcase.ps1" -Shot tiling -Immediate
    # Guided capture of the full showcase set:
    & ".\scripts\capture-showcase.ps1" -Shot all
#>
param(
    [ValidateSet("desktop", "terminal", "tiling", "browser", "editor", "switcher", "light", "all")]
    [string]$Shot = "desktop",
    [int]$MonitorIndex = 0,
    [int]$DelaySeconds = 3,
    [string]$OutputDir = "",
    [switch]$Immediate,
    [switch]$Optimize,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
if (-not $OutputDir) {
    $OutputDir = Join-Path $RepoRoot "assets\screenshots"
}

$ShotSpecs = [ordered]@{
    desktop  = "Clean desktop (empty workspace showing YASB bar + wallpaper)"
    terminal = "WezTerm frosted Acrylic with Starship prompt + fastfetch"
    tiling   = "GlazeWM tiling layout (3-4 windows + tacky-borders active gradient)"
    browser  = "Zen Browser with Nebula CSS + offline Startpage or DevTools"
    editor   = "Antigravity IDE / VS Code or Neovim with custom.css + smear-cursor"
    switcher = "Palette Switcher modal (Alt+Shift+T) showing Dark/Light & Corner toggles"
    light    = "Light variant (Ctrl+L dawn synthesis or Paper Minimal + Post-it terminal)"
}

$targets = if ($Shot -eq "all") { @($ShotSpecs.Keys) } else { @($Shot) }

if ($DryRun) {
    foreach ($name in $targets) {
        $outFile = Join-Path $OutputDir "$name.png"
        Write-Output "DRY-RUN CAPTURE: $name -> $outFile ($($ShotSpecs[$name]))"
    }
    exit 0
}

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class ShowcaseDpi {
    [DllImport("user32.dll")]
    public static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll")]
    public static extern bool SetProcessDPIAware();
    public static void Enable() {
        try {
            if (!SetProcessDpiAwarenessContext(new IntPtr(-4))) SetProcessDPIAware();
        } catch {
            try { SetProcessDPIAware(); } catch {}
        }
    }
}
"@
[ShowcaseDpi]::Enable()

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

foreach ($name in $targets) {
    $outFile = Join-Path $OutputDir "$name.png"
    Write-Output ""
    Write-Output "=== Shot: $name ($($bounds.Width)x$($bounds.Height)) ==="
    Write-Output "Scene: $($ShotSpecs[$name])"

    if ($Shot -eq "all" -and -not $Immediate) {
        Read-Host "Prepare the scene above and press Enter to start countdown"
    }

    if (-not $Immediate -and $DelaySeconds -gt 0) {
        for ($s = $DelaySeconds; $s -ge 1; $s--) {
            Write-Output "Capturing in $s..."
            Start-Sleep -Seconds 1
        }
    }

    $bmp = New-Object System.Drawing.Bitmap($bounds.Width, $bounds.Height)
    try {
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        try {
            $g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
        } finally {
            $g.Dispose()
        }
        $bmp.Save($outFile, [System.Drawing.Imaging.ImageFormat]::Png)
    } finally {
        $bmp.Dispose()
    }

    if ($Optimize -and $magick) {
        & $magick.Source $outFile -strip -define png:compression-level=9 $outFile
    }

    $sizeKb = [math]::Round((Get-Item -LiteralPath $outFile).Length / 1KB, 1)
    Write-Output "OK: Saved $outFile ($sizeKb KB)"
}

exit 0
