#Requires -Version 5.1
<#
.SYNOPSIS
    Compatibility entry point. See Get-Help .\scripts\media\capture-showcase.ps1 -Full.
#>
$ErrorActionPreference = "Stop"
& "$PSScriptRoot\media\capture-showcase.ps1" @args
