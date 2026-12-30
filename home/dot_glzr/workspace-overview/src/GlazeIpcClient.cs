using System;
using System.Diagnostics;
using System.IO;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace GlazeWorkspaceOverview
{
    internal static class GlazeIpc
    {
        private const string DefaultUri = "ws://127.0.0.1:6123";

        public static string QueryMonitors(int timeoutMs = 1500)
        {
            return SendSync("query monitors", timeoutMs);
        }

        public static bool SendCommand(string command, int timeoutMs = 1500)
        {
            string resp = SendSync(command, timeoutMs);
            return !string.IsNullOrEmpty(resp);
        }

        public static void ToggleScratchpad()
        {
            string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            string senderExe = Path.Combine(home, ".glzr", "scratchpad", "glazewm-scratchpad-send.exe");
            if (File.Exists(senderExe))
            {
                try
                {
                    ProcessStartInfo psi = new ProcessStartInfo
                    {
                        FileName = senderExe,
                        Arguments = "toggle",
                        UseShellExecute = false,
                        CreateNoWindow = true,
                        WindowStyle = ProcessWindowStyle.Hidden
                    };
                    using (Process p = Process.Start(psi))
                    {
                        if (p != null) p.WaitForExit(150);
                    }
                    return;
                }
                catch { }
            }
            SendCommand("command focus --workspace S");
        }

        public static void SwitchWorkspaceAnimated(string wsName)
        {
            if (string.IsNullOrWhiteSpace(wsName)) return;
            string trimmed = wsName.Trim();

            if (string.Equals(trimmed, "S", StringComparison.OrdinalIgnoreCase))
            {
                ToggleScratchpad();
                return;
            }

            // Prefer window-animations-send.exe for Hyprland slidefade transition on workspaces 1..9
            if (trimmed.Length == 1 && trimmed[0] >= '1' && trimmed[0] <= '9')
            {
                string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                string senderExe = Path.Combine(home, ".glzr", "window-animations", "glazewm-window-animations-send.exe");
                if (File.Exists(senderExe))
                {
                    try
                    {
                        ProcessStartInfo psi = new ProcessStartInfo
                        {
                            FileName = senderExe,
                            Arguments = "ws" + trimmed,
                            UseShellExecute = false,
                            CreateNoWindow = true,
                            WindowStyle = ProcessWindowStyle.Hidden
                        };
                        using (Process p = Process.Start(psi))
                        {
                            if (p != null) p.WaitForExit(150);
                        }
                        return;
                    }
                    catch { }
                }
            }

            SendCommand("command focus --workspace " + trimmed);
        }

        public static void FocusWindowClean(OverviewWindow win, OverviewSnapshot snap)
        {
            if (win == null) return;

            if (win.IsScratchpad)
            {
                ToggleScratchpad();
                ThreadPool.QueueUserWorkItem(delegate
                {
                    Thread.Sleep(80);
                    SendCommand("command focus --container-id " + win.Id);
                });
                return;
            }

            string curWs = snap != null ? snap.FocusedWorkspaceName : string.Empty;
            int curMon = snap != null ? snap.FocusedMonitorIndex : -1;

            if (string.Equals(win.WorkspaceName, curWs, StringComparison.OrdinalIgnoreCase))
            {
                SendCommand("command focus --container-id " + win.Id);
                return;
            }

            // Cross-monitor switch: no same-monitor slidefade cloak, switch & focus atomically
            if (curMon >= 0 && win.MonitorIndex != curMon)
            {
                SendCommand("command focus --workspace " + win.WorkspaceName);
                SendCommand("command focus --container-id " + win.Id);
                return;
            }

            // Same-monitor animated switch: avoid racing window-animations cloak/hide window
            OverviewWorkspace targetWs = snap != null ? snap.FindWorkspace(win.WorkspaceName) : null;
            bool onlyOrFocused = targetWs != null && (targetWs.Windows.Count <= 1 || win.HasFocus);

            SwitchWorkspaceAnimated(win.WorkspaceName);
            if (!onlyOrFocused)
            {
                ThreadPool.QueueUserWorkItem(delegate
                {
                    Thread.Sleep(220);
                    SendCommand("command focus --container-id " + win.Id);
                });
            }
        }

        public static bool MoveWindowToWorkspace(string windowId, string targetWsName)
        {
            if (string.IsNullOrWhiteSpace(windowId) || string.IsNullOrWhiteSpace(targetWsName))
                return false;
            return SendCommand("command --id " + windowId.Trim() + " move --workspace " + targetWsName.Trim());
        }

        private static string SendSync(string message, int timeoutMs)
        {
            try
            {
                return SendAsync(message, timeoutMs).GetAwaiter().GetResult();
            }
            catch
            {
                return null;
            }
        }

        private static async Task<string> SendAsync(string message, int timeoutMs)
        {
            using (CancellationTokenSource cts = new CancellationTokenSource(timeoutMs))
            using (ClientWebSocket ws = new ClientWebSocket())
            {
                await ws.ConnectAsync(new Uri(DefaultUri), cts.Token).ConfigureAwait(false);
                byte[] outBytes = Encoding.UTF8.GetBytes(message);
                await ws.SendAsync(new ArraySegment<byte>(outBytes), WebSocketMessageType.Text, true, cts.Token).ConfigureAwait(false);

                byte[] buf = new byte[16384];
                using (MemoryStream ms = new MemoryStream())
                {
                    WebSocketReceiveResult res;
                    do
                    {
                        res = await ws.ReceiveAsync(new ArraySegment<byte>(buf), cts.Token).ConfigureAwait(false);
                        if (res.MessageType == WebSocketMessageType.Close) break;
                        ms.Write(buf, 0, res.Count);
                    }
                    while (!res.EndOfMessage);

                    try
                    {
                        if (ws.State == WebSocketState.Open)
                            await ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "ok", CancellationToken.None).ConfigureAwait(false);
                    }
                    catch { }

                    return Encoding.UTF8.GetString(ms.GetBuffer(), 0, (int)ms.Length);
                }
            }
        }
    }
}
