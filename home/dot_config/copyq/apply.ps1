$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Execute em um PowerShell sem elevacao para que o CopyQ cole em apps da sessao normal.'
}

$scoopRoot = $env:SCOOP
if (-not $scoopRoot) {
    $scoopRoot = Join-Path $env:USERPROFILE 'scoop'
}

$copyq = Join-Path $scoopRoot 'apps\copyq\current\copyq.exe'
$theme = Join-Path $PSScriptRoot 'rose-pine-nebula.ini'
$stylesheet = Join-Path $PSScriptRoot 'nebula-items.css'
$chezmoiWorkingTree = Join-Path $env:USERPROFILE '.local\share\chezmoi'
$chezmoiCmd = Get-Command chezmoi -ErrorAction SilentlyContinue
if ($chezmoiCmd) {
    try {
        $srcPath = (& $chezmoiCmd.Source source-path 2>$null | Select-Object -First 1)
        if ($srcPath -and (Test-Path -LiteralPath $srcPath)) {
            $parentTree = Split-Path -Parent $srcPath
            if ($parentTree -and (Test-Path -LiteralPath (Join-Path $parentTree 'tools\copyq\copyq-geom.c'))) {
                $chezmoiWorkingTree = $parentTree
            }
        }
    } catch {}
}
$helperSource = @(
    (Join-Path $chezmoiWorkingTree 'tools\copyq\copyq-geom.c'),
    (Join-Path $PSScriptRoot 'copyq-geom.c')
) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not (Test-Path -LiteralPath $copyq -PathType Leaf)) {
    throw 'CopyQ nao encontrado. Instale com scoop install extras/copyq.'
}
if (-not (Test-Path -LiteralPath $theme -PathType Leaf)) {
    throw 'Tema rose-pine-nebula.ini nao encontrado ao lado de apply.ps1.'
}
if (-not (Test-Path -LiteralPath $stylesheet -PathType Leaf)) {
    throw 'Arquivo nebula-items.css nao encontrado ao lado de apply.ps1.'
}

