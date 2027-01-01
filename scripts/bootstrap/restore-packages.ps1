#Requires -Version 5.1
param(
    [Parameter(Mandatory)]
    [ValidateSet('personal', 'work')]
    [string]$ProfileName,
    [string[]]$Components = 'full',
    [switch]$Install
)

$ErrorActionPreference = 'Stop'
$config = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'home\dot_config'
if (-not $PSBoundParameters.ContainsKey('Components') -and
    (Test-Path -LiteralPath (Join-Path $env:USERPROFILE '.local\share\chezmoi\.git'))) {
    $Components = chezmoi execute-template '{{ if hasKey . `components` }}{{ .components }}{{ else }}full{{ end }}'
    if ($LASTEXITCODE -ne 0 -or $Components.Count -ne 1 -or [string]::IsNullOrWhiteSpace($Components[0])) {
        throw 'Could not read saved components. Specify -Components explicitly.'
    }
}
$selection = & (Join-Path $PSScriptRoot 'resolve-components.ps1') -Components $Components -ProfileName $ProfileName

function Get-LockedPackages {
    $lock = Get-Content -LiteralPath (Join-Path $config 'packages\windows.lock.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $scoop = Get-Content -LiteralPath (Join-Path $config 'scoop\packages.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $winget = Get-Content -LiteralPath (Join-Path $config 'packages\winget.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $scoop.apps -or -not $winget.Sources.Packages) { throw 'Empty package manifest.' }
    foreach ($app in $scoop.apps) {
        if ($app.Name -notin $selection.Scoop) { continue }
        if ($app.Profile -and $app.Profile -ne $ProfileName) { continue }
        $key = "$($app.Source)/$($app.Name)"
        [pscustomobject]@{ Manager = 'scoop'; Name = $app.Name; Key = $key; Version = $lock.scoop.$key }
    }
    foreach ($source in $winget.Sources) {
        foreach ($app in $source.Packages) {
            $id = $app.PackageIdentifier
            if ($id -notin $selection.Winget) { continue }
            [pscustomobject]@{ Manager = 'winget'; Name = $id; Key = $id; Version = $lock.winget.$id }
        }
    }
}

function Get-WingetVersion([string]$Id) {
    $output = winget list --id $Id --exact --source winget --disable-interactivity
    if ($LASTEXITCODE -eq -1978335212) { return $null }
    if ($LASTEXITCODE -ne 0) { throw "WinGet could not check $Id (exit $LASTEXITCODE)." }
    $versions = @(foreach ($line in $output) {
        if ($line -match "(?:^|\s)$([regex]::Escape($Id))\s+(\S+)") { $Matches[1] }
    })
    if ($versions.Count -ne 1) { throw "Could not verify exactly one installed version of $Id." }
    return $versions[0]
}

function Get-MissingPackages {
    $installed = @{}
    $inventory = scoop export | Out-String | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $inventory.apps -isnot [array]) { throw 'Could not read installed Scoop packages.' }
    $wanted = @($packages | Where-Object Manager -EQ 'scoop').Name
    foreach ($item in $inventory.apps) {
        if (-not $item.Name) { throw 'Invalid Scoop inventory.' }
        if ($item.Name -notin $wanted) { continue }
        if (-not $item.Version -or $item.Info -match 'Install failed') {
            throw 'Scoop returned an incomplete installation. Check scoop list before retrying.'
        }
        if ($installed.ContainsKey($item.Name)) { throw "Multiple Scoop installs of $($item.Name)." }
        $installed[$item.Name] = $item.Version
    }
    foreach ($package in $packages) {
        $current = if ($package.Manager -eq 'scoop') { $installed[$package.Name] } else { Get-WingetVersion $package.Name }
        if (-not $current) {
            $package
        } elseif ($current -cne $package.Version) {
            throw "$($package.Key) is $current, expected $($package.Version). Resolve the version difference before retrying."
        }
    }
}

try {
    $packages = @(Get-LockedPackages)
    if (-not $packages.Count) { throw 'Empty package manifest.' }
    foreach ($package in $packages) {
        if ($package.Name -notmatch '^[A-Za-z0-9][A-Za-z0-9._+-]*$' -or
            ($package.Manager -eq 'scoop' -and $package.Key -notmatch '^[A-Za-z0-9_-]+/[A-Za-z0-9._+-]+$') -or
            $package.Version -notmatch '^[0-9][A-Za-z0-9._+-]*$') {
            throw "Missing or invalid lock entry for $($package.Key)."
        }
    }

    $missing = @(Get-MissingPackages)
    foreach ($package in $missing) {
        Write-Host "Missing $($package.Key) $($package.Version)"
        if (-not $Install) { continue }
        if ($package.Manager -eq 'scoop') {
            scoop install "$($package.Key)@$($package.Version)"
        } else {
            winget install --id $package.Name --exact --version $package.Version --source winget --accept-package-agreements --accept-source-agreements --disable-interactivity
        }
        if ($LASTEXITCODE -ne 0) { throw "Could not install $($package.Key) (exit $LASTEXITCODE)." }
    }
    if ($missing.Count -and -not $Install) { exit 2 }
    if ($missing.Count -and @(Get-MissingPackages).Count) { throw 'Some packages are still missing. Check the installers and retry.' }
    Write-Host "Verified $($packages.Count) locked packages ($ProfileName)."
    exit 0
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
