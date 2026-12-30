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
$env:TCELL_TRUECOLOR = "enable"
$env:FZF_DEFAULT_OPTS = @(
    "--color=fg:#908caa,bg:#0c0b0f,hl:#bea3c7"
    "--color=fg+:#f8f2f5,bg:#1a1720,hl+:#c4a7e7"
    "--color=border:#26222f,header:#31748f,gutter:#0c0b0f"
    "--color=spinner:#f6c177,info:#9ccfd8"
    "--color=pointer:#c4a7e7,marker:#eb6f92,prompt:#bea3c7"
    "--border=rounded --height=45% --layout=reverse --margin=1 --padding=1"
    "--prompt='λ ' --pointer='❯' --marker='✓'"
) -join " "
$env:FZF_DEFAULT_COMMAND = "fd --type f --hidden --exclude .git --exclude AppData --exclude scoop --exclude .local --exclude .cache --exclude .cargo --exclude .rustup --exclude .vscode --exclude node_modules"

# Early-exit em shells não-interativos (economiza ~80-100ms em subshells/scripts)
$__isInteractive = if ($null -ne $__isInteractiveTty) {
    $__isInteractiveTty
} else {
    ($Host.Name -eq 'ConsoleHost' -and $env:TERM -ne 'dumb' -and -not [Console]::IsOutputRedirected -and -not [Console]::IsInputRedirected)
}
if (-not $__isInteractive) {
    return
}

