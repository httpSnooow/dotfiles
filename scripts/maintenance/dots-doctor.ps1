#Requires -Version 5.1
<#
.SYNOPSIS
    Runtime healthcheck completo do setup Windows 11 keyboard-first (`dots-doctor`).

.DESCRIPTION
    Valida em ~1-2 segundos o estado vivo do ambiente:
      1. Processos core + consumo de RAM (Working Set em MB)
      2. 9 módulos do host unificado `glazewm-daemon.exe` via status.json
      3. Invariante LIFO dos hooks de teclado (`mousemaster`/`espansod` antes de `kanata`)
      4. ACLs zero-UAC (`ProgramData\chezmoi-theme-sync\msstyles` e Windhawk HKLM)
      5. Sincronia de paleta, cantos e `dots-status` (+ `sync_palette.py --check` com -Deep)
      6. Git SSH Signing & ~/.ssh/config + toolchain moderna (Block A/B/C)
#>
param(
    [switch]$Deep,
    [switch]$Json,
    [string]$StatusPath = ""
)

$ErrorActionPreference = "Continue"
$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$checks = New-Object 'System.Collections.Generic.List[object]'

function Add-Check {
    param(
        [string]$Category,
        [string]$Name,
        [ValidateSet("OK", "WARN", "FAIL")][string]$Status,
        [string]$Detail
    )
    $checks.Add([PSCustomObject]@{
        category = $Category
        name     = $Name
        status   = $Status
        detail   = $Detail
    })
}

$focusPath = Join-Path $HOME ".config/focus.local.json"
$needsBorders = $false
if (Test-Path -LiteralPath $focusPath) {
    try {
        $needsBorders = (Get-Content -LiteralPath $focusPath -Raw | ConvertFrom-Json -ErrorAction Stop).Marker -eq "borders"
    } catch {
        Write-Warning "Invalid focus preferences. Using Balanced."
    }
}

# 1. Core runtime processes & RAM footprint
$coreSpecs = @(
    @{ Label = "GlazeWM";             Pattern = "glazewm";             Required = $true  },
    @{ Label = "YASB Reborn";         Pattern = "yasb";                Required = $true  },
    @{ Label = "glazewm-daemon";      Pattern = "glazewm-daemon";      Required = $true  },
    @{ Label = "glazewm-watchdog";    Pattern = "glazewm-daemon-watch"; Required = $false },
    @{ Label = "tacky-borders";       Pattern = "tacky-borders";       Required = $needsBorders  },
    @{ Label = "Flow Launcher";       Pattern = "Flow.Launcher";       Required = $true  },
    @{ Label = "CopyQ";               Pattern = "copyq";               Required = $false },
    @{ Label = "Flameshot";           Pattern = "flameshot";           Required = $false },
    @{ Label = "QuickLook";           Pattern = "QuickLook";           Required = $false },
    @{ Label = "AutoHideMouseCursor"; Pattern = "AutoHideMouseCursor"; Required = $false },
    @{ Label = "Espanso";             Pattern = "espansod";            Required = $false },
    @{ Label = "mousemaster";         Pattern = "mousemaster";         Required = $true  },
    @{ Label = "Kanata";              Pattern = "kanata*";             Required = $true  }
)

$procMap = @{}
$totalRamMb = 0.0
foreach ($spec in $coreSpecs) {
    $procs = @(Get-Process -Name $spec.Pattern -ErrorAction SilentlyContinue)
    $procMap[$spec.Label] = $procs
    if ($procs.Count -gt 0) {
        $wsMb = [math]::Round((($procs | Measure-Object -Property WorkingSet64 -Sum).Sum / 1MB), 1)
        $totalRamMb += $wsMb
        Add-Check "Runtime" $spec.Label "OK" "running ($($procs.Count) proc, ${wsMb} MB)"
    } else {
        $st = if ($spec.Required) { "FAIL" } else { "WARN" }
        Add-Check "Runtime" $spec.Label $st "not running"
    }
}
Add-Check "Runtime" "Total Core RAM" "OK" ("{0:N1} MB across running core processes" -f $totalRamMb)

