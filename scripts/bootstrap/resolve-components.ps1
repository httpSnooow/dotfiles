#Requires -Version 5.1
param(
    [string[]]$Components = 'full',
    [ValidateSet('personal', 'work')]
    [string]$ProfileName = 'personal'
)

$ErrorActionPreference = 'Stop'
$catalogPath = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'home\.chezmoitemplates\components.json'
$catalog = Get-Content -LiteralPath $catalogPath -Raw -Encoding UTF8 | ConvertFrom-Json
$definitions = $catalog.components
$requested = @(($Components -join ',').Split(',') | ForEach-Object { $_.Trim().ToLowerInvariant() })
if ($requested -contains 'full' -and $requested.Count -gt 1) {
    throw 'Use -Components full by itself.'
}

$selected = @{}
function Add-Component([string]$Name) {
    if ($selected.ContainsKey($Name)) { return }
    if ($Name -cnotin $definitions.PSObject.Properties.Name) {
        throw "Unknown component in -Components: '$Name'."
    }
    if ($Name -eq 'discord' -and $ProfileName -eq 'work') { return }
    $selected[$Name] = $definitions.$Name
    foreach ($dependency in $definitions.$Name.requires) {
        Add-Component $dependency
    }
}

Add-Component 'core'
foreach ($id in $requested) {
    if ($id -eq 'full') {
        foreach ($item in $definitions.PSObject.Properties.Name) { Add-Component $item }
    } elseif ($id -cin $catalog.presets.PSObject.Properties.Name) {
        foreach ($item in $catalog.presets.$id) { Add-Component $item }
    } else {
        Add-Component $id
    }
}

$names = @($definitions.PSObject.Properties.Name | Where-Object { $selected.ContainsKey($_) })
[pscustomobject]@{
    Requested = ($requested | Select-Object -Unique) -join ','
    Names = $names
    Scoop = @($selected.Values.scoop | Sort-Object -Unique)
    Winget = @($selected.Values.winget | Sort-Object -Unique)
}
