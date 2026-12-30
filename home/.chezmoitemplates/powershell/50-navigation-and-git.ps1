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
