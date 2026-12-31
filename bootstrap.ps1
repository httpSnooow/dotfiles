#Requires -Version 5.1
<#
.SYNOPSIS
    Modular bootstrap script to provision a clean Windows 11 machine with httpSnooow/dotfiles.

.DESCRIPTION
    Installs Scoop, initializes the chezmoi dotfiles repository, installs declarative Scoop
    (home/dot_config/scoop/packages.json) and WinGet (home/dot_config/packages/winget.json)
    packages, delegates all dotfile/extras/daemon/theme deployment to `chezmoi apply`,
    installs external standalone tools, and installs editor extensions in user-space.
    Supports modular flags (-DryRun, -LockedPackages, -SkipPackages, -SkipExtras, -SkipExtensions,
    -RunAdminSetup, -RepoUrl, -Components) for forks and selective adoption.

.NOTES
    Repository: https://github.com/httpSnooow/dotfiles
    Author: httpSnooow
#>
param(
    [switch]$RunAdminSetup,
    [switch]$SkipPackages,
    [switch]$LockedPackages,
    [switch]$SkipExtras,
    [switch]$SkipExtensions,
    [switch]$DryRun,
    [string[]]$Components,
    [string]$RepoUrl = "https://github.com/httpSnooow/dotfiles.git"
)

# ---------------------------------------------------------------------------
# Colored output helpers
# ---------------------------------------------------------------------------
function Write-Success { param([string]$msg) Write-Host "  ✅ $msg" -ForegroundColor Green }
function Write-Warn    { param([string]$msg) Write-Host "  ⚠️  $msg" -ForegroundColor Yellow }
function Write-Err     { param([string]$msg) Write-Host "  ❌ $msg" -ForegroundColor Red }
function Write-Step    { param([string]$msg) Write-Host "`n▶ $msg" -ForegroundColor Cyan }
function Write-Header  {
    Write-Host ""
    Write-Host "  ██████╗  ██████╗ ████████╗███████╗██╗██╗     ███████╗███████╗" -ForegroundColor Magenta
    Write-Host "  ██╔══██╗██╔═══██╗╚══██╔══╝██╔════╝██║██║     ██╔════╝██╔════╝" -ForegroundColor Magenta
    Write-Host "  ██║  ██║██║   ██║   ██║   █████╗  ██║██║     █████╗  ███████╗" -ForegroundColor Magenta
    Write-Host "  ██║  ██║██║   ██║   ██║   ██╔══╝  ██║██║     ██╔══╝  ╚════██║" -ForegroundColor Magenta
    Write-Host "  ██████╔╝╚██████╔╝   ██║   ██║     ██║███████╗███████╗███████║" -ForegroundColor Magenta
    Write-Host "  ╚═════╝  ╚═════╝    ╚═╝   ╚═╝     ╚═╝╚══════╝╚══════╝╚══════╝" -ForegroundColor Magenta
    Write-Host ""
    Write-Host "  Bootstrap — httpSnooow/dotfiles" -ForegroundColor DarkGray
    Write-Host ""
}

# ---------------------------------------------------------------------------
# 0. Privilege check & helpers (user-space default; elevation only for Admin phase)
# ---------------------------------------------------------------------------
function Test-IsAdmin {
    return ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator
    )
}

function Warn-IfElevated {
    if (Test-IsAdmin) {
        Write-Warn "Running in an elevated session (Administrator)."
        Write-Host "  Scoop, chezmoi, and CopyQ work best in a normal user-space PowerShell." -ForegroundColor DarkGray
        Write-Host "  Tip: run bootstrap.ps1 without Admin and pass -RunAdminSetup only for final ACLs." -ForegroundColor DarkGray
    } else {
        Write-Success "Running in user-space (recommended for Scoop, chezmoi, and CopyQ)"
    }
}

function Get-RepoRoot {
    $chezmoiSrc = Join-Path $env:USERPROFILE ".local\share\chezmoi"
    if (Test-Path (Join-Path $chezmoiSrc "home\dot_config\scoop\packages.json")) {
        return $chezmoiSrc
    }
    if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "home\dot_config\scoop\packages.json"))) {
        return $PSScriptRoot
    }
    return $chezmoiSrc
}

function Get-SavedComponents {
    $saved = chezmoi execute-template '{{ if hasKey . `components` }}{{ .components }}{{ else }}full{{ end }}'
    if ($LASTEXITCODE -ne 0 -or $saved -isnot [string] -or -not $saved) {
        throw "Could not resolve the saved chezmoi components."
    }
    if ($requested -and $saved -cne $requested) {
        throw "Requested -Components differ from saved components. Update components with chezmoi init before retrying."
    }
    return $saved
}

function Get-ComponentSelection([string[]]$Requested, [string]$ProfileName = 'personal') {
    $ErrorActionPreference = 'Stop'
    $resolver = Join-Path (Get-RepoRoot) 'scripts\resolve-components.ps1'
    if (-not (Test-Path -LiteralPath $resolver)) {
        throw "Run -Components from a complete dotfiles checkout."
    }
    & $resolver -Components $Requested -ProfileName $ProfileName -ErrorAction Stop
}

