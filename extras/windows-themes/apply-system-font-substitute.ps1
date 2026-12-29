#Requires -Version 5.1
<#
.SYNOPSIS
    Idempotently substitutes Windows system UI fonts (Segoe UI / Segoe UI Variable)
    with Inter via HKLM FontSubstitutes, with JSON backup and safe -Revert rollback.
.DESCRIPTION
    - Verifies Inter is installed (per-user or system Fonts) before writing (unless -SkipFontCheck).
    - NEVER modifies icon/symbol fonts (Segoe Fluent Icons, Segoe MDL2 Assets, Segoe UI Symbol,
      Segoe UI Emoji, Marlett) so Windows glyphs remain 100% intact.
    - Saves exact pre-change values to %LOCALAPPDATA%\chezmoi-theme-sync\font-substitutes-backup.json
      on first apply so -Revert restores the registry byte-for-byte.
    - Supports -RegistryPath override (e.g. HKCU:\...) for hermetic tests without Admin.
    - Changes to HKLM\...\FontSubstitutes take effect after sign-out/sign-in or reboot.
.EXAMPLE
    # Apply as Administrator:
    & ".\extras\windows-themes\apply-system-font-substitute.ps1"
    # Preview without modifying Registry:
    & ".\extras\windows-themes\apply-system-font-substitute.ps1" -DryRun
    # Verify active state:
    & ".\extras\windows-themes\apply-system-font-substitute.ps1" -VerifyOnly
    # Revert cleanly to Segoe UI:
    & ".\extras\windows-themes\apply-system-font-substitute.ps1" -Revert
