#Requires -Version 5.1
<#
.SYNOPSIS
    Runs PSScriptAnalyzer across repository PowerShell scripts (including tools/glzr build
    scripts and rendered chezmoi lifecycle hooks) using .PSScriptAnalyzerSettings.psd1.
#>
[CmdletBinding()]
param(
    [string]$RepoRoot = (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)),
    [version]$AnalyzerVersion
)

$ErrorActionPreference = 'Stop'

$analyzer = 'PSScriptAnalyzer'
if ($AnalyzerVersion) {
    $analyzer = @{ ModuleName = 'PSScriptAnalyzer'; RequiredVersion = $AnalyzerVersion }
}

if (-not (Get-Module -ListAvailable -FullyQualifiedName $analyzer)) {
    Write-Error "PSScriptAnalyzer module is not installed. Install with: Install-Module PSScriptAnalyzer -Scope CurrentUser -Force"
    exit 1
}

Import-Module -FullyQualifiedName $analyzer -ErrorAction Stop

$settingsPath = Join-Path $RepoRoot '.PSScriptAnalyzerSettings.psd1'
$targets = @(
    (Join-Path $RepoRoot 'bootstrap.ps1')
    (Join-Path $RepoRoot 'scripts')
    (Join-Path $RepoRoot 'tools\glzr')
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

# Also lint rendered home/.chezmoiscripts/*.ps1.tmpl hooks when chezmoi is available
$renderedCount = 0
$chezmoiCmd = Get-Command chezmoi -ErrorAction SilentlyContinue
$hooksDir = Join-Path $RepoRoot 'home\.chezmoiscripts'
if ($chezmoiCmd -and (Test-Path $hooksDir)) {
    $tmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("chezmoi-pssa-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null
    try {
        $hookTmpls = Get-ChildItem -Path $hooksDir -Filter '*.ps1.tmpl' -File | Sort-Object Name
        foreach ($tmpl in $hookTmpls) {
            $raw = Get-Content -LiteralPath $tmpl.FullName -Raw -Encoding UTF8
            $rendered = $raw | & $chezmoiCmd.Source execute-template --source $RepoRoot --working-tree $RepoRoot
            if ($LASTEXITCODE -ne 0) {
                Write-Error "Failed to render chezmoi hook template $($tmpl.Name) for PSScriptAnalyzer."
                exit 1
            }
            $outName = $tmpl.Name -replace '\.tmpl$', ''
            $outFile = Join-Path $tmpDir $outName
            [System.IO.File]::WriteAllText($outFile, (($rendered -join "`n") + "`n"), [System.Text.UTF8Encoding]::new($false))
            $renderedCount++
        }
        if ($renderedCount -gt 0) {
            $hookRes = Invoke-ScriptAnalyzer -Path $tmpDir -Recurse -Settings $settingsPath
            if ($hookRes) {
                $findings += $hookRes
            }
        }
    } finally {
        Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

if ($findings.Count -gt 0) {
    $findings | Sort-Object Severity, ScriptName, Line | Format-Table Severity, RuleName, ScriptName, Line, Message -AutoSize
    Write-Error "PSScriptAnalyzer found $($findings.Count) issue(s)."
    exit 1
}

Write-Host "OK: PSScriptAnalyzer passed with 0 issues across $($targets.Count) target(s) + $renderedCount rendered hook(s)." -ForegroundColor Green
exit 0
