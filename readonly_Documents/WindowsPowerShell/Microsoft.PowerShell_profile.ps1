if ($__isInteractiveTty -or ($null -eq $__isInteractiveTty -and $env:TERM -ne 'dumb' -and -not [Console]::IsOutputRedirected)) {
    if (Get-Command starship -ErrorAction SilentlyContinue) {
        Invoke-Expression (&starship init powershell)
    }

    if (Get-Module -ListAvailable -Name PSFzf) {
        Import-Module PSFzf
        Set-PsFzfOption -EnableKeybinding
    }
}

function y {
    $tmp = [System.IO.Path]::GetTempFileName()
    yazi --cwd-file="$tmp" @args
    if (Test-Path -Path $tmp) {
        $cwd = Get-Content -Path $tmp -Raw
        if ($cwd -ne "" -and $cwd -ne $PWD.Path) {
            Set-Location -Path $cwd
        }
        Remove-Item -Path $tmp
    }
}


