using System;
using System.IO;
using System.Management;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace GlazeOsd
{
    internal static class Program
    {
        private const string InstanceMutexName = "Local\\GlazeWMOsd_Instance";
        private const string StopEventName = "Local\\GlazeWMOsd_StopEvent";

        private const int HotkeyVolUp = 1;
        private const int HotkeyVolDown = 2;
        private const int HotkeyVolMute = 3;

        private const uint VkVolumeMute = 0xAD;
        private const uint VkVolumeDown = 0xAE;
        private const uint VkVolumeUp = 0xAF;
        private const float VolumeStep = 0.02f;

        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool UnregisterHotKey(IntPtr hWnd, int id);

        [STAThread]
        public static int Main(string[] args)
        {
            EnablePerMonitorDpiV2();

            bool stopOnly = false;
            bool previewMode = false;
            int previewVol = 68;
            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i] ?? string.Empty;
                if (string.Equals(a, "--stop", StringComparison.OrdinalIgnoreCase))
                    stopOnly = true;
                else if (string.Equals(a, "--preview", StringComparison.OrdinalIgnoreCase))
                    previewMode = true;
                else if (string.Equals(a, "--test-volume", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                {
                    previewMode = true;
                    int parsed;
                    if (int.TryParse(args[++i], out parsed))
                        previewVol = parsed;
                }
            }

            if (stopOnly)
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

            string exeDir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location)
                ?? AppDomain.CurrentDomain.BaseDirectory;
            string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            string themePath = Path.Combine(exeDir, "theme.json");
            string cornersPath = Path.Combine(home, ".config", "colors", "corners.local.json");

            if (previewMode)
            {
                Application.EnableVisualStyles();
                using (OsdOverlayForm form = new OsdOverlayForm(OsdTheme.LoadFromFile(themePath), OsdTheme.LoadIsSquareCorners(cornersPath)))
                {
                    form.ShowOsd(OsdKind.Volume, previewVol, false);
                    System.Windows.Forms.Timer exitTimer = new System.Windows.Forms.Timer { Interval = 1200 };
                    exitTimer.Tick += delegate { exitTimer.Stop(); Application.ExitThread(); };
                    exitTimer.Start();
                    Application.Run();
                    exitTimer.Dispose();
                }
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

                OsdTheme theme = OsdTheme.LoadFromFile(themePath);
                bool isSquare = OsdTheme.LoadIsSquareCorners(cornersPath);

                using (OsdOverlayForm form = new OsdOverlayForm(theme, isSquare))
                using (AudioController audio = new AudioController())
                {
                    IntPtr handle = form.Handle; // force HWND creation for hotkeys & BeginInvoke
                    bool hkUp = RegisterHotKey(handle, HotkeyVolUp, 0, VkVolumeUp);
                    bool hkDown = RegisterHotKey(handle, HotkeyVolDown, 0, VkVolumeDown);
                    bool hkMute = RegisterHotKey(handle, HotkeyVolMute, 0, VkVolumeMute);

                    form.HotkeyPressed += delegate(int id)
                    {
                        int pct;
                        bool muted;
                        if (id == HotkeyVolUp && audio.StepVolume(VolumeStep, out pct, out muted))
                            form.ShowOsd(OsdKind.Volume, pct, muted);
                        else if (id == HotkeyVolDown && audio.StepVolume(-VolumeStep, out pct, out muted))
                            form.ShowOsd(OsdKind.Volume, pct, muted);
                        else if (id == HotkeyVolMute && audio.ToggleMute(out pct, out muted))
                            form.ShowOsd(OsdKind.Volume, pct, muted);
                    };

                    audio.VolumeChanged += delegate(int pct, bool muted)
                    {
                        try
                        {
                            if (!form.IsDisposed && form.IsHandleCreated)
                                form.BeginInvoke(new Action(delegate { form.ShowOsd(OsdKind.Volume, pct, muted); }));
                        }
                        catch { }
                    };

                    ManagementEventWatcher brightnessWatcher = TryStartBrightnessWatcher(form);
                    FileSystemWatcher themeWatcher = TryWatchFile(themePath, delegate { ReloadStyle(form, themePath, cornersPath); });
                    FileSystemWatcher cornersWatcher = TryWatchFile(cornersPath, delegate { ReloadStyle(form, themePath, cornersPath); });

                    ThreadPool.QueueUserWorkItem(delegate
                    {
                        stopEvt.WaitOne();
                        try
                        {
                            if (!form.IsDisposed && form.IsHandleCreated)
                                form.BeginInvoke(new Action(delegate { Application.ExitThread(); }));
                        }
                        catch { }
                    });

                    try
                    {
                        Application.Run();
                    }
                    finally
                    {
                        if (hkUp) UnregisterHotKey(handle, HotkeyVolUp);
                        if (hkDown) UnregisterHotKey(handle, HotkeyVolDown);
                        if (hkMute) UnregisterHotKey(handle, HotkeyVolMute);
                        if (brightnessWatcher != null)
                        {
                            try { brightnessWatcher.Stop(); brightnessWatcher.Dispose(); } catch { }
                        }
                        if (themeWatcher != null) { try { themeWatcher.Dispose(); } catch { } }
                        if (cornersWatcher != null) { try { cornersWatcher.Dispose(); } catch { } }
                    }
                }
            }
            return 0;
        }

        private static void ReloadStyle(OsdOverlayForm form, string themePath, string cornersPath)
        {
            Thread.Sleep(40);
            OsdTheme nextTheme = OsdTheme.LoadFromFile(themePath);
            bool nextSquare = OsdTheme.LoadIsSquareCorners(cornersPath);
            try
            {
                if (!form.IsDisposed && form.IsHandleCreated)
                    form.BeginInvoke(new Action(delegate { form.UpdateTheme(nextTheme, nextSquare); }));
            }
            catch { }
        }

        private static FileSystemWatcher TryWatchFile(string fullPath, Action onChanged)
        {
            try
            {
                string dir = Path.GetDirectoryName(fullPath);
                string file = Path.GetFileName(fullPath);
                if (string.IsNullOrEmpty(dir) || string.IsNullOrEmpty(file) || !Directory.Exists(dir))
                    return null;
                FileSystemWatcher w = new FileSystemWatcher(dir, file);
                w.NotifyFilter = NotifyFilters.LastWrite | NotifyFilters.FileName | NotifyFilters.CreationTime;
                FileSystemEventHandler handler = delegate { ThreadPool.QueueUserWorkItem(delegate { onChanged(); }); };
                w.Changed += handler;
                w.Created += handler;
                w.Renamed += delegate { ThreadPool.QueueUserWorkItem(delegate { onChanged(); }); };
                w.EnableRaisingEvents = true;
                return w;
            }
            catch
            {
                return null;
            }
        }

        private static ManagementEventWatcher TryStartBrightnessWatcher(OsdOverlayForm form)
        {
            try
            {
                ManagementScope scope = new ManagementScope(@"\\.\root\wmi");
                EventQuery query = new EventQuery("SELECT * FROM WmiMonitorBrightnessEvent");
                ManagementEventWatcher watcher = new ManagementEventWatcher(scope, query);
                watcher.EventArrived += delegate(object sender, EventArrivedEventArgs e)
                {
                    try
                    {
                        object lvl = e.NewEvent["Brightness"];
                        int pct = Convert.ToInt32(lvl);
                        if (!form.IsDisposed && form.IsHandleCreated)
                            form.BeginInvoke(new Action(delegate { form.ShowOsd(OsdKind.Brightness, pct, false); }));
                    }
                    catch { }
                };
                watcher.Start();
                return watcher;
            }
            catch
            {
                return null;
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
