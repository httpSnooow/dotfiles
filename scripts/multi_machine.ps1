#Requires -Version 5.1
<#
.SYNOPSIS
    Painel e instalador opt-in de ferramentas Multi-Máquina (0 MB RAM em idle até você ativar):
      - Atuin Sync E2EE (histórico do terminal cifrado ponta a ponta)
      - Syncthing (sincronia P2P de scratchpad.md e arquivos .local.json sem nuvem)
      - Tailscale (VPN mesh zero-config para SSH entre seus dispositivos)
#>
param(
    [ValidateSet("Status", "EnableAtuinSync", "DisableAtuinSync", "InstallSyncthing", "InstallTailscale")]
    [string]$Action = "Status",
    [string]$HomeDir = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$effectiveHome = if ($HomeDir) { $HomeDir } else { $env:USERPROFILE }
$atuinCfg = Join-Path $effectiveHome ".atuin\config.toml"

switch ($Action) {
    "Status" {
        $ageKey = Join-Path $effectiveHome ".config\sops\age\keys.txt"
        $resticCfg = Join-Path $effectiveHome ".config\backup\restic.local.json"
        $hasSyncthing = [bool](Get-Command syncthing -ErrorAction SilentlyContinue)
        $hasTailscale = [bool](Get-Command tailscale -ErrorAction SilentlyContinue)
        $atuinSync = "offline (local-first)"
        if (Test-Path -LiteralPath $atuinCfg) {
            $raw = Get-Content -LiteralPath $atuinCfg -Raw -Encoding UTF8
            if ($raw -match '(?m)^\s*auto_sync\s*=\s*true') { $atuinSync = "E2EE sync ATIVO" }
        }
        Write-Output ""
        Write-Output "  Segurança, Backup & Multi-Máquina (Etapa 8)"
        Write-Output "  -------------------------------------------"
        Write-Output ("  [age/sops]   Chave pessoal : {0}" -f $(if (Test-Path -LiteralPath $ageKey) { "OK ($ageKey)" } else { "não criada (rode: secret-init)" }))
        Write-Output ("  [restic]     Backup 3-2-1  : {0}" -f $(if (Test-Path -LiteralPath $resticCfg) { "configurado ($resticCfg)" } else { "não configurado (rode: dots-backup -Init)" }))
        Write-Output ("  [Atuin]      Histórico     : {0}" -f $atuinSync)
        Write-Output ("  [Syncthing]  Sync P2P      : {0}" -f $(if ($hasSyncthing) { "instalado" } else { "opt-in (rode: dots-sync-tools -Action InstallSyncthing)" }))
        Write-Output ("  [Tailscale]  Mesh VPN/SSH  : {0}" -f $(if ($hasTailscale) { "instalado" } else { "opt-in (rode: dots-sync-tools -Action InstallTailscale)" }))
        Write-Output ""
        exit 0
    }

    "EnableAtuinSync" {
        if ($DryRun) {
            Write-Output "DRY-RUN: Ativaria auto_sync=true e records=true em $atuinCfg e guiaria 'atuin register/login'"
            exit 0
        }
        if (Test-Path -LiteralPath $atuinCfg) {
            $raw = Get-Content -LiteralPath $atuinCfg -Raw -Encoding UTF8
            $raw = $raw -replace '(?m)^auto_sync\s*=\s*false', 'auto_sync = true'
            $raw = $raw -replace '(?m)^records\s*=\s*false', 'records = true'
            $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
            [System.IO.File]::WriteAllText($atuinCfg, $raw, $utf8NoBom)
        }
        Write-Output "OK: Atuin configurado para E2EE sync local em $atuinCfg."
        Write-Output "Próximo passo:"
        Write-Output "  1) Conta nova : atuin register -u <usuario> -e <email>"
        Write-Output "  2) Já tem     : atuin login -u <usuario>"
        Write-Output "  3) Sincronizar: atuin sync"
        exit 0
    }

    "DisableAtuinSync" {
        if ($DryRun) {
            Write-Output "DRY-RUN: Desativaria auto_sync em $atuinCfg (volta ao modo offline local-first)"
            exit 0
        }
        if (Test-Path -LiteralPath $atuinCfg) {
            $raw = Get-Content -LiteralPath $atuinCfg -Raw -Encoding UTF8
            $raw = $raw -replace '(?m)^auto_sync\s*=\s*true', 'auto_sync = false'
            $raw = $raw -replace '(?m)^records\s*=\s*true', 'records = false'
            $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
            [System.IO.File]::WriteAllText($atuinCfg, $raw, $utf8NoBom)
        }
        Write-Output "OK: Atuin voltou ao modo 100% offline local-first."
        exit 0
    }

    "InstallSyncthing" {
        if ($DryRun) {
            Write-Output "DRY-RUN: scoop install extras/syncthing"
            exit 0
        }
        & scoop install extras/syncthing
        Write-Output ""
        Write-Output "DICA: Inicie com 'syncthing' (abre UI em http://127.0.0.1:8384) e compartilhe:"
        Write-Output "  - $effectiveHome\Documents\scratchpad.md"
        Write-Output "  - $effectiveHome\.config\colors (arquivos *.local.json)"
        exit $LASTEXITCODE
    }

    "InstallTailscale" {
        if ($DryRun) {
            Write-Output "DRY-RUN: winget install --id Tailscale.Tailscale --exact"
            exit 0
        }
        & winget install --id Tailscale.Tailscale --exact --accept-package-agreements --accept-source-agreements
        Write-Output ""
        Write-Output "DICA: Após logar no Tailscale, use 'tailscale status' para ver seus dispositivos MagicDNS e conecte via SSH pelo nome (ex.: ssh usuario@notebook)."
        exit $LASTEXITCODE
    }
}
