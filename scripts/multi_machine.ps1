#Requires -Version 5.1
param(
    [ValidateSet("Status", "EnableAtuinSync", "DisableAtuinSync", "InstallSyncthing", "InstallTailscale")]
    [string]$Action = "Status",
    [string]$HomeDir = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\maintenance\multi-machine.ps1" @PSBoundParameters
exit $LASTEXITCODE
