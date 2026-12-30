#Requires -Version 5.1
<#
.SYNOPSIS
    Aplica exclusões globais de processos CLI/terminal/WM no Windhawk (zero-UAC após
    setup-windhawk-ctl-acl.ps1) e exclusões opcionais no Windows Defender (Admin).
.DESCRIPTION
    Evita que mods GUI do Windhawk (Include="*") injetem 10+ DLLs em cada spawn de pwsh, starship, nvim,
    git, zoxide, triggers C do GlazeWM, WezTerm, mousemaster e tacky-borders.
#>
param(
    [switch]$SkipDefender,
    [string]$RegistryRoot = "HKLM:\SOFTWARE\Windhawk\Engine",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

. (Join-Path $PSScriptRoot "windhawk-common.ps1")

$excludeArray = @(
    "pwsh.exe", "powershell.exe", "cmd.exe", "conhost.exe", "OpenConsole.exe", "chcp.com",
    "wezterm-gui.exe", "wezterm.exe", "WindowsTerminal.exe", "wt.exe", "nvim.exe", "git.exe", "git-remote-https.exe",
    "starship.exe", "zoxide.exe", "fzf.exe", "fd.exe", "rg.exe", "eza.exe", "bat.exe", "btop.exe",
    "fastfetch.exe", "yazi.exe", "lazygit.exe", "lazydocker.exe", "gh.exe", "delta.exe", "chezmoi.exe",
    "magick.exe", "ffmpeg.exe", "ffprobe.exe", "7z.exe", "jq.exe", "sg.exe", "ast-grep.exe", "fx.exe", "gitleaks.exe", "age.exe", "age-keygen.exe", "sops.exe", "restic.exe", "codex.exe", "claude.exe", "posting.exe",
    "wezterm-mux-server.exe", "glazewm-daemon.exe", "glazewm-daemon-watch.exe", "glazewm-power-menu.exe", "glazewm-palette-switcher.exe", "glazewm-workspace-overview.exe", "glazewm-workspace-overview-send.exe", "glazewm-osd.exe", "glazewm-inactive-dim.exe", "glazewm-idle-daemon.exe", "glazewm-flow.exe", "glazewm-control-center.exe", "glazewm-wallpaper-transition.exe", "pdftoppm.exe", "micro.exe", "mpv.exe", "sioyek.exe",
    "node.exe", "python.exe", "python3.exe", "pytest.exe", "uv.exe", "cargo.exe", "rustc.exe", "gcc.exe", "csc.exe",
    "glazewm.exe", "glazewm-watcher.exe", "glazewm-auto-tiling.exe", "glazewm-focus-trail.exe",
    "glazewm-smart-focus.exe", "glazewm-smart-focus-send.exe", "glazewm-scratchpad.exe",
    "glazewm-scratchpad-send.exe", "glazewm-window-animations.exe", "glazewm-window-animations-send.exe",
    "glazewm-wezterm-launcher.exe", "tacky-borders.exe", "yasb.exe", "mousemaster.exe",
    "kanata_windows_gui_winIOv2_x64.exe", "AutoHideMouseCursor.exe", "everything.exe",
    "zen.exe", "msedgewebview2.exe", "file.exe", "agy.exe",
    "Code.exe", "Cursor.exe", "Antigravity.exe", "Discord.exe", "obs64.exe",
    "Flow.Launcher.exe", "QuickLook.exe", "copyq.exe", "flameshot.exe",
    "wallpaper64.exe", "wallpaperservice32.exe",
    "RadeonSoftware.exe", "AMDRSSrcExt.exe", "AMDRSServ.exe", "cncmd.exe",
    "vgtray.exe", "vgc.exe", "vgm.exe", "RiotClientServices.exe", "RiotClientUx.exe",
    "RiotClientUxRender.exe", "RiotClientCrashHandler.exe",
    "LeagueClient.exe", "LeagueClientUx.exe", "LeagueClientUxRender.exe", "League of Legends.exe",
    "VALORANT.exe", "VALORANT-Win64-Shipping.exe",
    "steam.exe", "steamwebhelper.exe", "cs2.exe", "quakelive_steam.exe", "Brawlhalla.exe", "FPSAimTrainer.exe",
    "EasyAntiCheat.exe", "EasyAntiCheat_EOS.exe", "BEService.exe",
    "sihost.exe", "RuntimeBroker.exe", "UserOOBEBroker.exe", "CrossDeviceResume.exe", "TextInputHost.exe",
    "PowerToys.exe", "PowerToys.QuickAccess.exe", "PowerToys.ColorPickerUI.exe", "PowerToys.PowerOCR.exe"
)
$excludeList = $excludeArray -join "|"
$pfsInclude = "electron.exe|brave.exe|chrome.exe"
$edbfsInclude = "explorer.exe"

$rootInfo = Split-WindhawkRegistryPath $RegistryRoot
$engineSettingsSub = "$($rootInfo.SubPath)\Settings"
$pfsSub = "$($rootInfo.SubPath)\Mods\prevent-focus-stealing"
$edbfsSub = "$($rootInfo.SubPath)\Mods\explorer-details-better-file-sizes"
$rwValueRights = [System.Security.AccessControl.RegistryRights]::QueryValues `
    -bor [System.Security.AccessControl.RegistryRights]::SetValue

if ($DryRun) {
    Write-Output "DRY-RUN PERF-EXCLUSIONS: root=$RegistryRoot excludeCount=$($excludeArray.Count) pfsInclude=$pfsInclude"
    exit 0
}

if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $engineSettingsSub) {
    $ek = $null
    try {
        try {
            $ek = $rootInfo.Hive.OpenSubKey(
                $engineSettingsSub,
                [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
                $rwValueRights
            )
        } catch [System.UnauthorizedAccessException], [System.Security.SecurityException] {
            throw "Permission denied updating '$engineSettingsSub'. Run extras\windhawk\setup-windhawk-ctl-acl.ps1 as Admin once (or run this script elevated)."
        }
        $ek.SetValue("Exclude", $excludeList, [Microsoft.Win32.RegistryValueKind]::String)
        Write-Output "OK: Windhawk Engine\Settings\Exclude atualizado ($($excludeArray.Count) processos)."
    } finally {
        if ($ek) { $ek.Close() }
    }
} else {
    Write-Output "WARN: Chave $RegistryRoot\Settings não encontrada."
}

if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $pfsSub) {
    $pk = $null
    try {
        try {
            $pk = $rootInfo.Hive.OpenSubKey(
                $pfsSub,
                [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
                $rwValueRights
            )
        } catch [System.UnauthorizedAccessException], [System.Security.SecurityException] {
            throw "Permission denied updating '$pfsSub'. Run extras\windhawk\setup-windhawk-ctl-acl.ps1 as Admin once (or run this script elevated)."
        }
        $pk.SetValue("Include", $pfsInclude, [Microsoft.Win32.RegistryValueKind]::String)
        Write-Output "OK: prevent-focus-stealing restringido a $pfsInclude."
    } finally {
        if ($pk) { $pk.Close() }
    }
}

if (Test-WindhawkSubKeyExists -RootInfo $rootInfo -SubPath $edbfsSub) {
    $ekMod = $null
    try {
        try {
            $ekMod = $rootInfo.Hive.OpenSubKey(
                $edbfsSub,
                [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree,
                $rwValueRights
            )
        } catch [System.UnauthorizedAccessException], [System.Security.SecurityException] {
            throw "Permission denied updating '$edbfsSub'. Run extras\windhawk\setup-windhawk-ctl-acl.ps1 as Admin once (or run this script elevated)."
        }
        $ekMod.SetValue("Include", $edbfsInclude, [Microsoft.Win32.RegistryValueKind]::String)
        Write-Output "OK: explorer-details-better-file-sizes restringido a $edbfsInclude."
    } finally {
        if ($ekMod) { $ekMod.Close() }
    }
}

if (-not $SkipDefender) {
    if (-not (Test-WindhawkIsAdministrator)) {
        Write-Output "WARN: Windows Defender exclusions skipped (requires Administrator; Windhawk exclusions already applied zero-UAC). Pass -SkipDefender to silence."
    } else {
        $defenderPaths = @(
            "$env:USERPROFILE\.glzr",
            "$env:USERPROFILE\scoop",
            "$env:LOCALAPPDATA\nvim-data",
            "$env:LOCALAPPDATA\pwsh-cache",
            "$env:USERPROFILE\Documents\PowerShell",
            "$env:USERPROFILE\Documents\WindowsPowerShell",
            "$env:LOCALAPPDATA\Programs\WezTerm",
            "$env:LOCALAPPDATA\Microsoft\WinGet\Packages",
            "$env:LOCALAPPDATA\Microsoft\WinGet\Links"
        ) | Where-Object { Test-Path $_ }

        foreach ($p in $defenderPaths) {
            try {
                Add-MpPreference -ExclusionPath $p -ErrorAction Stop
                Write-Output "OK: Defender exclusion adicionada: $p"
            } catch {
                Write-Output "WARN: Não foi possível adicionar exclusão no Defender para '$p': $($_.Exception.Message)"
            }
        }
    }
}

Write-Output "INFO: Novos processos respeitam as exclusões imediatamente; reinicie o Windhawk se quiser descarregar DLLs de processos já abertos."
exit 0
