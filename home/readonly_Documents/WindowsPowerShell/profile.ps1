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
$__hasNonInteractiveFlag = $false
$__hasNoExitFlag = $false
$__hasExecFlag = $false
for ($i = 1; $i -lt $__cliArgs.Length; $i++) {
    switch -Exact ($__cliArgs[$i].ToLowerInvariant()) {
        '-noninteractive' { $__hasNonInteractiveFlag = $true }
        '-noexit'         { $__hasNoExitFlag = $true }
        '-command'        { $__hasExecFlag = $true }
        '-c'              { $__hasExecFlag = $true }
        '-file'           { $__hasExecFlag = $true }
        '-f'              { $__hasExecFlag = $true }
        '-encodedcommand' { $__hasExecFlag = $true }
        '-e'              { $__hasExecFlag = $true }
    }
}
$__isInteractiveTty = (
    $Host.Name -eq 'ConsoleHost' -and
    $env:TERM -ne 'dumb' -and
    -not [Console]::IsOutputRedirected -and
    -not [Console]::IsInputRedirected -and
    -not $__hasNonInteractiveFlag -and
    ($__hasNoExitFlag -or -not $__hasExecFlag)
)

# Clear-Host removido do startup (~19ms economizados; ConPTY novo já abre com buffer limpo)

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

# Safe-mode wrappers around chezmoi status/apply (aware of palette.local.json + corners.local.json)
function dots-status {
    $script = [System.IO.Path]::Combine($env:USERPROFILE, ".local\share\chezmoi\scripts\dotfiles-sync.ps1")
    if ([System.IO.File]::Exists($script)) {
        & $script -Action Status @args
    }
}

function dots-apply {
    $script = [System.IO.Path]::Combine($env:USERPROFILE, ".local\share\chezmoi\scripts\dotfiles-sync.ps1")
    if ([System.IO.File]::Exists($script)) {
        & $script -Action Apply @args
    }
}

function dots-doctor {
    $script = [System.IO.Path]::Combine($env:USERPROFILE, ".local\share\chezmoi\scripts\dots-doctor.ps1")
    if ([System.IO.File]::Exists($script)) {
        & $script @args
    }
}
