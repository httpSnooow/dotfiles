using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

namespace KomorebiRoundedCorners
{
    internal static class Program
    {
        private const uint EVENT_SYSTEM_FOREGROUND = 0x0003;
        private const uint EVENT_OBJECT_SHOW = 0x8002;
        private const uint WINEVENT_OUTOFCONTEXT = 0x0000;
        private const uint WINEVENT_SKIPOWNPROCESS = 0x0002;
        private const int OBJID_WINDOW = 0;
        private const int CHILDID_SELF = 0;
        private const uint GA_ROOT = 2;

        private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        private const uint DWMWCP_ROUND = 2;
        private const uint DWMWCP_ROUNDSMALL = 3;

        private const string MutexName = @"Local\KomorebiRoundedCornersSingleton";

        private delegate void WinEventDelegate(
            IntPtr hWinEventHook,
            uint eventType,
            IntPtr hwnd,
            int idObject,
            int idChild,
            uint dwEventThread,
            uint dwmsEventTime);

        private delegate bool EnumWindowsProc(IntPtr hwnd, IntPtr lParam);

        [StructLayout(LayoutKind.Sequential)]
        private struct MSG
        {
            public IntPtr hwnd;
            public uint message;
            public UIntPtr wParam;
            public IntPtr lParam;
            public uint time;
            public int ptX;
            public int ptY;
        }

        [DllImport("user32.dll")]
        private static extern IntPtr SetWinEventHook(
            uint eventMin,
            uint eventMax,
            IntPtr hmodWinEventProc,
            WinEventDelegate lpfnWinEventProc,
            uint idProcess,
            uint idThread,
            uint dwFlags);

        [DllImport("user32.dll")]
        private static extern bool UnhookWinEvent(IntPtr hWinEventHook);

        [DllImport("user32.dll")]
        private static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);

        [DllImport("user32.dll")]
        private static extern bool IsWindowVisible(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern IntPtr GetAncestor(IntPtr hwnd, uint gaFlags);

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern int GetClassName(IntPtr hWnd, StringBuilder lpClassName, int nMaxCount);

        [DllImport("user32.dll")]
        private static extern int GetMessage(out MSG lpMsg, IntPtr hWnd, uint wMsgFilterMin, uint wMsgFilterMax);

        [DllImport("user32.dll")]
        private static extern bool TranslateMessage(ref MSG lpMsg);

        [DllImport("user32.dll")]
        private static extern IntPtr DispatchMessage(ref MSG lpMsg);

        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(
            IntPtr hwnd,
            int dwAttribute,
            out uint pvAttribute,
            int cbAttribute);

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(
            IntPtr hwnd,
            int dwAttribute,
            ref uint pvAttribute,
            int cbAttribute);

        // Keep delegates rooted for the full lifetime of the hooks.
        private static WinEventDelegate _winEventCallback;
        private static HashSet<string> _targetClasses;
        private static uint _cornerPreference = DWMWCP_ROUND;

        [STAThread]
        private static int Main(string[] args)
        {
            bool runOnce = false;
            var customClasses = new HashSet<string>(StringComparer.Ordinal);

            for (int i = 0; i < args.Length; i++)
            {
                string arg = args[i];
                if (string.Equals(arg, "--once", StringComparison.OrdinalIgnoreCase))
                {
                    runOnce = true;
                }
                else if (string.Equals(arg, "--small", StringComparison.OrdinalIgnoreCase))
                {
                    _cornerPreference = DWMWCP_ROUNDSMALL;
                }
                else if (string.Equals(arg, "--class", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                {
                    customClasses.Add(args[++i]);
                }
            }

            if (customClasses.Count == 0)
            {
                customClasses.Add("org.wezfurlong.wezterm");
            }
            _targetClasses = customClasses;

            if (runOnce)
            {
                ApplyToAllExistingWindows();
                return 0;
            }

            bool createdNew;
            using (var mutex = new Mutex(true, MutexName, out createdNew))
            {
                if (!createdNew)
                {
                    return 0;
                }

                ApplyToAllExistingWindows();

                _winEventCallback = OnWinEvent;
                uint flags = WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS;

                IntPtr showHook = SetWinEventHook(
                    EVENT_OBJECT_SHOW,
                    EVENT_OBJECT_SHOW,
                    IntPtr.Zero,
                    _winEventCallback,
                    0,
                    0,
                    flags);

                IntPtr fgHook = SetWinEventHook(
                    EVENT_SYSTEM_FOREGROUND,
                    EVENT_SYSTEM_FOREGROUND,
                    IntPtr.Zero,
                    _winEventCallback,
                    0,
                    0,
                    flags);

                if (showHook == IntPtr.Zero && fgHook == IntPtr.Zero)
                {
                    return 1;
                }

                try
                {
                    MSG msg;
                    while (GetMessage(out msg, IntPtr.Zero, 0, 0) > 0)
                    {
                        TranslateMessage(ref msg);
                        DispatchMessage(ref msg);
                    }
                }
                finally
                {
                    if (showHook != IntPtr.Zero) UnhookWinEvent(showHook);
                    if (fgHook != IntPtr.Zero) UnhookWinEvent(fgHook);
                    GC.KeepAlive(_winEventCallback);
                }

                GC.KeepAlive(mutex);
            }

            return 0;
        }

        private static void ApplyToAllExistingWindows()
        {
            EnumWindows(
                delegate (IntPtr hwnd, IntPtr lParam)
                {
                    ApplyIfTarget(hwnd);
                    return true;
                },
                IntPtr.Zero);
        }

        private static void OnWinEvent(
            IntPtr hWinEventHook,
            uint eventType,
            IntPtr hwnd,
            int idObject,
            int idChild,
            uint dwEventThread,
            uint dwmsEventTime)
        {
            if (hwnd == IntPtr.Zero || idObject != OBJID_WINDOW || idChild != CHILDID_SELF)
            {
                return;
            }

            ApplyIfTarget(hwnd);
        }

        private static void ApplyIfTarget(IntPtr hwnd)
        {
            if (hwnd == IntPtr.Zero || !IsWindowVisible(hwnd))
            {
                return;
            }

            if (GetAncestor(hwnd, GA_ROOT) != hwnd)
            {
                return;
            }

            var className = new StringBuilder(128);
            int len = GetClassName(hwnd, className, className.Capacity);
            if (len <= 0 || !_targetClasses.Contains(className.ToString()))
            {
                return;
            }

            uint current;
            int hrGet = DwmGetWindowAttribute(
                hwnd,
                DWMWA_WINDOW_CORNER_PREFERENCE,
                out current,
                sizeof(uint));

            if (hrGet == 0 && current == _cornerPreference)
            {
                return;
            }

            uint desired = _cornerPreference;
            DwmSetWindowAttribute(
                hwnd,
                DWMWA_WINDOW_CORNER_PREFERENCE,
                ref desired,
                sizeof(uint));
        }
    }
}
