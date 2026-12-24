#Requires -Version 5.1
<#
.SYNOPSIS
    Remove artefatos legados e caches mortos do setup (forks antigos do GlazeWM, cache syszebar-komorebi e caches de pytest/Python).
.DESCRIPTION
    Suporta -WhatIf para pré-visualizar o espaço a ser liberado antes de apagar.
.EXAMPLE
    pwsh -File "$env:USERPROFILE\.local\share\chezmoi\scripts\cleanup-legacy-artifacts.ps1" -WhatIf
.EXAMPLE
    pwsh -File "$env:USERPROFILE\.local\share\chezmoi\scripts\cleanup-legacy-artifacts.ps1"
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param()

$ErrorActionPreference = "Stop"

$chezmoiSrc = Join-Path $env:USERPROFILE ".local\share\chezmoi"
$targets = @(
    @{
        Path = Join-Path $env:USERPROFILE ".glzr\forks"
        Desc = "Builds antigos e fontes Rust de forks do GlazeWM"
    },
    @{
        Path = Join-Path $env:APPDATA "zebar\webview-cache\syszebar-komorebi"
        Desc = "Cache WebView2 órfão do antigo pack syszebar-komorebi"
    },
    @{
        Path = Join-Path $chezmoiSrc "scripts\__pycache__"
        Desc = "Bytecode Python em scripts/"
    },
    @{
        Path = Join-Path $chezmoiSrc "extras\zen\__pycache__"
        Desc = "Bytecode Python em extras/zen/"
    },
    @{
        Path = Join-Path $chezmoiSrc ".pytest_cache"
        Desc = "Cache local do pytest no repo chezmoi"
    }
)

[int64]$totalBytes = 0
$removedCount = 0

foreach ($item in $targets) {
    $path = $item.Path
    if (-not (Test-Path -LiteralPath $path)) {
        Write-Host "[SKIP] Não encontrado: $path" -ForegroundColor DarkGray
        continue
    }

    $bytes = (Get-ChildItem -LiteralPath $path -Recurse -File -Force -ErrorAction SilentlyContinue |
        Measure-Object -Property Length -Sum).Sum
    if ($null -eq $bytes) { $bytes = 0 }
    $mb = [math]::Round($bytes / 1MB, 2)

    if ($PSCmdlet.ShouldProcess("$path ($mb MB — $($item.Desc))", "Remover diretório legado")) {
        Remove-Item -LiteralPath $path -Recurse -Force
        Write-Host "[OK] Removido ($mb MB): $path" -ForegroundColor Green
        $totalBytes += $bytes
        $removedCount++
    } else {
        $totalBytes += $bytes
    }
}

$totalMb = [math]::Round($totalBytes / 1MB, 2)
if ($WhatIfPreference) {
    Write-Host "`n[WhatIf] Total a liberar: $totalMb MB" -ForegroundColor Cyan
} else {
    Write-Host "`nConcluído! $removedCount item(ns) removidos — $totalMb MB liberados." -ForegroundColor Cyan
}
