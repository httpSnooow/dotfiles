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

$script:__fzfExe = [System.IO.Path]::Combine($env:LOCALAPPDATA, "Microsoft\WinGet\Packages\junegunn.fzf_Microsoft.Winget.Source_8wekyb3d8bbwe\fzf.exe")
if (-not [System.IO.File]::Exists($script:__fzfExe)) { $script:__fzfExe = "fzf" }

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
}
