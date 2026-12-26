#Requires -Version 5.1
<#
.SYNOPSIS
    Unified zero-UAC CLI for managing non-critical Windhawk mods and global
    Engine exclusions after one-time ACL setup (setup-windhawk-ctl-acl.ps1).
#>
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateSet(
        "list",
        "get",
        "enable",
        "disable",
        "set-setting",
        "delete-setting",
        "set-mod-filter",
        "get-engine-exclude",
        "set-engine-exclude",
        "rollback",
        "export-backup"
    )]
    [string]$Action,

    [string]$Mod = "",
    [string]$Name = "",
    [AllowNull()][AllowEmptyString()][object]$Value = $null,
    [ValidateSet("", "String", "DWord", "QWord", "ExpandString", "MultiString")]
    [string]$Type = "",

    [AllowEmptyString()][string]$Include = "",
    [AllowEmptyString()][string]$Exclude = "",
    [AllowEmptyString()][string]$IncludeCustom = "",
    [AllowEmptyString()][string]$ExcludeCustom = "",

    [string[]]$Processes = @(),
    [string[]]$Add = @(),
    [string[]]$Remove = @(),

    [switch]$EngineSettings,
    [switch]$ActiveOnly,
    [switch]$Force,
    [string]$OutputDir = "",

    [string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine",
    [string]$SnapshotDir = "",
    [switch]$DryRun,
    [switch]$Json,
    [switch]$Canary,
    [int]$WatchdogSeconds = 3,
    [switch]$SimulateWatchdogFailure
)

$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "windhawk-common.ps1")

if (-not $SnapshotDir) {
    $SnapshotDir = Join-Path $env:LOCALAPPDATA "chezmoi-theme-sync\windhawk-backups\ctl-last"
}
if (-not $OutputDir) {
    $OutputDir = $PSScriptRoot
}

