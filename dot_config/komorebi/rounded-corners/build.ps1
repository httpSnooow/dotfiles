$ErrorActionPreference = "Stop"

$Csc = "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $Csc)) {
    throw "csc.exe not found at $Csc"
}

$Src = Join-Path $PSScriptRoot "Program.cs"
$Out = Join-Path $PSScriptRoot "komorebi-rounded-corners.exe"

& $Csc /nologo /platform:x64 /target:winexe /optimize+ /r:System.dll "/out:$Out" $Src
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

Write-Output "Built: $Out"