# Build ultra-fast (<5ms) native Win32 helper for cursor-monitor centering + DWM rounded corners.
$helperDir = Join-Path $env:LOCALAPPDATA 'copyq-nebula'
[void] [IO.Directory]::CreateDirectory($helperDir)
$helperExe = Join-Path $helperDir 'copyq-geom.exe'
$needsBuild = -not (Test-Path -LiteralPath $helperExe -PathType Leaf)
if (-not $needsBuild -and $helperSource) {
    $needsBuild = (Get-Item -LiteralPath $helperSource).LastWriteTimeUtc -gt (Get-Item -LiteralPath $helperExe).LastWriteTimeUtc
}
if ($needsBuild) {
    $gcc = Get-Command gcc -ErrorAction SilentlyContinue
    if ($gcc -and $helperSource) {
        & $gcc.Source -O2 -s -mwindows $helperSource -o $helperExe -luser32 -lkernel32 -ldwmapi -lws2_32
        if ($LASTEXITCODE -ne 0) {
            throw "Falha ao compilar copyq-geom.c com gcc (codigo $LASTEXITCODE)."
        }
    } else {
        $csc = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
        if (-not (Test-Path -LiteralPath $csc -PathType Leaf)) {
            throw 'Nem gcc nem csc.exe encontrados para compilar o helper nativo do CopyQ.'
        }
        $fallbackCs = Join-Path $helperDir 'copyq-geom-fallback.cs'
        @'
using System;
using System.Diagnostics;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;
internal static class Program {
    private delegate bool EnumProc(IntPtr h, IntPtr l);
    [DllImport("user32.dll")] private static extern bool EnumWindows(EnumProc p, IntPtr l);
    [DllImport("user32.dll")] private static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] private static extern int GetClassName(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] private static extern IntPtr GetForegroundWindow();
    [DllImport("dwmapi.dll")] private static extern int DwmSetWindowAttribute(IntPtr h, int a, ref int v, int s);
    [STAThread]
    private static void Main(string[] args) {
        int maxW = args.Length >= 1 ? int.Parse(args[0]) : 640;
        int maxH = args.Length >= 2 ? int.Parse(args[1]) : 460;
        int borderColor = args.Length >= 3 ? unchecked((int)uint.Parse(args[2])) : 0x00C7A3BE;
        try {
            string iniPath = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".config", "copyq", "rose-pine-nebula.ini");
            if (System.IO.File.Exists(iniPath)) {
                foreach (string line in System.IO.File.ReadAllLines(iniPath)) {
                    if (line.StartsWith("num_sel_fg=#", StringComparison.Ordinal) && line.Length >= 18) {
                        string hx = line.Substring(12, 6);
                        int r = Convert.ToInt32(hx.Substring(0, 2), 16);
                        int g = Convert.ToInt32(hx.Substring(2, 2), 16);
                        int b = Convert.ToInt32(hx.Substring(4, 2), 16);
                        borderColor = (b << 16) | (g << 8) | r;
                        break;
                    }
                }
            }
        } catch { }
        var procs = Process.GetProcessesByName("copyq");
        if (procs.Length > 0) {
            var pids = new System.Collections.Generic.HashSet<uint>();
            foreach (var p in procs) pids.Add((uint)p.Id);
            EnumWindows((h, l) => {
                uint pid; GetWindowThreadProcessId(h, out pid);
                if (pids.Contains(pid)) {
                    var sb = new StringBuilder(64);
                    GetClassName(h, sb, 64);
                    string cls = sb.ToString();
                    if (cls.Contains("QWindowTool") || cls.Contains("QWindowIcon")) {
                        int r = 2;
                        try {
                            string cp = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".config", "colors", "corners.local.json");
                            if (System.IO.File.Exists(cp) && System.IO.File.ReadAllText(cp).IndexOf("\"square\"", StringComparison.OrdinalIgnoreCase) >= 0) r = 1;
                        } catch { }
                        DwmSetWindowAttribute(h, 33, ref r, 4);
                        int bc = borderColor; DwmSetWindowAttribute(h, 34, ref bc, 4);
                    }
                }
                return true;
            }, IntPtr.Zero);
        }
        IntPtr fg = GetForegroundWindow();
        Screen scr = fg != IntPtr.Zero ? Screen.FromHandle(fg) : Screen.FromPoint(Cursor.Position);
        Rectangle area = scr.WorkingArea;
        int width = Math.Min(maxW, (int)Math.Floor(area.Width * 0.9));
        int height = Math.Min(maxH, (int)Math.Floor(area.Height * 0.84));
        int x = area.Left + (area.Width - width) / 2;
        int y = area.Top + (area.Height - height) / 2;
        Console.Write("[{0},{1},{2},{3}]", x, y, (width * 72) / 96, (height * 72) / 96);
    }
}
'@ | Set-Content -LiteralPath $fallbackCs -Encoding UTF8
        & $csc /nologo /target:winexe /optimize+ "/out:$helperExe" /r:System.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll $fallbackCs
        if ($LASTEXITCODE -ne 0) {
            throw "Falha ao compilar fallback C# do helper do CopyQ (codigo $LASTEXITCODE)."
        }
    }
}

# Derive Win32 COLORREF (0x00BBGGRR) for DWM rounded border from rose-pine-nebula.ini (accent.rose).
$themeRaw = Get-Content -LiteralPath $theme -Raw
$borderHexMatch = [regex]::Match($themeRaw, '(?m)^num_sel_fg=#([0-9a-fA-F]{6})')
$borderColorRef = 0x00C7A3BE
if ($borderHexMatch.Success) {
    $hex = $borderHexMatch.Groups[1].Value
    $r = [Convert]::ToInt32($hex.Substring(0, 2), 16)
    $g = [Convert]::ToInt32($hex.Substring(2, 2), 16)
    $b = [Convert]::ToInt32($hex.Substring(4, 2), 16)
    $borderColorRef = ($b -shl 16) -bor ($g -shl 8) -bor $r
}

