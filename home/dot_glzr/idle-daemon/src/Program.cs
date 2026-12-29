using System;
using System.IO;
using System.Reflection;
using System.Threading;

namespace GlazeIdleDaemon
{
    internal static class Program
    {
        private const string InstanceMutexName = "Local\\GlazeWMIdleDaemon_Instance";
        private static readonly object _logLock = new object();
        private static string _logPath;

        public static void RunHosted(string moduleDir, CancellationToken stopToken)
        {
            _logPath = Path.Combine(moduleDir, "idle-daemon.log");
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
            _logPath = Path.Combine(exeDir, "idle-daemon.log");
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
            IdleConfig config = IdleConfig.LoadFromFile(configPath);
            IdleStateMachine machine = new IdleStateMachine();

            using (IdleSystemBridge bridge = new IdleSystemBridge())
            using (FileSystemWatcher watcher = TryWatchConfig(configPath, delegate
            {
                Thread.Sleep(40);
                Volatile.Write(ref config, IdleConfig.LoadFromFile(configPath));
            }))
            {
                AppDomain.CurrentDomain.ProcessExit += delegate { try { bridge.RestoreMonitors(); } catch { } };

                try
                {
                    while (!stopToken.IsCancellationRequested)
                    {
                        IdleConfig cfg = Volatile.Read(ref config);
                        int waitMs = cfg != null ? Math.Max(500, cfg.PollIntervalMs) : 2000;
                        if (stopToken.WaitHandle.WaitOne(waitMs))
                            break;

                        try
                        {
                            int idleSec = bridge.GetIdleSeconds();
                            bool inhibited = false;

                            // Only query COM/foreground when near or past dim threshold (0% idle overhead)
                            int minThreshold = cfg.DimTimeoutSec > 0 ? Math.Max(10, cfg.DimTimeoutSec - 5) : 30;
                            if (cfg.Enabled && (idleSec >= minThreshold || machine.BrightnessDimmed))
                            {
                                bool sysBusy = bridge.IsSystemBusyOrPresentation();
                                string fgProc, fgTitle;
                                bool fgFs;
                                bridge.GetForegroundInfo(out fgProc, out fgTitle, out fgFs);
                                bool audio = cfg.InhibitOnAudio && bridge.IsAudioPlaying();
                                inhibited = InhibitPolicy.ShouldInhibit(sysBusy, fgFs, audio, fgProc, fgTitle, cfg);
                            }

                            IdleAction act = machine.Evaluate(idleSec, inhibited, cfg);
                            if (act == IdleAction.Dim)
                            {
                                bridge.DimMonitors(cfg.DimBrightnessPercent);
                            }
                            else if (act == IdleAction.RestoreBrightness)
                            {
                                bridge.RestoreMonitors();
                            }
                            else if (act == IdleAction.Lock)
                            {
                                bridge.RestoreMonitors();
                                bridge.LockSession();
                            }
                            else if (act == IdleAction.DpmsOff)
                            {
                                bridge.TurnMonitorsOff();
                            }
                        }
                        catch (Exception ex)
                        {
                            Log("Idle tick error: " + ex.Message);
                        }
                    }
                }
                finally
                {
                    bridge.RestoreMonitors();
                }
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
                catch { }
            }
        }
    }
}
