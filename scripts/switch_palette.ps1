#Requires -Version 5.1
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
& "$PSScriptRoot\palette\switch-palette.ps1" @PSBoundParameters
exit $LASTEXITCODE
