#Requires -Version 5.1
param(
    [switch]$Init,
    [switch]$Run,
    [switch]$Status,
    [string]$Restore = "",
    [string]$Target = "",
    [string]$Repo = "",
    [string]$Password = "",
    [switch]$IncludeAgeKey,
    [switch]$InstallSchedule,
    [switch]$UninstallSchedule,
    [string]$ConfigPath = "",
    [string]$HomeDir = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\security\backup-dots.ps1" @PSBoundParameters
exit $LASTEXITCODE