if ($__isInteractiveTty -or ($null -eq $__isInteractiveTty -and $env:TERM -ne 'dumb' -and -not [Console]::IsOutputRedirected)) {
    # Resolve caminhos diretos de starship e zoxide sem dot-source externo (economiza ~110-135ms no startup)
    $script:__starshipExe = [System.IO.Path]::Combine($env:LOCALAPPDATA, "Microsoft\WinGet\Packages\Starship.Starship_Microsoft.Winget.Source_8wekyb3d8bbwe\starship.exe")
    if (-not [System.IO.File]::Exists($script:__starshipExe)) {
        $scmd = Get-Command starship -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $script:__starshipExe = if ($scmd) { $scmd.Source } else { $null }
    }
    $script:__zoxideExe = [System.IO.Path]::Combine($env:LOCALAPPDATA, "Microsoft\WinGet\Packages\ajeetdsouza.zoxide_Microsoft.Winget.Source_8wekyb3d8bbwe\zoxide.exe")
    if (-not [System.IO.File]::Exists($script:__zoxideExe)) {
        $zcmd = Get-Command zoxide -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $script:__zoxideExe = if ($zcmd) { $zcmd.Source } else { $null }
    }

    $global:__zoxide_oldpwd = $ExecutionContext.SessionState.Path.CurrentFileSystemLocation.ProviderPath
    if ($script:__starshipExe) {
        $env:VIRTUAL_ENV_DISABLE_PROMPT = 1
        $env:STARSHIP_SHELL = if ($PSVersionTable.PSVersion.Major -gt 5) { 'pwsh' } else { 'powershell' }
        $env:STARSHIP_SESSION_KEY = [Guid]::NewGuid().ToString('N').Substring(0, 16)
        function global:prompt {
            $origQ = $global:?
            $origExit = $global:LASTEXITCODE
            $cwd = $ExecutionContext.SessionState.Path.CurrentLocation
            $path = $cwd.ProviderPath
            # Zoxide hook assíncrono (fire-and-forget: 0ms de bloqueio no prompt após cd)
            if ($script:__zoxideExe -and $cwd.Provider.Name -eq 'FileSystem' -and $path -ne $global:__zoxide_oldpwd) {
                $global:__zoxide_oldpwd = $path
                try {
                    $psi = New-Object System.Diagnostics.ProcessStartInfo($script:__zoxideExe)
                    $psi.UseShellExecute = $false
                    $psi.CreateNoWindow = $true
                    $psi.Arguments = 'add -- "' + $path.Replace('"', '\"') + '"'
                    [void][System.Diagnostics.Process]::Start($psi)
                } catch {}
            }
            $providerPrefix = "$($cwd.Provider.ModuleName)\$($cwd.Provider.Name)::"
            $logicalPath = if ($cwd.Path.StartsWith($providerPrefix)) { $cwd.Path.Substring($providerPrefix.Length) } else { $cwd.Path }
            $lastExit = 0
            $argsList = New-Object 'System.Collections.Generic.List[string]' 8
            $argsList.Add('prompt')
            $argsList.Add("--path=$path")
            $argsList.Add("--logical-path=$logicalPath")
            $argsList.Add("--terminal-width=$($Host.UI.RawUI.WindowSize.Width)")
            if ($lastCmd = Get-History -Count 1) {
                if (-not $origQ) {
                    $lastErrLine = try { ($global:error[0] | Where-Object { $null -ne $_ } | Select-Object -ExpandProperty InvocationInfo).Line } catch { $null }
                    $lastExit = if ($null -ne $lastErrLine -and $lastCmd.CommandLine -eq $lastErrLine) { 1 } else { $origExit }
                }
                $dur = [math]::Round(($lastCmd.EndExecutionTime - $lastCmd.StartExecutionTime).TotalMilliseconds)
                $argsList.Add("--cmd-duration=$dur")
            }
            $argsList.Add("--status=$lastExit")
            $promptText = (& $script:__starshipExe @argsList | Out-String)
            if ($promptText.EndsWith("`r`n")) { $promptText = $promptText.Substring(0, $promptText.Length - 2) }
            elseif ($promptText.EndsWith("`n")) { $promptText = $promptText.Substring(0, $promptText.Length - 1) }
            $global:LASTEXITCODE = $origExit
            if ($global:? -ne $origQ) {
                if ($origQ) { $null = 1 + 1 } else { Write-Error '' -ErrorAction 'Ignore' }
            }
            $promptText
        }
    }
    if ($script:__zoxideExe) {
        function global:z {
            if ($args.Length -eq 0) { Set-Location -LiteralPath ~; return }
            if ($args.Length -eq 1 -and ($args[0] -eq '-' -or $args[0] -eq '+')) { Set-Location -Path $args[0]; return }
            if ($args.Length -eq 1 -and [System.IO.Directory]::Exists($args[0])) { Set-Location -LiteralPath $args[0]; return }
            $cur = $ExecutionContext.SessionState.Path.CurrentFileSystemLocation.ProviderPath
            $res = if ($cur) { & $script:__zoxideExe query --exclude $cur -- @args } else { & $script:__zoxideExe query -- @args }
            if ($LASTEXITCODE -eq 0 -and $res) { Set-Location -LiteralPath $res }
        }
        function global:zi {
            $res = & $script:__zoxideExe query -i -- @args
            if ($LASTEXITCODE -eq 0 -and $res) { Set-Location -LiteralPath $res }
        }
    }

    # PSReadLine — cores Rose Pine x Nebula (já carregado no pwsh interativo; evita varrer disco com -ListAvailable)
    $psrl = Get-Module PSReadLine
    if (-not $psrl) {
        Import-Module PSReadLine -ErrorAction SilentlyContinue
        $psrl = Get-Module PSReadLine
    }
    if ($psrl) {
        $esc = [char]27
        $psrlColors = @{
            Command                = '#9ccfd8'
            Parameter              = '#bea3c7'
            Operator               = '#908caa'
            Variable               = '#c4a7e7'
            String                 = '#f6c177'
            Number                 = '#f6c177'
            Type                   = '#9ccfd8'
            Comment                = '#6e6a86'
            Keyword                = '#31748f'
            Error                  = '#eb6f92'
            Selection              = "$esc[48;2;38;34;47m"
            Default                = '#f8f2f5'
        }
        if ($psrl.Version -ge [version]'2.2.0') {
            $psrlColors['InlinePrediction'] = '#6e6a86'
            $psrlColors['ListPrediction'] = '#bea3c7'
            $psrlColors['ListPredictionSelected'] = "$esc[48;2;38;34;47m"
            Set-PSReadLineOption -PredictionSource History -PredictionViewStyle InlineView -BellStyle None -ContinuationPrompt "$esc[90m∙$esc[0m " -ExtraPromptLineCount 1 -Colors $psrlColors
        } else {
            Set-PSReadLineOption -BellStyle None -ContinuationPrompt "$esc[90m∙$esc[0m " -ExtraPromptLineCount 1 -Colors $psrlColors
        }
        Set-PSReadLineKeyHandler -Key UpArrow -Function HistorySearchBackward
        Set-PSReadLineKeyHandler -Key DownArrow -Function HistorySearchForward
        Set-PSReadLineKeyHandler -Key Tab -Function MenuComplete
        Set-PSReadLineKeyHandler -Chord 'Ctrl+d' -Function DeleteCharOrExit
        if ($psrl.Version -ge [version]'2.2.0') {
            Set-PSReadLineKeyHandler -Key F2 -Function SwitchPredictionView
        }

        $script:__fzfExe = [System.IO.Path]::Combine($env:LOCALAPPDATA, "Microsoft\WinGet\Packages\junegunn.fzf_Microsoft.Winget.Source_8wekyb3d8bbwe\fzf.exe")
        if (-not [System.IO.File]::Exists($script:__fzfExe)) { $script:__fzfExe = "fzf" }

        # Ctrl+R direto via fzf.exe (~38ms vs ~442ms do Import-Module PSFzf; preserva 100% da UI de $env:FZF_DEFAULT_OPTS)
        Set-PSReadLineKeyHandler -Chord 'Ctrl+r' -BriefDescription 'Fast fzf Reverse History' -ScriptBlock {
            param($key, $arg)
            $histFile = (Get-PSReadLineOption).HistorySavePath
            if (-not [System.IO.File]::Exists($histFile)) { return }
            $line = $null; $cursor = $null
            [Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$line, [ref]$cursor)
            $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::Ordinal)
            $lines = [System.IO.File]::ReadAllLines($histFile)
            $unique = New-Object 'System.Collections.Generic.List[string]' $lines.Length
            for ($i = $lines.Length - 1; $i -ge 0; $i--) {
                if ($lines[$i] -and $seen.Add($lines[$i])) { $unique.Add($lines[$i]) }
            }
            $sel = $unique | & $script:__fzfExe --scheme=history --no-sort --highlight-line --bind=ctrl-r:toggle-sort,ctrl-z:ignore --query="$line"
            [Microsoft.PowerShell.PSConsoleReadLine]::InvokePrompt()
            if ($sel) {
                [Microsoft.PowerShell.PSConsoleReadLine]::Replace(0, $line.Length, $sel)
            }
        }
        # Ctrl+T direto via fzf.exe + FZF_DEFAULT_COMMAND (zero Import-Module PSFzf; preserva 100% da UI de $env:FZF_DEFAULT_OPTS)
        Set-PSReadLineKeyHandler -Chord 'Ctrl+t' -BriefDescription 'Fast fzf File Picker' -ScriptBlock {
            param($key, $arg)
            $sel = & $script:__fzfExe --multi --highlight-line
            [Microsoft.PowerShell.PSConsoleReadLine]::InvokePrompt()
            if ($sel) {
                $joined = ($sel | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }) -join ' '
                [Microsoft.PowerShell.PSConsoleReadLine]::Insert($joined)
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
            $cxVer   = $PSVersionTable.PSVersion.Major
            $cxCache = [System.IO.Path]::Combine($env:LOCALAPPDATA, "pwsh-cache", "codex-completion-v$cxVer.ps1")
            $cxMeta  = [System.IO.Path]::Combine($env:LOCALAPPDATA, "pwsh-cache", "codex-completion-v$cxVer.ps1.meta")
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
