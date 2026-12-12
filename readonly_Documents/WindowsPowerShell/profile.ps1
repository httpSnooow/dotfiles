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

    # Force Fastfetch to use YOUR config every time (bypass path confusion)
    if (Get-Command fastfetch -ErrorAction SilentlyContinue) {
        fastfetch -c "$env:USERPROFILE/.config/fastfetch/config.jsonc"
    }
}
