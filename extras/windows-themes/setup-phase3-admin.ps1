#Requires -Version 5.1
<#
.SYNOPSIS
    One-time Administrator setup for Phase 3 Hyprland ricing components:
      1. Installs Nilesoft Shell (via WinGet), disables Windhawk explorer-context-menu-classic,
         deploys palette-synced theme.nss, and grants current user Modify ACL on theme.nss
         so future Alt+Shift+T / Ctrl+B switches update context menus 100% zero-UAC.
      2. Provisions C:\ProgramData\chezmoi-theme-sync\lockscreen\ (user Modify + SYSTEM/DWM RX)
         and HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\PersonalizationCSP (additive user
         SetValue ACL) so Lock Screen wallpapers sync 100% zero-UAC on every Alt+Shift+T.
      3. Syncs Admin-only lock-screen-clock-styler (preserving LockApp.exe fail-closed ACL)
         with clean palette-neutral "white" ANSI preset (or active preset with -UseActiveAnsiColor).
.EXAMPLE
    # Run once from an elevated PowerShell:
    & "C:\Users\forro\.local\share\chezmoi\extras\windows-themes\setup-phase3-admin.ps1"
#>
param(
    [string]$TargetUser = $env:USERNAME,
    [switch]$SkipNilesoft,
    [switch]$SkipLockScreen,
    [switch]$UseActiveAnsiColor,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

function Test-IsAdmin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return ([Security.Principal.WindowsPrincipal]::new($id)).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if (-not $DryRun -and -not (Test-IsAdmin)) {
    throw "This one-time setup script must be run from an elevated (Administrator) PowerShell."
}

$targetAccount = if ($TargetUser -match '\\') { $TargetUser } else { "$env:USERDOMAIN\$TargetUser" }
$targetSid = (New-Object System.Security.Principal.NTAccount($targetAccount)).Translate([System.Security.Principal.SecurityIdentifier])

# ---------------------------------------------------------------------------
# 1. Nilesoft Shell (Hyprland compact context menu synced with palette & corners)
# ---------------------------------------------------------------------------
if (-not $SkipNilesoft) {
    $nsDir = "C:\Program Files\Nilesoft Shell"
    $nsExe = Join-Path $nsDir "shell.exe"
    $nsThemeDst = Join-Path $nsDir "imports\theme.nss"
    $nsThemeSrc = Join-Path $RepoRoot "extras\nilesoft-shell\imports\theme.nss"

    if ($DryRun) {
        Write-Output "DRY-RUN NILESOFT: install Nilesoft.Shell -> copy $nsThemeSrc -> grant ${TargetUser}:M on $nsThemeDst -> disable explorer-context-menu-classic"
    } else {
        if (-not (Test-Path -LiteralPath $nsExe)) {
            Write-Output "Installing Nilesoft Shell via WinGet..."
            & winget install --id Nilesoft.Shell --exact --accept-source-agreements --accept-package-agreements
            if ($LASTEXITCODE -ne 0 -and -not (Test-Path -LiteralPath $nsExe)) {
                throw "winget install Nilesoft.Shell failed (exit $LASTEXITCODE)"
            }
        }
        if (Test-Path -LiteralPath $nsThemeSrc) {
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $nsThemeDst) | Out-Null
            Copy-Item -LiteralPath $nsThemeSrc -Destination $nsThemeDst -Force
            & icacls $nsThemeDst /grant "${TargetUser}:M" | Out-Null
            Write-Output "OK: Nilesoft Shell theme.nss deployed and granted Modify ACL to $TargetUser"
        }

        # Disable explorer-context-menu-classic so Nilesoft Shell owns Explorer's menu cleanly
        $whCtl = Join-Path $RepoRoot "extras\windhawk\windhawk-ctl.ps1"
        if (Test-Path -LiteralPath $whCtl) {
            & $whCtl disable -Mod explorer-context-menu-classic
        }

        if (Test-Path -LiteralPath $nsExe) {
            & $nsExe -r -t | Out-Null
            Write-Output "OK: Nilesoft Shell registered (restart Explorer or sign out/in if not immediately visible)"
        }
    }
}

