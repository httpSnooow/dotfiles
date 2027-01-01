param(
    [switch]$Test,
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$Csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $Csc)) {
    throw "csc.exe not found at $Csc"
}

$Refs = @(
    "/r:System.dll",
    "/r:System.Core.dll",
    "/r:System.Drawing.dll",
    "/r:System.Windows.Forms.dll",
    "/r:System.Web.Extensions.dll"
)

$FocusSource = Join-Path $Root "..\inactive-dim\src\FocusOptions.cs"
$SrcDir = Join-Path $Root "src"
if (-not (Test-Path $SrcDir)) {
    throw "src directory not found at $SrcDir"
}

if ($Test) {
    $LogicFiles = @(Get-ChildItem -Path $SrcDir -Filter "*.cs" |
        ForEach-Object { $_.FullName })
    $TestFile = Join-Path $Root "tests\RunTests.cs"
    $TestExe = Join-Path $env:TEMP "glazewm-palette-switcher-tests.exe"

    $ArgsList = @("/nologo", "/target:exe", "/main:GlazePaletteSwitcher.Tests.RunTests", "/debug+", "/out:$TestExe") + $Refs + $FocusSource + $LogicFiles + @($TestFile)
    & $Csc @ArgsList
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    & $TestExe
    $testCode = $LASTEXITCODE
    Remove-Item -LiteralPath $TestExe -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath ([System.IO.Path]::ChangeExtension($TestExe, ".pdb")) -Force -ErrorAction SilentlyContinue
    exit $testCode
} else {
    $SrcFiles = @(Get-ChildItem -Path $SrcDir -Filter "*.cs" | ForEach-Object { $_.FullName })
    if ($SrcFiles.Count -eq 0) {
        throw "No source files found in src\"
    }
    $TargetDir = if ($OutDir) { $OutDir } else { Join-Path $env:USERPROFILE ".glzr\palette-switcher" }
    New-Item -ItemType Directory -Force $TargetDir | Out-Null
    $OutExe = Join-Path $TargetDir "glazewm-palette-switcher.exe"
    $ArgsList = @("/nologo", "/target:winexe", "/optimize+", "/out:$OutExe") + $Refs + $FocusSource + $SrcFiles
    & $Csc @ArgsList
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    Write-Output "Built: $OutExe"
}
