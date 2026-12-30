using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Management;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;

namespace GlazeIdleDaemon
{
    internal sealed class DimResult
    {
        public int WmiDimmedCount;
        public int DdcDimmedCount;
        public int OverlayDimmedCount;

        public override string ToString()
        {
            return string.Format("wmi={0} ddc={1} overlay={2}", WmiDimmedCount, DdcDimmedCount, OverlayDimmedCount);
        }
    }

    internal sealed class DimOverlayForm : Form
    {
        private const int WS_EX_TOPMOST = 0x00000008;
        private const int WS_EX_TRANSPARENT = 0x00000020;
        private const int WS_EX_TOOLWINDOW = 0x00000080;
        private const int WS_EX_LAYERED = 0x00080000;
        private const int WS_EX_NOACTIVATE = 0x08000000;
        private const int WM_MOUSEACTIVATE = 0x0021;
        private const int MA_NOACTIVATE = 3;

        private readonly double _targetOpacity;
        private System.Windows.Forms.Timer _fadeTimer;
        private int _step;
        private const int TotalSteps = 18;

        public DimOverlayForm(Rectangle bounds, double targetOpacity)
        {
            _targetOpacity = Math.Max(0.20, Math.Min(0.85, targetOpacity));
            FormBorderStyle = FormBorderStyle.None;
            ShowInTaskbar = false;
            StartPosition = FormStartPosition.Manual;
            Bounds = bounds;
            BackColor = Color.Black;
            TopMost = true;
            Opacity = 0.0;
            Enabled = false;
        }

        protected override bool ShowWithoutActivation
        {
            get { return true; }
        }

        protected override CreateParams CreateParams
        {
            get
            {
                CreateParams cp = base.CreateParams;
                cp.ExStyle |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE;
                return cp;
            }
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == WM_MOUSEACTIVATE)
            {
                m.Result = new IntPtr(MA_NOACTIVATE);
                return;
            }
            base.WndProc(ref m);
        }

