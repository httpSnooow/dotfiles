#Requires -Version 5.1
<#
.SYNOPSIS
    Safe-mode wrapper around `chezmoi status` / `chezmoi apply` aware of out-of-git
    palette (`palette.local.json`) and corner (`corners.local.json`) runtime overlays.
#>
param(
    [ValidateSet("Apply", "Status")]
    [string]$Action = "Apply",
    [string]$RepoRoot = "",
    [string]$HomeDir = "",
    [switch]$Force,
    [Alias("v")]
    [switch]$VerboseApply,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
try {
    $utf8Console = New-Object System.Text.UTF8Encoding($false)
    [Console]::OutputEncoding = $utf8Console
    [Console]::InputEncoding = $utf8Console
} catch {
}

if (-not $RepoRoot) {
    $RepoRoot = Split-Path -Parent $PSScriptRoot
}
$syncScript = Join-Path $RepoRoot "scripts\sync_palette.py"
$cornersScript = Join-Path $RepoRoot "scripts\sync_corners.py"

function Invoke-Capture {
    param(
        [Parameter(Mandatory = $true)][string]$Exe,
        [string[]]$Arguments = @(),
        [string]$StdinText = $null
    )
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Exe
    $psi.Arguments = (($Arguments | ForEach-Object {
        if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ }
    }) -join ' ')
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.RedirectStandardInput = ($null -ne $StdinText)
    $psi.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $psi.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $psi.CreateNoWindow = $true

    $proc = [System.Diagnostics.Process]::Start($psi)
    try {
        if ($null -ne $StdinText) {
            $utf8 = New-Object System.Text.UTF8Encoding($false)
            $writer = New-Object System.IO.StreamWriter($proc.StandardInput.BaseStream, $utf8)
            $writer.Write($StdinText)
            $writer.Flush()
            $writer.Close()
        }
        $errTask = $proc.StandardError.ReadToEndAsync()
        $stdout = $proc.StandardOutput.ReadToEnd()
        $proc.WaitForExit()
        $stderr = $errTask.GetAwaiter().GetResult()
        return @{
            ExitCode = $proc.ExitCode
            Stdout   = $stdout
            Stderr   = $stderr
        }
    } finally {
        $proc.Dispose()
    }
}

$chezmoiCmd = Get-Command chezmoi -ErrorAction SilentlyContinue
if (-not $chezmoiCmd) {
    [Console]::Error.WriteLine("chezmoi not found on PATH.")
    exit 1
}

$statusRes = Invoke-Capture -Exe $chezmoiCmd.Source -Arguments @("status", "--exclude", "scripts")
if ($statusRes.ExitCode -ne 0) {
    $err = if ($statusRes.Stderr.Trim()) { $statusRes.Stderr.Trim() } else { $statusRes.Stdout.Trim() }
    [Console]::Error.WriteLine("chezmoi status failed: $err")
    exit 1
}

$classifyArgs = @($syncScript, "--root", $RepoRoot)
if ($HomeDir) { $classifyArgs += @("--home", $HomeDir) }
$classifyArgs += @("--classify-status")

$clsRes = Invoke-Capture -Exe "python" -Arguments $classifyArgs -StdinText $statusRes.Stdout
if ($clsRes.ExitCode -ne 0) {
    $err = if ($clsRes.Stderr.Trim()) { $clsRes.Stderr.Trim() } else { $clsRes.Stdout.Trim() }
    [Console]::Error.WriteLine("sync_palette.py --classify-status failed: $err")
    exit 1
}

$parsed = $clsRes.Stdout.Trim() | ConvertFrom-Json
$conflicts = @($parsed.conflicts)
$pending = @($parsed.pending)

if ($Action -eq "Status") {
    $palArgs = @($syncScript, "--root", $RepoRoot, "--status")
    $corArgs = @($cornersScript, "--root", $RepoRoot, "--status")
    if ($HomeDir) {
        $palArgs += @("--home", $HomeDir)
        $corArgs += @("--home", $HomeDir)
    }
    $palName = (Invoke-Capture -Exe "python" -Arguments $palArgs).Stdout.Trim()
    $corName = (Invoke-Capture -Exe "python" -Arguments $corArgs).Stdout.Trim()

    if ($conflicts.Count -eq 0 -and $pending.Count -eq 0) {
        Write-Output "OK: `$HOME em sincronia (palette=$palName, corners=$corName)"
        exit 0
    }
    foreach ($p in $pending) {
        Write-Output "PENDING   $p"
    }
    foreach ($c in $conflicts) {
        Write-Output "CONFLICT  $c"
    }
    if ($conflicts.Count -gt 0) {
        exit 2
    }
    exit 0
}

# Action == Apply
if ($conflicts.Count -gt 0 -and -not $Force) {
    $sample = ($conflicts | Select-Object -First 8) -join ", "
    $extra = if ($conflicts.Count -gt 8) { " (+$($conflicts.Count - 8) more)" } else { "" }
    [Console]::Error.WriteLine("Conflito local no `$HOME (rode 'chezmoi diff' ou passe -Force): $sample$extra")
    exit 2
}

if ($pending.Count -eq 0 -and $conflicts.Count -eq 0 -and -not $Force) {
    Write-Output "OK: nada para aplicar (`$HOME ja esta sincronizado)"
    exit 0
}

$applyArgs = @("apply", "--force")
if ($VerboseApply) { $applyArgs += "-v" }

if ($DryRun) {
    Write-Output "DRY-RUN: chezmoi $($applyArgs -join ' ')"
    exit 0
}

& $chezmoiCmd.Source @applyArgs
exit $LASTEXITCODE