#>
param(
    [string]$FontFamily = "Inter",
    [string]$RegistryPath = "HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\FontSubstitutes",
    [string]$BackupPath = "",
    [switch]$SkipFontCheck,
    [switch]$VerifyOnly,
    [switch]$Revert,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$ManagedSubstitutes = @(
    "Segoe UI",
    "Segoe UI Light",
    "Segoe UI Semilight",
    "Segoe UI Semibold",
    "Segoe UI Bold",
    "Segoe UI Variable",
    "Segoe UI Variable Display",
    "Segoe UI Variable Text",
    "Segoe UI Variable Small"
)

# Guardrail: NEVER touch icon/symbol/emoji fonts
$ForbiddenFonts = @(
    "Segoe Fluent Icons",
    "Segoe MDL2 Assets",
    "Segoe UI Symbol",
    "Segoe UI Emoji",
    "Marlett"
)

foreach ($name in $ManagedSubstitutes) {
    if ($ForbiddenFonts -contains $name) {
        throw "Refusing to substitute protected icon/symbol font: $name"
    }
}

if (-not $BackupPath) {
    $BackupPath = Join-Path $env:LOCALAPPDATA "chezmoi-theme-sync\font-substitutes-backup.json"
}

function Test-IsElevated {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return ([Security.Principal.WindowsPrincipal]::new($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Test-IsHklmPath([string]$Path) {
    return ($Path -match '^(HKLM|HKEY_LOCAL_MACHINE):?\\')
}

function Test-InterFontInstalled([string]$Family) {
    if ($Family -ne "Inter") { return $true }
    $userFonts = Join-Path $env:LOCALAPPDATA "Microsoft\Windows\Fonts"
    $sysFonts = Join-Path $env:WINDIR "Fonts"
    foreach ($dir in @($userFonts, $sysFonts)) {
        if ((Test-Path -LiteralPath $dir) -and (Get-ChildItem -LiteralPath $dir -Filter "Inter-*.ttf" -ErrorAction SilentlyContinue | Select-Object -First 1)) {
            return $true
        }
    }
    return $false
}

function Get-CurrentValues([string]$RegPath) {
    $map = [ordered]@{}
    if (-not (Test-Path -LiteralPath $RegPath)) {
        return $map
    }
    $item = Get-Item -LiteralPath $RegPath
    foreach ($name in $ManagedSubstitutes) {
        $val = $item.GetValue($name, $null, [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        if ($null -ne $val) {
            $map[$name] = [string]$val
        }
    }
    return $map
}

if ($VerifyOnly) {
    $cur = Get-CurrentValues $RegistryPath
    $mismatches = @()
    foreach ($name in $ManagedSubstitutes) {
        if (-not $cur.Contains($name) -or $cur[$name] -ne $FontFamily) {
            $mismatches += "$name (got='$(if ($cur.Contains($name)) { $cur[$name] } else { '<absent>' })')"
        }
    }
    if ($mismatches.Count -gt 0) {
        Write-Output ("FAIL: FontSubstitutes mismatches: " + ($mismatches -join ", "))
        exit 1
    }
    Write-Output "OK: All $($ManagedSubstitutes.Count) UI FontSubstitutes point to '$FontFamily' (icon fonts untouched)."
    exit 0
}

if (-not $DryRun -and (Test-IsHklmPath $RegistryPath) -and -not (Test-IsElevated)) {
    throw "Modifying $RegistryPath requires an elevated (Administrator) PowerShell."
}

if ($Revert) {
    $saved = @{}
    $hasBackup = Test-Path -LiteralPath $BackupPath
    if ($hasBackup) {
        $raw = Get-Content -LiteralPath $BackupPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($raw -and $raw.original_values) {
            foreach ($prop in $raw.original_values.PSObject.Properties) {
                $saved[$prop.Name] = [string]$prop.Value
            }
        }
    }

    if ($DryRun) {
        Write-Output "DRY-RUN REVERT: restore $($ManagedSubstitutes.Count) FontSubstitutes entries in $RegistryPath (backup=$hasBackup)"
        exit 0
    }

    if (Test-Path -LiteralPath $RegistryPath) {
        foreach ($name in $ManagedSubstitutes) {
            if ($saved.ContainsKey($name)) {
                Set-ItemProperty -LiteralPath $RegistryPath -Name $name -Value $saved[$name] -Type String
            } else {
                Remove-ItemProperty -LiteralPath $RegistryPath -Name $name -ErrorAction SilentlyContinue
            }
        }
    }
    Write-Output "OK: FontSubstitutes reverted cleanly in $RegistryPath (sign out/in to refresh Win32 UI)."
    exit 0
}

if (-not $SkipFontCheck -and -not (Test-InterFontInstalled $FontFamily)) {
    throw "Font '$FontFamily' not found in user or system Fonts directories. Run apply-inter-font.ps1 first."
}

if ($DryRun) {
    Write-Output "DRY-RUN APPLY: set $($ManagedSubstitutes.Count) Segoe UI FontSubstitutes -> '$FontFamily' in $RegistryPath (preserving $($ForbiddenFonts -join ', '))"
    exit 0
}

if (-not (Test-Path -LiteralPath $RegistryPath)) {
    New-Item -Path $RegistryPath -Force | Out-Null
}

# Capture one-time original backup before first mutation
if (-not (Test-Path -LiteralPath $BackupPath)) {
    $orig = Get-CurrentValues $RegistryPath
    $bDir = Split-Path -Parent $BackupPath
    if ($bDir -and -not (Test-Path -LiteralPath $bDir)) {
        New-Item -ItemType Directory -Path $bDir -Force | Out-Null
    }
    $backupObj = [ordered]@{
        schema_version  = 1
        captured_utc    = (Get-Date).ToUniversalTime().ToString("o")
        registry_path   = $RegistryPath
        original_values = $orig
    }
    ($backupObj | ConvertTo-Json -Depth 4) | Set-Content -LiteralPath $BackupPath -Encoding UTF8
}

$curValues = Get-CurrentValues $RegistryPath
$written = 0
foreach ($name in $ManagedSubstitutes) {
    if (-not $curValues.Contains($name) -or $curValues[$name] -ne $FontFamily) {
        Set-ItemProperty -LiteralPath $RegistryPath -Name $name -Value $FontFamily -Type String
        $written++
    }
}

Write-Output "OK: FontSubstitutes applied ($written updated, $($ManagedSubstitutes.Count) total -> '$FontFamily'; sign out/in to refresh Win32 UI)."
exit 0
