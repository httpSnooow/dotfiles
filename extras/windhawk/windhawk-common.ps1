#Requires -Version 5.1
<#
.SYNOPSIS
    Shared security policy, Registry ACL canonicalization, DWORD conversion,
    and Canary watchdog helpers for zero-UAC Windhawk management scripts.
#>

$script:WindhawkCriticalMods = @(
    "uxtheme-hook",
    "lock-screen-clock-styler",
    "custom-corner-radius",
    "wobbly-windows"
)

$script:WindhawkCriticalProcessRegex = '(?i)(^|[|;,\s\\])(winlogon|logonui|lockapp|dwm|csrss|lsass|services|smss|wininit|svchost|fontdrvhost|consent)(\.exe)?($|[|;,\s])'

$script:WindhawkPaletteWhitelist = @(
    "translucent-windows",
    "windows-11-file-explorer-styler",
    "windows-11-settings-styler",
    "windows-11-notification-center-styler",
    "windows-11-start-menu-styler",
    "icon-resource-redirect"
)

$script:WindhawkRequiredSystemSids = @(
    "S-1-5-18",     # NT AUTHORITY\SYSTEM
    "S-1-5-32-544", # BUILTIN\Administrators
    "S-1-5-32-545", # BUILTIN\Users
    "S-1-1-0",      # Everyone
    "S-1-15-2-1",   # ALL APPLICATION PACKAGES
    "S-1-15-2-2"    # ALL RESTRICTED APPLICATION PACKAGES
)

$script:WindhawkForbiddenModValues = @(
    "LibraryFileName",
    "Architecture",
    "Version",
    "DebugLoggingEnabled"
)

