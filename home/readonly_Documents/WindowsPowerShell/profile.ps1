# Minimal profile: UTF-8 + default editor + interactive TTY detection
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
    # Evita spawn externo de chcp.com (~60ms): [Console]::InputEncoding/OutputEncoding já estão em UTF-8
    Clear-Host
}

# Fastfetch sob demanda (fora do startup para abrir o terminal mais rápido):
# PNG nativo no WezTerm; fallback em half-blocks nos demais terminais
function fetch {
    $ffExe = [System.IO.Path]::Combine($env:LOCALAPPDATA, "Microsoft\WinGet\Packages\Fastfetch-cli.Fastfetch_Microsoft.Winget.Source_8wekyb3d8bbwe\fastfetch.exe")
    if (-not [System.IO.File]::Exists($ffExe)) {
        $ffCmd = Get-Command fastfetch -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        $ffExe = if ($ffCmd) { $ffCmd.Source } else { $null }
    }
    if (-not $ffExe) { return }

    $ffDir = [System.IO.Path]::Combine($env:USERPROFILE, ".config\fastfetch")
    $ffConfig = [System.IO.Path]::Combine($ffDir, "config.jsonc")
    $ffPng = [System.IO.Path]::Combine($ffDir, "images\ghost.png")
    $ffHalfblock = [System.IO.Path]::Combine($ffDir, "ghost-halfblock.txt")

    if ($env:TERM_PROGRAM -eq 'WezTerm' -and -not $env:WT_SESSION -and [System.IO.File]::Exists($ffPng)) {
        & $ffExe -c $ffConfig @args
    } elseif ([System.IO.File]::Exists($ffHalfblock)) {
        & $ffExe -c $ffConfig --logo-type file-raw --logo $ffHalfblock --logo-width 0 --logo-height 0 --logo-padding-top 1 --logo-padding-left 2 --logo-padding-right 3 @args
    } else {
        & $ffExe -c $ffConfig --logo-type none @args
    }
}