function Invoke-AdminPhase {
    if (-not $RunAdminSetup -or 'themes' -notin $selection.Names) { return }
    Write-Step "Privileged phase (Windhawk ACL + Phase 3 Nilesoft/LockScreen)..."
    $repoRoot = Get-RepoRoot
    $scriptsToRun = @(
        (Join-Path $repoRoot "extras\windhawk\setup-windhawk-ctl-acl.ps1"),
        (Join-Path $repoRoot "extras\windows-themes\setup-phase3-admin.ps1")
    ) | Where-Object { Test-Path $_ }
    if ($scriptsToRun.Count -eq 0) {
        Write-Warn "No privileged setup scripts found in $repoRoot."
        return
    }
    $cmd = ($scriptsToRun | ForEach-Object { "& `"$_`"" }) -join "; "
    if (Test-IsAdmin) {
        Invoke-Expression $cmd
    } else {
        Write-Host "  Requesting UAC elevation only for ACL/system setup scripts..." -ForegroundColor DarkGray
        Start-Process pwsh -ArgumentList "-NoProfile -ExecutionPolicy Bypass -Command `"$cmd`"" -Verb RunAs -Wait
    }
}

# ---------------------------------------------------------------------------
# 1. Install Scoop & minimal bootstrap prerequisites (git + chezmoi)
# ---------------------------------------------------------------------------
function Save-VerifiedDownload {
    param(
        [string]$Uri,
        [string]$OutFile,
        [ValidatePattern('^[0-9a-fA-F]{64}$')][string]$Sha256
    )
    $request = @{
        Uri             = $Uri
        OutFile         = $OutFile
        UseBasicParsing = $true
        TimeoutSec      = 10
        ErrorAction     = 'Stop'
    }
    if ($PSVersionTable.PSVersion -ge [version]'7.4') {
        $request.OperationTimeoutSeconds = 10
    }
    Invoke-WebRequest @request
    $actual = Get-FileHash -LiteralPath $OutFile -Algorithm SHA256 -ErrorAction Stop
    if ($actual.Hash -ne $Sha256) {
        throw "SHA-256 mismatch. Download rejected."
    }
}

function Install-Scoop {
    Write-Step "Checking Scoop..."
    if (Get-Command scoop -ErrorAction SilentlyContinue) {
        Write-Success "Scoop is already installed ($(scoop --version | Select-Object -First 1))"
        return
    }
    Write-Host "  Installing Scoop..." -ForegroundColor DarkGray
    $uri = "https://raw.githubusercontent.com/ScoopInstaller/Install/e983215f03f87e63e341337fe106fb5fc9c35bd1/install.ps1"
    $sha256 = "4d2e09ddc6deba5268dc8125f5234c16327cc3f39b104172e91fe3838ac9c639"
    $installer = Join-Path $env:TEMP "$([guid]::NewGuid()).ps1"
    try {
        Save-VerifiedDownload -Uri $uri -OutFile $installer -Sha256 $sha256
        Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force -ErrorAction Stop
        & $installer
        if (-not $?) { throw "Scoop installer failed." }
        $env:PATH = [System.Environment]::GetEnvironmentVariable("PATH", "Machine") + ";" +
                    [System.Environment]::GetEnvironmentVariable("PATH", "User")
        if (-not (Get-Command scoop -ErrorAction SilentlyContinue)) {
            throw "Scoop not found after installation."
        }
        Write-Success "Scoop installed successfully"
    } catch {
        Write-Err "Scoop installation failed. Check connectivity, the pinned SHA-256 and execution policy."
        exit 1
    } finally {
        Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue
    }
}

function Get-ScoopInventory {
    $inventory = scoop export | Out-String | ConvertFrom-Json -ErrorAction Stop
    if ($LASTEXITCODE -ne 0 -or $inventory.apps -isnot [array]) {
        throw "Could not read installed Scoop packages."
    }
    $inventory.apps
}

function Install-BootstrapPrereqs {
    Write-Step "Checking minimal bootstrap prerequisites (git, chezmoi)..."
    $tools = @("git", "chezmoi")
    if ($LockedPackages -and -not (Get-Command git -ErrorAction SilentlyContinue)) {
        $seven = @(Get-ScoopInventory | Where-Object Name -EQ '7zip')
        if ($seven.Count -eq 0) {
            $tools = @("7zip") + $tools
        } elseif ($seven.Count -ne 1 -or $seven[0].Info -match 'Install failed' -or
                  $seven[0].Version -cne $bootstrapLock.scoop.'main/7zip') {
            throw "Repair the Scoop 7zip installation or resolve its version difference before installing Git."
        }
    }
    foreach ($tool in $tools) {
        if ($tool -ne "7zip" -and (Get-Command $tool -ErrorAction SilentlyContinue)) {
            Write-Warn "$tool is already available"
            continue
        }
        $spec = "main/$tool"
        if ($LockedPackages) {
            $version = $bootstrapLock.scoop.$spec
            if ($version -notmatch '^[0-9][A-Za-z0-9._+-]*$') {
                Write-Err "Missing or invalid version for $spec."
                exit 1
            }
            $spec = "$spec@$version"
        }
        scoop install $spec 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            Write-Success "Installed $tool via Scoop"
        } else {
            Write-Err "Failed to install $tool via Scoop"
            exit 1
        }
    }
}