function Split-WindhawkRegistryPath {
    param([Parameter(Mandatory = $true)][string]$Path)
    if ($Path -match '^(HKLM|HKEY_LOCAL_MACHINE):?\\(.+)$') {
        return @{
            Hive    = [Microsoft.Win32.Registry]::LocalMachine
            HiveTag = "HKLM"
            SubPath = $Matches[2].TrimStart('\').TrimEnd('\')
            IsHklm  = $true
        }
    } elseif ($Path -match '^(HKCU|HKEY_CURRENT_USER):?\\(.+)$') {
        return @{
            Hive    = [Microsoft.Win32.Registry]::CurrentUser
            HiveTag = "HKCU"
            SubPath = $Matches[2].TrimStart('\').TrimEnd('\')
            IsHklm  = $false
        }
    }
    throw "Unsupported registry root: '$Path' (expected HKLM:\... or HKCU:\...)"
}

function Test-WindhawkIsAdministrator {
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object System.Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Resolve-WindhawkTargetSid {
    param([Parameter(Mandatory = $true)][string]$AccountName)
    $nt = New-Object System.Security.Principal.NTAccount($AccountName)
    return $nt.Translate([System.Security.Principal.SecurityIdentifier])
}

function Assert-WindhawkSafeModName {
    param([Parameter(Mandatory = $true)][AllowEmptyString()][string]$ModName)
    if ([string]::IsNullOrWhiteSpace($ModName)) {
        throw "Mod name cannot be empty."
    }
    if ($ModName.IndexOf([char]0) -ge 0) {
        throw "Invalid mod name (contains NUL character): '$ModName'"
    }
    if ($ModName -match '[\\/]' -or $ModName -match '\.\.') {
        throw "Invalid mod name (path traversal/separator forbidden): '$ModName'"
    }
}

function Test-WindhawkCriticalProcessList {
    param([AllowNull()][AllowEmptyString()][string]$ProcessList)
    if ([string]::IsNullOrWhiteSpace($ProcessList)) {
        return $false
    }
    return [bool]($ProcessList -match $script:WindhawkCriticalProcessRegex)
}

function Get-WindhawkModCriticalReason {
    param(
        [Parameter(Mandatory = $true)][string]$ModName,
        [AllowNull()][Microsoft.Win32.RegistryKey]$ModKey
    )
    $lower = $ModName.ToLowerInvariant()
    foreach ($crit in $script:WindhawkCriticalMods) {
        if ($lower -eq $crit.ToLowerInvariant()) {
            return "static-blocklist:$crit"
        }
    }
    if ($null -ne $ModKey) {
        $inc = [string]$ModKey.GetValue("Include", "")
        if (Test-WindhawkCriticalProcessList $inc) {
            return "critical-include:$inc"
        }
        $incCustom = [string]$ModKey.GetValue("IncludeCustom", "")
        if (Test-WindhawkCriticalProcessList $incCustom) {
            return "critical-include-custom:$incCustom"
        }
    }
    return ""
}

function ConvertTo-WindhawkRegDwordInt32 {
    param([Parameter(Mandatory = $true)][int64]$Value)
    $u32 = [uint32]($Value -band 0xFFFFFFFFL)
    return [BitConverter]::ToInt32([BitConverter]::GetBytes($u32), 0)
}

function ConvertTo-WindhawkUnsignedDwordInt64 {
    param($RawValue)
    if ($null -eq $RawValue) { return [int64]0 }
    return (([int64]$RawValue) -band 0xFFFFFFFFL)
}

function ConvertTo-WindhawkCanonicalRegistrySecurity {
    param([Parameter(Mandatory = $true)][System.Security.AccessControl.RegistrySecurity]$Acl)
    if ($Acl.AreAccessRulesCanonical) {
        return $Acl
    }
    $raw = New-Object System.Security.AccessControl.RawSecurityDescriptor($Acl.GetSecurityDescriptorBinaryForm(), 0)
    $dacl = $raw.DiscretionaryAcl
    if ($null -eq $dacl -or $dacl.Count -eq 0) {
        return $Acl
    }
    $expDeny = New-Object System.Collections.Generic.List[System.Security.AccessControl.GenericAce]
    $expAllow = New-Object System.Collections.Generic.List[System.Security.AccessControl.GenericAce]
    $inhDeny = New-Object System.Collections.Generic.List[System.Security.AccessControl.GenericAce]
    $inhAllow = New-Object System.Collections.Generic.List[System.Security.AccessControl.GenericAce]
    $other = New-Object System.Collections.Generic.List[System.Security.AccessControl.GenericAce]

    foreach ($ace in $dacl) {
        $isInh = $ace.IsInherited
        if ($ace -is [System.Security.AccessControl.QualifiedAce]) {
            if ($ace.AceQualifier -eq [System.Security.AccessControl.AceQualifier]::AccessDenied) {
                if ($isInh) { $inhDeny.Add($ace) } else { $expDeny.Add($ace) }
            } elseif ($ace.AceQualifier -eq [System.Security.AccessControl.AceQualifier]::AccessAllowed) {
                if ($isInh) { $inhAllow.Add($ace) } else { $expAllow.Add($ace) }
            } else {
                $other.Add($ace)
            }
        } else {
            $other.Add($ace)
        }
    }

    $ordered = New-Object System.Security.AccessControl.RawAcl($dacl.Revision, $dacl.Count)
    foreach ($bucket in @($expDeny, $expAllow, $inhDeny, $inhAllow, $other)) {
        foreach ($ace in $bucket) {
            $ordered.InsertAce($ordered.Count, $ace)
        }
    }
    $raw.DiscretionaryAcl = $ordered
    $bytes = New-Object byte[] $raw.BinaryLength
    $raw.GetBinaryForm($bytes, 0)
    $canon = New-Object System.Security.AccessControl.RegistrySecurity
    $canon.SetSecurityDescriptorBinaryForm($bytes, [System.Security.AccessControl.AccessControlSections]::Access)
    return $canon
}

function Test-WindhawkSubKeyExists {
    param(
        [Parameter(Mandatory = $true)][hashtable]$RootInfo,
        [Parameter(Mandatory = $true)][string]$SubPath
    )
    $key = $RootInfo.Hive.OpenSubKey($SubPath, $false)
    if ($null -eq $key) { return $false }
    $key.Close()
    return $true
}

function Get-WindhawkRegistryKeyAcl {
    param(
        [Parameter(Mandatory = $true)][hashtable]$RootInfo,
        [Parameter(Mandatory = $true)][string]$SubPath
    )
    $key = $RootInfo.Hive.OpenSubKey($SubPath, $false)
    if ($null -eq $key) { return $null }
    try {
        return $key.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
    } finally {
        $key.Close()
    }
}

function Test-WindhawkSystemAcesIntact {
    param(
        [Parameter(Mandatory = $true)][hashtable]$RootInfo,
        [Parameter(Mandatory = $true)][string]$SubPath
    )
    $acl = Get-WindhawkRegistryKeyAcl -RootInfo $RootInfo -SubPath $SubPath
    if ($null -eq $acl) { return $script:WindhawkRequiredSystemSids }
    $rules = $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])
    $readMask = [System.Security.AccessControl.RegistryRights]::ReadKey
    $readableSids = @(
        $rules |
            Where-Object {
                $_.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow -and
                (($_.RegistryRights -band $readMask) -eq $readMask)
            } |
            ForEach-Object { $_.IdentityReference.Value }
    )
    $missing = @()
    foreach ($sid in $script:WindhawkRequiredSystemSids) {
        if ($readableSids -notcontains $sid) {
            $missing += $sid
        }
    }
    return $missing
}

function Test-WindhawkUserWriteAce {
    param(
        [Parameter(Mandatory = $true)][hashtable]$RootInfo,
        [Parameter(Mandatory = $true)][string]$SubPath,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$UserSid
    )
    $acl = Get-WindhawkRegistryKeyAcl -RootInfo $RootInfo -SubPath $SubPath
    if ($null -eq $acl) { return $false }
    $rules = $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])
    $needMask = [System.Security.AccessControl.RegistryRights]::SetValue -bor [System.Security.AccessControl.RegistryRights]::QueryValues
    foreach ($r in $rules) {
        if ($r.AccessControlType -eq [System.Security.AccessControl.AccessControlType]::Allow -and
            $r.IdentityReference.Value -eq $UserSid.Value -and
            (($r.RegistryRights -band $needMask) -eq $needMask)) {
            return $true
        }
    }
    return $false
}

function Get-WindhawkProcessPidSet {
    param([Parameter(Mandatory = $true)][string]$ProcessName)
    return @(Get-Process -Name $ProcessName -ErrorAction SilentlyContinue | Sort-Object Id | Select-Object -ExpandProperty Id)
}

function Test-WindhawkInitialPidsSurvived {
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

function Get-WindhawkRecentShellCrashEvents {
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
        # NoMatchingEventsError is expected when no crashes occurred
    }
    return $hits
}
