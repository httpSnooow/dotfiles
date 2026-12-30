# =============================================================================
# PowerShell Profile — Rose Pine x Nebula (source: ~/.config/colors/palette.yaml)
# Compatível com Windows PowerShell 5.1 e PowerShell 7 (pwsh)
# Otimizado para startup rápido: early-exit non-interactive + cache de init + lazy-load
# =============================================================================

# Variáveis de ambiente dos CLIs (Rose Pine x Nebula)
$env:BAT_CONFIG_DIR = "$env:USERPROFILE\.config\bat"
$env:BAT_THEME = "Rose-Pine-Nebula"
$env:EZA_CONFIG_DIR = "$env:USERPROFILE\.config\eza"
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
    $script:__miseExe = "$env:USERPROFILE\scoop\apps\mise\current\bin\mise.exe"
    if (-not [System.IO.File]::Exists($script:__miseExe)) {
        $mcmd = Get-Command mise -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $script:__miseExe = if ($mcmd) { $mcmd.Source } else { $null }
    }
    $script:__atuinExe = "$env:USERPROFILE\scoop\apps\atuin\current\atuin.exe"
    if (-not [System.IO.File]::Exists($script:__atuinExe)) {
        $acmd = Get-Command atuin -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $script:__atuinExe = if ($acmd) { $acmd.Source } else { $null }
    }
    $script:__carapaceExe = "$env:USERPROFILE\scoop\apps\carapace-bin\current\carapace.exe"
    if (-not [System.IO.File]::Exists($script:__carapaceExe)) {
        $ccmd = Get-Command carapace -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $script:__carapaceExe = if ($ccmd) { $ccmd.Source } else { $null }
    }

    function script:__Test-MiseConfigInTree {
        param([string]$StartPath)
        if (-not $StartPath) { return $false }
        $dir = $StartPath
        $homeNorm = $env:USERPROFILE.TrimEnd('\', '/')
        for ($depth = 0; $depth -lt 12; $depth++) {
            foreach ($name in @('.mise.toml', 'mise.toml', '.mise.local.toml', 'mise.local.toml', '.tool-versions')) {
                if ([System.IO.File]::Exists([System.IO.Path]::Combine($dir, $name))) { return $true }
            }
            $trimmed = $dir.TrimEnd('\', '/')
            if ($trimmed.Equals($homeNorm, [System.StringComparison]::OrdinalIgnoreCase)) { break }
            $parent = [System.IO.Path]::GetDirectoryName($trimmed)
            if (-not $parent -or $parent -eq $dir) { break }
            $dir = $parent
        }
        return $false
    }

    function script:__Invoke-MiseHookEnv {
        if (-not $script:__miseExe) { return }
        if (-not $env:MISE_SHELL) { $env:MISE_SHELL = 'pwsh' }
        if (-not $env:__MISE_ORIG_PATH) { $env:__MISE_ORIG_PATH = $env:PATH }
        try {
            $miseOut = (& $script:__miseExe hook-env -s pwsh | Out-String)
            if (-not [string]::IsNullOrWhiteSpace($miseOut)) {
                Invoke-Expression $miseOut
            }
        } catch {}
    }

    function script:__Format-Osc7Cwd {
        param([string]$FsPath)
        if (-not $FsPath) { return "" }
        $norm = $FsPath.Replace('\', '/')
        $parts = $norm.Split('/')
        for ($i = 0; $i -lt $parts.Length; $i++) {
            if ($i -eq 0 -and $parts[$i] -match '^[A-Za-z]:$') { continue }
            $parts[$i] = [System.Uri]::EscapeDataString($parts[$i])
        }
        $esc = [char]27
        $bel = [char]7
        return "${esc}]7;file://localhost/$($parts -join '/')${bel}"
    }

    $global:__zoxide_oldpwd = $ExecutionContext.SessionState.Path.CurrentFileSystemLocation.ProviderPath
    $global:__mise_lastpwd = $null
    $global:__osc133CommandRan = $false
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
            # Lazy mise hook-env: 0ms fora de projetos com .mise.toml/.tool-versions
            if ($script:__miseExe -and $cwd.Provider.Name -eq 'FileSystem' -and $path -ne $global:__mise_lastpwd) {
                $global:__mise_lastpwd = $path
                if ((script:__Test-MiseConfigInTree $path) -or $env:__MISE_DIFF) {
                    script:__Invoke-MiseHookEnv
                }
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

            # Shell Integration: OSC 133 (A/B/D prompt/output zones) + OSC 7 (CWD para WezTerm splits/abas)
            $esc = [char]27
            $bel = [char]7
            $oscPrefix = ""
            if ($global:__osc133CommandRan) {
                $global:__osc133CommandRan = $false
                $oscPrefix += "${esc}]133;D;${lastExit}${bel}"
            }
            if ($cwd.Provider.Name -eq 'FileSystem') {
                $oscPrefix += (script:__Format-Osc7Cwd $path)
            }
            $global:LASTEXITCODE = $origExit
            if ($global:? -ne $origQ) {
                if ($origQ) { $null = 1 + 1 } else { Write-Error '' -ErrorAction 'Ignore' }
            }
            "${oscPrefix}${esc}]133;A${bel}${promptText}${esc}]133;B${bel}"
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

        # Atuin inline (sem New-Module/Import-Module: ~3ms vs ~163ms do atuin init; SQLite offline + binário direto)
        $script:__atuinActive = $false
        $script:__atuinHistoryId = $null
        if ($script:__atuinExe) {
            $env:ATUIN_POWERSHELL_PROMPT_OFFSET = "-1"
            if (-not $env:ATUIN_SESSION -or $env:ATUIN_PID -ne $PID) {
                $env:ATUIN_SESSION = if ([guid].GetMethod('CreateVersion7', [type[]]@())) {
                    [guid]::CreateVersion7().ToString('N')
                } else {
                    (& $script:__atuinExe uuid | Out-String).Trim()
                }
                $env:ATUIN_PID = $PID
            }
            $script:__atuinActive = $true

            function script:__Invoke-AtuinSearch {
                param([string]$ExtraArgs = "")
                $prevOutEnc = [System.Console]::OutputEncoding
                $tmpPath = [System.IO.Path]::GetTempFileName()
                $suggestion = ""
                $errOut = ""
                try {
                    [System.Console]::OutputEncoding = [System.Text.Encoding]::UTF8
                    $curLine = ""
                    [Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$curLine, [ref]$null)
                    $psi = New-Object System.Diagnostics.ProcessStartInfo($script:__atuinExe)
                    $psi.Arguments = "search -i --result-file `"$tmpPath`" $ExtraArgs"
                    $psi.UseShellExecute = $false
                    $psi.RedirectStandardError = $true
                    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
                    $psi.EnvironmentVariables["ATUIN_SHELL"] = "powershell"
                    $psi.EnvironmentVariables["ATUIN_QUERY"] = $curLine
                    $psi.WorkingDirectory = (Get-Location -PSProvider FileSystem).ProviderPath
                    $proc = [System.Diagnostics.Process]::Start($psi)
                    $errOut = $proc.StandardError.ReadToEnd().Trim()
                    $proc.WaitForExit()
                    if ([System.IO.File]::Exists($tmpPath)) {
                        $suggestion = [System.IO.File]::ReadAllText($tmpPath, [System.Text.Encoding]::UTF8).Trim()
                    }
                    if ($errOut) { Write-Host -ForegroundColor Red "Atuin: $errOut" }
                    $y = $Host.UI.RawUI.CursorPosition.Y + [int]$env:ATUIN_POWERSHELL_PROMPT_OFFSET
                    $y = [System.Math]::Max([System.Math]::Min($y, [System.Console]::BufferHeight - 1), 0)
                    [Microsoft.PowerShell.PSConsoleReadLine]::InvokePrompt($null, $y)
                    if ($suggestion -ne "") {
                        $acceptPrefix = "__atuin_accept__:"
                        $buf = ""
                        [Microsoft.PowerShell.PSConsoleReadLine]::GetBufferState([ref]$buf, [ref]$null)
                        if ($suggestion.StartsWith($acceptPrefix)) {
                            [Microsoft.PowerShell.PSConsoleReadLine]::Replace(0, $buf.Length, $suggestion.Substring($acceptPrefix.Length))
                            [Microsoft.PowerShell.PSConsoleReadLine]::AcceptLine()
                        } else {
                            [Microsoft.PowerShell.PSConsoleReadLine]::Replace(0, $buf.Length, $suggestion)
                        }
                    }
                } finally {
                    [System.Console]::OutputEncoding = $prevOutEnc
                    if ([System.IO.File]::Exists($tmpPath)) {
                        Remove-Item -LiteralPath $tmpPath -Force -ErrorAction SilentlyContinue
                    }
                }
            }

            Set-PSReadLineKeyHandler -Chord 'Ctrl+r' -BriefDescription 'Atuin Offline History Search' -ScriptBlock {
                script:__Invoke-AtuinSearch
            }
        } else {
            # Fallback: Ctrl+R direto via fzf.exe (~38ms vs ~442ms do Import-Module PSFzf; preserva 100% da UI de $env:FZF_DEFAULT_OPTS)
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
        }

        # PSConsoleHostReadLine unificado: Atuin history start/end + OSC 133;C (preexec) em 1 único wrapper
        $script:__prevReadLine = $Function:PSConsoleHostReadLine
        $script:__hasModernReadLine = ([Microsoft.PowerShell.PSConsoleReadLine]::ReadLine).OverloadDefinitions.Contains(
            "static string ReadLine(runspace runspace, System.Management.Automation.EngineIntrinsics engineIntrinsics, System.Threading.CancellationToken cancellationToken, System.Nullable[bool] lastRunStatus)"
        )
        function global:PSConsoleHostReadLine {
            $lastRunStatus = $?
            $lastNativeExit = $global:LASTEXITCODE
            $exitCode = if ($lastRunStatus) { 0 } elseif ($lastNativeExit) { $lastNativeExit } else { 1 }

            if ($script:__atuinActive -and $script:__atuinHistoryId) {
                try {
                    $histLast = Get-History -Count 1
                    $durArg = if ($histLast -and $histLast.Duration) { "--duration=$($histLast.Duration.Ticks * 100)" } else { "" }
                    $psi = New-Object System.Diagnostics.ProcessStartInfo($script:__atuinExe)
                    $psi.Arguments = "history end --hook --exit=$exitCode $durArg -- $($script:__atuinHistoryId)"
                    $psi.UseShellExecute = $false
                    $psi.CreateNoWindow = $true
                    [void][System.Diagnostics.Process]::Start($psi)
                } catch {} finally {
                    $script:__atuinHistoryId = $null
                }
            }

            Microsoft.PowerShell.Core\Set-StrictMode -Off
            $line = if ($script:__hasModernReadLine) {
                [Microsoft.PowerShell.PSConsoleReadLine]::ReadLine($Host.Runspace, $ExecutionContext, [System.Threading.CancellationToken]::None, $lastRunStatus)
            } elseif ($script:__prevReadLine) {
                & $script:__prevReadLine
            } else {
                ""
            }

            if (-not [string]::IsNullOrWhiteSpace($line)) {
                $global:__osc133CommandRan = $true
                [Console]::Write("$([char]27)]133;C$([char]7)")
                if ($script:__atuinActive) {
                    $prevCmd = $env:ATUIN_COMMAND_LINE
                    $prevSh  = $env:ATUIN_SHELL
                    try {
                        $env:ATUIN_COMMAND_LINE = $line
                        $env:ATUIN_SHELL = "powershell"
                        $script:__atuinHistoryId = (& $script:__atuinExe history start --hook --command-from-env | Out-String).Trim()
                    } catch {} finally {
                        if ($null -eq $prevCmd) { Remove-Item Env:ATUIN_COMMAND_LINE -ErrorAction SilentlyContinue } else { $env:ATUIN_COMMAND_LINE = $prevCmd }
                        if ($null -eq $prevSh)  { Remove-Item Env:ATUIN_SHELL -ErrorAction SilentlyContinue } else { $env:ATUIN_SHELL = $prevSh }
                    }
                }
            }

            $global:LASTEXITCODE = $lastNativeExit
            return $line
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

        # Ctrl+Alt+D: fuzzy cd na subárvore atual (Alt+C é reservado pelo GlazeWM)
        Set-PSReadLineKeyHandler -Chord 'Ctrl+Alt+d' -BriefDescription 'Fuzzy Directory Jump (fcd)' -ScriptBlock {
            [Microsoft.PowerShell.PSConsoleReadLine]::RevertLine()
            [Microsoft.PowerShell.PSConsoleReadLine]::Insert('fcd')
            [Microsoft.PowerShell.PSConsoleReadLine]::AcceptLine()
        }

        # Ctrl+Alt+F: live interactive ripgrep (rgi)
        Set-PSReadLineKeyHandler -Chord 'Ctrl+Alt+f' -BriefDescription 'Live Ripgrep Fuzzy Search (rgi)' -ScriptBlock {
            [Microsoft.PowerShell.PSConsoleReadLine]::RevertLine()
            [Microsoft.PowerShell.PSConsoleReadLine]::Insert('rgi')
            [Microsoft.PowerShell.PSConsoleReadLine]::AcceptLine()
        }
    }

    # Carapace — completion universal com custo mínimo no startup (1 registro único; gh/codex mantêm completers nativos)
    if ($script:__carapaceExe) {
        $env:CARAPACE_BRIDGES = 'zsh,fish,bash,inshellisense'
        $script:__carapaceCompleter = {
            param($wordToComplete, $commandAst, $cursorPosition)
            $elems = New-Object 'System.Collections.Generic.List[string]'
            foreach ($el in $commandAst.CommandElements) {
                if ($el.Extent.StartOffset -gt $cursorPosition) { break }
                $t = $el.Extent.Text
                if ($el.Extent.EndOffset -gt $cursorPosition) {
                    $t = $t.Substring(0, $t.Length - ($el.Extent.EndOffset - $cursorPosition))
                }
                if ($t.Length -gt 0 -and $t[0] -eq "'") { $t = $t.Substring(1) }
                if ($t.Length -gt 0 -and $t[$t.Length - 1] -eq "'") { $t = $t.Substring(0, $t.Length - 1) }
                if ($t.Length -eq 0) { $t = '""' }
                $elems.Add($t.Replace('`,', ','))
            }
            if ($elems.Count -eq 0) { return }
            $cmdName = $elems[0] -replace '\.exe$', ''
            $prevShell = $env:CARAPACE_SHELL
            $escChar = [char]27
            try {
                $env:CARAPACE_SHELL = 'powershell'
                $carapaceArgs = @($cmdName, 'powershell') + @($elems)
                if (-not $wordToComplete) { $carapaceArgs += '' }
                $rawJson = (& $script:__carapaceExe @carapaceArgs | Out-String)
                if ([string]::IsNullOrWhiteSpace($rawJson)) { return }
                $items = $rawJson | ConvertFrom-Json
                $results = foreach ($item in $items) {
                    $listText = if ($item.ListItemText) { $item.ListItemText.Replace('`e[', "${escChar}[") } else { $item.CompletionText }
                    $tipText  = if ($item.ToolTip) { $item.ToolTip.Replace('`e[', "${escChar}[") } else { ' ' }
                    [System.Management.Automation.CompletionResult]::new(
                        $item.CompletionText,
                        $listText,
                        [System.Management.Automation.CompletionResultType]::ParameterValue,
                        $tipText
                    )
                }
                if ($results) { return $results }
            } catch {} finally {
                if ($null -eq $prevShell) { Remove-Item Env:CARAPACE_SHELL -ErrorAction SilentlyContinue }
                else { $env:CARAPACE_SHELL = $prevShell }
            }
        }
        $__carapaceBaseCmds = @(
            '7z','ast-grep','atuin','bat','bun','cargo','chezmoi','code','curl','delta','difft','docker',
            'dotnet','dust','eza','fd','ffmpeg','flutter','fx','fzf','git','gitleaks','glazewm','glow','go',
            'hyperfine','java','jq','just','kubectl','lazydocker','lazygit','lazysql','micro',
            'mise','mpv','node','npm','npx','nvim','pip','pnpm','procs','pytest','python','rg',
            'rustc','rustup','scoop','scp','sd','ssh','starship','tar','tldr','uv','wezterm',
            'winget','xh','yarn','yazi','yq','yt-dlp','zoxide'
        )
        $__carapaceCmds = New-Object 'System.Collections.Generic.List[string]' ($__carapaceBaseCmds.Count * 2)
        foreach ($c in $__carapaceBaseCmds) {
            $__carapaceCmds.Add($c)
            $__carapaceCmds.Add("$c.exe")
        }
        Register-ArgumentCompleter -Native -CommandName ($__carapaceCmds.ToArray()) -ScriptBlock $script:__carapaceCompleter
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

# Project Sessionizer (p / pdev / pn): seletor fuzzy de projetos com preview eza + git
# Compatível com WezTerm --always-new-process (sem mux-server residente)
function p {
    param(
        [switch]$Dev,
        [switch]$NewWindow,
        [string]$Query = ""
    )
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    $candidates = New-Object 'System.Collections.Generic.List[string]'

    if ($script:__zoxideExe) {
        try {
            foreach ($line in (& $script:__zoxideExe query -l 2>$null)) {
                $d = $line.Trim()
                if ($d -and [System.IO.Directory]::Exists($d) -and $seen.Add($d)) {
                    $candidates.Add($d)
                }
            }
        } catch {}
    }

    $chezDir = [System.IO.Path]::Combine($env:USERPROFILE, ".local\share\chezmoi")
    if ([System.IO.Directory]::Exists($chezDir) -and $seen.Add($chezDir)) {
        $candidates.Add($chezDir)
    }
    foreach ($rootName in @("dev", "projects", "workspace", "Desktop")) {
        $rootPath = [System.IO.Path]::Combine($env:USERPROFILE, $rootName)
        if (-not [System.IO.Directory]::Exists($rootPath)) { continue }
        try {
            foreach ($sub in [System.IO.Directory]::EnumerateDirectories($rootPath)) {
                if ([System.IO.Directory]::Exists([System.IO.Path]::Combine($sub, ".git")) -and $seen.Add($sub)) {
                    $candidates.Add($sub)
                }
            }
        } catch {}
    }

    if ($candidates.Count -eq 0) { return }

    $fzfBin = if ($script:__fzfExe) { $script:__fzfExe } else { "fzf" }
    $ezaBin = if ($script:__ezaExe) { $script:__ezaExe } else { "eza" }
    $previewCmd = "`"$ezaBin`" --icons --tree --level=2 --color=always --group-directories-first {}"
    $fzfArgs = @(
        "--prompt=proj > "
        "--preview=$previewCmd"
        "--preview-window=right:50%:border-left"
        "--highlight-line"
    )
    if ($Query) { $fzfArgs += "--query=$Query" }
    $selected = $candidates | & $fzfBin @fzfArgs
    if (-not $selected) { return }

    $projName = [System.IO.Path]::GetFileName($selected.TrimEnd('\', '/'))
    if (-not $projName) { $projName = $selected }

    if ($NewWindow) {
        $wtGui = [System.IO.Path]::Combine($env:LOCALAPPDATA, "Programs\WezTerm\wezterm-gui.exe")
        if (-not [System.IO.File]::Exists($wtGui)) {
            $wtGui = [System.IO.Path]::Combine($env:USERPROFILE, "scoop\apps\wezterm\current\wezterm-gui.exe")
        }
        if ([System.IO.File]::Exists($wtGui)) {
            Start-Process -FilePath $wtGui -ArgumentList @("start", "--always-new-process", "--cwd", $selected)
            return
        }
    }

    if ($Dev -and $env:WEZTERM_PANE) {
        $wtCli = [System.IO.Path]::Combine($env:LOCALAPPDATA, "Programs\WezTerm\wezterm.exe")
        if (-not [System.IO.File]::Exists($wtCli)) { $wtCli = "wezterm" }
        try {
            $paneId = (& $wtCli cli spawn --cwd $selected 2>$null | Out-String).Trim()
            if ($paneId -match '^\d+$') {
                & $wtCli cli set-tab-title --pane-id $paneId $projName 2>$null | Out-Null
                & $wtCli cli split-pane --pane-id $paneId --right --percent 35 --cwd $selected 2>$null | Out-Null
                return
            }
        } catch {}
    }

    Set-Location -LiteralPath $selected
}
function pdev { p -Dev @args }
function pn   { p -NewWindow @args }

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

# Fuzzy directory jump na subárvore atual (fcd / Ctrl+Alt+D — Alt+C é reservado pelo GlazeWM)
function fcd {
    param([string]$Query = "")
    $fzfBin = if ($script:__fzfExe) { $script:__fzfExe } else { "fzf" }
    $ezaBin = if ($script:__ezaExe) { $script:__ezaExe } else { "eza" }
    $previewCmd = "`"$ezaBin`" --icons --tree --level=2 --color=always --group-directories-first {}"
    $fzfArgs = @(
        "--prompt=dir > "
        "--preview=$previewCmd"
        "--preview-window=right:50%:border-left"
        "--highlight-line"
    )
    if ($Query) { $fzfArgs += "--query=$Query" }
    $selected = fd --type d --hidden --exclude .git --exclude node_modules --exclude AppData --exclude scoop --exclude .cache --exclude target | & $fzfBin @fzfArgs
    if ($selected -and [System.IO.Directory]::Exists($selected)) {
        Set-Location -LiteralPath $selected
    }
}

# Live interactive ripgrep + bat preview abrindo exatamente na linha encontrada (rgi / Ctrl+Alt+F)
function rgi {
    param(
        [string]$Query = "",
        [switch]$Code
    )
    $fzfBin = if ($script:__fzfExe) { $script:__fzfExe } else { "fzf" }
    $batBin = if ($script:__batExe) { $script:__batExe } else { "bat" }
    $rgPrefix = "rg --column --line-number --no-heading --color=always --smart-case --glob !.git/* --glob !node_modules/* --glob !target/*"
    $previewCmd = "`"$batBin`" --style=numbers --color=always --highlight-line {2} {1}"
    $fzfArgs = @(
        "--ansi"
        "--disabled"
        "--delimiter=:"
        "--prompt=rg > "
        "--query=$Query"
        "--bind=start:reload:$rgPrefix {q} || rem"
        "--bind=change:reload:$rgPrefix {q} || rem"
        "--preview=$previewCmd"
        "--preview-window=right:55%:border-left:+{2}/2"
        "--highlight-line"
    )
    $selected = & $fzfBin @fzfArgs
    if (-not $selected) { return }
    # Formato rg: caminho:linha:coluna:texto (preserva drive Windows como C:\...)
    if ($selected -match '^((?:[A-Za-z]:)?[^:]+):(\d+):(\d+):') {
        $file = $Matches[1]
        $line = $Matches[2]
        if ($Code) {
            code --goto "${file}:${line}"
        } else {
            $ed = if ($env:EDITOR) { $env:EDITOR } else { "nvim" }
            & $ed "+$line" $file
        }
    }
}

# Git Worktree Manager fuzzy (gw): cria, alterna ou remove worktrees — ideal para agentes de IA em paralelo
function script:__Open-WezTermTarget {
    param(
        [Parameter(Mandatory = $true)][string]$TargetPath,
        [string]$Title = "",
        [switch]$Dev,
        [switch]$NewWindow
    )
    if (-not $Title) { $Title = [System.IO.Path]::GetFileName($TargetPath.TrimEnd('\', '/')) }
    if ($NewWindow) {
        $wtGui = [System.IO.Path]::Combine($env:LOCALAPPDATA, "Programs\WezTerm\wezterm-gui.exe")
        if (-not [System.IO.File]::Exists($wtGui)) {
            $wtGui = [System.IO.Path]::Combine($env:USERPROFILE, "scoop\apps\wezterm\current\wezterm-gui.exe")
        }
        if ([System.IO.File]::Exists($wtGui)) {
            Start-Process -FilePath $wtGui -ArgumentList @("start", "--always-new-process", "--cwd", $TargetPath)
            return $true
        }
    }
    if ($Dev -and $env:WEZTERM_PANE) {
        $wtCli = [System.IO.Path]::Combine($env:LOCALAPPDATA, "Programs\WezTerm\wezterm.exe")
        if (-not [System.IO.File]::Exists($wtCli)) { $wtCli = "wezterm" }
        try {
            $paneId = (& $wtCli cli spawn --cwd $TargetPath 2>$null | Out-String).Trim()
            if ($paneId -match '^\d+$') {
                & $wtCli cli set-tab-title --pane-id $paneId $Title 2>$null | Out-Null
                & $wtCli cli split-pane --pane-id $paneId --right --percent 35 --cwd $TargetPath 2>$null | Out-Null
                return $true
            }
        } catch {}
    }
    return $false
}

function gw {
    param(
        [string]$Add = "",
        [string]$Base = "",
        [switch]$Remove,
        [switch]$Force,
        [switch]$Dev,
        [switch]$NewWindow
    )
    $repoRoot = (& git rev-parse --show-toplevel 2>$null | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $repoRoot) {
        Write-Warning "gw: execute dentro de um repositório Git."
        return
    }
    $fzfBin = if ($script:__fzfExe) { $script:__fzfExe } else { "fzf" }

    if ($Add) {
        $commonGit = (& git rev-parse --git-common-dir 2>$null | Out-String).Trim()
        $mainRoot = if ([System.IO.Path]::IsPathRooted($commonGit)) {
            [System.IO.Path]::GetDirectoryName($commonGit.TrimEnd('\', '/'))
        } else {
            $repoRoot
        }
        $parentDir = [System.IO.Path]::GetDirectoryName($mainRoot)
        $repoName  = [System.IO.Path]::GetFileName($mainRoot)
        $safeBranch = ($Add -replace '[^A-Za-z0-9._-]+', '-').Trim('-')
        $wtBase = [System.IO.Path]::Combine($parentDir, "${repoName}-worktrees")
        $wtPath = [System.IO.Path]::Combine($wtBase, $safeBranch)
        if (-not [System.IO.Directory]::Exists($wtBase)) {
            [void][System.IO.Directory]::CreateDirectory($wtBase)
        }
        & git show-ref --verify --quiet "refs/heads/$Add" 2>$null
        $branchExists = ($LASTEXITCODE -eq 0)
        if ($branchExists) {
            & git worktree add $wtPath $Add
        } elseif ($Base) {
            & git worktree add -b $Add $wtPath $Base
        } else {
            & git worktree add -b $Add $wtPath
        }
        if ($LASTEXITCODE -ne 0) { return }
        if (-not (script:__Open-WezTermTarget -TargetPath $wtPath -Title "$repoName/$safeBranch" -Dev:$Dev -NewWindow:$NewWindow)) {
            Set-Location -LiteralPath $wtPath
        }
        return
    }

    $raw = & git worktree list --porcelain 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $raw) { return }
    $entries = New-Object 'System.Collections.Generic.List[object]'
    $curPath = ""; $curBranch = "(detached)"
    foreach ($ln in ($raw + @(""))) {
        if ($ln -match '^worktree (.+)$') {
            $curPath = $Matches[1].Trim()
            $curBranch = "(detached)"
        } elseif ($ln -match '^branch refs/heads/(.+)$') {
            $curBranch = $Matches[1].Trim()
        } elseif ($ln -eq "" -and $curPath) {
            $entries.Add([PSCustomObject]@{ Path = $curPath; Branch = $curBranch; IsMain = ($entries.Count -eq 0) })
            $curPath = ""
        }
    }

    if ($Remove) {
        $removable = @($entries | Where-Object { -not $_.IsMain })
        if ($removable.Count -eq 0) {
            Write-Host "gw: nenhuma worktree secundária para remover." -ForegroundColor Yellow
            return
        }
        $lines = $removable | ForEach-Object { "$($_.Branch)`t$($_.Path)" }
        $pick = $lines | & $fzfBin --delimiter="`t" --with-nth=1,2 --prompt="rm worktree > " --preview="git -C {2} status -sb && echo --- && git -C {2} log -n 6 --oneline --color=always" --preview-window="right:55%:border-left" --highlight-line
        if (-not $pick) { return }
        $targetPath = ($pick -split "`t", 2)[1]
        if ($Force) {
            & git worktree remove --force $targetPath
        } else {
            & git worktree remove $targetPath
        }
        if ($LASTEXITCODE -eq 0) { & git worktree prune }
        return
    }

    $lines = $entries | ForEach-Object {
        $tag = if ($_.IsMain) { "[main]" } else { "[wt]  " }
        "$tag $($_.Branch)`t$($_.Path)"
    }
    $pick = $lines | & $fzfBin --delimiter="`t" --with-nth=1,2 --prompt="worktree > " --preview="git -C {2} status -sb && echo --- && git -C {2} log -n 8 --oneline --color=always" --preview-window="right:55%:border-left" --highlight-line
    if (-not $pick) { return }
    $parts = $pick -split "`t", 2
    $targetPath = $parts[1]
    $label = ($parts[0] -replace '^\[[^\]]+\]\s*', '').Trim()
    if (-not (script:__Open-WezTermTarget -TargetPath $targetPath -Title $label -Dev:$Dev -NewWindow:$NewWindow)) {
        Set-Location -LiteralPath $targetPath
    }
}

# fzf-git helpers: branches (fgb), commits com delta (fgl) e stashes (fgs)
function fgb {
    $fzfBin = if ($script:__fzfExe) { $script:__fzfExe } else { "fzf" }
    $branches = & git branch --all --sort=-committerdate --format="%(refname:short)" 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $branches) { return }
    $pick = $branches | & $fzfBin --prompt="branch > " --preview="git log --oneline --graph --decorate --color=always -n 20 {}" --preview-window="right:60%:border-left" --highlight-line
    if (-not $pick) { return }
    $clean = $pick.Trim() -replace '^origin/', ''
    & git switch $clean
}

function fgl {
    $fzfBin = if ($script:__fzfExe) { $script:__fzfExe } else { "fzf" }
    $deltaExe = "$env:USERPROFILE\scoop\apps\delta\current\delta.exe"
    $deltaPart = if ([System.IO.File]::Exists($deltaExe)) { "| `"$deltaExe`" --paging=never" } else { "" }
    $pick = & git log --oneline --decorate --color=always -n 300 2>$null | & $fzfBin --ansi --no-sort --prompt="commit > " --preview="git show --color=always {1} $deltaPart" --preview-window="right:62%:border-left" --highlight-line
    if (-not $pick) { return }
    $hash = ($pick -split '\s+', 2)[0]
    if ($hash) {
        Set-Clipboard -Value $hash
        Write-Host "Copiado commit $hash" -ForegroundColor Cyan
        return $hash
    }
}

function fgs {
    param(
        [switch]$Apply,
        [switch]$Pop,
        [switch]$Drop
    )
    $fzfBin = if ($script:__fzfExe) { $script:__fzfExe } else { "fzf" }
    $deltaExe = "$env:USERPROFILE\scoop\apps\delta\current\delta.exe"
    $deltaPart = if ([System.IO.File]::Exists($deltaExe)) { "| `"$deltaExe`" --paging=never" } else { "" }
    $stashes = & git stash list 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $stashes) {
        Write-Host "fgs: nenhum stash neste repositório." -ForegroundColor Yellow
        return
    }
    $pick = $stashes | & $fzfBin --delimiter=":" --prompt="stash > " --preview="git stash show -p --color=always {1} $deltaPart" --preview-window="right:62%:border-left" --highlight-line
    if (-not $pick) { return }
    $ref = ($pick -split ':', 2)[0]
    if ($Pop)       { & git stash pop $ref }
    elseif ($Apply) { & git stash apply $ref }
    elseif ($Drop)  { & git stash drop $ref }
    else            { Write-Output $ref }
}

function caffeine {
    & python "$env:USERPROFILE\.config\yasb\status_badges.py" --toggle-caffeine @args
}

function circadian {
    & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\circadian_theme.ps1" @args
}

function scene {
    param([string]$Name = "")
    $flowExe = "$env:USERPROFILE\.glzr\flow\glazewm-flow.exe"
    $scenesPath = "$env:USERPROFILE\.glzr\flow\scenes.json"
    if (-not $Name -and [System.IO.File]::Exists($scenesPath)) {
        $fzfBin = if ($script:__fzfExe) { $script:__fzfExe } else { "fzf" }
        $raw = Get-Content -LiteralPath $scenesPath -Raw -Encoding UTF8 | ConvertFrom-Json
        $items = foreach ($p in $raw.PSObject.Properties) { "$($p.Name)`t$($p.Value.description)" }
        $pick = $items | & $fzfBin --delimiter="`t" --prompt="scene > " --highlight-line
        if (-not $pick) { return }
        $Name = ($pick -split "`t", 2)[0].Trim()
    }
    if ($Name -and [System.IO.File]::Exists($flowExe)) {
        & $flowExe scene $Name
    }
}

function pomo {
    param([string]$Action = "25")
    $flowExe = "$env:USERPROFILE\.glzr\flow\glazewm-flow.exe"
    if ($Action -eq "status") {
        & python "$env:USERPROFILE\.config\yasb\status_badges.py" --status-json
        return
    }
    if ([System.IO.File]::Exists($flowExe)) {
        & $flowExe pomo $Action
        if ($Action -in @("stop", "off", "clear")) {
            Write-Host "Pomodoro encerrado." -ForegroundColor Yellow
        } else {
            Write-Host "Pomodoro iniciado: ${Action}m (visível na YASB)." -ForegroundColor Cyan
        }
    }
}

# Etapa 8 — Segredos (age + sops), Backup 3-2-1 (restic) e Multi-Máquina opt-in (0 MB RAM em idle)
if (-not $env:SOPS_AGE_KEY_FILE) {
    $env:SOPS_AGE_KEY_FILE = "$env:USERPROFILE\.config\sops\age\keys.txt"
}
function secret-init   { & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\secret_tools.ps1" -Action Init @args }
function secret-status { & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\secret_tools.ps1" -Action Status @args }
function secret-edit   { param([Parameter(Mandatory)][string]$File) & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\secret_tools.ps1" -Action Edit -File $File }
function secret-run    { param([Parameter(Mandatory)][string]$File, [Parameter(ValueFromRemainingArguments)][string[]]$Cmd) & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\secret_tools.ps1" -Action Run -File $File -CommandArgs $Cmd }
function dots-backup   { & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\backup_dots.ps1" @args }
function dots-sync-tools { & pwsh -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\.local\share\chezmoi\scripts\multi_machine.ps1" @args }
