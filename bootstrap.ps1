#Requires -Version 5.1
<#
.SYNOPSIS
    Modular bootstrap script to provision a clean Windows 11 machine with httpSnooow/dotfiles.

.DESCRIPTION
    Installs Scoop, buckets, CLI/desktop packages, applies dotfiles via chezmoi,
    syncs external app configs, and installs editor extensions in user-space.
    Supports modular flags (-DryRun, -SkipPackages, -SkipExtras, -SkipExtensions,
    -RunAdminSetup, -RepoUrl) for forks and selective adoption.

.NOTES
    Repository: https://github.com/httpSnooow/dotfiles
    Author: httpSnooow
#>
param(
    [switch]$RunAdminSetup,
    [switch]$SkipPackages,
    [switch]$SkipExtras,
    [switch]$SkipExtensions,
    [switch]$DryRun,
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
# 0. Check privileges (user-space default; elevation only for Admin phase)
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

function Invoke-AdminPhase {
    if (-not $RunAdminSetup) { return }
    Write-Step "Privileged phase (Windhawk ACL + Phase 3 Nilesoft/LockScreen)..."
    $chezmoiSrc = Join-Path $env:USERPROFILE ".local\share\chezmoi"
    $scriptsToRun = @(
        (Join-Path $chezmoiSrc "extras\windhawk\setup-windhawk-ctl-acl.ps1"),
        (Join-Path $chezmoiSrc "extras\windows-themes\setup-phase3-admin.ps1")
    ) | Where-Object { Test-Path $_ }
    if ($scriptsToRun.Count -eq 0) {
        Write-Warn "No privileged setup scripts found in $chezmoiSrc."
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
# 1. Install Scoop
# ---------------------------------------------------------------------------
function Install-Scoop {
    Write-Step "Checking Scoop..."
    if (Get-Command scoop -ErrorAction SilentlyContinue) {
        Write-Success "Scoop is already installed ($(scoop --version | Select-Object -First 1))"
        return
    }
    Write-Host "  Installing Scoop..." -ForegroundColor DarkGray
    Set-ExecutionPolicy RemoteSigned -Scope CurrentUser -Force
    try {
        Invoke-RestMethod -Uri https://get.scoop.sh | Invoke-Expression
        Write-Success "Scoop installed successfully"
    } catch {
        Write-Err "Failed to install Scoop: $_"
        exit 1
    }
    # Reload PATH
    $env:PATH = [System.Environment]::GetEnvironmentVariable("PATH", "Machine") + ";" +
                [System.Environment]::GetEnvironmentVariable("PATH", "User")
}

# ---------------------------------------------------------------------------
# 2. Add required Scoop buckets
# ---------------------------------------------------------------------------
function Add-ScoopBuckets {
    Write-Step "Configuring Scoop buckets..."
    $buckets = @("extras", "nerd-fonts", "versions")
    foreach ($bucket in $buckets) {
        $installed = scoop bucket list 2>$null | Where-Object { $_ -match "^$bucket\s" }
        if ($installed) {
            Write-Warn "Bucket '$bucket' already added"
        } else {
            scoop bucket add $bucket 2>$null
            Write-Success "Bucket '$bucket' added"
        }
    }
}

# ---------------------------------------------------------------------------
# 3. Install apps via Scoop
# ---------------------------------------------------------------------------
function Install-Apps {
    Write-Step "Installing applications..."

    # Locate packages.json (in the chezmoi repo it lives at home\dot_config\scoop\packages.json)
    $packagesFile = @(
        (Join-Path $PSScriptRoot "home\dot_config\scoop\packages.json"),
        (Join-Path $PSScriptRoot "dot_config\scoop\packages.json"),
        (Join-Path $PSScriptRoot ".config\scoop\packages.json"),
        (Join-Path $env:USERPROFILE ".config\scoop\packages.json")
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($packagesFile) {
        $packages = Get-Content $packagesFile | ConvertFrom-Json
        $apps = $packages.apps
        Write-Host "  Using $($apps.Count) packages from packages.json" -ForegroundColor DarkGray
    } else {
        Write-Warn "packages.json not found. Using built-in default list."
        $apps = @(
            @{ Source = "main";       Name = "7zip"                  },
            @{ Source = "main";       Name = "ast-grep"              },
            @{ Source = "main";       Name = "atuin"                 },
            @{ Source = "main";       Name = "bat"                   },
            @{ Source = "main";       Name = "btop"                  },
            @{ Source = "main";       Name = "chezmoi"               },
            @{ Source = "main";       Name = "delta"                 },
            @{ Source = "main";       Name = "difftastic"            },
            @{ Source = "main";       Name = "dust"                  },
            @{ Source = "main";       Name = "espanso"               },
            @{ Source = "main";       Name = "eza"                   },
            @{ Source = "main";       Name = "fd"                    },
            @{ Source = "main";       Name = "fx"                    },
            @{ Source = "main";       Name = "gh"                    },
            @{ Source = "main";       Name = "git"                   },
            @{ Source = "main";       Name = "gitleaks"              },
            @{ Source = "main";       Name = "glow"                  },
            @{ Source = "main";       Name = "hyperfine"             },
            @{ Source = "main";       Name = "jq"                    },
            @{ Source = "main";       Name = "just"                  },
            @{ Source = "main";       Name = "lazydocker"            },
            @{ Source = "main";       Name = "micro"                 },
            @{ Source = "main";       Name = "mingw"                 },
            @{ Source = "main";       Name = "mise"                  },
            @{ Source = "main";       Name = "neovim"                },
            @{ Source = "main";       Name = "poppler"               },
            @{ Source = "main";       Name = "procs"                 },
            @{ Source = "main";       Name = "pwsh"                  },
            @{ Source = "main";       Name = "restic"                },
            @{ Source = "main";       Name = "sd"                    },
            @{ Source = "main";       Name = "sops"                  },
            @{ Source = "main";       Name = "starship"              },
            @{ Source = "main";       Name = "tealdeer"              },
            @{ Source = "main";       Name = "fastfetch"             },
            @{ Source = "main";       Name = "fzf"                   },
            @{ Source = "main";       Name = "ripgrep"               },
            @{ Source = "main";       Name = "uv"                    },
            @{ Source = "main";       Name = "vencord-installer-cli" },
            @{ Source = "main";       Name = "xh"                    },
            @{ Source = "main";       Name = "yazi"                  },
            @{ Source = "main";       Name = "yq"                    },
            @{ Source = "main";       Name = "yt-dlp"                },
            @{ Source = "main";       Name = "zoxide"                },
            @{ Source = "extras";     Name = "age"                   },
            @{ Source = "extras";     Name = "wezterm"               },
            @{ Source = "extras";     Name = "carapace-bin"          },
            @{ Source = "extras";     Name = "everything"            },
            @{ Source = "extras";     Name = "flow-launcher"         },
            @{ Source = "extras";     Name = "copyq"                 },
            @{ Source = "extras";     Name = "flameshot"             },
            @{ Source = "extras";     Name = "mpv"                   },
            @{ Source = "extras";     Name = "sioyek"                },
            @{ Source = "extras";     Name = "quicklook"             },
            @{ Source = "extras";     Name = "glazewm"               },
            @{ Source = "extras";     Name = "lazygit"               },
            @{ Source = "extras";     Name = "lazysql"               },
            @{ Source = "extras";     Name = "powertoys"             },
            @{ Source = "nerd-fonts"; Name = "JetBrainsMono-NF"      },
            @{ Source = "nerd-fonts"; Name = "JetBrainsMono-NF-Mono" }
        )
    }

    $installed = 0; $skipped = 0; $failed = 0
    foreach ($app in $apps) {
        $name = $app.Name
        # Check whether already installed
        $alreadyInstalled = scoop list 2>$null | Where-Object { $_ -match "^\s*$name\s" }
        if ($alreadyInstalled) {
            Write-Warn "Already installed: $name"
            $skipped++
            continue
        }
        Write-Host "  Installing $name..." -ForegroundColor DarkGray
        scoop install "$($app.Source)/$name" 2>&1 | Out-Null
        if ($LASTEXITCODE -eq 0) {
            Write-Success "Installed $name"
            $installed++
        } else {
            Write-Err "Failed to install: $name"
            $failed++
        }
    }
    Write-Host ""
    Write-Host "  Apps: $installed installed | $skipped skipped | $failed failed" -ForegroundColor DarkGray
}

# ---------------------------------------------------------------------------
# 4. Apply dotfiles with chezmoi
# ---------------------------------------------------------------------------
function Apply-Dotfiles {
    Write-Step "Applying dotfiles with chezmoi..."
    $repo = $RepoUrl

    if (-not (Get-Command chezmoi -ErrorAction SilentlyContinue)) {
        Write-Err "chezmoi not found in PATH. Check Scoop installation."
        return
    }

    $chezmoiSrc = "$env:USERPROFILE\.local\share\chezmoi"
    if (Test-Path $chezmoiSrc) {
        Write-Warn "chezmoi already initialized. Running 'chezmoi update'..."
        chezmoi update -v
    } else {
        Write-Host "  Cloning and applying $repo..." -ForegroundColor DarkGray
        chezmoi init --apply $repo
    }

    if ($LASTEXITCODE -eq 0) {
        Write-Success "Dotfiles applied successfully"
    } else {
        Write-Err "chezmoi exited with code $LASTEXITCODE"
    }
}

# ---------------------------------------------------------------------------
# 5. Install PowerShell modules (PSFzf — PS 5.1 and PS 7 / pwsh)
# ---------------------------------------------------------------------------
function Install-PowerShellModules {
    Write-Step "Installing PowerShell modules (PS 5.1 + pwsh)..."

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
# 6. Restore configs outside chezmoi's automatic $HOME scope
# ---------------------------------------------------------------------------
function Restore-ExtraConfigs {
    Write-Step "Restoring extra configs (Windows Terminal, PowerToys, bat, btop, Discord, Zen, YASB, daemons)..."
    $chezmoiSrc = Join-Path $env:USERPROFILE ".local\share\chezmoi"
    $extrasRoot = Join-Path $chezmoiSrc "extras"

    # Windows Terminal
    $wtSrc = Join-Path $extrasRoot "windows-terminal\settings.json"
    $wtDir = Get-ChildItem "$env:LOCALAPPDATA\Packages\Microsoft.WindowsTerminal*\LocalState" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ((Test-Path $wtSrc) -and $wtDir) {
        Copy-Item $wtSrc (Join-Path $wtDir.FullName "settings.json") -Force
        Write-Success "Restored Windows Terminal settings.json"
    } else {
        Write-Warn "Windows Terminal not found — restore extras/windows-terminal/settings.json manually if needed."
    }

    # PowerToys (general + PowerToys Run)
    $ptSrc = Join-Path $extrasRoot "powertoys"
    $ptDst = Join-Path $env:LOCALAPPDATA "Microsoft\PowerToys"
    if (Test-Path $ptSrc) {
        New-Item -ItemType Directory -Force $ptDst | Out-Null
        Get-ChildItem $ptSrc -Exclude "README.md", "CmdPal" | Copy-Item -Destination $ptDst -Recurse -Force
        Write-Success "Restored PowerToys settings to $ptDst"
    }

    # PowerToys Command Palette (CmdPal — MSIX package)
    $cmdPalSrc = Join-Path $extrasRoot "powertoys\CmdPal\settings.json"
    $cmdPalDir = Get-ChildItem "$env:LOCALAPPDATA\Packages\Microsoft.CommandPalette*\LocalState" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ((Test-Path $cmdPalSrc) -and $cmdPalDir) {
        Copy-Item $cmdPalSrc (Join-Path $cmdPalDir.FullName "settings.json") -Force
        Write-Success "Restored PowerToys Command Palette settings.json"
    }

    # Flow Launcher — theme + settings + plugins
    $flSrc = Join-Path $extrasRoot "flow-launcher"
    $flDst = Join-Path $env:USERPROFILE "scoop\persist\flow-launcher\UserData"
    if (Test-Path $flSrc) {
        New-Item -ItemType Directory -Force $flDst | Out-Null
        Get-ChildItem $flSrc -Exclude "README.md", "install-plugins.py", "Plugins" | Copy-Item -Destination $flDst -Recurse -Force
        $flPluginSrc = Join-Path $flSrc "Plugins\KeybindCheatsheet"
        if (Test-Path $flPluginSrc) {
            $flPluginDst = Join-Path $flDst "Plugins\KeybindCheatsheet"
            New-Item -ItemType Directory -Force $flPluginDst | Out-Null
            Copy-Item (Join-Path $flPluginSrc "*") -Destination $flPluginDst -Recurse -Force
        }
        $flPluginInstaller = Join-Path $flSrc "install-plugins.py"
        if ((Test-Path $flPluginInstaller) -and (Get-Command python -ErrorAction SilentlyContinue)) {
            python $flPluginInstaller 2>&1 | Out-Null
        }
        Write-Success "Restored Flow Launcher theme, settings, and plugins to $flDst"
    }

    # mpv — borderless Hyprland-style player (portable_config)
    $mpvSrc = Join-Path $extrasRoot "mpv"
    $mpvDst = Join-Path $env:USERPROFILE "scoop\persist\mpv\portable_config"
    if (Test-Path $mpvSrc) {
        New-Item -ItemType Directory -Force $mpvDst | Out-Null
        Copy-Item (Join-Path $mpvSrc "*") -Destination $mpvDst -Recurse -Force
        Write-Success "Restored borderless mpv config to $mpvDst"
    }

    # yt-dlp — Node.js runtime + metadata
    $ytdlpSrc = Join-Path $extrasRoot "yt-dlp\yt-dlp.conf"
    $ytdlpDst = Join-Path $env:USERPROFILE "scoop\persist\yt-dlp\yt-dlp.conf"
    if (Test-Path $ytdlpSrc) {
        New-Item -ItemType Directory -Force (Split-Path $ytdlpDst -Parent) | Out-Null
        Copy-Item $ytdlpSrc $ytdlpDst -Force
        Write-Success "Restored yt-dlp.conf to $ytdlpDst"
    }

    # Sioyek — zathura-like PDF reader with synced palette
    $sioyekSrc = Join-Path $extrasRoot "sioyek"
    $sioyekDst = Join-Path $env:USERPROFILE "scoop\persist\sioyek"
    if (Test-Path $sioyekSrc) {
        New-Item -ItemType Directory -Force $sioyekDst | Out-Null
        Copy-Item (Join-Path $sioyekSrc "*") -Destination $sioyekDst -Recurse -Force
        Write-Success "Restored Sioyek prefs/keys to $sioyekDst"
    }

    # Espanso — global text expansion (config + matches in Scoop persist\.espanso)
    $espansoSrc = Join-Path $extrasRoot "espanso"
    $espansoDst = Join-Path $env:USERPROFILE "scoop\persist\espanso\.espanso"
    if ((Test-Path $espansoSrc) -and (Test-Path (Join-Path $env:USERPROFILE "scoop\apps\espanso\current"))) {
        New-Item -ItemType Directory -Force (Join-Path $espansoDst "config") | Out-Null
        New-Item -ItemType Directory -Force (Join-Path $espansoDst "match") | Out-Null
        Copy-Item (Join-Path $espansoSrc "config\default.yml") (Join-Path $espansoDst "config\default.yml") -Force
        Copy-Item (Join-Path $espansoSrc "match\base.yml") (Join-Path $espansoDst "match\base.yml") -Force
        Write-Success "Restored Espanso config/matches to $espansoDst"
    }

    # Yazi plugins (package.toml) & tealdeer cache
    if ((Get-Command ya -ErrorAction SilentlyContinue) -and (Test-Path "$env:APPDATA\yazi\config\package.toml")) {
        ya pkg install 2>&1 | Out-Null
        Write-Success "Installed Yazi plugins via ya pkg install"
    }
    if (Get-Command tldr -ErrorAction SilentlyContinue) {
        tldr --update 2>&1 | Out-Null
        Write-Success "Updated offline tealdeer (tldr) cache"
    }

    # WinGet declarative packages (home/dot_config/packages/winget.json) — YASB Reborn, Cava, Kanata GUI
    $wingetManifest = @(
        (Join-Path $chezmoiSrc "home\dot_config\packages\winget.json"),
        (Join-Path $PSScriptRoot "home\dot_config\packages\winget.json"),
        (Join-Path $env:USERPROFILE ".config\packages\winget.json")
    ) | Where-Object { Test-Path $_ } | Select-Object -First 1

    $wingetIds = @()
    if ($wingetManifest) {
        try {
            $wgJson = Get-Content -Raw -Encoding UTF8 $wingetManifest | ConvertFrom-Json
            foreach ($src in $wgJson.Sources) {
                foreach ($pkg in $src.Packages) {
                    if ($pkg.PackageIdentifier) { $wingetIds += [string]$pkg.PackageIdentifier }
                }
            }
        } catch {
            Write-Warn "Failed to parse winget.json — using built-in defaults."
        }
    }
    if ($wingetIds.Count -eq 0) {
        $wingetIds = @("AmN.yasb", "karlstav.cava", "jtroo.kanata_gui")
    }

    if (Get-Command winget -ErrorAction SilentlyContinue) {
        $wingetChecks = @{
            "AmN.yasb"         = { Test-Path "C:\Program Files\YASB\yasb.exe" }
            "karlstav.cava"    = { [bool](Get-Command cava -ErrorAction SilentlyContinue) }
            "jtroo.kanata_gui" = { Test-Path (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\kanata_windows_gui_winIOv2_x64.exe") }
        }
        foreach ($wgId in $wingetIds) {
            $isPresent = if ($wingetChecks.ContainsKey($wgId)) { & $wingetChecks[$wgId] } else { $false }
            if ($isPresent) { continue }
            winget install --id $wgId --exact --accept-package-agreements --accept-source-agreements 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) {
                Write-Success "Installed $wgId via winget"
            } else {
                Write-Warn "Failed to install $wgId — run manually: winget install --id $wgId"
            }
        }
    }

    # tacky-borders — gradient window borders (autostart via GlazeWM)
    $tbDir = Join-Path $env:USERPROFILE ".glzr\tacky-borders"
    $tbExe = Join-Path $tbDir "tacky-borders.exe"
    if (-not (Test-Path $tbExe)) {
        try {
            New-Item -ItemType Directory -Force -Path $tbDir | Out-Null
            $tbRel = Invoke-RestMethod -Uri "https://api.github.com/repos/luke-you/tacky-borders/releases/latest" -Headers @{ "User-Agent" = "dotfiles-bootstrap" }
            $tbAsset = $tbRel.assets | Where-Object { $_.name -like "*.zip" } | Select-Object -First 1
            if ($tbAsset) {
                $tbZip = Join-Path $tbDir $tbAsset.name
                Invoke-WebRequest -Uri $tbAsset.browser_download_url -OutFile $tbZip
                Expand-Archive -Path $tbZip -DestinationPath $tbDir -Force
                Write-Success "Downloaded tacky-borders to $tbExe (autostart via GlazeWM)"
            }
        } catch {
            Write-Warn "Failed to download tacky-borders — download manually from https://github.com/luke-you/tacky-borders/releases/latest"
        }
    }

    # AutoHideMouseCursor — hides idle cursor (autostart via GlazeWM)
    $ahDir = Join-Path $env:USERPROFILE ".local\bin\AutoHideMouseCursor"
    $ahExe = Join-Path $ahDir "AutoHideMouseCursor.exe"
    if (-not (Test-Path $ahExe)) {
        try {
            New-Item -ItemType Directory -Force -Path $ahDir | Out-Null
            $ahZip = Join-Path $ahDir "AutoHideMouseCursor_x64.zip"
            Invoke-WebRequest -Uri "https://www.softwareok.com/Download/AutoHideMouseCursor_x64.zip" -OutFile $ahZip
            Expand-Archive -Path $ahZip -DestinationPath $ahDir -Force
            Write-Success "Downloaded AutoHideMouseCursor to $ahExe (autostart via GlazeWM)"
        } catch {
            Write-Warn "Failed to download AutoHideMouseCursor — download manually from https://www.softwareok.com/?seite=Microsoft/AutoHideMouseCursor"
        }
    }

    # bat — BAT_CONFIG_DIR + build Rose-Pine-Nebula theme cache
    $batCfgDir = Join-Path $env:USERPROFILE ".config\bat"
    if (Test-Path $batCfgDir) {
        [Environment]::SetEnvironmentVariable("BAT_CONFIG_DIR", $batCfgDir, "User")
        $env:BAT_CONFIG_DIR = $batCfgDir
        if (Get-Command bat -ErrorAction SilentlyContinue) {
            bat cache --build 2>&1 | Out-Null
            Write-Success "Built bat theme cache (BAT_CONFIG_DIR=$batCfgDir)"
        }
    }

    # btop — config + synced theme (Scoop, WinGet package dir, and WinGet\Links)
    $btopSrc = Join-Path $extrasRoot "btop"
    $btopDsts = @(
        (Join-Path $env:USERPROFILE "scoop\apps\btop\current"),
        (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\*btop*\btop4win" -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName),
        $(if (Test-Path "$env:LOCALAPPDATA\Microsoft\WinGet\Links\btop.exe") { "$env:LOCALAPPDATA\Microsoft\WinGet\Links" })
    ) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -Unique
    if ((Test-Path $btopSrc) -and $btopDsts.Count -gt 0) {
        foreach ($btopDst in $btopDsts) {
            Copy-Item (Join-Path $btopSrc "btop.conf") (Join-Path $btopDst "btop.conf") -Force
            New-Item -ItemType Directory -Force (Join-Path $btopDst "themes") | Out-Null
            Copy-Item (Join-Path $btopSrc "themes\*") (Join-Path $btopDst "themes\") -Force
            Write-Success "Restored btop config and theme to $btopDst"
        }
    }

    # Discord (Vencord) — inject mod and sync theme + 7 plugins (preserving user preferences)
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

    # Dev TUIs — gh-dash (GitHub CLI extension) and posting (HTTP client TUI via uv)
    if (Get-Command gh -ErrorAction SilentlyContinue) {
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
    if (Get-Command uv -ErrorAction SilentlyContinue) {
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
    if (Get-Command agy -ErrorAction SilentlyContinue) {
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

    # Kanata GUI shortcut (installed via winget.json above) — Caps Lock tap-hold (Esc/Nav) and RShift -> Meh
    $kanataExe = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\kanata_windows_gui_winIOv2_x64.exe"
    $kanataCfg = Join-Path $env:APPDATA "kanata\kanata.kbd"
    if ((Test-Path $kanataExe) -and (Test-Path $kanataCfg)) {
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

    # Mousemaster — global cursor/hint navigation (warpd / wl-kbptr / Vimium) via Meh (autostart via GlazeWM)
    $mmDir = Join-Path $env:USERPROFILE ".local\bin\mousemaster"
    $mmExe = Join-Path $mmDir "mousemaster.exe"
    if (-not (Test-Path $mmExe)) {
        try {
            New-Item -ItemType Directory -Force -Path $mmDir | Out-Null
            Invoke-WebRequest -Uri "https://github.com/petoncle/mousemaster/releases/latest/download/mousemaster.exe" -OutFile $mmExe
            Write-Success "Downloaded mousemaster to $mmExe (autostart via GlazeWM)"
        } catch {
            Write-Warn "Failed to download mousemaster.exe — download manually from https://github.com/petoncle/mousemaster/releases/latest"
        }
    }

    # Bibata-Modern-Ice — Hyprland-style default cursor (downloads, registers schemes, and applies)
    $bibataScript = Join-Path $extrasRoot "windows-themes\apply-bibata-cursor.ps1"
    if (Test-Path $bibataScript) {
        try {
            & $bibataScript
            Write-Success "Installed and applied Bibata-Modern-Ice cursor"
        } catch {
            Write-Warn "Failed to install Bibata-Modern-Ice cursor — run manually: & '$bibataScript'"
        }
    }

    # Wallpaper Engine — sync theme profiles pointing to ~/Pictures/wallpapers/
    $weSyncScript = Join-Path $extrasRoot "wallpaper-engine\sync-profiles.ps1"
    if (Test-Path $weSyncScript) {
        try {
            & $weSyncScript
            Write-Success "Synced Wallpaper Engine profiles (~/Pictures/wallpapers/)"
        } catch {
            Write-Warn "Failed to sync Wallpaper Engine profiles — run manually: & '$weSyncScript'"
        }
    }

    # Zen Browser — deploy portable profile template from extras/zen/profile/ to every *.Default* profile
    $zenProfilesRoot = Join-Path $env:APPDATA "zen\Profiles"
    $zenTemplateDir  = Join-Path $extrasRoot "zen\profile"
    if ((Test-Path $zenProfilesRoot) -and (Test-Path $zenTemplateDir)) {
        $homeForward = ($env:USERPROFILE -replace '\\', '/')
        $userJsTmpl = Join-Path $zenTemplateDir "user.js.tmpl"
        $renderedUserJs = if (Test-Path $userJsTmpl) {
            (Get-Content -Raw -Encoding UTF8 $userJsTmpl).Replace("{{ .chezmoi.homeDir }}", $homeForward)
        } else { $null }
        $zenProfiles = Get-ChildItem -Directory $zenProfilesRoot | Where-Object { $_.Name -like "*.Default*" }
        foreach ($prof in $zenProfiles) {
            foreach ($item in @("chrome", "zen-themes.json", "containers.json", "customKeys.json")) {
                $srcItem = Join-Path $zenTemplateDir $item
                if (Test-Path $srcItem) {
                    Copy-Item $srcItem -Destination $prof.FullName -Recurse -Force
                }
            }
            if ($null -ne $renderedUserJs) {
                [System.IO.File]::WriteAllText((Join-Path $prof.FullName "user.js"), $renderedUserJs, [System.Text.UTF8Encoding]::new($false))
            }
            Write-Success "Synced Zen Browser theme/mods to profile '$($prof.Name)'"
        }
    }
}

# ---------------------------------------------------------------------------
# 6b. Merge default theme + plugins into Vencord settings.json (idempotent)
# ---------------------------------------------------------------------------
function Sync-VencordSettings {
    $vcSettingsDir  = Join-Path $env:APPDATA "Vencord\settings"
    $vcSettingsPath = Join-Path $vcSettingsDir "settings.json"
    New-Item -ItemType Directory -Force $vcSettingsDir | Out-Null

    if (Test-Path $vcSettingsPath) {
        try {
            $cfg = Get-Content $vcSettingsPath -Raw | ConvertFrom-Json
        } catch {
            Write-Warn "Invalid Vencord settings.json — keeping original file."
            return
        }
    } else {
        $cfg = [PSCustomObject]@{
            autoUpdate             = $true
            autoUpdateNotification = $true
            useQuickCss            = $true
            themeLinks             = @()
            enabledThemes          = @()
            frameless              = $false
            transparent            = $false
            plugins                = [PSCustomObject]@{}
        }
    }

    # Ensure base properties (PS 5.1 compatible)
    if (-not $cfg.PSObject.Properties["enabledThemes"]) {
        $cfg | Add-Member -NotePropertyName "enabledThemes" -NotePropertyValue @()
    }
    $themes = @($cfg.enabledThemes)
    if ($themes -notcontains "rose-pine-nebula.theme.css") {
        $themes += "rose-pine-nebula.theme.css"
    }
    $cfg.enabledThemes = $themes
    $cfg | Add-Member -NotePropertyName "transparent" -NotePropertyValue $false -Force
    $cfg | Add-Member -NotePropertyName "frameless"   -NotePropertyValue $false -Force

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
# 7. Install VS Code and Antigravity IDE extensions
# ---------------------------------------------------------------------------
function Install-Extensions {
    Write-Step "Installing editor extensions..."

    $extensionsFile = Join-Path $env:USERPROFILE ".local\share\chezmoi\home\AppData\Roaming\Code\User\extensions.json"
    $agyExtFile     = Join-Path $env:USERPROFILE ".local\share\chezmoi\home\AppData\Roaming\Antigravity IDE\User\extensions.json"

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
# 8. Final checklist — optional manual actions
# ---------------------------------------------------------------------------
function Show-ManualChecklist {
    Write-Host ""
    Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor DarkGray
    Write-Host "  📋 CHECKLIST — Optional manual actions" -ForegroundColor Yellow
    Write-Host "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  [ ] VSCode — enable Custom UI Style (macOS-style titlebar):" -ForegroundColor White
    Write-Host "      1. Run in an elevated PowerShell (if VSCode is in Program Files):" -ForegroundColor DarkGray
    Write-Host "         icacls 'C:\Program Files\Microsoft VS Code' /grant `"`$env:USERNAME:(OI)(CI)F`" /T" -ForegroundColor DarkGray
    Write-Host "      2. In VSCode, run Ctrl+Shift+P -> 'Custom UI Style: Reload' and restart" -ForegroundColor DarkGray
    Write-Host ""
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
    Write-Host "  [ ] Discord — Rose Pine x Nebula theme (Vencord):" -ForegroundColor White
    Write-Host "      If you install Discord after bootstrap, close Discord and run:" -ForegroundColor DarkGray
    Write-Host "      VencordInstallerCli -install -branch stable" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  [ ] Zen Browser — Nebula + Mods + Vimium:" -ForegroundColor White
    Write-Host "      CSS (chrome/), mods (zen-themes), containers, customKeys, and user.js have been synced." -ForegroundColor DarkGray
    Write-Host "      If you install Zen after this script, re-run bootstrap or 'chezmoi apply' after creating a profile." -ForegroundColor DarkGray
    Write-Host "      For the Vimium theme: Ctrl+Shift+A -> Vimium -> Preferences -> Restore from backup -> ~/.config/zen/vimium-options.json" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  [ ] Antigravity CLI — if installed after bootstrap:" -ForegroundColor White
    Write-Host "      agy plugin install agy-powerline ; agy plugin install figma@antigravity-plugins-partners ; agy plugin install superpowers" -ForegroundColor DarkGray
    Write-Host "      (statusline is tracked in ~/.agy-powerline/statusline.config.json)" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  [ ] GlazeWM — launch at logon:" -ForegroundColor White
    Write-Host "      Add glazewm.exe to Task Scheduler or your Startup Folder" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  [ ] CopyQ — apply theme and shortcuts (managed via GlazeWM):" -ForegroundColor White
    Write-Host '      In a non-elevated PowerShell, run & "$HOME\.config\copyq\apply.ps1".' -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  [ ] JetBrainsMono Nerd Font — verify installation:" -ForegroundColor White
    Write-Host "      scoop install nerd-fonts/JetBrainsMono-NF" -ForegroundColor DarkGray
    Write-Host "      (or copy manually into `$env:USERPROFILE\.wezterm_fonts\)" -ForegroundColor DarkGray
    Write-Host ""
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

if ($DryRun) {
    Write-Step "Dry-run plan (no changes will be made):"
    Write-Host "  RepoUrl        : $RepoUrl" -ForegroundColor DarkGray
    Write-Host "  Packages       : $(if ($SkipPackages) { 'SKIPPED (-SkipPackages)' } else { 'Install Scoop + buckets + packages.json' })" -ForegroundColor DarkGray
    Write-Host "  Dotfiles       : chezmoi init/update --apply" -ForegroundColor DarkGray
    Write-Host "  Extras         : $(if ($SkipExtras) { 'SKIPPED (-SkipExtras)' } else { 'WinGet, standalone tools, Windhawk/Theme/Zen/Vencord sync' })" -ForegroundColor DarkGray
    Write-Host "  Extensions     : $(if ($SkipExtensions) { 'SKIPPED (-SkipExtensions)' } else { 'VS Code & Antigravity IDE extensions' })" -ForegroundColor DarkGray
    Write-Host "  Admin ACLs     : $(if ($RunAdminSetup) { 'ENABLED (-RunAdminSetup)' } else { 'OPT-IN (pass -RunAdminSetup)' })" -ForegroundColor DarkGray
    Write-Host ""
    Write-Success "Dry-run complete. Re-run without -DryRun to execute."
    exit 0
}

if (-not $SkipPackages) {
    Install-Scoop
    Add-ScoopBuckets
    Install-Apps
}
Apply-Dotfiles
if (-not $SkipPackages) { Install-PowerShellModules }
if (-not $SkipExtras) { Restore-ExtraConfigs }
if (-not $SkipExtensions) { Install-Extensions }
Invoke-AdminPhase
Show-ManualChecklist
