using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;

namespace GlazeOsd
{
    public sealed class GlazeModeWatcher : IDisposable
    {
        private const string DefaultUri = "ws://127.0.0.1:6123";
        private readonly string _ipcUri;
        private readonly CancellationTokenSource _cts = new CancellationTokenSource();
        private Task _worker;
        private string _lastMode = string.Empty;
        private bool _disposed;

        public event Action<string> ModeChanged;

        public GlazeModeWatcher(string ipcUri = DefaultUri)
        {
            _ipcUri = string.IsNullOrWhiteSpace(ipcUri) ? DefaultUri : ipcUri;
        }

        public void Start()
        {
            if (_disposed || _worker != null)
                return;
            _worker = Task.Run(async () => await RunLoopAsync(_cts.Token).ConfigureAwait(false));
        }

        public static bool TryParseBindingModesEvent(string payload, out string activeModeLabel)
        {
            activeModeLabel = string.Empty;
            if (string.IsNullOrWhiteSpace(payload))
                return false;
            if (payload.IndexOf("\"binding_modes_changed\"", StringComparison.Ordinal) < 0)
                return false;

            try
            {
                JavaScriptSerializer serializer = new JavaScriptSerializer();
                Dictionary<string, object> root = serializer.Deserialize<Dictionary<string, object>>(payload);
                if (root == null) return false;

                object dataObj;
                if (!root.TryGetValue("data", out dataObj)) return false;
                Dictionary<string, object> data = dataObj as Dictionary<string, object>;
                if (data == null) return false;

                object modesObj;
                if (!data.TryGetValue("newBindingModes", out modesObj))
                    return false;

                ArrayList modes = modesObj as ArrayList;
                if (modes == null || modes.Count == 0)
                {
                    activeModeLabel = string.Empty;
                    return true;
                }

                List<string> labels = new List<string>();
                for (int i = 0; i < modes.Count; i++)
                {
                    Dictionary<string, object> m = modes[i] as Dictionary<string, object>;
                    if (m == null) continue;
                    string label = ExtractString(m, "displayName");
                    if (string.IsNullOrWhiteSpace(label))
                        label = ExtractString(m, "name");
                    if (!string.IsNullOrWhiteSpace(label))
                        labels.Add(label.Trim().ToUpperInvariant());
                }

                activeModeLabel = string.Join(" + ", labels.ToArray());
                return true;
            }
            catch
            {
                return false;
            }
        }

        private static string ExtractString(Dictionary<string, object> map, string key)
        {
            object raw;
            if (map.TryGetValue(key, out raw) && raw is string)
                return (string)raw;
            return string.Empty;
        }

        private async Task RunLoopAsync(CancellationToken ct)
        {
            byte[] buffer = new byte[4096];
            int backoffMs = 1000;

            while (!ct.IsCancellationRequested)
            {
                ClientWebSocket ws = new ClientWebSocket();
                try
                {
                    await ws.ConnectAsync(new Uri(_ipcUri), ct).ConfigureAwait(false);
                    backoffMs = 1000;

                    byte[] sub = Encoding.UTF8.GetBytes("sub -e binding_modes_changed");
                    await ws.SendAsync(new ArraySegment<byte>(sub), WebSocketMessageType.Text, true, ct).ConfigureAwait(false);

                    while (ws.State == WebSocketState.Open && !ct.IsCancellationRequested)
                    {
                        string msg = await ReceiveTextAsync(ws, buffer, ct).ConfigureAwait(false);
                        if (msg == null)
                            break;

                        string modeLabel;
                        if (TryParseBindingModesEvent(msg, out modeLabel) && modeLabel != _lastMode)
                        {
                            _lastMode = modeLabel;
                            Action<string> handler = ModeChanged;
                            if (handler != null)
                                handler(modeLabel);
                        }
                    }
                }
                catch (OperationCanceledException)
                {
                    break;
                }
                catch
                {
                }
                finally
                {
                    try { ws.Dispose(); } catch { }
                }

                if (ct.IsCancellationRequested)
                    break;

                try
                {
                    await Task.Delay(backoffMs, ct).ConfigureAwait(false);
                }
                catch (OperationCanceledException)
                {
                    break;
                }
                backoffMs = Math.Min(backoffMs * 2, 10000);
            }
        }

        private static async Task<string> ReceiveTextAsync(ClientWebSocket ws, byte[] buffer, CancellationToken ct)
        {
            using (MemoryStream ms = new MemoryStream())
            {
                WebSocketReceiveResult res;
                do
                {
                    res = await ws.ReceiveAsync(new ArraySegment<byte>(buffer), ct).ConfigureAwait(false);
                    if (res.MessageType == WebSocketMessageType.Close)
                        return null;
                    if (ms.Length + res.Count <= 256 * 1024)
                        ms.Write(buffer, 0, res.Count);
                }
                while (!res.EndOfMessage);

                if (res.MessageType != WebSocketMessageType.Text)
                    return null;
                return Encoding.UTF8.GetString(ms.GetBuffer(), 0, (int)ms.Length);
            }
        }

        public void Dispose()
        {
            if (_disposed) return;
            _disposed = true;
            try { _cts.Cancel(); } catch { }
            try { _cts.Dispose(); } catch { }
        }
    }
}