# 2. Unified glazewm-daemon modules via status.json (with live PID verification + orphan check)
$statusFile = if ($StatusPath) { $StatusPath } else { Join-Path $env:USERPROFILE ".glzr\daemon\status.json" }
$catalogPath = Join-Path $repoRoot "tools\glzr\components.json"
try {
    $catalog = Get-Content -LiteralPath $catalogPath -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
    $expectedModules = @($catalog | Where-Object hosted -EQ $true | Select-Object -ExpandProperty dir)
    if (-not $expectedModules.Count) { throw "No hosted modules" }
} catch {
    Add-Check "Daemon" "components.json" "FAIL" "Missing or invalid GlazeWM module catalog"
    $expectedModules = @()
}
$moduleCount = $expectedModules.Count
$liveDaemonPids = @($procMap["glazewm-daemon"] | ForEach-Object { [int]$_.Id })
if ($moduleCount -and (Test-Path -LiteralPath $statusFile)) {
    try {
        $stObj = Get-Content -LiteralPath $statusFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $statusPid = if ($null -ne $stObj.pid) { [int]$stObj.pid } else { 0 }
        $pidAlive = ($statusPid -gt 0) -and ($liveDaemonPids -contains $statusPid)
        $badMods = @()
        $restartedMods = @()
        foreach ($mod in $expectedModules) {
            $mProp = $stObj.modules.PSObject.Properties[$mod]
            if (-not $mProp -or $mProp.Value.status -ne "running") {
                $curState = if ($mProp) { $mProp.Value.status } else { "missing" }
                $badMods += "${mod}=${curState}"
            } elseif ([int]$mProp.Value.restarts -gt 0) {
                $restartedMods += "${mod}(restarts=$($mProp.Value.restarts))"
            }
        }
        if (-not $pidAlive) {
            $ageNote = if ($stObj.updatedUtc) { ", updated=$($stObj.updatedUtc)" } else { "" }
            Add-Check "Daemon" "$moduleCount Modules" "FAIL" "stale status.json (PID $statusPid not running$ageNote)"
        } elseif (-not $stObj.running -or $badMods.Count -gt 0) {
            Add-Check "Daemon" "$moduleCount Modules" "FAIL" ("unhealthy: " + ($badMods -join ", "))
        } elseif ($restartedMods.Count -gt 0) {
            Add-Check "Daemon" "$moduleCount Modules" "WARN" ("all running, restarts: " + ($restartedMods -join ", "))
        } else {
            Add-Check "Daemon" "$moduleCount Modules" "OK" "all $moduleCount/$moduleCount running, 0 restarts (PID $statusPid verified live)"
        }
    } catch {
        Add-Check "Daemon" "status.json" "FAIL" "invalid JSON: $($_.Exception.Message)"
    }
} elseif ($moduleCount) {
    Add-Check "Daemon" "status.json" "FAIL" "missing $statusFile"
}

$orphans = @()
foreach ($mod in $expectedModules) {
    $oProcs = @(Get-Process -Name "glazewm-$mod" -ErrorAction SilentlyContinue)
    if ($oProcs.Count -gt 0) {
        $orphans += "glazewm-$mod(PID=$((($oProcs | ForEach-Object { $_.Id }) -join ',')))"
    }
}
if ($moduleCount -and $orphans.Count -eq 0) {
    Add-Check "Daemon" "Orphan Helpers" "OK" "no standalone module processes competing with host"
} elseif ($moduleCount) {
    Add-Check "Daemon" "Orphan Helpers" "WARN" ("standalone running: " + ($orphans -join ", "))
}

