#Requires -Version 5.1
[CmdletBinding(SupportsShouldProcess = $true)]
param()

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\maintenance\cleanup-legacy-artifacts.ps1" @PSBoundParameters