$rootInfo = Split-WindhawkRegistryPath $RegistryRoot
$modsBaseSub = "$($rootInfo.SubPath)\Mods"
$engineSettingsSub = "$($rootInfo.SubPath)\Settings"
$currentUserSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$rwValueRights = [System.Security.AccessControl.RegistryRights]::QueryValues `
    -bor [System.Security.AccessControl.RegistryRights]::SetValue

function Exit-PermissionDenied {
    param([Parameter(Mandatory = $true)][string]$SubPath)
    Write-Output "ERR: Permission denied opening '$SubPath'. Run extras\windhawk\setup-windhawk-ctl-acl.ps1 as Admin once."
    exit 2
}

function Open-WritableKeyLeastPrivilege {
    param(
        [Parameter(Mandatory = $true)][string]$SubPath,
        [switch]$NeedCreateSubKey
    )
    $rights = $rwValueRights
    if ($NeedCreateSubKey) {
        $rights = $rights -bor [System.Security.AccessControl.RegistryRights]::CreateSubKey
    }
    try {
        return $rootInfo.Hive.OpenSubKey(
            $SubPath,
            [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
            $rights
        )
    } catch [System.UnauthorizedAccessException], [System.Security.SecurityException] {
        Exit-PermissionDenied $SubPath
    }
}

function Assert-ModExistsAndMutable {
    param([Parameter(Mandatory = $true)][string]$ModName)
    Assert-WindhawkSafeModName $ModName
    $modSub = "$modsBaseSub\$ModName"
    $ro = $rootInfo.Hive.OpenSubKey($modSub, $false)
    if ($null -eq $ro) {
        throw "Mod '$ModName' is not installed under $RegistryRoot\Mods"
    }
    try {
        $reason = Get-WindhawkModCriticalReason -ModName $ModName -ModKey $ro
    } finally {
        $ro.Close()
    }
    if ($reason) {
        throw "Refusing to mutate critical mod '$ModName' ($reason). Critical system/login/DWM mods are Admin-only."
    }
    return $modSub
}

function Get-SafeSnapshotFile {
    param([Parameter(Mandatory = $true)][string]$KeyName)
    $safe = $KeyName -replace '[<>:"/\\|?*]', '_'
    return (Join-Path $SnapshotDir "$safe.json")
}

function Capture-ModSnapshot {
    param(
        [Parameter(Mandatory = $true)][Microsoft.Win32.RegistryKey]$ModKey,
        [AllowNull()][Microsoft.Win32.RegistryKey]$SettingsKey
    )
    $metaValues = @{}
    foreach ($field in @("Disabled", "Include", "Exclude", "IncludeCustom", "ExcludeCustom")) {
        $raw = $ModKey.GetValue($field, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        if ($null -eq $raw) {
            $metaValues[$field] = @{ exists = $false; kind = $null; value = $null }
        } else {
            $kind = $ModKey.GetValueKind($field)
            $ser = if ($kind -eq [Microsoft.Win32.RegistryValueKind]::DWord) {
                ConvertTo-WindhawkUnsignedDwordInt64 $raw
            } else {
                [string]$raw
            }
            $metaValues[$field] = @{ exists = $true; kind = $kind.ToString(); value = $ser }
        }
    }

    $items = New-Object System.Collections.Generic.List[object]
    $hasSettingsKey = ($null -ne $SettingsKey)
    if ($hasSettingsKey) {
        foreach ($vName in @($SettingsKey.GetValueNames())) {
            $kind = $SettingsKey.GetValueKind($vName)
            $raw = $SettingsKey.GetValue($vName, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
            $ser = $raw
            if ($kind -eq [Microsoft.Win32.RegistryValueKind]::Binary -and $raw -is [byte[]]) {
                $ser = [Convert]::ToBase64String($raw)
            } elseif ($kind -eq [Microsoft.Win32.RegistryValueKind]::DWord) {
                $ser = ConvertTo-WindhawkUnsignedDwordInt64 $raw
            } elseif ($kind -eq [Microsoft.Win32.RegistryValueKind]::MultiString) {
                $ser = @($raw | ForEach-Object { [string]$_ })
            }
            $items.Add(@{
                name  = $vName
                kind  = $kind.ToString()
                value = $ser
            })
        }
    }

    $sct = $ModKey.GetValue("SettingsChangeTime", $null)
    return @{
        schema_version       = 1
        kind                 = "mod"
        captured_utc         = (Get-Date).ToUniversalTime().ToString("o")
        settings_change_time = if ($null -ne $sct) { ConvertTo-WindhawkUnsignedDwordInt64 $sct } else { $null }
        has_settings_key     = $hasSettingsKey
        meta                 = $metaValues
        settings             = @($items.ToArray())
    }
}

function Save-Snapshot {
    param(
        [Parameter(Mandatory = $true)][string]$KeyName,
        [Parameter(Mandatory = $true)]$Snapshot
    )
    New-Item -ItemType Directory -Force -Path $SnapshotDir | Out-Null
    $path = Get-SafeSnapshotFile $KeyName
    $Snapshot | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $path -Encoding UTF8
    return $path
}

function Bump-SettingsChangeTime {
    param([Parameter(Mandatory = $true)][Microsoft.Win32.RegistryKey]$ModKey)
    $curSct = ConvertTo-WindhawkUnsignedDwordInt64 ($ModKey.GetValue("SettingsChangeTime", 0))
    $nowUnix = [int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $nextSct = if ($curSct -ge 0xFFFFFFFFL) {
        if ($nowUnix -gt 0 -and $nowUnix -lt 0xFFFFFFFFL) { $nowUnix } else { [int64]1 }
    } else {
        $cand = [Math]::Max($nowUnix, $curSct + 1)
        if ($cand -gt 0xFFFFFFFFL) { [int64]($cand -band 0xFFFFFFFFL) } else { $cand }
    }
    if ($nextSct -eq $curSct) {
        $nextSct = if ($curSct -ge 0xFFFFFFFFL) { [int64]1 } else { $curSct + 1 }
    }
    $ModKey.SetValue("SettingsChangeTime", (ConvertTo-WindhawkRegDwordInt32 $nextSct), [Microsoft.Win32.RegistryValueKind]::DWord)
    return $nextSct
}

function Restore-ModSnapshot {
    param(
        [Parameter(Mandatory = $true)][Microsoft.Win32.RegistryKey]$ModKey,
        [AllowNull()][Microsoft.Win32.RegistryKey]$SettingsKey,
        [Parameter(Mandatory = $true)]$Snapshot
    )
    foreach ($field in @("Disabled", "Include", "Exclude", "IncludeCustom", "ExcludeCustom")) {
        $entry = $Snapshot.meta.$field
        if ($null -eq $entry) { continue }
        if (-not [bool]$entry.exists) {
            $ModKey.DeleteValue($field, $false)
        } else {
            $kind = [Microsoft.Win32.RegistryValueKind]::Parse([Microsoft.Win32.RegistryValueKind], [string]$entry.kind)
            $val = if ($kind -eq [Microsoft.Win32.RegistryValueKind]::DWord) {
                ConvertTo-WindhawkRegDwordInt32 ([int64]$entry.value)
            } else {
                [string]$entry.value
            }
            $ModKey.SetValue($field, $val, $kind)
        }
    }

    if ($null -ne $SettingsKey) {
        $origMap = @{}
        foreach ($item in @($Snapshot.settings)) {
            $origMap[[string]$item.name] = $item
        }
        foreach ($curName in @($SettingsKey.GetValueNames())) {
            if (-not $origMap.ContainsKey($curName)) {
                $SettingsKey.DeleteValue($curName, $false)
            }
        }
        foreach ($item in @($Snapshot.settings)) {
            $kind = [Microsoft.Win32.RegistryValueKind]::Parse([Microsoft.Win32.RegistryValueKind], [string]$item.kind)
            $val = $item.value
            if ($kind -eq [Microsoft.Win32.RegistryValueKind]::Binary) {
                $val = [Convert]::FromBase64String([string]$val)
            } elseif ($kind -eq [Microsoft.Win32.RegistryValueKind]::DWord) {
                $val = ConvertTo-WindhawkRegDwordInt32 ([int64]$val)
            } elseif ($kind -eq [Microsoft.Win32.RegistryValueKind]::QWord) {
                $val = [int64]$val
            } elseif ($kind -eq [Microsoft.Win32.RegistryValueKind]::MultiString) {
                $val = [string[]]@($val | ForEach-Object { [string]$_ })
            } else {
                $val = [string]$val
            }
            if ($kind -eq [Microsoft.Win32.RegistryValueKind]::MultiString) {
                $SettingsKey.SetValue([string]$item.name, [string[]]$val, $kind)
            } else {
                $SettingsKey.SetValue([string]$item.name, $val, $kind)
            }
        }
    }

    [void](Bump-SettingsChangeTime -ModKey $ModKey)
}

function Invoke-CanaryWatchdog {
    param(
        [Parameter(Mandatory = $true)][string]$ModName,
        [Parameter(Mandatory = $true)][datetime]$StartUtc,
        [int[]]$DwmBefore,
        [int[]]$ExplorerBefore
    )
    if ($WatchdogSeconds -gt 0) {
        Start-Sleep -Seconds $WatchdogSeconds
    }
    $reasons = @()
    if ($SimulateWatchdogFailure) {
        $reasons += "simulated-watchdog-failure"
    }
    $dwmAfter = Get-WindhawkProcessPidSet "dwm"
    if (-not (Test-WindhawkInitialPidsSurvived -BeforeIds $DwmBefore -AfterIds $dwmAfter)) {
        $reasons += ("dwm.exe PID vanished ({0} -> {1})" -f ($DwmBefore -join ","), ($dwmAfter -join ","))
    }
    if ($ModName -ne "icon-resource-redirect") {
        $expAfter = Get-WindhawkProcessPidSet "explorer"
        if (-not (Test-WindhawkInitialPidsSurvived -BeforeIds $ExplorerBefore -AfterIds $expAfter)) {
            $reasons += ("explorer.exe PID vanished ({0} -> {1})" -f ($ExplorerBefore -join ","), ($expAfter -join ","))
        }
    }
    $crashes = @(Get-WindhawkRecentShellCrashEvents -SinceUtc $StartUtc)
    if ($crashes.Count -gt 0) {
        $reasons += "Application Error ID 1000 detected ($($crashes.Count) event(s))"
    }
    return $reasons
}

function Convert-TypedRegistryValue {
    param(
        [AllowNull()][AllowEmptyString()][object]$RawValue,
        [Parameter(Mandatory = $true)][Microsoft.Win32.RegistryValueKind]$Kind
    )
    switch ($Kind) {
        ([Microsoft.Win32.RegistryValueKind]::Binary) {
            throw "set-setting does not support Binary registry values (preserve or edit via Windhawk directly)."
        }
        ([Microsoft.Win32.RegistryValueKind]::DWord) {
            if ($null -eq $RawValue -or [string]::IsNullOrWhiteSpace([string]$RawValue)) {
                throw "DWord value cannot be null or empty."
            }
            [int64]$parsed = 0
            if (-not [int64]::TryParse(([string]$RawValue).Trim(), [ref]$parsed)) {
                throw "Invalid DWord integer value: '$RawValue'"
            }
            if ($parsed -lt 0 -or $parsed -gt 4294967295L) {
                throw "DWord value out of unsigned 32-bit range (0..4294967295): $parsed"
            }
            return (ConvertTo-WindhawkRegDwordInt32 $parsed)
        }
        ([Microsoft.Win32.RegistryValueKind]::QWord) {
            if ($null -eq $RawValue -or [string]::IsNullOrWhiteSpace([string]$RawValue)) {
                throw "QWord value cannot be null or empty."
            }
            [int64]$parsed = 0
            if (-not [int64]::TryParse(([string]$RawValue).Trim(), [ref]$parsed)) {
                throw "Invalid QWord integer value: '$RawValue'"
            }
            return $parsed
        }
        ([Microsoft.Win32.RegistryValueKind]::MultiString) {
            if ($null -eq $RawValue) { return ,([string[]]@()) }
            if ($RawValue -is [System.Array]) {
                return ,([string[]]@($RawValue | ForEach-Object { [string]$_ }))
            }
            return ,([string[]]@([string]$RawValue))
        }
        default {
            if ($null -eq $RawValue) { return "" }
            return [string]$RawValue
        }
    }
}

function Test-RegValuesEqual {
    param(
        $CurrentValue,
        [Microsoft.Win32.RegistryValueKind]$CurrentKind,
        $DesiredValue,
        [Microsoft.Win32.RegistryValueKind]$DesiredKind
    )
    if ($CurrentKind -ne $DesiredKind) { return $false }
    switch ($DesiredKind) {
        ([Microsoft.Win32.RegistryValueKind]::DWord) {
            return ([int]$CurrentValue -eq [int]$DesiredValue)
        }
        ([Microsoft.Win32.RegistryValueKind]::QWord) {
            return ([int64]$CurrentValue -eq [int64]$DesiredValue)
        }
        ([Microsoft.Win32.RegistryValueKind]::MultiString) {
            $a = @($CurrentValue | ForEach-Object { [string]$_ })
            $b = @($DesiredValue | ForEach-Object { [string]$_ })
            if ($a.Count -ne $b.Count) { return $false }
            for ($i = 0; $i -lt $a.Count; $i++) {
                if ($a[$i] -cne $b[$i]) { return $false }
            }
            return $true
        }
        default {
            return ([string]$CurrentValue -ceq [string]$DesiredValue)
        }
    }
}

switch ($Action) {
    "list" {
        $modsKey = $rootInfo.Hive.OpenSubKey($modsBaseSub, $false)
        if ($null -eq $modsKey) {
            throw "Windhawk Mods registry key not found: $RegistryRoot\Mods"
        }
        $rows = New-Object System.Collections.Generic.List[object]
        try {
            foreach ($mName in @($modsKey.GetSubKeyNames() | Sort-Object)) {
                $mk = $modsKey.OpenSubKey($mName, $false)
                if ($null -eq $mk) { continue }
                try {
                    $dis = [int]$mk.GetValue("Disabled", 0)
                    if ($ActiveOnly -and $dis -ne 0) { continue }
                    $reason = Get-WindhawkModCriticalReason -ModName $mName -ModKey $mk
                    $isCrit = [bool]($reason -ne "")
                    $hasAce = Test-WindhawkUserWriteAce -RootInfo $rootInfo -SubPath "$modsBaseSub\$mName" -UserSid $currentUserSid
                    $writable = (-not $isCrit) -and ($hasAce -or (Test-WindhawkIsAdministrator))
                    $rows.Add([PSCustomObject]@{
                        Mod            = $mName
                        Disabled       = $dis
                        Version        = [string]$mk.GetValue("Version", "")
                        Include        = [string]$mk.GetValue("Include", "")
                        Critical       = $isCrit
                        CriticalReason = $reason
                        Writable       = $writable
                    })
                } finally {
                    $mk.Close()
                }
            }
        } finally {
            $modsKey.Close()
        }

        if ($Json) {
            ConvertTo-Json -InputObject @($rows.ToArray()) -Depth 4
        } else {
            $rows | Format-Table Mod, Disabled, Version, Critical, Writable, Include -AutoSize | Out-String -Width 220 | Write-Output
        }
        exit 0
    }

    "get" {
        Assert-WindhawkSafeModName $Mod
        $modSub = "$modsBaseSub\$Mod"
        $mk = $rootInfo.Hive.OpenSubKey($modSub, $false)
        if ($null -eq $mk) {
            throw "Mod '$Mod' is not installed under $RegistryRoot\Mods"
        }
        try {
            $reason = Get-WindhawkModCriticalReason -ModName $Mod -ModKey $mk
            $isCrit = [bool]($reason -ne "")
            $hasAce = Test-WindhawkUserWriteAce -RootInfo $rootInfo -SubPath $modSub -UserSid $currentUserSid
            $settingsList = New-Object System.Collections.Generic.List[object]
            $sk = $mk.OpenSubKey("Settings", $false)
            if ($null -ne $sk) {
                try {
                    foreach ($vn in @($sk.GetValueNames() | Sort-Object)) {
                        $vk = $sk.GetValueKind($vn)
                        $vv = $sk.GetValue($vn, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
                        if ($vk -eq [Microsoft.Win32.RegistryValueKind]::DWord) {
                            $vv = ConvertTo-WindhawkUnsignedDwordInt64 $vv
                        } elseif ($vk -eq [Microsoft.Win32.RegistryValueKind]::Binary -and $vv -is [byte[]]) {
                            $vv = [Convert]::ToBase64String($vv)
                        }
                        $settingsList.Add([PSCustomObject]@{
                            Name  = $vn
                            Type  = $vk.ToString()
                            Value = $vv
                        })
                    }
                } finally {
                    $sk.Close()
                }
            }
            $obj = [PSCustomObject]@{
                Mod                = $Mod
                Disabled           = [int]$mk.GetValue("Disabled", 0)
                Version            = [string]$mk.GetValue("Version", "")
                Include            = [string]$mk.GetValue("Include", "")
                Exclude            = [string]$mk.GetValue("Exclude", "")
                IncludeCustom      = [string]$mk.GetValue("IncludeCustom", "")
                ExcludeCustom      = [string]$mk.GetValue("ExcludeCustom", "")
                SettingsChangeTime = ConvertTo-WindhawkUnsignedDwordInt64 ($mk.GetValue("SettingsChangeTime", 0))
                Critical           = $isCrit
                CriticalReason     = $reason
                Writable           = ((-not $isCrit) -and ($hasAce -or (Test-WindhawkIsAdministrator)))
                Settings           = @($settingsList.ToArray())
            }
        } finally {
            $mk.Close()
        }

        if ($Json) {
            $obj | ConvertTo-Json -Depth 6
        } else {
            Write-Output "Mod: $($obj.Mod) | Disabled=$($obj.Disabled) | Version=$($obj.Version) | Critical=$($obj.Critical) | Writable=$($obj.Writable)"
            Write-Output "Include=$($obj.Include) | Exclude=$($obj.Exclude) | IncludeCustom=$($obj.IncludeCustom) | ExcludeCustom=$($obj.ExcludeCustom)"
            if ($obj.Settings.Count -gt 0) {
                $obj.Settings | Format-Table Name, Type, Value -AutoSize | Out-String -Width 220 | Write-Output
            } else {
                Write-Output "(no settings)"
            }
        }
        exit 0
    }

    { $_ -in @("enable", "disable") } {
        $modSub = Assert-ModExistsAndMutable $Mod
        $targetDis = if ($Action -eq "disable") { 1 } else { 0 }

        if ($DryRun) {
            Write-Output "DRY-RUN $($Action.ToUpper()): $Mod (Disabled=$targetDis)"
            exit 0
        }

        $mk = Open-WritableKeyLeastPrivilege -SubPath $modSub
        $sk = $null
        try {
            $curDis = [int]$mk.GetValue("Disabled", 0)
            if ($curDis -eq $targetDis -and -not $Force) {
                Write-Output "SKIP: $Mod already has Disabled=$targetDis"
                exit 0
            }
            if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath "$modSub\Settings") {
                $sk = $rootInfo.Hive.OpenSubKey("$modSub\Settings", $false)
            }
            $snap = Capture-ModSnapshot -ModKey $mk -SettingsKey $sk
            [void](Save-Snapshot -KeyName $Mod -Snapshot $snap)

            $dwmBefore = @()
            $expBefore = @()
            $t0 = (Get-Date).ToUniversalTime()
            if ($Canary) {
                $dwmBefore = Get-WindhawkProcessPidSet "dwm"
                $expBefore = Get-WindhawkProcessPidSet "explorer"
            }

            $mk.SetValue("Disabled", $targetDis, [Microsoft.Win32.RegistryValueKind]::DWord)

            if ($Canary) {
                $reasons = @(Invoke-CanaryWatchdog -ModName $Mod -StartUtc $t0 -DwmBefore $dwmBefore -ExplorerBefore $expBefore)
                if ($reasons.Count -gt 0) {
                    # enable/disable never mutates \Settings; pass $null so locked \Settings cannot block Disabled rollback
                    Restore-ModSnapshot -ModKey $mk -SettingsKey $null -Snapshot $snap
                    Write-Output ("ROLLBACK: {0} reverted due to: {1}" -f $Mod, ($reasons -join "; "))
                    exit 1
                }
            }

            Write-Output "OK: $Mod Disabled=$targetDis"
        } finally {
            if ($sk) { $sk.Close() }
            if ($mk) { $mk.Close() }
        }
        exit 0
    }

    "set-setting" {
        $modSub = Assert-ModExistsAndMutable $Mod
        if ([string]::IsNullOrWhiteSpace($Name)) {
            throw "set-setting requires -Name"
        }
        if (-not $PSBoundParameters.ContainsKey("Value")) {
            throw "set-setting requires -Value"
        }
        foreach ($forb in $script:WindhawkForbiddenModValues) {
            if ($Name -ieq $forb) {
                throw "Setting name '$Name' is forbidden."
            }
        }

        if ($DryRun) {
            Write-Output "DRY-RUN SET-SETTING: $Mod\Settings\$Name = $Value (Type=$Type)"
            exit 0
        }

        $settingsSub = "$modSub\Settings"
        $mk = Open-WritableKeyLeastPrivilege -SubPath $modSub
        $sk = $null
        try {
            if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $settingsSub) {
                $sk = Open-WritableKeyLeastPrivilege -SubPath $settingsSub
            } else {
                $mk.Close()
                $mk = Open-WritableKeyLeastPrivilege -SubPath $modSub -NeedCreateSubKey
                try {
                    $sk = $mk.CreateSubKey("Settings")
                } catch [System.UnauthorizedAccessException], [System.Security.SecurityException] {
                    Exit-PermissionDenied $settingsSub
                }
            }

            $existingNames = @($sk.GetValueNames())
            $hasExisting = ($existingNames -contains $Name)

            $targetKind = if ($Type) {
                [Microsoft.Win32.RegistryValueKind]::Parse([Microsoft.Win32.RegistryValueKind], $Type)
            } elseif ($hasExisting) {
                $sk.GetValueKind($Name)
            } else {
                [Microsoft.Win32.RegistryValueKind]::String
            }

            $typedVal = Convert-TypedRegistryValue -RawValue $Value -Kind $targetKind

            if ($hasExisting -and -not $Force) {
                $curKind = $sk.GetValueKind($Name)
                $curVal = $sk.GetValue($Name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
                if (Test-RegValuesEqual -CurrentValue $curVal -CurrentKind $curKind -DesiredValue $typedVal -DesiredKind $targetKind) {
                    Write-Output "SKIP: $Mod\Settings\$Name already up to date"
                    exit 0
                }
            }

            $snap = Capture-ModSnapshot -ModKey $mk -SettingsKey $sk
            [void](Save-Snapshot -KeyName $Mod -Snapshot $snap)

            $dwmBefore = @()
            $expBefore = @()
            $t0 = (Get-Date).ToUniversalTime()
            if ($Canary) {
                $dwmBefore = Get-WindhawkProcessPidSet "dwm"
                $expBefore = Get-WindhawkProcessPidSet "explorer"
            }

            if ($targetKind -eq [Microsoft.Win32.RegistryValueKind]::MultiString) {
                $sk.SetValue($Name, [string[]]$typedVal, $targetKind)
            } else {
                $sk.SetValue($Name, $typedVal, $targetKind)
            }
            $nextSct = Bump-SettingsChangeTime -ModKey $mk

            if ($Canary) {
                $reasons = @(Invoke-CanaryWatchdog -ModName $Mod -StartUtc $t0 -DwmBefore $dwmBefore -ExplorerBefore $expBefore)
                if ($reasons.Count -gt 0) {
                    Restore-ModSnapshot -ModKey $mk -SettingsKey $sk -Snapshot $snap
                    Write-Output ("ROLLBACK: {0} reverted due to: {1}" -f $Mod, ($reasons -join "; "))
                    exit 1
                }
            }

            Write-Output "OK: $Mod\Settings\$Name updated (type=$targetKind sct=$nextSct)"
        } finally {
            if ($sk) { $sk.Close() }
            if ($mk) { $mk.Close() }
        }
        exit 0
    }

    "delete-setting" {
        $modSub = Assert-ModExistsAndMutable $Mod
        if ([string]::IsNullOrWhiteSpace($Name)) {
            throw "delete-setting requires -Name"
        }

        if ($DryRun) {
            Write-Output "DRY-RUN DELETE-SETTING: $Mod\Settings\$Name"
            exit 0
        }

        $settingsSub = "$modSub\Settings"
        if (-not (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $settingsSub)) {
            Write-Output "SKIP: $Mod has no Settings key"
            exit 0
        }

        $mk = Open-WritableKeyLeastPrivilege -SubPath $modSub
        $sk = Open-WritableKeyLeastPrivilege -SubPath $settingsSub
        try {
            $existingNames = @($sk.GetValueNames())
            if ($existingNames -notcontains $Name) {
                Write-Output "SKIP: $Mod\Settings\$Name does not exist"
                exit 0
            }

            $snap = Capture-ModSnapshot -ModKey $mk -SettingsKey $sk
            [void](Save-Snapshot -KeyName $Mod -Snapshot $snap)

            $dwmBefore = @()
            $expBefore = @()
            $t0 = (Get-Date).ToUniversalTime()
            if ($Canary) {
                $dwmBefore = Get-WindhawkProcessPidSet "dwm"
                $expBefore = Get-WindhawkProcessPidSet "explorer"
            }

            $sk.DeleteValue($Name, $false)
            $nextSct = Bump-SettingsChangeTime -ModKey $mk

            if ($Canary) {
                $reasons = @(Invoke-CanaryWatchdog -ModName $Mod -StartUtc $t0 -DwmBefore $dwmBefore -ExplorerBefore $expBefore)
                if ($reasons.Count -gt 0) {
                    Restore-ModSnapshot -ModKey $mk -SettingsKey $sk -Snapshot $snap
                    Write-Output ("ROLLBACK: {0} reverted due to: {1}" -f $Mod, ($reasons -join "; "))
                    exit 1
                }
            }

            Write-Output "OK: $Mod\Settings\$Name deleted (sct=$nextSct)"
        } finally {
            if ($sk) { $sk.Close() }
            if ($mk) { $mk.Close() }
        }
        exit 0
    }

    "set-mod-filter" {
        $modSub = Assert-ModExistsAndMutable $Mod
        $updates = [ordered]@{}
        foreach ($field in @("Include", "Exclude", "IncludeCustom", "ExcludeCustom")) {
            if ($PSBoundParameters.ContainsKey($field)) {
                $valStr = [string]$PSBoundParameters[$field]
                if (($field -eq "Include" -or $field -eq "IncludeCustom") -and (Test-WindhawkCriticalProcessList $valStr)) {
                    throw "Refusing to set $field='$valStr' on '$Mod': targets a critical system/login/DWM process."
                }
                $updates[$field] = $valStr
            }
        }
        if ($updates.Count -eq 0) {
            throw "set-mod-filter requires at least one of -Include, -Exclude, -IncludeCustom, -ExcludeCustom"
        }

        if ($DryRun) {
            Write-Output ("DRY-RUN SET-MOD-FILTER: {0} ({1})" -f $Mod, (($updates.Keys | ForEach-Object { "$_=$($updates[$_])" }) -join ", "))
            exit 0
        }

        $mk = Open-WritableKeyLeastPrivilege -SubPath $modSub
        $sk = $null
        try {
            $changed = [bool]$Force
            if (-not $changed) {
                foreach ($kv in $updates.GetEnumerator()) {
                    $cur = $mk.GetValue($kv.Key, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
                    if ($null -eq $cur -or ([string]$cur -cne [string]$kv.Value)) {
                        $changed = $true
                        break
                    }
                }
            }
            if (-not $changed) {
                Write-Output "SKIP: $Mod filters already up to date"
                exit 0
            }

            if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath "$modSub\Settings") {
                $sk = $rootInfo.Hive.OpenSubKey("$modSub\Settings", $false)
            }
            $snap = Capture-ModSnapshot -ModKey $mk -SettingsKey $sk
            [void](Save-Snapshot -KeyName $Mod -Snapshot $snap)

            foreach ($kv in $updates.GetEnumerator()) {
                $mk.SetValue($kv.Key, [string]$kv.Value, [Microsoft.Win32.RegistryValueKind]::String)
            }
            Write-Output "OK: $Mod filters updated ($($updates.Keys -join ', '))"
        } finally {
            if ($sk) { $sk.Close() }
            if ($mk) { $mk.Close() }
        }
        exit 0
    }

    "get-engine-exclude" {
        $ek = $rootInfo.Hive.OpenSubKey($engineSettingsSub, $false)
        if ($null -eq $ek) {
            throw "Engine Settings key not found: $RegistryRoot\Settings"
        }
        try {
            $raw = [string]$ek.GetValue("Exclude", "")
        } finally {
            $ek.Close()
        }
        $list = @($raw -split '\|' | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })
        if ($Json) {
            ConvertTo-Json -InputObject @($list) -Depth 3
        } else {
            foreach ($p in $list) { Write-Output $p }
        }
        exit 0
    }

    "set-engine-exclude" {
        $hasProc = $PSBoundParameters.ContainsKey("Processes")
        $hasAdd = $PSBoundParameters.ContainsKey("Add")
        $hasRem = $PSBoundParameters.ContainsKey("Remove")
        if (-not ($hasProc -or $hasAdd -or $hasRem)) {
            throw "set-engine-exclude requires -Processes or -Add / -Remove"
        }
        if ($hasProc -and ($hasAdd -or $hasRem)) {
            throw "set-engine-exclude cannot combine -Processes with -Add or -Remove"
        }

        function Assert-ValidProcessEntries([string[]]$Entries) {
            foreach ($e in $Entries) {
                if ([string]::IsNullOrWhiteSpace($e) -or $e.Contains("|")) {
                    throw "Invalid process entry in Exclude list: '$e'"
                }
            }
        }
        if ($hasProc) { Assert-ValidProcessEntries $Processes }
        if ($hasAdd) { Assert-ValidProcessEntries $Add }
        if ($hasRem) { Assert-ValidProcessEntries $Remove }

        $ro = $rootInfo.Hive.OpenSubKey($engineSettingsSub, $false)
        if ($null -eq $ro) {
            throw "Engine Settings key not found: $RegistryRoot\Settings"
        }
        try {
            $curRaw = [string]$ro.GetValue("Exclude", "")
        } finally {
            $ro.Close()
        }
        $curList = @($curRaw -split '\|' | Where-Object { -not [string]::IsNullOrWhiteSpace($_) })

        $seen = @{}
        $nextList = New-Object System.Collections.Generic.List[string]
        if ($hasProc) {
            foreach ($p in $Processes) {
                $t = $p.Trim()
                $lk = $t.ToLowerInvariant()
                if (-not $seen.ContainsKey($lk)) {
                    $seen[$lk] = $true
                    $nextList.Add($t)
                }
            }
        } else {
            $removeSet = @{}
            foreach ($r in $Remove) {
                $removeSet[$r.Trim().ToLowerInvariant()] = $true
            }
            foreach ($p in $curList) {
                $t = $p.Trim()
                $lk = $t.ToLowerInvariant()
                if (-not $removeSet.ContainsKey($lk) -and -not $seen.ContainsKey($lk)) {
                    $seen[$lk] = $true
                    $nextList.Add($t)
                }
            }
            foreach ($a in $Add) {
                $t = $a.Trim()
                $lk = $t.ToLowerInvariant()
                if (-not $removeSet.ContainsKey($lk) -and -not $seen.ContainsKey($lk)) {
                    $seen[$lk] = $true
                    $nextList.Add($t)
                }
            }
        }

        $nextRaw = ($nextList.ToArray()) -join "|"

        if ($DryRun) {
            Write-Output "DRY-RUN SET-ENGINE-EXCLUDE: count=$($nextList.Count)"
            exit 0
        }

        if ($nextRaw -ceq $curRaw -and -not $Force) {
            Write-Output "SKIP: Engine\Settings\Exclude already up to date ($($nextList.Count) processes)"
            exit 0
        }

        $ek = Open-WritableKeyLeastPrivilege -SubPath $engineSettingsSub
        try {
            $snap = @{
                schema_version = 1
                kind           = "engine-settings"
                captured_utc   = (Get-Date).ToUniversalTime().ToString("o")
                exclude        = $curRaw
            }
            [void](Save-Snapshot -KeyName "_engine-settings" -Snapshot $snap)
            $ek.SetValue("Exclude", $nextRaw, [Microsoft.Win32.RegistryValueKind]::String)
            Write-Output "OK: Engine\Settings\Exclude updated ($($nextList.Count) processes). New processes honor it immediately; restart Windhawk to unload from existing processes."
        } finally {
            $ek.Close()
        }
        exit 0
    }

    "rollback" {
        if ($EngineSettings) {
            $snapPath = Get-SafeSnapshotFile "_engine-settings"
            if (-not (Test-Path -LiteralPath $snapPath)) {
                throw "No Engine\Settings snapshot found at $snapPath"
            }
            $snap = Get-Content -LiteralPath $snapPath -Raw -Encoding UTF8 | ConvertFrom-Json
            if ($DryRun) {
                Write-Output "DRY-RUN ROLLBACK: Engine\Settings\Exclude"
                exit 0
            }
            $ek = Open-WritableKeyLeastPrivilege -SubPath $engineSettingsSub
            try {
                $ek.SetValue("Exclude", [string]$snap.exclude, [Microsoft.Win32.RegistryValueKind]::String)
                Write-Output "OK: Engine\Settings\Exclude rolled back from $snapPath"
            } finally {
                $ek.Close()
            }
            exit 0
        }

        $modSub = Assert-ModExistsAndMutable $Mod
        $snapPath = Get-SafeSnapshotFile $Mod
        if (-not (Test-Path -LiteralPath $snapPath)) {
            throw "No snapshot found for mod '$Mod' at $snapPath"
        }
        $snap = Get-Content -LiteralPath $snapPath -Raw -Encoding UTF8 | ConvertFrom-Json

        if ($DryRun) {
            Write-Output "DRY-RUN ROLLBACK: $Mod from $snapPath"
            exit 0
        }

        $settingsSub = "$modSub\Settings"
        $mk = Open-WritableKeyLeastPrivilege -SubPath $modSub
        $sk = $null
        try {
            if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $settingsSub) {
                $sk = Open-WritableKeyLeastPrivilege -SubPath $settingsSub
            } elseif ([bool]$snap.has_settings_key) {
                $mk.Close()
                $mk = Open-WritableKeyLeastPrivilege -SubPath $modSub -NeedCreateSubKey
                try {
                    $sk = $mk.CreateSubKey("Settings")
                } catch [System.UnauthorizedAccessException], [System.Security.SecurityException] {
                    Exit-PermissionDenied $settingsSub
                }
            }
            Restore-ModSnapshot -ModKey $mk -SettingsKey $sk -Snapshot $snap
            Write-Output "OK: $Mod rolled back from $snapPath"
        } finally {
            if ($sk) { $sk.Close() }
            if ($mk) { $mk.Close() }
        }
        exit 0
    }

    "export-backup" {
        if ($DryRun) {
            Write-Output "DRY-RUN EXPORT-BACKUP: $($rootInfo.HiveTag)\$modsBaseSub -> $OutputDir\mods-settings.reg"
            exit 0
        }
        New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
        $regOut = Join-Path $OutputDir "mods-settings.reg"
        $regSource = "$($rootInfo.HiveTag)\$modsBaseSub"
        $regProc = & reg.exe export $regSource $regOut /y 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw "reg export failed (exit $LASTEXITCODE): $regProc"
        }
        $copiedProfile = $false
        if ($rootInfo.IsHklm) {
            $whProfile = "C:\ProgramData\Windhawk\userprofile.json"
            if (Test-Path -LiteralPath $whProfile) {
                Copy-Item -LiteralPath $whProfile -Destination (Join-Path $OutputDir "userprofile.json") -Force
                $copiedProfile = $true
            }
        }
        Write-Output "OK: Exported $regSource to $regOut (userprofile=$copiedProfile)"
        exit 0
    }
}
