#Requires -Version 5.1
<#
.SYNOPSIS
    Backup 3-2-1 cifrado e deduplicado com restic para arquivos vivos fora do Git (0 MB RAM em idle).

.DESCRIPTION
    Protege seus arquivos locais que NÃO vão para o repositório Git:
      - ~/Documents/scratchpad.md
      - ~/.config/colors/*.local.json (paleta ativa, cantos, wallpapers, nightlight, circadian)
      - ~/.glzr/flow/scenes.json
      - ~/.ssh/config
      - Pastas extras opcionais configuradas em ~/.config/backup/restic.local.json

    Uso:
      dots-backup -Init -Repo "D:\Backups\dotfiles-restic"
      dots-backup -Run
      dots-backup -Status
      dots-backup -Restore latest -Target "C:\Temp\restore"
      dots-backup -InstallSchedule     # tarefa semanal opcional (domingo 20:00)
      dots-backup -UninstallSchedule
#>
param(
    [switch]$Init,
    [switch]$Run,
    [switch]$Status,
    [string]$Restore = "",
    [string]$Target = "",
    [string]$Repo = "",
    [string]$Password = "",
    [switch]$IncludeAgeKey,
    [switch]$InstallSchedule,
    [switch]$UninstallSchedule,
    [string]$ConfigPath = "",
    [string]$HomeDir = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$effectiveHome = if ($HomeDir) { $HomeDir } else { $env:USERPROFILE }
if (-not $ConfigPath) {
    $ConfigPath = Join-Path $effectiveHome ".config\backup\restic.local.json"
}
$taskName = "DotfilesResticBackup"

function Protect-UserOnlyAcl([string]$path) {
    try {
        $user = "$env:USERDOMAIN\$env:USERNAME"
        & icacls $path /inheritance:r /grant:r "${user}:(F)" 2>&1 | Out-Null
    } catch {
    }
}

function New-RandomPassword {
    $bytes = New-Object byte[] 24
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return [Convert]::ToBase64String($bytes)
}

function Get-BackupPaths([object]$cfg) {
    $candidates = New-Object System.Collections.Generic.List[string]
    $defaults = @(
        (Join-Path $effectiveHome "Documents\scratchpad.md"),
        (Join-Path $effectiveHome ".config\colors\palette.local.json"),
        (Join-Path $effectiveHome ".config\colors\corners.local.json"),
        (Join-Path $effectiveHome ".config\colors\wallpapers.local.json"),
        (Join-Path $effectiveHome ".config\colors\nightlight.local.json"),
        (Join-Path $effectiveHome ".config\colors\circadian.local.json"),
        (Join-Path $effectiveHome ".glzr\flow\scenes.json"),
        (Join-Path $effectiveHome ".ssh\config")
    )
    foreach ($d in $defaults) {
        if (Test-Path -LiteralPath $d) { $candidates.Add($d) }
    }
    if ($cfg -and $cfg.include_age_key) {
        $ak = Join-Path $effectiveHome ".config\sops\age\keys.txt"
        if (Test-Path -LiteralPath $ak) { $candidates.Add($ak) }
    }
    if ($cfg -and $cfg.extra_paths) {
        foreach ($ep in @($cfg.extra_paths)) {
            $expanded = [Environment]::ExpandEnvironmentVariables([string]$ep)
            if ($expanded -and (Test-Path -LiteralPath $expanded) -and -not $candidates.Contains($expanded)) {
                $candidates.Add($expanded)
            }
        }
    }
    return @($candidates)
}

function Load-Config {
    if (-not (Test-Path -LiteralPath $ConfigPath)) { return $null }
    return (Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json)
}

function Invoke-Restic([object]$cfg, [string[]]$ResticArgs) {
    $resticCmd = Get-Command restic -ErrorAction SilentlyContinue
    if (-not $resticCmd) {
        [Console]::Error.WriteLine("restic não encontrado no PATH. Rode: scoop install main/restic")
        exit 1
    }
    $prevRepo = $env:RESTIC_REPOSITORY
    $prevPass = $env:RESTIC_PASSWORD
    try {
        $env:RESTIC_REPOSITORY = [string]$cfg.repository
        $env:RESTIC_PASSWORD = [string]$cfg.password
        & $resticCmd.Source @ResticArgs
        return $LASTEXITCODE
    } finally {
        if ($null -eq $prevRepo) { Remove-Item Env:RESTIC_REPOSITORY -ErrorAction SilentlyContinue } else { $env:RESTIC_REPOSITORY = $prevRepo }
        if ($null -eq $prevPass) { Remove-Item Env:RESTIC_PASSWORD -ErrorAction SilentlyContinue } else { $env:RESTIC_PASSWORD = $prevPass }
    }
}

if ($InstallSchedule) {
    $scriptPath = Join-Path (Split-Path -Parent $PSScriptRoot) "backup_dots.ps1"
    $cmd = "pwsh.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$scriptPath`" -Run"
    if ($DryRun) {
        Write-Output "DRY-RUN: Criaria Scheduled Task '$taskName' semanal (Domingo 20:00) -> $cmd"
        exit 0
    }
    & schtasks.exe /Create /F /SC WEEKLY /D SUN /ST 20:00 /TN $taskName /TR $cmd | Out-Null
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Output "OK: Tarefa semanal '$taskName' agendada (Domingo 20:00)."
    exit 0
}

if ($UninstallSchedule) {
    if ($DryRun) {
        Write-Output "DRY-RUN: Removeria Scheduled Task '$taskName'"
        exit 0
    }
    & schtasks.exe /Delete /F /TN $taskName 2>&1 | Out-Null
    Write-Output "OK: Tarefa '$taskName' removida."
    exit 0
}

if ($Init) {
    $targetRepo = if ($Repo) { $Repo } else { Join-Path $effectiveHome "Backups\dotfiles-restic" }
    $pass = if ($Password) { $Password } else { New-RandomPassword }
    if ($DryRun) {
        Write-Output "DRY-RUN: Inicializaria repositório restic cifrado em $targetRepo e salvaria config em $ConfigPath"
        exit 0
    }
    $cfgDir = Split-Path -Parent $ConfigPath
    if ($cfgDir -and -not (Test-Path -LiteralPath $cfgDir)) {
        New-Item -ItemType Directory -Force -Path $cfgDir | Out-Null
    }
    $cfgObj = [ordered]@{
        repository      = $targetRepo
        password        = $pass
        include_age_key = [bool]$IncludeAgeKey
        extra_paths     = @()
        keep_daily      = 7
        keep_weekly     = 4
        keep_monthly    = 6
    }
    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($ConfigPath, ($cfgObj | ConvertTo-Json -Depth 4), $utf8NoBom)
    Protect-UserOnlyAcl $ConfigPath

    if (-not (Test-Path -LiteralPath (Join-Path $targetRepo "config"))) {
        $code = Invoke-Restic $cfgObj @("init")
        if ($code -ne 0) { exit $code }
    }
    Write-Output "OK: Repositório restic cifrado pronto em $targetRepo"
    Write-Output "Config local (ACL restrita a $env:USERNAME): $ConfigPath"
    Write-Output "DICA: Para regra 3-2-1 real, aponte -Repo para um HD externo, OneDrive/rclone ou Backblaze B2."
    exit 0
}

$cfg = Load-Config
if (-not $cfg) {
    Write-Output "Backup restic ainda não inicializado ($ConfigPath ausente)."
    Write-Output "Para começar: dots-backup -Init -Repo `"D:\Backups\dotfiles-restic`""
    exit 0
}

if ($Restore) {
    if (-not $Target) {
        [Console]::Error.WriteLine("Informe -Target <pasta_destino> para restaurar o snapshot '$Restore'.")
        exit 1
    }
    if ($DryRun) {
        Write-Output "DRY-RUN: restic restore $Restore --target `"$Target`""
        exit 0
    }
    New-Item -ItemType Directory -Force -Path $Target | Out-Null
    $code = Invoke-Restic $cfg @("restore", $Restore, "--target", $Target)
    if ($code -eq 0) { Write-Output "OK: Snapshot '$Restore' restaurado em $Target" }
    exit $code
}

if ($Run) {
    $paths = Get-BackupPaths $cfg
    if ($paths.Count -eq 0) {
        Write-Output "WARN: Nenhum arquivo local elegível encontrado para backup."
        exit 0
    }
    if ($DryRun) {
        Write-Output "DRY-RUN: Faria backup de $($paths.Count) item(ns) para $($cfg.repository):"
        $paths | ForEach-Object { Write-Output "  - $_" }
        exit 0
    }
    $bArgs = @("backup", "--tag", "dotfiles-local") + $paths
    $code = Invoke-Restic $cfg $bArgs
    if ($code -ne 0) { exit $code }

    $kd = if ($cfg.keep_daily)   { [string]$cfg.keep_daily }   else { "7" }
    $kw = if ($cfg.keep_weekly)  { [string]$cfg.keep_weekly }  else { "4" }
    $km = if ($cfg.keep_monthly) { [string]$cfg.keep_monthly } else { "6" }
    $fCode = Invoke-Restic $cfg @("forget", "--prune", "--keep-daily", $kd, "--keep-weekly", $kw, "--keep-monthly", $km)
    if ($fCode -ne 0) { exit $fCode }
    Write-Output "OK: Snapshot cifrado criado e retenção GFS (${kd}d/${kw}w/${km}m) aplicada."
    exit 0
}

# Default / -Status
Write-Output "Repository : $($cfg.repository)"
Write-Output "Config     : $ConfigPath"
$pathsNow = Get-BackupPaths $cfg
Write-Output "Targets    : $($pathsNow.Count) arquivo(s) local(is)"
$taskCheck = & schtasks.exe /Query /TN $taskName 2>$null
Write-Output "Schedule   : $(if ($LASTEXITCODE -eq 0) { 'ATIVO (semanal)' } else { 'manual (rode dots-backup -InstallSchedule para agendar)' })"
if (-not $DryRun) {
    $null = Invoke-Restic $cfg @("snapshots", "--compact")
}
exit 0