# ---------------------------------------------------------------------------
# 2. Initialize/update dotfiles source repo (SSOT for manifests & hooks)
# ---------------------------------------------------------------------------
function Initialize-DotfilesRepo {
    Write-Step "Preparing dotfiles repository ($RepoUrl)..."
    if (-not (Get-Command chezmoi -ErrorAction SilentlyContinue)) {
        Write-Err "chezmoi not found in PATH. Check Scoop installation."
        exit 1
    }

    $chezmoiSrc = Join-Path $env:USERPROFILE ".local\share\chezmoi"
    if (Test-Path (Join-Path $chezmoiSrc ".git")) {
        Write-Warn "chezmoi repository already present at $chezmoiSrc"
    } else {
        Write-Host "  Cloning $RepoUrl via chezmoi init..." -ForegroundColor DarkGray
        $previousComponents = $env:DOTFILES_COMPONENTS
        try {
            $env:DOTFILES_COMPONENTS = $requested
            chezmoi init $RepoUrl
        } finally {
            $env:DOTFILES_COMPONENTS = $previousComponents
        }
        if ($LASTEXITCODE -ne 0) {
            Write-Err "chezmoi init exited with code $LASTEXITCODE"
            exit 1
        }
        Write-Success "Initialized chezmoi repository"
    }

}

function Set-DotfilesHooks {
    $chezmoiSrc = Join-Path $env:USERPROFILE ".local\share\chezmoi"
    if ((Get-Command git -ErrorAction SilentlyContinue) -and (Test-Path (Join-Path $chezmoiSrc ".githooks"))) {
        git -C $chezmoiSrc config core.hooksPath .githooks 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Success "Configured Git hooks path (.githooks/pre-commit)"
        }
    }
}

# ---------------------------------------------------------------------------
# 3. Install declarative Scoop & WinGet manifests (single source of truth)
# ---------------------------------------------------------------------------
function Add-ScoopBuckets {
    Write-Step "Configuring Scoop buckets..."
    $buckets = if ($selection.Requested -eq 'full') {
        @("extras", "nerd-fonts", "versions")
    } else {
        $manifest = Join-Path (Get-RepoRoot) 'home\dot_config\scoop\packages.json'
        (Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json).apps |
            Where-Object { $_.Name -in $selection.Scoop -and $_.Source -ne 'main' } |
            Select-Object -ExpandProperty Source -Unique
    }
    if (-not $buckets) { return }
    $existingBuckets = (scoop bucket list 2>$null | Out-String)
    foreach ($bucket in $buckets) {
        if ($existingBuckets -match "(?m)^$bucket\s") {
            Write-Warn "Bucket '$bucket' already added"
        } else {
            scoop bucket add $bucket 2>$null
            Write-Success "Bucket '$bucket' added"
        }
    }
}

function Install-ScoopManifest {
    Write-Step "Installing Scoop packages from home/dot_config/scoop/packages.json..."
    $repoRoot = Get-RepoRoot
    $packagesFile = Join-Path $repoRoot "home\dot_config\scoop\packages.json"
    if (-not (Test-Path $packagesFile)) {
        Write-Err "Scoop manifest not found at $packagesFile"
        return
    }

    $apps = @((Get-Content -Raw -Encoding UTF8 $packagesFile | ConvertFrom-Json).apps |
        Where-Object { $_.Name -in $selection.Scoop -and (-not $_.Profile -or $_.Profile -eq $machineProfile) })
    Write-Host "  Manifest declares $($apps.Count) packages" -ForegroundColor DarkGray

    $inventory = @(Get-ScoopInventory)
    $installed = 0; $skipped = 0; $failed = 0
    foreach ($app in $apps) {
        $name = [string]$app.Name
        $existing = $inventory | Where-Object Name -EQ $name
        if ($existing -and (-not $existing.Version -or $existing.Info -match 'Install failed')) {
            throw "Incomplete Scoop installation for $name. Repair it and retry bootstrap."
        }
        if ($existing) {
            $skipped++
            continue
        }
        Write-Host "  Installing $($app.Source)/$name..." -ForegroundColor DarkGray
        scoop install "$($app.Source)/$name" 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            Write-Success "Installed $name"
            $installed++
        } else {
            Write-Err "Failed to install: $name"
            $failed++
        }
    }
    Write-Host "  Scoop summary: $installed installed | $skipped already present | $failed failed" -ForegroundColor DarkGray
}

function Install-WingetManifest {
    Write-Step "Installing WinGet packages from home/dot_config/packages/winget.json..."
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Write-Warn "winget not found — skipping declarative WinGet packages."
        return
    }

    $repoRoot = Get-RepoRoot
    $wingetFile = Join-Path $repoRoot "home\dot_config\packages\winget.json"
    if (-not (Test-Path $wingetFile)) {
        Write-Warn "WinGet manifest not found at $wingetFile"
        return
    }

    $wgJson = Get-Content -Raw -Encoding UTF8 $wingetFile | ConvertFrom-Json
    $wingetChecks = @{
        "AmN.yasb"         = { Test-Path "C:\Program Files\YASB\yasb.exe" }
        "karlstav.cava"    = { [bool](Get-Command cava -ErrorAction SilentlyContinue) }
        "jtroo.kanata_gui" = { Test-Path (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\kanata_windows_gui_winIOv2_x64.exe") }
    }

    foreach ($src in $wgJson.Sources) {
        foreach ($pkg in $src.Packages) {
            $wgId = [string]$pkg.PackageIdentifier
            if (-not $wgId -or $wgId -notin $selection.Winget) { continue }
            $isPresent = if ($wingetChecks.ContainsKey($wgId)) { & $wingetChecks[$wgId] } else { $false }
            if ($isPresent) {
                Write-Warn "Already installed: $wgId"
                continue
            }
            winget install --id $wgId --exact --accept-package-agreements --accept-source-agreements 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) {
                Write-Success "Installed $wgId via winget"
            } else {
                Write-Warn "Failed to install $wgId — run manually: winget install --id $wgId"
            }
        }
    }
}

