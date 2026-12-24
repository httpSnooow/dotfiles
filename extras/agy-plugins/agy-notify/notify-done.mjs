import { spawn } from "node:child_process";
import path from "node:path";

async function readStdin() {
  const chunks = [];
  for await (const chunk of process.stdin) {
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString("utf8").trim();
}

function escapeXml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

try {
  const raw = await readStdin();
  const payload = raw ? JSON.parse(raw) : {};
  const reason = payload.terminationReason || "NO_TOOL_CALL";
  const fullyIdle = payload.fullyIdle !== false;

  if (fullyIdle && (reason === "NO_TOOL_CALL" || reason === "ERROR")) {
    const project = payload.cwd ? path.basename(payload.cwd) : "workspace";
    const title = `λ agy · ${project}`;
    const body =
      reason === "ERROR"
        ? "Execução encerrada com erro."
        : "Tarefa concluída — pronto para revisão.";

    const psScript = `
$ErrorActionPreference = 'SilentlyContinue'
Add-Type @"
using System;
using System.Runtime.InteropServices;
public static class WinFg {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
}
"@
$hwnd = [WinFg]::GetForegroundWindow()
[uint32]$fgPid = 0
[void][WinFg]::GetWindowThreadProcessId($hwnd, [ref]$fgPid)
$fgProc = if ($fgPid -gt 0) { (Get-Process -Id $fgPid -ErrorAction SilentlyContinue).ProcessName } else { "" }
if ($fgProc -match '^(wezterm-gui|WindowsTerminal|alacritty|kitty)$') { exit 0 }

[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml('<toast><visual><binding template="ToastGeneric"><text>${escapeXml(title)}</text><text>${escapeXml(body)}</text></binding></visual></toast>')
$toast = New-Object Windows.UI.Notifications.ToastNotification $xml
$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
`;

    const encoded = Buffer.from(psScript, "utf16le").toString("base64");
    const child = spawn(
      "powershell.exe",
      ["-NoProfile", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
      { detached: true, stdio: "ignore", windowsHide: true }
    );
    child.unref();
  }
} catch {
  // Always fail open so Stop hook never interrupts the agent loop
}

process.stdout.write("{}\n");
