using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Management;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

namespace GlazeIdleDaemon
{
    internal sealed class IdleSystemBridge : IDisposable
    {
        private const byte VcpLuminance = 0x10;
        private const uint WM_SYSCOMMAND = 0x0112;
        private static readonly IntPtr HWND_BROADCAST = new IntPtr(0xFFFF);
        private static readonly IntPtr SC_MONITORPOWER = new IntPtr(0xF170);
        private static readonly IntPtr MONITOR_OFF = new IntPtr(2);

        private int? _savedWmiBrightness;
        private readonly Dictionary<string, uint> _savedDdcBrightness = new Dictionary<string, uint>(StringComparer.OrdinalIgnoreCase);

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

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
        private struct PHYSICAL_MONITOR
        {
            public IntPtr hPhysicalMonitor;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
            public string szPhysicalMonitorDescription;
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

        [DllImport("user32.dll")]
        private static extern bool LockWorkStation();

        [DllImport("user32.dll")]
        private static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam, uint flags, uint timeout, out IntPtr result);

        [DllImport("user32.dll")]
        private static extern bool EnumDisplayMonitors(IntPtr hdc, IntPtr lprcClip, MonitorEnumProc lpfnEnum, IntPtr dwData);

        [DllImport("dxva2.dll", SetLastError = true)]
        private static extern bool GetNumberOfPhysicalMonitorsFromHMONITOR(IntPtr hMonitor, out uint pdwNumberOfPhysicalMonitors);

        [DllImport("dxva2.dll", SetLastError = true)]
        private static extern bool GetPhysicalMonitorsFromHMONITOR(IntPtr hMonitor, uint dwPhysicalMonitorArraySize, [Out] PHYSICAL_MONITOR[] pPhysicalMonitorArray);

        [DllImport("dxva2.dll", SetLastError = true)]
        private static extern bool DestroyPhysicalMonitors(uint dwPhysicalMonitorArraySize, [In] PHYSICAL_MONITOR[] pPhysicalMonitorArray);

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
            if (fg == IntPtr.Zero)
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

        public void DimMonitors(int targetPercent)
        {
            int pct = Math.Max(5, Math.Min(80, targetPercent));
            TryDimWmi(pct);
            TryDimDdc(pct);
        }

        public void RestoreMonitors()
        {
            if (_savedWmiBrightness.HasValue)
            {
                TrySetWmiBrightness(_savedWmiBrightness.Value);
                _savedWmiBrightness = null;
            }
            if (_savedDdcBrightness.Count > 0)
            {
                TryRestoreDdc();
                _savedDdcBrightness.Clear();
            }
        }

        public void LockSession()
        {
            try { LockWorkStation(); } catch { }
        }

        public void TurnMonitorsOff()
        {
            try
            {
                IntPtr res;
                SendMessageTimeout(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, MONITOR_OFF, 0x0002, 500, out res);
            }
            catch { }
        }

        private void TryDimWmi(int targetPct)
        {
            try
            {
                using (ManagementObjectSearcher s = new ManagementObjectSearcher(@"root\WMI", "SELECT CurrentBrightness FROM WmiMonitorBrightness"))
                {
                    foreach (ManagementObject o in s.Get())
                    {
                        int cur = Convert.ToInt32(o["CurrentBrightness"]);
                        if (!_savedWmiBrightness.HasValue)
                            _savedWmiBrightness = cur;
                        if (cur > targetPct)
                            TrySetWmiBrightness(targetPct);
                        break;
                    }
                }
            }
            catch { }
        }

        private static void TrySetWmiBrightness(int pct)
        {
            try
            {
                using (ManagementObjectSearcher s = new ManagementObjectSearcher(@"root\WMI", "SELECT * FROM WmiMonitorBrightnessMethods"))
                {
                    foreach (ManagementObject o in s.Get())
                    {
                        o.InvokeMethod("WmiSetBrightness", new object[] { 1u, (byte)Math.Max(0, Math.Min(100, pct)) });
                    }
                }
            }
            catch { }
        }

        private void TryDimDdc(int targetPct)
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
                                    uint vct, cur, max;
                                    if (GetVCPFeatureAndVCPFeatureReply(arr[i].hPhysicalMonitor, VcpLuminance, out vct, out cur, out max) && max > 0)
                                    {
                                        string key = monIdx + ":" + i;
                                        if (!_savedDdcBrightness.ContainsKey(key))
                                            _savedDdcBrightness[key] = cur;
                                        uint targetVal = (uint)Math.Round((targetPct / 100.0) * max);
                                        if (cur > targetVal)
                                            SetVCPFeature(arr[i].hPhysicalMonitor, VcpLuminance, targetVal);
                                    }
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
                                    uint saved;
                                    if (_savedDdcBrightness.TryGetValue(key, out saved))
                                    {
                                        SetVCPFeature(arr[i].hPhysicalMonitor, VcpLuminance, saved);
                                    }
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
        }
    }
}
