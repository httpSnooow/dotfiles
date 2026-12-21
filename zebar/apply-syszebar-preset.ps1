#Requires -Version 5.1
<#
.SYNOPSIS
    Aplica o preset Rosé Pine x Nebula (syszebar-preset.json) no LevelDB localStorage do joarieldev.syszebar.
.DESCRIPTION
    Script PowerShell puro (zero dependências externas). Verifica integridade CRC32C do WAL LevelDB
    e anexa um WriteBatch válido com todas as chaves syszebar-* alinhadas à palette.yaml.
#>
param(
    [string]$PresetPath = (Join-Path $PSScriptRoot "syszebar-preset.json"),
    [switch]$NoRestart
)

$ErrorActionPreference = "Stop"

$ldbDir = Join-Path $env:APPDATA "zebar\webview-cache\joarieldev.syszebar\EBWebView\Default\Local Storage\leveldb"
if (-not (Test-Path $ldbDir)) {
    Write-Warning "LevelDB do joarieldev.syszebar não encontrado em '$ldbDir'. Instale/abra o pack syszebar pelo Marketplace do Zebar primeiro e rode este script novamente."
    exit 0
}

$logFile = Get-ChildItem $ldbDir -Filter "*.log" | Sort-Object Name | Select-Object -Last 1
if (-not $logFile) {
    Write-Warning "Nenhum arquivo .log encontrado em '$ldbDir'."
    exit 0
}

# Tabela CRC32C (Castagnoli 0x82F63B78) compatível com LevelDB (int64 evita overflow de int32/uint no PS 5.1)
$crcTable = New-Object uint32[] 256
for ($i = 0; $i -lt 256; $i++) {
    [int64]$c = [int64]$i
    for ($b = 0; $b -lt 8; $b++) {
        if (($c -band 1L) -ne 0L) {
            $c = ($c -shr 1) -bxor 0x82F63B78L
        } else {
            $c = $c -shr 1
        }
    }
    $crcTable[$i] = [uint32]($c -band 0xFFFFFFFFL)
}

function Get-LevelDbMaskedCrc([byte[]]$Bytes) {
    [int64]$c = 0xFFFFFFFFL
    foreach ($byte in $Bytes) {
        $idx = [int](($c -bxor [int64]$byte) -band 0xFFL)
        $c = [int64]$crcTable[$idx] -bxor ($c -shr 8)
    }
    $c = ($c -bxor 0xFFFFFFFFL) -band 0xFFFFFFFFL
    [int64]$rot = (($c -shr 15) -bor (($c -shl 17) -band 0xFFFFFFFFL)) -band 0xFFFFFFFFL
    [uint32](($rot + 0xA282EAD8L) -band 0xFFFFFFFFL)
}

function Get-VarintBytes([int]$Value) {
    $out = New-Object System.Collections.Generic.List[byte]
    $v = $Value
    while ($true) {
        $b = $v -band 0x7F
        $v = $v -shr 7
        if ($v -ne 0) {
            $out.Add([byte]($b -bor 0x80))
        } else {
            $out.Add([byte]$b)
            break
        }
    }
    return ,$out.ToArray()
}

# Encerrar Zebar temporariamente para liberar LOCK do LevelDB
$zebarProc = Get-Process -Name "zebar" -ErrorAction SilentlyContinue
$wasRunning = $null -ne $zebarProc
if ($wasRunning) {
    $zebarProc | Stop-Process -Force
    Start-Sleep -Seconds 2
    Get-CimInstance Win32_Process -Filter "Name = 'msedgewebview2.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like "*joarieldev.syszebar*" } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Milliseconds 600
}

