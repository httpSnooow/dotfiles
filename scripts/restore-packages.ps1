#Requires -Version 5.1
param(
    [Parameter(Mandatory)]
    [ValidateSet('personal', 'work')]
    [string]$ProfileName,
    [string[]]$Components = 'full',
    [switch]$Install
)

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\bootstrap\restore-packages.ps1" @PSBoundParameters
exit $LASTEXITCODE
