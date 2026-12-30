using System;
using System.Management;
using System.Runtime.InteropServices;

namespace GlazeOsd
{
    public static class DdcBrightnessController
    {
        private const uint MonitorDefaultToNearest = 2;

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Auto)]
        private struct PhysicalMonitor
        {
            public IntPtr hPhysicalMonitor;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 128)]
            public string szPhysicalMonitorDescription;
        }

        [DllImport("user32.dll")]
        private static extern IntPtr GetForegroundWindow();

        [DllImport("user32.dll")]
        private static extern IntPtr MonitorFromWindow(IntPtr hwnd, uint dwFlags);

        [DllImport("dxva2.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetNumberOfPhysicalMonitorsFromHMONITOR(IntPtr hMonitor, out uint pdwNumberOfPhysicalMonitors);

        [DllImport("dxva2.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetPhysicalMonitorsFromHMONITOR(
            IntPtr hMonitor,
            uint dwPhysicalMonitorArraySize,
            [Out] PhysicalMonitor[] pPhysicalMonitorArray);

        [DllImport("dxva2.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool DestroyPhysicalMonitors(
            uint dwPhysicalMonitorArraySize,
            [In] PhysicalMonitor[] pPhysicalMonitorArray);

        [DllImport("dxva2.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetMonitorBrightness(
            IntPtr hMonitor,
            out uint pdwMinimumBrightness,
            out uint pdwCurrentBrightness,
            out uint pdwMaximumBrightness);

        [DllImport("dxva2.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SetMonitorBrightness(IntPtr hMonitor, uint dwNewBrightness);

        public static bool StepActiveMonitorBrightness(int deltaPercent, out int newPercent)
        {
            newPercent = 0;
            if (TryStepDdc(deltaPercent, out newPercent))
                return true;
            return TryStepWmi(deltaPercent, out newPercent);
        }

        private static bool TryStepDdc(int deltaPercent, out int newPercent)
        {
            newPercent = 0;
            try
            {
                IntPtr fg = GetForegroundWindow();
                IntPtr hMon = MonitorFromWindow(fg, MonitorDefaultToNearest);
                if (hMon == IntPtr.Zero)
                    return false;

                uint count;
                if (!GetNumberOfPhysicalMonitorsFromHMONITOR(hMon, out count) || count == 0)
                    return false;

                PhysicalMonitor[] monitors = new PhysicalMonitor[count];
                if (!GetPhysicalMonitorsFromHMONITOR(hMon, count, monitors))
                    return false;

                try
                {
                    bool anySet = false;
                    for (int i = 0; i < monitors.Length; i++)
                    {
                        uint minB, curB, maxB;
                        if (!GetMonitorBrightness(monitors[i].hPhysicalMonitor, out minB, out curB, out maxB))
                            continue;
                        if (maxB <= minB)
                            continue;

                        double range = (double)(maxB - minB);
                        int curPct = (int)Math.Round(((curB - minB) / range) * 100.0);
                        int nextPct = OsdTheme.ClampPercent(curPct + deltaPercent);
                        uint nextRaw = minB + (uint)Math.Round((nextPct / 100.0) * range);
                        if (nextRaw < minB) nextRaw = minB;
                        if (nextRaw > maxB) nextRaw = maxB;

                        if (SetMonitorBrightness(monitors[i].hPhysicalMonitor, nextRaw))
                        {
                            newPercent = nextPct;
                            anySet = true;
                        }
                    }
                    return anySet;
                }
                finally
                {
                    DestroyPhysicalMonitors(count, monitors);
                }
            }
            catch
            {
                return false;
            }
        }

        private static bool TryStepWmi(int deltaPercent, out int newPercent)
        {
            newPercent = 0;
            try
            {
                int current = -1;
                using (ManagementObjectSearcher s = new ManagementObjectSearcher(@"\\.\root\wmi", "SELECT CurrentBrightness FROM WmiMonitorBrightness"))
                using (ManagementObjectCollection results = s.Get())
                {
                    foreach (ManagementObject obj in results)
                    {
                        current = Convert.ToInt32(obj["CurrentBrightness"]);
                        break;
                    }
                }
                if (current < 0)
                    return false;

                int next = OsdTheme.ClampPercent(current + deltaPercent);
                using (ManagementObjectSearcher m = new ManagementObjectSearcher(@"\\.\root\wmi", "SELECT * FROM WmiMonitorBrightnessMethods"))
                using (ManagementObjectCollection methods = m.Get())
                {
                    foreach (ManagementObject obj in methods)
                    {
                        obj.InvokeMethod("WmiSetBrightness", new object[] { (uint)1, (byte)next });
                        newPercent = next;
                        return true;
                    }
                }
            }
            catch
            {
            }
            return false;
        }
    }
}