'true' | & $copyq eval - 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    Start-Process -FilePath $copyq -WindowStyle Hidden
    $ready = $false
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        Start-Sleep -Milliseconds 250
        'true' | & $copyq eval - 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            $ready = $true
            break
        }
    }
    if (-not $ready) {
        throw 'O CopyQ iniciou, mas nao respondeu a um comando local.'
    }
}

$configDirectory = Join-Path (Split-Path -Parent $copyq) 'config\copyq'
$themesDirectory = Join-Path $configDirectory 'themes'
[void] [IO.Directory]::CreateDirectory($themesDirectory)
Copy-Item -LiteralPath $stylesheet -Destination (Join-Path $themesDirectory 'nebula-items.css') -Force

$previewShortcut = 'available'
$copyqSettings = Join-Path $configDirectory 'copyq.ini'
if (Test-Path -LiteralPath $copyqSettings -PathType Leaf) {
    $ini = Get-Content -LiteralPath $copyqSettings -Raw
    $shortcuts = [regex]::Match($ini, '(?im)^\[Shortcuts\][^\S\r\n]*\r?\n([\s\S]*?)(?=^\[|\z)').Groups[1].Value
    if ($shortcuts -match '(?im)^[^=\r\n]+=.*(?<![+\w-])F8(?=[\s,",]|$)') {
        $previewShortcut = 'reserved'
    }
}

$configuration = @'
const themePath = str(arguments[1]);
const helperExe = JSON.stringify(str(arguments[2]));
const nativePreviewCollision = str(arguments[3]) === 'reserved';
const dwmBorderColor = JSON.stringify(String(Number(arguments[4]) || 0x00C7A3BE));

const managed = [
    {
        name: 'Nebula - Abrir historico',
        cmd: `copyq:
            if (visible()) {
                hide();
            } else {
                preview(false);
                let geometry;
                try {
                    const result = execute(${helperExe}, '640', '460', ${dwmBorderColor});
                    if (result.exit_code === 0)
                        geometry = JSON.parse(str(result.stdout));
                } catch (_) {
                }
                if (Array.isArray(geometry) && geometry.length >= 2 &&
                    geometry.every(Number.isInteger)) {
                    showAt(geometry[0], geometry[1]);
                } else {
                    show();
                }
            }`,
        enable: true,
        isGlobalShortcut: true,
        globalShortcuts: ['Alt+Shift+V']
    },
    {
        name: 'Nebula - Colar como texto simples',
        cmd: `copyq:
            const texts = selectedItemsData()
                .filter(item => item[mimeText] !== undefined)
                .map(item => str(item[mimeText]));
            if (texts.length) {
                copy(texts.join(separator()));
                hide();
                paste();
            }`,
        enable: true,
        inMenu: true,
        input: 'text/plain',
        shortcuts: ['Ctrl+Shift+Return', 'Ctrl+Shift+Enter']
    }
];

const previewCommand = {
    name: 'Nebula - Alternar pre-visualizacao',
    cmd: `copyq:
        const next = !preview();
        preview(next);
        let geometry;
        try {
            const result = execute(${helperExe}, next ? '940' : '640', next ? '500' : '460', ${dwmBorderColor});
            if (result.exit_code === 0)
                geometry = JSON.parse(str(result.stdout));
        } catch (_) {
        }
        if (Array.isArray(geometry) && geometry.length >= 2 &&
            geometry.every(Number.isInteger)) {
            showAt(geometry[0], geometry[1]);
        }`,
    enable: true,
    inMenu: true,
    shortcuts: ['F8']
};
const existing = commands();
const unmanaged = existing.filter(command => command.name !== previewCommand.name &&
    !managed.some(entry => entry.name === command.name));