function Install-PowerShellModules {
    Write-Step "Installing PowerShell modules (PSFzf — PS 5.1 + pwsh)..."

    $ps5ModDir = Join-Path $env:USERPROFILE "Documents\WindowsPowerShell\Modules\PSFzf"
    $ps7ModDir = Join-Path $env:USERPROFILE "Documents\PowerShell\Modules\PSFzf"

    if (Test-Path $ps5ModDir) {
        Write-Warn "PSFzf is already installed (WindowsPowerShell 5.1)"
    } else {
        try {
            Install-PackageProvider -Name NuGet -MinimumVersion 2.8.5.201 -Force -Scope CurrentUser 2>&1 | Out-Null
            Install-Module -Name PSFzf -Scope CurrentUser -Force -AllowClobber 2>&1 | Out-Null
            Write-Success "Installed PSFzf (WindowsPowerShell 5.1)"
        } catch {
            Write-Err "Failed to install PSFzf (PS 5.1): $_"
        }
    }

    if (Test-Path $ps7ModDir) {
        Write-Warn "PSFzf is already installed (PowerShell 7 / pwsh)"
    } elseif (Test-Path $ps5ModDir) {
        New-Item -ItemType Directory -Force (Split-Path $ps7ModDir -Parent) | Out-Null
        Copy-Item $ps5ModDir $ps7ModDir -Recurse -Force
        Write-Success "Mirrored PSFzf to PowerShell 7 ($ps7ModDir)"
    } elseif (Get-Command pwsh -ErrorAction SilentlyContinue) {
        try {
            pwsh -NoProfile -Command "Install-Module -Name PSFzf -Scope CurrentUser -Force -AllowClobber" 2>&1 | Out-Null
            Write-Success "Installed PSFzf in PowerShell 7 (pwsh)"
        } catch {
            Write-Err "Failed to install PSFzf in pwsh: $_"
        }
    }
}

# ---------------------------------------------------------------------------
# 4. Apply dotfiles & delegate all extras/daemons/OS themes to chezmoi hooks
# ---------------------------------------------------------------------------
function Apply-Dotfiles {
    Write-Step "Applying selected dotfiles via chezmoi..."
    if (-not (Get-Command chezmoi -ErrorAction SilentlyContinue)) {
        Write-Err "chezmoi not found in PATH."
        exit 1
    }

    # Package installation was already handled (or explicitly skipped) in step 3
    $prevSkipPkgs = $env:DOTFILES_SKIP_PACKAGES
    $env:DOTFILES_SKIP_PACKAGES = "1"
    try {
        chezmoi apply -v
        if ($LASTEXITCODE -eq 0) {
            Write-Success "Applied selected dotfiles via chezmoi hooks"
        } else {
            Write-Err "chezmoi apply exited with code $LASTEXITCODE"
            exit $LASTEXITCODE
        }
    } finally {
        $env:DOTFILES_SKIP_PACKAGES = $prevSkipPkgs
    }
}

# ---------------------------------------------------------------------------
# 5. Bootstrap-only external tools & plugins (not managed by chezmoi hooks)
# ---------------------------------------------------------------------------
function Install-AutoHideMouseCursor {
    $ahDir = Join-Path $env:USERPROFILE ".local\bin\AutoHideMouseCursor"
    $ahExe = Join-Path $ahDir "AutoHideMouseCursor.exe"
    if (Test-Path -LiteralPath $ahExe) { return }

    $uri = "https://www.softwareok.com/Download/AutoHideMouseCursor_x64.zip"
    $sha256 = "2df14eae824bfbd323717e8600c69e5eb7aaf15e8122e12eeb8ba1a93bcd53e4"
    $stage = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
    try {
        New-Item -ItemType Directory -Path $stage -ErrorAction Stop | Out-Null
        $archive = Join-Path $stage "AutoHideMouseCursor_x64.zip"
        Save-VerifiedDownload -Uri $uri -OutFile $archive -Sha256 $sha256
        Expand-Archive -LiteralPath $archive -DestinationPath $stage -ErrorAction Stop
        $binary = Join-Path $stage "AutoHideMouseCursor_x64.exe"
        New-Item -ItemType Directory -Force -Path $ahDir -ErrorAction Stop | Out-Null
        Move-Item -LiteralPath $binary -Destination $ahExe -ErrorAction Stop
        Write-Success "Downloaded AutoHideMouseCursor to $ahExe (autostart via GlazeWM)"
    } catch {
        Write-Warn "AutoHideMouseCursor skipped. Check connectivity and the pinned SHA-256 at https://www.softwareok.com/?Download=AutoHideMouseCursor"
    } finally {
        Remove-Item -LiteralPath $stage -Force -Recurse -ErrorAction SilentlyContinue
    }
}

