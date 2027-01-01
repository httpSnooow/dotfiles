#Requires -Version 5.1
param(
    [ValidateSet("Status", "Init", "Edit", "Encrypt", "Decrypt", "Run")]
    [string]$Action = "Status",
    [string]$File = "",
    [string]$OutFile = "",
    [string[]]$CommandArgs = @(),
    [string]$KeyPath = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\security\secret-tools.ps1" @PSBoundParameters
exit $LASTEXITCODE