const shortcutTaken = unmanaged.some(command => command.enable && command.isGlobalShortcut &&
    (command.globalShortcuts || []).some(shortcut => {
        const keys = shortcut.toLowerCase().split('+').sort();
        return keys.join('+') === 'alt+shift+v';
    }));
if (shortcutTaken)
    throw new Error('Alt+Shift+V ja esta atribuido a outro comando do CopyQ.');

const previewCollision = nativePreviewCollision || unmanaged.some(command => command.enable &&
    (command.shortcuts || []).concat(command.globalShortcuts || [])
        .some(shortcut => /^f8(?:,|$)/i.test(shortcut)));
if (!previewCollision)
    managed.push(previewCommand);

const itemSettings = new Settings(str(info('config')));
const pluginTargets = [
    ['Plugins/itemtext/use_rich_text', false],
    ['Plugins/itemtext/max_lines', 2],
    ['Plugins/itemtext/max_height', 0],
    ['Plugins/itemimage/max_image_width', 128],
    ['Plugins/itemimage/max_image_height', 64]
];
let restartNeeded = str(config('style')) !== 'Fusion';
for (let i = 0; i < pluginTargets.length; ++i) {
    const key = pluginTargets[i][0];
    const desired = pluginTargets[i][1];
    if (str(itemSettings.value(key)) !== str(desired)) {
        restartNeeded = true;
        itemSettings.setValue(key, desired);
    }
}
itemSettings.sync();

loadTheme(themePath);
config(
    'style', 'Fusion',
    'navigation_style', 1,
    'frameless_window', true,
    'always_on_top', true,
    'hide_main_window_in_task_bar', true,
    'close_on_unfocus', true,
    'close_on_unfocus_delay_ms', 250,
    'hide_tabs', true,
    'hide_toolbar', true,
    'disable_tray', false,
    'transparency', 14,
    'transparency_focused', 6,
    'activate_closes', true,
    'activate_focuses', true,
    'activate_pastes', true,
    'maxitems', 200,
    'filter_case_insensitive', true,
    'clipboard_notification_lines', 0,
    'clipboard_mime_size_limit', 'image/.*:8M;.*:100M'
);

const updated = unmanaged.concat(managed);
if (exportCommands(updated) !== (existing.length ? exportCommands(existing) : ''))
    setCommands(updated);

config('autostart', false);
if (previewCollision)
    popup('CopyQ Nebula', 'F8 ja esta em uso. Tema aplicado e atalho existente preservado.');
if (restartNeeded)
    print('RESTART_NEEDED');
'@

$copyqArguments = @('eval', '-', '--', $theme, $helperExe, $previewShortcut, $borderColorRef)
$evalOutput = ($configuration | & $copyq @copyqArguments | Out-String).Trim()
if ($LASTEXITCODE -ne 0) {
    throw "O CopyQ recusou o provisionamento (codigo $LASTEXITCODE). Consulte o log do aplicativo."
}

if ($evalOutput -match 'RESTART_NEEDED') {
    & $copyq exit 2>$null | Out-Null
    for ($wait = 0; $wait -lt 20; $wait++) {
        if (-not (Get-Process copyq -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Milliseconds 150
    }
    Start-Process -FilePath $copyq -WindowStyle Hidden
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        Start-Sleep -Milliseconds 250
        'true' | & $copyq eval - 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
    }
}

# Apply native Windows 11 rounded corners + Rose Pine border to existing CopyQ HWNDs right away.
& $helperExe 640 460 $borderColorRef | Out-Null

$startup = [Environment]::GetFolderPath('Startup')
$shortcut = Join-Path $startup 'CopyQ.lnk'
if (Test-Path -LiteralPath $shortcut -PathType Leaf) {
    Remove-Item -LiteralPath $shortcut -ErrorAction SilentlyContinue
}

Write-Host 'CopyQ configurado (inicio/encerramento gerenciados pelo GlazeWM). Abra com Alt+Shift+V.'
