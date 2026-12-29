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
         with macOS Liquid Glass + Inter font + active palette text color (or -ClockStyle override)
         and applies HKLM Lock/Logon policies (disable lock app notifications + palette-aware logon blur).
.EXAMPLE
    # Run once from an elevated PowerShell:
    & "C:\Users\forro\.local\share\chezmoi\extras\windows-themes\setup-phase3-admin.ps1"
    # Or only update Lock Screen clock & policies (skip Nilesoft):
    & "C:\Users\forro\.local\share\chezmoi\extras\windows-themes\setup-phase3-admin.ps1" -SkipNilesoft
#>
param(
    [string]$TargetUser = $env:USERNAME,
    [string]$ClockStyle = "",
    [switch]$SkipNilesoft,
    [switch]$SkipLockScreen,
    [switch]$UseNeutralClockColor,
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

# Resolve active runtime windows-theme JSON (follows out-of-git Alt+Shift+T palette if present)
$runtimeCfg = Join-Path $env:LOCALAPPDATA "chezmoi-theme-sync\windows-theme.runtime.json"
$activeCfgPath = if (Test-Path -LiteralPath $runtimeCfg) { $runtimeCfg } else { Join-Path $PSScriptRoot "windows-theme.json" }

# ---------------------------------------------------------------------------
# 1. Nilesoft Shell (Hyprland compact context menu synced with palette & corners)
# ---------------------------------------------------------------------------
if (-not $SkipNilesoft) {
    $nsDir = "C:\Program Files\Nilesoft Shell"
    $nsExe = Join-Path $nsDir "shell.exe"
    $nsFiles = @(
        @{ Src = (Join-Path $RepoRoot "extras\nilesoft-shell\shell.nss");                   Dst = (Join-Path $nsDir "shell.nss") },
        @{ Src = (Join-Path $RepoRoot "extras\nilesoft-shell\imports\theme.nss");           Dst = (Join-Path $nsDir "imports\theme.nss") },
        @{ Src = (Join-Path $RepoRoot "extras\nilesoft-shell\imports\modify.nss");          Dst = (Join-Path $nsDir "imports\modify.nss") },
        @{ Src = (Join-Path $RepoRoot "extras\nilesoft-shell\imports\hyprland-actions.nss"); Dst = (Join-Path $nsDir "imports\hyprland-actions.nss") }
    )

    if ($DryRun) {
        $targetsDesc = ($nsFiles | ForEach-Object { $_.Dst }) -join ", "
        Write-Output "DRY-RUN NILESOFT: install Nilesoft.Shell -> deploy & grant ${TargetUser}:M on [$targetsDesc] -> disable explorer-context-menu-classic"
    } else {
        if (-not (Test-Path -LiteralPath $nsExe)) {
            Write-Output "Installing Nilesoft Shell via WinGet..."
            & winget install --id Nilesoft.Shell --exact --accept-source-agreements --accept-package-agreements
            if ($LASTEXITCODE -ne 0 -and -not (Test-Path -LiteralPath $nsExe)) {
                throw "winget install Nilesoft.Shell failed (exit $LASTEXITCODE)"
            }
        }
        foreach ($entry in $nsFiles) {
            if (Test-Path -LiteralPath $entry.Src) {
                New-Item -ItemType Directory -Force -Path (Split-Path -Parent $entry.Dst) | Out-Null
                Copy-Item -LiteralPath $entry.Src -Destination $entry.Dst -Force
                & icacls $entry.Dst /grant "${TargetUser}:M" | Out-Null
                Write-Output "OK: Nilesoft Shell deployed and granted Modify ACL to ${TargetUser}: $($entry.Dst)"
            }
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
# 2. Lock Screen Wallpaper ProgramData Cache + PersonalizationCSP ACL + Clock & Logon Policies
# ---------------------------------------------------------------------------
if (-not $SkipLockScreen) {
    $lsDir = "C:\ProgramData\chezmoi-theme-sync\lockscreen"
    $cspSub = "SOFTWARE\Microsoft\Windows\CurrentVersion\PersonalizationCSP"
    $applyLs = Join-Path $PSScriptRoot "apply-lockscreen-theme.ps1"

    $lsArgs = @{
        ConfigPath         = $activeCfgPath
        RepoRoot           = $RepoRoot
        ApplyClockStyler   = $true
        ApplyLogonPolicies = $true
    }
    if ($ClockStyle) { $lsArgs["ClockStyle"] = $ClockStyle }
    if ($UseNeutralClockColor) { $lsArgs["UseNeutralClockColor"] = $true }

    if ($DryRun) {
        Write-Output "DRY-RUN LOCKSCREEN: mkdir $lsDir + icacls (${TargetUser}:M, Everyone:RX, AppPackages:RX) + additive SetValue ACL on HKLM:\$cspSub"
        & $applyLs @lsArgs -DryRun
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

        # Apply active Lock Screen rendered wallpaper + Admin-only lock-screen-clock-styler + HKLM logon policies
        & $applyLs @lsArgs
    }
}

Write-Output "OK: Phase 3 one-time Admin setup complete."
exit 0
