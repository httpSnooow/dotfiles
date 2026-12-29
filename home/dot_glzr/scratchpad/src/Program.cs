using System;
using System.Collections.Concurrent;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GlazeScratchpad
{
    internal static class Program
    {
        private const string InvocationMutexName = "Local\\GlazeWMScratchpad_Invocation";
        private const string SingleInstanceMutexName = "Local\\GlazeWMScratchpad_SingleInstance";
        private const string DaemonWindowTitle = "GlazeWMScratchpad_IPC_Window";
        private static readonly IntPtr HWND_MESSAGE = new IntPtr(-3);
        private const int WM_CLOSE = 0x0010;
        private const int WM_SCRATCHPAD = 0x8002; // WM_APP + 2
        private const uint MSGFLT_ALLOW = 1;

        [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr FindWindowEx(IntPtr hwndParent, IntPtr hwndChildAfter, string lpszClass, string lpszWindow);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool PostMessage(IntPtr hWnd, int msg, IntPtr wParam, IntPtr lParam);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool ChangeWindowMessageFilterEx(IntPtr hWnd, uint msg, uint action, IntPtr pChangeFilterStruct);

        private static readonly object _logLock = new object();
        private static string _logPath;

        public static void RunHosted(string moduleDir, CancellationToken stopToken)
        {
            _logPath = Path.Combine(moduleDir, "scratchpad.log");
            ScratchpadOptions options = ScratchpadOptions.ParseArgs(new[] { "--daemon" });
            string statePath = Path.Combine(moduleDir, "scratchpad-state.json");

            bool createdNew;
            using (Mutex mutex = new Mutex(true, SingleInstanceMutexName, out createdNew))
            {
                if (!createdNew)
                    return;

                using (ScratchpadDaemon daemon = new ScratchpadDaemon(options, statePath))
                using (stopToken.Register(delegate { daemon.RequestExit(); }))
                {
                    if (!stopToken.IsCancellationRequested)
                        daemon.Run();
                }
            }
        }

        [STAThread]
        public static int Main(string[] args)
        {
            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)
                ?? AppDomain.CurrentDomain.BaseDirectory;
            _logPath = Path.Combine(exeDir, "scratchpad.log");

            ScratchpadOptions options = ScratchpadOptions.ParseArgs(args);
            string statePath = string.IsNullOrWhiteSpace(options.StatePath)
                ? Path.Combine(exeDir, "scratchpad-state.json")
                : options.StatePath;

            if (options.DaemonMode)
            {
                bool createdNew;
                using (Mutex mutex = new Mutex(true, SingleInstanceMutexName, out createdNew))
                {
                    if (!createdNew)
                        return 0;

                    try
                    {
                        using (ScratchpadDaemon daemon = new ScratchpadDaemon(options, statePath))
                        {
                            daemon.Run();
                        }
                        return 0;
                    }
                    catch (Exception ex)
                    {
                        LogError("Fatal daemon error: " + ex);
                        return 1;
                    }
                }
            }

            // Fast-path: if standard options and resident daemon is up, forward via PostMessage
            if (CanForwardToDaemon(options))
            {
                IntPtr daemonHwnd = FindWindowEx(HWND_MESSAGE, IntPtr.Zero, null, DaemonWindowTitle);
                int code = ResolveFastCode(options);
                if (code > 0 && daemonHwnd != IntPtr.Zero && PostMessage(daemonHwnd, WM_SCRATCHPAD, new IntPtr(code), IntPtr.Zero))
                {
                    return 0;
                }
            }

            // One-shot fallback
            using (Mutex mutex = new Mutex(false, InvocationMutexName))
            {
                bool acquired = false;
                try
                {
                    try
                    {
                        acquired = mutex.WaitOne(500);
                    }
                    catch (AbandonedMutexException)
                    {
                        acquired = true;
                    }

                    if (!acquired)
                        return 0;

                    ScratchpadState state = LoadState(statePath);
                    ScratchpadIpcRunner runner = new ScratchpadIpcRunner(options.IpcUri, LogError);
                    ScratchpadState updated = runner.Execute(options, state);
                    SaveStateAtomic(statePath, updated);
                    return 0;
                }
                catch (Exception ex)
                {
                    LogError("Error (" + options.Action + "): " + ex.Message);
                    return 1;
                }
                finally
                {
                    if (acquired)
                    {
                        try { mutex.ReleaseMutex(); } catch { }
                    }
                }
            }
        }

        private static int ResolveFastCode(ScratchpadOptions opts)
        {
            if (opts.Action == ScratchpadAction.Stash) return 2;
            if (opts.Action == ScratchpadAction.Toggle) return 1;
            if (opts.Action == ScratchpadAction.ToggleNamed)
            {
                if (string.Equals(opts.SlotName, "term", StringComparison.OrdinalIgnoreCase)) return 10;
                if (string.Equals(opts.SlotName, "pad", StringComparison.OrdinalIgnoreCase)) return 11;
                if (string.Equals(opts.SlotName, "btop", StringComparison.OrdinalIgnoreCase)) return 12;
            }
            return 0;
        }

        private static bool CanForwardToDaemon(ScratchpadOptions opts)
        {
            ScratchpadOptions def = ScratchpadOptions.CreateDefault();
            return string.Equals(opts.ScratchWorkspace, def.ScratchWorkspace, StringComparison.Ordinal) &&
                   string.Equals(opts.Width, def.Width, StringComparison.Ordinal) &&
                   string.Equals(opts.Height, def.Height, StringComparison.Ordinal) &&
                   string.Equals(opts.SpawnCommand, def.SpawnCommand, StringComparison.Ordinal) &&
                   string.Equals(opts.IpcUri, def.IpcUri, StringComparison.Ordinal) &&
                   string.IsNullOrWhiteSpace(opts.StatePath);
        }

        private static ScratchpadState LoadState(string path)
        {
            try
            {
                if (!File.Exists(path))
                    return new ScratchpadState();
                return ScratchpadStateCodec.Deserialize(File.ReadAllText(path));
            }
            catch
            {
                return new ScratchpadState();
            }
        }

        private static void SaveStateAtomic(string path, ScratchpadState state)
        {
            try
            {
                string dir = Path.GetDirectoryName(path);
                if (!string.IsNullOrEmpty(dir) && !Directory.Exists(dir))
                    Directory.CreateDirectory(dir);

                string tmp = path + ".tmp";
                File.WriteAllText(tmp, ScratchpadStateCodec.Serialize(state));
                if (File.Exists(path))
                    File.Delete(path);
                File.Move(tmp, path);
            }
            catch (Exception ex)
            {
                LogError("Failed saving state: " + ex.Message);
            }
        }

        private static void LogError(string message)
        {
            if (string.IsNullOrEmpty(_logPath))
                return;

            lock (_logLock)
            {
                try
                {
                    if (File.Exists(_logPath))
                    {
                        FileInfo fi = new FileInfo(_logPath);
                        if (fi.Length > 64 * 1024)
                            File.WriteAllText(_logPath, string.Empty);
                    }
                    string line = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " " + message + Environment.NewLine;
                    File.AppendAllText(_logPath, line);
                }
                catch
                {
                }
            }
        }

        private sealed class DaemonRequest
        {
            public ScratchpadAction Action;
            public string SlotName;
            public DaemonRequest(ScratchpadAction action, string slotName = null)
            {
                Action = action;
                SlotName = slotName;
            }
        }

        private sealed class ScratchpadDaemon : NativeWindow, IDisposable
        {
            private readonly ScratchpadOptions _baseOptions;
            private readonly string _statePath;
            private readonly ScratchpadIpcRunner _runner;
            private readonly BlockingCollection<DaemonRequest> _queue = new BlockingCollection<DaemonRequest>(8);
            private readonly CancellationTokenSource _cts = new CancellationTokenSource();
            private readonly Task _workerTask;
            private ScratchpadState _state;
            private bool _disposed;

            public ScratchpadDaemon(ScratchpadOptions baseOptions, string statePath)
            {
                _baseOptions = baseOptions ?? ScratchpadOptions.CreateDefault();
                _statePath = statePath;
                _state = LoadState(statePath);
                _runner = new ScratchpadIpcRunner(_baseOptions.IpcUri, LogError);

                CreateParams cp = new CreateParams();
                cp.Caption = DaemonWindowTitle;
                cp.Parent = HWND_MESSAGE;
                CreateHandle(cp);

                try
                {
                    ChangeWindowMessageFilterEx(Handle, (uint)WM_SCRATCHPAD, MSGFLT_ALLOW, IntPtr.Zero);
                }
                catch
                {
                }

                _workerTask = Task.Run(() => WorkerLoopAsync(_cts.Token));
            }

            public void Run()
            {
                Application.Run();
            }

            public void RequestExit()
            {
                IntPtr h = Handle;
                if (h != IntPtr.Zero && !_disposed)
                    PostMessage(h, WM_CLOSE, IntPtr.Zero, IntPtr.Zero);
            }

            protected override void WndProc(ref Message m)
            {
                if (m.Msg == WM_SCRATCHPAD)
                {
                    int code = m.WParam.ToInt32();
                    if (code == 1)
                        _queue.TryAdd(new DaemonRequest(ScratchpadAction.Toggle));
                    else if (code == 2)
                        _queue.TryAdd(new DaemonRequest(ScratchpadAction.Stash));
                    else if (code == 10)
                        _queue.TryAdd(new DaemonRequest(ScratchpadAction.ToggleNamed, "term"));
                    else if (code == 11)
                        _queue.TryAdd(new DaemonRequest(ScratchpadAction.ToggleNamed, "pad"));
                    else if (code == 12)
                        _queue.TryAdd(new DaemonRequest(ScratchpadAction.ToggleNamed, "btop"));
                    m.Result = IntPtr.Zero;
                    return;
                }

                if (m.Msg == WM_CLOSE)
                {
                    Application.ExitThread();
                    m.Result = IntPtr.Zero;
                    return;
                }

                base.WndProc(ref m);
            }

            private async Task WorkerLoopAsync(CancellationToken ct)
            {
                await _runner.WarmConnectAsync(ct).ConfigureAwait(false);

                try
                {
                    foreach (DaemonRequest req in _queue.GetConsumingEnumerable(ct))
                    {
                        try
                        {
                            ScratchpadOptions opts = new ScratchpadOptions
                            {
                                Action = req.Action,
                                SlotName = req.SlotName,
                                DaemonMode = false,
                                ScratchWorkspace = _baseOptions.ScratchWorkspace,
                                Width = _baseOptions.Width,
                                Height = _baseOptions.Height,
                                SpawnCommand = _baseOptions.SpawnCommand,
                                IpcUri = _baseOptions.IpcUri,
                                StatePath = _statePath,
                                SpawnTimeoutMs = _baseOptions.SpawnTimeoutMs
                            };
                            ScratchpadState updated = await _runner.ExecutePersistentAsync(opts, _state, ct).ConfigureAwait(false);
                            _state = updated ?? new ScratchpadState();
                            SaveStateAtomic(_statePath, _state);
                        }
                        catch (OperationCanceledException)
                        {
                            break;
                        }
                        catch (Exception ex)
                        {
                            LogError("Daemon action error (" + req.Action + "/" + req.SlotName + "): " + ex.Message);
                        }
                    }
                }
                catch (OperationCanceledException)
                {
                }
                catch (ObjectDisposedException)
                {
                }
            }

            public void Dispose()
            {
                if (_disposed)
                    return;
                _disposed = true;

                _cts.Cancel();
                _queue.CompleteAdding();
                try { _workerTask.Wait(1000); } catch { }

                if (Handle != IntPtr.Zero)
                    DestroyHandle();

                _runner.Dispose();
                _queue.Dispose();
                _cts.Dispose();
            }
        }
    }
}
