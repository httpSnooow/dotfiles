using System;
using System.IO;
using System.Reflection;
using System.Threading;
using Microsoft.Win32;

namespace GlazeIdleDaemon
{
    internal static class Program
    {
        private const string InstanceMutexName = "Local\\GlazeWMIdleDaemon_Instance";
        private const int DimmedPollIntervalMs = 150;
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
            int pendingSessionEvent = 0; // 0=none, 1=locked, 2=unlocked, 3=resumed
            string lastLoggedInhibit = string.Empty;

            Log("Started (" + FormatConfigSummary(config) + ")");

            SessionSwitchEventHandler onSessionSwitch = delegate(object sender, SessionSwitchEventArgs e)
            {
                if (e.Reason == SessionSwitchReason.SessionLock)
                    Interlocked.Exchange(ref pendingSessionEvent, 1);
                else if (e.Reason == SessionSwitchReason.SessionUnlock)
                    Interlocked.Exchange(ref pendingSessionEvent, 2);
            };

            PowerModeChangedEventHandler onPowerModeChanged = delegate(object sender, PowerModeChangedEventArgs e)
            {
                if (e.Mode == PowerModes.Resume)
                    Interlocked.Exchange(ref pendingSessionEvent, 3);
            };

            try
            {
                SystemEvents.SessionSwitch += onSessionSwitch;
                SystemEvents.PowerModeChanged += onPowerModeChanged;
            }
            catch { }

            using (IdleSystemBridge bridge = new IdleSystemBridge())
            using (FileSystemWatcher watcher = TryWatchConfig(configPath, delegate
            {
                Thread.Sleep(40);
                IdleConfig reloaded = IdleConfig.LoadFromFile(configPath);
                Volatile.Write(ref config, reloaded);
                Log("Config reloaded (" + FormatConfigSummary(reloaded) + ")");
            }))
            {
                AppDomain.CurrentDomain.ProcessExit += delegate { try { bridge.RestoreMonitors(); } catch { } };

                try
                {
                    while (!stopToken.IsCancellationRequested)
                    {
                        IdleConfig cfg = Volatile.Read(ref config);
                        int baseWaitMs = cfg != null ? Math.Max(500, cfg.PollIntervalMs) : 2000;
                        int waitMs = machine.BrightnessDimmed ? Math.Min(baseWaitMs, DimmedPollIntervalMs) : baseWaitMs;
                        if (stopToken.WaitHandle.WaitOne(waitMs))
                            break;

                        try
                        {
                            int sessEvt = Interlocked.Exchange(ref pendingSessionEvent, 0);
                            if (sessEvt == 1)
                            {
                                bool restored = bridge.RestoreMonitors();
                                machine.NotifySessionLocked();
                                lastLoggedInhibit = string.Empty;
                                Log("Session locked externally" + (restored ? " (monitors restored)" : string.Empty));
                            }
                            else if (sessEvt == 2 || sessEvt == 3)
                            {
                                bool restored = bridge.RestoreMonitors();
                                machine.Reset();
                                lastLoggedInhibit = string.Empty;
                                Log((sessEvt == 2 ? "Session unlocked" : "System resumed") + (restored ? " (monitors restored)" : string.Empty));
                                continue;
                            }

                            int idleSec = bridge.GetIdleSeconds();
                            string inhibitReason = string.Empty;
                            string fgProc = string.Empty;
                            bool sessionLocked = false;
                            string caffeinePath = Path.Combine(Path.GetDirectoryName(configPath) ?? string.Empty, "caffeine.enabled");
                            bool caffeineActive = File.Exists(caffeinePath);

                            // Only query desktop/COM/foreground when near or past earliest threshold or non-Active (0% idle overhead)
                            int minThreshold = IdleDimMath.ComputeProbeThresholdSec(cfg);
                            if (caffeineActive)
                            {
                                inhibitReason = "caffeine";
                            }
                            else if (cfg.Enabled && (idleSec >= minThreshold || machine.BrightnessDimmed || machine.Stage >= IdleStage.Locked))
                            {
                                sessionLocked = bridge.IsSessionLocked();
                                bool sysBusy = bridge.IsSystemBusyOrPresentation();
                                string fgTitle;
                                bool fgFs;
                                bridge.GetForegroundInfo(out fgProc, out fgTitle, out fgFs);
                                bool audio = cfg.InhibitOnAudio && bridge.IsAudioPlaying();
                                inhibitReason = InhibitPolicy.GetInhibitReason(sysBusy, fgFs, audio, fgProc, fgTitle, cfg);
                            }

                            bool inhibited = !string.IsNullOrEmpty(inhibitReason);
                            if (inhibited && !string.Equals(inhibitReason, lastLoggedInhibit, StringComparison.Ordinal))
                            {
                                lastLoggedInhibit = inhibitReason;
                                Log(string.Format("INHIBITED (idle={0}s, reason={1}, fg={2})", idleSec, inhibitReason, string.IsNullOrEmpty(fgProc) ? "-" : fgProc));
                            }
                            else if (!inhibited && !string.IsNullOrEmpty(lastLoggedInhibit))
                            {
                                Log("INHIBIT cleared (was=" + lastLoggedInhibit + ", idle=" + idleSec + "s)");
                                lastLoggedInhibit = string.Empty;
                            }

                            IdleAction act = machine.Evaluate(idleSec, inhibited, cfg, sessionLocked);
                            if (act == IdleAction.Dim)
                            {
                                DimResult dimRes = bridge.DimMonitors(cfg.DimBrightnessPercent);
                                Log(string.Format("DIM triggered (idle={0}s, target={1}%, {2})", idleSec, cfg.DimBrightnessPercent, dimRes));
                            }
                            else if (act == IdleAction.RestoreBrightness)
                            {
                                bridge.RestoreMonitors();
                                string reason = !cfg.Enabled ? "disabled" : (inhibited ? "inhibited:" + inhibitReason : "activity");
                                Log(string.Format("RESTORE brightness (idle={0}s, reason={1})", idleSec, reason));
                            }
                            else if (act == IdleAction.Lock)
                            {
                                bridge.RestoreMonitors();
                                if (bridge.IsSessionLocked())
                                {
                                    Log(string.Format("LOCK skipped: session already locked (idle={0}s)", idleSec));
                                }
                                else
                                {
                                    bool ok = bridge.LockSession();
                                    Log(string.Format("LOCK triggered (idle={0}s, ok={1})", idleSec, ok));
                                }
                            }
                            else if (act == IdleAction.DpmsOff)
                            {
                                bridge.RestoreMonitors();
                                bool locked = bridge.IsSessionLocked();
                                bool ok = bridge.TurnMonitorsOff();
                                Log(string.Format("DPMS OFF triggered (idle={0}s, locked={1}, ok={2})", idleSec, locked, ok));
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
                    try
                    {
                        SystemEvents.SessionSwitch -= onSessionSwitch;
                        SystemEvents.PowerModeChanged -= onPowerModeChanged;
                    }
                    catch { }
                    bridge.RestoreMonitors();
                    Log("Stopped");
                }
            }
        }

        private static string FormatConfigSummary(IdleConfig cfg)
        {
            if (cfg == null) return "null";
            return string.Format(
                "enabled={0}, dim={1}s@{2}%, lock={3}s, dpms={4}s, poll={5}ms",
                cfg.Enabled,
                cfg.DimTimeoutSec,
                cfg.DimBrightnessPercent,
                cfg.LockTimeoutSec,
                cfg.DpmsOffTimeoutSec,
                cfg.PollIntervalMs);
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
