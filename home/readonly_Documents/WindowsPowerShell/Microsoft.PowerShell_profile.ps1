# =============================================================================
# PowerShell Profile — Rose Pine x Nebula (source: ~/.config/colors/palette.yaml)
# Compatível com Windows PowerShell 5.1 e PowerShell 7 (pwsh)
# Otimizado para startup rápido: early-exit non-interactive + cache de init + lazy-load
# =============================================================================

# Variáveis de ambiente dos CLIs (Rose Pine x Nebula)
$env:BAT_CONFIG_DIR = "$env:USERPROFILE\.config\bat"
$env:BAT_THEME = "Rose-Pine-Nebula"
$env:GH_DASH_CONFIG = "$env:USERPROFILE\.config\gh-dash\config.yml"
$env:MICRO_CONFIG_HOME = "$env:USERPROFILE\.config\micro"
$env:MICRO_TRUECOLOR = "1"
$env:FZF_DEFAULT_OPTS = @(
    "--color=fg:#bdae93,bg:#1d2021,hl:#fe8019"
    "--color=fg+:#ebdbb2,bg:#282828,hl+:#d3869b"
    "--color=border:#3c3836,header:#b8bb26,gutter:#1d2021"
    "--color=spinner:#fabd2f,info:#83a598"
    "--color=pointer:#d3869b,marker:#fb4934,prompt:#fe8019"
    "--border=rounded --height=45% --layout=reverse --margin=1 --padding=1"
    "--prompt='λ ' --pointer='❯' --marker='✓'"
) -join " "
$env:FZF_DEFAULT_COMMAND = "fd --type f --hidden --follow --exclude .git"

# Early-exit em shells não-interativos (economiza ~80-100ms em subshells/scripts)
$__isInteractive = if ($null -ne $__isInteractiveTty) {
    $__isInteractiveTty
} else {
    ($Host.Name -eq 'ConsoleHost' -and $env:TERM -ne 'dumb' -and -not [Console]::IsOutputRedirected -and -not [Console]::IsInputRedirected)
}
if (-not $__isInteractive) {
    return
}

function script:__Resolve-CachedInit {
    param(
        [string]$Name,
        [string]$CacheDir,
        [scriptblock]$Generate,
        [string]$WatchFile = ""
    )
    $ver = $PSVersionTable.PSVersion.Major
    $cacheFile = [System.IO.Path]::Combine($CacheDir, "$Name-v$ver.ps1")
    $metaFile  = [System.IO.Path]::Combine($CacheDir, "$Name-v$ver.meta")
    $needsRegen = $true
    $watchTicks = if ($WatchFile -and [System.IO.File]::Exists($WatchFile)) {
        [System.IO.File]::GetLastWriteTimeUtc($WatchFile).Ticks.ToString()
    } else { "0" }

    if ([System.IO.File]::Exists($cacheFile) -and [System.IO.File]::Exists($metaFile)) {
        $meta = [System.IO.File]::ReadAllText($metaFile).Split('|')
        if ($meta.Length -eq 3 -and [System.IO.File]::Exists($meta[0])) {
            $ticks = [System.IO.File]::GetLastWriteTimeUtc($meta[0]).Ticks.ToString()
            if ($ticks -eq $meta[1] -and $watchTicks -eq $meta[2]) {
                $needsRegen = $false
            }
        }
    }

    if ($needsRegen) {
        $cmd = Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $cmd) { return $null }
        if (-not [System.IO.Directory]::Exists($CacheDir)) {
            [void][System.IO.Directory]::CreateDirectory($CacheDir)
        }
        $script = (& $Generate $cmd.Source | Out-String)
        if (-not [string]::IsNullOrWhiteSpace($script)) {
            $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
            [System.IO.File]::WriteAllText($cacheFile, $script, $utf8NoBom)
            $ticks = [System.IO.File]::GetLastWriteTimeUtc($cmd.Source).Ticks.ToString()
            [System.IO.File]::WriteAllText($metaFile, "$($cmd.Source)|$ticks|$watchTicks", $utf8NoBom)
        } else {
            return $null
        }
    }

    return $cacheFile
}

