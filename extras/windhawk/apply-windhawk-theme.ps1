#Requires -Version 5.1
<#
.SYNOPSIS
    Applies Windhawk WinUI 3 / XAML, translucent-windows, and icon-resource-redirect
    palette settings from extras/windhawk/windhawk-theme.json without UAC.
.DESCRIPTION
    - Whitelisted strictly to the 12 visual mods (never touches lock-screen-clock-styler,
      uxtheme-hook, Disabled, LibraryFileName, Include, or Exclude).
    - Orders icon-resource-redirect last in batch runs so its interactive modal never
      blocks the other mods, and automatically launches approve-windhawk-prompts.ps1
      (detached, zero-blocking) on live HKLM runs to approve Windhawk confirmation
      prompts (icon-cache clear / Explorer restart / XAML diagnostics) unless
      -NoAutoApprovePrompts is passed.
    - Prunes stale indexed entries (styleConstants[*], controlStyles[*].*,
      themeResourceVariables[*]) when switching to a preset with fewer rules.
    - Idempotent: skips writing and does not bump SettingsChangeTime when all managed
      values already match (unless -Force is passed).
    - Supports -Canary mode with pre-apply JSON snapshot and automatic PID + Event Log
      (Application Error ID 1000) watchdog rollback.
#>
param(
    [string]$ConfigPath = "",
    [string[]]$Mod = @(),
    [string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine\Mods",
    [string]$SnapshotDir = "",
    [switch]$DryRun,
    [switch]$Canary,
    [int]$WatchdogSeconds = 3,
    [switch]$Force,
    [switch]$SimulateWatchdogFailure,
    [switch]$NoAutoApprovePrompts,
    [int]$PromptWatchSeconds = 20
)

$ErrorActionPreference = "Stop"

$Whitelist = @(
    "translucent-windows",
    "windows-11-file-explorer-styler",
    "windows-11-settings-styler",
    "windows-11-notification-center-styler",
    "windows-11-start-menu-styler",
    "windows-11-taskbar-styler",
    "taskbar-elastic-pill",
    "winui-context-menu-animation",
    "alt-tab-flip-3d",
    "modern-run-dialog-ui",
    "mond-desktop-clock",
    "icon-resource-redirect"
)

$XamlStylers = @(
    "windows-11-file-explorer-styler",
    "windows-11-settings-styler",
    "windows-11-notification-center-styler",
    "windows-11-start-menu-styler",
    "windows-11-taskbar-styler"
)

if (-not $ConfigPath) {
    $ConfigPath = Join-Path $PSScriptRoot "windhawk-theme.json"
}
if (-not $SnapshotDir) {
    $SnapshotDir = Join-Path $env:LOCALAPPDATA "chezmoi-theme-sync\windhawk-backups\last-before-apply"
}

if (-not (Test-Path -LiteralPath $ConfigPath)) {
    throw "Windhawk theme config not found: $ConfigPath"
}

$cfg = Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ([int]$cfg.schema_version -ne 1) {
    throw "Unsupported windhawk-theme.json schema_version: $($cfg.schema_version)"
}

function Split-RegistryPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    if ($Path -match '^(HKLM|HKEY_LOCAL_MACHINE):?\\(.+)$') {
        return @{
            Hive    = [Microsoft.Win32.Registry]::LocalMachine
            SubPath = $Matches[2].TrimStart('\')
            IsHklm  = $true
        }
    } elseif ($Path -match '^(HKCU|HKEY_CURRENT_USER):?\\(.+)$') {
        return @{
            Hive    = [Microsoft.Win32.Registry]::CurrentUser
            SubPath = $Matches[2].TrimStart('\')
            IsHklm  = $false
        }
    }
    throw "Unsupported registry root: '$Path' (expected HKLM:\... or HKCU:\...)"
}

$rootInfo = Split-RegistryPath $RegistryRoot

function ConvertTo-RegDwordInt32 {
    param([Parameter(Mandatory = $true)][int64]$Value)
    $u32 = [uint32]($Value -band 0xFFFFFFFFL)
    return [BitConverter]::ToInt32([BitConverter]::GetBytes($u32), 0)
}

function ConvertTo-UnsignedDwordInt64 {
    param($RawValue)
    if ($null -eq $RawValue) { return [int64]0 }
    return (([int64]$RawValue) -band 0xFFFFFFFFL)
}

function Get-DesiredValueEntries {
    param(
        [Parameter(Mandatory = $true)][string]$ModName,
        [Parameter(Mandatory = $true)]$ModCfg
    )
    $desired = [ordered]@{}

    if ($ModCfg.strings) {
        foreach ($prop in $ModCfg.strings.PSObject.Properties) {
            $desired[$prop.Name] = @{
                Kind  = [Microsoft.Win32.RegistryValueKind]::String
                Value = [string]$prop.Value
            }
        }
    }
    if ($ModCfg.dwords) {
        foreach ($prop in $ModCfg.dwords.PSObject.Properties) {
            $desired[$prop.Name] = @{
                Kind  = [Microsoft.Win32.RegistryValueKind]::DWord
                Value = (ConvertTo-RegDwordInt32 ([int64]$prop.Value))
            }
        }
    }

    $isXaml = ($XamlStylers -contains $ModName)
    if ($isXaml) {
        $scList = @($ModCfg.styleConstants)
        if ($scList.Count -eq 0) {
            $desired["styleConstants[0]"] = @{
                Kind  = [Microsoft.Win32.RegistryValueKind]::String
                Value = ""
            }
        } else {
            for ($i = 0; $i -lt $scList.Count; $i++) {
                $desired["styleConstants[$i]"] = @{
                    Kind  = [Microsoft.Win32.RegistryValueKind]::String
                    Value = [string]$scList[$i]
                }
            }
        }

        $csList = @($ModCfg.controlStyles)
        if ($csList.Count -eq 0) {
            $desired["controlStyles[0].target"] = @{
                Kind  = [Microsoft.Win32.RegistryValueKind]::String
                Value = ""
            }
            $desired["controlStyles[0].styles[0]"] = @{
                Kind  = [Microsoft.Win32.RegistryValueKind]::String
                Value = ""
            }
        } else {
            for ($i = 0; $i -lt $csList.Count; $i++) {
                $entry = $csList[$i]
                $desired["controlStyles[$i].target"] = @{
                    Kind  = [Microsoft.Win32.RegistryValueKind]::String
                    Value = [string]$entry.target
                }
                $styles = @($entry.styles)
                if ($styles.Count -eq 0) {
                    $desired["controlStyles[$i].styles[0]"] = @{
                        Kind  = [Microsoft.Win32.RegistryValueKind]::String
                        Value = ""
                    }
                } else {
                    for ($j = 0; $j -lt $styles.Count; $j++) {
                        $desired["controlStyles[$i].styles[$j]"] = @{
                            Kind  = [Microsoft.Win32.RegistryValueKind]::String
                            Value = [string]$styles[$j]
                        }
                    }
                }
            }
        }

        $trvList = @($ModCfg.themeResourceVariables)
        if ($trvList.Count -eq 0) {
            $desired["themeResourceVariables[0]"] = @{
                Kind  = [Microsoft.Win32.RegistryValueKind]::String
                Value = ""
            }
        } else {
            for ($i = 0; $i -lt $trvList.Count; $i++) {
                $desired["themeResourceVariables[$i]"] = @{
                    Kind  = [Microsoft.Win32.RegistryValueKind]::String
                    Value = [string]$trvList[$i]
                }
            }
        }
    }

    return $desired
}

function Test-IsManagedIndexedKey {
    param([Parameter(Mandatory = $true)][string]$ValueName)
    return (
        ($ValueName -match '^styleConstants\[\d+\]$') -or
        ($ValueName -match '^themeResourceVariables\[\d+\]$') -or
        ($ValueName -match '^controlStyles\[\d+\]\.(target|styles\[\d+\])$')
    )
}

function Capture-SettingsSnapshot {
    param(
        [Parameter(Mandatory = $true)][Microsoft.Win32.RegistryKey]$ModKey,
        [Parameter(Mandatory = $true)][Microsoft.Win32.RegistryKey]$SettingsKey
    )
    $items = New-Object System.Collections.Generic.List[object]
    foreach ($name in $SettingsKey.GetValueNames()) {
        $kind = $SettingsKey.GetValueKind($name)
        $raw = $SettingsKey.GetValue($name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        $serialized = $raw
        if ($kind -eq [Microsoft.Win32.RegistryValueKind]::Binary -and $raw -is [byte[]]) {
            $serialized = [Convert]::ToBase64String($raw)
        }
        $items.Add(@{
            name  = $name
            kind  = $kind.ToString()
            value = $serialized
        })
    }
    $sct = $ModKey.GetValue("SettingsChangeTime", $null)
    return @{
        captured_utc         = (Get-Date).ToUniversalTime().ToString("o")
        settings_change_time = if ($null -ne $sct) { ConvertTo-UnsignedDwordInt64 $sct } else { $null }
        values               = $items
    }
}

function Restore-SettingsSnapshot {
    param(
        [Parameter(Mandatory = $true)][Microsoft.Win32.RegistryKey]$ModKey,
        [Parameter(Mandatory = $true)][Microsoft.Win32.RegistryKey]$SettingsKey,
        [Parameter(Mandatory = $true)]$Snapshot
    )
    $origMap = @{}
    foreach ($item in $Snapshot.values) {
        $origMap[[string]$item.name] = $item
    }
    # Remove any keys added during the failed apply
    foreach ($curName in @($SettingsKey.GetValueNames())) {
        if (-not $origMap.ContainsKey($curName)) {
            $SettingsKey.DeleteValue($curName, $false)
        }
    }
    # Restore every original value verbatim
    foreach ($item in $Snapshot.values) {
        $kind = [Microsoft.Win32.RegistryValueKind]::Parse([Microsoft.Win32.RegistryValueKind], [string]$item.kind)
        $val = $item.value
        if ($kind -eq [Microsoft.Win32.RegistryValueKind]::Binary) {
            $val = [Convert]::FromBase64String([string]$val)
        } elseif ($kind -eq [Microsoft.Win32.RegistryValueKind]::DWord) {
            $val = ConvertTo-RegDwordInt32 ([int64]$val)
        } elseif ($kind -eq [Microsoft.Win32.RegistryValueKind]::QWord) {
            $val = [int64]$val
        } elseif ($kind -eq [Microsoft.Win32.RegistryValueKind]::MultiString) {
            $val = [string[]]@($val | ForEach-Object { [string]$_ })
        } else {
            $val = [string]$val
        }
        $SettingsKey.SetValue([string]$item.name, $val, $kind)
    }
    # Bump SettingsChangeTime so Windhawk reloads the rolled-back state immediately
    $curSct = ConvertTo-UnsignedDwordInt64 ($ModKey.GetValue("SettingsChangeTime", 0))
    $nowUnix = [int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $nextSct = [Math]::Max($nowUnix, $curSct + 1)
    $ModKey.SetValue("SettingsChangeTime", (ConvertTo-RegDwordInt32 $nextSct), [Microsoft.Win32.RegistryValueKind]::DWord)
}

function Get-ProcessPidSet {
    param([Parameter(Mandatory = $true)][string]$ProcessName)
    return @(Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | Sort-Object Id | Select-Object -ExpandProperty Id)
}

function Test-InitialPidsSurvived {
    param(
        [int[]]$BeforeIds,
        [int[]]$AfterIds
    )
    if (-not $BeforeIds -or $BeforeIds.Count -eq 0) { return $true }
    foreach ($pidItem in $BeforeIds) {
        if ($AfterIds -notcontains $pidItem) {
            return $false
        }
    }
    return $true
}

function Get-RecentShellCrashEvents {
    param([Parameter(Mandatory = $true)][datetime]$SinceUtc)
    $watchRegex = '(?i)\b(dwm|explorer|SystemSettings|ShellExperienceHost|StartMenuExperienceHost)\.exe\b'
    $hits = @()
    try {
        $events = Get-WinEvent -FilterHashtable @{
            LogName      = "Application"
            ProviderName = "Application Error"
            Id           = 1000
            StartTime    = $SinceUtc.ToLocalTime().AddSeconds(-1)
        } -ErrorAction SilentlyContinue
        if ($null -ne $events) {
            foreach ($ev in @($events)) {
                if ($null -ne $ev -and $ev.TimeCreated.ToUniversalTime() -ge $SinceUtc -and ($ev.Message -match $watchRegex)) {
                    $hits += $ev.Message
                }
            }
        }
    } catch {
        # Event Log query can throw NoMatchingEventsError; ignore cleanly
    }
    return $hits
}

# Build target mod list in canonical apply_order (icon-resource-redirect always last)
$orderedMods = @($cfg.apply_order | ForEach-Object { [string]$_ })
foreach ($m in $orderedMods) {
    if ($Whitelist -notcontains $m) {
        throw "Config apply_order contains non-whitelisted mod: '$m'"
    }
}
if ($orderedMods -contains "icon-resource-redirect") {
    $orderedMods = @($orderedMods | Where-Object { $_ -ne "icon-resource-redirect" }) + @("icon-resource-redirect")
}

if ($Mod -and $Mod.Count -gt 0) {
    foreach ($req in $Mod) {
        if ($Whitelist -notcontains $req) {
            throw "Mod '$req' is not in the Windhawk visual whitelist."
        }
    }
    $targetMods = @($orderedMods | Where-Object { $Mod -contains $_ })
} else {
    $targetMods = $orderedMods
}

if ($DryRun) {
    Write-Output "DRY-RUN WINDHAWK-THEME: palette=$($cfg.palette_name) appearance=$($cfg.appearance) surface=$($cfg.surface_style) root=$RegistryRoot"
    foreach ($m in $targetMods) {
        $mCfg = $cfg.mods.$m
        $desired = Get-DesiredValueEntries -ModName $m -ModCfg $mCfg
        Write-Output "DRY-RUN MOD: $m ($($desired.Count) values)"
    }
    if (-not $NoAutoApprovePrompts) {
        Write-Output "DRY-RUN PROMPTS: approve-windhawk-prompts.ps1 (timeout=${PromptWatchSeconds}s)"
    }
    exit 0
}

$appliedCount = 0
$skippedCount = 0
$warnCount = 0
$promptApproverLaunched = $false
$canaryHistory = New-Object System.Collections.Generic.List[object]

function Start-WindhawkPromptApprover {
    if ($script:promptApproverLaunched -or -not $rootInfo.IsHklm -or $NoAutoApprovePrompts) { return }
    $script:promptApproverLaunched = $true
    $nativeExe = Join-Path $env:USERPROFILE ".glzr\wallpaper-transition\glazewm-wallpaper-transition.exe"
    if (Test-Path -LiteralPath $nativeExe) {
        try {
            $nativeArgs = @(
                "--mode", "approve-windhawk",
                "--timeout", "$PromptWatchSeconds",
                "--poll", "20"
            )
            Start-Process -FilePath $nativeExe -ArgumentList $nativeArgs -WindowStyle Hidden
            Write-Output "OK: Windhawk native prompt auto-approver launched (timeout=${PromptWatchSeconds}s)"
            return
        } catch {
            Write-Output "WARN: Native Windhawk prompt auto-approver failed, falling back to PS1: $($_.Exception.Message)"
        }
    }
    $approverScript = Join-Path $PSScriptRoot "approve-windhawk-prompts.ps1"
    if (Test-Path -LiteralPath $approverScript) {
        try {
            $psExe = (Get-Command powershell.exe -ErrorAction SilentlyContinue).Source
            if (-not $psExe) { $psExe = "powershell.exe" }
            $approverArgs = @(
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy", "Bypass",
                "-WindowStyle", "Hidden",
                "-File", "`"$approverScript`"",
                "-TimeoutSeconds", "$PromptWatchSeconds"
            )
            Start-Process -FilePath $psExe -ArgumentList ($approverArgs -join " ") -WindowStyle Hidden
            Write-Output "OK: Windhawk prompt auto-approver launched (timeout=${PromptWatchSeconds}s)"
        } catch {
            Write-Output "WARN: Could not launch Windhawk prompt auto-approver: $($_.Exception.Message)"
        }
    }
}

$rwValueRights = [System.Security.AccessControl.RegistryRights]::QueryValues `
    -bor [System.Security.AccessControl.RegistryRights]::SetValue

foreach ($m in $targetMods) {
    $mCfg = $cfg.mods.$m
    if (-not $mCfg) {
        Write-Output "SKIP: $m (missing from config)"
        $skippedCount++
        continue
    }

    $modSub = "$($rootInfo.SubPath)\$m"
    $settingsSub = "$modSub\Settings"

    # Read-only pre-check for existence and Disabled flag
    $roMod = $rootInfo.Hive.OpenSubKey($modSub, $false)
    if ($null -eq $roMod) {
        Write-Output "SKIP: $m (not installed)"
        $skippedCount++
        continue
    }
    $disabledVal = $roMod.GetValue("Disabled", 0)
    $roMod.Close()
    if ([int]$disabledVal -eq 1) {
        Write-Output "SKIP: $m (disabled)"
        $skippedCount++
        continue
    }

    # Open writable using least-privilege rights (graceful WARN without UAC if ACL not configured yet)
    $modKey = $null
    $settingsKey = $null
    try {
        try {
            $modKey = $rootInfo.Hive.OpenSubKey(
                $modSub,
                [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
                $rwValueRights
            )
            $settingsKey = $rootInfo.Hive.OpenSubKey(
                $settingsSub,
                [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
                $rwValueRights
            )
            if ($null -eq $settingsKey) {
                $modKey.Close()
                $modKey = $rootInfo.Hive.OpenSubKey(
                    $modSub,
                    [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
                    ($rwValueRights -bor [System.Security.AccessControl.RegistryRights]::CreateSubKey)
                )
                $settingsKey = $modKey.CreateSubKey("Settings")
            }
        } catch [System.UnauthorizedAccessException], [System.Security.SecurityException] {
            Write-Output "WARN: Windhawk ACL not configured for $m (run extras\windhawk\setup-palette-sync-acl.ps1 as Admin once)"
            $warnCount++
            continue
        }

        $desired = Get-DesiredValueEntries -ModName $m -ModCfg $mCfg
        $existingNames = @($settingsKey.GetValueNames())
        $staleNames = @()
        foreach ($en in $existingNames) {
            if ((Test-IsManagedIndexedKey $en) -and (-not $desired.Contains($en))) {
                $staleNames += $en
            }
        }

        # Idempotency check
        $needsWrite = [bool]$Force -or ($staleNames.Count -gt 0)
        if (-not $needsWrite) {
            foreach ($entry in $desired.GetEnumerator()) {
                $k = $entry.Key
                $wantKind = $entry.Value.Kind
                $wantVal = $entry.Value.Value
                if ($existingNames -notcontains $k) {
                    $needsWrite = $true
                    break
                }
                $curKind = $settingsKey.GetValueKind($k)
                $curVal = $settingsKey.GetValue($k, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
                if ($curKind -ne $wantKind) {
                    $needsWrite = $true
                    break
                }
                if ($wantKind -eq [Microsoft.Win32.RegistryValueKind]::DWord) {
                    if ([int]$curVal -ne [int]$wantVal) {
                        $needsWrite = $true
                        break
                    }
                } else {
                    if ([string]$curVal -ne [string]$wantVal) {
                        $needsWrite = $true
                        break
                    }
                }
            }
        }

        if (-not $needsWrite) {
            Write-Output "SKIP: $m (up to date)"
            $skippedCount++
            continue
        }

        # Capture snapshot before mutation
        $snapshot = Capture-SettingsSnapshot -ModKey $modKey -SettingsKey $settingsKey
        New-Item -ItemType Directory -Force -Path $SnapshotDir | Out-Null
        $snapPath = Join-Path $SnapshotDir "$m.json"
        $snapshot | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $snapPath -Encoding UTF8

        $dwmBefore = @()
        $expBefore = @()
        $t0 = (Get-Date).ToUniversalTime()
        if ($Canary) {
            $dwmBefore = Get-ProcessPidSet "dwm"
            $expBefore = Get-ProcessPidSet "explorer"
        }

        # Launch prompt auto-approver BEFORE mutating HKLM so the watcher is already active
        # and polling before Windhawk opens any confirmation TaskDialog.
        if (-not $promptApproverLaunched) {
            Start-WindhawkPromptApprover
        }

        # Write values + prune stale indexed entries + bump SettingsChangeTime
        foreach ($entry in $desired.GetEnumerator()) {
            $settingsKey.SetValue($entry.Key, $entry.Value.Value, $entry.Value.Kind)
        }
        foreach ($stale in $staleNames) {
            $settingsKey.DeleteValue($stale, $false)
        }
        $curSct = ConvertTo-UnsignedDwordInt64 ($modKey.GetValue("SettingsChangeTime", 0))
        $nowUnix = [int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        $nextSct = [Math]::Max($nowUnix, $curSct + 1)
        $modKey.SetValue("SettingsChangeTime", (ConvertTo-RegDwordInt32 $nextSct), [Microsoft.Win32.RegistryValueKind]::DWord)

        if ($Canary) {
            if ($WatchdogSeconds -gt 0) {
                Start-Sleep -Seconds $WatchdogSeconds
            }
            $reasons = @()
            if ($SimulateWatchdogFailure) {
                $reasons += "simulated-watchdog-failure"
            }
            $dwmAfter = Get-ProcessPidSet "dwm"
            if (-not (Test-InitialPidsSurvived -BeforeIds $dwmBefore -AfterIds $dwmAfter)) {
                $reasons += ("dwm.exe PID vanished ({0} -> {1})" -f ($dwmBefore -join ","), ($dwmAfter -join ","))
            }
            if ($m -ne "icon-resource-redirect") {
                $expAfter = Get-ProcessPidSet "explorer"
                if (-not (Test-InitialPidsSurvived -BeforeIds $expBefore -AfterIds $expAfter)) {
                    $reasons += ("explorer.exe PID vanished ({0} -> {1})" -f ($expBefore -join ","), ($expAfter -join ","))
                }
            }
            $crashes = @(Get-RecentShellCrashEvents -SinceUtc $t0)
            if ($crashes.Count -gt 0) {
                $reasons += "Application Error ID 1000 detected ($($crashes.Count) event(s))"
            }

            if ($reasons.Count -gt 0) {
                Restore-SettingsSnapshot -ModKey $modKey -SettingsKey $settingsKey -Snapshot $snapshot
                Write-Output ("ROLLBACK: {0} reverted due to: {1}" -f $m, ($reasons -join "; "))
                # Also roll back any earlier mods applied in this same canary batch
                for ($hIdx = $canaryHistory.Count - 1; $hIdx -ge 0; $hIdx--) {
                    $prev = $canaryHistory[$hIdx]
                    $pMod = $null
                    $pSet = $null
                    try {
                        $pMod = $rootInfo.Hive.OpenSubKey("$($rootInfo.SubPath)\$($prev.Mod)", [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree, $rwValueRights)
                        $pSet = $rootInfo.Hive.OpenSubKey("$($rootInfo.SubPath)\$($prev.Mod)\Settings", [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree, $rwValueRights)
                        if ($pMod -and $pSet) {
                            Restore-SettingsSnapshot -ModKey $pMod -SettingsKey $pSet -Snapshot $prev.Snapshot
                            Write-Output "ROLLBACK: $($prev.Mod) reverted (prior batch mod)"
                        }
                    } finally {
                        if ($pSet) { $pSet.Close() }
                        if ($pMod) { $pMod.Close() }
                    }
                }
                exit 1
            }
            $canaryHistory.Add(@{ Mod = $m; Snapshot = $snapshot })
        }

        Write-Output "OK: $m updated (pruned=$($staleNames.Count))"
        $appliedCount++
    } finally {
        if ($settingsKey) { $settingsKey.Close() }
        if ($modKey) { $modKey.Close() }
    }
}

if ($appliedCount -gt 0 -and -not $promptApproverLaunched) {
    Start-WindhawkPromptApprover
}

Write-Output "OK: Windhawk theme sync finished (applied=$appliedCount skipped=$skippedCount warnings=$warnCount)"
exit 0
