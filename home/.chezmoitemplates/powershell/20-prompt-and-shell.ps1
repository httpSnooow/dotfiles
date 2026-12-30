# Prompt & Shell Integration (Starship, Zoxide, lazy Mise, OSC 133/7)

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