# ---------------------------------------------------------------------------
# 2. Lock Screen Wallpaper ProgramData Cache + PersonalizationCSP additive ACL
# ---------------------------------------------------------------------------
if (-not $SkipLockScreen) {
    $lsDir = "C:\ProgramData\chezmoi-theme-sync\lockscreen"
    $cspSub = "SOFTWARE\Microsoft\Windows\CurrentVersion\PersonalizationCSP"

    if ($DryRun) {
        Write-Output "DRY-RUN LOCKSCREEN: mkdir $lsDir + icacls (${TargetUser}:M, Everyone:RX, AppPackages:RX) + additive SetValue ACL on HKLM:\$cspSub + apply-lockscreen-theme.ps1"
    } else {
        New-Item -ItemType Directory -Force -Path $lsDir | Out-Null
        & icacls $lsDir /grant "${TargetUser}:(OI)(CI)M" /grant "*S-1-1-0:(OI)(CI)RX" /grant "*S-1-15-2-1:(OI)(CI)RX" /grant "*S-1-15-2-2:(OI)(CI)RX" | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "icacls failed for $lsDir (exit $LASTEXITCODE)"
        }

        # Create PersonalizationCSP key if missing and add least-privilege SetValue ACE for TargetUser
        $cspKey = [Microsoft.Win32.Registry]::LocalMachine.CreateSubKey(
            $cspSub,
            [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree
        )
        try {
            $acl = $cspKey.GetAccessControl([System.Security.AccessControl.AccessControlSections]::Access)
            $rights = [System.Security.AccessControl.RegistryRights]::QueryValues `
                -bor [System.Security.AccessControl.RegistryRights]::SetValue `
                -bor [System.Security.AccessControl.RegistryRights]::EnumerateSubKeys
            $rule = New-Object System.Security.AccessControl.RegistryAccessRule(
                $targetSid,
                $rights,
                [System.Security.AccessControl.InheritanceFlags]::None,
                [System.Security.AccessControl.PropagationFlags]::None,
                [System.Security.AccessControl.AccessControlType]::Allow
            )
            $acl.AddAccessRule($rule)
            $cspKey.SetAccessControl($acl)
            Write-Output "OK: PersonalizationCSP additive ACL granted to $targetAccount"
        } finally {
            $cspKey.Close()
        }

        # Apply active Lock Screen wallpaper + Admin-only lock-screen-clock-styler
        $applyLs = Join-Path $PSScriptRoot "apply-lockscreen-theme.ps1"
        if ($UseActiveAnsiColor) {
            & $applyLs -ApplyClockStyler
        } else {
            # Default to universal palette-neutral "white" on ANSI Shadow clock so LockApp.exe
            # stays 100% Admin-only while harmonizing with all 9 dark & light palettes.
            & $applyLs
            $modSub = "SOFTWARE\Windhawk\Engine\Mods\lock-screen-clock-styler"
            $mk = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey($modSub, $true)
            $sk = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey("$modSub\Settings", $true)
            if ($mk -and $sk) {
                try {
                    $sk.SetValue("ansiSettings.colorPreset", "white", [Microsoft.Win32.RegistryValueKind]::String)
                    $sk.SetValue("minimalistSettings.fontFamily", "Inter", [Microsoft.Win32.RegistryValueKind]::String)
                    $sk.SetValue("hideDefaultWidgets", 1, [Microsoft.Win32.RegistryValueKind]::DWord)
                    $nowUnix = [int64][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
                    $curSct = [int64]($mk.GetValue("SettingsChangeTime", 0))
                    if ($nowUnix -le $curSct) { $nowUnix = $curSct + 1 }
                    $mk.SetValue("SettingsChangeTime", [BitConverter]::ToInt32([BitConverter]::GetBytes([uint32]$nowUnix), 0), [Microsoft.Win32.RegistryValueKind]::DWord)
                    Write-Output "OK: lock-screen-clock-styler set to universal palette-neutral 'white' ANSI preset"
                } finally {
                    $sk.Close()
                    $mk.Close()
                }
            }
        }
    }
}

Write-Output "OK: Phase 3 one-time Admin setup complete."
exit 0
