#Requires -Version 5.1
<#
.SYNOPSIS
    Gerenciamento local-first de segredos com age + sops (0 MB RAM em idle, zero conta em nuvem).

.DESCRIPTION
    Ações disponíveis:
      -Action Init     : Gera chave pessoal age em ~/.config/sops/age/keys.txt com ACL restrita ao usuário
      -Action Status   : Mostra se a chave existe, sua chave pública (age1...) e se sops/age estão no PATH
      -Action Edit     : Abre/cria arquivo cifrado (.enc.yaml/.enc.json/.enc.env) no Neovim via sops
      -Action Encrypt  : Cifra um arquivo em disco (-File <origem> [-OutFile <destino>])
      -Action Decrypt  : Decifra um arquivo para stdout (-File <cifrado>)
      -Action Run      : Executa comando com segredos injetados apenas na memória (-File <.enc.env|.enc.yaml> -CommandArgs ...)
#>
param(
    [ValidateSet("Status", "Init", "Edit", "Encrypt", "Decrypt", "Run")]
    [string]$Action = "Status",
    [string]$File = "",
    [string]$OutFile = "",
    [string[]]$CommandArgs = @(),
    [string]$KeyPath = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
if (-not $KeyPath) {
    $KeyPath = if ($env:SOPS_AGE_KEY_FILE) { $env:SOPS_AGE_KEY_FILE } else { Join-Path $env:USERPROFILE ".config\sops\age\keys.txt" }
}

function Get-AgePublicKey([string]$path) {
    if (-not (Test-Path -LiteralPath $path)) { return "" }
    foreach ($line in (Get-Content -LiteralPath $path -Encoding UTF8 -ErrorAction SilentlyContinue)) {
        if ($line -match 'public key:\s*(age1[0-9a-z]+)') {
            return $Matches[1]
        }
    }
    return ""
}

function Format-PubKeyShort([string]$pub) {
    if (-not $pub) { return "" }
    if ($pub.Length -le 48) { return $pub }
    return "$($pub.Substring(0, 22))...$($pub.Substring($pub.Length - 10)) (post-quantum, $($pub.Length) chars)"
}

function Protect-UserOnlyAcl([string]$path) {
    try {
        $user = "$env:USERDOMAIN\$env:USERNAME"
        & icacls $path /inheritance:r /grant:r "${user}:(F)" 2>&1 | Out-Null
    } catch {
    }
}

switch ($Action) {
    "Init" {
        $ageKeygen = Get-Command age-keygen -ErrorAction SilentlyContinue
        if (-not $ageKeygen) {
            [Console]::Error.WriteLine("age-keygen não encontrado no PATH. Rode: scoop install extras/age")
            exit 1
        }
        if (Test-Path -LiteralPath $KeyPath) {
            $pub = Get-AgePublicKey $KeyPath
            Protect-UserOnlyAcl $KeyPath
            Write-Output "OK: Chave age já existe em $KeyPath"
            if ($pub) { Write-Output "Public key: $(Format-PubKeyShort $pub)" }
            exit 0
        }
        if ($DryRun) {
            Write-Output "DRY-RUN: Geraria chave age em $KeyPath com ACL restrita a $env:USERNAME"
            exit 0
        }
        $dir = Split-Path -Parent $KeyPath
        if ($dir -and -not (Test-Path -LiteralPath $dir)) {
            New-Item -ItemType Directory -Force -Path $dir | Out-Null
        }
        & $ageKeygen.Source -o $KeyPath 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $KeyPath)) {
            [Console]::Error.WriteLine("Falha ao gerar chave age em $KeyPath")
            exit 1
        }
        Protect-UserOnlyAcl $KeyPath
        $pub = Get-AgePublicKey $KeyPath
        Write-Output "OK: Chave age criada em $KeyPath (permissão restrita a $env:USERNAME)."
        Write-Output "Public key: $(Format-PubKeyShort $pub)"
        Write-Output "DICA: Guarde uma cópia offline (USB/cofre) de $KeyPath — NUNCA suba esse arquivo para o Git."
        exit 0
    }

    "Status" {
        $hasAge = [bool](Get-Command age -ErrorAction SilentlyContinue)
        $hasSops = [bool](Get-Command sops -ErrorAction SilentlyContinue)
        $hasKey = Test-Path -LiteralPath $KeyPath
        $pub = if ($hasKey) { Get-AgePublicKey $KeyPath } else { "" }
        Write-Output "age CLI    : $(if ($hasAge) { 'OK' } else { 'missing' })"
        Write-Output "sops CLI   : $(if ($hasSops) { 'OK' } else { 'missing' })"
        Write-Output "Key file   : $KeyPath ($(if ($hasKey) { 'OK' } else { 'não inicializada — rode secret-init' }))"
        if ($pub) {
            Write-Output "Public key : $(Format-PubKeyShort $pub)"
        }
        exit 0
    }

    "Edit" {
        if (-not $File) {
            [Console]::Error.WriteLine("Informe -File <caminho.enc.yaml|.enc.env|.enc.json>")
            exit 1
        }
        $pub = Get-AgePublicKey $KeyPath
        if (-not $pub) {
            [Console]::Error.WriteLine("Chave age ausente em $KeyPath. Rode 'secret-init' primeiro.")
            exit 1
        }
        $env:SOPS_AGE_KEY_FILE = $KeyPath
        if (-not $env:EDITOR) { $env:EDITOR = "nvim" }
        if ($DryRun) {
            Write-Output "DRY-RUN: sops --age $pub $File"
            exit 0
        }
        & sops --age $pub $File
        exit $LASTEXITCODE
    }

    "Encrypt" {
        if (-not $File -or -not (Test-Path -LiteralPath $File)) {
            [Console]::Error.WriteLine("Arquivo de origem não encontrado: $File")
            exit 1
        }
        $pub = Get-AgePublicKey $KeyPath
        if (-not $pub) {
            [Console]::Error.WriteLine("Chave age ausente em $KeyPath. Rode 'secret-init' primeiro.")
            exit 1
        }
        $target = if ($OutFile) { $OutFile } else { "$File.enc" }
        $env:SOPS_AGE_KEY_FILE = $KeyPath
        if ($DryRun) {
            Write-Output "DRY-RUN: sops --encrypt --age $pub --output `"$target`" `"$File`""
            exit 0
        }
        & sops --encrypt --age $pub --output $target $File
        if ($LASTEXITCODE -eq 0) { Write-Output "OK: Cifrado em $target" }
        exit $LASTEXITCODE
    }

    "Decrypt" {
        if (-not $File -or -not (Test-Path -LiteralPath $File)) {
            [Console]::Error.WriteLine("Arquivo cifrado não encontrado: $File")
            exit 1
        }
        $env:SOPS_AGE_KEY_FILE = $KeyPath
        if ($DryRun) {
            Write-Output "DRY-RUN: sops --decrypt `"$File`""
            exit 0
        }
        & sops --decrypt $File
        exit $LASTEXITCODE
    }

    "Run" {
        if (-not $File -or -not (Test-Path -LiteralPath $File)) {
            [Console]::Error.WriteLine("Arquivo cifrado não encontrado: $File")
            exit 1
        }
        if ($CommandArgs.Count -eq 0) {
            [Console]::Error.WriteLine("Informe o comando a executar após o arquivo cifrado.")
            exit 1
        }
        $env:SOPS_AGE_KEY_FILE = $KeyPath
        $cmdLine = ($CommandArgs | ForEach-Object {
            if ($_ -match '\s') { "`"$_`"" } else { $_ }
        }) -join " "
        if ($DryRun) {
            Write-Output "DRY-RUN: sops exec-env `"$File`" `"$cmdLine`""
            exit 0
        }
        & sops exec-env $File $cmdLine
        exit $LASTEXITCODE
    }
}
