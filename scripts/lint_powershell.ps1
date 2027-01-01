#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$RepoRoot = (Split-Path -Parent $PSScriptRoot),
    [version]$AnalyzerVersion
)

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\verification\lint-powershell.ps1" @PSBoundParameters
exit $LASTEXITCODE
