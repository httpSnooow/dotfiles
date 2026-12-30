#Requires -Version 5.1
<#
.SYNOPSIS
    Automatically approves known Windhawk theme-switch confirmation prompts
    (Resource Redirect icon-cache clear, Taskbar/Explorer Styler prompts).
.DESCRIPTION
    Watches for a bounded window (default 20s) for visible top-level Win32
    dialogs (#32770) whose exact title matches the Windhawk theme-switch
    whitelist and whose owning process is a known Windows shell host
    (explorer, StartMenuExperienceHost, ShellExperienceHost, SystemSettings).

    Approves:
    - TaskDialogIndirect dialogs (DirectUIHWND child) via TDM_CLICK_BUTTON (IDYES=6).
    - MessageBox dialogs (button control IDYES=6) via WM_COMMAND (IDYES=6).

    Safety guarantees:
    - Exact case-insensitive title whitelist + process allowlist (zero false positives).
    - Per-generation cap per (Title, DialogKind) so a persistent error can never
      trigger an infinite Explorer restart loop.
    - Single-instance coordination via named Mutex + shared deadline file so rapid
      consecutive theme switches extend the active watcher without spawning duplicates.
#>
param(
    [int]$TimeoutSeconds = 20,
    [int]$PollMs = 100,
    [string[]]$Titles = @(
        "Resource Redirect - Windhawk",
        "Windows 11 Taskbar Styler - Windhawk",
        "Windows 11 File Explorer Styler - Windhawk",
        "Windows 11 Start Menu Styler - Windhawk",
        "Windows 11 Notification Center Styler - Windhawk",
        "Windows 11 Settings Styler - Windhawk"
    ),
    [string[]]$AllowedProcesses = @(
        "explorer",
        "StartMenuExperienceHost",
        "ShellExperienceHost",
        "SystemSettings"
    ),
    [int[]]$AllowedProcessIds = @(),
    [int]$MaxApprovalsPerDialogKey = 1,
    [string]$StateDir = "",
    [string]$MutexName = "Local\ChezmoiWindhawkPromptApprover_Lock",
    [switch]$ExitAfterFirst,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

if ($TimeoutSeconds -lt 1) { $TimeoutSeconds = 1 }
if ($PollMs -lt 20) { $PollMs = 20 }
if ($MaxApprovalsPerDialogKey -lt 1) { $MaxApprovalsPerDialogKey = 1 }

if (-not $StateDir) {
    $StateDir = Join-Path $env:LOCALAPPDATA "chezmoi-theme-sync"
}

$deadlineFile = Join-Path $StateDir "windhawk-prompt-approver.deadline"
$logFile = Join-Path $StateDir "windhawk-prompt-approver.log"

function Write-ApproverLog {
    param([Parameter(Mandatory = $true)][string]$Message)
    try {
        if (-not (Test-Path -LiteralPath $StateDir)) {
            New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
        }
        if ((Test-Path -LiteralPath $logFile) -and ((Get-Item -LiteralPath $logFile).Length -gt 102400)) {
            $tail = Get-Content -LiteralPath $logFile -Tail 100 -ErrorAction SilentlyContinue
            Set-Content -LiteralPath $logFile -Value $tail -Encoding UTF8 -ErrorAction SilentlyContinue
        }
        $stamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss.fff")
        Add-Content -LiteralPath $logFile -Value "[$stamp] $Message" -Encoding UTF8 -ErrorAction SilentlyContinue
    } catch {
        # Best-effort logging only
    }
}

function Write-SharedDeadline {
    param(
        [Parameter(Mandatory = $true)][datetime]$DeadlineUtc,
        [Parameter(Mandatory = $true)][string]$GenerationId
    )
    try {
        if (-not (Test-Path -LiteralPath $StateDir)) {
            New-Item -ItemType Directory -Force -Path $StateDir | Out-Null
        }
        $payload = "{0}|{1}" -f $DeadlineUtc.Ticks, $GenerationId
        Set-Content -LiteralPath $deadlineFile -Value $payload -Encoding ASCII -Force -ErrorAction SilentlyContinue
    } catch {
    }
}

function Read-SharedDeadline {
    if (-not (Test-Path -LiteralPath $deadlineFile)) { return $null }
    try {
        $raw = (Get-Content -LiteralPath $deadlineFile -Raw -Encoding ASCII -ErrorAction SilentlyContinue)
        if (-not $raw) { return $null }
        $parts = $raw.Trim().Split('|')
        if ($parts.Length -lt 2) { return $null }
        [int64]$ticks = 0
        if (-not [int64]::TryParse($parts[0], [ref]$ticks)) { return $null }
        return @{
            DeadlineUtc  = [datetime]::new($ticks, [System.DateTimeKind]::Utc)
            GenerationId = $parts[1]
        }
    } catch {
        return $null
    }
}

$myGeneration = [guid]::NewGuid().ToString("N")
$deadlineUtc = (Get-Date).ToUniversalTime().AddSeconds($TimeoutSeconds)

$mutex = $null
$hasMutex = $false
if ($MutexName) {
    Write-SharedDeadline -DeadlineUtc $deadlineUtc -GenerationId $myGeneration
    $mutex = New-Object System.Threading.Mutex($false, $MutexName)
    try {
        try {
            $hasMutex = $mutex.WaitOne(0)
        } catch [System.Threading.AbandonedMutexException] {
            $hasMutex = $true
        }
        if (-not $hasMutex) {
            Write-ApproverLog "Extended active watcher deadline (+${TimeoutSeconds}s, gen=$myGeneration)"
            Write-Output "EXTENDED: active watcher deadline updated"
            $mutex.Dispose()
            exit 0
        }
    } catch {
        if ($mutex) { $mutex.Dispose() }
        throw
    }
}

try {
    if (-not ("WindhawkPromptApproverWin32" -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public class WindhawkDialogInfo {
    public IntPtr Hwnd;
    public uint ProcessId;
    public string Title;
    public bool IsTaskDialog;
    public IntPtr YesButtonHwnd;
}

public static class WindhawkPromptApproverWin32 {
    private delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

    [DllImport("user32.dll")]
    private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

    [DllImport("user32.dll")]
    public static extern bool IsWindow(IntPtr hWnd);

    [DllImport("user32.dll")]
    private static extern bool IsWindowVisible(IntPtr hWnd);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetWindowTextLength(IntPtr hWnd);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int GetWindowText(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

    [DllImport("user32.dll")]
    private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr FindWindowEx(IntPtr hwndParent, IntPtr hwndChildAfter, string lpszClass, string lpszWindow);

    [DllImport("user32.dll")]
    private static extern IntPtr GetDlgItem(IntPtr hDlg, int nIDDlgItem);

    [DllImport("user32.dll", SetLastError = true)]
    private static extern IntPtr SendMessageTimeout(
        IntPtr hWnd,
        uint Msg,
        IntPtr wParam,
        IntPtr lParam,
        uint fuFlags,
        uint uTimeout,
        out IntPtr lpdwResult
    );

    private const uint TDM_CLICK_BUTTON = 0x0466; // WM_USER + 102
    private const uint WM_COMMAND = 0x0111;
    private const uint SMTO_ABORTIFHUNG = 0x0002;
    private const int IDYES = 6;

    public static List<WindhawkDialogInfo> FindMatchingDialogs(string[] exactTitles) {
        var result = new List<WindhawkDialogInfo>();
        if (exactTitles == null || exactTitles.Length == 0) {
            return result;
        }
        var titleSet = new HashSet<string>(exactTitles, StringComparer.OrdinalIgnoreCase);

        EnumWindows((hWnd, lParam) => {
            if (!IsWindowVisible(hWnd)) {
                return true;
            }
            var cls = new StringBuilder(64);
            if (GetClassName(hWnd, cls, cls.Capacity) <= 0 || cls.ToString() != "#32770") {
                return true;
            }
            int len = GetWindowTextLength(hWnd);
            if (len <= 0 || len > 512) {
                return true;
            }
            var titleSb = new StringBuilder(len + 1);
            GetWindowText(hWnd, titleSb, titleSb.Capacity);
            string title = titleSb.ToString();
            if (!titleSet.Contains(title)) {
                return true;
            }

            uint pid;
            GetWindowThreadProcessId(hWnd, out pid);
            bool isTaskDialog = FindWindowEx(hWnd, IntPtr.Zero, "DirectUIHWND", null) != IntPtr.Zero;
            IntPtr yesBtn = isTaskDialog ? IntPtr.Zero : GetDlgItem(hWnd, IDYES);

            if (!isTaskDialog && yesBtn == IntPtr.Zero) {
                // Not a TaskDialog and has no IDYES button (e.g., OK-only error dialog)
                return true;
            }

            result.Add(new WindhawkDialogInfo {
                Hwnd = hWnd,
                ProcessId = pid,
                Title = title,
                IsTaskDialog = isTaskDialog,
                YesButtonHwnd = yesBtn
            });
            return true;
        }, IntPtr.Zero);

        return result;
    }

    public static bool SendApproveYes(WindhawkDialogInfo info) {
        if (info == null || !IsWindow(info.Hwnd)) {
            return false;
        }
        IntPtr ignored;
        if (info.IsTaskDialog) {
            return SendMessageTimeout(
                info.Hwnd,
                TDM_CLICK_BUTTON,
                (IntPtr)IDYES,
                IntPtr.Zero,
                SMTO_ABORTIFHUNG,
                2000,
                out ignored
            ) != IntPtr.Zero;
        }
        if (info.YesButtonHwnd != IntPtr.Zero) {
            return SendMessageTimeout(
                info.Hwnd,
                WM_COMMAND,
                (IntPtr)IDYES,
                info.YesButtonHwnd,
                SMTO_ABORTIFHUNG,
                2000,
                out ignored
            ) != IntPtr.Zero;
        }
        return false;
    }
}
"@
    }

    $allowedProcSet = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($p in $AllowedProcesses) {
        if (-not [string]::IsNullOrWhiteSpace($p)) {
            [void]$allowedProcSet.Add($p.Trim())
        }
    }
    $allowedPidSet = New-Object 'System.Collections.Generic.HashSet[int]'
    foreach ($pidItem in $AllowedProcessIds) {
        [void]$allowedPidSet.Add([int]$pidItem)
    }

    function Test-ProcessAllowed {
        param([uint32]$ProcessId)
        $pidInt = [int]$ProcessId
        if ($allowedPidSet.Count -gt 0) {
            return $allowedPidSet.Contains($pidInt)
        }
        try {
            $proc = Get-Process -Id $pidInt -ErrorAction Stop
            return $allowedProcSet.Contains($proc.ProcessName)
        } catch {
            return $false
        }
    }

    $approvedByKey = @{}
    $attemptsByHwnd = @{}
    $totalApproved = 0
    $activeGeneration = $myGeneration
    $lastDeadlineCheck = [datetime]::UtcNow

    Write-ApproverLog "Started watcher (timeout=${TimeoutSeconds}s, poll=${PollMs}ms, dryRun=$DryRun, gen=$activeGeneration)"

    while ([datetime]::UtcNow -lt $deadlineUtc) {
        # Check for extended deadline / new theme-switch generation every 400ms
        if ($MutexName -and (([datetime]::UtcNow - $lastDeadlineCheck).TotalMilliseconds -ge 400)) {
            $lastDeadlineCheck = [datetime]::UtcNow
            $shared = Read-SharedDeadline
            if ($null -ne $shared) {
                if ($shared.DeadlineUtc -gt $deadlineUtc) {
                    $deadlineUtc = $shared.DeadlineUtc
                }
                if ($shared.GenerationId -ne $activeGeneration) {
                    $activeGeneration = $shared.GenerationId
                    $approvedByKey.Clear()
                    Write-ApproverLog "Adopted new generation=$activeGeneration deadline=$($deadlineUtc.ToString('o'))"
                }
            }
        }

        $matchedDialogs = [WindhawkPromptApproverWin32]::FindMatchingDialogs($Titles)
        foreach ($dlg in $matchedDialogs) {
            if (-not (Test-ProcessAllowed -ProcessId $dlg.ProcessId)) {
                continue
            }

            $kind = if ($dlg.IsTaskDialog) { "TaskDialog" } else { "MessageBox" }
            $key = "{0}|{1}" -f $dlg.Title.ToLowerInvariant(), $kind
            $hwndKey = $dlg.Hwnd.ToInt64()

            $curCount = if ($approvedByKey.ContainsKey($key)) { [int]$approvedByKey[$key] } else { 0 }
            if ($curCount -ge $MaxApprovalsPerDialogKey) {
                continue
            }

            $curAttempts = if ($attemptsByHwnd.ContainsKey($hwndKey)) { [int]$attemptsByHwnd[$hwndKey] } else { 0 }
            if ($curAttempts -ge 3) {
                continue
            }

            if ($DryRun) {
                $attemptsByHwnd[$hwndKey] = 3
                $approvedByKey[$key] = $curCount + 1
                $totalApproved++
                $msg = "DRY-RUN MATCH: '$($dlg.Title)' (kind=$kind pid=$($dlg.ProcessId))"
                Write-ApproverLog $msg
                Write-Output $msg
                if ($ExitAfterFirst) { break }
                continue
            }

            $attemptsByHwnd[$hwndKey] = $curAttempts + 1
            $sent = [WindhawkPromptApproverWin32]::SendApproveYes($dlg)
            if ($sent) {
                Start-Sleep -Milliseconds 60
                $closed = -not [WindhawkPromptApproverWin32]::IsWindow($dlg.Hwnd)
                if ($closed -or $attemptsByHwnd[$hwndKey] -ge 3) {
                    $approvedByKey[$key] = $curCount + 1
                    $totalApproved++
                    $msg = "APPROVED: '$($dlg.Title)' (kind=$kind pid=$($dlg.ProcessId) closed=$closed)"
                    Write-ApproverLog $msg
                    Write-Output $msg
                    if ($ExitAfterFirst) { break }
                }
            } else {
                Write-ApproverLog "WARN: SendApproveYes returned false for '$($dlg.Title)' (kind=$kind pid=$($dlg.ProcessId) attempt=$($attemptsByHwnd[$hwndKey]))"
            }
        }

        if ($ExitAfterFirst -and $totalApproved -gt 0) {
            break
        }

        Start-Sleep -Milliseconds $PollMs
    }

    Write-ApproverLog "Finished watcher (approved=$totalApproved gen=$activeGeneration)"
    Write-Output "OK: Windhawk prompt watcher finished (approved=$totalApproved)"
    exit 0
} finally {
    if ($hasMutex -and $mutex) {
        try { $mutex.ReleaseMutex() } catch {}
    }
    if ($mutex) {
        $mutex.Dispose()
    }
}
