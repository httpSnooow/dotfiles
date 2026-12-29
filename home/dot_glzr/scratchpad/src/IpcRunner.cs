using System;
using System.Collections.Generic;
using System.IO;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace GlazeScratchpad
{
    public sealed class ScratchpadIpcRunner : IDisposable
    {
        private const int MaxMessageBytes = 8 * 1024 * 1024;
        private readonly string _ipcUri;
        private readonly Action<string> _onLog;
        private readonly SemaphoreSlim _gate = new SemaphoreSlim(1, 1);
        private readonly byte[] _recvBuffer = new byte[8192];
        private ClientWebSocket _ws;
        private bool _disposed;

        public ScratchpadIpcRunner(string ipcUri, Action<string> onLog)
        {
            _ipcUri = string.IsNullOrWhiteSpace(ipcUri) ? "ws://127.0.0.1:6123" : ipcUri;
            _onLog = onLog;
        }

        public ScratchpadState Execute(ScratchpadOptions options, ScratchpadState currentState)
        {
            return ExecuteOneShotAsync(options, currentState).GetAwaiter().GetResult();
        }

        public async Task WarmConnectAsync(CancellationToken ct)
        {
            await _gate.WaitAsync(ct).ConfigureAwait(false);
            try
            {
                await EnsureConnectedAsync(ct).ConfigureAwait(false);
            }
            catch
            {
                // GlazeWM may still be starting; reconnect lazily on demand.
            }
            finally
            {
                _gate.Release();
            }
        }

        public async Task<ScratchpadState> ExecutePersistentAsync(
            ScratchpadOptions options,
            ScratchpadState currentState,
            CancellationToken ct)
        {
            await _gate.WaitAsync(ct).ConfigureAwait(false);
            try
            {
                for (int attempt = 0; attempt < 2; attempt++)
                {
                    using (CancellationTokenSource timeoutCts = CancellationTokenSource.CreateLinkedTokenSource(ct))
                    {
                        timeoutCts.CancelAfter(Math.Max(2000, options.SpawnTimeoutMs + 1500));
                        try
                        {
                            await EnsureConnectedAsync(timeoutCts.Token).ConfigureAwait(false);
                            bool subscribedOnSocket = false;
                            ScratchpadState updated = await RunOnSocketAsync(_ws, options, currentState, timeoutCts.Token, delegate { subscribedOnSocket = true; }).ConfigureAwait(false);
                            // If spawn subscribed to window_managed, reset socket so idle socket stays event-free
                            if (subscribedOnSocket)
                            {
                                ResetSocket();
                            }
                            return updated;
                        }
                        catch (OperationCanceledException)
                        {
                            ResetSocket();
                            if (ct.IsCancellationRequested)
                                throw;
                        }
                        catch (Exception ex)
                        {
                            ResetSocket();
                            if (attempt == 1)
                            {
                                Log("Persistent IPC error (" + options.Action + "): " + ex.Message);
                            }
                        }
                    }
                }
                return currentState ?? new ScratchpadState();
            }
            finally
            {
                _gate.Release();
            }
        }

        private async Task<ScratchpadState> ExecuteOneShotAsync(ScratchpadOptions options, ScratchpadState currentState)
        {
            using (CancellationTokenSource cts = new CancellationTokenSource(TimeSpan.FromMilliseconds(Math.Max(2000, options.SpawnTimeoutMs + 1500))))
            using (ClientWebSocket ws = new ClientWebSocket())
            {
                await ws.ConnectAsync(new Uri(_ipcUri), cts.Token).ConfigureAwait(false);
                ScratchpadState finalState = await RunOnSocketAsync(ws, options, currentState, cts.Token, null).ConfigureAwait(false);

                try
                {
                    if (ws.State == WebSocketState.Open)
                    {
                        await ws.CloseAsync(WebSocketCloseStatus.NormalClosure, "done", CancellationToken.None).ConfigureAwait(false);
                    }
                }
                catch
                {
                }

                return finalState;
            }
        }

        private async Task<ScratchpadState> RunOnSocketAsync(
            ClientWebSocket ws,
            ScratchpadOptions options,
            ScratchpadState currentState,
            CancellationToken ct,
            Action onSubscribed)
        {
            string monitorsJson = await SendAndReceiveClientResponseAsync(ws, "query monitors", ct).ConfigureAwait(false);
            GlazeTreeSnapshot tree = GlazeTreeParser.ParseMonitorsResponse(monitorsJson);
            if (tree == null)
            {
                Log("Failed to parse query monitors response.");
                return currentState ?? new ScratchpadState();
            }

            ScratchpadPlan plan;
            if (options.Action == ScratchpadAction.Stash)
                plan = ScratchpadEngine.PlanStash(tree, currentState, options);
            else if (options.Action == ScratchpadAction.ToggleNamed)
                plan = ScratchpadEngine.PlanToggleNamed(tree, currentState, options);
            else
                plan = ScratchpadEngine.PlanToggle(tree, currentState, options);

            for (int i = 0; i < plan.Commands.Count; i++)
            {
                await SendAndReceiveClientResponseAsync(ws, plan.Commands[i], ct).ConfigureAwait(false);
            }

            ScratchpadState finalState = plan.NextState;

            if (plan.ShouldSpawn && !string.IsNullOrWhiteSpace(plan.SpawnCommand))
            {
                HashSet<string> knownIds = tree.CollectAllWindowIds();

                if (onSubscribed != null)
                    onSubscribed();

                await SendAndReceiveClientResponseAsync(ws, "sub -e window_managed", ct).ConfigureAwait(false);
                await SendAndReceiveClientResponseAsync(ws, "command shell-exec " + plan.SpawnCommand, ct).ConfigureAwait(false);

                string spawnedId = await WaitForNewManagedWindowIdAsync(ws, knownIds, options.SpawnTimeoutMs, ct).ConfigureAwait(false);
                if (!string.IsNullOrEmpty(spawnedId))
                {
                    ScratchpadPlan postPlan = ScratchpadEngine.PlanPostSpawn(spawnedId, finalState, options);
                    for (int i = 0; i < postPlan.Commands.Count; i++)
                    {
                        await SendAndReceiveClientResponseAsync(ws, postPlan.Commands[i], ct).ConfigureAwait(false);
                    }
                    finalState = postPlan.NextState;
                }
                else
                {
                    Log("Timed out waiting for spawned scratchpad window: " + plan.SpawnCommand);
                }
            }

            return finalState;
        }

        private async Task EnsureConnectedAsync(CancellationToken ct)
        {
            if (_disposed)
                throw new ObjectDisposedException("ScratchpadIpcRunner");

            if (_ws != null && _ws.State == WebSocketState.Open)
                return;

            ResetSocket();
            ClientWebSocket ws = new ClientWebSocket();
            try
            {
                await ws.ConnectAsync(new Uri(_ipcUri), ct).ConfigureAwait(false);
                _ws = ws;
            }
            catch
            {
                try { ws.Dispose(); } catch { }
                throw;
            }
        }

        private void ResetSocket()
        {
            ClientWebSocket old = _ws;
            _ws = null;
            if (old != null)
            {
                try { old.Dispose(); } catch { }
            }
        }

        private async Task<string> WaitForNewManagedWindowIdAsync(
            ClientWebSocket ws,
            HashSet<string> knownIds,
            int timeoutMs,
            CancellationToken outerCt)
        {
            using (CancellationTokenSource waitCts = CancellationTokenSource.CreateLinkedTokenSource(outerCt))
            {
                waitCts.CancelAfter(Math.Max(500, timeoutMs));
                try
                {
                    while (ws.State == WebSocketState.Open && !waitCts.IsCancellationRequested)
                    {
                        string msg = await ReceiveTextAsync(ws, waitCts.Token).ConfigureAwait(false);
                        if (msg == null)
                            return null;

                        string managedId = GlazeTreeParser.TryParseManagedWindowId(msg);
                        if (!string.IsNullOrEmpty(managedId) && !knownIds.Contains(managedId))
                        {
                            return managedId;
                        }
                    }
                }
                catch (OperationCanceledException)
                {
                }
            }
            return null;
        }

        private async Task<string> SendAndReceiveClientResponseAsync(
            ClientWebSocket ws,
            string command,
            CancellationToken ct)
        {
            byte[] bytes = Encoding.UTF8.GetBytes(command);
            await ws.SendAsync(new ArraySegment<byte>(bytes), WebSocketMessageType.Text, true, ct).ConfigureAwait(false);

            while (ws.State == WebSocketState.Open && !ct.IsCancellationRequested)
            {
                string payload = await ReceiveTextAsync(ws, ct).ConfigureAwait(false);
                if (payload == null)
                    return null;

                if (payload.IndexOf("\"client_response\"", StringComparison.Ordinal) >= 0)
                    return payload;
            }

            return null;
        }

        private async Task<string> ReceiveTextAsync(ClientWebSocket ws, CancellationToken ct)
        {
            using (MemoryStream ms = new MemoryStream())
            {
                WebSocketReceiveResult result;
                bool overflow = false;

                do
                {
                    result = await ws.ReceiveAsync(new ArraySegment<byte>(_recvBuffer), ct).ConfigureAwait(false);
                    if (result.MessageType == WebSocketMessageType.Close)
                        return null;

                    if (ms.Length + result.Count <= MaxMessageBytes)
                        ms.Write(_recvBuffer, 0, result.Count);
                    else
                        overflow = true;
                }
                while (!result.EndOfMessage);

                if (overflow || result.MessageType != WebSocketMessageType.Text)
                    return null;

                return Encoding.UTF8.GetString(ms.GetBuffer(), 0, (int)ms.Length);
            }
        }

        private void Log(string msg)
        {
            if (_onLog != null)
            {
                try { _onLog(msg); } catch { }
            }
        }

        public void Dispose()
        {
            if (_disposed)
                return;
            _disposed = true;
            ResetSocket();
            _gate.Dispose();
        }
    }
}