function Install-ExternalTools {
    Write-Step "Installing standalone tools & app plugins for selected components..."
    $repoRoot = Get-RepoRoot
    $extrasRoot = Join-Path $repoRoot "extras"

    # Flow Launcher marketplace plugins (theme/settings/KeybindCheatsheet deployed by 10_deploy-extras)
    $flPluginInstaller = Join-Path $extrasRoot "flow-launcher\install-plugins.py"
    if ('desktop-tools' -in $selection.Names -and (Test-Path $flPluginInstaller) -and (Get-Command python -ErrorAction SilentlyContinue)) {
        python $flPluginInstaller 2>&1 | Out-Null
        Write-Success "Installed Flow Launcher marketplace plugins"
    }

    # Yazi plugins (package.toml) & tealdeer offline cache
    if ('cli' -in $selection.Names -and (Get-Command ya -ErrorAction SilentlyContinue) -and (Test-Path "$env:APPDATA\yazi\config\package.toml")) {
        ya pkg install 2>&1 | Out-Null
        Write-Success "Installed Yazi plugins via ya pkg install"
    }
    if ('cli' -in $selection.Names -and (Get-Command tldr -ErrorAction SilentlyContinue)) {
        tldr --update 2>&1 | Out-Null
        Write-Success "Updated offline tealdeer (tldr) cache"
    }

    # Ensure BAT_CONFIG_DIR is persisted for user sessions (cache built by 10_deploy-extras)
    $batCfgDir = Join-Path $env:USERPROFILE ".config\bat"
    if ('cli' -in $selection.Names -and (Test-Path $batCfgDir)) {
        [Environment]::SetEnvironmentVariable("BAT_CONFIG_DIR", $batCfgDir, "User")
    }

    # tacky-borders & mousemaster binaries are fetched declaratively with SHA-256 verification
    # via home/.chezmoiexternal.toml.tmpl during `chezmoi apply`.
    if ('glazewm' -in $selection.Names) { Install-AutoHideMouseCursor }

    # Kanata GUI shortcut — Caps Lock tap-hold (Esc/Nav) and RShift -> Meh
    $kanataExe = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\kanata_windows_gui_winIOv2_x64.exe"
    $kanataCfg = Join-Path $env:APPDATA "kanata\kanata.kbd"
    if ('glazewm' -in $selection.Names -and (Test-Path $kanataExe) -and (Test-Path $kanataCfg)) {
        $programsDir = [Environment]::GetFolderPath("Programs")
        $wsh = New-Object -ComObject WScript.Shell
        $kanataLnk = Join-Path $programsDir "Kanata.lnk"
        $sc = $wsh.CreateShortcut($kanataLnk)
        $sc.TargetPath       = $kanataExe
        $sc.Arguments        = "--cfg `"$kanataCfg`""
        $sc.WorkingDirectory = Split-Path $kanataCfg -Parent
        $sc.Description      = "Kanata (Caps Lock = Esc/Caps, RShift = Meh)"
        $sc.Save()
        Write-Success "Configured Kanata shortcut in Start Menu/Flow Launcher (autostart via GlazeWM)"
    }

    # Discord (Vencord) — inject mod and sync theme + 7 plugins (preserving user preferences)
    if ('discord' -in $selection.Names) {
        $discordDir = Join-Path $env:LOCALAPPDATA "Discord"
        if ((Test-Path $discordDir) -and (Get-Command VencordInstallerCli -ErrorAction SilentlyContinue)) {
            VencordInstallerCli -install -branch stable 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) {
                Write-Success "Injected Vencord into Discord"
            } else {
                Write-Warn "VencordInstallerCli failed — close Discord and run: VencordInstallerCli -install -branch stable"
            }
        }
        Sync-VencordSettings
    }

    # Dev TUIs — gh-dash (GitHub CLI extension) and posting (HTTP client TUI via uv)
    if ('git' -in $selection.Names -and (Get-Command gh -ErrorAction SilentlyContinue)) {
        $hasGhDash = (gh extension list 2>$null) -match "dlvhdr/gh-dash"
        if (-not $hasGhDash) {
            gh extension install dlvhdr/gh-dash 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) {
                Write-Success "Installed gh-dash extension in GitHub CLI"
            } else {
                Write-Warn "Failed to install gh-dash (check 'gh auth status')"
            }
        } else {
            Write-Warn "gh-dash extension is already installed"
        }
    }
    if ('cli' -in $selection.Names -and (Get-Command uv -ErrorAction SilentlyContinue)) {
        if (-not (Get-Command posting -ErrorAction SilentlyContinue)) {
            uv tool install posting 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) {
                Write-Success "Installed posting (HTTP TUI) via uv"
            } else {
                Write-Warn "Failed to install posting — run manually: uv tool install posting"
            }
        } else {
            Write-Warn "posting is already installed"
        }
    }

    # Antigravity CLI (agy) — plugins (agy-notify, agy-powerline, figma, superpowers) + Context7 MCP
    if ('ai' -in $selection.Names -and (Get-Command agy -ErrorAction SilentlyContinue)) {
        $installedAgyPlugins = (agy plugin list 2>$null | Out-String)

        $agyNotifyDir = Join-Path $extrasRoot "agy-plugins\agy-notify"
        if ((Test-Path $agyNotifyDir) -and ($installedAgyPlugins -notmatch "\bagy-notify\b")) {
            agy plugin install $agyNotifyDir 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) { Write-Success "Installed agy-notify plugin in agy" }
        }

        foreach ($p in @(
            @{ Name = "agy-powerline"; Target = "agy-powerline" },
            @{ Name = "figma";         Target = "figma@antigravity-plugins-partners" },
            @{ Name = "superpowers";   Target = "superpowers" }
        )) {
            if ($installedAgyPlugins -match "\b$([regex]::Escape($p.Name))\b") {
                Write-Warn "agy plugin '$($p.Name)' is already installed"
            } else {
                agy plugin install $p.Target 2>&1 | Out-Null
                if ($LASTEXITCODE -eq 0) {
                    Write-Success "Installed $($p.Name) plugin in agy"
                } else {
                    Write-Warn "Failed to install '$($p.Name)' — run manually: agy plugin install $($p.Target)"
                }
            }
        }

        agy mcp add context7 https://mcp.context7.com/mcp 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) { Write-Success "Configured Context7 MCP in agy" }
    }
}

# ---------------------------------------------------------------------------
# 5b. Merge default theme + plugins into Vencord settings.json (idempotent)
# ---------------------------------------------------------------------------
function Sync-VencordSettings {
    $vcSettingsDir  = Join-Path $env:APPDATA "Vencord\settings"
    $vcSettingsPath = Join-Path $vcSettingsDir "settings.json"
    New-Item -ItemType Directory -Force $vcSettingsDir | Out-Null

    if (Test-Path $vcSettingsPath) {
        try {
            $cfg = Get-Content $vcSettingsPath -Raw -Encoding UTF8 | ConvertFrom-Json
        } catch {
            Write-Warn "Existing Vencord settings.json is invalid JSON — recreating."
            $cfg = [PSCustomObject]@{}
        }
    } else {
        $cfg = [PSCustomObject]@{}
    }

    $themes = @()
    if ($cfg.PSObject.Properties["enabledThemes"] -and $null -ne $cfg.enabledThemes) {
        $themes = @($cfg.enabledThemes)
    }
    if ($themes -notcontains "rose-pine-nebula.theme.css") {
        $themes += "rose-pine-nebula.theme.css"
    }
    $cfg | Add-Member -NotePropertyName "enabledThemes" -NotePropertyValue $themes -Force
    $cfg | Add-Member -NotePropertyName "transparent"   -NotePropertyValue $false  -Force
    $cfg | Add-Member -NotePropertyName "frameless"     -NotePropertyValue $false  -Force

    if (-not $cfg.PSObject.Properties["plugins"] -or $null -eq $cfg.plugins) {
        $cfg | Add-Member -NotePropertyName "plugins" -NotePropertyValue ([PSCustomObject]@{}) -Force
    }

    $shikiCfg = [PSCustomObject]@{
        enabled               = $true
        theme                 = "https://cdn.jsdelivr.net/gh/shikijs/textmate-grammars-themes@bc5436518111d87ea58eb56d97b3f9bec30e6b83/packages/tm-themes/themes/rose-pine.json"
        tryDiscordHighlighter = "SECONDARY"
        useDevIcon            = "GREYSCALE"
        bgOpacity             = 100
    }
    $cfg.plugins | Add-Member -NotePropertyName "ShikiCodeblocks" -NotePropertyValue $shikiCfg -Force

    foreach ($pluginName in @(
        "FixCodeblockGap",
        "NoProfileThemes",
        "PlainFolderIcon",
        "ThemeAttributes",
        "ClearURLs",
        "NoDevtoolsWarning"
    )) {
        if ($cfg.plugins.PSObject.Properties[$pluginName] -and $null -ne $cfg.plugins.$pluginName) {
            $cfg.plugins.$pluginName | Add-Member -NotePropertyName "enabled" -NotePropertyValue $true -Force
        } else {
            $cfg.plugins | Add-Member -NotePropertyName $pluginName -NotePropertyValue ([PSCustomObject]@{ enabled = $true }) -Force
        }
    }

    $cfg | ConvertTo-Json -Depth 12 | Set-Content -Path $vcSettingsPath -Encoding UTF8
    Write-Success "Synced Vencord settings.json (Rose Pine x Nebula theme + 7 plugins)"
}

# ---------------------------------------------------------------------------
# 6. Install VS Code and Antigravity IDE extensions
# ---------------------------------------------------------------------------
function Install-Extensions {
    Write-Step "Installing editor extensions..."
    $repoRoot = Get-RepoRoot
    $extensionsFile = Join-Path $repoRoot "home\AppData\Roaming\Code\User\extensions.json"
    $agyExtFile     = Join-Path $repoRoot "home\AppData\Roaming\Antigravity IDE\User\extensions.json"

    foreach ($pair in @(
        @{ Editor = "code";            File = $extensionsFile; Name = "VSCode" },
        @{ Editor = "antigravity-ide"; File = $agyExtFile;     Name = "Antigravity IDE" }
    )) {
        $editorCmd = $pair.Editor
        $editorName = $pair.Name

        if (-not (Get-Command $editorCmd -ErrorAction SilentlyContinue)) {
            Write-Warn "$editorName not found in PATH — skipping extensions."
            continue
        }
        if (-not (Test-Path $pair.File)) {
            Write-Warn "extensions.json not found for $editorName — skipping."
            continue
        }

        $extensions = (Get-Content $pair.File | ConvertFrom-Json).recommendations
        Write-Host "  Installing $($extensions.Count) extensions in $editorName..." -ForegroundColor DarkGray

        $ok = 0; $fail = 0
        foreach ($ext in $extensions) {
            & $editorCmd --install-extension $ext --force 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) { $ok++ } else { $fail++ }
        }
        Write-Success "${editorName}: $ok extensions installed ($fail failed)"
    }
}

# ---------------------------------------------------------------------------
# 7. Final checklist — optional manual actions
# ---------------------------------------------------------------------------
function Show-ManualChecklist {
    Write-Host ""
    Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor DarkGray
    Write-Host "  📋 CHECKLIST — Optional manual actions" -ForegroundColor Yellow
    Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor DarkGray
    Write-Host ""
    if ('editors' -in $selection.Names) {
        Write-Host "  [ ] VSCode — enable Custom UI Style (macOS-style titlebar):" -ForegroundColor White
        Write-Host "      1. Run in an elevated PowerShell (if VSCode is in Program Files):" -ForegroundColor DarkGray
        Write-Host "         icacls 'C:\Program Files\Microsoft VS Code' /grant `"`$env:USERNAME:(OI)(CI)F`" /T" -ForegroundColor DarkGray
        Write-Host "      2. In VSCode, run Ctrl+Shift+P -> 'Custom UI Style: Reload' and restart" -ForegroundColor DarkGray
        Write-Host ""
    }
    if ('themes' -in $selection.Names) {
        Write-Host "  [ ] Windhawk — restore profile and settings for all 53 mods:" -ForegroundColor White
        Write-Host "      1. Install Windhawk: https://windhawk.net" -ForegroundColor DarkGray
        Write-Host "      2. Close Windhawk and run as Admin in the chezmoi repo directory:" -ForegroundColor DarkGray
        Write-Host "         Copy-Item '.\extras\windhawk\userprofile.json' 'C:\ProgramData\Windhawk\userprofile.json' -Force" -ForegroundColor DarkGray
        Write-Host "         reg import '.\extras\windhawk\mods-settings.reg'" -ForegroundColor DarkGray
        Write-Host "      3. Restart Windhawk to re-import all mods + themes" -ForegroundColor DarkGray
        Write-Host "      4. Enable zero-UAC palette/WinUI/XAML sync (1x as Admin, or pass -RunAdminSetup):" -ForegroundColor DarkGray
        Write-Host "         & '.\extras\windhawk\setup-windhawk-ctl-acl.ps1'" -ForegroundColor DarkGray
        Write-Host ""
        Write-Host "  [ ] Windows Themes (Niivu AYU NA buttonless Dark/Light — Accent, Dark/Light & Bibata sync automatically):" -ForegroundColor White
        Write-Host "      (With Windhawk + uxtheme-hook active) run as Admin in the chezmoi repo directory:" -ForegroundColor DarkGray
        Write-Host "      & '.\extras\windows-themes\setup-phase3-admin.ps1'" -ForegroundColor DarkGray
        Write-Host "      # Or copy AYU visual styles manually with wildcard (avoiding nested AYU\AYU\):" -ForegroundColor DarkGray
        Write-Host "      Copy-Item '.\extras\windows-themes\AYU\*' 'C:\Windows\Resources\Themes\AYU\' -Recurse -Force" -ForegroundColor DarkGray
        Write-Host "      # Then, in a normal (non-Admin) PowerShell:" -ForegroundColor DarkGray
        Write-Host "      & '.\extras\windows-themes\apply-windows-theme.ps1' -ForceVisualStyle" -ForegroundColor DarkGray
        Write-Host ""
    }
    if ('discord' -in $selection.Names) {
        Write-Host "  [ ] Discord — Rose Pine x Nebula theme (Vencord):" -ForegroundColor White
        Write-Host "      If you install Discord after bootstrap, close Discord and run:" -ForegroundColor DarkGray
        Write-Host "      VencordInstallerCli -install -branch stable" -ForegroundColor DarkGray
        Write-Host ""
    }
    if ('zen' -in $selection.Names) {
        Write-Host "  [ ] Zen Browser — Nebula + Mods + Vimium:" -ForegroundColor White
        Write-Host "      CSS (chrome/), mods (zen-themes), containers, customKeys, and user.js are synced by chezmoi hooks." -ForegroundColor DarkGray
        Write-Host "      If you install Zen after this script, re-run 'chezmoi apply' after creating a profile." -ForegroundColor DarkGray
        Write-Host "      For the Vimium theme: Ctrl+Shift+A -> Vimium -> Preferences -> Restore from backup -> ~/.config/zen/vimium-options.json" -ForegroundColor DarkGray
        Write-Host ""
    }
    if ('ai' -in $selection.Names) {
        Write-Host "  [ ] Antigravity CLI — if installed after bootstrap:" -ForegroundColor White
        Write-Host "      agy plugin install agy-powerline ; agy plugin install figma@antigravity-plugins-partners ; agy plugin install superpowers" -ForegroundColor DarkGray
        Write-Host "      (statusline is tracked in ~/.agy-powerline/statusline.config.json)" -ForegroundColor DarkGray
        Write-Host ""
    }
    if ('glazewm' -in $selection.Names) {
        Write-Host "  [ ] GlazeWM — launch at logon:" -ForegroundColor White
        Write-Host "      Add glazewm.exe to Task Scheduler or your Startup Folder" -ForegroundColor DarkGray
        Write-Host ""
    }
    if ('desktop-tools' -in $selection.Names) {
        Write-Host "  [ ] CopyQ — apply theme and shortcuts (managed via GlazeWM):" -ForegroundColor White
        Write-Host '      In a non-elevated PowerShell, run & "$HOME\.config\copyq\apply.ps1".' -ForegroundColor DarkGray
        Write-Host ""
    }
    if ('wezterm' -in $selection.Names) {
        Write-Host "  [ ] JetBrainsMono Nerd Font — verify installation:" -ForegroundColor White
        Write-Host "      scoop install nerd-fonts/JetBrainsMono-NF" -ForegroundColor DarkGray
        Write-Host "      (or copy manually into `$env:USERPROFILE\.wezterm_fonts\)" -ForegroundColor DarkGray
        Write-Host ""
    }
    Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor DarkGray
    Write-Host ""
    Write-Success "Bootstrap complete! Restart your PC to apply all changes."
    Write-Host ""
}

# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------
Write-Header
Warn-IfElevated

if ($LockedPackages -and $SkipPackages) {
    Write-Err "Choose either -LockedPackages or -SkipPackages."
    exit 1
}
if ($LockedPackages) {
    $lockRelative = "home\dot_config\packages\windows.lock.json"
    $lockPath = Join-Path $PSScriptRoot $lockRelative
    if (-not (Test-Path -LiteralPath $lockPath)) {
        Write-Err "Run -LockedPackages from a complete dotfiles checkout."
        exit 1
    }
    $lockHash = (Get-FileHash -LiteralPath $lockPath -Algorithm SHA256 -ErrorAction Stop).Hash
    $bootstrapLock = Get-Content -LiteralPath $lockPath -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
    Write-Step "Using exact Scoop and WinGet versions from windows.lock.json"
}

$requested = $null
$selection = $null
if ($PSBoundParameters.ContainsKey('Components') -or $env:DOTFILES_COMPONENTS) {
    if (-not $PSBoundParameters.ContainsKey('Components')) { $Components = $env:DOTFILES_COMPONENTS }
    $selection = Get-ComponentSelection $Components
    $requested = $selection.Requested
}

$hasCheckout = Test-Path (Join-Path $env:USERPROFILE '.local\share\chezmoi\.git')
if ($DryRun) {
    $previewProfile = if ($hasCheckout) {
        $savedProfile = chezmoi execute-template '{{ get . `profile` | default `personal` }}'
        if ($LASTEXITCODE -ne 0 -or $savedProfile -cnotin @('personal', 'work')) { throw "Invalid machine profile." }
        $savedProfile
    } elseif ($env:DOTFILES_PROFILE) {
        $env:DOTFILES_PROFILE
    } else {
        'personal'
    }
    if ($hasCheckout -and -not $requested) { $requested = Get-SavedComponents }
    if ($requested -or (Test-Path (Join-Path (Get-RepoRoot) 'scripts\resolve-components.ps1'))) {
        $selection = Get-ComponentSelection $(if ($requested) { $requested } else { 'full' }) $previewProfile
    }
    Write-Step "Dry-run plan (no changes will be made):"
    Write-Host "  RepoUrl        : $RepoUrl" -ForegroundColor DarkGray
    Write-Host "  Profile        : $previewProfile" -ForegroundColor DarkGray
    if ($selection) {
        Write-Host "  Components     : $($selection.Requested) -> $($selection.Names -join ', ')"
    } else {
        Write-Host "  Components     : full"
    }
    Write-Host "  Packages       : $(if ($SkipPackages) { 'SKIPPED (-SkipPackages)' } else { 'Install Scoop + chezmoi + selected packages (packages.json, winget.json)' })"
    Write-Host "  Dotfiles       : chezmoi init + chezmoi apply"
    if (-not $SkipExtras) { Write-Host "  External Tools : Selected component plugins and utilities" }
    if (-not $SkipExtensions -and (!$selection -or 'editors' -in $selection.Names)) {
        Write-Host "  Extensions     : VS Code & Antigravity IDE extensions"
    }
    if ($RunAdminSetup -and (!$selection -or 'themes' -in $selection.Names)) { Write-Host "  Admin ACLs     : ENABLED" }
    Write-Host ""
    Write-Success "Dry-run complete. Re-run without -DryRun to execute."
    exit 0
}

