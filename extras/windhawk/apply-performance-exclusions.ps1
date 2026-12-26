#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Aplica exclusões globais de processos CLI/terminal/WM no Windhawk e exclusões opcionais no Windows Defender.
.DESCRIPTION
    Evita que mods GUI do Windhawk (Include="*") injetem 10+ DLLs em cada spawn de pwsh, starship, nvim,
    git, zoxide, triggers C do GlazeWM, WezTerm, Zebar, mousemaster e tacky-borders.
#>
param(
    [switch]$SkipDefender
)

$ErrorActionPreference = "Stop"

$excludeList = @(
    "pwsh.exe", "powershell.exe", "cmd.exe", "conhost.exe", "OpenConsole.exe", "chcp.com",
    "wezterm-gui.exe", "wezterm.exe", "nvim.exe", "git.exe", "git-remote-https.exe",
    "starship.exe", "zoxide.exe", "fzf.exe", "fd.exe", "rg.exe", "eza.exe", "bat.exe",
    "fastfetch.exe", "yazi.exe", "lazygit.exe", "lazydocker.exe", "gh.exe", "delta.exe",
    "magick.exe", "ffmpeg.exe", "ffprobe.exe", "7z.exe", "jq.exe", "codex.exe", "posting.exe",
    "wezterm-mux-server.exe", "glazewm-power-menu.exe", "glazewm-palette-switcher.exe", "pdftoppm.exe", "micro.exe", "mpv.exe", "sioyek.exe",
    "node.exe", "python.exe", "python3.exe", "uv.exe", "cargo.exe", "rustc.exe", "gcc.exe", "csc.exe",
    "glazewm.exe", "glazewm-watcher.exe", "glazewm-auto-tiling.exe", "glazewm-focus-trail.exe",
    "glazewm-smart-focus.exe", "glazewm-smart-focus-send.exe", "glazewm-scratchpad.exe",
    "glazewm-scratchpad-send.exe", "glazewm-window-animations.exe", "glazewm-window-animations-send.exe",
    "glazewm-wezterm-launcher.exe", "tacky-borders.exe", "yasb.exe", "mousemaster.exe",
    "kanata_windows_gui_winIOv2_x64.exe", "AutoHideMouseCursor.exe", "everything.exe",
    "zen.exe", "msedgewebview2.exe", "file.exe", "agy.exe",
    "Code.exe", "Cursor.exe", "Antigravity.exe",
    "Flow.Launcher.exe", "QuickLook.exe", "copyq.exe", "flameshot.exe",
    "RadeonSoftware.exe", "AMDRSSrcExt.exe", "AMDRSServ.exe",
    "PowerToys.exe", "PowerToys.QuickAccess.exe", "PowerToys.ColorPickerUI.exe", "PowerToys.PowerOCR.exe"
) -join "|"

$engineSettings = "HKLM:\SOFTWARE\Windhawk\Engine\Settings"
if (Test-Path $engineSettings) {
    Set-ItemProperty -Path $engineSettings -Name "Exclude" -Value $excludeList -Type String
    Write-Host "[OK] Windhawk Engine\Settings\Exclude atualizado ($($excludeList.Split('|').Count) processos)." -ForegroundColor Green
} else {
    Write-Warning "Chave $engineSettings não encontrada."
}

$pfsMod = "HKLM:\SOFTWARE\Windhawk\Engine\Mods\prevent-focus-stealing"
if (Test-Path $pfsMod) {
    Set-ItemProperty -Path $pfsMod -Name "Include" -Value "electron.exe|brave.exe|chrome.exe" -Type String
    Write-Host "[OK] prevent-focus-stealing restringido a electron.exe|brave.exe|chrome.exe." -ForegroundColor Green
}

if (-not $SkipDefender) {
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
            Write-Host "[OK] Defender exclusion adicionada: $p" -ForegroundColor Green
        } catch {
            Write-Warning "Não foi possível adicionar exclusão no Defender para '$p': $($_.Exception.Message)"
        }
    }
}

Write-Host "`nReinicie o Windhawk (ou faça logoff/restart do serviço Windhawk) para descarregar DLLs dos processos já abertos." -ForegroundColor Cyan