# 3. LIFO WH_KEYBOARD_LL hook order invariant (mousemaster & espansod MUST start before Kanata)
$mmProc = $procMap["mousemaster"] | Select-Object -First 1
$knProc = $procMap["Kanata"] | Select-Object -First 1
$esProc = $procMap["Espanso"] | Select-Object -First 1
if ($mmProc -and $knProc) {
    try {
        if ($mmProc.StartTime -le $knProc.StartTime) {
            $detail = "mousemaster ($($mmProc.StartTime.ToString('HH:mm:ss'))) -> kanata ($($knProc.StartTime.ToString('HH:mm:ss')))"
            if ($esProc -and $esProc.StartTime -gt $knProc.StartTime) {
                Add-Check "Input" "Hook LIFO Order" "WARN" "$detail (espansod started after kanata)"
            } else {
                Add-Check "Input" "Hook LIFO Order" "OK" $detail
            }
        } else {
            Add-Check "Input" "Hook LIFO Order" "FAIL" "INVERTED: kanata started before mousemaster (restart kanata)"
        }
    } catch {
        Add-Check "Input" "Hook LIFO Order" "WARN" "unable to read process StartTime"
    }
} else {
    Add-Check "Input" "Hook LIFO Order" "WARN" "skipped (mousemaster or kanata not running)"
}

# 4. Zero-UAC ACLs integrity
$msstylesDir = "C:\ProgramData\chezmoi-theme-sync\msstyles"
if (Test-Path -LiteralPath $msstylesDir) {
    try {
        $probeFile = Join-Path $msstylesDir ".doctor-acl-probe"
        [System.IO.File]::WriteAllText($probeFile, "ok")
        [System.IO.File]::Delete($probeFile)
        Add-Check "ACLs" "ProgramData msstyles" "OK" "writable zero-UAC ($msstylesDir)"
    } catch {
        Add-Check "ACLs" "ProgramData msstyles" "WARN" "not writable without UAC ($msstylesDir)"
    }
} else {
    Add-Check "ACLs" "ProgramData msstyles" "WARN" "directory not provisioned yet"
}

try {
    $whKey = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey("SOFTWARE\Windhawk\Engine\Settings", $true)
    if ($null -ne $whKey) {
        $whKey.Close()
        Add-Check "ACLs" "Windhawk Zero-UAC" "OK" "HKLM\SOFTWARE\Windhawk\Engine\Settings writable"
    } else {
        Add-Check "ACLs" "Windhawk Zero-UAC" "WARN" "Windhawk registry key not found"
    }
} catch {
    Add-Check "ACLs" "Windhawk Zero-UAC" "WARN" "ACL not granted (run extras\windhawk\setup-windhawk-ctl-acl.ps1 as Admin once)"
}

# 5. Active Palette, Corners & Chezmoi Sync
$palState = Join-Path $env:USERPROFILE ".config\colors\palette.local.json"
$corState = Join-Path $env:USERPROFILE ".config\colors\corners.local.json"
$palLabel = if (Test-Path $palState) { try { (Get-Content $palState -Raw | ConvertFrom-Json).preset } catch { "unknown" } } else { "repo-baseline" }
$corLabel = if (Test-Path $corState) { try { (Get-Content $corState -Raw | ConvertFrom-Json).style } catch { "rounded" } } else { "rounded" }
Add-Check "Theme" "Active Overlay" "OK" "palette=$palLabel, corners=$corLabel"

$syncScript = Join-Path $repoRoot "scripts\dotfiles-sync.ps1"
if (Test-Path -LiteralPath $syncScript) {
    $syncOut = (& $syncScript -Action Status 2>&1 | Out-String).Trim()
    $syncCode = $LASTEXITCODE
    if ($syncCode -eq 0 -and $syncOut -match "^OK:") {
        Add-Check "Chezmoi" "dots-status" "OK" $syncOut
    } elseif ($syncOut -match "CONFLICT") {
        Add-Check "Chezmoi" "dots-status" "FAIL" ($syncOut -replace "`r?`n", " | ")
    } else {
        Add-Check "Chezmoi" "dots-status" "WARN" ($syncOut -replace "`r?`n", " | ")
    }
}

