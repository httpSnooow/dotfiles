#Requires -Version 5.1
param(
    [switch]$Deep,
    [switch]$Json,
    [string]$StatusPath = ""
)

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\maintenance\dots-doctor.ps1" @PSBoundParameters
exit $LASTEXITCODE
