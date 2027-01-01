#Requires -Version 5.1
param(
    [string[]]$Components = 'full',
    [ValidateSet('personal', 'work')]
    [string]$ProfileName = 'personal'
)

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\bootstrap\resolve-components.ps1" @PSBoundParameters
