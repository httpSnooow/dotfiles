#Requires -Version 5.1
<#
.SYNOPSIS
    Runs PSScriptAnalyzer across repository PowerShell scripts using .PSScriptAnalyzerSettings.psd1.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Module -ListAvailable -Name PSScriptAnalyzer)) {
    Write-Error "PSScriptAnalyzer module is not installed. Install with: Install-Module PSScriptAnalyzer -Scope CurrentUser -Force"
    exit 1
}

Import-Module PSScriptAnalyzer -ErrorAction Stop

$settingsPath = Join-Path $RepoRoot '.PSScriptAnalyzerSettings.psd1'
$targets = @(
    (Join-Path $RepoRoot 'bootstrap.ps1')
    (Join-Path $RepoRoot 'scripts')
    (Join-Path $RepoRoot 'home\readonly_Documents')
    (Join-Path $RepoRoot 'home\.chezmoitemplates\powershell')
    (Join-Path $RepoRoot 'extras')
) | Where-Object { Test-Path $_ }

$findings = @()
foreach ($target in $targets) {
    $res = Invoke-ScriptAnalyzer -Path $target -Recurse -Settings $settingsPath
    if ($res) {
        $findings += $res
    }
}

if ($findings.Count -gt 0) {
    $findings | Sort-Object Severity, ScriptName, Line | Format-Table Severity, RuleName, ScriptName, Line, Message -AutoSize
    Write-Error "PSScriptAnalyzer found $($findings.Count) issue(s)."
    exit 1
}

Write-Host "OK: PSScriptAnalyzer passed with 0 issues across $($targets.Count) target(s)." -ForegroundColor Green
exit 0
