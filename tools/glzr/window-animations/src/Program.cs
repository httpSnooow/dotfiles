using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GlazeWindowAnimations
{
    internal static class Program
    {
        private const string SingleInstanceMutexName = "Local\\GlazeWMWindowAnimations_SingleInstance";
        private const string IpcWindowTitle = "GlazeWMWindowAnimations_IPC_Window";
        private const int WM_CLOSE = 0x0010;
        private const int WM_ENDSESSION = 0x0016;
        private const int WM_MOVE_ANIM = 0x8001; // WM_APP + 1
        private const int WM_WS_ANIM = 0x8002;   // WM_APP + 2
        private static readonly IntPtr HWND_MESSAGE = new IntPtr(-3);

        private static readonly object _logLock = new object();
        private static string _logPath;
        private static WindowHider _globalHider;

        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr FindWindowExW(IntPtr hwndParent, IntPtr hwndChildAfter, string lpszClass, string lpszWindow);

        [DllImport("user32.dll")]
        private static extern bool PostMessageW(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);

        [DllImport("winmm.dll")]
        private static extern uint timeBeginPeriod(uint uPeriod);

        [DllImport("winmm.dll")]
        private static extern uint timeEndPeriod(uint uPeriod);

        public static void RunHosted(string moduleDir, CancellationToken stopToken)
        {
            _logPath = Path.Combine(moduleDir, "window-animations.log");
            string configPath = Path.Combine(moduleDir, "config.json");

            bool createdNew;
            using (Mutex mutex = new Mutex(true, SingleInstanceMutexName, out createdNew))
            {
                if (!createdNew)
                    return;

                using (FileSystemWatcher watcher = TryWatchConfig(configPath))
                using (FileSystemWatcher focusWatcher = TryWatchConfig(AnimationConfig.DefaultFocusOptionsPath))
                {
                    while (!stopToken.IsCancellationRequested)
                    {
                        AnimationConfig config = AnimationConfig.LoadFromFile(configPath)
                            .WithFocusBorders(AnimationConfig.IsFocusBordersEnabled(AnimationConfig.DefaultFocusOptionsPath));
                        RunDaemon(config, stopToken);
                        if (!stopToken.IsCancellationRequested)
                            Thread.Sleep(60);
                    }
                }
            }
        }

        private static FileSystemWatcher TryWatchConfig(string configPath)
        {
            try
            {
                string dir = Path.GetDirectoryName(configPath);
                string file = Path.GetFileName(configPath);
                if (string.IsNullOrEmpty(dir) || string.IsNullOrEmpty(file) || !Directory.Exists(dir))
                    return null;
                FileSystemWatcher w = new FileSystemWatcher(dir, file);
                w.NotifyFilter = NotifyFilters.LastWrite | NotifyFilters.FileName | NotifyFilters.CreationTime;
                FileSystemEventHandler onChange = delegate
                {
                    IntPtr h = FindWindowExW(HWND_MESSAGE, IntPtr.Zero, null, IpcWindowTitle);
                    if (h != IntPtr.Zero)
                        PostMessageW(h, WM_CLOSE, IntPtr.Zero, IntPtr.Zero);
                };
                w.Changed += onChange;
                w.Created += onChange;
                w.Deleted += onChange;
                w.Renamed += delegate
                {
                    IntPtr h = FindWindowExW(HWND_MESSAGE, IntPtr.Zero, null, IpcWindowTitle);
                    if (h != IntPtr.Zero)
                        PostMessageW(h, WM_CLOSE, IntPtr.Zero, IntPtr.Zero);
                };
                w.EnableRaisingEvents = true;
                return w;
            }
            catch
            {
                return null;
            }
        }

        [STAThread]
        public static int Main(string[] args)
        {
            EnablePerMonitorDpiV2();

            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location) ?? AppDomain.CurrentDomain.BaseDirectory;
            _logPath = Path.Combine(exeDir, "window-animations.log");
            string defaultConfigPath = Path.Combine(exeDir, "config.json");

            CliOptions cli = CliOptions.ParseArgs(args, defaultConfigPath);
            AnimationConfig config = AnimationConfig.LoadFromFile(cli.ConfigPath);
            if (!string.IsNullOrWhiteSpace(cli.IpcUriOverride))
                config.IpcUri = cli.IpcUriOverride;

            if (cli.RestoreMode)
            {
                using (WindowHider hider = new WindowHider(new Win32WindowStyleBackend(), WindowHider.DefaultJournalPath))
                {
                    int count = hider.RecoverFromJournal();
                    Log("Manual restore completed. Windows restored: " + count);
                }
                return 0;
            }

            if (cli.StopMode)
            {
                IntPtr existing = FindWindowExW(HWND_MESSAGE, IntPtr.Zero, null, IpcWindowTitle);
                if (existing != IntPtr.Zero)
                {
                    PostMessageW(existing, WM_CLOSE, IntPtr.Zero, IntPtr.Zero);
                }
                return 0;
            }

            if (cli.DemoMode)
            {
                timeBeginPeriod(1);
                try
                {
                    AnimationEngine.RunDemo(config);
                    return 0;
                }
                catch (Exception ex)
                {
                    Log("Demo error: " + ex);
                    return 1;
                }
                finally
                {
                    timeEndPeriod(1);
                }
            }

            if (cli.WorkspaceTargetCode.HasValue && !cli.DaemonMode)
            {
                IntPtr existing = FindWindowExW(HWND_MESSAGE, IntPtr.Zero, null, IpcWindowTitle);
                if (existing != IntPtr.Zero)
                {
                    PostMessageW(existing, WM_WS_ANIM, new IntPtr(cli.WorkspaceTargetCode.Value), IntPtr.Zero);
                    return 0;
                }

                string wsCmd = CliOptions.WorkspaceTargetToGlazeCommand(cli.WorkspaceTargetCode.Value);
                if (!string.IsNullOrEmpty(wsCmd))
                {
                    using (GlazeIpcClient fallbackIpc = new GlazeIpcClient(config.IpcUri, Log))
                    {
                        fallbackIpc.SendCommandSync(wsCmd, 1500);
                    }
                }
                return 0;
            }

            if (cli.Direction.HasValue && !cli.DaemonMode)
            {
                IntPtr existing = FindWindowExW(HWND_MESSAGE, IntPtr.Zero, null, IpcWindowTitle);
                if (existing != IntPtr.Zero)
                {
                    PostMessageW(existing, WM_MOVE_ANIM, new IntPtr((int)cli.Direction.Value), IntPtr.Zero);
                    return 0;
                }

                // Fallback when daemon is not running: forward move directly to GlazeWM.
                using (GlazeIpcClient fallbackIpc = new GlazeIpcClient(config.IpcUri, Log))
                {
                    fallbackIpc.SendCommandSync("command move --direction " + CliOptions.DirectionToCliArg(cli.Direction.Value), 1500);
                }
                return 0;
            }

            bool createdNew;
            using (Mutex mutex = new Mutex(true, SingleInstanceMutexName, out createdNew))
            {
                if (!createdNew)
                    return 0;

                RunDaemon(
                    config.WithFocusBorders(AnimationConfig.IsFocusBordersEnabled(AnimationConfig.DefaultFocusOptionsPath)),
                    CancellationToken.None);
                return 0;
            }
        }

        private static void RunDaemon(AnimationConfig config, CancellationToken stopToken)
        {
            timeBeginPeriod(1);
            AppDomain.CurrentDomain.ProcessExit += OnProcessExit;

            try
            {
                using (WindowHider hider = new WindowHider(new Win32WindowStyleBackend(), WindowHider.DefaultJournalPath))
                using (SpritePool sprites = new SpritePool())
                using (GlazeIpcClient ipc = new GlazeIpcClient(config.IpcUri, Log))
                using (AnimationEngine engine = new AnimationEngine(config, ipc, hider, sprites, Log))
                using (IpcMessageWindow ipcWindow = new IpcMessageWindow(IpcWindowTitle, engine))
                using (EventAbortWatcher abortWatcher = new EventAbortWatcher(config.IpcUri, ipcWindow.Handle, engine.FocusHistory, Log))
                using (stopToken.Register(delegate
                {
                    IntPtr h = ipcWindow.Handle;
                    if (h != IntPtr.Zero)
                        PostMessageW(h, WM_CLOSE, IntPtr.Zero, IntPtr.Zero);
                }))
                {
                    _globalHider = hider;

                    int recovered = hider.RecoverFromJournal();
                    if (recovered > 0)
                        Log("Startup crash-recovery restored " + recovered + " window(s).");

                    engine.AttachAbortWatcher(abortWatcher);
                    abortWatcher.Start();

                    Task.Run(async () => await ipc.WarmConnectAsync(CancellationToken.None).ConfigureAwait(false));

                    if (!stopToken.IsCancellationRequested)
                        Application.Run();
                    _globalHider = null;
                }
            }
            catch (Exception ex)
            {
                Log("Fatal daemon error: " + ex);
            }
            finally
            {
                if (_globalHider != null)
                {
                    try { _globalHider.RestoreAll(); } catch { }
                    _globalHider = null;
                }
                AppDomain.CurrentDomain.ProcessExit -= OnProcessExit;
                timeEndPeriod(1);
            }
        }

        private static void OnProcessExit(object sender, EventArgs e)
        {
            WindowHider hider = _globalHider;
            if (hider != null)
            {
                try { hider.RestoreAll(); } catch { }
            }
        }

        private static void EnablePerMonitorDpiV2()
        {
            try
            {
                // DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
                if (SetProcessDpiAwarenessContext(new IntPtr(-4)))
                    return;
            }
            catch
            {
            }

            try
            {
                SetProcessDPIAware();
            }
            catch
            {
            }
        }

        private static void Log(string msg)
        {
            if (string.IsNullOrEmpty(_logPath))
                return;

            lock (_logLock)
            {
                try
                {
                    File.AppendAllText(
                        _logPath,
                        DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " " + msg + Environment.NewLine);
                }
                catch
                {
                }
            }
        }

        private sealed class IpcMessageWindow : NativeWindow, IDisposable
        {
            private readonly AnimationEngine _engine;
            private bool _disposed;

            public IpcMessageWindow(string title, AnimationEngine engine)
            {
                _engine = engine;
                CreateParams cp = new CreateParams();
                cp.Caption = title;
                cp.Parent = HWND_MESSAGE;
                CreateHandle(cp);
            }

            protected override void WndProc(ref Message m)
            {
                if (m.Msg == WM_MOVE_ANIM)
                {
                    int dirInt = m.WParam.ToInt32();
                    if (dirInt >= 1 && dirInt <= 4)
                    {
                        _engine.HandleMoveTrigger((MoveDirection)dirInt);
                    }
                    m.Result = IntPtr.Zero;
                    return;
                }

                if (m.Msg == WM_WS_ANIM)
                {
                    int wsCode = m.WParam.ToInt32();
                    if ((wsCode >= 1 && wsCode <= 9) ||
                        wsCode == CliOptions.WsTargetNext ||
                        wsCode == CliOptions.WsTargetPrev ||
                        wsCode == CliOptions.WsTargetRecent)
                    {
                        _engine.HandleWorkspaceTrigger(wsCode);
                    }
                    m.Result = IntPtr.Zero;
                    return;
                }

                if (m.Msg == EventAbortWatcher.WM_ABORT_ANIMATION)
                {
                    _engine.RequestAbort();
                    m.Result = IntPtr.Zero;
                    return;
                }

                if (m.Msg == WM_CLOSE || m.Msg == WM_ENDSESSION)
                {
                    _engine.RequestAbort();
                    Application.ExitThread();
                    m.Result = IntPtr.Zero;
                    return;
                }

                base.WndProc(ref m);
            }

            public void Dispose()
            {
                if (_disposed)
                    return;
                _disposed = true;
                if (Handle != IntPtr.Zero)
                    DestroyHandle();
            }
        }
    }
}
