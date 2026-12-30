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
    "/r:System.Management.dll",
    "/r:System.Runtime.dll",
    "/r:System.Windows.Forms.dll",
    "/r:System.Web.Extensions.dll",
    "/r:C:\Windows\System32\WinMetadata\Windows.Foundation.winmd",
    "/r:C:\Windows\System32\WinMetadata\Windows.Media.winmd",
    "/r:C:\Windows\System32\WinMetadata\Windows.Storage.winmd"
)

if ($Test) {
    $SrcDir = Join-Path $Root "src"
    $LogicFiles = Get-ChildItem -Path $SrcDir -Filter "*.cs" |
        Where-Object { $_.Name -ne "Program.cs" -and $_.Name -ne "ControlCenterForm.cs" } |
        ForEach-Object { $_.FullName }
    $TestFile = Join-Path $Root "tests\RunTests.cs"
    $TestExe = Join-Path $Root "tests\RunTests.exe"

    $ArgsList = @("/nologo", "/target:exe", "/debug+", "/out:$TestExe") + $Refs + $LogicFiles + @($TestFile)
    & $Csc @ArgsList
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }

    & $TestExe
    exit $LASTEXITCODE
} else {
    $SrcDir = Join-Path $Root "src"
    $SrcFiles = Get-ChildItem -Path $SrcDir -Filter "*.cs" | ForEach-Object { $_.FullName }
    if ($SrcFiles.Count -eq 0) {
        throw "No source files found in src\"
    }
    $TargetDir = if ($OutDir) { $OutDir } else { Join-Path $env:USERPROFILE ".glzr\control-center" }
    if (-not (Test-Path $TargetDir)) { New-Item -ItemType Directory -Force $TargetDir | Out-Null }
    $OutExe = Join-Path $TargetDir "glazewm-control-center.exe"
    $ArgsList = @("/nologo", "/target:winexe", "/optimize+", "/out:$OutExe") + $Refs + $SrcFiles
    & $Csc @ArgsList
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    Write-Output "Built: $OutExe"
}