try {
    [byte[]]$data = [System.IO.File]::ReadAllBytes($logFile.FullName)

    # Percorrer registros válidos existentes e obter o último sequence number
    $off = 0
    [uint64]$maxSeq = 0
    $validEnd = 0
    while (($off + 7) -le $data.Length) {
        $rem = 32768 - ($off % 32768)
        if ($rem -lt 7) {
            $off += $rem
            $validEnd = $off
            continue
        }
        $storedCrc = [BitConverter]::ToUInt32($data, $off)
        $recLen = [BitConverter]::ToUInt16($data, $off + 4)
        $rtype = $data[$off + 6]
        if (($off + 7 + $recLen) -gt $data.Length) { break }

        $crcBuf = New-Object byte[] ($recLen + 1)
        [Array]::Copy($data, $off + 6, $crcBuf, 0, $recLen + 1)
        if ((Get-LevelDbMaskedCrc $crcBuf) -ne $storedCrc) { break }

        if ($rtype -eq 1 -and $recLen -ge 12) {
            $seq = [BitConverter]::ToUInt64($data, $off + 7)
            $cnt = [BitConverter]::ToUInt32($data, $off + 15)
            $last = $seq + $cnt - 1
            if ($last -gt $maxSeq) { $maxSeq = $last }
        }
        $off += 7 + $recLen
        $validEnd = $off
    }

    $preset = Get-Content $PresetPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $entries = @()
    foreach ($prop in $preset.PSObject.Properties) {
        $val = if ($prop.Value -is [string]) {
            $prop.Value
        } else {
            ($prop.Value | ConvertTo-Json -Compress -Depth 8)
        }
        $entries += @{ Key = $prop.Name; Value = $val }
    }

    [byte[]]$keyPrefix = [System.Text.Encoding]::UTF8.GetBytes("_http://127.0.0.1:6124") + [byte[]]@(0, 1)
    $batch = New-Object System.Collections.Generic.List[byte]
    $batch.AddRange([BitConverter]::GetBytes([uint64]($maxSeq + 1)))
    $batch.AddRange([BitConverter]::GetBytes([uint32]$entries.Count))

    foreach ($entry in $entries) {
        $kBytes = [System.Text.Encoding]::UTF8.GetBytes($entry.Key)
        $fullKey = New-Object byte[] ($keyPrefix.Length + $kBytes.Length)
        [Array]::Copy($keyPrefix, 0, $fullKey, 0, $keyPrefix.Length)
        [Array]::Copy($kBytes, 0, $fullKey, $keyPrefix.Length, $kBytes.Length)

        $vText = [System.Text.Encoding]::UTF8.GetBytes($entry.Value)
        $fullVal = New-Object byte[] (1 + $vText.Length)
        $fullVal[0] = [byte]1
        [Array]::Copy($vText, 0, $fullVal, 1, $vText.Length)

        $batch.Add([byte]1) # kTypeValue
        $batch.AddRange((Get-VarintBytes $fullKey.Length))
        $batch.AddRange($fullKey)
        $batch.AddRange((Get-VarintBytes $fullVal.Length))
        $batch.AddRange($fullVal)
    }

    $batchArr = $batch.ToArray()
    $out = New-Object System.Collections.Generic.List[byte]
    if ($validEnd -gt 0) {
        $prefixSlice = New-Object byte[] $validEnd
        [Array]::Copy($data, 0, $prefixSlice, 0, $validEnd)
        $out.AddRange($prefixSlice)
    }

    # Garantir alinhamento de bloco 32KB do LevelDB
    $blockRem = 32768 - ($out.Count % 32768)
    if ($blockRem -lt (7 + $batchArr.Length)) {
        for ($p = 0; $p -lt $blockRem; $p++) { $out.Add([byte]0) }
    }

    $crcInput = New-Object byte[] (1 + $batchArr.Length)
    $crcInput[0] = [byte]1 # kFullType
    [Array]::Copy($batchArr, 0, $crcInput, 1, $batchArr.Length)
    $recCrc = Get-LevelDbMaskedCrc $crcInput

    $out.AddRange([BitConverter]::GetBytes([uint32]$recCrc))
    $out.AddRange([BitConverter]::GetBytes([uint16]$batchArr.Length))
    $out.Add([byte]1)
    $out.AddRange($batchArr)

    [System.IO.File]::WriteAllBytes($logFile.FullName, $out.ToArray())
    Write-Host "  Preset syszebar Rosé Pine x Nebula aplicado ($($entries.Count) chaves, $($out.Count) bytes)" -ForegroundColor Green
} finally {
    if ($wasRunning -and -not $NoRestart) {
        $zebarExe = "C:\Program Files\glzr.io\Zebar\zebar.exe"
        if (Test-Path $zebarExe) {
            Start-Process explorer.exe $zebarExe
        }
    }
}
