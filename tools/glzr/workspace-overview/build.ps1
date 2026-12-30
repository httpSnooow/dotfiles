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

if ($Test) {
    $SrcDir = Join-Path $Root "src"
    $LogicFiles = Get-ChildItem -Path $SrcDir -Filter "*.cs" |
        Where-Object { $_.Name -in @("OverviewTheme.cs", "OverviewModels.cs") } |
        ForEach-Object { $_.FullName }
    $TestFile = Join-Path $Root "tests\RunTests.cs"
    $TestExe = Join-Path $env:TEMP "GlazeWorkspaceOverviewTests.exe"

    $ArgsList = @("/nologo", "/target:exe", "/debug+", "/out:$TestExe") + $Refs + $LogicFiles + @($TestFile)
    & $Csc @ArgsList
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $TestExe
    exit $LASTEXITCODE
} else {
    $SrcDir = Join-Path $Root "src"
    $SrcFiles = Get-ChildItem -Path $SrcDir -Filter "*.cs" | ForEach-Object { $_.FullName }
    $TargetDir = if ($OutDir) { $OutDir } else { Join-Path $env:USERPROFILE ".glzr\workspace-overview" }
    if (-not (Test-Path $TargetDir)) { New-Item -ItemType Directory -Force $TargetDir | Out-Null }
    $OutExe = Join-Path $TargetDir "glazewm-workspace-overview.exe"
    $ArgsList = @("/nologo", "/target:winexe", "/optimize+", "/out:$OutExe") + $Refs + $SrcFiles
    & $Csc @ArgsList
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Output "Built: $OutExe"

    $SendSrc = Join-Path $SrcDir "send.c"
    if (Test-Path $SendSrc) {
        $GccCmd = Get-Command gcc -ErrorAction SilentlyContinue
        if (-not $GccCmd) {
            throw "gcc.exe not found in PATH to build glazewm-workspace-overview-send.exe"
        }
        $SendExe = Join-Path $TargetDir "glazewm-workspace-overview-send.exe"
        & $GccCmd.Source -O2 -s -mwindows -municode $SendSrc -o $SendExe -luser32 -lkernel32
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        Write-Output "Built: $SendExe"
    }
}
