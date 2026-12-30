using System;
using System.Collections.Generic;
using System.IO;
using System.Net.WebSockets;
using System.Reflection;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace GlazeInactiveDim
{
    internal static class Program
    {
        private const string InstanceMutexName = "Local\\GlazeWMInactiveDim_Instance";
        private static readonly object _logLock = new object();
        private static string _logPath;

        public static void RunHosted(string moduleDir, CancellationToken stopToken)
        {
            _logPath = Path.Combine(moduleDir, "inactive-dim.log");
            string configPath = Path.Combine(moduleDir, "config.json");

            bool createdNew;
            using (Mutex mutex = new Mutex(true, InstanceMutexName, out createdNew))
            {
                if (!createdNew)
                    return;

                RunLoop(configPath, stopToken);
            }
        }

        [STAThread]
        public static int Main(string[] args)
        {
            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)
                ?? AppDomain.CurrentDomain.BaseDirectory;
            _logPath = Path.Combine(exeDir, "inactive-dim.log");
            string configPath = Path.Combine(exeDir, "config.json");

            bool createdNew;
            using (Mutex mutex = new Mutex(true, InstanceMutexName, out createdNew))
            {
                if (!createdNew)
                    return 0;

                using (CancellationTokenSource cts = new CancellationTokenSource())
                {
                    AppDomain.CurrentDomain.ProcessExit += delegate { try { cts.Cancel(); } catch { } };
                    RunLoop(configPath, cts.Token);
                }
            }
            return 0;
        }

        private static void RunLoop(string configPath, CancellationToken stopToken)
        {
            InactiveDimConfig config = InactiveDimConfig.LoadFromFile(configPath);
            using (WindowDimmer dimmer = new WindowDimmer(new Win32WindowOpacityBackend()))
            using (AutoResetEvent trigger = new AutoResetEvent(true))
            using (FileSystemWatcher watcher = TryWatchConfig(configPath, delegate
            {
                Thread.Sleep(40);
                Volatile.Write(ref config, InactiveDimConfig.LoadFromFile(configPath));
                try { trigger.Set(); } catch { }
            }))
            {
                AppDomain.CurrentDomain.ProcessExit += delegate { try { dimmer.RestoreAll(); } catch { } };

                Task subTask = Task.Run(() => EventSubscriberLoopAsync(() => Volatile.Read(ref config).IpcUri, trigger, stopToken));

                try
                {
                    ReconcileLoopAsync(() => Volatile.Read(ref config), dimmer, trigger, stopToken).GetAwaiter().GetResult();
                }
                catch (OperationCanceledException)
                {
                }
                catch (Exception ex)
                {
                    Log("RunLoop error: " + ex.Message);
                }
                finally
                {
                    dimmer.RestoreAll();
                    try { subTask.Wait(1000); } catch { }
                }
            }
        }

        private static async Task EventSubscriberLoopAsync(Func<string> getUri, AutoResetEvent trigger, CancellationToken ct)
        {
            byte[] buf = new byte[4096];
            while (!ct.IsCancellationRequested)
            {
                bool shouldDelay = false;
                try
                {
                    using (ClientWebSocket ws = new ClientWebSocket())
                    {
                        await ws.ConnectAsync(new Uri(getUri()), ct).ConfigureAwait(false);
                        string sub = "sub -e focus_changed focused_container_moved window_managed window_unmanaged workspace_activated";
                        byte[] bytes = Encoding.UTF8.GetBytes(sub);
                        await ws.SendAsync(new ArraySegment<byte>(bytes), WebSocketMessageType.Text, true, ct).ConfigureAwait(false);

                        while (ws.State == WebSocketState.Open && !ct.IsCancellationRequested)
                        {
                            WebSocketReceiveResult res;
                            do
                            {
                                res = await ws.ReceiveAsync(new ArraySegment<byte>(buf), ct).ConfigureAwait(false);
                                if (res.MessageType == WebSocketMessageType.Close)
                                    break;
                            }
                            while (!res.EndOfMessage);

                            if (res.MessageType == WebSocketMessageType.Close)
                                break;

                            try { trigger.Set(); } catch { }
                        }
                    }
                }
                catch (OperationCanceledException)
                {
                    break;
                }
                catch
                {
                    shouldDelay = true;
                }

                if (shouldDelay)
                {
                    try { await Task.Delay(1500, ct).ConfigureAwait(false); } catch { break; }
                }
            }
        }

        private static async Task ReconcileLoopAsync(
            Func<InactiveDimConfig> getConfig,
            WindowDimmer dimmer,
            AutoResetEvent trigger,
            CancellationToken ct)
        {
            ClientWebSocket queryWs = null;
            byte[] recvBuf = new byte[8192];
            WaitHandle[] waits = new WaitHandle[] { trigger, ct.WaitHandle };

            try
            {
                while (!ct.IsCancellationRequested)
                {
                    int signaled = WaitHandle.WaitAny(waits, 1500);
                    if (signaled == 1 || ct.IsCancellationRequested)
                        break;

                    if (signaled == 0)
                    {
                        // Tiny debounce so rapid focus hops coalesce into one IPC query
                        await Task.Delay(30, ct).ConfigureAwait(false);
                        trigger.Reset();
                    }

                    InactiveDimConfig cfg = getConfig();
                    if (!cfg.Enabled)
                    {
                        dimmer.RestoreAll();
                        continue;
                    }

                    try
                    {
                        if (queryWs == null || queryWs.State != WebSocketState.Open)
                        {
                            if (queryWs != null) { try { queryWs.Dispose(); } catch { } }
                            queryWs = new ClientWebSocket();
                            await queryWs.ConnectAsync(new Uri(cfg.IpcUri), ct).ConfigureAwait(false);
                        }

                        byte[] qBytes = Encoding.UTF8.GetBytes("query monitors");
                        await queryWs.SendAsync(new ArraySegment<byte>(qBytes), WebSocketMessageType.Text, true, ct).ConfigureAwait(false);

                        string json = await ReceiveTextAsync(queryWs, recvBuf, ct).ConfigureAwait(false);
                        if (!string.IsNullOrEmpty(json))
                        {
                            List<DimWindowNode> visible = GlazeDimParser.ParseVisibleWindows(json);
                            dimmer.Reconcile(visible, cfg);
                        }
                    }
                    catch (OperationCanceledException)
                    {
                        break;
                    }
                    catch
                    {
                        if (queryWs != null) { try { queryWs.Dispose(); } catch { } queryWs = null; }
                    }
                }
            }
            finally
            {
                if (queryWs != null) { try { queryWs.Dispose(); } catch { } }
            }
        }

        private static async Task<string> ReceiveTextAsync(ClientWebSocket ws, byte[] buf, CancellationToken ct)
        {
            using (MemoryStream ms = new MemoryStream())
            {
                WebSocketReceiveResult res;
                do
                {
                    res = await ws.ReceiveAsync(new ArraySegment<byte>(buf), ct).ConfigureAwait(false);
                    if (res.MessageType == WebSocketMessageType.Close)
                        return null;
                    if (ms.Length + res.Count <= 8 * 1024 * 1024)
                        ms.Write(buf, 0, res.Count);
                }
                while (!res.EndOfMessage);

                return Encoding.UTF8.GetString(ms.GetBuffer(), 0, (int)ms.Length);
            }
        }

        private static FileSystemWatcher TryWatchConfig(string configPath, Action onChanged)
        {
            try
            {
                string dir = Path.GetDirectoryName(configPath);
                string file = Path.GetFileName(configPath);
                if (string.IsNullOrEmpty(dir) || string.IsNullOrEmpty(file) || !Directory.Exists(dir))
                    return null;
                FileSystemWatcher w = new FileSystemWatcher(dir, file);
                w.NotifyFilter = NotifyFilters.LastWrite | NotifyFilters.FileName | NotifyFilters.CreationTime;
                w.Changed += delegate { ThreadPool.QueueUserWorkItem(delegate { onChanged(); }); };
                w.Created += delegate { ThreadPool.QueueUserWorkItem(delegate { onChanged(); }); };
                w.Renamed += delegate { ThreadPool.QueueUserWorkItem(delegate { onChanged(); }); };
                w.EnableRaisingEvents = true;
                return w;
            }
            catch
            {
                return null;
            }
        }

        private static void Log(string msg)
        {
            if (string.IsNullOrEmpty(_logPath)) return;
            lock (_logLock)
            {
                try
                {
                    if (File.Exists(_logPath) && new FileInfo(_logPath).Length > 64 * 1024)
                        File.WriteAllText(_logPath, string.Empty);
                    File.AppendAllText(_logPath, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " " + msg + Environment.NewLine);
                }
                catch
                {
                }
            }
        }
    }
}
