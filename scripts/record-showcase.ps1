#Requires -Version 5.1
<#
.SYNOPSIS
    Compatibility entry point. See Get-Help .\scripts\media\record-showcase.ps1 -Full.
#>
$ErrorActionPreference = "Stop"
& "$PSScriptRoot\media\record-showcase.ps1" @args
