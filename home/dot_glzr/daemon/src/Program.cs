using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace GlazeDaemon
{
    internal static class Program
    {
        private const string InstanceMutexName = "Local\\GlazeWMDaemon_Instance";
        private const string StopEventName = "Local\\GlazeWMDaemon_StopEvent";

        private static readonly object _logLock = new object();
        private static readonly object _statusLock = new object();
        private static string _logPath;
        private static string _statusPath;

        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [DllImport("kernel32.dll")]
        private static extern bool SetProcessWorkingSetSize(IntPtr hProcess, IntPtr dwMinimumWorkingSetSize, IntPtr dwMaximumWorkingSetSize);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr OpenProcess(uint dwDesiredAccess, bool bInheritHandle, int dwProcessId);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool CloseHandle(IntPtr hObject);

        private const uint PROCESS_SET_QUOTA = 0x0100;
        private static readonly string[] AuxiliaryTrimTargets = new[] { "Flow.Launcher", "mousemaster", "copyq", "flameshot", "QuickLook" };

        [STAThread]
        public static int Main(string[] args)
        {
            EnablePerMonitorDpiV2();

            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)
                ?? AppDomain.CurrentDomain.BaseDirectory;
            string defaultGlzrRoot = Path.GetFullPath(Path.Combine(exeDir, ".."));
            DaemonOptions opts = DaemonOptions.Parse(args, defaultGlzrRoot);

            _logPath = Path.Combine(exeDir, "daemon.log");
            _statusPath = Path.Combine(exeDir, "status.json");

            if (opts.StopOnly)
            {
                try
                {
                    using (EventWaitHandle stopEvt = EventWaitHandle.OpenExisting(StopEventName))
                    {
                        stopEvt.Set();
                    }
                }
                catch
                {
                }
                return 0;
            }

            if (opts.StatusOnly)
            {
                if (File.Exists(_statusPath))
                    Console.WriteLine(File.ReadAllText(_statusPath));
                else
                    Console.WriteLine("{\"running\": false}");
                return 0;
            }

            bool createdNew;
            using (Mutex mutex = new Mutex(true, InstanceMutexName, out createdNew))
            using (EventWaitHandle stopEvt = new EventWaitHandle(false, EventResetMode.ManualReset, StopEventName))
            {
                if (!createdNew)
                    return 0;

                stopEvt.Reset();
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);

                List<ModuleSpec> specs = BuildModuleSpecs(opts);
                Log("Starting glazewm-daemon (PID=" + Process.GetCurrentProcess().Id + ", modules=" + specs.Count + ")");

                using (ModuleSupervisor supervisor = new ModuleSupervisor(specs, Log, WriteStatusSnapshot))
                using (System.Threading.Timer trimTimer = new System.Threading.Timer(delegate { TrimProcessMemory(); }, null, 12000, 300000))
                {
                    AppDomain.CurrentDomain.ProcessExit += delegate { try { stopEvt.Set(); } catch { } };
                    supervisor.Start();
                    stopEvt.WaitOne();
                    Log("Stopping glazewm-daemon gracefully...");
                    supervisor.Stop(3500);
                    WriteStatusSnapshot(supervisor.SnapshotStates(), false);
                }
            }

            return 0;
        }

        private static List<ModuleSpec> BuildModuleSpecs(DaemonOptions opts)
        {
            string root = opts.GlzrRoot;
            List<ModuleSpec> list = new List<ModuleSpec>();

            if (opts.IsModuleEnabled("focus-trail"))
                list.Add(new ModuleSpec("focus-trail", ct => FocusTrail.Program.RunHosted(Path.Combine(root, "focus-trail"), ct)));

            if (opts.IsModuleEnabled("auto-tiling"))
                list.Add(new ModuleSpec("auto-tiling", ct => GlazeAutoTiling.Program.RunHosted(Path.Combine(root, "auto-tiling"), ct)));

            if (opts.IsModuleEnabled("smart-focus"))
                list.Add(new ModuleSpec("smart-focus", ct => GlazeSmartFocus.Program.RunHosted(Path.Combine(root, "smart-focus"), ct)));

            if (opts.IsModuleEnabled("scratchpad"))
                list.Add(new ModuleSpec("scratchpad", ct => GlazeScratchpad.Program.RunHosted(Path.Combine(root, "scratchpad"), ct)));

            if (opts.IsModuleEnabled("window-animations"))
                list.Add(new ModuleSpec("window-animations", ct => GlazeWindowAnimations.Program.RunHosted(Path.Combine(root, "window-animations"), ct)));

            if (opts.IsModuleEnabled("osd"))
                list.Add(new ModuleSpec("osd", ct => GlazeOsd.Program.RunHosted(Path.Combine(root, "osd"), ct)));

            if (opts.IsModuleEnabled("inactive-dim"))
                list.Add(new ModuleSpec("inactive-dim", ct => GlazeInactiveDim.Program.RunHosted(Path.Combine(root, "inactive-dim"), ct)));

            if (opts.IsModuleEnabled("idle-daemon"))
                list.Add(new ModuleSpec("idle-daemon", ct => GlazeIdleDaemon.Program.RunHosted(Path.Combine(root, "idle-daemon"), ct)));

            if (opts.IsModuleEnabled("workspace-overview"))
                list.Add(new ModuleSpec("workspace-overview", ct => GlazeWorkspaceOverview.Program.RunHosted(Path.Combine(root, "workspace-overview"), ct)));

            return list;
        }

        private static void WriteStatusSnapshot(Dictionary<string, ModuleRuntimeState> states)
        {
            WriteStatusSnapshot(states, true);
        }

        private static void WriteStatusSnapshot(Dictionary<string, ModuleRuntimeState> states, bool running)
        {
            if (string.IsNullOrEmpty(_statusPath))
                return;

            lock (_statusLock)
            {
                try
                {
                    Dictionary<string, object> mods = new Dictionary<string, object>();
                    foreach (KeyValuePair<string, ModuleRuntimeState> kv in states)
                    {
                        mods[kv.Key] = new Dictionary<string, object>
                        {
                            { "status", kv.Value.Status },
                            { "restarts", kv.Value.Restarts },
                            { "lastError", kv.Value.LastError ?? string.Empty }
                        };
                    }
                    Dictionary<string, object> payload = new Dictionary<string, object>
                    {
                        { "running", running },
                        { "pid", Process.GetCurrentProcess().Id },
                        { "updatedUtc", DateTime.UtcNow.ToString("o") },
                        { "modules", mods }
                    };
                    JavaScriptSerializer ser = new JavaScriptSerializer();
                    File.WriteAllText(_statusPath, ser.Serialize(payload), Encoding.UTF8);
                }
                catch
                {
                }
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
                    if (File.Exists(_logPath))
                    {
                        FileInfo fi = new FileInfo(_logPath);
                        if (fi.Length > 128 * 1024)
                            File.WriteAllText(_logPath, string.Empty);
                    }
                    string line = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss.fff") + " " + msg + Environment.NewLine;
                    File.AppendAllText(_logPath, line);
                }
                catch
                {
                }
            }
        }

        private static void TrimProcessMemory()
        {
            try
            {
                GC.Collect(2, GCCollectionMode.Optimized);
                GC.WaitForPendingFinalizers();
                using (Process proc = Process.GetCurrentProcess())
                {
                    SetProcessWorkingSetSize(proc.Handle, new IntPtr(-1), new IntPtr(-1));
                }
            }
            catch
            {
            }

            // Gently trim cold startup/UI working set pages on user-owned WM auxiliaries (zero-UAC)
            for (int i = 0; i < AuxiliaryTrimTargets.Length; i++)
            {
                try
                {
                    Process[] procs = Process.GetProcessesByName(AuxiliaryTrimTargets[i]);
                    for (int j = 0; j < procs.Length; j++)
                    {
                        using (Process p = procs[j])
                        {
                            IntPtr h = OpenProcess(PROCESS_SET_QUOTA, false, p.Id);
                            if (h != IntPtr.Zero)
                            {
                                try { SetProcessWorkingSetSize(h, new IntPtr(-1), new IntPtr(-1)); }
                                finally { CloseHandle(h); }
                            }
                        }
                    }
                }
                catch
                {
                }
            }
        }

        private static void EnablePerMonitorDpiV2()
        {
            try
            {
                if (!SetProcessDpiAwarenessContext(new IntPtr(-4)))
                    SetProcessDPIAware();
            }
            catch
            {
                try { SetProcessDPIAware(); } catch { }
            }
        }
    }
}
