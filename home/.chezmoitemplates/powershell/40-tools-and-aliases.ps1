# Aliases modernos com binários diretos (sem shim do Scoop: economiza ~25-54ms por invocação)
$script:__ezaExe = "$env:USERPROFILE\scoop\apps\eza\current\eza.exe"
if (-not [System.IO.File]::Exists($script:__ezaExe)) { $script:__ezaExe = "eza" }
$script:__batExe = "$env:USERPROFILE\scoop\apps\bat\current\bat.exe"
if (-not [System.IO.File]::Exists($script:__batExe)) { $script:__batExe = "bat" }
$script:__microExe = "$env:USERPROFILE\scoop\apps\micro\current\micro.exe"
if (-not [System.IO.File]::Exists($script:__microExe)) { $script:__microExe = "micro" }
$script:__lgExe = "$env:USERPROFILE\scoop\apps\lazygit\current\lazygit.exe"
if (-not [System.IO.File]::Exists($script:__lgExe)) { $script:__lgExe = "lazygit" }
$script:__ldExe = "$env:USERPROFILE\scoop\apps\lazydocker\current\lazydocker.exe"
if (-not [System.IO.File]::Exists($script:__ldExe)) { $script:__ldExe = "lazydocker" }
$script:__ghExe = "$env:USERPROFILE\scoop\apps\gh\current\bin\gh.exe"
if (-not [System.IO.File]::Exists($script:__ghExe)) { $script:__ghExe = "gh" }
if (Test-Path Alias:ls) { Remove-Item Alias:ls -Force -ErrorAction SilentlyContinue }
function ls { & $script:__ezaExe --icons --group-directories-first @args }
function ll { & $script:__ezaExe -la --icons --git --group-directories-first @args }
function la { & $script:__ezaExe -a --icons --group-directories-first @args }
function lt { & $script:__ezaExe --tree --level=2 --icons --group-directories-first @args }

# Yazi wrapper (mantém o diretório ao sair)
function y {
    $tmp = [System.IO.Path]::GetTempFileName()
    try {
        yazi --cwd-file="$tmp" @args
        if (Test-Path -LiteralPath $tmp) {
            $cwd = [System.IO.File]::ReadAllText($tmp, [System.Text.Encoding]::UTF8).Trim()
            if (-not [string]::IsNullOrEmpty($cwd) -and $cwd -ne $PWD.Path) {
                Set-Location -LiteralPath $cwd
            }
        }
    } finally {
        if (Test-Path -LiteralPath $tmp) {
            Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
        }
    }
}

# Atalhos TUI (lazygit / lazydocker / gh-dash / posting / micro / codex) e busca rápida de arquivo com preview bat
function lg    { & $script:__lgExe @args }
function ld    { & $script:__ldExe @args }
function ghd   { & $script:__ghExe dash @args }
function api   { posting @args }
function db    { lazysql @args }
function mdv   { glow -p @args }
function dft   { git -c diff.external=difft diff @args }
function script:__Get-MicroOscOverride {
    $cfgRoot = if ($env:MICRO_CONFIG_HOME) { $env:MICRO_CONFIG_HOME } else { [System.IO.Path]::Combine($env:USERPROFILE, ".config", "micro") }
    $themePath = [System.IO.Path]::Combine($cfgRoot, "colorschemes", "rose-pine-nebula.micro")
    if (-not [System.IO.File]::Exists($themePath)) { return $null }
    try {
        $sr = [System.IO.File]::OpenText($themePath)
        try {
            for ($i = 0; $i -lt 4; $i++) {
                $line = $sr.ReadLine()
                if ($null -eq $line) { break }
                if ($line -match '^#\s*osc-override:\s*bg=#([0-9a-fA-F]{6})\s+fg=#([0-9a-fA-F]{6})\s+cursor=#([0-9a-fA-F]{6})\s*$') {
                    $bg = $Matches[1].ToLowerInvariant()
                    $fg = $Matches[2].ToLowerInvariant()
                    $cur = $Matches[3].ToLowerInvariant()
                    return @{
                        Bg     = "rgb:$($bg.Substring(0,2))/$($bg.Substring(2,2))/$($bg.Substring(4,2))"
                        Fg     = "rgb:$($fg.Substring(0,2))/$($fg.Substring(2,2))/$($fg.Substring(4,2))"
                        Cursor = "rgb:$($cur.Substring(0,2))/$($cur.Substring(2,2))/$($cur.Substring(4,2))"
                    }
                }
            }
        } finally {
            $sr.Dispose()
        }
    } catch {
    }
    return $null
}
function script:__Invoke-Micro {
    param([string[]]$MicroArgs)
    $prevWtSession = $env:WT_SESSION
    $hadWtSession = Test-Path Env:WT_SESSION
    $osc = if (-not [Console]::IsOutputRedirected) { script:__Get-MicroOscOverride } else { $null }
    $esc = [char]27
    $bel = [char]7
    try {
        # micro 2.x ativa fakecursor reverso no Windows quando WT_SESSION está ausente (ex.: WezTerm);
        # definir apenas no escopo do micro/pad preserva o cursor nativo colorido sem afetar o fetch.
        if (-not $hadWtSession) {
            $env:WT_SESSION = "wezterm"
        }
        # Pinta fundo/padding, tinta e cursor estilo Post-it somente quando o tema ativo do micro pede osc-override (ex.: Paper Minimal)
        if ($null -ne $osc) {
            [Console]::Write("${esc}]11;$($osc.Bg)${bel}${esc}]10;$($osc.Fg)${bel}${esc}]12;$($osc.Cursor)${bel}")
        }
        & $script:__microExe @MicroArgs
    } finally {
        if ($null -ne $osc) {
            [Console]::Write("${esc}]111${bel}${esc}]110${bel}${esc}]112${bel}")
        }
        if ($hadWtSession) {
            $env:WT_SESSION = $prevWtSession
        } else {
            Remove-Item Env:WT_SESSION -ErrorAction SilentlyContinue
        }
    }
}
function micro { script:__Invoke-Micro -MicroArgs $args }
function pad {
    if ($args.Count -eq 0) {
        $padDir = [System.IO.Path]::Combine($env:USERPROFILE, "Documents")
        if (-not [System.IO.Directory]::Exists($padDir)) {
            [void][System.IO.Directory]::CreateDirectory($padDir)
        }
        script:__Invoke-Micro -MicroArgs @([System.IO.Path]::Combine($padDir, "scratchpad.md"))
    } else {
        script:__Invoke-Micro -MicroArgs $args
    }
}
function cx    { codex @args }
function cxr   { codex resume @args }
function cxa   { codex agents @args }
function cxrev { codex review @args }

# Wrapper direto do mise (sem shim do Scoop + atualiza hook-env ao mudar versões/env)
function mise {
    $exe = if ($script:__miseExe) { $script:__miseExe } else { 'mise' }
    & $exe @args
    if ($args.Count -gt 0 -and $args[0] -in @('use', 'activate', 'deactivate', 'shell', 'set', 'unset')) {
        if ($args[0] -eq 'deactivate') {
            if ($env:__MISE_ORIG_PATH) { $env:PATH = $env:__MISE_ORIG_PATH }
            Remove-Item Env:__MISE_DIFF, Env:__MISE_SESSION -ErrorAction SilentlyContinue
        } elseif (Get-Command script:__Invoke-MiseHookEnv -ErrorAction SilentlyContinue) {
            script:__Invoke-MiseHookEnv
        }
    }
}
