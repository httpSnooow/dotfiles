#Requires -Version 5.1
param(
    [ValidateSet("Apply", "Status")]
    [string]$Action = "Apply",
    [string]$RepoRoot = "",
    [string]$HomeDir = "",
    [switch]$Force,
    [Alias("v")]
    [switch]$VerboseApply,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\maintenance\dotfiles-sync.ps1" @PSBoundParameters
exit $LASTEXITCODE
