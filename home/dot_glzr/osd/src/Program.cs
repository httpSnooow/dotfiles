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
        private const int HotkeyMicMute = 4;
        private const int HotkeyBrightDown = 5;
        private const int HotkeyBrightUp = 6;
        private const int HotkeyDndToggle = 7;
        private const int HotkeyNightToggle = 8;
        private const int HotkeyNightWarmer = 9;
        private const int HotkeyNightCooler = 10;

        private const uint ModAlt = 0x0001;
        private const uint ModControl = 0x0002;
        private const uint ModShift = 0x0004;

        private const uint VkVolumeMute = 0xAD;
        private const uint VkVolumeDown = 0xAE;
        private const uint VkVolumeUp = 0xAF;
        private const uint VkM = 0x4D;
        private const uint VkN = 0x4E;
        private const uint VkF9 = 0x78;
        private const uint VkF10 = 0x79;
        private const uint VkF11 = 0x7A;
        private const uint VkF12 = 0x7B;
        private const int VkCapital = 0x14;
        private const float VolumeStep = 0.02f;
        private const int BrightnessStep = 5;

        [DllImport("user32.dll")]
        private static extern short GetKeyState(int nVirtKey);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr value);

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool UnregisterHotKey(IntPtr hWnd, int id);

        public static void RunHosted(string moduleDir, CancellationToken stopToken)
        {
            string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            string themePath = Path.Combine(moduleDir, "theme.json");
            string cornersPath = Path.Combine(home, ".config", "colors", "corners.local.json");

            bool createdNew;
            using (Mutex mutex = new Mutex(true, InstanceMutexName, out createdNew))
            using (EventWaitHandle stopEvt = new EventWaitHandle(false, EventResetMode.ManualReset, StopEventName))
            {
                if (!createdNew)
                    return;

                stopEvt.Reset();
                RunOsdLoop(themePath, cornersPath, stopEvt, stopToken);
            }
        }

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
                RunOsdLoop(themePath, cornersPath, stopEvt, CancellationToken.None);
            }
            return 0;
        }

        private static void RunOsdLoop(string themePath, string cornersPath, EventWaitHandle stopEvt, CancellationToken stopToken)
        {
            OsdTheme theme = OsdTheme.LoadFromFile(themePath);
            bool isSquare = OsdTheme.LoadIsSquareCorners(cornersPath);
            string nightStatePath = Path.Combine(Path.GetDirectoryName(cornersPath) ?? string.Empty, "nightlight.local.json");
            NightLightController nightLight = new NightLightController(nightStatePath);
            nightLight.ApplyPersistedIfEnabled();

            using (OsdOverlayForm form = new OsdOverlayForm(theme, isSquare))
            using (AudioController audio = new AudioController())
            using (GlazeModeWatcher modeWatcher = new GlazeModeWatcher())
            {
                IntPtr handle = form.Handle; // force HWND creation for hotkeys & BeginInvoke
                bool hkUp = RegisterHotKey(handle, HotkeyVolUp, 0, VkVolumeUp);
                bool hkDown = RegisterHotKey(handle, HotkeyVolDown, 0, VkVolumeDown);
                bool hkMute = RegisterHotKey(handle, HotkeyVolMute, 0, VkVolumeMute);
                bool hkMic = RegisterHotKey(handle, HotkeyMicMute, ModControl | ModAlt, VkM);
                bool hkBrightDown = RegisterHotKey(handle, HotkeyBrightDown, ModControl | ModAlt, VkF11);
                bool hkBrightUp = RegisterHotKey(handle, HotkeyBrightUp, ModControl | ModAlt, VkF12);
                bool hkDnd = RegisterHotKey(handle, HotkeyDndToggle, ModAlt | ModShift, VkN);
                bool hkNightToggle = RegisterHotKey(handle, HotkeyNightToggle, ModControl | ModAlt, VkN);
                bool hkNightWarm = RegisterHotKey(handle, HotkeyNightWarmer, ModControl | ModAlt, VkF9);
                bool hkNightCool = RegisterHotKey(handle, HotkeyNightCooler, ModControl | ModAlt, VkF10);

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
                    else if (id == HotkeyMicMute && audio.ToggleMicMute(out muted))
                        form.ShowStatusOsd(OsdKind.Mic, muted ? "MIC MUTED" : "MIC LIVE", muted);
                    else if (id == HotkeyDndToggle)
                    {
                        bool dndOn;
                        if (DndController.ToggleDnd(out dndOn))
                            form.ShowStatusOsd(OsdKind.Dnd, dndOn ? "DND ON" : "DND OFF", dndOn);
                    }
                    else if (id == HotkeyNightToggle)
                    {
                        bool nlOn;
                        int k;
                        if (nightLight.Toggle(out nlOn, out k))
                            form.ShowStatusOsd(OsdKind.NightLight, nlOn ? ("NIGHT " + k + "K") : "DAY 6500K", nlOn);
                    }
                    else if (id == HotkeyNightWarmer || id == HotkeyNightCooler)
                    {
                        int delta = (id == HotkeyNightWarmer) ? -NightLightController.StepKelvin : NightLightController.StepKelvin;
                        bool nlOn;
                        int k;
                        if (nightLight.Step(delta, out nlOn, out k))
                            form.ShowOsd(OsdKind.NightLight, NightLightController.KelvinToWarmthPercent(k), false, k + "K");
                    }
                    else if (id == HotkeyBrightDown || id == HotkeyBrightUp)
                    {
                        int delta = (id == HotkeyBrightUp) ? BrightnessStep : -BrightnessStep;
                        ThreadPool.QueueUserWorkItem(delegate
                        {
                            int bPct;
                            if (DdcBrightnessController.StepActiveMonitorBrightness(delta, out bPct))
                            {
                                try
                                {
                                    if (!form.IsDisposed && form.IsHandleCreated)
                                        form.BeginInvoke(new Action(delegate { form.ShowOsd(OsdKind.Brightness, bPct, false); }));
                                }
                                catch { }
                            }
                        });
                    }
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

                audio.MicMuteChanged += delegate(bool muted)
                {
                    try
                    {
                        if (!form.IsDisposed && form.IsHandleCreated)
                            form.BeginInvoke(new Action(delegate { form.ShowStatusOsd(OsdKind.Mic, muted ? "MIC MUTED" : "MIC LIVE", muted); }));
                    }
                    catch { }
                };

                modeWatcher.ModeChanged += delegate(string modeLabel)
                {
                    try
                    {
                        if (!form.IsDisposed && form.IsHandleCreated)
                        {
                            bool isSpecial = !string.IsNullOrEmpty(modeLabel);
                            string text = isSpecial ? ("MODE: " + modeLabel) : "MODE: NORMAL";
                            form.BeginInvoke(new Action(delegate { form.ShowStatusOsd(OsdKind.Mode, text, isSpecial); }));
                        }
                    }
                    catch { }
                };
                modeWatcher.Start();

                bool lastCapsOn = (GetKeyState(VkCapital) & 1) != 0;
                System.Windows.Forms.Timer capsTimer = new System.Windows.Forms.Timer { Interval = 200 };
                capsTimer.Tick += delegate
                {
                    bool nowCaps = (GetKeyState(VkCapital) & 1) != 0;
                    if (nowCaps != lastCapsOn)
                    {
                        lastCapsOn = nowCaps;
                        form.ShowStatusOsd(OsdKind.CapsLock, nowCaps ? "CAPS LOCK ON" : "CAPS LOCK OFF", nowCaps);
                    }
                };
                capsTimer.Start();

                ManagementEventWatcher brightnessWatcher = TryStartBrightnessWatcher(form);
                FileSystemWatcher themeWatcher = TryWatchFile(themePath, delegate { ReloadStyle(form, themePath, cornersPath); });
                FileSystemWatcher cornersWatcher = TryWatchFile(cornersPath, delegate { ReloadStyle(form, themePath, cornersPath); });

                Action requestExit = delegate
                {
                    try
                    {
                        if (!form.IsDisposed && form.IsHandleCreated)
                            form.BeginInvoke(new Action(delegate { Application.ExitThread(); }));
                    }
                    catch { }
                };

                using (stopToken.Register(requestExit))
                {
                    ThreadPool.QueueUserWorkItem(delegate
                    {
                        WaitHandle.WaitAny(new WaitHandle[] { stopEvt, stopToken.WaitHandle });
                        requestExit();
                    });

                    try
                    {
                        if (!stopToken.IsCancellationRequested)
                            Application.Run();
                    }
                    finally
                    {
                        capsTimer.Stop();
                        capsTimer.Dispose();
                        if (hkUp) UnregisterHotKey(handle, HotkeyVolUp);
                        if (hkDown) UnregisterHotKey(handle, HotkeyVolDown);
                        if (hkMute) UnregisterHotKey(handle, HotkeyVolMute);
                        if (hkMic) UnregisterHotKey(handle, HotkeyMicMute);
                        if (hkBrightDown) UnregisterHotKey(handle, HotkeyBrightDown);
                        if (hkBrightUp) UnregisterHotKey(handle, HotkeyBrightUp);
                        if (hkDnd) UnregisterHotKey(handle, HotkeyDndToggle);
                        if (hkNightToggle) UnregisterHotKey(handle, HotkeyNightToggle);
                        if (hkNightWarm) UnregisterHotKey(handle, HotkeyNightWarmer);
                        if (hkNightCool) UnregisterHotKey(handle, HotkeyNightCooler);
                        if (brightnessWatcher != null)
                        {
                            try { brightnessWatcher.Stop(); brightnessWatcher.Dispose(); } catch { }
                        }
                        if (themeWatcher != null) { try { themeWatcher.Dispose(); } catch { } }
                        if (cornersWatcher != null) { try { cornersWatcher.Dispose(); } catch { } }
                    }
                }
            }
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
