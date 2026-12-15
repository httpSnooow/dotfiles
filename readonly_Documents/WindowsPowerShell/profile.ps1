# Minimal profile: UTF-8 + default editor + Fastfetch (interactive TTY only)
try {
    [Console]::InputEncoding  = [System.Text.Encoding]::UTF8
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.UTF8Encoding]::new($false)
} catch {}

if (-not $env:EDITOR) {
    $env:EDITOR = "nvim"
}

$__cliArgs = [Environment]::GetCommandLineArgs()
$__isInteractiveTty = (
    $Host.Name -eq 'ConsoleHost' -and
    $env:TERM -ne 'dumb' -and
    -not [Console]::IsOutputRedirected -and
    -not [Console]::IsInputRedirected -and
    -not ($__cliArgs -match '^-NonInteractive$') -and
    (($__cliArgs -match '^-NoExit$') -or -not ($__cliArgs -match '^-(Command|c|File|f|EncodedCommand|e)$'))
)

if ($__isInteractiveTty) {
    try { chcp 65001 > $null } catch {}
    Clear-Host

    # Fastfetch: PNG nativo no WezTerm; fallback em half-blocks Rosé Pine nos demais terminais (ex: VS Code)
    # === VERSAO ANTERIOR (backup do config em ~/.config/fastfetch/config.backup.jsonc) ===
    # if (Get-Command fastfetch -ErrorAction SilentlyContinue) {
    #     fastfetch -c "$env:USERPROFILE/.config/fastfetch/config.jsonc"
    # }
    if (Get-Command fastfetch -ErrorAction SilentlyContinue) {
        $ffDir = Join-Path $env:USERPROFILE ".config\fastfetch"
        $ffConfig = Join-Path $ffDir "config.jsonc"
        $ffPng = Join-Path $ffDir "images\ghost.png"
        $ffHalfblock = Join-Path $ffDir "ghost-halfblock.txt"

        if ($env:TERM_PROGRAM -eq 'WezTerm' -and -not $env:WT_SESSION -and -not $env:NVIM -and (Test-Path $ffPng)) {
            fastfetch -c $ffConfig
        } elseif (Test-Path $ffHalfblock) {
            fastfetch -c $ffConfig --logo-type file-raw --logo $ffHalfblock --logo-width 0 --logo-height 0 --logo-padding-top 1 --logo-padding-left 2 --logo-padding-right 3
        } else {
            fastfetch -c $ffConfig --logo-type none
        }
    }
}
