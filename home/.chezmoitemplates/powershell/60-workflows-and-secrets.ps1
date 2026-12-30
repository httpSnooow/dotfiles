# Workflows (caffeine, circadian, scene, pomo) & Secret / Backup / Multi-machine Helpers

function caffeine {
    & python "$env:USERPROFILE\.config\yasb\status_badges.py" --toggle-caffeine @args
}

function circadian {
    & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\circadian_theme.ps1" @args
}

function scene {
    param([string]$Name = "")
    $flowExe = "$env:USERPROFILE\.glzr\flow\glazewm-flow.exe"
    $scenesPath = "$env:USERPROFILE\.glzr\flow\scenes.json"
    if (-not $Name -and [System.IO.File]::Exists($scenesPath)) {
        $fzfBin = if ($script:__fzfExe) { $script:__fzfExe } else { "fzf" }
        $raw = Get-Content -LiteralPath $scenesPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $items = foreach ($p in $raw.PSObject.Properties) { "$($p.Name)`t$($p.Value.description)" }
        $pick = $items | & $fzfBin --delimiter="`t" --prompt="scene > " --highlight-line
        if (-not $pick) { return }
        $Name = ($pick -split "`t", 2)[0].Trim()
    }
    if ($Name -and [System.IO.File]::Exists($flowExe)) {
        & $flowExe scene $Name
    }
}

function pomo {
    param([string]$Action = "25")
    $flowExe = "$env:USERPROFILE\.glzr\flow\glazewm-flow.exe"
    if ($Action -eq "status") {
        & python "$env:USERPROFILE\.config\yasb\status_badges.py" --status-json
        return
    }
    if ([System.IO.File]::Exists($flowExe)) {
        & $flowExe pomo $Action
        if ($Action -in @("stop", "off", "clear")) {
            Write-Host "Pomodoro encerrado." -ForegroundColor Yellow
        } else {
            Write-Host "Pomodoro iniciado: ${Action}m (visível na YASB)." -ForegroundColor Cyan
        }
    }
}

# Etapa 8 — Segredos (age + sops), Backup 3-2-1 (restic) e Multi-Máquina opt-in (0 MB RAM em idle)
if (-not $env:SOPS_AGE_KEY_FILE) {
    $env:SOPS_AGE_KEY_FILE = "$env:USERPROFILE\.config\sops\age\keys.txt"
}
function secret-init   { & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\secret_tools.ps1" -Action Init @args }
function secret-status { & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\secret_tools.ps1" -Action Status @args }
function secret-edit   { param([Parameter(Mandatory)][string]$File) & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\secret_tools.ps1" -Action Edit -File $File }
function secret-run    { param([Parameter(Mandatory)][string]$File, [Parameter(ValueFromRemainingArguments)][string[]]$Cmd) & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\secret_tools.ps1" -Action Run -File $File -CommandArgs $Cmd }
function dots-backup   { & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\backup_dots.ps1" @args }
function dots-sync-tools { & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\multi_machine.ps1" @args }
