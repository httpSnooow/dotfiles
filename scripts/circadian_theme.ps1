#Requires -Version 5.1
param(
    [switch]$Apply,
    [switch]$Install,
    [switch]$Uninstall,
    [switch]$Status,
    [switch]$DryRun,
    [string]$Now = "",
    [string]$HomeDir = $env:USERPROFILE,
    [string]$RepoRoot = ""
)

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\desktop\circadian-theme.ps1" @PSBoundParameters
