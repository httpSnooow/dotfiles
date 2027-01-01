#Requires -Version 5.1
<#
.SYNOPSIS
    Automação circadiana opcional (Dark/Light + Night Light por horário).

.DESCRIPTION
    Opt-in: não altera seu tema automaticamente a menos que você instale o
    agendamento via `circadian -Install` (ou execute `circadian -Apply`).
    Configuração local out-of-git em `~/.config/colors/circadian.local.json`:
      { "dayStart": "07:00", "nightStart": "18:30", "syncNightLight": true, "warmKelvin": 4200 }
#>
param(
    [switch]$Apply,
    [switch]$Install,
    [switch]$Uninstall,
    [switch]$Status,
    [switch]$DryRun,
    [string]$Now = "",
    [string]$HomeDir = $env:USERPROFILE,
    [string]$RepoRoot = ""
)

$ErrorActionPreference = "Stop"

if (-not $RepoRoot) {
    $RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
}

$taskName = "Dotfiles-Circadian-Theme"
$colorsDir = Join-Path $HomeDir ".config\colors"
$cfgPath = Join-Path $colorsDir "circadian.local.json"
$palStatePath = Join-Path $colorsDir "palette.local.json"
$nightStatePath = Join-Path $colorsDir "nightlight.local.json"

function Get-CircadianConfig {
    $cfg = [ordered]@{
        dayStart       = "07:00"
        nightStart     = "18:30"
        syncNightLight = $true
        warmKelvin     = 4200
    }
    if (Test-Path -LiteralPath $cfgPath) {
        try {
            $raw = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($raw.dayStart)   { $cfg.dayStart   = [string]$raw.dayStart }
            if ($raw.nightStart) { $cfg.nightStart = [string]$raw.nightStart }
            if ($null -ne $raw.syncNightLight) { $cfg.syncNightLight = [bool]$raw.syncNightLight }
            if ($raw.warmKelvin) { $cfg.warmKelvin = [int]$raw.warmKelvin }
        } catch {}
    }
    return $cfg
}

function Parse-Minutes([string]$hhmm) {
    $parts = $hhmm.Split(':')
    return ([int]$parts[0] * 60) + [int]$parts[1]
}

function Resolve-TargetAppearance([hashtable]$cfg, [DateTime]$dt) {
    $cur = ($dt.Hour * 60) + $dt.Minute
    $day = Parse-Minutes $cfg.dayStart
    $night = Parse-Minutes $cfg.nightStart
    if ($cur -ge $day -and $cur -lt $night) {
        return "light"
    }
    return "dark"
}

if ($Install) {
    $pwshExe = (Get-Command pwsh -ErrorAction SilentlyContinue).Source
    if (-not $pwshExe) { $pwshExe = "powershell.exe" }
    $entryPoint = Join-Path (Split-Path -Parent $PSScriptRoot) "circadian_theme.ps1"
    $arg = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$entryPoint`" -Apply"
    if ($DryRun) {
        Write-Output "DRY-RUN: Would register ScheduledTask '$taskName' ($pwshExe $arg)"
        exit 0
    }
    $action = New-ScheduledTaskAction -Execute $pwshExe -Argument $arg
    $triggers = @(
        (New-ScheduledTaskTrigger -AtLogOn),
        (New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Days 3650))
    )
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $triggers -Settings $settings -Force | Out-Null
    Write-Output "ScheduledTask '$taskName' instalada (logon + a cada 30 min)."
    exit 0
}

if ($Uninstall) {
    if ($DryRun) {
        Write-Output "DRY-RUN: Would unregister ScheduledTask '$taskName'"
        exit 0
    }
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Output "ScheduledTask '$taskName' removida."
    exit 0
}

$cfg = Get-CircadianConfig
$refTime = if ($Now) { [DateTime]::Parse($Now) } else { Get-Date }
$targetMode = Resolve-TargetAppearance $cfg $refTime

$curPreset = "rose-pine-nebula"
$curAppearance = "dark"
if (Test-Path -LiteralPath $palStatePath) {
    try {
        $psObj = Get-Content -LiteralPath $palStatePath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($psObj.preset)     { $curPreset = [string]$psObj.preset }
        if ($psObj.appearance) { $curAppearance = [string]$psObj.appearance }
    } catch {}
}

if ($Status -or (-not $Apply -and -not $Install -and -not $Uninstall)) {
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    $taskState = if ($task) { $task.State } else { "NotInstalled" }
    Write-Output "Circadian: task=$taskState | window=$($cfg.dayStart)-$($cfg.nightStart) | now=$($refTime.ToString('HH:mm')) -> target=$targetMode | active=$curPreset ($curAppearance) | syncNightLight=$($cfg.syncNightLight)"
    exit 0
}

$switchScript = Join-Path $RepoRoot "scripts\switch_palette.ps1"
if ($curAppearance -ne $targetMode) {
    $switchArgs = @("-Preset", $curPreset, "-Appearance", $targetMode)
    if ($DryRun) {
        Write-Output "DRY-RUN: Would switch '$curPreset' from '$curAppearance' to '$targetMode' via $switchScript"
    } elseif (Test-Path -LiteralPath $switchScript) {
        & $switchScript @switchArgs
    }
} else {
    Write-Output "Circadian: appearance already '$targetMode' for '$curPreset' (no switch needed)."
}

if ($cfg.syncNightLight) {
    $wantNight = ($targetMode -eq "dark")
    if ($DryRun) {
        Write-Output "DRY-RUN: Would set Night Light enabled=$wantNight kelvin=$($cfg.warmKelvin) at $nightStatePath"
    } else {
        New-Item -ItemType Directory -Force $colorsDir | Out-Null
        $payload = "{`"enabled`":$($wantNight.ToString().ToLowerInvariant()),`"kelvin`":$($cfg.warmKelvin)}"
        [System.IO.File]::WriteAllText($nightStatePath, $payload, (New-Object System.Text.UTF8Encoding($false)))
    }
}
