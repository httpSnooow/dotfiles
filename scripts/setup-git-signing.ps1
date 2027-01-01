#Requires -Version 5.1
param(
    [string]$Email = "",
    [string]$KeyPath = (Join-Path $env:USERPROFILE ".ssh\id_ed25519"),
    [switch]$ForceConfig
)

$ErrorActionPreference = "Stop"
& "$PSScriptRoot\security\setup-git-signing.ps1" @PSBoundParameters
