# =============================================================================
# PowerShell Profile — Rose Pine x Nebula (source: ~/.config/colors/palette.yaml)
# Compatível com Windows PowerShell 5.1 e PowerShell 7 (pwsh)
# =============================================================================
#
# === VERSAO ANTERIOR (descomente este bloco e comente o resto para voltar) ===
# if ($__isInteractiveTty -or ($null -eq $__isInteractiveTty -and $env:TERM -ne 'dumb' -and -not [Console]::IsOutputRedirected)) {
#     if (Get-Command starship -ErrorAction SilentlyContinue) {
#         Invoke-Expression (&starship init powershell)
#     }
#
#     if (Get-Module -ListAvailable -Name PSFzf) {
#         Import-Module PSFzf
#         Set-PsFzfOption -EnableKeybinding
#     }
# }
#
# function y {
#     $tmp = [System.IO.Path]::GetTempFileName()
#     yazi --cwd-file="$tmp" @args
#     if (Test-Path -Path $tmp) {
#         $cwd = Get-Content -Path $tmp -Raw
#         if ($cwd -ne "" -and $cwd -ne $PWD.Path) {
#             Set-Location -Path $cwd
#         }
#         Remove-Item -Path $tmp
#     }
# }
# =============================================================================

# Variáveis de ambiente dos CLIs (Rose Pine x Nebula)
# anterior: BAT_CONFIG_DIR / FZF_DEFAULT_OPTS não eram definidos no profile
$env:BAT_CONFIG_DIR = "$env:USERPROFILE\.config\bat"
$env:BAT_THEME = "Rose-Pine-Nebula"
$env:GH_DASH_CONFIG = "$env:USERPROFILE\.config\gh-dash\config.yml"
$env:FZF_DEFAULT_OPTS = @(
    "--color=fg:#908caa,bg:#0c0b0f,hl:#bea3c7"
    "--color=fg+:#f8f2f5,bg+:#1a1720,hl+:#c4a7e7"
    "--color=border:#26222f,header:#31748f,gutter:#0c0b0f"
    "--color=spinner:#f6c177,info:#9ccfd8"
    "--color=pointer:#c4a7e7,marker:#eb6f92,prompt:#bea3c7"
    "--border=rounded --height=45% --layout=reverse --margin=1 --padding=1"
    "--prompt='λ ' --pointer='❯' --marker='✓'"
) -join " "

if (Get-Command fd -ErrorAction SilentlyContinue) {
    $env:FZF_DEFAULT_COMMAND = "fd --type f --hidden --follow --exclude .git"
}

if ($__isInteractiveTty -or ($null -eq $__isInteractiveTty -and $env:TERM -ne 'dumb' -and -not [Console]::IsOutputRedirected)) {
    # Starship prompt
    if (Get-Command starship -ErrorAction SilentlyContinue) {
        Invoke-Expression (&starship init powershell)
    }

    # Zoxide (anterior: não inicializado)
    if (Get-Command zoxide -ErrorAction SilentlyContinue) {
        Invoke-Expression (& { (zoxide init powershell | Out-String) })
    }

    # PSReadLine — cores Rose Pine x Nebula (anterior: cores padrão do Windows)
    if (Get-Module -ListAvailable -Name PSReadLine) {
        Import-Module PSReadLine -ErrorAction SilentlyContinue
        $psrl = Get-Module PSReadLine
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
        if ($psrl -and $psrl.Version -ge [version]'2.2.0') {
            $psrlColors['InlinePrediction'] = '#6e6a86'
            $psrlColors['ListPrediction'] = '#bea3c7'
            $psrlColors['ListPredictionSelected'] = "$esc[48;2;38;34;47m"
            Set-PSReadLineOption -PredictionSource History -PredictionViewStyle InlineView -BellStyle None -Colors $psrlColors
        } else {
            Set-PSReadLineOption -BellStyle None -Colors $psrlColors
        }
        Set-PSReadLineKeyHandler -Key UpArrow -Function HistorySearchBackward
        Set-PSReadLineKeyHandler -Key DownArrow -Function HistorySearchForward
    }

    # PSFzf (Ctrl+R histórico, Ctrl+T arquivos)
    if (Get-Module -ListAvailable -Name PSFzf) {
        Import-Module PSFzf
        Set-PsFzfOption -PSReadlineChordProvider 'Ctrl+t' -PSReadlineChordReverseHistory 'Ctrl+r'
    }

    # Autocomplete nativo do GitHub CLI (gh)
    if (Get-Command gh -ErrorAction SilentlyContinue) {
        Invoke-Expression -Command $(gh completion -s powershell | Out-String)
    }
}

# Aliases modernos com eza (anterior: ls -> Get-ChildItem padrão do PowerShell)
if (Get-Command eza -ErrorAction SilentlyContinue) {
    Remove-Item Alias:ls -Force -ErrorAction SilentlyContinue
    function ls { eza --icons --group-directories-first @args }
    function ll { eza -la --icons --git --group-directories-first @args }
    function la { eza -a --icons --group-directories-first @args }
    function lt { eza --tree --level=2 --icons --group-directories-first @args }
}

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

# Atalhos TUI (lazygit / lazydocker / gh-dash / posting) e busca rápida de arquivo com preview bat
if (Get-Command lazygit -ErrorAction SilentlyContinue) {
    function lg { lazygit @args }
}

if (Get-Command lazydocker -ErrorAction SilentlyContinue) {
    function ld { lazydocker @args }
}

if (Get-Command gh -ErrorAction SilentlyContinue) {
    function ghd { gh dash @args }
}

if (Get-Command posting -ErrorAction SilentlyContinue) {
    function api { posting @args }
}

function ff {
    param([switch]$Code)
    if (-not (Get-Command fzf -ErrorAction SilentlyContinue)) {
        Write-Warning "fzf não encontrado no PATH."
        return
    }
    $preview = if (Get-Command bat -ErrorAction SilentlyContinue) {
        "bat --style=numbers --color=always --line-range=:200 {}"
    } else {
        "type {}"
    }
    $files = if (Get-Command fd -ErrorAction SilentlyContinue) {
        fd --type f --hidden --follow --exclude .git
    } else {
        Get-ChildItem -File -Recurse -Name
    }
    $selected = $files | fzf --preview $preview --preview-window="right:55%:border-left"
    if ($selected) {
        if ($Code) {
            code $selected
        } else {
            & $env:EDITOR $selected
        }
    }
}
