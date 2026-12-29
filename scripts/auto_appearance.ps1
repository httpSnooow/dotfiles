#Requires -Version 5.1
<#
.SYNOPSIS
    Zero-UAC automatic Dark/Light appearance scheduler (Hyprland darkman/dawn parity).
    Switches the active preset between Dark and synthesized Dawn Light based on local time,
    using switch_palette.ps1 out-of-git without dirtying the dotfiles repository.
.EXAMPLE
    .\scripts\auto_appearance.ps1 -DryRun
    .\scripts\auto_appearance.ps1 -InstallTask -DayHour 7 -NightHour 18
    .\scripts\auto_appearance.ps1 -Status
    .\scripts\auto_appearance.ps1 -UninstallTask
#>
param(
    [ValidateRange(0, 23)][int]$DayHour = 7,
    [ValidateRange(0, 23)][int]$NightHour = 18,
    [int]$NowHour = -1,
    [string]$RepoRoot = "",
    [string]$HomeDir = "",
    [switch]$InstallTask,
    [switch]$UninstallTask,
    [switch]$Status,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$TaskName = "Dotfiles-AutoAppearance"
$effectiveHome = if ($HomeDir) { $HomeDir } else { $env:USERPROFILE }
if (-not $RepoRoot) {
    $RepoRoot = Split-Path -Parent $PSScriptRoot
}

function Get-DesiredVariant([int]$hour, [int]$dayH, [int]$nightH) {
    if ($dayH -lt $nightH) {
        if ($hour -ge $dayH -and $hour -lt $nightH) { return "light" }
        return "dark"
    }
    if ($hour -ge $dayH -or $hour -lt $nightH) { return "light" }
    return "dark"
}

function Read-ActivePaletteState([string]$homeDir) {
    $localJson = Join-Path $homeDir ".config\colors\palette.local.json"
    $preset = ""
    $variant = ""
    if (Test-Path -LiteralPath $localJson) {
        try {
            $obj = Get-Content -LiteralPath $localJson -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($obj.preset) { $preset = [string]$obj.preset }
            if ($obj.variant) { $variant = ([string]$obj.variant).ToLowerInvariant() }
        } catch {
        }
    }

    $palYaml = Join-Path $homeDir ".config\colors\palette.yaml"
    if (Test-Path -LiteralPath $palYaml) {
        $raw = Get-Content -LiteralPath $palYaml -Raw -Encoding UTF8
        if (-not $variant) {
            if ($raw -match '(?m)^\s*appearance:\s*["'']?(light|dark)["'']?') {
                $variant = $Matches[1].ToLowerInvariant()
            } else {
                $variant = "dark"
            }
        }
        if (-not $preset -and $raw -match '(?m)^\s*name:\s*["'']?([^"''\r\n]+)["'']?') {
            $preset = ($Matches[1].Trim().ToLowerInvariant() -replace '[^a-z0-9]+', '-').Trim('-')
        }
    }

    if (-not $preset) { $preset = "rose-pine-nebula" }
    if (-not $variant) { $variant = "dark" }
    return @{ Preset = $preset; Variant = $variant }
}

if ($Status) {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    $cur = Read-ActivePaletteState $effectiveHome
    $hour = if ($NowHour -ge 0 -and $NowHour -le 23) { $NowHour } else { (Get-Date).Hour }
    $desired = Get-DesiredVariant $hour $DayHour $NightHour
    Write-Output "Task: $(if ($t) { $t.State } else { 'NotInstalled' }) | Active=$($cur.Preset) ($($cur.Variant)) | Hour=$hour -> Desired=$desired (Day=${DayHour}h..${NightHour}h)"
    exit 0
}

if ($UninstallTask) {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($t) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Output "OK: Uninstalled scheduled task '$TaskName'."
    } else {
        Write-Output "OK: Task '$TaskName' was not installed."
    }
    exit 0
}

if ($InstallTask) {
    $pwsh = (Get-Command pwsh -ErrorAction SilentlyContinue).Source
    if (-not $pwsh) { $pwsh = "powershell.exe" }
    $scriptSelf = Join-Path $RepoRoot "scripts\auto_appearance.ps1"
    $argStr = "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$scriptSelf`" -DayHour $DayHour -NightHour $NightHour"
    $action = New-ScheduledTaskAction -Execute $pwsh -Argument $argStr
    $tLogon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $tRepeat = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Days 3650)
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 3)
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($tLogon, $tRepeat) -Settings $settings -Force | Out-Null
    Write-Output "OK: Installed per-user task '$TaskName' (Day=${DayHour}h..${NightHour}h, every 30 min + logon)."
    exit 0
}

$curState = Read-ActivePaletteState $effectiveHome
$hourNow = if ($NowHour -ge 0 -and $NowHour -le 23) { $NowHour } else { (Get-Date).Hour }
$desiredVariant = Get-DesiredVariant $hourNow $DayHour $NightHour

# Never force dark on inherently light-only solid presets like paper-minimal unless explicitly desired
if ($curState.Preset -eq "paper-minimal" -and $desiredVariant -eq "dark") {
    Write-Output "SKIP: paper-minimal is light-only; keeping current appearance."
    exit 0
}

if ($curState.Variant -eq $desiredVariant) {
    Write-Output "NOOP: $($curState.Preset) already in '$desiredVariant' mode (hour=$hourNow)."
    exit 0
}

$switchScript = Join-Path $RepoRoot "scripts\switch_palette.ps1"
if ($DryRun) {
    Write-Output "DRY-RUN: Would switch $($curState.Preset) from '$($curState.Variant)' -> '$desiredVariant' (hour=$hourNow)."
    exit 0
}

& $switchScript -Preset $curState.Preset -Variant $desiredVariant -RepoRoot $RepoRoot -HomeDir $effectiveHome
exit $LASTEXITCODE
