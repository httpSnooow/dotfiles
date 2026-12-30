# PSReadLine Key Handlers (Atuin, fzf, OSC 133;C) & Universal Completions (Carapace, gh, codex)

if ($psrl) {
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