if ($__isInteractiveTty -or ($null -eq $__isInteractiveTty -and $env:TERM -ne 'dumb' -and -not [Console]::IsOutputRedirected)) {
    $__pwshCacheDir = [System.IO.Path]::Combine($env:LOCALAPPDATA, "pwsh-cache")
    $__starshipCfg = if ($env:STARSHIP_CONFIG) { $env:STARSHIP_CONFIG } else { [System.IO.Path]::Combine($env:USERPROFILE, ".config", "starship.toml") }

    # Starship prompt (cacheado sem New-Module: ~56ms vs ~137ms no startup; zero subprocessos no boot)
    # anterior: (& $exe init powershell --print-full-init | Out-String) dentro de New-Module starship
    $__starshipCache = __Resolve-CachedInit -Name "starship" -CacheDir $__pwshCacheDir -WatchFile $__starshipCfg -Generate {
        param($exe)
        $oldTerm = $env:TERM
        try {
            if ([string]::IsNullOrEmpty($env:TERM) -or $env:TERM -eq 'dumb') {
                $env:TERM = 'xterm-256color'
            }
            $cont = (& $exe prompt --continuation | Out-String).TrimEnd("`r", "`n")
        } finally {
            $env:TERM = $oldTerm
        }
        $escapedCont = if (-not [string]::IsNullOrEmpty($cont)) {
            $cont.Replace('`', '``').Replace('"', '`"').Replace('$', '`$').Replace([string][char]27, '$([char]27)')
        } else { '' }
        $safeExe = $exe.Replace("'", "''")
        $shellName = if ($PSVersionTable.PSVersion.Major -gt 5) { 'pwsh' } else { 'powershell' }
        @"
`$env:VIRTUAL_ENV_DISABLE_PROMPT = 1
`$env:STARSHIP_SHELL = '$shellName'
`$env:STARSHIP_SESSION_KEY = [Guid]::NewGuid().ToString('N').Substring(0, 16)
$(if ($escapedCont) { "Set-PSReadLineOption -ContinuationPrompt `"$escapedCont`"" })
function global:prompt {
    `$origQ = `$global:?
    `$origExit = `$global:LASTEXITCODE
    try {
        if (Test-Path function:Invoke-Starship-PreCommand) { Invoke-Starship-PreCommand }
    } catch {}
    `$cwd = `$ExecutionContext.SessionState.Path.CurrentLocation
    `$path = `$cwd.ProviderPath
    `$providerPrefix = "`$(`$cwd.Provider.ModuleName)\`$(`$cwd.Provider.Name)::"
    `$logicalPath = if (`$cwd.Path.StartsWith(`$providerPrefix)) { `$cwd.Path.Substring(`$providerPrefix.Length) } else { `$cwd.Path }
    `$lastExit = 0
    `$argsList = [System.Collections.Generic.List[string]]::new(8)
    `$argsList.Add('prompt')
    `$argsList.Add("--path=`$path")
    `$argsList.Add("--logical-path=`$logicalPath")
    `$argsList.Add("--terminal-width=`$(`$Host.UI.RawUI.WindowSize.Width)")
    if (`$lastCmd = Get-History -Count 1) {
        if (-not `$origQ) {
            `$lastErrLine = try { (`$global:error[0] | Where-Object { `$null -ne `$_ } | Select-Object -ExpandProperty InvocationInfo).Line } catch { `$null }
            `$lastExit = if (`$null -ne `$lastErrLine -and `$lastCmd.CommandLine -eq `$lastErrLine) { 1 } else { `$origExit }
        }
        `$dur = [math]::Round((`$lastCmd.EndExecutionTime - `$lastCmd.StartExecutionTime).TotalMilliseconds)
        `$argsList.Add("--cmd-duration=`$dur")
    }
    `$argsList.Add("--status=`$lastExit")
    `$promptText = (& '$safeExe' @argsList | Out-String)
    if (`$promptText.EndsWith("`r`n")) { `$promptText = `$promptText.Substring(0, `$promptText.Length - 2) }
    elseif (`$promptText.EndsWith("`n")) { `$promptText = `$promptText.Substring(0, `$promptText.Length - 1) }
    Set-PSReadLineOption -ExtraPromptLineCount (`$promptText.Split("`n").Length - 1)
    `$global:LASTEXITCODE = `$origExit
    if (`$global:? -ne `$origQ) {
        if (`$origQ) { `$null = 1 + 1 } else { Write-Error '' -ErrorAction 'Ignore' }
    }
    `$promptText
}
"@
    }
    if ($__starshipCache) { . $__starshipCache }

    # Zoxide (cacheado)
    $__zoxideCache = __Resolve-CachedInit -Name "zoxide" -CacheDir $__pwshCacheDir -Generate {
        param($exe)
        & $exe init powershell
    }
    if ($__zoxideCache) { . $__zoxideCache }

    # PSReadLine — cores Rose Pine x Nebula (já carregado no pwsh interativo; evita varrer disco com -ListAvailable)
    $psrl = Get-Module PSReadLine
    if (-not $psrl) {
        Import-Module PSReadLine -ErrorAction SilentlyContinue
        $psrl = Get-Module PSReadLine
    }
    if ($psrl) {
        $esc = [char]27
        $psrlColors = @{
            Command                = '#83a598'
            Parameter              = '#fe8019'
            Operator               = '#bdae93'
            Variable               = '#d3869b'
            String                 = '#fabd2f'
            Number                 = '#fabd2f'
            Type                   = '#83a598'
            Comment                = '#928374'
            Keyword                = '#b8bb26'
            Error                  = '#fb4934'
            Selection              = "$esc[48;2;60;56;54m"
            Default                = '#ebdbb2'
        }
        if ($psrl.Version -ge [version]'2.2.0') {
            $psrlColors['InlinePrediction'] = '#928374'
            $psrlColors['ListPrediction'] = '#fe8019'
            $psrlColors['ListPredictionSelected'] = "$esc[48;2;60;56;54m"
            Set-PSReadLineOption -PredictionSource History -PredictionViewStyle InlineView -BellStyle None -Colors $psrlColors
        } else {
            Set-PSReadLineOption -BellStyle None -Colors $psrlColors
        }
        Set-PSReadLineKeyHandler -Key UpArrow -Function HistorySearchBackward
        Set-PSReadLineKeyHandler -Key DownArrow -Function HistorySearchForward

        # PSFzf (lazy-load no primeiro Ctrl+R ou Ctrl+T para economizar ~375ms no startup)
        Set-PSReadLineKeyHandler -Chord 'Ctrl+r' -BriefDescription 'Lazy PSFzf Reverse History' -ScriptBlock {
            param($key, $arg)
            Import-Module PSFzf -Global -ErrorAction SilentlyContinue
            if (Get-Command Set-PsFzfOption -ErrorAction SilentlyContinue) {
                Set-PsFzfOption -PSReadlineChordProvider 'Ctrl+t' -PSReadlineChordReverseHistory 'Ctrl+r'
                Invoke-FzfPsReadlineHandlerHistory
            }
        }
        Set-PSReadLineKeyHandler -Chord 'Ctrl+t' -BriefDescription 'Lazy PSFzf Provider' -ScriptBlock {
            param($key, $arg)
            Import-Module PSFzf -Global -ErrorAction SilentlyContinue
            if (Get-Command Set-PsFzfOption -ErrorAction SilentlyContinue) {
                Set-PsFzfOption -PSReadlineChordProvider 'Ctrl+t' -PSReadlineChordReverseHistory 'Ctrl+r'
                Invoke-FzfPsReadlineHandlerProvider
            }
        }
    }

    # Autocomplete nativo do GitHub CLI (gh) — lazy-load no primeiro `gh <Tab>`
    Register-ArgumentCompleter -CommandName 'gh' -ScriptBlock {
        param($wordToComplete, $commandAst, $cursorPosition)
        if (-not $global:__ghCompletionLoaded) {
            $global:__ghCompletionLoaded = $true
            $ghCache = [System.IO.Path]::Combine($env:LOCALAPPDATA, "pwsh-cache", "gh-completion.ps1")
            $ghMeta  = [System.IO.Path]::Combine($env:LOCALAPPDATA, "pwsh-cache", "gh-completion.meta")
            $needGh  = $true
            if ([System.IO.File]::Exists($ghCache) -and [System.IO.File]::Exists($ghMeta)) {
                $m = [System.IO.File]::ReadAllText($ghMeta).Split('|')
                if ($m.Length -eq 2 -and [System.IO.File]::Exists($m[0]) -and
                    [System.IO.File]::GetLastWriteTimeUtc($m[0]).Ticks.ToString() -eq $m[1]) {
                    $needGh = $false
                }
            }
            if ($needGh) {
                $ghCmd = Get-Command gh -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
                if ($ghCmd) {
                    $dir = [System.IO.Path]::GetDirectoryName($ghCache)
                    if (-not [System.IO.Directory]::Exists($dir)) { [void][System.IO.Directory]::CreateDirectory($dir) }
                    $txt = (& $ghCmd.Source completion -s powershell | Out-String)
                    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
                    [System.IO.File]::WriteAllText($ghCache, $txt, $utf8NoBom)
                    $ticks = [System.IO.File]::GetLastWriteTimeUtc($ghCmd.Source).Ticks.ToString()
                    [System.IO.File]::WriteAllText($ghMeta, "$($ghCmd.Source)|$ticks", $utf8NoBom)
                }
            }
            if ([System.IO.File]::Exists($ghCache)) {
                $code = [System.IO.File]::ReadAllText($ghCache)
                # Define funções auxiliares e __ghCompleterBlock no escopo global para chamadas seguintes
                $code = $code -replace '(?m)^function __gh_debug', 'function global:__gh_debug' `
                              -replace '(?m)^filter __gh_escapeStringWithSpecialChars', 'filter global:__gh_escapeStringWithSpecialChars' `
                              -replace '\[scriptblock\]\$\{__ghCompleterBlock\}', '[scriptblock]$global:__ghCompleterBlock'
                Invoke-Expression $code
            }
        }
        if ($null -ne $global:__ghCompleterBlock) {
            & $global:__ghCompleterBlock $wordToComplete $commandAst $cursorPosition
        }
    }

    # Autocomplete nativo do Codex CLI — lazy-load no primeiro `codex <Tab>`
    Register-ArgumentCompleter -Native -CommandName 'codex' -ScriptBlock {
        param($wordToComplete, $commandAst, $cursorPosition)
        if (-not $global:__codexCompletionLoaded) {
            $global:__codexCompletionLoaded = $true
            $cxCache = [System.IO.Path]::Combine($env:LOCALAPPDATA, "pwsh-cache", "codex-completion.ps1")
            $cxMeta  = [System.IO.Path]::Combine($env:LOCALAPPDATA, "pwsh-cache", "codex-completion.meta")
            $cxCmd   = Get-Command codex -ErrorAction SilentlyContinue | Select-Object -First 1
            $needCx  = $true
            if ($cxCmd -and [System.IO.File]::Exists($cxCache) -and [System.IO.File]::Exists($cxMeta)) {
                $m = [System.IO.File]::ReadAllText($cxMeta).Split('|')
                if ($m.Length -eq 2 -and [System.IO.File]::Exists($m[0]) -and
                    [System.IO.File]::GetLastWriteTimeUtc($m[0]).Ticks.ToString() -eq $m[1]) {
                    $needCx = $false
                }
            }
            if ($needCx -and $cxCmd) {
                $dir = [System.IO.Path]::GetDirectoryName($cxCache)
                if (-not [System.IO.Directory]::Exists($dir)) { [void][System.IO.Directory]::CreateDirectory($dir) }
                $txt = (& codex completion powershell | Out-String)
                if (-not [string]::IsNullOrWhiteSpace($txt)) {
                    $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
                    [System.IO.File]::WriteAllText($cxCache, $txt, $utf8NoBom)
                    $ticks = [System.IO.File]::GetLastWriteTimeUtc($cxCmd.Source).Ticks.ToString()
                    [System.IO.File]::WriteAllText($cxMeta, "$($cxCmd.Source)|$ticks", $utf8NoBom)
                }
            }
            if ([System.IO.File]::Exists($cxCache)) {
                $code = [System.IO.File]::ReadAllText($cxCache)
                $code = $code -replace "Register-ArgumentCompleter -Native -CommandName 'codex' -ScriptBlock \{", '$global:__codexCompleterBlock = {'
                Invoke-Expression $code
            }
        }
        if ($null -ne $global:__codexCompleterBlock) {
            & $global:__codexCompleterBlock $wordToComplete $commandAst $cursorPosition
        }
    }
}

# Aliases modernos com eza direto (sem shim do Scoop: ~16ms vs ~38ms)
$script:__ezaExe = "$env:USERPROFILE\scoop\apps\eza\current\eza.exe"
if (-not [System.IO.File]::Exists($script:__ezaExe)) { $script:__ezaExe = "eza" }
$script:__batExe = "$env:USERPROFILE\scoop\apps\bat\current\bat.exe"
if (-not [System.IO.File]::Exists($script:__batExe)) { $script:__batExe = "bat" }
$script:__microExe = "$env:USERPROFILE\scoop\apps\micro\current\micro.exe"
if (-not [System.IO.File]::Exists($script:__microExe)) { $script:__microExe = "micro" }
if (Test-Path Alias:ls) { Remove-Item Alias:ls -Force -ErrorAction SilentlyContinue }
function ls { & $script:__ezaExe --icons --group-directories-first @args }
function ll { & $script:__ezaExe -la --icons --git --group-directories-first @args }
function la { & $script:__ezaExe -a --icons --group-directories-first @args }
function lt { & $script:__ezaExe --tree --level=2 --icons --group-directories-first @args }

# Yazi wrapper (mantém o diretório ao sair)
function y {
    $tmp = [System.IO.Path]::GetTempFileName()
    yazi --cwd-file="$tmp" @args
    if (Test-Path -Path $tmp) {
        $cwd = Get-Content -Path $tmp -Raw
        if ($cwd -ne "" -and $cwd -ne $PWD.Path) {
            Set-Location -Path $cwd
        }
        Remove-Item -Path $tmp
    }
}

# Atalhos TUI (lazygit / lazydocker / gh-dash / posting / micro / codex) e busca rápida de arquivo com preview bat
function lg    { lazygit @args }
function ld    { lazydocker @args }
function ghd   { gh dash @args }
function api   { posting @args }
function pad {
    $prevWtSession = $env:WT_SESSION
    $hadWtSession = Test-Path Env:WT_SESSION
    try {
        # micro 2.x ativa fakecursor reverso no Windows quando WT_SESSION está ausente (ex.: WezTerm);
        # definir apenas no escopo do pad preserva o cursor nativo colorido do WezTerm sem afetar o fetch.
        if (-not $hadWtSession) {
            $env:WT_SESSION = "wezterm"
        }
        if ($args.Count -eq 0) {
            $padDir = [System.IO.Path]::Combine($env:USERPROFILE, "Documents")
            if (-not [System.IO.Directory]::Exists($padDir)) {
                [void][System.IO.Directory]::CreateDirectory($padDir)
            }
            & $script:__microExe ([System.IO.Path]::Combine($padDir, "scratchpad.md"))
        } else {
            & $script:__microExe @args
        }
    } finally {
        if ($hadWtSession) {
            $env:WT_SESSION = $prevWtSession
        } else {
            Remove-Item Env:WT_SESSION -ErrorAction SilentlyContinue
        }
    }
}
function cx    { codex @args }
function cxr   { codex resume @args }
function cxa   { codex agents @args }
function cxrev { codex review @args }

function ff {
    param([switch]$Code)
    $preview = "`"$script:__batExe`" --style=numbers --color=always --line-range=:200 {}"
    # Usa streaming nativo do fzf via FZF_DEFAULT_COMMAND (fd) sem bloquear/bufferizar no PowerShell
    $selected = fzf --preview $preview --preview-window="right:55%:border-left"
    if ($selected) {
        if ($Code) {
            code $selected
        } else {
            & $env:EDITOR $selected
        }
    }
}