        public void StartFadeIn()
        {
            _step = 0;
            _fadeTimer = new System.Windows.Forms.Timer();
            _fadeTimer.Interval = 16;
            _fadeTimer.Tick += delegate
            {
                _step++;
                double t = Math.Min(1.0, (double)_step / TotalSteps);
                // Smooth ease-out curve
                double eased = 1.0 - ((1.0 - t) * (1.0 - t));
                Opacity = _targetOpacity * eased;
                if (_step >= TotalSteps)
                {
                    Opacity = _targetOpacity;
                    if (_fadeTimer != null)
                    {
                        _fadeTimer.Stop();
                        _fadeTimer.Dispose();
                        _fadeTimer = null;
                    }
                }
            };
            _fadeTimer.Start();
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing && _fadeTimer != null)
            {
                try { _fadeTimer.Stop(); _fadeTimer.Dispose(); } catch { }
                _fadeTimer = null;
            }
            base.Dispose(disposing);
        }
    }

    internal sealed class DimOverlayManager : IDisposable
    {
        private readonly object _lock = new object();
        private readonly HashSet<IntPtr> _overlayHandles = new HashSet<IntPtr>();
        private Thread _uiThread;
        private ApplicationContext _appCtx;
        private List<DimOverlayForm> _forms;
        private Form _dispatchForm;

        public bool IsActive
        {
            get
            {
                lock (_lock) { return _uiThread != null; }
            }
        }

        public bool IsOverlayHandle(IntPtr hwnd)
        {
            if (hwnd == IntPtr.Zero) return false;
            lock (_lock)
            {
                return _overlayHandles.Contains(hwnd);
            }
        }

        public int Show(List<Rectangle> monitorBounds, int targetBrightnessPercent)
        {
            Hide();
            if (monitorBounds == null || monitorBounds.Count == 0)
                return 0;

            double opacity = IdleDimMath.ComputeOverlayOpacity(targetBrightnessPercent);
            ManualResetEventSlim ready = new ManualResetEventSlim(false);
            int createdCount = 0;

            Thread t = new Thread(delegate()
            {
                List<DimOverlayForm> localForms = new List<DimOverlayForm>();
                try
                {
                    for (int i = 0; i < monitorBounds.Count; i++)
                    {
                        DimOverlayForm f = new DimOverlayForm(monitorBounds[i], opacity);
                        f.Show();
                        f.StartFadeIn();
                        localForms.Add(f);
                        lock (_lock)
                        {
                            _overlayHandles.Add(f.Handle);
                        }
                    }

                    ApplicationContext ctx = new ApplicationContext();
                    lock (_lock)
                    {
                        _forms = localForms;
                        _dispatchForm = localForms.Count > 0 ? localForms[0] : null;
                        _appCtx = ctx;
                        createdCount = localForms.Count;
                    }
                    ready.Set();
                    Application.Run(ctx);
                }
                catch
                {
                    ready.Set();
                }
                finally
                {
                    for (int i = 0; i < localForms.Count; i++)
                    {
                        try { localForms[i].Close(); localForms[i].Dispose(); } catch { }
                    }
                    lock (_lock)
                    {
                        _overlayHandles.Clear();
                        _forms = null;
                        _dispatchForm = null;
                        _appCtx = null;
                    }
                }
            });
            t.IsBackground = true;
            t.SetApartmentState(ApartmentState.STA);

            lock (_lock)
            {
                _uiThread = t;
            }
            t.Start();
            ready.Wait(1500);
            ready.Dispose();
            return createdCount;
        }

        public bool Hide()
        {
            Thread t;
            Form dispatcher;
            ApplicationContext ctx;
            lock (_lock)
            {
                t = _uiThread;
                dispatcher = _dispatchForm;
                ctx = _appCtx;
                _uiThread = null;
            }

            if (t == null)
                return false;

            try
            {
                if (dispatcher != null && !dispatcher.IsDisposed && dispatcher.IsHandleCreated)
                {
                    dispatcher.BeginInvoke((MethodInvoker)delegate
                    {
                        List<DimOverlayForm> toClose;
                        lock (_lock) { toClose = _forms; }
                        if (toClose != null)
                        {
                            for (int i = 0; i < toClose.Count; i++)
                            {
                                try { toClose[i].Hide(); toClose[i].Close(); } catch { }
                            }
                        }
                        if (ctx != null)
                            ctx.ExitThread();
                        else
                            Application.ExitThread();
                    });
                }
                t.Join(400);
            }
            catch { }

            lock (_lock)
            {
                _overlayHandles.Clear();
            }
            return true;
        }

        public void Dispose()
        {
            Hide();
        }
    }

    internal sealed class IdleSystemBridge : IDisposable
    {
        private const byte VcpLuminance = 0x10;
        private const uint WM_SYSCOMMAND = 0x0112;
        private const uint DESKTOP_READOBJECTS = 0x0001;
        private const uint QDC_ONLY_ACTIVE_PATHS = 0x00000002;
        private const uint DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME = 1;
        private const uint DISPLAYCONFIG_OUTPUT_TECHNOLOGY_LVDS = 6;
        private const uint DISPLAYCONFIG_OUTPUT_TECHNOLOGY_DISPLAYPORT_EMBEDDED = 11;
        private const uint DISPLAYCONFIG_OUTPUT_TECHNOLOGY_INTERNAL = 0x80000000;
        private static readonly IntPtr HWND_BROADCAST = new IntPtr(0xFFFF);
        private static readonly IntPtr SC_MONITORPOWER = new IntPtr(0xF170);
        private static readonly IntPtr MONITOR_OFF = new IntPtr(2);

        private int? _savedWmiBrightness;
        private readonly Dictionary<string, uint> _savedDdcVcpBrightness = new Dictionary<string, uint>(StringComparer.OrdinalIgnoreCase);
        private readonly Dictionary<string, uint> _savedDdcHighLevelBrightness = new Dictionary<string, uint>(StringComparer.OrdinalIgnoreCase);
        private readonly DimOverlayManager _overlayManager = new DimOverlayManager();

        [StructLayout(LayoutKind.Sequential)]
        private struct LASTINPUTINFO
        {
            public uint cbSize;
            public uint dwTime;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct RECT
        {
            public int Left, Top, Right, Bottom;
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct MONITORINFOEX
        {
            public int cbSize;
            public RECT rcMonitor;
            public RECT rcWork;
            public uint dwFlags;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
            public string szDevice;
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
        private struct PHYSICAL_MONITOR
        {
            public IntPtr hPhysicalMonitor;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
            public string szPhysicalMonitorDescription;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct LUID
        {
            public uint LowPart;
            public int HighPart;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct DISPLAYCONFIG_RATIONAL
        {
            public uint Numerator;
            public uint Denominator;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct DISPLAYCONFIG_PATH_SOURCE_INFO
        {
            public LUID adapterId;
            public uint id;
            public uint modeInfoIdx;
            public uint statusFlags;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct DISPLAYCONFIG_PATH_TARGET_INFO
        {
            public LUID adapterId;
            public uint id;
            public uint modeInfoIdx;
            public uint outputTechnology;
            public uint rotation;
            public uint scaling;
            public DISPLAYCONFIG_RATIONAL refreshRate;
            public uint scanLineOrdering;
            [MarshalAs(UnmanagedType.Bool)]
            public bool targetAvailable;
            public uint statusFlags;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct DISPLAYCONFIG_PATH_INFO
        {
            public DISPLAYCONFIG_PATH_SOURCE_INFO sourceInfo;
            public DISPLAYCONFIG_PATH_TARGET_INFO targetInfo;
            public uint flags;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct DISPLAYCONFIG_MODE_INFO_RAW
        {
            public uint infoType;
            public uint id;
            public LUID adapterId;
            [MarshalAs(UnmanagedType.ByValArray, SizeConst = 12)]
            public uint[] payload;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct DISPLAYCONFIG_DEVICE_INFO_HEADER
        {
            public uint type;
            public uint size;
            public LUID adapterId;
            public uint id;
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct DISPLAYCONFIG_SOURCE_DEVICE_NAME
        {
            public DISPLAYCONFIG_DEVICE_INFO_HEADER header;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)]
            public string viewGdiDeviceName;
        }

        private delegate bool MonitorEnumProc(IntPtr hMonitor, IntPtr hdcMonitor, ref RECT lprcMonitor, IntPtr dwData);

        [DllImport("user32.dll")]
        private static extern bool GetLastInputInfo(ref LASTINPUTINFO plii);

        [DllImport("shell32.dll")]
        private static extern int SHQueryUserNotificationState(out int pquns);

        [DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetWindowTextW(IntPtr hWnd, StringBuilder lpString, int nMaxCount);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetClassNameW(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);

        [DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

        [DllImport("user32.dll")]
        private static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern bool GetMonitorInfoW(IntPtr hMonitor, ref MONITORINFOEX lpmi);

        [DllImport("user32.dll")]
        private static extern bool LockWorkStation();

        [DllImport("user32.dll", SetLastError = true)]
        private static extern IntPtr OpenInputDesktop(uint dwFlags, bool fInherit, uint dwDesiredAccess);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool CloseDesktop(IntPtr hDesktop);

        [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr CreateWindowExW(
            uint dwExStyle, string lpClassName, string lpWindowName, uint dwStyle,
            int x, int y, int nWidth, int nHeight,
            IntPtr hWndParent, IntPtr hMenu, IntPtr hInstance, IntPtr lpParam);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool DestroyWindow(IntPtr hWnd);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern IntPtr DefWindowProcW(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SendNotifyMessage(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam);

        [DllImport("user32.dll")]
        private static extern int GetDisplayConfigBufferSizes(uint flags, out uint numPathArrayElements, out uint numModeInfoArrayElements);

        [DllImport("user32.dll")]
        private static extern int QueryDisplayConfig(
            uint flags,
            ref uint numPathArrayElements,
            [Out] DISPLAYCONFIG_PATH_INFO[] pathArray,
            ref uint numModeInfoArrayElements,
            [Out] DISPLAYCONFIG_MODE_INFO_RAW[] modeInfoArray,
            IntPtr currentTopologyId);

        [DllImport("user32.dll")]
        private static extern int DisplayConfigGetDeviceInfo(ref DISPLAYCONFIG_SOURCE_DEVICE_NAME requestPacket);

        [DllImport("user32.dll")]
        private static extern bool EnumDisplayMonitors(IntPtr hdc, IntPtr lprcClip, MonitorEnumProc lpfnEnum, IntPtr dwData);

        [DllImport("dxva2.dll", SetLastError = true)]
        private static extern bool GetNumberOfPhysicalMonitorsFromHMONITOR(IntPtr hMonitor, out uint pdwNumberOfPhysicalMonitors);

        [DllImport("dxva2.dll", SetLastError = true)]
        private static extern bool GetPhysicalMonitorsFromHMONITOR(IntPtr hMonitor, uint dwPhysicalMonitorArraySize, [Out] PHYSICAL_MONITOR[] pPhysicalMonitorArray);

        [DllImport("dxva2.dll", SetLastError = true)]
        private static extern bool DestroyPhysicalMonitors(uint dwPhysicalMonitorArraySize, [In] PHYSICAL_MONITOR[] pPhysicalMonitorArray);

        [DllImport("dxva2.dll", SetLastError = true)]
        private static extern bool GetMonitorBrightness(IntPtr hMonitor, out uint pdwMinimumBrightness, out uint pdwCurrentBrightness, out uint pdwMaximumBrightness);

        [DllImport("dxva2.dll", SetLastError = true)]
        private static extern bool SetMonitorBrightness(IntPtr hMonitor, uint dwNewBrightness);

        [DllImport("dxva2.dll", SetLastError = true)]
        private static extern bool GetVCPFeatureAndVCPFeatureReply(IntPtr hMonitor, byte bVCPCode, out uint pvct, out uint pdwCurrentValue, out uint pdwMaximumValue);

        [DllImport("dxva2.dll", SetLastError = true)]
        private static extern bool SetVCPFeature(IntPtr hMonitor, byte bVCPCode, uint dwNewValue);

        // Core Audio peak meter COM interfaces for audio playback inhibition
        [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
        private class MMDeviceEnumeratorCom { }

        [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDeviceEnumerator
        {
            int NotImpl1();
            [PreserveSig]
            int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice ppDevice);
        }

        [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDevice
        {
            [PreserveSig]
            int Activate(ref Guid iid, int dwClsCtx, IntPtr pActivationParams, [MarshalAs(UnmanagedType.IUnknown)] out object ppInterface);
        }

        [ComImport, Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IAudioMeterInformation
        {
            [PreserveSig]
            int GetPeakValue(out float pfPeak);
        }

        public int GetIdleSeconds()
        {
            LASTINPUTINFO lii = new LASTINPUTINFO();
            lii.cbSize = (uint)Marshal.SizeOf(typeof(LASTINPUTINFO));
            if (!GetLastInputInfo(ref lii))
                return 0;
            uint elapsedMs = unchecked((uint)Environment.TickCount - lii.dwTime);
            return (int)(elapsedMs / 1000u);
        }

        public bool IsSessionLocked()
        {
            try
            {
                IntPtr hDesk = OpenInputDesktop(0, false, DESKTOP_READOBJECTS);
                if (hDesk == IntPtr.Zero)
                    return true;
                CloseDesktop(hDesk);
                return false;
            }
            catch
            {
                return false;
            }
        }

        public bool IsSystemBusyOrPresentation()
        {
            try
            {
                int quns;
                if (SHQueryUserNotificationState(out quns) == 0)
                {
                    // 2 = QUNS_BUSY, 3 = QUNS_RUNNING_D3D_FULL_SCREEN, 4 = QUNS_PRESENTATION_MODE
                    return quns == 2 || quns == 3 || quns == 4;
                }
            }
            catch { }
            return false;
        }

        public void GetForegroundInfo(out string processName, out string title, out bool isFullscreen)
        {
            processName = string.Empty;
            title = string.Empty;
            isFullscreen = false;

            IntPtr fg = GetForegroundWindow();
            if (fg == IntPtr.Zero || _overlayManager.IsOverlayHandle(fg))
                return;

            try
            {
                StringBuilder cls = new StringBuilder(128);
                GetClassNameW(fg, cls, cls.Capacity);
                string clsName = cls.ToString();
                if (clsName == "Progman" || clsName == "WorkerW" || clsName == "Shell_TrayWnd")
                    return;

                StringBuilder sb = new StringBuilder(256);
                GetWindowTextW(fg, sb, sb.Capacity);
                title = sb.ToString();

                uint pid;
                GetWindowThreadProcessId(fg, out pid);
                if (pid != 0)
                {
                    try
                    {
                        using (Process p = Process.GetProcessById((int)pid))
                            processName = p.ProcessName ?? string.Empty;
                    }
                    catch { }
                }

                RECT r;
                if (GetWindowRect(fg, out r))
                {
                    Rectangle mon = Screen.FromHandle(fg).Bounds;
                    if (r.Left <= mon.Left + 2 && r.Top <= mon.Top + 2 &&
                        r.Right >= mon.Right - 2 && r.Bottom >= mon.Bottom - 2)
                    {
                        isFullscreen = true;
                    }
                }
            }
            catch { }
        }

        public bool IsAudioPlaying()
        {
            object enumObj = null;
            IMMDevice dev = null;
            object meterObj = null;
            try
            {
                enumObj = new MMDeviceEnumeratorCom();
                IMMDeviceEnumerator enumerator = (IMMDeviceEnumerator)enumObj;
                if (enumerator.GetDefaultAudioEndpoint(0, 1, out dev) != 0 || dev == null)
                    return false;

                Guid iidMeter = new Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064");
                if (dev.Activate(ref iidMeter, 23, IntPtr.Zero, out meterObj) != 0 || meterObj == null)
                    return false;

                IAudioMeterInformation meter = (IAudioMeterInformation)meterObj;
                float peak;
                if (meter.GetPeakValue(out peak) == 0)
                    return peak > 0.002f;
            }
            catch { }
            finally
            {
                if (meterObj != null) try { Marshal.FinalReleaseComObject(meterObj); } catch { }
                if (dev != null) try { Marshal.FinalReleaseComObject(dev); } catch { }
                if (enumObj != null) try { Marshal.FinalReleaseComObject(enumObj); } catch { }
            }
            return false;
        }

        public DimResult DimMonitors(int targetPercent)
        {
            int pct = Math.Max(5, Math.Min(80, targetPercent));
            DimResult res = new DimResult();
            HashSet<string> hwDimmedDevices = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

            res.DdcDimmedCount = TryDimDdc(pct, hwDimmedDevices);
            if (TryDimWmi(pct))
            {
                res.WmiDimmedCount = 1;
                string internalDev = FindInternalPanelDeviceName(hwDimmedDevices);
                if (!string.IsNullOrEmpty(internalDev))
                    hwDimmedDevices.Add(internalDev);
            }

            // Software dark-veil fallback for every monitor where hardware dimming did not take effect
            List<Rectangle> fallbackMonitors = new List<Rectangle>();
            try
            {
                Screen[] screens = Screen.AllScreens;
                for (int i = 0; i < screens.Length; i++)
                {
                    string dev = screens[i].DeviceName ?? string.Empty;
                    if (!hwDimmedDevices.Contains(dev))
                        fallbackMonitors.Add(screens[i].Bounds);
                }
            }
            catch { }

            if (fallbackMonitors.Count > 0)
            {
                res.OverlayDimmedCount = _overlayManager.Show(fallbackMonitors, pct);
            }

            return res;
        }

        public bool RestoreMonitors()
        {
            bool restored = false;
            if (_overlayManager.Hide())
                restored = true;

            if (_savedWmiBrightness.HasValue)
            {
                TrySetWmiBrightness(_savedWmiBrightness.Value);
                _savedWmiBrightness = null;
                restored = true;
            }
            if (_savedDdcHighLevelBrightness.Count > 0 || _savedDdcVcpBrightness.Count > 0)
            {
                TryRestoreDdc();
                _savedDdcHighLevelBrightness.Clear();
                _savedDdcVcpBrightness.Clear();
                restored = true;
            }
            return restored;
        }

        public bool LockSession()
        {
            try { return LockWorkStation(); } catch { return false; }
        }

        public bool TurnMonitorsOff()
        {
            try
            {
                // Official Win32 pattern: invoke DefWindowProcW(SC_MONITORPOWER, 2) on a real top-level HWND we own
                // instead of HWND_BROADCAST (which Windows 11 frequently ignores or stalls on hung windows).
                IntPtr hwnd = CreateWindowExW(0, "STATIC", "GlazeIdleDpms", 0, 0, 0, 0, 0, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero);
                if (hwnd != IntPtr.Zero)
                {
                    try
                    {
                        DefWindowProcW(hwnd, WM_SYSCOMMAND, SC_MONITORPOWER, MONITOR_OFF);
                        return true;
                    }
                    finally
                    {
                        DestroyWindow(hwnd);
                    }
                }
                return SendNotifyMessage(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, MONITOR_OFF);
            }
            catch
            {
                return false;
            }
        }

        private string FindInternalPanelDeviceName(HashSet<string> alreadyDimmed)
        {
            try
            {
                uint pathCount, modeCount;
                if (GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, out pathCount, out modeCount) == 0 && pathCount > 0)
                {
                    DISPLAYCONFIG_PATH_INFO[] paths = new DISPLAYCONFIG_PATH_INFO[pathCount];
                    DISPLAYCONFIG_MODE_INFO_RAW[] modes = new DISPLAYCONFIG_MODE_INFO_RAW[modeCount];
                    if (QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, ref pathCount, paths, ref modeCount, modes, IntPtr.Zero) == 0)
                    {
                        for (int i = 0; i < pathCount; i++)
                        {
                            uint tech = paths[i].targetInfo.outputTechnology;
                            if (tech == DISPLAYCONFIG_OUTPUT_TECHNOLOGY_INTERNAL ||
                                tech == DISPLAYCONFIG_OUTPUT_TECHNOLOGY_DISPLAYPORT_EMBEDDED ||
                                tech == DISPLAYCONFIG_OUTPUT_TECHNOLOGY_LVDS)
                            {
                                DISPLAYCONFIG_SOURCE_DEVICE_NAME srcName = new DISPLAYCONFIG_SOURCE_DEVICE_NAME();
                                srcName.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME;
                                srcName.header.size = (uint)Marshal.SizeOf(typeof(DISPLAYCONFIG_SOURCE_DEVICE_NAME));
                                srcName.header.adapterId = paths[i].sourceInfo.adapterId;
                                srcName.header.id = paths[i].sourceInfo.id;
                                if (DisplayConfigGetDeviceInfo(ref srcName) == 0 &&
                                    !string.IsNullOrWhiteSpace(srcName.viewGdiDeviceName))
                                {
                                    return srcName.viewGdiDeviceName;
                                }
                            }
                        }
                    }
                }
            }
            catch { }

            try
            {
                Screen primary = Screen.PrimaryScreen;
                if (primary != null && !alreadyDimmed.Contains(primary.DeviceName))
                    return primary.DeviceName;
            }
            catch { }
            return string.Empty;
        }

        private bool TryDimWmi(int targetPct)
        {
            try
            {
                using (ManagementObjectSearcher s = new ManagementObjectSearcher(@"root\WMI", "SELECT CurrentBrightness FROM WmiMonitorBrightness"))
                {
                    foreach (ManagementObject o in s.Get())
                    {
                        int cur = Convert.ToInt32(o["CurrentBrightness"]);
                        if (cur > targetPct)
                        {
                            if (!_savedWmiBrightness.HasValue)
                                _savedWmiBrightness = cur;
                            return TrySetWmiBrightness(targetPct);
                        }
                        break;
                    }
                }
            }
            catch { }
            return false;
        }

        private static bool TrySetWmiBrightness(int pct)
        {
            try
            {
                using (ManagementObjectSearcher s = new ManagementObjectSearcher(@"root\WMI", "SELECT * FROM WmiMonitorBrightnessMethods"))
                {
                    foreach (ManagementObject o in s.Get())
                    {
                        o.InvokeMethod("WmiSetBrightness", new object[] { 1u, (byte)Math.Max(0, Math.Min(100, pct)) });
                        return true;
                    }
                }
            }
            catch { }
            return false;
        }

        private int TryDimDdc(int targetPct, HashSet<string> dimmedDevices)
        {
            int dimmedCount = 0;
            try
            {
                int monIdx = 0;
                EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, delegate(IntPtr hMon, IntPtr hdc, ref RECT r, IntPtr data)
                {
                    MONITORINFOEX mi = new MONITORINFOEX();
                    mi.cbSize = Marshal.SizeOf(typeof(MONITORINFOEX));
                    string devName = GetMonitorInfoW(hMon, ref mi) ? (mi.szDevice ?? string.Empty) : string.Empty;

                    uint count;
                    if (GetNumberOfPhysicalMonitorsFromHMONITOR(hMon, out count) && count > 0)
                    {
                        PHYSICAL_MONITOR[] arr = new PHYSICAL_MONITOR[count];
                        if (GetPhysicalMonitorsFromHMONITOR(hMon, count, arr))
                        {
                            try
                            {
                                bool thisMonitorDimmed = false;
                                for (int i = 0; i < arr.Length; i++)
                                {
                                    string key = monIdx + ":" + i;
                                    uint minB, curB, maxB;
                                    if (GetMonitorBrightness(arr[i].hPhysicalMonitor, out minB, out curB, out maxB) && maxB > minB)
                                    {
                                        uint targetRaw = minB + (uint)Math.Round((targetPct / 100.0) * (maxB - minB));
                                        if (curB > targetRaw)
                                        {
                                            if (!_savedDdcHighLevelBrightness.ContainsKey(key))
                                                _savedDdcHighLevelBrightness[key] = curB;
                                            if (SetMonitorBrightness(arr[i].hPhysicalMonitor, targetRaw))
                                                thisMonitorDimmed = true;
                                        }
                                        continue;
                                    }

                                    uint vct, cur, max;
                                    if (GetVCPFeatureAndVCPFeatureReply(arr[i].hPhysicalMonitor, VcpLuminance, out vct, out cur, out max) && max > 0)
                                    {
                                        uint targetVal = (uint)Math.Round((targetPct / 100.0) * max);
                                        if (cur > targetVal)
                                        {
                                            if (!_savedDdcVcpBrightness.ContainsKey(key))
                                                _savedDdcVcpBrightness[key] = cur;
                                            if (SetVCPFeature(arr[i].hPhysicalMonitor, VcpLuminance, targetVal))
                                                thisMonitorDimmed = true;
                                        }
                                    }
                                }

                                if (thisMonitorDimmed)
                                {
                                    dimmedCount++;
                                    if (!string.IsNullOrEmpty(devName))
                                        dimmedDevices.Add(devName);
                                }
                            }
                            finally
                            {
                                DestroyPhysicalMonitors(count, arr);
                            }
                        }
                    }
                    monIdx++;
                    return true;
                }, IntPtr.Zero);
            }
            catch { }
            return dimmedCount;
        }

        private void TryRestoreDdc()
        {
            try
            {
                int monIdx = 0;
                EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, delegate(IntPtr hMon, IntPtr hdc, ref RECT r, IntPtr data)
                {
                    uint count;
                    if (GetNumberOfPhysicalMonitorsFromHMONITOR(hMon, out count) && count > 0)
                    {
                        PHYSICAL_MONITOR[] arr = new PHYSICAL_MONITOR[count];
                        if (GetPhysicalMonitorsFromHMONITOR(hMon, count, arr))
                        {
                            try
                            {
                                for (int i = 0; i < arr.Length; i++)
                                {
                                    string key = monIdx + ":" + i;
                                    uint savedHi;
                                    if (_savedDdcHighLevelBrightness.TryGetValue(key, out savedHi))
                                        SetMonitorBrightness(arr[i].hPhysicalMonitor, savedHi);

                                    uint savedVcp;
                                    if (_savedDdcVcpBrightness.TryGetValue(key, out savedVcp))
                                        SetVCPFeature(arr[i].hPhysicalMonitor, VcpLuminance, savedVcp);
                                }
                            }
                            finally
                            {
                                DestroyPhysicalMonitors(count, arr);
                            }
                        }
                    }
                    monIdx++;
                    return true;
                }, IntPtr.Zero);
            }
            catch { }
        }

        public void Dispose()
        {
            RestoreMonitors();
            _overlayManager.Dispose();
        }
    }
}
