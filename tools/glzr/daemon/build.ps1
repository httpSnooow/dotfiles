param(
    [switch]$Test,
    [string]$OutPath = "",
    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$GlzrRoot = Split-Path -Parent $Root
$Csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $Csc)) {
    throw "csc.exe not found at $Csc"
}

$WpfDir = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF"
$Refs = @(
    "/r:System.dll",
    "/r:System.Core.dll",
    "/r:System.Drawing.dll",
    "/r:System.Windows.Forms.dll",
    "/r:System.Web.Extensions.dll",
    "/r:System.Management.dll",
    "/r:System.Runtime.Serialization.dll",
    "/r:$WpfDir\UIAutomationClient.dll",
    "/r:$WpfDir\UIAutomationTypes.dll",
    "/r:$WpfDir\WindowsBase.dll"
)

if ($Test) {
    $LogicFile = Join-Path $Root "src\DaemonSupervisor.cs"
    $TestFile = Join-Path $Root "tests\RunTests.cs"
    $TestExe = Join-Path $env:TEMP "GlazeDaemonTests.exe"

    $ArgsList = @("/nologo", "/target:exe", "/debug+", "/out:$TestExe") + $Refs + @($LogicFile, $TestFile)
    & $Csc @ArgsList
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    & $TestExe
    exit $LASTEXITCODE
} else {
    $components = Get-Content -LiteralPath (Join-Path $GlzrRoot "components.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    $modules = @($components | Where-Object hosted -EQ $true | Select-Object -ExpandProperty dir)
    if (-not $modules.Count) { throw "No hosted GlazeWM modules in components.json." }
    $ModuleDirs = @("daemon") + $modules
    $SrcFiles = New-Object System.Collections.Generic.List[string]
    foreach ($dir in $ModuleDirs) {
        $srcPath = Join-Path $GlzrRoot "$dir\src"
        if (-not (Test-Path $srcPath)) {
            throw "Missing module src directory: $srcPath"
        }
        foreach ($f in (Get-ChildItem -Path $srcPath -Filter "*.cs" | Sort-Object Name)) {
            $SrcFiles.Add($f.FullName)
        }
    }
    if ($SrcFiles.Count -eq 0) {
        throw "No C# source files found."
    }

    $TargetDir = if ($OutDir) { $OutDir } else { Join-Path $env:USERPROFILE ".glzr\daemon" }
    if (-not (Test-Path $TargetDir)) { New-Item -ItemType Directory -Force $TargetDir | Out-Null }
    $OutExe = if ($OutPath) { $OutPath } else { Join-Path $TargetDir "glazewm-daemon.exe" }
    $ArgsList = @("/nologo", "/target:winexe", "/optimize+", "/main:GlazeDaemon.Program", "/out:$OutExe") + $Refs + $SrcFiles.ToArray()
    & $Csc @ArgsList
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Write-Output "Built: $OutExe ($($SrcFiles.Count) source files)"

    $WatchSrc = Join-Path $Root "src\watch.c"
    if ((-not $OutPath) -and (Test-Path $WatchSrc)) {
        $GccCmd = Get-Command gcc -ErrorAction SilentlyContinue
        if (-not $GccCmd) {
            throw "gcc.exe not found in PATH to build glazewm-daemon-watch.exe"
        }
        $WatchExe = Join-Path $TargetDir "glazewm-daemon-watch.exe"
        & $GccCmd.Source -O2 -s -mwindows -municode $WatchSrc -o $WatchExe -luser32 -lkernel32
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        Write-Output "Built: $WatchExe"
    }
}