if ($hasCheckout) { $selection = Get-ComponentSelection (Get-SavedComponents) }
if (-not $SkipPackages) {
    Install-Scoop
    Install-BootstrapPrereqs
}
Initialize-DotfilesRepo
if ($LockedPackages) {
    $sourceLock = Join-Path $env:USERPROFILE ".local\share\chezmoi\$lockRelative"
    if (-not (Test-Path -LiteralPath $sourceLock) -or
        (Get-FileHash -LiteralPath $sourceLock -Algorithm SHA256 -ErrorAction Stop).Hash -ne $lockHash) {
        Write-Err "windows.lock.json differs between bootstrap and the chezmoi checkout. Review both revisions before retrying."
        exit 1
    }
}
$machineProfile = chezmoi execute-template '{{ get . `profile` | default `personal` }}'
if ($LASTEXITCODE -ne 0 -or $machineProfile -cnotin @("personal", "work")) {
    Write-Err "Could not resolve a valid chezmoi machine profile."
    exit 1
}
$selection = Get-ComponentSelection (Get-SavedComponents) $machineProfile
if (-not $selection) { throw 'Invalid components.' }
Set-DotfilesHooks
if (-not $SkipPackages) {
    Add-ScoopBuckets
    if ($LockedPackages) {
        $restore = Join-Path (Get-RepoRoot) "scripts\restore-packages.ps1"
        if (-not (Test-Path -LiteralPath $restore)) {
            Write-Err "Missing locked package restore script."
            exit 1
        }
        & $restore -ProfileName $machineProfile -Components $selection.Requested -Install
        if (-not $? -or $LASTEXITCODE -ne 0) { exit 1 }
    } else {
        Install-ScoopManifest
        if ($selection.Winget.Count) { Install-WingetManifest }
    }
    if ('powershell' -in $selection.Names) { Install-PowerShellModules }
}
Apply-Dotfiles
if (-not $SkipExtras) { Install-ExternalTools }
if (-not $SkipExtensions -and 'editors' -in $selection.Names) { Install-Extensions }
Invoke-AdminPhase
Show-ManualChecklist
