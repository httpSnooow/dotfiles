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

        public static void SwitchWorkspaceAnimated(string wsName)
        {
            if (string.IsNullOrWhiteSpace(wsName)) return;
            string trimmed = wsName.Trim();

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
                            if (p != null) p.WaitForExit(300);
                        }
                        return;
                    }
                    catch
                    {
                    }
                }
            }

            SendCommand("command focus --workspace " + trimmed);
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

                byte[] buf = new byte[8192];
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
