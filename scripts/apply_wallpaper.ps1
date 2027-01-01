#Requires -Version 5.1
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
& "$PSScriptRoot\desktop\apply-wallpaper.ps1" @PSBoundParameters
exit $LASTEXITCODE