if ($Deep) {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py) {
        $chkOut = (& $py.Source (Join-Path $repoRoot "scripts\sync_palette.py") --check 2>&1 | Out-String).Trim()
        if ($LASTEXITCODE -eq 0) {
            Add-Check "Palette" "sync_palette --check" "OK" "0 drift across all targets"
        } else {
            Add-Check "Palette" "sync_palette --check" "FAIL" ($chkOut -replace "`r?`n", " | ")
        }
    }
}

# 6. Git SSH Signing & SSH Config
$sshCfg = Join-Path $env:USERPROFILE ".ssh\config"
if (Test-Path -LiteralPath $sshCfg) {
    Add-Check "Security" "~/.ssh/config" "OK" "present"
} else {
    Add-Check "Security" "~/.ssh/config" "WARN" "missing (run dots-apply)"
}

$gpgFmt = (git config --get gpg.format 2>$null | Out-String).Trim()
$gpgSign = (git config --get commit.gpgsign 2>$null | Out-String).Trim()
$signKey = (git config --get user.signingkey 2>$null | Out-String).Trim()
if ($gpgFmt -eq "ssh" -and $gpgSign -eq "true" -and $signKey -and (Test-Path -LiteralPath $signKey)) {
    Add-Check "Security" "Git SSH Signing" "OK" "enabled ($signKey)"
} else {
    Add-Check "Security" "Git SSH Signing" "WARN" "not active (run scripts\setup-git-signing.ps1)"
}

# 7. Modern Toolchain presence
$tools = @("atuin", "carapace", "mise", "espanso", "ya", "tldr", "hyperfine", "jq", "yq", "xh", "dust", "procs", "sd", "difft", "glow", "just", "lazysql", "ast-grep", "fx", "gitleaks", "age", "sops", "restic")
$missingTools = @($tools | Where-Object { -not (Get-Command $_ -ErrorAction SilentlyContinue) })
if ($missingTools.Count -eq 0) {
    Add-Check "Toolchain" "Modern CLI/TUIs" "OK" "all $($tools.Count)/$($tools.Count) available on PATH"
} else {
    Add-Check "Toolchain" "Modern CLI/TUIs" "WARN" ("missing: " + ($missingTools -join ", "))
}

$fails = @($checks | Where-Object { $_.status -eq "FAIL" }).Count
$warns = @($checks | Where-Object { $_.status -eq "WARN" }).Count
$oks   = @($checks | Where-Object { $_.status -eq "OK" }).Count

if ($Json) {
    [PSCustomObject]@{
        ok     = $oks
        warn   = $warns
        fail   = $fails
        checks = $checks
    } | ConvertTo-Json -Depth 5
} else {
    Write-Host ""
    Write-Host "  dots-doctor — Windows 11 Dotfiles Runtime Healthcheck" -ForegroundColor Cyan
    Write-Host "  -----------------------------------------------------" -ForegroundColor DarkGray
    foreach ($c in $checks) {
        $color = switch ($c.status) {
            "OK"   { "Green" }
            "WARN" { "Yellow" }
            "FAIL" { "Red" }
        }
        $tag = ("[{0,-4}]" -f $c.status)
        Write-Host ("  {0} " -f $tag) -NoNewline -ForegroundColor $color
        Write-Host ("{0,-10} {1,-22} " -f $c.category, $c.name) -NoNewline -ForegroundColor White
        Write-Host $c.detail -ForegroundColor DarkGray
    }
    Write-Host "  -----------------------------------------------------" -ForegroundColor DarkGray
    $sumColor = if ($fails -gt 0) { "Red" } elseif ($warns -gt 0) { "Yellow" } else { "Green" }
    Write-Host ("  Summary: {0} OK | {1} WARN | {2} FAIL" -f $oks, $warns, $fails) -ForegroundColor $sumColor
    Write-Host ""
}

if ($fails -gt 0) { exit 1 } else { exit 0 }
